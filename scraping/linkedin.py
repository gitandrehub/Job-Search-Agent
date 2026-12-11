"""Ricerca su LinkedIn: dalla ricerca arrivano titolo, azienda, località e id, ma non la descrizione."""

from __future__ import annotations

import logging
import random
import time
from collections.abc import Callable

from jobspy.linkedin import LinkedIn
from jobspy.model import ScraperInput

from scraping.annuncio import Annuncio

log = logging.getLogger(__name__)

TENTATIVI_429 = 4


class RicercaLinkedIn(LinkedIn):
    """Scraper LinkedIn di JobSpy con i filtri che JobSpy non passa (tempo pieno, remoto).

    `_search_params` è un metodo interno di JobSpy (1.4.1): un aggiornamento della libreria può romperlo.
    """

    def __init__(self) -> None:
        super().__init__()
        self.extra_params: dict[str, str] = {}

    def _search_params(self) -> dict[str, str | int]:
        return {**super()._search_params(), **self.extra_params}


def cerca_linkedin(
    cfg: dict,
    ore: int,
    scraper: RicercaLinkedIn,
    dormi: Callable[[float], None] = time.sleep,
) -> list[Annuncio]:
    """Una ricerca per zona di `cfg["linkedin"]["searches"]`; gli annunci escono con `descrizione=None`.

    Se LinkedIn limita le richieste (429) aspetta e riprende dalla pagina dove si era fermato (offset), fino a
    `TENTATIVI_429` volte. Un altro errore chiude quella ricerca e si passa alla successiva.
    """
    li = cfg["linkedin"]
    visti: set[str] = set()
    annunci: list[Annuncio] = []
    for s in li["searches"]:
        remota = bool(s.get("remote"))
        extra = {"f_JT": "F"} if li.get("full_time_only") else {}
        if remota:
            extra["f_WT"] = "2"
        scraper.extra_params = extra
        trovati: list = []
        for tentativo in range(1, TENTATIVI_429 + 1):
            scraper.error = None   # JobSpy non lo azzera da solo tra una chiamata e l'altra
            trovati += scraper.scrape(ScraperInput(
                site_name="linkedin", search_term=li["keywords"], location=s["location"],
                distance=s.get("distance"), hours_old=ore, offset=len(trovati),
                results_wanted=max(1, li["results_per_query"] - len(trovati)), verbose=0,
            ))
            if not (scraper.error and "429" in scraper.error) or tentativo == TENTATIVI_429:
                break
            attesa = 30 * tentativo + random.uniform(0, 15)
            log.info("  %-28s LinkedIn limita le richieste (429), riprendo tra %.0fs", s["location"], attesa)
            dormi(attesa)
        if scraper.error:
            log.warning("  %-28s errore: %s", s["location"], scraper.error)
        nuovi = 0
        for j in trovati:
            if j.id in visti:
                continue
            visti.add(j.id)
            nuovi += 1
            annunci.append(Annuncio(
                id=j.id, sito="LinkedIn", url=j.job_url, titolo=j.title, azienda=j.company or "",
                localita=j.location.display_location() if j.location else "",
                data_pubblicazione=j.date_posted.isoformat() if j.date_posted else None,
                ricerca_remota=remota, descrizione=None,
            ))
        log.info("  %-28s %3d trovati, %3d nuovi", s["location"], len(trovati), nuovi)
        dormi(random.uniform(*li["pause_between_requests_s"]))
    return annunci
