from scraping.annuncio import Annuncio, chiave


def test_chiave_uguale_con_nome_azienda_lungo() -> None:
    assert chiave("AI Engineer", "BIP") == chiave("AI Engineer", "BIP - Business Integration Partners")


def test_chiave_ignora_maiuscole_punteggiatura_e_parentesi() -> None:
    assert chiave("A.I. Engineer (m/f)", "Acme") == chiave("ai engineer", "ACME")


def test_chiave_diversa_per_azienda_diversa() -> None:
    assert chiave("AI Engineer", "Acme") != chiave("AI Engineer", "Globex")


def test_chiave_con_azienda_vuota() -> None:
    assert chiave("AI Engineer", "") == chiave("AI Engineer", "")


def test_annuncio_nuovo_non_e_gia_visto() -> None:
    a = Annuncio(id="li-1", sito="LinkedIn", url="u", titolo="t", azienda="a", localita="l",
                 data_pubblicazione=None, ricerca_remota=False, descrizione=None)
    assert a.gia_visto is False and a.id_visto is None
