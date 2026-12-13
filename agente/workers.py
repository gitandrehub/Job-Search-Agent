"""I lavoratori: prendono gli annunci dalla coda e li fanno passare per il grafo.

Cosa fa: prepara il `Contesto` di ogni lavoratore da config.yaml e avvia K thread che prendono un annuncio alla volta
dalla coda e lo chiudono con lo stato ("scartato", "valutato" o "errore") e l'esito.

A cosa serve: lo scraping mette gli annunci in coda e i lavoratori li elaborano in parallelo mentre lo scraping va
avanti. Gira in thread diversi: il `Contesto` lo usa solo il suo thread, mentre il grafo compilato e la `Coda` sono
condivisi e sicuri tra thread. Un errore su un annuncio non ferma il thread.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from pathlib import Path

from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.language_models import BaseChatModel
from langgraph.graph.state import CompiledStateGraph

from agente.cv_loader import leggi_cv
from agente.graph import elabora
from agente.cover_letter import leggi_esempi
from agente.nodes import Contesto
from agente.notion import Notion
from coda import Coda
from scraping.job_posting import Annuncio

log = logging.getLogger(__name__)


def crea_contesto(cfg: dict, env: dict[str, str], cartella: Path, llm: BaseChatModel) -> Contesto:
    candidato = cfg["candidato"]
    lettera = cfg["cover_letter"]
    return Contesto(llm_estrazione=llm, llm_valutazione=llm, max_caratteri=cfg["llm"]["max_description_chars"],
                    cv=leggi_cv(cartella / candidato["cv_completo"]), candidato=candidato,
                    filtri=cfg["filters"], scoring=cfg["scoring"], llm_lettera=llm, lettera=lettera,
                    esempi=leggi_esempi(cartella / lettera["esempi"]), cartella_lettere=cartella / lettera["cartella"],
                    notion=Notion(env[cfg["notion"]["api_key_env"]], cfg["notion"]["database_id"]))


def elabora_annuncio(grafo: CompiledStateGraph, contesto: Contesto, a: Annuncio,
                     callbacks: list[BaseCallbackHandler] | None = None) -> tuple[str, dict]:
    s = elabora(grafo, a, contesto, callbacks)
    return ("scartato" if s.motivo_scarto else "valutato"), s.model_dump(mode="json", exclude={"annuncio"})


def lavora(coda: Coda, elabora_uno: Callable[[Annuncio], tuple[str, dict]], basta: threading.Event,
           attesa_s: float) -> None:
    while True:
        try:
            a = coda.prendi()
        except Exception:
            log.exception("Coda non leggibile: si riprova tra %s s", attesa_s)
            basta.wait(attesa_s)
            continue
        if a is None:
            if basta.is_set():
                return
            basta.wait(attesa_s)
            continue
        log.info("Agente: %s — %s (%s)", a.titolo, a.azienda, a.id)
        try:
            stato, esito = elabora_uno(a)
        except Exception as e:
            log.exception("Agente: errore su %s", a.id)
            stato, esito = "errore", {"errore": f"{type(e).__name__}: {e}"}
        try:
            coda.chiudi(a.id, stato, esito)
        except Exception:
            log.exception("Coda non scrivibile: esito di %s non salvato", a.id)
        score = (esito.get("punteggio") or {}).get("score")
        dettaglio = score if score is not None else esito.get("motivo_scarto") or esito.get("errore", "")
        log.info("Agente: %s → %s %s", a.id, stato, dettaglio)


def avvia_lavoratori(k: int, coda: Coda, fabbrica: Callable[[], Callable[[Annuncio], tuple[str, dict]]],
                     basta: threading.Event, attesa_s: float) -> list[threading.Thread]:
    lavoratori = []
    for i in range(1, k + 1):
        t = threading.Thread(target=lavora, args=(coda, fabbrica(), basta, attesa_s), name=f"agente-{i}",
                             daemon=True)
        t.start()
        lavoratori.append(t)
    return lavoratori
