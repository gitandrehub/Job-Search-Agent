import os
from pathlib import Path

import pytest

from agente.llm import configura_langsmith, crea_llm, leggi_env

CFG = {"llm": {"base_url": "https://api.deepseek.com", "model": "deepseek-flash", "api_key_env": "deepseek_api",
               "request_extra": {"reasoning_effort": "low"}, "max_tokens": 8000, "timeout_s": 120}}


@pytest.fixture(autouse=True)
def ambiente_pulito(monkeypatch: pytest.MonkeyPatch) -> None:
    """I test toccano le variabili di LangSmith: ognuno parte senza."""
    for nome in ("LANGSMITH_TRACING", "LANGSMITH_API_KEY", "LANGSMITH_PROJECT"):
        monkeypatch.delenv(nome, raising=False)


def test_crea_llm_senza_chiave_da_errore() -> None:
    with pytest.raises(RuntimeError, match="deepseek_api"):
        crea_llm(CFG, {})


def test_crea_llm_usa_modello_e_url_della_config() -> None:
    llm = crea_llm(CFG, {"deepseek_api": "chiave-finta"})
    assert llm.model_name == "deepseek-flash"
    assert llm.api_base == "https://api.deepseek.com"
    assert llm.extra_body == {"reasoning_effort": "low"}
    assert llm.max_tokens == 8000


def test_langsmith_spento_di_default() -> None:
    configura_langsmith({}, {"langsmith_api": "chiave"})
    assert os.environ["LANGSMITH_TRACING"] == "false"
    assert "LANGSMITH_API_KEY" not in os.environ


def test_langsmith_acceso_da_config_imposta_chiave_e_progetto() -> None:
    cfg = {"langsmith": {"tracing": True, "progetto": "prova", "api_key_env": "langsmith_api"}}
    configura_langsmith(cfg, {"langsmith_api": "chiave"})
    assert os.environ["LANGSMITH_TRACING"] == "true"
    assert os.environ["LANGSMITH_API_KEY"] == "chiave"
    assert os.environ["LANGSMITH_PROJECT"] == "prova"


def test_langsmith_acceso_senza_chiave_da_errore() -> None:
    with pytest.raises(RuntimeError, match="langsmith_api"):
        configura_langsmith({"langsmith": {"tracing": True}}, {})


def test_leggi_env_non_tocca_le_variabili_del_processo(tmp_path: Path) -> None:
    file_env = tmp_path / ".env"
    file_env.write_text("chiave_di_prova_xyz=123\n", encoding="utf-8")
    assert leggi_env(file_env) == {"chiave_di_prova_xyz": "123"}
    assert "chiave_di_prova_xyz" not in os.environ
