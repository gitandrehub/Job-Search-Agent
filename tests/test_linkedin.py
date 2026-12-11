from datetime import date

from jobspy.model import JobPost, Location, ScraperInput

from scraping.annuncio import Annuncio
from scraping.linkedin import RicercaLinkedIn, cerca_linkedin, scarica_descrizione

ERRORE_429 = "response status code 429 (blocked: use a proxy)"


def cfg(*ricerche: dict, risultati: int = 100) -> dict:
    return {"linkedin": {"keywords": '"AI Engineer"', "results_per_query": risultati, "full_time_only": True,
                         "pause_between_requests_s": [4, 8], "searches": list(ricerche)}}


def post(n: int) -> JobPost:
    return JobPost(id=f"li-{n}", job_url=f"https://www.linkedin.com/jobs/view/{n}", title="AI Engineer",
                   company="Acme", location=Location(city="Torino", state="Piemonte", country="italy"),
                   date_posted=date(2026, 12, 11))


class ScraperFinto:
    """Al posto di RicercaLinkedIn: a ogni chiamata restituisce la risposta successiva (annunci, errore)."""

    def __init__(self, *risposte: tuple[list[JobPost], str | None]) -> None:
        self.risposte = list(risposte)
        self.extra_params: dict[str, str] = {}
        self.error: str | None = None
        self.input: list[ScraperInput] = []
        self.parametri: list[dict[str, str]] = []

    def scrape(self, scraper_input: ScraperInput) -> list[JobPost]:
        self.input.append(scraper_input)
        self.parametri.append(dict(self.extra_params))
        annunci, self.error = self.risposte.pop(0)
        return annunci


class Pause:
    def __init__(self) -> None:
        self.secondi: list[float] = []

    def __call__(self, s: float) -> None:
        self.secondi.append(s)


def test_annunci_linkedin_senza_descrizione() -> None:
    scraper = ScraperFinto(([post(1)], None))
    a = cerca_linkedin(cfg({"location": "Piedmont, Italy"}), 24, scraper, dormi=Pause())[0]
    assert (a.id, a.sito, a.titolo, a.azienda) == ("li-1", "LinkedIn", "AI Engineer", "Acme")
    assert a.localita == "Torino, Piemonte, Italy"
    assert a.data_pubblicazione == "2026-12-11"
    assert a.descrizione is None
    assert scraper.input[0].hours_old == 24


def test_dopo_un_429_riprende_dall_offset_raggiunto() -> None:
    scraper = ScraperFinto(([post(1), post(2)], ERRORE_429), ([post(3)], None))
    pause = Pause()
    annunci = cerca_linkedin(cfg({"location": "Piedmont, Italy"}), 24, scraper, dormi=pause)
    assert [a.id for a in annunci] == ["li-1", "li-2", "li-3"]
    assert scraper.input[1].offset == 2
    assert scraper.input[1].results_wanted == 98
    assert pause.secondi[0] >= 30          # attesa dopo il 429


def test_429_continuo_si_ferma_dopo_quattro_tentativi() -> None:
    scraper = ScraperFinto(*[([], ERRORE_429)] * 4)
    cerca_linkedin(cfg({"location": "Piedmont, Italy"}), 24, scraper, dormi=Pause())
    assert len(scraper.input) == 4


def test_ricerca_remota_aggiunge_f_WT() -> None:
    scraper = ScraperFinto(([], None), ([], None))
    cerca_linkedin(cfg({"location": "Piedmont, Italy"}, {"location": "Italy", "remote": True}), 24, scraper,
                   dormi=Pause())
    assert scraper.parametri == [{"f_JT": "F"}, {"f_JT": "F", "f_WT": "2"}]


def test_annunci_della_ricerca_remota_segnati() -> None:
    scraper = ScraperFinto(([post(1)], None))
    a = cerca_linkedin(cfg({"location": "Italy", "remote": True}), 24, scraper, dormi=Pause())[0]
    assert a.ricerca_remota is True


def test_errore_non_429_passa_alla_ricerca_successiva() -> None:
    scraper = ScraperFinto(([], "unexpected page with no jobs (blocked?)"), ([post(2)], None))
    annunci = cerca_linkedin(cfg({"location": "Piedmont, Italy"}, {"location": "Liguria, Italy"}), 24, scraper,
                             dormi=Pause())
    assert [a.id for a in annunci] == ["li-2"]
    assert len(scraper.input) == 2         # nessun nuovo tentativo sulla prima ricerca


def test_stesso_annuncio_in_due_zone_compare_una_volta() -> None:
    scraper = ScraperFinto(([post(1)], None), ([post(1)], None))
    annunci = cerca_linkedin(cfg({"location": "Piedmont, Italy"}, {"location": "Italy", "remote": True}), 24,
                             scraper, dormi=Pause())
    assert [a.id for a in annunci] == ["li-1"]


def test_ricerca_linkedin_aggiunge_i_parametri_extra() -> None:
    scraper = RicercaLinkedIn()
    scraper.scraper_input = ScraperInput(site_name="linkedin", search_term="AI", location="Italy", hours_old=24)
    scraper.extra_params = {"f_JT": "F", "f_WT": "2"}
    params = scraper._search_params()
    assert params["f_JT"] == "F" and params["f_WT"] == "2"
    assert params["f_TPR"] == "r86400" and params["keywords"] == "AI"


class DettagliFinti:
    """Al posto di RicercaLinkedIn per _fetch_details: restituisce le risposte preparate, una per chiamata."""

    def __init__(self, *risposte: dict) -> None:
        self.risposte = list(risposte)
        self.chiamate: list[str] = []

    def _fetch_details(self, job_id: str) -> dict:
        self.chiamate.append(job_id)
        return self.risposte.pop(0)


def annuncio_linkedin() -> Annuncio:
    return Annuncio(id="li-42", sito="LinkedIn", url="u", titolo="AI Engineer", azienda="Acme", localita="Torino",
                    data_pubblicazione=None, ricerca_remota=False, descrizione=None)


def test_descrizione_al_primo_tentativo() -> None:
    scraper, a, pause = DettagliFinti({"description": "Testo"}), annuncio_linkedin(), Pause()
    assert scarica_descrizione(scraper, a, (4, 8), 3, dormi=pause) is True
    assert a.descrizione == "Testo"
    assert scraper.chiamate == ["42"]            # id senza il prefisso "li-"
    assert 4 <= pause.secondi[0] <= 8            # prima pagina: solo la pausa normale


def test_riprova_quando_la_descrizione_e_vuota() -> None:
    scraper, a, pause = DettagliFinti({}, {"description": "Testo"}), annuncio_linkedin(), Pause()
    assert scarica_descrizione(scraper, a, (4, 8), 3, dormi=pause) is True
    assert len(scraper.chiamate) == 2
    assert pause.secondi[1] >= 30 + 4            # dal secondo tentativo aspetta di più
    assert a.descrizione == "Testo"


def test_restituisce_false_dopo_tutti_i_tentativi() -> None:
    scraper, a = DettagliFinti({}, {"description": None}, {}), annuncio_linkedin()
    assert scarica_descrizione(scraper, a, (4, 8), 3, dormi=Pause()) is False
    assert len(scraper.chiamate) == 3
    assert a.descrizione is None
