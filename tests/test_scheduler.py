import datetime as dt
import logging

import pytest
import schedule

import scheduler


@pytest.fixture(autouse=True)
def scheduler_vuoto():
    """`schedule` tiene i job in un oggetto globale: ogni test parte e finisce senza job."""
    schedule.clear()
    yield
    schedule.clear()


def test_eccezione_nell_esecuzione_non_ferma_lo_scheduler(caplog: pytest.LogCaptureFixture) -> None:
    def esecuzione_che_fallisce() -> None:
        raise RuntimeError("LinkedIn non risponde")

    with caplog.at_level(logging.ERROR):
        scheduler.esecuzione_protetta(esecuzione_che_fallisce)   # non deve sollevare
    assert "LinkedIn non risponde" in caplog.text


def test_esecuzione_programmata_all_orario_del_config() -> None:
    chiamate: list[str] = []
    job = scheduler.programma({"scheduler": {"orario": "18:00"}}, lambda: chiamate.append("x"))
    assert schedule.get_jobs() == [job]
    assert (job.unit, job.interval, job.at_time) == ("days", 1, dt.time(18, 0))
    job.run()
    assert chiamate == ["x"]


def test_job_programmato_usa_l_esecuzione_protetta() -> None:
    def esecuzione_che_fallisce() -> None:
        raise RuntimeError("errore")

    job = scheduler.programma({"scheduler": {"orario": "18:00"}}, esecuzione_che_fallisce)
    job.run()                                                   # l'eccezione non arriva al ciclo di schedule
    assert schedule.get_jobs() == [job]                         # e il job resta programmato per domani
