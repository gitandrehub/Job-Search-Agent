from scraping.annuncio import Annuncio
from scraping.filtri import motivo_scarto

FILTRI = {
    "title_exclude": r"\b(senior|sr\.?|lead|stage|intern|internship)\b",
    "allowed_locations": ["piedmont", "piemonte", "torino", "ticino"],
}


def annuncio(titolo: str, localita: str, remota: bool = False) -> Annuncio:
    return Annuncio(id="li-1", sito="LinkedIn", url="u", titolo=titolo, azienda="Acme", localita=localita,
                    data_pubblicazione=None, ricerca_remota=remota, descrizione=None)


def test_titolo_senior_scartato() -> None:
    assert motivo_scarto(annuncio("Senior AI Engineer", "Torino, Piedmont"), FILTRI) == "titolo"


def test_titolo_escluso_anche_in_maiuscolo() -> None:
    assert motivo_scarto(annuncio("AI ENGINEER - LEAD", "Torino"), FILTRI) == "titolo"


def test_titolo_junior_passa() -> None:
    assert motivo_scarto(annuncio("Junior ML Engineer", "Torino, Piedmont"), FILTRI) is None


def test_localita_fuori_zona_scartata() -> None:
    assert motivo_scarto(annuncio("ML Engineer", "Milano"), FILTRI) == "località fuori zona"


def test_ricerca_remota_ignora_la_localita() -> None:
    assert motivo_scarto(annuncio("ML Engineer", "Milano", remota=True), FILTRI) is None


def test_localita_vuota_in_ricerca_non_remota_scartata() -> None:
    assert motivo_scarto(annuncio("ML Engineer", ""), FILTRI) == "località fuori zona"


def test_titolo_controllato_prima_della_localita() -> None:
    assert motivo_scarto(annuncio("Senior ML Engineer", "Milano"), FILTRI) == "titolo"
