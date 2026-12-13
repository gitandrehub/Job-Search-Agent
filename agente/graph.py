"""Il grafo LangGraph dei passi 2a → 3 → 5 → 6.

    START → estrai ─┬─ scartato ──────────────────────────→ END
                    └─ da valutare → valuta ─┬─ score ≥ soglia → lettera → notion → END
                                             └─ score < soglia ─────────→ notion → END

Cosa fa: costruisce il grafo (i nodi sono in `nodes.py`; gli archi scelgono il nodo successivo senza chiamare il
modello), crea il checkpoint su SQLite e fa passare un annuncio per il grafo.

A cosa serve: con il checkpoint un annuncio finito in errore riparte dal nodo fallito, anche dopo un riavvio; a fine
giro il checkpoint dell'annuncio si cancella. La connessione SQLite è una sola, condivisa dai lavoratori: `SqliteSaver`
la protegge con un lock.
"""

from __future__ import annotations

import logging
import sqlite3
from pathlib import Path

from langchain_core.callbacks import BaseCallbackHandler
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.runtime import Runtime

from agente.nodes import Contesto, estrai, lettera, notion, valuta
from agente.schema import TIPI_CHECKPOINT, Stato
from scraping.job_posting import Annuncio

log = logging.getLogger(__name__)


def dopo_estrazione(s: Stato) -> str:
    return END if s.motivo_scarto else "valuta"


def dopo_valutazione(s: Stato, runtime: Runtime[Contesto]) -> str:
    assert s.punteggio is not None
    return "lettera" if s.punteggio.score >= runtime.context.lettera["soglia_score"] else "notion"


def crea_checkpointer(percorso: Path) -> SqliteSaver:
    percorso.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(percorso, check_same_thread=False)
    return SqliteSaver(conn, serde=JsonPlusSerializer(allowed_msgpack_modules=TIPI_CHECKPOINT))


def crea_grafo(checkpointer: SqliteSaver | None = None) -> CompiledStateGraph:
    g = StateGraph(Stato, context_schema=Contesto)
    g.add_node("estrai", estrai)
    g.add_node("valuta", valuta)
    g.add_node("lettera", lettera)
    g.add_node("notion", notion)
    g.add_edge(START, "estrai")
    g.add_conditional_edges("estrai", dopo_estrazione, ["valuta", END])
    g.add_conditional_edges("valuta", dopo_valutazione, ["lettera", "notion"])
    g.add_edge("lettera", "notion")
    g.add_edge("notion", END)
    return g.compile(checkpointer=checkpointer)


def elabora(grafo: CompiledStateGraph, annuncio: Annuncio, contesto: Contesto,
            callbacks: list[BaseCallbackHandler] | None = None) -> Stato:
    config = {"callbacks": callbacks or [], "run_name": f"annuncio {annuncio.id}",
              "configurable": {"thread_id": annuncio.id}}
    ingresso: Stato | None = Stato(annuncio=annuncio)
    checkpointer = grafo.checkpointer
    if checkpointer:
        if da_fare := grafo.get_state(config).next:
            log.info("Ripresa di %s dal nodo %s", annuncio.id, ", ".join(da_fare))
            ingresso = None
        else:
            checkpointer.delete_thread(annuncio.id)
    stato = Stato.model_validate(grafo.invoke(ingresso, config=config, context=contesto))
    if checkpointer:
        checkpointer.delete_thread(annuncio.id)
    return stato
