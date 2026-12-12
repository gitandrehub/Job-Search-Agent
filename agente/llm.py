"""Modello DeepSeek e LangSmith, configurati da config.yaml e dal file .env."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import dotenv_values
from langchain_core.language_models import BaseChatModel
from langchain_deepseek import ChatDeepSeek


def leggi_env(percorso: Path) -> dict[str, str]:
    """Le chiavi del file .env, senza metterle nelle variabili d'ambiente del processo."""
    return {k: v for k, v in dotenv_values(percorso).items() if v is not None}


def crea_llm(cfg: dict, env: dict[str, str]) -> BaseChatModel:
    """Il modello della sezione `llm` di config.yaml.

    `request_extra` (es. il livello di ragionamento) va nel corpo della richiesta così com'è: sono parametri
    dell'API DeepSeek, non di LangChain.
    """
    c = cfg["llm"]
    chiave = env.get(c["api_key_env"])
    if not chiave:
        raise RuntimeError(f"manca {c['api_key_env']} nel file .env")
    return ChatDeepSeek(
        model=c["model"],
        base_url=c["base_url"],
        api_key=chiave,
        temperature=c.get("temperature", 0.2),
        max_tokens=c.get("max_tokens", 8000),   # include i token di ragionamento
        timeout=c.get("timeout_s", 120),
        max_retries=c.get("max_retries", 3),
        extra_body=c.get("request_extra") or None,
    )


def configura_langsmith(cfg: dict, env: dict[str, str]) -> None:
    """Imposta le variabili d'ambiente che LangChain legge per mandare le tracce a LangSmith.

    Il tracing è spento se la sezione manca: le tracce gratuite sono poche e si accendono solo quando servono.
    """
    c = cfg.get("langsmith") or {}
    acceso = bool(c.get("tracing", False))
    os.environ["LANGSMITH_TRACING"] = "true" if acceso else "false"
    if not acceso:
        return
    chiave = env.get(c.get("api_key_env", "langsmith_api"))
    if not chiave:
        raise RuntimeError(f"tracing LangSmith acceso ma manca {c.get('api_key_env', 'langsmith_api')} nel file .env")
    os.environ["LANGSMITH_API_KEY"] = chiave
    os.environ["LANGSMITH_PROJECT"] = c.get("progetto", "job_search")
