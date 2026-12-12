"""L'agente: system prompt con i passi da fare, tool di `agente/tools.py`, una esecuzione per annuncio."""

from __future__ import annotations

from langchain.agents import create_agent
from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage, ToolMessage

from agente.schema import Estrazione
from agente.tools import TOOLS, Contesto
from scraping.annuncio import Annuncio

# Tetto ai passi del grafo per annuncio: oggi ne bastano 3 (agente, tool, agente); evita giri senza fine e costi.
LIMITE_PASSI = 10

SYSTEM_PROMPT = """Sei l'assistente di un candidato che cerca lavoro come AI Engineer o Machine Learning Engineer.
Ricevi un annuncio di lavoro alla volta (id, titolo, azienda, località) e lo prepari per la valutazione seguendo i
passi qui sotto, nell'ordine, ognuno con il suo tool. Non leggi tu la descrizione dell'annuncio: la leggono i tool,
a cui passi l'id esattamente come lo ricevi.

Passi:
1. Estrazione dei dati dall'annuncio: chiama `estrazione_feature` con l'id dell'annuncio.

Quando hai fatto tutti i passi rispondi con una sola riga: "fatto" e l'id dell'annuncio.
Se un tool risponde con un errore, non riprovare: rispondi con l'errore."""


def crea_agente(llm: BaseChatModel, tools: list | None = None):
    """L'agente LangGraph di `create_agent`, con gli annunci passati come contesto di esecuzione."""
    return create_agent(model=llm, tools=TOOLS if tools is None else tools, system_prompt=SYSTEM_PROMPT,
                        context_schema=Contesto)


def messaggio_annuncio(annuncio: Annuncio) -> HumanMessage:
    """Quello che l'agente vede dell'annuncio: niente descrizione, che resta nel contesto per i tool."""
    return HumanMessage(f"Annuncio id: {annuncio.id}\nTitolo: {annuncio.titolo}\nAzienda: {annuncio.azienda}\n"
                        f"Località: {annuncio.localita}")


def estrai(agente, annuncio: Annuncio, contesto: Contesto,
           callbacks: list[BaseCallbackHandler] | None = None) -> Estrazione | None:
    """Lancia l'agente su un annuncio e restituisce l'`Estrazione` del tool, o None se il tool non l'ha prodotta
    (non chiamato, id sbagliato, annuncio senza descrizione)."""
    risultato = agente.invoke(
        {"messages": [messaggio_annuncio(annuncio)]},
        config={"callbacks": callbacks or [], "recursion_limit": LIMITE_PASSI, "run_name": f"annuncio {annuncio.id}"},
        context=contesto,
    )
    estrazioni = [m.artifact for m in risultato["messages"]
                  if isinstance(m, ToolMessage) and m.name == "estrazione_feature" and isinstance(m.artifact, Estrazione)]
    return estrazioni[-1] if estrazioni else None
