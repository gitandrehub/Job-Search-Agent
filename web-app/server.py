"""Il server della UI: la pagina statica e tre endpoint JSON che leggono la coda, solo in lettura.

Uso, dalla cartella del progetto, mentre lo scheduler gira in un altro terminale:
    python web-app/server.py          # poi si apre http://127.0.0.1:<porta> (porta in config.yaml, web_app.porta)

Endpoint:
    GET /api/giorni                          giorni con dati, dal più recente, e le impostazioni della pagina
    GET /api/annunci?giorno=AAAA-MM-GG       elenco compatto del giorno, diviso nei gruppi della pagina
    GET /api/annuncio?id=...&giorno=...      dettaglio di un annuncio

Ascolta solo su 127.0.0.1: la pagina mostra annunci e lettere, non deve essere visibile dalla rete.
Gira in più thread (`ThreadingHTTPServer`): ogni richiesta usa le funzioni di `dati.py`, che non tengono stato.
"""

from __future__ import annotations

import json
import socket
import sys
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

import yaml

import dati

QUI = Path(__file__).resolve().parent
PROGETTO = QUI.parent
TIPI = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8",
        ".js": "text/javascript; charset=utf-8", ".svg": "image/svg+xml", ".ico": "image/x-icon"}


class ServerUI(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = sys.platform != "win32"   # su Windows SO_REUSEADDR lascia a due server la stessa porta

    def __init__(self, indirizzo: tuple[str, int], coda: Path, scartati: Path, statici: Path,
                 impostazioni: dict) -> None:
        """`impostazioni` va alla pagina così com'è: aggiornamento_s, soglia_score, max_tentativi."""
        super().__init__(indirizzo, Gestore)
        self.coda, self.scartati, self.statici, self.impostazioni = coda, scartati, statici, impostazioni


    def server_bind(self) -> None:
        """Su Windows la porta si prende in esclusiva: un secondo server riceve un errore invece di condividerla."""
        if sys.platform == "win32":
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


class Gestore(BaseHTTPRequestHandler):
    server: ServerUI

    def log_message(self, formato: str, *args: object) -> None:
        """Niente riga di log per richiesta: la pagina chiede gli annunci ogni pochi secondi."""

    def _invia(self, stato: HTTPStatus, corpo: bytes, tipo: str) -> None:
        self.send_response(stato)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(corpo)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(corpo)

    def _json(self, dati_json: object, stato: HTTPStatus = HTTPStatus.OK) -> None:
        self._invia(stato, json.dumps(dati_json, ensure_ascii=False).encode("utf-8"),
                    "application/json; charset=utf-8")

    def _errore(self, stato: HTTPStatus, messaggio: str) -> None:
        self._json({"errore": messaggio}, stato)

    def do_GET(self) -> None:
        url = urlsplit(self.path)
        q = {k: v[0] for k, v in parse_qs(url.query).items()}
        s = self.server
        try:
            if url.path == "/api/giorni":
                self._json({"giorni": dati.giorni(s.coda, s.scartati)} | s.impostazioni)
            elif url.path == "/api/annunci":
                if "giorno" not in q:
                    return self._errore(HTTPStatus.BAD_REQUEST, "manca il parametro giorno")
                self._json(dati.annunci(s.coda, s.scartati, q["giorno"]))
            elif url.path == "/api/annuncio":
                if "id" not in q or "giorno" not in q:
                    return self._errore(HTTPStatus.BAD_REQUEST, "servono i parametri id e giorno")
                trovato = dati.annuncio(s.coda, s.scartati, q["giorno"], q["id"])
                if trovato is None:
                    return self._errore(HTTPStatus.NOT_FOUND, f"annuncio {q['id']} non trovato")
                self._json(trovato)
            else:
                self._statico(unquote(url.path))
        except Exception as e:
            self._errore(HTTPStatus.INTERNAL_SERVER_ERROR, f"{type(e).__name__}: {e}")

    def _statico(self, percorso: str) -> None:
        """Solo i file dentro static/: un percorso con .. che esce dalla cartella è un 404."""
        base = self.server.statici.resolve()
        file = (base / (percorso.lstrip("/") or "index.html")).resolve()
        if not file.is_relative_to(base) or not file.is_file():
            return self._errore(HTTPStatus.NOT_FOUND, "pagina non trovata")
        self._invia(HTTPStatus.OK, file.read_bytes(), TIPI.get(file.suffix, "application/octet-stream"))


def crea_server(cfg: dict, porta: int | None = None) -> ServerUI:
    cartella_dati = PROGETTO / cfg["scraping"]["cartella_dati"]
    web = cfg["web_app"]
    impostazioni = {"aggiornamento_s": web["aggiornamento_s"], "soglia_score": cfg["cover_letter"]["soglia_score"],
                    "max_tentativi": cfg["coda"]["max_tentativi"]}
    return ServerUI(("127.0.0.1", web["porta"] if porta is None else porta), cartella_dati / cfg["coda"]["file"],
                    cartella_dati / "scartati", QUI / "static", impostazioni)


def main() -> None:
    cfg = yaml.safe_load((PROGETTO / "config.yaml").read_text(encoding="utf-8"))
    server = crea_server(cfg)
    print(f"UI su http://127.0.0.1:{server.server_address[1]}  (Ctrl+C per fermare)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
