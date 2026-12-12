"""I tool dell'agente: uno per passo della pipeline. `TOOLS` è la lista che riceve `create_agent`.

Gli annunci non passano dagli argomenti dei tool: l'agente passa solo l'`id`, il tool prende l'annuncio dal
`Contesto` dell'esecuzione. Così la descrizione non entra nei messaggi dell'agente e non può essere alterata.
Per lo stesso motivo l'estrazione del passo 2a arriva al passo 3 dal `Contesto`, non dall'agente, e il punteggio del
passo 3 arriva alla cover letter (passo 5) allo stesso modo.
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import TypeVar

from langchain.tools import ToolRuntime
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage
from langchain_core.tools import tool
from pydantic import BaseModel

from agente.filtri import bonus, motivo_scarto_estrazione, zona
from agente.lettera import lingua_lettera, messaggi_lettera, nome_file, problemi_lettera
from agente.schema import Estrazione, Valutazione
from scraping.annuncio import Annuncio

log = logging.getLogger(__name__)

TENTATIVI = 2   # a volte la risposta non rispetta lo schema: si riprova una volta

PROMPT_ESTRAZIONE = """Leggi l'annuncio di lavoro in <annuncio> ed estrai i dati richiesti dallo schema.
Basati solo su quello che l'annuncio scrive; non dedurre dati che non ci sono. Scrivi in italiano, con frasi brevi,
tranne le competenze, che riporti come le scrive l'annuncio. Compila i campi nell'ordine dato."""

# Parte fissa del prompt di scoring (regole, candidato, CV): uguale per tutti gli annunci, quindi in cache su
# DeepSeek. I segnaposto si sostituiscono con replace: il CV può contenere graffe.
PROMPT_VALUTAZIONE = """Sei un recruiter tecnico. Valuti quanto un annuncio di lavoro è adatto al candidato descritto
in <candidato>, il cui CV completo è in <cv>. L'annuncio arriva in <annuncio>, con i dati già estratti in
<estrazione>. Basati solo su quello che scrivono l'annuncio e il CV: non attribuire al candidato competenze o
esperienze che il CV non riporta. Scrivi in italiano, con frasi brevi. Compila i campi nell'ordine dato: prima i
motivi, poi lo score.

Interessi di carriera del candidato, da considerare in perche e nello score:
- Interessi alti: {interessi_alti}. Se le mansioni riguardano questi temi, a parità di requisiti lo score è più alto.
- Interessi bassi: {interessi_bassi}. Se le mansioni riguardano soprattutto questi temi l'annuncio si valuta lo
  stesso, ma lo score non supera 60, anche se il CV corrisponde bene.

<candidato>
{profilo}
</candidato>

<cv>
{cv}
</cv>"""


@dataclass
class EsitoEstrazione:
    """Quello che il passo 2a lascia al passo 3: i campi estratti e, se l'annuncio non passa i filtri, il motivo."""

    estrazione: Estrazione
    motivo_scarto: str | None


@dataclass
class Punteggio:
    """Il risultato del passo 3: la valutazione del modello e lo score finale con i bonus di config.yaml."""

    valutazione: Valutazione
    zona: str
    bonus: int
    score: int   # min(100, valutazione.score + bonus)


@dataclass
class Lettera:
    """Il risultato del passo 5: la cover letter completa (apertura fissa + parte del modello) e dove è salvata."""

    testo: str
    lingua: str      # "Italiano" o "Inglese"
    percorso: Path


@dataclass
class Contesto:
    """Quello che i tool leggono durante un'esecuzione dell'agente.

    Tutto è fisso tranne `esiti`, che `estrazione_feature` riempie e `valutazione_annuncio` legge, e `punteggi`, che
    `valutazione_annuncio` riempie e `cover_letter` legge. Non è thread-safe: le esecuzioni dell'agente sono una
    alla volta, un annuncio dopo l'altro.
    """

    annunci: dict[str, Annuncio]   # per id
    llm_estrazione: BaseChatModel
    llm_valutazione: BaseChatModel
    max_caratteri: int             # oltre, la descrizione si tronca
    cv: str                        # CV completo già senza contatti e link (`leggi_cv`)
    candidato: dict                # sezione `candidato` di config.yaml: profilo e interessi
    filtri: dict                   # sezione `filters` di config.yaml
    scoring: dict                  # sezione `scoring` di config.yaml
    llm_lettera: BaseChatModel
    lettera: dict                  # sezione `cover_letter` di config.yaml
    esempi: list[str]              # lettere d'esempio del candidato (`leggi_esempi`)
    cartella_lettere: Path         # dove salvare le lettere
    esiti: dict[str, EsitoEstrazione] = field(default_factory=dict)   # per id, scritto dal passo 2a
    punteggi: dict[str, Punteggio] = field(default_factory=dict)      # per id, scritto dal passo 3


