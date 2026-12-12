import pytest
from pydantic import ValidationError

from agente.schema import Estrazione

# Una risposta nel formato del vecchio SCHEMA (campi del passo 2a) più le competenze.
VALIDA = {
    "lingua_annuncio": "Italiano",
    "mansioni": "sviluppa pipeline di dati e servizi per portare modelli ML in produzione",
    "pertinenza_ai": "parziale",
    "competenze_obbligatorie": ["Python", "SQL", "Docker"],
    "competenze_gradite": ["Kubernetes"],
    "modalita_testo": "sede di Torino, ibrido",
    "modalita": "Ibrido",
    "anni_esperienza_testo": "almeno 2 anni di esperienza",
    "anni_esperienza_min": 2,
    "seniority": "mid",
    "contratto_testo": "contratto a tempo indeterminato",
    "tipo_contratto": "indeterminato",
    "ral_testo": "30-35k",
    "ral_min_annua_eur": 30000,
    "ral_max_annua_eur": 35000,
    "benefit": "buoni pasto, smart working",
}


def test_estrazione_valida_dal_vecchio_formato() -> None:
    e = Estrazione.model_validate(VALIDA)
    assert e.anni_esperienza_min == 2
    assert e.competenze_obbligatorie == ["Python", "SQL", "Docker"]


def test_ral_minima_piu_alta_della_massima_rifiutata() -> None:
    with pytest.raises(ValidationError, match="ral_min_annua_eur"):
        Estrazione.model_validate({**VALIDA, "ral_min_annua_eur": 40000, "ral_max_annua_eur": 35000})


def test_anni_negativi_rifiutati() -> None:
    with pytest.raises(ValidationError):
        Estrazione.model_validate({**VALIDA, "anni_esperienza_min": -1})


def test_ral_zero_rifiutata() -> None:
    with pytest.raises(ValidationError):
        Estrazione.model_validate({**VALIDA, "ral_min_annua_eur": 0})


def test_valore_fuori_enum_rifiutato() -> None:
    with pytest.raises(ValidationError):
        Estrazione.model_validate({**VALIDA, "modalita": "Smart working"})


def test_ral_e_anni_null_accettati() -> None:
    e = Estrazione.model_validate({**VALIDA, "ral_testo": None, "ral_min_annua_eur": None,
                                   "ral_max_annua_eur": None, "anni_esperienza_min": None})
    assert e.ral_min_annua_eur is None and e.anni_esperienza_min is None


def test_campo_mancante_rifiutato() -> None:
    senza = {k: v for k, v in VALIDA.items() if k != "seniority"}
    with pytest.raises(ValidationError):
        Estrazione.model_validate(senza)


def test_lo_schema_porta_le_regole_al_modello() -> None:
    """Le description sono le regole del prompt: devono finire nello schema JSON che riceve il modello."""
    schema = Estrazione.model_json_schema()
    assert list(schema["properties"])[:3] == ["lingua_annuncio", "mansioni", "pertinenza_ai"]
    assert "preferenziale" in schema["properties"]["anni_esperienza_min"]["description"]
