from collections.abc import Callable

import pytest

from venus_grid_meter import ehz_quelle
from venus_grid_meter.ehz import Ehzmeldung
from venus_grid_meter.ehz_quelle import ehz_quelle_starten
from venus_grid_meter.konfiguration import Broker, Konfiguration
from venus_grid_meter.messwerte import Zaehlerstaende

KONFIGURATION = Konfiguration(Broker("192.0.2.10", 1883, "venus", "geheim", "topic"), "192.0.2.11", "192.0.2.20")
FRISCH = Ehzmeldung(leistung=5, staende=None)
SAMMELMELDUNG = Ehzmeldung(leistung=None, staende=Zaehlerstaende(1, 2))

type Empfaenger = Callable[[Ehzmeldung], None]


class Wege:
    """Hält fest, womit die beiden Wege gestartet wurden."""

    jetzt = 100.0

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.empfangene: list[Ehzmeldung] = []
        monkeypatch.setattr(ehz_quelle, "monotonic", lambda: self.jetzt)
        monkeypatch.setattr(ehz_quelle, "ehz_empfang_starten", self._mqtt_starten)
        monkeypatch.setattr(ehz_quelle, "ehz_abfrage_starten", self._web_starten)
        ehz_quelle_starten(KONFIGURATION, self.empfangene.append)

    def _mqtt_starten(self, broker: Broker, empfangen: Empfaenger) -> None:
        assert broker == KONFIGURATION.broker
        self.ueber_mqtt = empfangen

    def _web_starten(self, adresse: str, wird_gebraucht: Callable[[], bool], empfangen: Empfaenger) -> None:
        assert adresse == "192.0.2.11"
        self.web_wird_gebraucht = wird_gebraucht
        self.ueber_web = empfangen


@pytest.fixture
def wege(monkeypatch: pytest.MonkeyPatch) -> Wege:
    return Wege(monkeypatch)


def test_beide_wege_liefern_an_denselben_empfaenger(wege: Wege) -> None:
    wege.ueber_mqtt(SAMMELMELDUNG)
    wege.ueber_web(FRISCH)
    assert wege.empfangene == [SAMMELMELDUNG, FRISCH]


def test_web_api_springt_ein_sobald_mqtt_schweigt(wege: Wege) -> None:
    assert wege.web_wird_gebraucht()
    wege.ueber_mqtt(FRISCH)
    assert not wege.web_wird_gebraucht()
    wege.jetzt += 2.6
    assert wege.web_wird_gebraucht()


def test_sammelmeldungen_zaehlen_nicht_als_lebenszeichen(wege: Wege) -> None:
    wege.ueber_mqtt(SAMMELMELDUNG)
    assert wege.web_wird_gebraucht()


def test_werte_der_web_api_schalten_sie_nicht_selbst_ab(wege: Wege) -> None:
    wege.ueber_web(FRISCH)
    assert wege.web_wird_gebraucht()