def pulisci_descrizione(testo: str) -> str:
    """Toglie il markdown di LinkedIn (**, ***, #) e gli spazi in più: meno token, stesso contenuto."""
    testo = re.sub(r"[*_#]{2,}|^\s*#+\s*", "", testo, flags=re.M)
    testo = re.sub(r"[ \t ]+", " ", testo)
    # il grassetto di LinkedIn spezza le frasi su più righe: si riuniscono le righe che le continuano
    testo = re.sub(r"\s*\n\s*(?=[,.;:)a-zà-ù])", " ", testo)
    testo = re.sub(r"(?m)^([^\n]{1,30}[^\s.:;!?])\s*\n(?=\S)", r"\1 ", testo)
    return re.sub(r"\n\s*\n+", "\n", testo).strip()


def testo_annuncio(annuncio: Annuncio, max_caratteri: int) -> str:
    """L'annuncio in <annuncio>, con la descrizione ripulita e accorciata: lo stesso per il passo 2a e il 3."""
    descrizione = pulisci_descrizione(annuncio.descrizione or "")[:max_caratteri]
    return (f"<annuncio>\nTitolo: {annuncio.titolo}\nAzienda: {annuncio.azienda}\nLocalità: {annuncio.localita}"
            f"\n\n{descrizione}\n</annuncio>")


def messaggi_estrazione(annuncio: Annuncio, max_caratteri: int) -> list[BaseMessage]:
    """I messaggi per il modello che estrae: istruzioni fisse (in cache su DeepSeek) e l'annuncio."""
    return [SystemMessage(PROMPT_ESTRAZIONE), HumanMessage(testo_annuncio(annuncio, max_caratteri))]


def prompt_valutazione(cv: str, candidato: dict) -> str:
    """La parte fissa del prompt di scoring: dipende solo da CV e config, non dall'annuncio."""
    return (PROMPT_VALUTAZIONE
            .replace("{interessi_alti}", ", ".join(candidato.get("interessi_alti") or []) or "nessuno")
            .replace("{interessi_bassi}", ", ".join(candidato.get("interessi_bassi") or []) or "nessuno")
            .replace("{profilo}", candidato.get("profilo", "").strip())
            .replace("{cv}", cv.strip()))


def messaggi_valutazione(annuncio: Annuncio, e: Estrazione, ctx: Contesto) -> list[BaseMessage]:
    """I messaggi per il modello che valuta: parte fissa (in cache) e annuncio con i dati estratti."""
    estrazione = json.dumps(e.model_dump(), ensure_ascii=False, indent=1)
    return [SystemMessage(prompt_valutazione(ctx.cv, ctx.candidato)),
            HumanMessage(f"{testo_annuncio(annuncio, ctx.max_caratteri)}\n<estrazione>\n{estrazione}\n</estrazione>")]


S = TypeVar("S", bound=BaseModel)


def chiedi_strutturato(llm: BaseChatModel, schema: type[S], messaggi: list[BaseMessage]) -> S:
    """Chiede l'output strutturato e lo valida con `schema`; dopo `TENTATIVI` risposte non valide solleva
    l'ultimo errore."""
    strutturato = llm.with_structured_output(schema, include_raw=True)
    errore: BaseException | None = None
    for tentativo in range(1, TENTATIVI + 1):
        out = strutturato.invoke(messaggi)
        if out.get("parsed") is not None:
            return out["parsed"]
        errore = out.get("parsing_error") or ValueError("risposta senza dati strutturati")
        log.warning("%s non valida (tentativo %d di %d): %s", schema.__name__, tentativo, TENTATIVI, errore)
    assert errore is not None
    raise errore


