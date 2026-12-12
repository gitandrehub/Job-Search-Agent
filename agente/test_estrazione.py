"""Prova a mano del passo 2a: annunci veri dello scraping → agente → terminale e dati/test_estrazione.log.

Fa le veci di LangSmith finché il tracing è spento: nel log ci sono, per ogni annuncio, l'annuncio, ogni chiamata al
modello (dell'agente e quella dentro il tool) con messaggi, risposta e token, ogni chiamata ai tool e l'`Estrazione`
finale. Non scrive altri file: legge soltanto il file del giorno.

Uso:
    python -m agente.test_estrazione                        # i primi 3 annunci nuovi dell'ultimo file del giorno
    python -m agente.test_estrazione --n 5
    python -m agente.test_estrazione --file dati/annunci/2026-12-12.json
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
import time
from dataclasses import asdict
from pathlib import Path

import yaml

from agente.agente import crea_agente, estrai
from agente.llm import configura_langsmith, crea_llm, leggi_env
from agente.log_tracce import LogTracce
from agente.tools import Contesto
from scraping.annuncio import Annuncio

CARTELLA = Path(__file__).resolve().parent.parent
ANTEPRIMA = 300   # caratteri di descrizione nell'intestazione: quella intera è nella chiamata di estrazione

log = logging.getLogger("prova_estrazione")


def _json(dati: object) -> str:
    return json.dumps(dati, ensure_ascii=False, indent=2, default=str)


def ultimo_file_del_giorno(cartella_annunci: Path) -> Path:
    """Il file AAAA-MM-GG.json più recente: il nome ordinato alfabeticamente è anche quello cronologico."""
    file = sorted(cartella_annunci.glob("*.json"))
    if not file:
        raise SystemExit(f"Nessun file in {cartella_annunci}: lancia prima `python scheduler.py --ora`")
    return file[-1]


def leggi_annunci(percorso: Path) -> list[Annuncio]:
    return [Annuncio(**d) for d in json.loads(percorso.read_text(encoding="utf-8"))]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--n", type=int, default=3, help="quanti annunci nuovi provare (default 3)")
    parser.add_argument("--file", type=Path, default=None, help="file del giorno (default: il più recente)")
    args = parser.parse_args(argv)

    cfg = yaml.safe_load((CARTELLA / "config.yaml").read_text(encoding="utf-8"))
    env = leggi_env(CARTELLA / cfg["env_file"])
    cartella_dati = CARTELLA / cfg["scraping"]["cartella_dati"]
    file_log = cartella_dati / "test_estrazione.log"
    # il terminale di Windows può non essere UTF-8: un carattere che non sa scrivere diventa "?" invece di fermare
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s", datefmt="%H:%M:%S",
        handlers=[logging.FileHandler(file_log, mode="w", encoding="utf-8"), logging.StreamHandler(sys.stdout)],
    )
    # le librerie HTTP scrivono ogni richiesta: nel log servono solo le tracce
    for rumoroso in ("httpx", "httpx2", "httpcore", "openai"):
        logging.getLogger(rumoroso).setLevel(logging.WARNING)

    configura_langsmith(cfg, env)
    percorso = args.file or ultimo_file_del_giorno(cartella_dati / "annunci")
    nuovi = [a for a in leggi_annunci(percorso) if not a.gia_visto][: args.n]
    log.info("File del giorno: %s — annunci nuovi provati: %d", percorso, len(nuovi))

    llm = crea_llm(cfg, env)
    agente = crea_agente(llm)
    contesto = Contesto(annunci={a.id: a for a in nuovi}, llm_estrazione=llm,
                        max_caratteri=cfg["llm"]["max_description_chars"])
    tracce = LogTracce(logging.getLogger("tracce"))

    riusciti = 0
    for n, a in enumerate(nuovi, 1):
        log.info("=" * 100)
        log.info("ANNUNCIO %d di %d: %s — %s", n, len(nuovi), a.titolo, a.azienda)
        log.info("=" * 100)
        intestazione = asdict(a)
        d = intestazione.get("descrizione") or ""
        intestazione["descrizione"] = f"{d[:ANTEPRIMA]}… [{len(d)} caratteri in tutto]" if len(d) > ANTEPRIMA else d
        log.info("Annuncio dal file del giorno:\n%s", _json(intestazione))
        inizio = time.monotonic()
        try:
            e = estrai(agente, a, contesto, callbacks=[tracce])
        except Exception:
            log.exception("Errore durante l'estrazione di %s", a.id)
            continue
        durata = time.monotonic() - inizio
        if e is None:
            log.warning("--- NESSUNA ESTRAZIONE per %s (%.1f s): il tool non l'ha prodotta ---", a.id, durata)
            continue
        riusciti += 1
        log.info("--- ESTRAZIONE FINALE per %s (%.1f s) ---\n%s", a.id, durata, _json(e.model_dump()))

    log.info("Fine: %d estrazioni riuscite su %d annunci", riusciti, len(nuovi))
    print(f"Fatto: {riusciti}/{len(nuovi)} estrazioni — {file_log}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
