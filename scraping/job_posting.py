"""L'annuncio di lavoro e la chiave per riconoscerlo su siti diversi.

Cosa fa: `Annuncio` è un annuncio come finisce nel file del giorno e in coda (l'id ha il prefisso del sito; la
descrizione è None finché la pagina LinkedIn non è scaricata). `chiave` unisce titolo e prima parola dell'azienda,
perché i siti scrivono la stessa azienda in modi diversi.

A cosa serve: è il tipo che passa dallo scraping all'agente; la chiave serve a togliere i duplicati e i già visti.
"""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass
class Annuncio:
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
    return re.sub(r"[^a-z0-9]", "", re.sub(r"\(.*?\)", "", (testo or "").lower()))


def chiave(titolo: str, azienda: str) -> str:
    prima_parola = ((azienda or "").lower().split() or [""])[0]
    return f"k:{_normalizza(titolo)}|{_normalizza(prima_parola)}"
