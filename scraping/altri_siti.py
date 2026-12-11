"""Ricerca su Indeed e Glassdoor: la descrizione arriva già con la ricerca."""

from __future__ import annotations

import logging
import random
import time
from collections.abc import Callable

import pandas as pd
from jobspy import scrape_jobs

from scraping.annuncio import Annuncio

log = logging.getLogger(__name__)

NOMI_SITI = {"indeed": "Indeed", "glassdoor": "Glassdoor"}


def _testo(valore: object) -> str:
    """Le celle vuote del DataFrame di JobSpy sono None o NaN: nel JSON diventano stringa vuota."""
    return valore if isinstance(valore, str) else ""


def _data(valore: object) -> str | None:
    """Data in formato ISO, None se manca (NaN e NaT non sono JSON valido)."""
    if valore is None or not hasattr(valore, "isoformat") or pd.isna(valore):
        return None
    return valore.isoformat()


def cerca_altri_siti(
    cfg: dict,
    ore: int,
    scrape: Callable[..., pd.DataFrame] = scrape_jobs,
    dormi: Callable[[float], None] = time.sleep,
) -> list[Annuncio]:
    """Una chiamata a JobSpy per ogni sito e ricerca di `cfg["other_sites"]`.

    Se un sito o una ricerca va in errore si passa alla successiva: un sito che non risponde non ferma gli altri.
    `scrape` e `dormi` sono argomenti per poterli sostituire nei test.
    """
    o = cfg.get("other_sites") or {}
    parole = o.get("keywords") or cfg["linkedin"]["keywords"]
    tempo_pieno = bool(cfg["linkedin"].get("full_time_only"))
    visti: set[str] = set()
    annunci: list[Annuncio] = []
    for sito in o.get("sites", []):
        for s in o.get("searches", []):
            remota = bool(s.get("remote"))
            etichetta = f"{NOMI_SITI[sito]} {s.get('location') or s['country']}{' remoto' if remota else ''}"
            try:
                df = scrape(
                    site_name=[sito], search_term=parole, location=s.get("location"),
                    country_indeed=s["country"], distance=s.get("distance", 50), is_remote=remota,
                    job_type="fulltime" if tempo_pieno else None,
                    results_wanted=o.get("results_per_query", 50), hours_old=ore,
                    fetch_description=True, verbose=0,
                )
            except Exception as e:
                log.warning("  %-34s errore: %s", etichetta, e)
                continue
            nuovi = 0
            for r in df.to_dict("records"):
                if r["id"] in visti:
                    continue
                visti.add(r["id"])
                nuovi += 1
                annunci.append(Annuncio(
                    id=r["id"], sito=NOMI_SITI[sito], url=r["job_url"], titolo=_testo(r.get("title")),
                    azienda=_testo(r.get("company")), localita=_testo(r.get("location")),
                    data_pubblicazione=_data(r.get("date_posted")), ricerca_remota=remota,
                    descrizione=_testo(r.get("description")),
                ))
            log.info("  %-34s %3d trovati, %3d nuovi", etichetta, len(df), nuovi)
            dormi(random.uniform(1, 3))
    return annunci
