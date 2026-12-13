"""Il programma da lasciare acceso: ogni giorno all'orario di config.yaml cerca gli annunci (passo 1) e li fa
passare per il grafo dei passi 2a → 6 man mano che arrivano.

Lo scraping mette ogni annuncio nuovo in una coda SQLite (`coda.py`); `coda.lavoratori` thread li prendono, uno
annuncio a testa, e li fanno passare per il grafo (`agente/graph.py`). Alla partenza finisce anche quelli rimasti in coda dalle volte prima.

Uso:
    python scheduler.py          # resta acceso e lancia la ricerca ogni giorno all'orario di config.yaml
    python scheduler.py --ora    # una ricerca subito, si finisce la coda, poi esce
    python scheduler.py --app    # come il primo, in più accende la UI (web-app/) e la apre nel browser; va anche con --ora
"""

from __future__ import annotations

import argparse
import importlib.util
import logging
import sys
import threading
import time
import webbrowser
from collections.abc import Callable
from datetime import date
from pathlib import Path

import schedule
import yaml

from agente.graph import crea_checkpointer, crea_grafo
from agente.workers import avvia_lavoratori, crea_contesto, elabora_annuncio
from agente.llm import configura_langsmith, crea_llm, leggi_env
from coda import Coda
from scraping.indeed_glassdoor import cerca_altri_siti
from scraping.job_posting import Annuncio
from scraping.daily_run import esegui
from scraping.linkedin import RicercaLinkedIn, cerca_linkedin, scarica_descrizione

CARTELLA = Path(__file__).resolve().parent
log = logging.getLogger("scheduler")


def carica_config(percorso: Path) -> dict:
    return yaml.safe_load(percorso.read_text(encoding="utf-8"))


def configura_log(cartella_dati: Path) -> None:
    """Log a terminale e in `scraping.log`: lo script resta acceso per giorni, il file tiene la storia."""
    cartella_dati.mkdir(parents=True, exist_ok=True)
    # il nome del thread: con più lavoratori le righe di annunci diversi si alternano
    formato = logging.Formatter("%(asctime)s %(levelname)-7s [%(threadName)s] %(message)s", "%Y-%m-%d %H:%M:%S")
    gestori: list[logging.Handler] = [logging.StreamHandler(sys.stdout),
                                      logging.FileHandler(cartella_dati / "scraping.log", encoding="utf-8")]
    radice = logging.getLogger()
    radice.setLevel(logging.INFO)
    for g in gestori:
        g.setFormatter(formato)
        radice.addHandler(g)
    # le librerie HTTP scrivono ogni richiesta: nel log non servono
    for rumoroso in ("httpx", "httpcore", "openai"):
        logging.getLogger(rumoroso).setLevel(logging.WARNING)


def riprova_errori(cfg: dict, coda: Coda) -> None:
    """Gli annunci in errore con tentativi rimasti tornano in coda: si riprendono dal nodo fallito."""
    if n := coda.riprova_errori(cfg["coda"]["max_tentativi"]):
        log.info("%d annunci in errore tornano in coda: si riprendono dal nodo fallito", n)


def lavoro_del_giorno(cfg: dict, coda: Coda) -> Path:
    """Un'esecuzione completa con i siti veri; ogni annuncio nuovo va in coda appena ha la descrizione.
    Prima rimette in coda gli errori. Uno scraper LinkedIn nuovo per ogni esecuzione: sessione pulita."""
    riprova_errori(cfg, coda)
    ore = cfg["scraping"]["ore_finestra"]
    pausa = tuple(cfg["linkedin"]["pause_between_requests_s"])
    tentativi = cfg["scraping"]["linkedin_tentativi_descrizione"]
    scraper = RicercaLinkedIn()
    giorno = date.today()
    log.info("Ricerca degli annunci delle ultime %d ore", ore)
    return esegui(
        cerca_altri=lambda: cerca_altri_siti(cfg, ore),
        cerca_li=lambda: cerca_linkedin(cfg, ore, scraper),
        descrivi=lambda a: scarica_descrizione(scraper, a, pausa, tentativi),
        filtri=cfg["filters"],
        cartella_dati=CARTELLA / cfg["scraping"]["cartella_dati"],
        giorno=giorno,
        pubblica=lambda a: coda.aggiungi(a, giorno),
    )


