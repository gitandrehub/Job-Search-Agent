"""Passo 1 della pipeline: ogni giorno all'orario di config.yaml cerca gli annunci e scrive il file del giorno.

Uso:
    python scheduler.py          # resta acceso e lancia la ricerca ogni giorno all'orario di config.yaml
    python scheduler.py --ora    # lancia la ricerca una volta subito ed esce (per provarla)
"""

from __future__ import annotations

import argparse
import logging
import sys
import time
from collections.abc import Callable
from datetime import date
from pathlib import Path

import schedule
import yaml

from scraping.altri_siti import cerca_altri_siti
from scraping.esecuzione import esegui
from scraping.linkedin import RicercaLinkedIn, cerca_linkedin, scarica_descrizione

CARTELLA = Path(__file__).resolve().parent
log = logging.getLogger("scheduler")


def carica_config(percorso: Path) -> dict:
    return yaml.safe_load(percorso.read_text(encoding="utf-8"))


def configura_log(cartella_dati: Path) -> None:
    """Log a terminale e in `scraping.log`: lo script resta acceso per giorni, il file tiene la storia."""
    cartella_dati.mkdir(parents=True, exist_ok=True)
    formato = logging.Formatter("%(asctime)s %(levelname)-7s %(message)s", "%Y-%m-%d %H:%M:%S")
    gestori: list[logging.Handler] = [logging.StreamHandler(sys.stdout),
                                      logging.FileHandler(cartella_dati / "scraping.log", encoding="utf-8")]
    radice = logging.getLogger()
    radice.setLevel(logging.INFO)
    for g in gestori:
        g.setFormatter(formato)
        radice.addHandler(g)


def lavoro_del_giorno(cfg: dict) -> Path:
    """Un'esecuzione completa con i siti veri. Uno scraper LinkedIn nuovo per ogni esecuzione: sessione pulita."""
    ore = cfg["scraping"]["ore_finestra"]
    pausa = tuple(cfg["linkedin"]["pause_between_requests_s"])
    tentativi = cfg["scraping"]["linkedin_tentativi_descrizione"]
    scraper = RicercaLinkedIn()
    log.info("Ricerca degli annunci delle ultime %d ore", ore)
    return esegui(
        cerca_altri=lambda: cerca_altri_siti(cfg, ore),
        cerca_li=lambda: cerca_linkedin(cfg, ore, scraper),
        descrivi=lambda a: scarica_descrizione(scraper, a, pausa, tentativi),
        filtri=cfg["filters"],
        cartella_dati=CARTELLA / cfg["scraping"]["cartella_dati"],
        giorno=date.today(),
    )


def esecuzione_protetta(lavoro: Callable[[], object]) -> None:
    """Esegue `lavoro`; un'eccezione finisce nel log e non arriva al ciclo di `schedule`, che resta acceso."""
    try:
        lavoro()
    except Exception:
        log.exception("Esecuzione fallita: si riprova al prossimo orario")


def programma(cfg: dict, lavoro: Callable[[], object]) -> schedule.Job:
    """Programma `lavoro` ogni giorno all'orario di config.yaml (ora locale del computer)."""
    return schedule.every().day.at(cfg["scheduler"]["orario"]).do(esecuzione_protetta, lavoro)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--ora", action="store_true", help="lancia la ricerca una volta subito ed esce")
    args = parser.parse_args(argv)

    cfg = carica_config(CARTELLA / "config.yaml")
    configura_log(CARTELLA / cfg["scraping"]["cartella_dati"])

    if args.ora:
        lavoro_del_giorno(cfg)   # a mano si vuole vedere l'errore per intero, quindi niente esecuzione protetta
        return 0

    job = programma(cfg, lambda: lavoro_del_giorno(cfg))
    log.info("Scheduler acceso: prossima esecuzione %s (Ctrl+C per fermarlo)", job.next_run)
    try:
        while True:
            schedule.run_pending()
            time.sleep(30)
    except KeyboardInterrupt:
        log.info("Scheduler fermato")
        return 0


if __name__ == "__main__":
    sys.exit(main())
