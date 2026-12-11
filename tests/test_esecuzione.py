import json
from datetime import date
from pathlib import Path

from scraping.annuncio import Annuncio, chiave
from scraping.esecuzione import aggiorna_seen, deduplica, esegui, leggi_seen

GIORNO = date(2026, 12, 11)
FILTRI = {"title_exclude": r"\b(senior|stage)\b", "allowed_locations": ["torino", "piemonte"]}


def annuncio(id_: str, titolo: str = "AI Engineer", azienda: str = "Acme", localita: str = "Torino") -> Annuncio:
    linkedin = id_.startswith("li-")
    return Annuncio(id=id_, sito="LinkedIn" if linkedin else "Indeed", url=f"https://x/{id_}", titolo=titolo,
                    azienda=azienda, localita=localita, data_pubblicazione="2026-12-11", ricerca_remota=False,
                    descrizione=None if linkedin else "Testo Indeed")


class Descrivi:
    """Al posto di scarica_descrizione: registra gli annunci per cui si aprirebbe la pagina LinkedIn."""

    def __init__(self, riesce: bool = True) -> None:
        self.riesce = riesce
        self.aperti: list[str] = []

    def __call__(self, a: Annuncio) -> bool:
        self.aperti.append(a.id)
        if self.riesce:
            a.descrizione = "Testo LinkedIn"
        return self.riesce


def lancia(tmp_path: Path, altri: list[Annuncio], linkedin: list[Annuncio],
           descrivi: Descrivi | None = None) -> tuple[list[dict], Descrivi]:
    descrivi = descrivi or Descrivi()
    percorso = esegui(lambda: altri, lambda: linkedin, descrivi, FILTRI, tmp_path, GIORNO)
    assert percorso == tmp_path / "annunci" / "2026-12-11.json"
    return json.loads(percorso.read_text(encoding="utf-8")), descrivi


def scartati(tmp_path: Path) -> list[dict]:
    return json.loads((tmp_path / "scartati" / "2026-12-11.json").read_text(encoding="utf-8"))


def test_deduplica_tiene_il_primo() -> None:
    assert [a.id for a in deduplica([annuncio("in-1"), annuncio("li-1"), annuncio("in-2", azienda="Globex")])] \
        == ["in-1", "in-2"]


def test_stesso_annuncio_su_indeed_e_linkedin_tiene_indeed_e_non_apre_linkedin(tmp_path: Path) -> None:
    file, descrivi = lancia(tmp_path, [annuncio("in-1")], [annuncio("li-1")])
    assert [a["id"] for a in file] == ["in-1"]
    assert descrivi.aperti == []


def test_annuncio_scartato_dal_prefiltro_va_negli_scartati_e_non_apre_linkedin(tmp_path: Path) -> None:
    file, descrivi = lancia(tmp_path, [], [annuncio("li-1", titolo="Senior AI Engineer"),
                                           annuncio("li-2", localita="Milano")])
    assert file == []
    assert descrivi.aperti == []
    assert [(s["id"], s["motivo"]) for s in scartati(tmp_path)] == [("li-1", "titolo"), ("li-2", "località fuori zona")]
    assert leggi_seen(tmp_path / "seen.json") == {}


def test_annuncio_gia_visto_resta_nel_file_segnato_e_non_apre_linkedin(tmp_path: Path) -> None:
    aggiorna_seen({chiave("AI Engineer", "Acme"): "li-1"}, tmp_path / "seen.json")
    file, descrivi = lancia(tmp_path, [], [annuncio("li-1")])
    assert descrivi.aperti == []
    assert [(a["id"], a["gia_visto"], a["id_visto"], a["descrizione"]) for a in file] == [("li-1", True, "li-1", None)]


def test_gia_visto_su_altro_sito_porta_l_id_della_prima_volta(tmp_path: Path) -> None:
    aggiorna_seen({chiave("AI Engineer", "Acme"): "li-1"}, tmp_path / "seen.json")
    file, _ = lancia(tmp_path, [annuncio("in-9")], [])
    assert (file[0]["id"], file[0]["id_visto"]) == ("in-9", "li-1")
    assert leggi_seen(tmp_path / "seen.json") == {chiave("AI Engineer", "Acme"): "li-1"}


def test_linkedin_senza_descrizione_esclusa_dal_file_e_dal_seen(tmp_path: Path) -> None:
    file, descrivi = lancia(tmp_path, [], [annuncio("li-1")], Descrivi(riesce=False))
    assert descrivi.aperti == ["li-1"]
    assert file == []
    assert leggi_seen(tmp_path / "seen.json") == {}


def test_annuncio_nuovo_linkedin_con_descrizione_entra_nel_file_e_nel_seen(tmp_path: Path) -> None:
    file, descrivi = lancia(tmp_path, [], [annuncio("li-1")])
    assert descrivi.aperti == ["li-1"]
    assert (file[0]["descrizione"], file[0]["gia_visto"], file[0]["id_visto"]) == ("Testo LinkedIn", False, None)
    assert leggi_seen(tmp_path / "seen.json") == {chiave("AI Engineer", "Acme"): "li-1"}


def test_nessun_annuncio_scrive_lista_vuota(tmp_path: Path) -> None:
    file, _ = lancia(tmp_path, [], [])
    assert file == []
    assert scartati(tmp_path) == []


def test_seen_unisce_le_chiavi_dei_giorni_precedenti(tmp_path: Path) -> None:
    aggiorna_seen({"k:vecchio|acme": "li-0"}, tmp_path / "seen.json")
    lancia(tmp_path, [annuncio("in-1")], [])
    assert leggi_seen(tmp_path / "seen.json") == {"k:vecchio|acme": "li-0", chiave("AI Engineer", "Acme"): "in-1"}


def test_aggiorna_seen_non_sovrascrive_l_id_della_prima_volta(tmp_path: Path) -> None:
    aggiorna_seen({"k": "li-1"}, tmp_path / "seen.json")
    aggiorna_seen({"k": "in-9"}, tmp_path / "seen.json")
    assert leggi_seen(tmp_path / "seen.json") == {"k": "li-1"}


def test_leggi_seen_senza_file_restituisce_vuoto(tmp_path: Path) -> None:
    assert leggi_seen(tmp_path / "seen.json") == {}


def test_file_del_giorno_e_json_valido_con_accenti(tmp_path: Path) -> None:
    lancia(tmp_path, [annuncio("in-1", azienda="Società Più")], [])
    testo = (tmp_path / "annunci" / "2026-12-11.json").read_text(encoding="utf-8")
    assert "Società Più" in testo            # accenti scritti come sono, non à
    assert json.loads(testo)[0]["azienda"] == "Società Più"
