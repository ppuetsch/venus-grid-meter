import logging
from collections.abc import Callable, Iterator

import pytest
from bausteine import tasmota_status
from http_geraet import HttpGeraet, http_geraet

from venus_grid_meter import ehz_abfrage
from venus_grid_meter.ehz import Ehzmeldung
from venus_grid_meter.ehz_abfrage import EhzAbfrage, ehz_abfrage_starten


class Abfrage:
    def __init__(self, tasmota: HttpGeraet) -> None:
        self.wird_gebraucht = True
        self.empfangene: list[Ehzmeldung] = []
        self._tasmota = tasmota
        self._abfrage = EhzAbfrage(tasmota.adresse, lambda: self.wird_gebraucht, self.empfangene.append)

    def __call__(self, antwort: bytes) -> list[float | None]:
        """Leistungen, die diese eine Abfrage weitergibt."""
        self._tasmota.antwort = antwort
        self.empfangene.clear()
        self._abfrage.einmal_abfragen()
        return [meldung.leistung for meldung in self.empfangene]


@pytest.fixture
def tasmota() -> Iterator[HttpGeraet]:
    with http_geraet(b"") as geraet:
        yield geraet


@pytest.fixture
def abfrage(tasmota: HttpGeraet) -> Abfrage:
    return Abfrage(tasmota)


def test_nur_geaenderte_werte_beweisen_dass_der_lesekopf_liest(abfrage: Abfrage) -> None:
    assert abfrage(tasmota_status(3000)) == []
    assert abfrage(tasmota_status(3000)) == []
    assert abfrage(tasmota_status(3001)) == [3001]
    assert abfrage(tasmota_status(3001)) == []


def test_auch_ein_geaenderter_zaehlerstand_beweist_es(abfrage: Abfrage) -> None:
    abfrage(tasmota_status(3000, bezug_wh=5))
    assert abfrage(tasmota_status(3000, bezug_wh=6)) == [3000]
    assert abfrage.empfangene[0].staende is not None


def test_solange_mqtt_liefert_wird_tasmota_nicht_belastet(abfrage: Abfrage, tasmota: HttpGeraet) -> None:
    abfrage.wird_gebraucht = False
    abfrage(tasmota_status(1))
    assert tasmota.abgefragte_pfade == []

    abfrage.wird_gebraucht = True
    abfrage(tasmota_status(1))
    assert tasmota.abgefragte_pfade == ["/cm?cmnd=Status%208"]


def test_unterschied_zu_einem_wert_vor_der_pause_beweist_nichts(abfrage: Abfrage) -> None:
    """Der Lesekopf kann in der Zwischenzeit verrutscht sein."""
    abfrage(tasmota_status(1))
    abfrage.wird_gebraucht = False
    abfrage(tasmota_status(2))
    abfrage.wird_gebraucht = True
    assert abfrage(tasmota_status(3)) == []


def test_unterschied_zu_einem_wert_vor_der_stoerung_beweist_nichts(
    abfrage: Abfrage, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO)
    abfrage(tasmota_status(1))
    assert abfrage(b"kaputt") == []
    assert abfrage(tasmota_status(3)) == []
    assert caplog.messages == [
        "Web-API des Lesekopfs gestört: UnbrauchbareNachricht: kein JSON-Objekt: b'kaputt'",
        "Web-API des Lesekopfs liefert wieder",
    ]


def test_laeuft_im_takt(monkeypatch: pytest.MonkeyPatch, tasmota: HttpGeraet) -> None:
    gestartete: dict[str, Callable[[], None]] = {}
    monkeypatch.setattr(ehz_abfrage, "im_takt_starten", gestartete.__setitem__)
    ehz_abfrage_starten(tasmota.adresse, lambda: True, lambda _: None)
    gestartete["Tasmota"]()
    assert len(tasmota.abgefragte_pfade) == 1
