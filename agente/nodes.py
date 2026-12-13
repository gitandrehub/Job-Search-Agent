"""I quattro nodi del grafo, uno per passo: 2a `estrai`, 3 `valuta`, 5 `lettera`, 6 `notion`.

Cosa fa:
- `estrai` chiede al modello i campi dell'annuncio (output strutturato, validato da `schema.py`) e applica i filtri di
  `rules.py`;
- `valuta` chiede al modello perché, cosa manca e score rispetto a CV e interessi, poi aggiunge i bonus di zona e
  lingua;
- `lettera` scrive la cover letter; se non passa i controlli di `cover_letter.py` la richiede con i problemi trovati e,
  se fallisce ancora, non la salva;
- `notion` crea la pagina nel database "Job" (se il Job ID non c'è già) con la lettera nel corpo.
Una risposta che non rispetta lo schema si richiede una volta.

A cosa serve: ogni nodo riceve lo `Stato` dell'annuncio e il `Contesto` (modelli, CV, config, client Notion) e
restituisce solo i campi che produce. C'è un `Contesto` per lavoratore, perché la sessione HTTP del client Notion non è
sicura tra thread. Un errore che si può riprendere esce come eccezione: l'annuncio va in errore e il checkpoint riparte
dal nodo fallito.
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import TypeVar

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage
from langgraph.runtime import Runtime
from pydantic import BaseModel
from requests import RequestException

from agente.rules import bonus, motivo_scarto_estrazione, zona
from agente.cover_letter import lingua_lettera, messaggi_lettera, nome_file, problemi_lettera
from agente.notion import ErroreNotion, Notion, blocchi_lettera, proprieta_pagina
from agente.schema import Estrazione, Lettera, PaginaNotion, Punteggio, Stato, Valutazione
from scraping.job_posting import Annuncio

log = logging.getLogger(__name__)

TENTATIVI = 2

PROMPT_ESTRAZIONE = """Leggi l'annuncio di lavoro in <annuncio> ed estrai i dati richiesti dallo schema.
Basati solo su quello che l'annuncio scrive; non dedurre dati che non ci sono. Scrivi in italiano, con frasi brevi,
tranne le competenze, che riporti come le scrive l'annuncio. Compila i campi nell'ordine dato."""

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
class Contesto:
    llm_estrazione: BaseChatModel
    llm_valutazione: BaseChatModel
    max_caratteri: int
    cv: str
    candidato: dict
    filtri: dict
    scoring: dict
    llm_lettera: BaseChatModel
    lettera: dict
    esempi: list[str]
    cartella_lettere: Path
    notion: Notion


def pulisci_descrizione(testo: str) -> str:
    testo = re.sub(r"[*_#]{2,}|^\s*#+\s*", "", testo, flags=re.M)
    testo = re.sub(r"[ \t ]+", " ", testo)
    testo = re.sub(r"\s*\n\s*(?=[,.;:)a-zà-ù])", " ", testo)
    testo = re.sub(r"(?m)^([^\n]{1,30}[^\s.:;!?])\s*\n(?=\S)", r"\1 ", testo)
    return re.sub(r"\n\s*\n+", "\n", testo).strip()


def testo_annuncio(annuncio: Annuncio, max_caratteri: int) -> str:
    descrizione = pulisci_descrizione(annuncio.descrizione or "")[:max_caratteri]
    return (f"<annuncio>\nTitolo: {annuncio.titolo}\nAzienda: {annuncio.azienda}\nLocalità: {annuncio.localita}"
            f"\n\n{descrizione}\n</annuncio>")


def messaggi_estrazione(annuncio: Annuncio, max_caratteri: int) -> list[BaseMessage]:
    return [SystemMessage(PROMPT_ESTRAZIONE), HumanMessage(testo_annuncio(annuncio, max_caratteri))]


def prompt_valutazione(cv: str, candidato: dict) -> str:
    return (PROMPT_VALUTAZIONE
            .replace("{interessi_alti}", ", ".join(candidato.get("interessi_alti") or []) or "nessuno")
            .replace("{interessi_bassi}", ", ".join(candidato.get("interessi_bassi") or []) or "nessuno")
            .replace("{profilo}", candidato.get("profilo", "").strip())
            .replace("{cv}", cv.strip()))


def messaggi_valutazione(annuncio: Annuncio, e: Estrazione, ctx: Contesto) -> list[BaseMessage]:
    estrazione = json.dumps(e.model_dump(), ensure_ascii=False, indent=1)
    return [SystemMessage(prompt_valutazione(ctx.cv, ctx.candidato)),
            HumanMessage(f"{testo_annuncio(annuncio, ctx.max_caratteri)}\n<estrazione>\n{estrazione}\n</estrazione>")]


S = TypeVar("S", bound=BaseModel)


def chiedi_strutturato(llm: BaseChatModel, schema: type[S], messaggi: list[BaseMessage]) -> S:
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


def scrivi_seconda_parte(ctx: Contesto, messaggi: list[BaseMessage], fonti: str,
                         apertura: str) -> tuple[str, list[str]]:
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



def estrai(s: Stato, runtime: Runtime[Contesto]) -> dict:
    ctx, a = runtime.context, s.annuncio
    if not a.descrizione:
        raise ValueError(f"l'annuncio {a.id} non ha la descrizione, non si può estrarre nulla")
    e = chiedi_strutturato(ctx.llm_estrazione, Estrazione, messaggi_estrazione(a, ctx.max_caratteri))
    return {"estrazione": e, "motivo_scarto": motivo_scarto_estrazione(a, e, ctx.filtri)}


def valuta(s: Stato, runtime: Runtime[Contesto]) -> dict:
    ctx, a, e = runtime.context, s.annuncio, s.estrazione
    assert e is not None
    v = chiedi_strutturato(ctx.llm_valutazione, Valutazione, messaggi_valutazione(a, e, ctx))
    z = zona(a, e, ctx.filtri, ctx.scoring)
    b = bonus(a, e, z, ctx.scoring)
    return {"punteggio": Punteggio(valutazione=v, zona=z, bonus=b, score=min(100, v.score + b))}


def lettera(s: Stato, runtime: Runtime[Contesto]) -> dict:
    ctx, a, e = runtime.context, s.annuncio, s.estrazione
    assert e is not None
    lingua = lingua_lettera(e)
    apertura = ctx.lettera["apertura"][lingua].strip()
    annuncio_testo = testo_annuncio(a, ctx.max_caratteri)
    messaggi = messaggi_lettera(annuncio_testo, e, lingua, apertura, ctx.esempi, ctx.candidato, ctx.cv,
                                ctx.lettera["max_parole"])
    seconda, problemi = scrivi_seconda_parte(ctx, messaggi, f"{annuncio_testo}\n{ctx.cv}", apertura)
    if problemi:
        log.warning("Cover letter per %s non salvata dopo %d tentativi: %s", a.id, TENTATIVI, "; ".join(problemi))
        return {"problemi_lettera": problemi}
    testo = f"{apertura}\n\n{seconda}\n"
    percorso = ctx.cartella_lettere / nome_file(a.azienda, a.titolo)
    percorso.parent.mkdir(parents=True, exist_ok=True)
    percorso.write_text(testo, encoding="utf-8")
    return {"lettera": Lettera(testo=testo, lingua=lingua, percorso=percorso)}


def notion(s: Stato, runtime: Runtime[Contesto]) -> dict:
    ctx, a, e, p = runtime.context, s.annuncio, s.estrazione, s.punteggio
    assert e is not None and p is not None
    if (url := ctx.notion.esiste(a.id)) is not None:
        return {"pagina_gia_presente": url}
    creata = ctx.notion.crea_pagina(proprieta_pagina(a, e, p, date.today()))
    pagina = PaginaNotion(id=creata["id"], url=creata["url"], con_lettera=False)
    if s.lettera is None:
        return {"pagina": pagina}
    try:
        ctx.notion.aggiungi_blocchi(pagina.id, blocchi_lettera(s.lettera.testo))
    except (ErroreNotion, RequestException) as errore:
        log.warning("Pagina Notion %s creata per %s ma la cover letter non è stata aggiunta: %s", pagina.url, a.id,
                    errore)
        return {"pagina": pagina}
    return {"pagina": pagina.model_copy(update={"con_lettera": True})}
