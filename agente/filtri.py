"""Regole deterministiche dopo l'estrazione: filtri di scarto (il vecchio `post_filter`), zona e bonus sullo score.

`filtri` è la sezione `filters` di config.yaml, `scoring` la sezione `scoring`.
"""

from __future__ import annotations

import re

from agente.schema import Estrazione
from scraping.annuncio import Annuncio

# Il modello a volte inventa il contratto: lo si crede solo se la parola è nell'annuncio.
PAROLE_CONTRATTO = {"apprendistato": r"apprendist", "stage": r"\bstage\b|stagist|tirocin|internship"}


def contratto_nel_testo(annuncio: Annuncio, contratto: str) -> bool:
    """Vero se il contratto è scritto nel titolo o nella descrizione (o se non c'è una parola da cercare)."""
    pattern = PAROLE_CONTRATTO.get(contratto)
    testo = f"{annuncio.titolo}\n{annuncio.descrizione or ''}"
    return pattern is None or re.search(pattern, testo, re.I) is not None


def localita_ammessa(annuncio: Annuncio, filtri: dict) -> bool:
    localita = annuncio.localita.lower()
    return any(zona in localita for zona in filtri["allowed_locations"])


def motivo_scarto_estrazione(annuncio: Annuncio, e: Estrazione, filtri: dict) -> str | None:
    """Perché l'annuncio va scartato dopo l'estrazione, o None se passa al passo 3."""
    if e.lingua_annuncio in filtri["lingue_escluse"]:   # il candidato non si candida in queste lingue
        return f"annuncio in {e.lingua_annuncio.lower()}"
    if e.pertinenza_ai == "assente":
        return "non legato all'AI"
    anni = e.anni_esperienza_min
    if anni is not None and anni > filtri["max_years_required"]:
        return f"esperienza richiesta {anni}+ anni"
    if anni is None and e.seniority == "senior":   # gli anni espliciti contano più della stima
        return "seniority senior"
    if e.tipo_contratto in filtri["contract_exclude"] and contratto_nel_testo(annuncio, e.tipo_contratto):
        return f"contratto: {e.tipo_contratto}"
    # un range che arriva al minimo (es. 27-30K con minimo 28K) va bene: conta il massimo
    ral = e.ral_max_annua_eur or e.ral_min_annua_eur
    if ral is not None and 0 < ral < filtri["min_ral_eur"]:
        return f"RAL fino a {ral} < {filtri['min_ral_eur']}"
    if annuncio.ricerca_remota and not localita_ammessa(annuncio, filtri) and e.modalita != "Remoto":
        return "non remoto e fuori zona"
    return None


def in_svizzera(annuncio: Annuncio, scoring: dict) -> bool:
    """Dalle `swiss_words` nella località, non dalla zona: "Ticino/Como" comprende Como, che è in Italia."""
    localita = annuncio.localita.lower()
    return any(parola in localita for parola in scoring["swiss_words"])


def zona(annuncio: Annuncio, e: Estrazione, filtri: dict, scoring: dict) -> str:
    """"Ticino/Como", "Svizzera", "Remoto" (remoto e fuori dalle zone ammesse) o "Italia": la chiave di `zone_bonus`."""
    localita = annuncio.localita.lower()
    if any(parola in localita for parola in scoring["priority_zone_words"]):
        return "Ticino/Como"
    if in_svizzera(annuncio, scoring):
        return "Svizzera"
    if e.modalita == "Remoto" and not localita_ammessa(annuncio, filtri):
        return "Remoto"
    return "Italia"


def bonus(annuncio: Annuncio, e: Estrazione, zona_annuncio: str, scoring: dict) -> int:
    """I bonus di config.yaml, sommati: zona e, solo in Svizzera, lingua dell'annuncio."""
    punti = scoring.get("zone_bonus", {}).get(zona_annuncio, 0)
    if in_svizzera(annuncio, scoring):
        punti += scoring.get("swiss_language_bonus", {}).get(e.lingua_annuncio, 0)
    return punti
