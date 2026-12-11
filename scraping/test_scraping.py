"""Prova a mano del passo 1: un annuncio per sito, passo per passo, scritto in dati/prova_un_annuncio.log.

Serve a vedere con dati veri su cosa lavorerà l'LLM. Usa le stesse funzioni dello scheduler; scrive solo il log:
non tocca il file del giorno né seen.json (che legge soltanto), così una prova non fa risultare "già visti"
annunci veri.

Uso:
    python prova_un_annuncio.py            # annunci delle ultime 24 ore
    python prova_un_annuncio.py --ore 168  # allarga la finestra se un sito non trova niente
"""

from __future__ import annotations

import argparse
import copy
import json
import logging
import sys
from dataclasses import asdict
from pathlib import Path

import pandas as pd
import yaml
from jobspy import scrape_jobs
from jobspy.model import JobPost, ScraperInput

from scraping.altri_siti import NOMI_SITI, cerca_altri_siti
from scraping.annuncio import chiave
from scraping.esecuzione import leggi_seen
from scraping.filtri import motivo_scarto
from scraping.linkedin import RicercaLinkedIn, cerca_linkedin, scarica_descrizione

CARTELLA = Path(__file__).resolve().parent
MAX_RISULTATI = 10
ANTEPRIMA = 300   # caratteri di descrizione mostrati nei dati grezzi; quella completa è nell'annuncio finale

log = logging.getLogger("prova")


def _json(dati: object) -> str:
    return json.dumps(dati, ensure_ascii=False, indent=2, default=str)


def _grezzo(riga: dict) -> dict:
    """Solo i campi valorizzati; la descrizione accorciata, con la sua lunghezza."""
    pieni = {k: v for k, v in riga.items() if v is not None and not (isinstance(v, float) and pd.isna(v))}
    d = pieni.get("description")
    if isinstance(d, str) and len(d) > ANTEPRIMA:
        pieni["description"] = f"{d[:ANTEPRIMA]}… [{len(d)} caratteri in tutto]"
    return pieni


def scrape_con_log(**kw) -> pd.DataFrame:
    """Come `scrape_jobs`, ma scrive nel log i parametri e le righe grezze che JobSpy restituisce."""
    log.info("JobSpy scrape_jobs, parametri:\n%s", _json(kw))
    df = scrape_jobs(**kw)
    log.info("JobSpy ha restituito %d righe", len(df))
    for i, riga in enumerate(df.to_dict("records"), 1):
        log.info("Riga grezza %d:\n%s", i, _json(_grezzo(riga)))
    return df


class LinkedInConLog(RicercaLinkedIn):
    """Come `RicercaLinkedIn`, ma scrive nel log la ricerca, i risultati grezzi e la pagina di ogni annuncio."""

    def scrape(self, scraper_input: ScraperInput) -> list[JobPost]:
        log.info("LinkedIn ricerca: località=%s, offset=%d, risultati=%d, parametri extra=%s",
                 scraper_input.location, scraper_input.offset, scraper_input.results_wanted, self.extra_params)
        risultati = super().scrape(scraper_input)
        log.info("LinkedIn ha restituito %d annunci (errore: %s)", len(risultati), self.error)
        for i, post in enumerate(risultati, 1):
            log.info("Annuncio grezzo %d:\n%s", i, _json(_grezzo(post.model_dump())))
        return risultati

    def _fetch_details(self, job_id: str) -> dict[str, object]:
        log.info("Apro la pagina LinkedIn dell'annuncio %s", job_id)
        dettagli = super()._fetch_details(job_id)
        log.info("Dati grezzi della pagina:\n%s", _json(_grezzo(dettagli)))
        return dettagli


def cfg_ridotta(cfg: dict, sito: str) -> dict:
    """La config vera, ridotta alla prima ricerca del sito e a MAX_RISULTATI risultati."""
    c = copy.deepcopy(cfg)
    if sito == "linkedin":
        c["linkedin"]["searches"] = c["linkedin"]["searches"][:1]
        c["linkedin"]["results_per_query"] = MAX_RISULTATI
    else:
        c["other_sites"]["sites"] = [sito]
        c["other_sites"]["searches"] = c["other_sites"]["searches"][:1]
        c["other_sites"]["results_per_query"] = MAX_RISULTATI
    return c


