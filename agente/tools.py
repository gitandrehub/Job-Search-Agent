"""I tool dell'agente: uno per passo della pipeline. `TOOLS` è la lista che riceve `create_agent`.

Gli annunci non passano dagli argomenti dei tool: l'agente passa solo l'`id`, il tool prende l'annuncio dal
`Contesto` dell'esecuzione. Così la descrizione non entra nei messaggi dell'agente e non può essere alterata.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass

from langchain.tools import ToolRuntime
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import BaseMessage, HumanMessage, SystemMessage
from langchain_core.tools import tool

from agente.schema import Estrazione
from scraping.annuncio import Annuncio

log = logging.getLogger(__name__)

TENTATIVI_ESTRAZIONE = 2   # a volte la risposta non rispetta lo schema: si riprova una volta

PROMPT_ESTRAZIONE = """Leggi l'annuncio di lavoro in <annuncio> ed estrai i dati richiesti dallo schema.
Basati solo su quello che l'annuncio scrive; non dedurre dati che non ci sono. Scrivi in italiano, con frasi brevi,
tranne le competenze, che riporti come le scrive l'annuncio. Compila i campi nell'ordine dato."""


@dataclass
class Contesto:
    """Quello che i tool leggono durante un'esecuzione dell'agente; non cambia durante l'esecuzione."""

    annunci: dict[str, Annuncio]   # per id
    llm_estrazione: BaseChatModel
    max_caratteri: int             # oltre, la descrizione si tronca


def pulisci_descrizione(testo: str) -> str:
    """Toglie il markdown di LinkedIn (**, ***, #) e gli spazi in più: meno token, stesso contenuto."""
    testo = re.sub(r"[*_#]{2,}|^\s*#+\s*", "", testo, flags=re.M)
    testo = re.sub(r"[ \t ]+", " ", testo)
    # il grassetto di LinkedIn spezza le frasi su più righe: si riuniscono le righe che le continuano
    testo = re.sub(r"\s*\n\s*(?=[,.;:)a-zà-ù])", " ", testo)
    testo = re.sub(r"(?m)^([^\n]{1,30}[^\s.:;!?])\s*\n(?=\S)", r"\1 ", testo)
    return re.sub(r"\n\s*\n+", "\n", testo).strip()


def messaggi_estrazione(annuncio: Annuncio, max_caratteri: int) -> list[BaseMessage]:
    """I messaggi per il modello che estrae: istruzioni fisse (in cache su DeepSeek) e l'annuncio."""
    descrizione = pulisci_descrizione(annuncio.descrizione or "")[:max_caratteri]
    testo = (f"<annuncio>\nTitolo: {annuncio.titolo}\nAzienda: {annuncio.azienda}\nLocalità: {annuncio.localita}"
             f"\n\n{descrizione}\n</annuncio>")
    return [SystemMessage(PROMPT_ESTRAZIONE), HumanMessage(testo)]


def estrai_campi(llm: BaseChatModel, messaggi: list[BaseMessage]) -> Estrazione:
    """Chiede l'output strutturato e lo valida con `Estrazione`; dopo `TENTATIVI_ESTRAZIONE` risposte non valide
    solleva l'ultimo errore."""
    strutturato = llm.with_structured_output(Estrazione, include_raw=True)
    errore: BaseException | None = None
    for tentativo in range(1, TENTATIVI_ESTRAZIONE + 1):
        out = strutturato.invoke(messaggi)
        if out.get("parsed") is not None:
            return out["parsed"]
        errore = out.get("parsing_error") or ValueError("risposta senza dati strutturati")
        log.warning("Estrazione non valida (tentativo %d di %d): %s", tentativo, TENTATIVI_ESTRAZIONE, errore)
    assert errore is not None
    raise errore


def riassunto(id_annuncio: str, e: Estrazione) -> str:
    """Quello che l'agente legge dopo il tool: breve, i dati completi restano nell'artifact."""
    ral = f"{e.ral_min_annua_eur}-{e.ral_max_annua_eur} EUR" if e.ral_min_annua_eur else "non indicata"
    return (f"Estrazione completata per {id_annuncio}: pertinenza_ai={e.pertinenza_ai}, seniority={e.seniority}, "
            f"anni_esperienza_min={e.anni_esperienza_min}, contratto={e.tipo_contratto}, modalita={e.modalita}, "
            f"ral={ral}.")


@tool(response_format="content_and_artifact")
def estrazione_feature(id_annuncio: str, runtime: ToolRuntime[Contesto]) -> tuple[str, Estrazione | None]:
    """Passo 2a: legge la descrizione dell'annuncio con questo id ed estrae seniority, anni di esperienza,
    contratto, modalità, RAL, competenze richieste e gradite, pertinenza con l'AI.

    Args:
        id_annuncio: l'id dell'annuncio, esattamente come indicato nel messaggio (es. "li-4499778326").
    """
    ctx = runtime.context
    annuncio = ctx.annunci.get(id_annuncio)
    if annuncio is None:
        return f"Errore: nessun annuncio con id {id_annuncio!r}. Id disponibili: {', '.join(ctx.annunci)}.", None
    if not annuncio.descrizione:
        return f"Errore: l'annuncio {id_annuncio} non ha la descrizione, non si può estrarre nulla.", None
    e = estrai_campi(ctx.llm_estrazione, messaggi_estrazione(annuncio, ctx.max_caratteri))
    return riassunto(id_annuncio, e), e


TOOLS = [estrazione_feature]
