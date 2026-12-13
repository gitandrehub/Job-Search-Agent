"""Client per l'API REST di Notion e contenuto della pagina di un annuncio (passo 6).

Cosa fa: tre chiamate (cerca un Job ID, crea una pagina nel database, aggiunge blocchi), ripetute su 429 e 5xx;
prepara i campi della pagina con i nomi del database "Job" e i blocchi della cover letter, dividendo i testi oltre i
2000 caratteri che Notion rifiuta.

A cosa serve: salvare ogni annuncio valutato su Notion senza creare doppioni. I messaggi d'errore non contengono mai la
chiave.
"""

from __future__ import annotations

import re
import time
from collections.abc import Callable
from datetime import date
from typing import TYPE_CHECKING, Any

import requests

if TYPE_CHECKING:
    from agente.schema import Estrazione, Punteggio
    from scraping.job_posting import Annuncio

URL_API = "https://api.notion.com/v1/"
VERSIONE_API = "2022-06-28"
TENTATIVI = 5
TIMEOUT_S = 30
MAX_TESTO = 2000


class ErroreNotion(RuntimeError):
    pass


class Notion:
    def __init__(self, token: str, database_id: str, sessione: Any = None,
                 attesa: Callable[[float], None] = time.sleep) -> None:
        self.database_id = database_id
        self._sessione = sessione or requests.Session()
        self._attesa = attesa
        self._intestazioni = {"Authorization": f"Bearer {token}", "Notion-Version": VERSIONE_API,
                              "Content-Type": "application/json"}

    def _richiesta(self, metodo: str, percorso: str, corpo: dict) -> dict:
        stato = None
        for tentativo in range(TENTATIVI):
            r = self._sessione.request(metodo, URL_API + percorso, json=corpo, headers=self._intestazioni,
                                       timeout=TIMEOUT_S)
            stato = r.status_code
            if stato == 429 or stato >= 500:
                self._attesa(float(r.headers.get("Retry-After", 2 ** tentativo)))
                continue
            if stato == 404:
                raise ErroreNotion("Notion: database o pagina non trovati. Se è il database, condividi la pagina "
                                   "'Job' con l'integrazione: … > Connessioni > aggiungi l'integrazione.")
            if stato >= 400:
                raise ErroreNotion(f"Notion ha risposto {stato}: {r.text[:500]}")
            return r.json()
        raise ErroreNotion(f"Notion non risponde dopo {TENTATIVI} tentativi (ultimo stato {stato})")

    def crea_pagina(self, proprieta: dict) -> dict:
        d = self._richiesta("POST", "pages", {"parent": {"database_id": self.database_id}, "properties": proprieta})
        return {"id": d["id"], "url": d["url"]}

    def aggiungi_blocchi(self, id_pagina: str, blocchi: list[dict]) -> None:
        self._richiesta("PATCH", f"blocks/{id_pagina}/children", {"children": blocchi})

    def esiste(self, job_id: str) -> str | None:
        d = self._richiesta("POST", f"databases/{self.database_id}/query",
                            {"filter": {"property": "Job ID", "rich_text": {"equals": job_id}}, "page_size": 1})
        risultati = d.get("results") or []
        return risultati[0]["url"] if risultati else None


def _testo(valore: str | None) -> list[dict]:
    return [{"text": {"content": (valore or "")[:MAX_TESTO]}}]


def _scelta(valore: str) -> dict:
    return {"select": {"name": valore}}


def proprieta_pagina(annuncio: Annuncio, e: Estrazione, p: Punteggio, oggi: date) -> dict:
    v = p.valutazione
    proprieta = {
        "Titolo": {"title": _testo(annuncio.titolo)},
        "Score": {"number": p.score},
        "Stato": _scelta("Da vedere"),
        "Azienda": {"rich_text": _testo(annuncio.azienda)},
        "Località": {"rich_text": _testo(annuncio.localita)},
        "Zona": _scelta(p.zona),
        "Modalità": _scelta(e.modalita),
        "Link": {"url": annuncio.url},
        "Perché": {"rich_text": _testo(v.perche)},
        "Cosa manca": {"rich_text": _testo(v.cosa_manca)},
        "Anni richiesti": {"rich_text": _testo(e.anni_esperienza_testo)},
        "RAL": {"rich_text": _testo(e.ral_testo or "non indicata")},
        "Benefit": {"rich_text": _testo(e.benefit)},
        "Lingua": _scelta(e.lingua_annuncio),
        "Trovato": {"date": {"start": oggi.isoformat()}},
        "Job ID": {"rich_text": _testo(annuncio.id)},
        "Fonte": _scelta(annuncio.sito),
    }
    if annuncio.data_pubblicazione:
        proprieta["Pubblicato"] = {"date": {"start": annuncio.data_pubblicazione}}
    return proprieta


def _blocco(tipo: str, testo: str) -> dict:
    pezzi = [testo[i:i + MAX_TESTO] for i in range(0, len(testo), MAX_TESTO)] or [""]
    return {"object": "block", "type": tipo, tipo: {"rich_text": [{"text": {"content": t}} for t in pezzi]}}


def blocchi_lettera(testo: str) -> list[dict]:
    paragrafi = [x.strip() for x in re.split(r"\n\s*\n", testo) if x.strip()]
    return [_blocco("heading_2", "Cover letter"), *(_blocco("paragraph", x) for x in paragrafi)]
