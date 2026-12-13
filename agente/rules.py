"""Regole deterministiche dopo l'estrazione (passi 2a e 3).

Cosa fa: decide se scartare l'annuncio (lingua, AI assente, anni di esperienza, seniority, contratto, RAL, non remoto e
fuori zona), calcola la zona (Ticino/Como, Svizzera, Remoto, Italia) e i bonus sullo score da config.yaml.

A cosa serve: queste decisioni le prende il codice, non il modello. Un contratto di stage o apprendistato si crede solo
se la parola è davvero nell'annuncio, perché a volte il modello lo inventa.
"""

from __future__ import annotations

import re

from agente.schema import Estrazione
from scraping.job_posting import Annuncio

PAROLE_CONTRATTO = {"apprendistato": r"apprendist", "stage": r"\bstage\b|stagist|tirocin|internship"}


def contratto_nel_testo(annuncio: Annuncio, contratto: str) -> bool:
    pattern = PAROLE_CONTRATTO.get(contratto)
    testo = f"{annuncio.titolo}\n{annuncio.descrizione or ''}"
    return pattern is None or re.search(pattern, testo, re.I) is not None


def localita_ammessa(annuncio: Annuncio, filtri: dict) -> bool:
    localita = annuncio.localita.lower()
    return any(zona in localita for zona in filtri["allowed_locations"])


def motivo_scarto_estrazione(annuncio: Annuncio, e: Estrazione, filtri: dict) -> str | None:
    if e.lingua_annuncio in filtri["lingue_escluse"]:
        return f"annuncio in {e.lingua_annuncio.lower()}"
    if e.pertinenza_ai == "assente":
        return "non legato all'AI"
    anni = e.anni_esperienza_min
    if anni is not None and anni > filtri["max_years_required"]:
        return f"esperienza richiesta {anni}+ anni"
    if anni is None and e.seniority == "senior":
        return "seniority senior"
    if e.tipo_contratto in filtri["contract_exclude"] and contratto_nel_testo(annuncio, e.tipo_contratto):
        return f"contratto: {e.tipo_contratto}"
    ral = e.ral_max_annua_eur or e.ral_min_annua_eur
    if ral is not None and 0 < ral < filtri["min_ral_eur"]:
        return f"RAL fino a {ral} < {filtri['min_ral_eur']}"
    if annuncio.ricerca_remota and not localita_ammessa(annuncio, filtri) and e.modalita != "Remoto":
        return "non remoto e fuori zona"
    return None


def in_svizzera(annuncio: Annuncio, scoring: dict) -> bool:
    localita = annuncio.localita.lower()
    return any(parola in localita for parola in scoring["swiss_words"])


def zona(annuncio: Annuncio, e: Estrazione, filtri: dict, scoring: dict) -> str:
    localita = annuncio.localita.lower()
    if any(parola in localita for parola in scoring["priority_zone_words"]):
        return "Ticino/Como"
    if in_svizzera(annuncio, scoring):
        return "Svizzera"
    if e.modalita == "Remoto" and not localita_ammessa(annuncio, filtri):
        return "Remoto"
    return "Italia"


def bonus(annuncio: Annuncio, e: Estrazione, zona_annuncio: str, scoring: dict) -> int:
    punti = scoring.get("zone_bonus", {}).get(zona_annuncio, 0)
    if in_svizzera(annuncio, scoring):
        punti += scoring.get("swiss_language_bonus", {}).get(e.lingua_annuncio, 0)
    return punti
