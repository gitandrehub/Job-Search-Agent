from __future__ import annotations

from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from agente.schema import Estrazione
from agente.tools import Contesto, estrazione_feature, messaggi_estrazione, pulisci_descrizione
from scraping.annuncio import Annuncio
from tests.test_schema import VALIDA


class LlmFinto:
    """Al posto del modello: `with_structured_output(..., include_raw=True)` restituisce, una per chiamata,
    le risposte date (un dict già validato o un errore di parsing) e ricorda i messaggi ricevuti."""

    def __init__(self, risposte: list[dict | Exception]) -> None:
        self.risposte = list(risposte)
        self.messaggi: list[list] = []

    def with_structured_output(self, schema: type, include_raw: bool = False) -> LlmFinto:
        assert schema is Estrazione and include_raw
        return self

    def invoke(self, messaggi: list) -> dict:
        self.messaggi.append(messaggi)
        r = self.risposte.pop(0)
        if isinstance(r, Exception):
            return {"raw": None, "parsed": None, "parsing_error": r}
        return {"raw": None, "parsed": Estrazione.model_validate(r), "parsing_error": None}


def annuncio(id_: str = "in-1", descrizione: str | None = "Cerchiamo un AI engineer con Python.") -> Annuncio:
    return Annuncio(id=id_, sito="Indeed", url="https://example.com", titolo="AI Engineer", azienda="Acme",
                    localita="Torino", data_pubblicazione="2026-12-11", ricerca_remota=False, descrizione=descrizione)


def esegui_tool(llm: LlmFinto, id_annuncio: str = "in-1", a: Annuncio | None = None,
                max_caratteri: int = 15000) -> tuple[str, Estrazione | None]:
    """Chiama la funzione del tool con un runtime finto: serve solo `.context`."""
    a = a or annuncio()
    runtime = SimpleNamespace(context=Contesto(annunci={a.id: a}, llm_estrazione=llm, max_caratteri=max_caratteri))
    return estrazione_feature.func(id_annuncio=id_annuncio, runtime=runtime)


def errore_di_parsing() -> ValidationError:
    try:
        Estrazione.model_validate({**VALIDA, "ral_min_annua_eur": 9, "ral_max_annua_eur": 1})
    except ValidationError as e:
        return e
    raise AssertionError


def test_estrazione_restituisce_estrazione_validata() -> None:
    testo, e = esegui_tool(LlmFinto([VALIDA]))
    assert e is not None and e.anni_esperienza_min == 2
    assert "in-1" in testo and "pertinenza_ai=parziale" in testo


def test_riprova_una_volta_se_la_risposta_non_e_valida() -> None:
    llm = LlmFinto([errore_di_parsing(), VALIDA])
    _, e = esegui_tool(llm)
    assert e is not None
    assert len(llm.messaggi) == 2


def test_errore_dopo_due_risposte_non_valide() -> None:
    with pytest.raises(ValidationError):
        esegui_tool(LlmFinto([errore_di_parsing(), errore_di_parsing()]))


def test_id_inesistente_risponde_con_errore_all_agente() -> None:
    llm = LlmFinto([])
    testo, e = esegui_tool(llm, id_annuncio="li-999")
    assert e is None
    assert "li-999" in testo and "in-1" in testo
    assert llm.messaggi == []   # nessuna chiamata al modello


def test_descrizione_none_non_rompe() -> None:
    llm = LlmFinto([])
    testo, e = esegui_tool(llm, a=annuncio(descrizione=None))
    assert e is None and "descrizione" in testo
    assert llm.messaggi == []


def test_descrizione_ripulita_e_accorciata() -> None:
    llm = LlmFinto([VALIDA])
    esegui_tool(llm, a=annuncio(descrizione="**Requisiti**\n" + "x" * 500), max_caratteri=100)
    testo_annuncio = llm.messaggi[0][1].content
    assert "**" not in testo_annuncio
    assert "x" * 101 not in testo_annuncio


def test_pulisci_descrizione_riunisce_le_frasi_spezzate_dal_grassetto() -> None:
    assert pulisci_descrizione("Lavorerai con\n**Python**\ne SQL.") == "Lavorerai con Python e SQL."


def test_messaggi_contengono_titolo_azienda_e_localita() -> None:
    testo = messaggi_estrazione(annuncio(), 15000)[1].content
    assert "Titolo: AI Engineer" in testo and "Azienda: Acme" in testo and "Località: Torino" in testo