def riassunto(id_annuncio: str, e: Estrazione, motivo_scarto: str | None) -> str:
    """Quello che l'agente legge dopo il tool: breve, i dati completi restano nell'artifact."""
    ral = f"{e.ral_min_annua_eur}-{e.ral_max_annua_eur} EUR" if e.ral_min_annua_eur else "non indicata"
    filtro = f"scartato: {motivo_scarto}" if motivo_scarto else "da valutare"
    return (f"Estrazione completata per {id_annuncio}: pertinenza_ai={e.pertinenza_ai}, seniority={e.seniority}, "
            f"anni_esperienza_min={e.anni_esperienza_min}, contratto={e.tipo_contratto}, modalita={e.modalita}, "
            f"ral={ral}. Esito dei filtri: {filtro}.")


@tool(response_format="content_and_artifact")
def estrazione_feature(id_annuncio: str, runtime: ToolRuntime[Contesto]) -> tuple[str, Estrazione | None]:
    """Passo 2a: legge la descrizione dell'annuncio con questo id ed estrae seniority, anni di esperienza,
    contratto, modalità, RAL, competenze richieste e gradite, pertinenza con l'AI. Poi applica i filtri e dice se
    l'annuncio è "da valutare" o "scartato".

    Args:
        id_annuncio: l'id dell'annuncio, esattamente come indicato nel messaggio (es. "li-4499778326").
    """
    ctx = runtime.context
    annuncio = ctx.annunci.get(id_annuncio)
    if annuncio is None:
        return f"Errore: nessun annuncio con id {id_annuncio!r}. Id disponibili: {', '.join(ctx.annunci)}.", None
    if not annuncio.descrizione:
        return f"Errore: l'annuncio {id_annuncio} non ha la descrizione, non si può estrarre nulla.", None
    e = chiedi_strutturato(ctx.llm_estrazione, Estrazione, messaggi_estrazione(annuncio, ctx.max_caratteri))
    motivo = motivo_scarto_estrazione(annuncio, e, ctx.filtri)
    ctx.esiti[id_annuncio] = EsitoEstrazione(estrazione=e, motivo_scarto=motivo)
    return riassunto(id_annuncio, e, motivo), e


@tool(response_format="content_and_artifact")
def valutazione_annuncio(id_annuncio: str, runtime: ToolRuntime[Contesto]) -> tuple[str, Punteggio | None]:
    """Passo 3: valuta l'annuncio con questo id rispetto al CV e agli interessi del candidato e restituisce lo
    score. Va chiamato dopo `estrazione_feature` e solo se l'annuncio è "da valutare".

    Args:
        id_annuncio: l'id dell'annuncio, esattamente come indicato nel messaggio (es. "li-4499778326").
    """
    ctx = runtime.context
    annuncio = ctx.annunci.get(id_annuncio)
    if annuncio is None:
        return f"Errore: nessun annuncio con id {id_annuncio!r}. Id disponibili: {', '.join(ctx.annunci)}.", None
    esito = ctx.esiti.get(id_annuncio)
    # il filtro lo garantisce il codice: anche se l'agente sbaglia ordine, il modello non parte
    if esito is None:
        return f"Errore: l'annuncio {id_annuncio} non è ancora stato estratto: chiama prima estrazione_feature.", None
    if esito.motivo_scarto:
        return f"Errore: l'annuncio {id_annuncio} è scartato ({esito.motivo_scarto}), non si valuta.", None
    e = esito.estrazione
    v = chiedi_strutturato(ctx.llm_valutazione, Valutazione, messaggi_valutazione(annuncio, e, ctx))
    z = zona(annuncio, e, ctx.filtri, ctx.scoring)
    b = bonus(annuncio, e, z, ctx.scoring)
    p = Punteggio(valutazione=v, zona=z, bonus=b, score=min(100, v.score + b))
    ctx.punteggi[id_annuncio] = p
    soglia = ctx.lettera["soglia_score"]
    seguito = (f"sopra la soglia della cover letter ({soglia}): chiama cover_letter" if p.score >= soglia
               else f"sotto la soglia della cover letter ({soglia}): hai finito")
    return (f"Valutazione completata per {id_annuncio}: score={p.score} (modello {v.score} + bonus {b}, "
            f"zona {z}), {seguito}."), p


