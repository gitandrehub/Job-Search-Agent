"""Le tracce dell'agente in un file di log, al posto di LangSmith finché il tracing è spento.

È un callback di LangChain: riceve gli stessi eventi che riceverebbe LangSmith (chiamate al modello e ai tool),
anche quelli del modello chiamato dentro un tool, perché LangChain passa i callback alle chiamate figlie.
"""

from __future__ import annotations

import json
import logging
from typing import Any
from uuid import UUID

from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGenerationChunk, GenerationChunk, LLMResult


def _json(dati: object) -> str:
    return json.dumps(dati, ensure_ascii=False, indent=2, default=str)


def _messaggio(m: BaseMessage) -> str:
    """Un messaggio come si vedrebbe su LangSmith: ruolo, testo, tool chiamati, ragionamento."""
    righe = [f"[{m.type}] {m.content if isinstance(m.content, str) else _json(m.content)}"]
    if isinstance(m, AIMessage) and m.tool_calls:
        righe.append(f"  tool_calls: {_json(m.tool_calls)}")
    ragionamento = m.additional_kwargs.get("reasoning_content")
    if ragionamento:
        righe.append(f"  ragionamento: {ragionamento}")
    return "\n".join(righe)


class LogTracce(BaseCallbackHandler):
    """Scrive su `logger` ogni chiamata al modello (messaggi, risposta, token) e ai tool (argomenti, risultato).

    `nodo` è il nodo del grafo LangGraph da cui parte la chiamata: `model` per l'agente, `tools` per il modello
    chiamato dentro un tool.
    """

    def __init__(self, logger: logging.Logger) -> None:
        self.log = logger

    def on_chat_model_start(self, serialized: dict[str, Any], messages: list[list[BaseMessage]], *, run_id: UUID,
                            parent_run_id: UUID | None = None, metadata: dict[str, Any] | None = None,
                            **kwargs: Any) -> None:
        nodo = (metadata or {}).get("langgraph_node", "-")
        testo = "\n".join(_messaggio(m) for m in messages[0])
        self.log.info("▶ MODELLO (nodo %s, run %s) messaggi in ingresso:\n%s", nodo, str(run_id)[-8:], testo)

    def on_llm_end(self, response: LLMResult, *, run_id: UUID, **kwargs: Any) -> None:
        for gen in (g for lista in response.generations for g in lista):
            messaggio = getattr(gen, "message", None)
            if messaggio is None:
                self.log.info("◀ MODELLO (run %s) risposta:\n%s", str(run_id)[-8:], gen.text)
                continue
            token = getattr(messaggio, "usage_metadata", None)
            self.log.info("◀ MODELLO (run %s) risposta:\n%s\n  token: %s", str(run_id)[-8:], _messaggio(messaggio),
                          _json(token) if token else "n/d")

    def on_llm_error(self, error: BaseException, *, run_id: UUID, **kwargs: Any) -> None:
        self.log.error("✖ MODELLO (run %s) errore: %r", str(run_id)[-8:], error)

    def on_llm_new_token(self, token: str, *, chunk: GenerationChunk | ChatGenerationChunk | None = None,
                         **kwargs: Any) -> None:
        """Lo streaming non si usa: niente da scrivere token per token."""

    def on_tool_start(self, serialized: dict[str, Any], input_str: str, *, run_id: UUID,
                      inputs: dict[str, Any] | None = None, **kwargs: Any) -> None:
        nome = (serialized or {}).get("name", "?")
        argomenti = {k: v for k, v in (inputs or {}).items() if k != "runtime"}   # il runtime è enorme e non dice nulla
        self.log.info("▶ TOOL %s (run %s) argomenti: %s", nome, str(run_id)[-8:], _json(argomenti or input_str))

    def on_tool_end(self, output: Any, *, run_id: UUID, **kwargs: Any) -> None:
        contenuto = getattr(output, "content", output)
        artifact = getattr(output, "artifact", None)
        dati = artifact.model_dump() if hasattr(artifact, "model_dump") else artifact
        self.log.info("◀ TOOL (run %s) risultato per l'agente: %s%s", str(run_id)[-8:], contenuto,
                      f"\n  artifact:\n{_json(dati)}" if dati is not None else "")

    def on_tool_error(self, error: BaseException, *, run_id: UUID, **kwargs: Any) -> None:
        self.log.error("✖ TOOL (run %s) errore: %r", str(run_id)[-8:], error)
