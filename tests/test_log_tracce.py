from __future__ import annotations

import logging
from uuid import uuid4

import pytest
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, LLMResult

from agente.agente import crea_agente, estrai
from agente.log_tracce import LogTracce
from agente.schema import Estrazione
from tests.test_agente import AgenteFinto, chiama_tool, contesto
from tests.test_schema import VALIDA
from tests.test_tools import LlmFinto, annuncio

LOGGER = logging.getLogger("test_tracce")


@pytest.fixture
def tracce(caplog: pytest.LogCaptureFixture) -> LogTracce:
    caplog.set_level(logging.INFO, logger="test_tracce")
    return LogTracce(LOGGER)


def test_scrive_messaggi_e_risposta_del_modello(tracce: LogTracce, caplog: pytest.LogCaptureFixture) -> None:
    run = uuid4()
    tracce.on_chat_model_start({}, [[SystemMessage("sei un assistente"), HumanMessage("annuncio in-1")]], run_id=run,
                               metadata={"langgraph_node": "model"})
    risposta = AIMessage("fatto in-1", additional_kwargs={"reasoning_content": "devo chiamare il tool"})
    tracce.on_llm_end(LLMResult(generations=[[ChatGeneration(message=risposta)]]), run_id=run)
    assert "nodo model" in caplog.text
    assert "[system] sei un assistente" in caplog.text and "[human] annuncio in-1" in caplog.text
    assert "[ai] fatto in-1" in caplog.text and "devo chiamare il tool" in caplog.text


def test_scrive_i_token_usati(tracce: LogTracce, caplog: pytest.LogCaptureFixture) -> None:
    risposta = AIMessage("ok", usage_metadata={"input_tokens": 41, "output_tokens": 12, "total_tokens": 53})
    tracce.on_llm_end(LLMResult(generations=[[ChatGeneration(message=risposta)]]), run_id=uuid4())
    assert '"input_tokens": 41' in caplog.text


def test_scrive_argomenti_e_risultato_del_tool(tracce: LogTracce, caplog: pytest.LogCaptureFixture) -> None:
    run = uuid4()
    tracce.on_tool_start({"name": "estrazione_feature"}, "", run_id=run,
                         inputs={"id_annuncio": "in-1", "runtime": object()})
    uscita = ToolMessage("Estrazione completata per in-1", tool_call_id="c1",
                         artifact=Estrazione.model_validate(VALIDA))
    tracce.on_tool_end(uscita, run_id=run)
    assert "TOOL estrazione_feature" in caplog.text and '"id_annuncio": "in-1"' in caplog.text
    assert "runtime" not in caplog.text
    assert "Estrazione completata per in-1" in caplog.text and '"anni_esperienza_min": 2' in caplog.text


def test_scrive_l_errore_del_tool(tracce: LogTracce, caplog: pytest.LogCaptureFixture) -> None:
    tracce.on_tool_error(RuntimeError("DeepSeek non risponde"), run_id=uuid4())
    assert "DeepSeek non risponde" in caplog.text


def test_agente_completo_scrive_le_chiamate_all_agente_e_il_tool(tracce: LogTracce,
                                                                     caplog: pytest.LogCaptureFixture) -> None:
    """Il callback dato a `estrai` riceve gli eventi del grafo (il modello vero dentro il tool si vede al task 6)."""
    agente = crea_agente(AgenteFinto(messages=iter([chiama_tool("in-1"), AIMessage("fatto in-1")])))
    estrai(agente, annuncio(), contesto(LlmFinto([VALIDA])), callbacks=[tracce])
    assert caplog.text.count("▶ MODELLO (nodo model") == 2
    assert "▶ TOOL estrazione_feature" in caplog.text
