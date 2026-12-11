"""Un'esecuzione completa del passo 1: dagli annunci trovati al file del giorno."""

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from dataclasses import asdict
from datetime import date
from pathlib import Path

from scraping.annuncio import Annuncio, chiave
from scraping.filtri import motivo_scarto

log = logging.getLogger(__name__)


def deduplica(annunci: list[Annuncio]) -> list[Annuncio]:
    """Tiene il primo annuncio per ogni chiave: l'ordine della lista decide quale copia resta."""
    unici: dict[str, Annuncio] = {}
    for a in annunci:
        unici.setdefault(chiave(a.titolo, a.azienda), a)
    return list(unici.values())


def scrivi_json(elementi: list[dict], percorso: Path) -> None:
    """Scrive (o sovrascrive) un file JSON leggibile, con gli accenti così come sono."""
    percorso.parent.mkdir(parents=True, exist_ok=True)
    percorso.write_text(json.dumps(elementi, ensure_ascii=False, indent=2), encoding="utf-8")


def leggi_seen(percorso: Path) -> dict[str, str]:
    """Chiave → id dell'annuncio la prima volta che è stato visto; vuoto se il file non c'è ancora."""
    if not percorso.exists():
        return {}
    return json.loads(percorso.read_text(encoding="utf-8"))


def aggiorna_seen(nuovi: dict[str, str], percorso: Path) -> None:
    """Aggiunge le chiavi nuove. L'id di una chiave già presente non cambia mai: è quello della pagina Notion."""
    seen = leggi_seen(percorso)
    for k, id_ in nuovi.items():
        seen.setdefault(k, id_)
    percorso.parent.mkdir(parents=True, exist_ok=True)
    percorso.write_text(json.dumps(seen, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")


def esegui(
    cerca_altri: Callable[[], list[Annuncio]],
    cerca_li: Callable[[], list[Annuncio]],
    descrivi: Callable[[Annuncio], bool],
    filtri: dict,
    cartella_dati: Path,
    giorno: date,
) -> Path:
    """Cerca, toglie i duplicati, filtra, segna i già visti, scarica le descrizioni LinkedIn e scrive i file.

    Indeed e Glassdoor vengono prima di LinkedIn, così fra i duplicati resta la copia che ha già la descrizione.
    La pagina LinkedIn si apre solo per gli annunci nuovi che passano il pre-filtro: un già visto non va
    all'LLM, quindi la sua descrizione non serve. Restituisce il percorso del file del giorno.
    """
    trovati = cerca_altri() + cerca_li()
    unici = deduplica(trovati)
    percorso_seen = cartella_dati / "seen.json"
    seen = leggi_seen(percorso_seen)

    tenuti: list[Annuncio] = []
    scartati: list[dict] = []
    nuovi: dict[str, str] = {}
    senza_descrizione = 0
    for a in unici:
        motivo = motivo_scarto(a, filtri)
        if motivo:
            scartati.append(asdict(a) | {"motivo": motivo})
            continue
        k = chiave(a.titolo, a.azienda)
        if k in seen:
            a.gia_visto, a.id_visto = True, seen[k]
            tenuti.append(a)
            continue
        if a.descrizione is None and not descrivi(a):
            log.warning("  %s — %s: descrizione LinkedIn non disponibile, annuncio escluso", a.titolo, a.azienda)
            senza_descrizione += 1
            continue
        tenuti.append(a)
        nuovi[k] = a.id

    nome = f"{giorno.isoformat()}.json"
    percorso = cartella_dati / "annunci" / nome
    scrivi_json([asdict(a) for a in tenuti], percorso)
    scrivi_json(scartati, cartella_dati / "scartati" / nome)
    aggiorna_seen(nuovi, percorso_seen)
    log.info("Fine: %d trovati, %d doppioni, %d scartati dal filtro, %d senza descrizione, "
             "%d nel file (%d nuovi, %d già visti) → %s",
             len(trovati), len(trovati) - len(unici), len(scartati), senza_descrizione,
             len(tenuti), len(nuovi), len(tenuti) - len(nuovi), percorso)
    return percorso
