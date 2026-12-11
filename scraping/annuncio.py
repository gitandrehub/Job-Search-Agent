"""Come è fatto un annuncio e come si riconosce lo stesso annuncio su siti diversi."""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass
class Annuncio:
    """Un annuncio come finisce nel file del giorno.

    `id` è quello dato da JobSpy, con il prefisso del sito (`li-…`, `in-…`, `gd-…`): non si confonde tra siti.
    `descrizione` è None finché la pagina LinkedIn non è stata scaricata.
    `id_visto` è l'id della prima volta in cui l'annuncio è stato visto: serve a ritrovare la sua pagina Notion.
    """

    id: str
    sito: str
    url: str
    titolo: str
    azienda: str
    localita: str
    data_pubblicazione: str | None
    ricerca_remota: bool
    descrizione: str | None
    gia_visto: bool = False
    id_visto: str | None = None


def _normalizza(testo: str) -> str:
    """Minuscolo, senza testo tra parentesi ("(m/f)") e senza nulla che non sia lettera o cifra."""
    return re.sub(r"[^a-z0-9]", "", re.sub(r"\(.*?\)", "", (testo or "").lower()))


def chiave(titolo: str, azienda: str) -> str:
    """Chiave per riconoscere lo stesso annuncio su siti diversi: titolo + prima parola dell'azienda.

    Solo la prima parola, perché i siti scrivono la stessa azienda in modi diversi
    ("BIP" e "BIP - Business Integration Partners").
    """
    prima_parola = ((azienda or "").lower().split() or [""])[0]
    return f"k:{_normalizza(titolo)}|{_normalizza(prima_parola)}"
