"""Lettura del CV completo per il modello.

Cosa fa: legge il CV master in YAML, toglie la sezione `contatti` e ogni campo `link`, e si ferma con un errore se nel
testo resta un URL o un'email.

A cosa serve: il CV arriva all'API dell'LLM senza telefono, email e link.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import yaml

DATI_PERSONALI = re.compile(r"https?://|www\.|[\w.+-]+@[\w-]+\.\w+")


def _senza_link(dati: Any) -> Any:
    if isinstance(dati, dict):
        return {k: _senza_link(v) for k, v in dati.items() if k != "link"}
    if isinstance(dati, list):
        return [_senza_link(v) for v in dati]
    return dati


def leggi_cv(percorso: Path) -> str:
    dati = yaml.safe_load(percorso.read_text(encoding="utf-8")) or {}
    dati.pop("contatti", None)
    testo = yaml.safe_dump(_senza_link(dati), allow_unicode=True, sort_keys=False, width=120)
    if (trovato := DATI_PERSONALI.search(testo)) is not None:
        raise ValueError(f"il CV per il modello contiene ancora un link o un'email: {trovato.group(0)!r}")
    return testo
