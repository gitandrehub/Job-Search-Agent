"""La coda che collega lo scraping (passo 1) all'agente (passi 2a → 6): una tabella SQLite in `dati/`.

Lo scraping aggiunge ogni annuncio nuovo appena ha la descrizione; l'agente prende il più vecchio ancora "nuovo",
lo elabora e lo chiude con lo stato finale e l'esito. Un annuncio resta "nuovo" finché l'agente non l'ha preso:
se il programma si ferma, alla ripartenza riprende da lì.

Thread-safe: ogni metodo apre e chiude la sua connessione, quindi scraping e agente possono usare la stessa `Coda`
da thread diversi (e un altro processo, come una UI, può leggere il file mentre gira).
"""

from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from dataclasses import asdict
from datetime import date, datetime
from pathlib import Path

from scraping.job_posting import Annuncio

# stati di un annuncio: nuovo → in_corso → scartato | valutato | errore (→ nuovo, finché restano tentativi)
NUOVO, IN_CORSO, ERRORE = "nuovo", "in_corso", "errore"

SCHEMA = """CREATE TABLE IF NOT EXISTS annunci (
    id         TEXT PRIMARY KEY,   -- id di JobSpy con il prefisso del sito
    giorno     TEXT NOT NULL,      -- giorno dello scraping, AAAA-MM-GG
    annuncio   TEXT NOT NULL,      -- l'Annuncio in JSON
    stato      TEXT NOT NULL,
    esito      TEXT,               -- JSON scritto dall'agente alla chiusura
    inserito   TEXT NOT NULL,
    aggiornato TEXT NOT NULL,
    tentativi  INTEGER NOT NULL DEFAULT 0   -- quante volte un lavoratore l'ha preso
)"""


def _adesso() -> str:
    return datetime.now().isoformat(timespec="seconds")


class Coda:
    def __init__(self, percorso: Path) -> None:
        self.percorso = percorso
        percorso.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connetti()) as c, c:
            c.execute("PRAGMA journal_mode=WAL")   # chi legge non blocca chi scrive
            c.execute(SCHEMA)
            colonne = {r[1] for r in c.execute("PRAGMA table_info(annunci)")}
            if "tentativi" not in colonne:   # coda creata prima del conteggio dei tentativi
                c.execute("ALTER TABLE annunci ADD COLUMN tentativi INTEGER NOT NULL DEFAULT 0")

    def _connetti(self) -> sqlite3.Connection:
        return sqlite3.connect(self.percorso, timeout=30)

    def aggiungi(self, a: Annuncio, giorno: date) -> bool:
        """Mette l'annuncio in coda come "nuovo"; False se un annuncio con lo stesso id c'è già."""
        ora = _adesso()
        with closing(self._connetti()) as c, c:
            cur = c.execute("INSERT OR IGNORE INTO annunci (id, giorno, annuncio, stato, esito, inserito, aggiornato) "
                            "VALUES (?, ?, ?, ?, NULL, ?, ?)",
                            (a.id, giorno.isoformat(), json.dumps(asdict(a), ensure_ascii=False), NUOVO, ora, ora))
            return cur.rowcount == 1

    def prendi(self) -> Annuncio | None:
        """Il più vecchio annuncio "nuovo", segnato "in_corso" e con un tentativo in più; None se non ce ne sono.

        BEGIN IMMEDIATE blocca le altre scritture tra la lettura e l'aggiornamento: lo stesso annuncio non può
        essere preso due volte.
        """
        with closing(self._connetti()) as c:
            c.isolation_level = None
            c.execute("BEGIN IMMEDIATE")
            riga = c.execute("SELECT id, annuncio FROM annunci WHERE stato = ? ORDER BY inserito, rowid LIMIT 1",
                             (NUOVO,)).fetchone()
            if riga is not None:
                c.execute("UPDATE annunci SET stato = ?, aggiornato = ?, tentativi = tentativi + 1 WHERE id = ?",
                          (IN_CORSO, _adesso(), riga[0]))
            c.execute("COMMIT")
        return None if riga is None else Annuncio(**json.loads(riga[1]))

    def chiudi(self, id_annuncio: str, stato: str, esito: dict) -> None:
        """Stato finale ed esito dell'agente per l'annuncio."""
        with closing(self._connetti()) as c, c:
            c.execute("UPDATE annunci SET stato = ?, esito = ?, aggiornato = ? WHERE id = ?",
                      (stato, json.dumps(esito, ensure_ascii=False, default=str), _adesso(), id_annuncio))

    def riprendi_interrotti(self) -> int:
        """Rimette "nuovi" gli annunci rimasti "in_corso" (il programma si è fermato a metà); quanti erano."""
        with closing(self._connetti()) as c, c:
            return c.execute("UPDATE annunci SET stato = ?, aggiornato = ? WHERE stato = ?",
                             (NUOVO, _adesso(), IN_CORSO)).rowcount

    def riprova_errori(self, max_tentativi: int) -> int:
        """Rimette "nuovi" gli annunci in errore presi meno di `max_tentativi` volte; quanti erano.

        Il lavoratore che li riprende riparte dal checkpoint, dal nodo fallito.
        """
        with closing(self._connetti()) as c, c:
            return c.execute("UPDATE annunci SET stato = ?, aggiornato = ? WHERE stato = ? AND tentativi < ?",
                             (NUOVO, _adesso(), ERRORE, max_tentativi)).rowcount

    def tentativi(self, id_annuncio: str) -> int | None:
        with closing(self._connetti()) as c:
            riga = c.execute("SELECT tentativi FROM annunci WHERE id = ?", (id_annuncio,)).fetchone()
        return None if riga is None else riga[0]

    def stato(self, id_annuncio: str) -> tuple[str, dict | None] | None:
        """Stato ed esito di un annuncio; None se non è in coda."""
        with closing(self._connetti()) as c:
            riga = c.execute("SELECT stato, esito FROM annunci WHERE id = ?", (id_annuncio,)).fetchone()
        return None if riga is None else (riga[0], json.loads(riga[1]) if riga[1] else None)
