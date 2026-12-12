from __future__ import annotations

from typing import Any

from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from agente.agente import crea_agente, estrai, messaggio_annuncio
from agente.tools import Contesto
from tests.test_schema import VALIDA
from tests.test_tools import LlmFinto, annuncio


class AgenteFinto(GenericFakeChatModel):
    """Modello finto per l'agente: risponde con i messaggi dati, in ordine. `create_agent` lega i tool al
    modello: qui `bind_tools` non cambia niente."""

    def bind_tools(self, tools: Any, **kwargs: Any) -> AgenteFinto:
        return self


def chiama_tool(id_annuncio: str) -> AIMessage:
    return AIMessage("", tool_calls=[{"name": "estrazione_feature", "args": {"id_annuncio": id_annuncio},
                                      "id": "call_1", "type": "tool_call"}])


def contesto(llm_estrazione: LlmFinto) -> Contesto:
    a = annuncio()
    return Contesto(annunci={a.id: a}, llm_estrazione=llm_estrazione, max_caratteri=15000)


def test_estrai_restituisce_l_artifact_del_tool() -> None:
    agente = crea_agente(AgenteFinto(messages=iter([chiama_tool("in-1"), AIMessage("fatto in-1")])))
    e = estrai(agente, annuncio(), contesto(LlmFinto([VALIDA])))
    assert e is not None and e.competenze_obbligatorie == ["Python", "SQL", "Docker"]


def test_estrai_none_se_l_agente_non_chiama_il_tool() -> None:
    llm_estrazione = LlmFinto([])
    agente = crea_agente(AgenteFinto(messages=iter([AIMessage("non so cosa fare")])))
    assert estrai(agente, annuncio(), contesto(llm_estrazione)) is None
    assert llm_estrazione.messaggi == []


def test_estrai_none_se_l_agente_sbaglia_id() -> None:
    agente = crea_agente(AgenteFinto(messages=iter([chiama_tool("in-sbagliato"), AIMessage("errore")])))
    assert estrai(agente, annuncio(), contesto(LlmFinto([]))) is None


def test_messaggio_all_agente_contiene_id_e_titolo_ma_non_la_descrizione() -> None:
    testo = messaggio_annuncio(annuncio()).content
    assert "in-1" in testo and "AI Engineer" in testo
    assert "Cerchiamo" not in testo
