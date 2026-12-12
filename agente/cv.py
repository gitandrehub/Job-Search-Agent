"""Il CV completo come lo legge il modello: il file YAML master senza contatti e link."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import yaml

# Quello che non deve mai arrivare all'API: se resta qualcosa che gli somiglia, meglio fermarsi che mandarlo.
DATI_PERSONALI = re.compile(r"https?://|www\.|[\w.+-]+@[\w-]+\.\w+")


def _senza_link(dati: Any) -> Any:
    """Toglie le chiavi `link` a ogni livello (progetti, pubblicazioni…)."""
    if isinstance(dati, dict):
        return {k: _senza_link(v) for k, v in dati.items() if k != "link"}
    if isinstance(dati, list):
        return [_senza_link(v) for v in dati]
    return dati


def leggi_cv(percorso: Path) -> str:
    """Il CV completo in testo YAML, senza la sezione `contatti` e senza i campi `link`.

    Le regole di CLAUDE.md vogliono il CV all'LLM senza telefono, email e link: oltre a togliere le chiavi note,
    il testo finale si controlla con una regex e, se contiene ancora un URL o un'email, si solleva un errore.
    """
    dati = yaml.safe_load(percorso.read_text(encoding="utf-8")) or {}
    dati.pop("contatti", None)
    testo = yaml.safe_dump(_senza_link(dati), allow_unicode=True, sort_keys=False, width=120)
    if (trovato := DATI_PERSONALI.search(testo)) is not None:
        raise ValueError(f"il CV per il modello contiene ancora un link o un'email: {trovato.group(0)!r}")
    return testo
