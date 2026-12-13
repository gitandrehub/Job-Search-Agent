"""Lettura dei dati per la UI: la coda SQLite tra scraping e agente e gli scartati prima dell'LLM.

Cosa fa: `giorni` dice quali giorni hanno annunci, `annunci` dà l'elenco compatto di un giorno diviso nei gruppi della
pagina, `annuncio` dà il dettaglio di uno, con i campi della pagina Notion. Tutto come dizionari pronti per il JSON.

A cosa serve: tiene la lettura fuori dal server HTTP, così si prova da sola. La coda si apre in sola lettura
(`mode=ro`): la UI non può cambiarla, e con il WAL della coda chi legge non blocca i lavoratori. Gli scartati dal
filtro prima dell'LLM non entrano in coda: stanno in `scartati/<giorno>.json`, scritto a fine scraping.

Thread-safe: ogni funzione apre e chiude la sua connessione e non tiene stato.
"""

from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from pathlib import Path

GRUPPI = ("in_lavorazione", "in_attesa", "finiti", "scartati", "errori")
GRUPPO_DI_STATO = {"in_corso": "in_lavorazione", "nuovo": "in_attesa", "valutato": "finiti",
                   "scartato": "scartati", "errore": "errori"}


def _connetti(coda: Path) -> sqlite3.Connection:
    return sqlite3.connect(f"{coda.resolve().as_uri()}?mode=ro", uri=True, timeout=5)


def _righe_coda(coda: Path, where: str, parametri: tuple) -> list[sqlite3.Row]:
    if not coda.exists():
        return []
    with closing(_connetti(coda)) as c:
        c.row_factory = sqlite3.Row
        return c.execute("SELECT id, giorno, annuncio, stato, esito, inserito, aggiornato, tentativi FROM annunci "
                         f"WHERE {where} ORDER BY inserito, rowid", parametri).fetchall()


def _scartati_pre_llm(scartati: Path, giorno: str) -> list[dict]:
    """Il file del giorno; vuoto se non c'è ancora o se lo scraping lo sta scrivendo proprio ora."""
    try:
        return json.loads((scartati / f"{giorno}.json").read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return []


def giorni(coda: Path, scartati: Path) -> list[str]:
    trovati = {f.stem for f in scartati.glob("*.json")} if scartati.is_dir() else set()
    if coda.exists():
        with closing(_connetti(coda)) as c:
            trovati |= {r[0] for r in c.execute("SELECT DISTINCT giorno FROM annunci")}
    return sorted(trovati, reverse=True)


def _riga(a: dict) -> dict:
    return {"id": a["id"], "titolo": a.get("titolo") or "", "azienda": a.get("azienda") or "",
            "localita": a.get("localita") or "", "sito": a.get("sito") or ""}


def annunci(coda: Path, scartati: Path, giorno: str) -> dict[str, list[dict]]:
    gruppi: dict[str, list[dict]] = {g: [] for g in GRUPPI}
    for r in _righe_coda(coda, "giorno = ?", (giorno,)):
        e = json.loads(r["esito"]) if r["esito"] else {}
        riga = _riga(json.loads(r["annuncio"])) | {"stato": r["stato"], "pre_llm": False,
                                                    "inserito": r["inserito"], "aggiornato": r["aggiornato"]}
        if r["stato"] == "valutato":
            riga["score"] = (e.get("punteggio") or {}).get("score")
            riga["con_lettera"] = bool(e.get("lettera"))
        elif r["stato"] == "scartato":
            riga["motivo"] = e.get("motivo_scarto")
        elif r["stato"] == "errore":
            riga["errore"] = e.get("errore")
            riga["tentativi"] = r["tentativi"]
        gruppo = GRUPPO_DI_STATO.get(r["stato"])
        if gruppo:
            gruppi[gruppo].append(riga)
    for a in _scartati_pre_llm(scartati, giorno):
        gruppi["scartati"].append(_riga(a) | {"stato": "scartato", "pre_llm": True, "motivo": a.get("motivo")})
    gruppi["finiti"].sort(key=lambda x: -1 if x["score"] is None else x["score"], reverse=True)
    return gruppi


def _campi(a: dict, e: dict, giorno: str) -> list[list]:
    """I campi della pagina Notion (piano 06), nello stesso ordine; solo quelli che l'annuncio ha già."""
    campi: list[list] = []
    p, x = e.get("punteggio"), e.get("estrazione")
    if p:
        v = p["valutazione"]
        bonus = f" (modello {v['score']} + bonus {p['bonus']})" if p.get("bonus") else ""
        campi += [["Score", f"{p['score']}{bonus}"], ["Zona", p["zona"]]]
    if x:
        campi.append(["Modalità", x.get("modalita")])
    if p:
        campi += [["Perché", p["valutazione"]["perche"]], ["Cosa manca", p["valutazione"]["cosa_manca"]]]
    if x:
        campi += [["Anni richiesti", x.get("anni_esperienza_testo")], ["RAL", x.get("ral_testo") or "non indicata"],
                  ["Benefit", x.get("benefit")], ["Lingua", x.get("lingua_annuncio")]]
    campi += [["Azienda", a.get("azienda")], ["Località", a.get("localita")], ["Fonte", a.get("sito")],
              ["Pubblicato", a.get("data_pubblicazione")], ["Trovato", giorno], ["Job ID", a["id"]]]
    return [[k, v] for k, v in campi if v not in (None, "")]


def _dettaglio(a: dict, e: dict, giorno: str, stato: str, pre_llm: bool) -> dict:
    return _riga(a) | {
        "stato": stato, "gruppo": GRUPPO_DI_STATO.get(stato), "pre_llm": pre_llm, "giorno": giorno,
        "url": a.get("url"), "descrizione": a.get("descrizione"), "campi": _campi(a, e, giorno),
        "score": (e.get("punteggio") or {}).get("score"),
        "motivo": e.get("motivo_scarto") or a.get("motivo"), "errore": e.get("errore"),
        "lettera": (e.get("lettera") or {}).get("testo"), "problemi_lettera": e.get("problemi_lettera") or [],
        "notion_url": (e.get("pagina") or {}).get("url") or e.get("pagina_gia_presente"),
    }


def annuncio(coda: Path, scartati: Path, giorno: str, id_annuncio: str) -> dict | None:
    righe = _righe_coda(coda, "id = ?", (id_annuncio,))
    if righe:
        r = righe[0]
        e = json.loads(r["esito"]) if r["esito"] else {}
        return _dettaglio(json.loads(r["annuncio"]), e, r["giorno"], r["stato"], False) | {
            "tentativi": r["tentativi"], "inserito": r["inserito"], "aggiornato": r["aggiornato"]}
    for a in _scartati_pre_llm(scartati, giorno):
        if a.get("id") == id_annuncio:
            return _dettaglio(a, {}, giorno, "scartato", True)
    return None
