"""Prova a mano dei passi 2a, 3 e 5: annunci veri dello scraping → agente → terminale e dati/test_estrazione.log.

Fa le veci di LangSmith finché il tracing è spento: nel log ci sono, per ogni annuncio, l'annuncio, ogni chiamata al
modello (dell'agente e quelle dentro i tool) con messaggi, risposta e token, ogni chiamata ai tool, l'`Estrazione`,
l'esito dei filtri, la valutazione con lo score e la cover letter; alla fine gli annunci valutati ordinati per score.
Oltre al log scrive solo le cover letter, nella cartella di `cover_letter` in config.yaml.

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

from agente.agente import EsitoAnnuncio, crea_agente, elabora
from agente.cv import leggi_cv
from agente.lettera import leggi_esempi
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
    candidato = cfg["candidato"]
    lettera = cfg["cover_letter"]
    contesto = Contesto(annunci={a.id: a for a in nuovi}, llm_estrazione=llm, llm_valutazione=llm,
                        max_caratteri=cfg["llm"]["max_description_chars"],
                        cv=leggi_cv(CARTELLA / candidato["cv_completo"]), candidato=candidato,
                        filtri=cfg["filters"], scoring=cfg["scoring"], llm_lettera=llm, lettera=lettera,
                        esempi=leggi_esempi(CARTELLA / lettera["esempi"]),
                        cartella_lettere=CARTELLA / lettera["cartella"])
    tracce = LogTracce(logging.getLogger("tracce"))

    riusciti = 0
    valutati: list[tuple[Annuncio, EsitoAnnuncio]] = []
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
            esito = elabora(agente, a, contesto, callbacks=[tracce])
        except Exception:
            log.exception("Errore durante l'elaborazione di %s", a.id)
            continue
        durata = time.monotonic() - inizio
        if esito is None:
            log.warning("--- NESSUNA ESTRAZIONE per %s (%.1f s): il tool non l'ha prodotta ---", a.id, durata)
            continue
        riusciti += 1
        log.info("--- ESTRAZIONE per %s (%.1f s) ---\n%s", a.id, durata, _json(esito.estrazione.model_dump()))
        if esito.motivo_scarto:
            log.info("--- SCARTATO dai filtri: %s ---", esito.motivo_scarto)
        elif esito.punteggio is None:
            log.warning("--- NESSUNA VALUTAZIONE per %s: l'agente non ha chiamato valutazione_annuncio ---", a.id)
        else:
            p = esito.punteggio
            log.info("--- VALUTAZIONE ---\n%s\nscore modello %d + bonus %d (zona %s) = score %d",
                     _json(p.valutazione.model_dump()), p.valutazione.score, p.bonus, p.zona, p.score)
            valutati.append((a, esito))
            if esito.lettera is not None:
                log.info("--- COVER LETTER (%s) → %s ---\n%s", esito.lettera.lingua, esito.lettera.percorso,
                         esito.lettera.testo)
            elif p.score >= lettera["soglia_score"]:
                log.warning("--- NESSUNA COVER LETTER per %s: sopra la soglia ma non scritta ---", a.id)

    log.info("=" * 100)
    log.info("Annunci valutati, per score:")
    for a, esito in sorted(valutati, key=lambda v: v[1].punteggio.score, reverse=True):
        segno = "  lettera" if esito.lettera is not None else ""
        log.info("  %3d  %s — %s (%s)%s", esito.punteggio.score, a.titolo, a.azienda, a.localita, segno)
    scartati = sum(1 for es in contesto.esiti.values() if es.motivo_scarto)
    lettere = sum(1 for _, es in valutati if es.lettera is not None)
    log.info("Fine: %d estrazioni su %d annunci; %d scartati dai filtri, %d valutati, %d cover letter",
             riusciti, len(nuovi), scartati, len(valutati), lettere)
    print(f"Fatto: {riusciti}/{len(nuovi)} estrazioni, {scartati} scartati, {len(valutati)} valutati, "
          f"{lettere} cover letter — {file_log}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