def prova_sito(cfg: dict, sito: str, ore: int, seen: dict[str, str]) -> None:
    nome = "LinkedIn" if sito == "linkedin" else NOMI_SITI[sito]
    c = cfg_ridotta(cfg, sito)
    log.info("=" * 100)
    log.info("SITO: %s", nome)
    log.info("=" * 100)

    log.info("--- PASSO 1: ricerca (ultime %d ore, al massimo %d risultati) ---", ore, MAX_RISULTATI)
    scraper = LinkedInConLog()
    if sito == "linkedin":
        annunci = cerca_linkedin(c, ore, scraper)
    else:
        annunci = cerca_altri_siti(c, ore, scrape=scrape_con_log)
    log.info("Annunci dopo la conversione in Annuncio: %d", len(annunci))

    for n, a in enumerate(annunci, 1):
        log.info("-" * 100)
        log.info("Annuncio %d di %d: %s — %s", n, len(annunci), a.titolo, a.azienda)
        log.info("--- PASSO 2: Annuncio (campi del passo 1) ---\n%s", _json(asdict(a)))
        k = chiave(a.titolo, a.azienda)
        log.info("Chiave per i duplicati: %s", k)

        motivo = motivo_scarto(a, cfg["filters"])
        log.info("--- PASSO 3: pre-filtro → %s ---", f"SCARTATO ({motivo})" if motivo else "passa")
        if motivo:
            continue

        log.info("--- PASSO 4: già visto? ---")
        if k in seen:
            log.info("Già visto (id_visto = %s): non andrebbe all'LLM, passo al successivo", seen[k])
            continue
        log.info("No, è nuovo")

        if a.descrizione is None:
            log.info("--- PASSO 5: descrizione dalla pagina LinkedIn ---")
            pausa = tuple(cfg["linkedin"]["pause_between_requests_s"])
            if not scarica_descrizione(scraper, a, pausa, cfg["scraping"]["linkedin_tentativi_descrizione"]):
                log.info("Descrizione non disponibile: l'annuncio sarebbe escluso, passo al successivo")
                continue
            log.info("Descrizione scaricata: %d caratteri", len(a.descrizione or ""))
        else:
            log.info("--- PASSO 5: descrizione già arrivata con la ricerca (%d caratteri) ---", len(a.descrizione))

        log.info("--- OK: questo è ciò che finirebbe nel file del giorno e arriverebbe all'LLM ---\n%s",
                 _json(asdict(a)))
        return

    log.info("Nessun annuncio di %s passa tra i primi %d: prova con --ore più alto", nome, MAX_RISULTATI)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--ore", type=int, default=None, help="finestra in ore (default: quella di config.yaml)")
    args = parser.parse_args(argv)

    cfg = yaml.safe_load((CARTELLA / "config.yaml").read_text(encoding="utf-8"))
    cartella_dati = CARTELLA / cfg["scraping"]["cartella_dati"]
    cartella_dati.mkdir(parents=True, exist_ok=True)
    file_log = cartella_dati / "prova_un_annuncio.log"
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s", datefmt="%H:%M:%S",
        handlers=[logging.FileHandler(file_log, mode="w", encoding="utf-8")],
    )
    ore = args.ore or cfg["scraping"]["ore_finestra"]
    seen = leggi_seen(cartella_dati / "seen.json")   # solo lettura
    log.info("seen.json: %d annunci già visti", len(seen))

    for sito in ["linkedin", "indeed", "glassdoor"]:
        print(f"Prova su {sito}…", flush=True)
        try:
            prova_sito(cfg, sito, ore, seen)
        except Exception:
            log.exception("Errore durante la prova su %s", sito)
    print(f"Fatto: {file_log}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
