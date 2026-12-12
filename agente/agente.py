"""L'agente: system prompt con i passi da fare, tool di `agente/tools.py`, una esecuzione per annuncio."""

from __future__ import annotations

from dataclasses import dataclass

from langchain.agents import create_agent
from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage, ToolMessage

from agente.schema import Estrazione
from agente.tools import TOOLS, Contesto, Punteggio
from scraping.annuncio import Annuncio

# Tetto ai passi del grafo per annuncio: oggi ne bastano 5 (agente, tool, agente, tool, agente); evita giri senza
# fine e costi.
LIMITE_PASSI = 10

SYSTEM_PROMPT = """Sei l'assistente di un candidato che cerca lavoro come AI Engineer o Machine Learning Engineer.
Ricevi un annuncio di lavoro alla volta (id, titolo, azienda, località) e lo prepari per la valutazione seguendo i
passi qui sotto, nell'ordine, ognuno con il suo tool. Non leggi tu la descrizione dell'annuncio: la leggono i tool,
a cui passi l'id esattamente come lo ricevi.

Passi:
1. Estrazione dei dati dall'annuncio: chiama `estrazione_feature` con l'id dell'annuncio. Il risultato dice se
   l'annuncio è "da valutare" o "scartato" dai filtri.
2. Valutazione: solo se il passo 1 dice "da valutare", chiama `valutazione_annuncio` con l'id dell'annuncio. Se
   l'annuncio è scartato non chiamarlo: hai finito.

Quando hai fatto tutti i passi rispondi con una sola riga: "fatto" e l'id dell'annuncio.
Se un tool risponde con un errore, non riprovare: rispondi con l'errore."""


@dataclass
class EsitoAnnuncio:
    """Tutto quello che l'agente ha prodotto per un annuncio."""

    estrazione: Estrazione
    motivo_scarto: str | None     # None se l'annuncio ha passato i filtri
    punteggio: Punteggio | None   # None se scartato o se la valutazione non è stata fatta


def crea_agente(llm: BaseChatModel, tools: list | None = None):
    """L'agente LangGraph di `create_agent`, con gli annunci passati come contesto di esecuzione."""
    return create_agent(model=llm, tools=TOOLS if tools is None else tools, system_prompt=SYSTEM_PROMPT,
                        context_schema=Contesto)


def messaggio_annuncio(annuncio: Annuncio) -> HumanMessage:
    """Quello che l'agente vede dell'annuncio: niente descrizione, che resta nel contesto per i tool."""
    return HumanMessage(f"Annuncio id: {annuncio.id}\nTitolo: {annuncio.titolo}\nAzienda: {annuncio.azienda}\n"
                        f"Località: {annuncio.localita}")


def elabora(agente, annuncio: Annuncio, contesto: Contesto,
            callbacks: list[BaseCallbackHandler] | None = None) -> EsitoAnnuncio | None:
    """Lancia l'agente su un annuncio e restituisce estrazione, esito dei filtri e punteggio, o None se
    l'estrazione non c'è (tool non chiamato, id sbagliato, annuncio senza descrizione).

    L'estrazione e il motivo di scarto si prendono dal contesto, dove li ha scritti il tool; il punteggio
    dall'artifact di `valutazione_annuncio`.
    """
    risultato = agente.invoke(
        {"messages": [messaggio_annuncio(annuncio)]},
        config={"callbacks": callbacks or [], "recursion_limit": LIMITE_PASSI, "run_name": f"annuncio {annuncio.id}"},
        context=contesto,
    )
    esito = contesto.esiti.get(annuncio.id)
    if esito is None:
        return None
    punteggi = [m.artifact for m in risultato["messages"]
                if isinstance(m, ToolMessage) and m.name == "valutazione_annuncio" and isinstance(m.artifact, Punteggio)]
    return EsitoAnnuncio(estrazione=esito.estrazione, motivo_scarto=esito.motivo_scarto,
                         punteggio=punteggi[-1] if punteggi else None)
