from datetime import date

import pandas as pd

from scraping.altri_siti import cerca_altri_siti

CFG = {
    "linkedin": {"keywords": '"AI Engineer"', "full_time_only": True},
    "other_sites": {
        "sites": ["indeed", "glassdoor"],
        "keywords": "",
        "results_per_query": 50,
        "searches": [{"location": "Piemonte", "country": "italy"}],
    },
}


def riga(id_: str, **campi) -> dict:
    base = {"id": id_, "job_url": f"https://x/{id_}", "title": "AI Engineer", "company": "Acme",
            "location": "Torino, Piemonte, IT", "date_posted": date(2026, 12, 11), "description": "Testo"}
    return base | campi


def scrape_finto(risultati: dict[str, list[dict]], chiamate: list[dict] | None = None):
    """Restituisce le righe preparate per sito; un'eccezione nella lista viene sollevata."""
    def scrape(**kw):
        if chiamate is not None:
            chiamate.append(kw)
        r = risultati.get(kw["site_name"][0], [])
        if isinstance(r, Exception):
            raise r
        return pd.DataFrame(r)
    return scrape


def niente(_: float) -> None:
    pass


def test_converte_le_righe_in_annunci_con_descrizione() -> None:
    annunci = cerca_altri_siti(CFG, 24, scrape=scrape_finto({"indeed": [riga("in-1")]}), dormi=niente)
    assert len(annunci) == 1
    a = annunci[0]
    assert (a.id, a.sito, a.url, a.titolo, a.azienda) == ("in-1", "Indeed", "https://x/in-1", "AI Engineer", "Acme")
    assert a.localita == "Torino, Piemonte, IT"
    assert a.data_pubblicazione == "2026-12-11"
    assert a.descrizione == "Testo"
    assert a.ricerca_remota is False


def test_nan_diventano_stringhe_vuote_o_none() -> None:
    nan = float("nan")
    righe = [riga("in-1", company=nan, location=None, description=nan, date_posted=nan)]
    a = cerca_altri_siti(CFG, 24, scrape=scrape_finto({"indeed": righe}), dormi=niente)[0]
    assert (a.azienda, a.localita, a.descrizione, a.data_pubblicazione) == ("", "", "", None)


def test_un_sito_in_errore_non_ferma_gli_altri() -> None:
    scrape = scrape_finto({"indeed": RuntimeError("Indeed non risponde"), "glassdoor": [riga("gd-1")]})
    annunci = cerca_altri_siti(CFG, 24, scrape=scrape, dormi=niente)
    assert [a.id for a in annunci] == ["gd-1"]


def test_stesso_id_in_due_ricerche_compare_una_volta() -> None:
    cfg = CFG | {"other_sites": CFG["other_sites"] | {
        "sites": ["indeed"],
        "searches": [{"location": "Piemonte", "country": "italy"}, {"country": "italy", "remote": True}],
    }}
    annunci = cerca_altri_siti(cfg, 24, scrape=scrape_finto({"indeed": [riga("in-1")]}), dormi=niente)
    assert [a.id for a in annunci] == ["in-1"]


def test_passa_a_jobspy_finestra_descrizione_e_tempo_pieno() -> None:
    chiamate: list[dict] = []
    cerca_altri_siti(CFG, 24, scrape=scrape_finto({}, chiamate), dormi=niente)
    kw = chiamate[0]
    assert kw["hours_old"] == 24
    assert kw["fetch_description"] is True
    assert kw["job_type"] == "fulltime"
    assert kw["country_indeed"] == "italy"
    assert kw["search_term"] == '"AI Engineer"'   # keywords vuote → quelle di LinkedIn


def test_ricerca_remota_segnata_negli_annunci() -> None:
    cfg = CFG | {"other_sites": CFG["other_sites"] | {
        "sites": ["indeed"], "searches": [{"country": "italy", "remote": True}]}}
    a = cerca_altri_siti(cfg, 24, scrape=scrape_finto({"indeed": [riga("in-1")]}), dormi=niente)[0]
    assert a.ricerca_remota is True
