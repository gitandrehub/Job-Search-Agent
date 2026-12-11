"""Pre-filtro: scarta subito gli annunci che non interessano, prima di aprire le pagine LinkedIn."""

from __future__ import annotations

import re

from scraping.annuncio import Annuncio


def motivo_scarto(annuncio: Annuncio, filtri: dict) -> str | None:
    """Perché l'annuncio va scartato, o None se passa. Stessa logica del vecchio `pre_filter`.

    `filtri` è la sezione `filters` di config.yaml. La località conta solo per le ricerche non remote: in quelle
    remote l'azienda può stare ovunque. Una località vuota non contiene nessuna zona ammessa, quindi è fuori zona.
    """
    if re.search(filtri["title_exclude"], annuncio.titolo, re.IGNORECASE):
        return "titolo"
    localita = annuncio.localita.lower()
    if not annuncio.ricerca_remota and not any(zona in localita for zona in filtri["allowed_locations"]):
        return "località fuori zona"
    return None