def avvia_agenti(cfg: dict, coda: Coda, basta: threading.Event) -> list[threading.Thread]:
    """Prepara grafo e checkpoint (condivisi) e un modello e un contesto per lavoratore, poi avvia i
    `coda.lavoratori` thread. Tutto si prepara qui, nel thread principale: una chiave mancante ferma subito il
    programma."""
    env = leggi_env(CARTELLA / cfg["env_file"])
    configura_langsmith(cfg, env)
    checkpoint = CARTELLA / cfg["scraping"]["cartella_dati"] / cfg["coda"]["checkpoint"]
    grafo = crea_grafo(crea_checkpointer(checkpoint))

    def fabbrica() -> Callable[[Annuncio], tuple[str, dict]]:
        contesto = crea_contesto(cfg, env, CARTELLA, crea_llm(cfg, env))   # uno per lavoratore
        return lambda a: elabora_annuncio(grafo, contesto, a)

    k = cfg["coda"]["lavoratori"]
    log.info("Avvio di %d lavoratori sul grafo", k)
    return avvia_lavoratori(k, coda, fabbrica, basta, cfg["coda"]["attesa_s"])


def avvia_app(cfg: dict, apri: Callable[[str], object] = webbrowser.open) -> str | None:
    """Accende il server della UI in un thread suo e apre la pagina; l'indirizzo, o None se la porta è occupata.

    `web-app/` ha il trattino e non si importa come pacchetto: si carica `server.py`, che importa `dati.py` dalla sua
    cartella. Con la porta occupata (per esempio `python web-app/server.py` già acceso) lo scheduler va avanti lo
    stesso: la UI non deve fermare la ricerca.
    """
    cartella = CARTELLA / "web-app"
    if str(cartella) not in sys.path:
        sys.path.insert(0, str(cartella))
    spec = importlib.util.spec_from_file_location("web_app_server", cartella / "server.py")
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    try:
        server = modulo.crea_server(cfg)
    except OSError as e:
        log.warning("UI non avviata, porta %s non disponibile: %s", cfg["web_app"]["porta"], e)
        return None
    threading.Thread(target=server.serve_forever, name="web-app", daemon=True).start()
    url = f"http://127.0.0.1:{server.server_address[1]}"
    log.info("UI su %s", url)
    apri(url)
    return url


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
    # il terminale di Windows può non essere UTF-8: un carattere che non sa scrivere diventa "?" invece di fermare
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--ora", action="store_true", help="una ricerca subito, si finisce la coda, poi esce")
    parser.add_argument("--app", action="store_true", help="accende la UI (web-app/) e la apre nel browser")
    args = parser.parse_args(argv)

    cfg = carica_config(CARTELLA / "config.yaml")
    cartella_dati = CARTELLA / cfg["scraping"]["cartella_dati"]
    configura_log(cartella_dati)
    coda = Coda(cartella_dati / cfg["coda"]["file"])
    if args.app:
        avvia_app(cfg)
    if interrotti := coda.riprendi_interrotti():
        log.info("%d annunci rimasti a metà dall'ultima volta: tornano in coda", interrotti)
    riprova_errori(cfg, coda)
    basta = threading.Event()
    lavoratori = avvia_agenti(cfg, coda, basta)

    if args.ora:
        lavoro_del_giorno(cfg, coda)   # a mano si vuole vedere l'errore per intero, quindi niente esecuzione protetta
        log.info("Scraping finito: i lavoratori finiscono gli annunci in coda")
        basta.set()
        for t in lavoratori:
            t.join()
        log.info("Coda vuota: fine")
        return 0

    job = programma(cfg, lambda: lavoro_del_giorno(cfg, coda))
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