def scrivi_seconda_parte(ctx: Contesto, messaggi: list[BaseMessage], fonti: str,
                         apertura: str) -> tuple[str, list[str]]:
    """La parte della lettera scritta dal modello e i problemi rimasti (lista vuota se si può salvare).

    Se la risposta non passa i controlli si richiede, con la risposta e i problemi trovati, fino a `TENTATIVI`
    volte in tutto. `fonti` è annuncio + CV, da dove possono venire i numeri.
    """
    testo, problemi = "", ["nessuna risposta"]
    for tentativo in range(1, TENTATIVI + 1):
        testo = ctx.llm_lettera.invoke(messaggi).text.strip()
        problemi = problemi_lettera(testo, fonti, apertura, ctx.lettera)
        if not problemi:
            break
        log.warning("Cover letter non valida (tentativo %d di %d): %s", tentativo, TENTATIVI, "; ".join(problemi))
        messaggi = [*messaggi, AIMessage(testo),
                    HumanMessage("Il testo ha questi problemi: " + "; ".join(problemi) +
                                 ". Riscrivilo correggendoli, con le stesse regole. Rispondi solo con il testo.")]
    return testo, problemi


@tool(response_format="content_and_artifact")
def cover_letter(id_annuncio: str, runtime: ToolRuntime[Contesto]) -> tuple[str, Lettera | None]:
    """Passo 5: scrive la cover letter per l'annuncio con questo id e la salva in un file. Va chiamato dopo
    `valutazione_annuncio` e solo se la valutazione dice che l'annuncio è sopra la soglia.

    Args:
        id_annuncio: l'id dell'annuncio, esattamente come indicato nel messaggio (es. "li-4499778326").
    """
    ctx = runtime.context
    annuncio = ctx.annunci.get(id_annuncio)
    if annuncio is None:
        return f"Errore: nessun annuncio con id {id_annuncio!r}. Id disponibili: {', '.join(ctx.annunci)}.", None
    esito = ctx.esiti.get(id_annuncio)
    if esito is not None and esito.motivo_scarto:
        return f"Errore: l'annuncio {id_annuncio} è scartato ({esito.motivo_scarto}), niente lettera.", None
    p = ctx.punteggi.get(id_annuncio)
    # la soglia la garantisce il codice: anche se l'agente sbaglia, il modello non parte
    if esito is None or p is None:
        return f"Errore: l'annuncio {id_annuncio} non è ancora valutato: chiama prima valutazione_annuncio.", None
    soglia = ctx.lettera["soglia_score"]
    if p.score < soglia:
        return f"Errore: l'annuncio {id_annuncio} ha score {p.score}, sotto la soglia {soglia}: niente lettera.", None

    lingua = lingua_lettera(esito.estrazione)
    apertura = ctx.lettera["apertura"][lingua].strip()
    annuncio_testo = testo_annuncio(annuncio, ctx.max_caratteri)
    messaggi = messaggi_lettera(annuncio_testo, esito.estrazione, lingua, apertura, ctx.esempi, ctx.candidato,
                                ctx.cv, ctx.lettera["max_parole"])
    seconda, problemi = scrivi_seconda_parte(ctx, messaggi, f"{annuncio_testo}\n{ctx.cv}", apertura)
    if problemi:   # meglio nessuna lettera che una con un numero inventato
        return (f"Errore: la cover letter per {id_annuncio} non passa i controlli dopo {TENTATIVI} tentativi "
                f"({'; '.join(problemi)}), non salvata."), None

    testo = f"{apertura}\n\n{seconda}\n"
    percorso = ctx.cartella_lettere / nome_file(annuncio.azienda, annuncio.titolo)
    percorso.parent.mkdir(parents=True, exist_ok=True)
    percorso.write_text(testo, encoding="utf-8")   # stessa azienda e stesso titolo: si sovrascrive
    return (f"Cover letter scritta per {id_annuncio} ({lingua}, {len(seconda.split())} parole dopo "
            f"l'apertura): {percorso.name}."), Lettera(testo=testo, lingua=lingua, percorso=percorso)


TOOLS = [estrazione_feature, valutazione_annuncio, cover_letter]
