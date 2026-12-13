"""Pre-filtro del passo 1, prima di aprire le pagine LinkedIn e prima del modello.

Cosa fa: scarta gli annunci con il titolo escluso (`title_exclude`) e quelli fuori zona; la località conta solo per le
ricerche non remote.

A cosa serve: non spendere richieste a LinkedIn né chiamate al modello per annunci che non interessano.
"""

from __future__ import annotations

import re

from scraping.job_posting import Annuncio


def motivo_scarto(annuncio: Annuncio, filtri: dict) -> str | None:
    if re.search(filtri["title_exclude"], annuncio.titolo, re.IGNORECASE):
        return "titolo"
    localita = annuncio.localita.lower()
    if not annuncio.ricerca_remota and not any(zona in localita for zona in filtri["allowed_locations"]):
        return "località fuori zona"
    return None
