import contextlib

import pytest
from bausteine import einzelmeldung, sammelmeldung, tasmota_status
from hypothesis import given
from hypothesis import strategies as st

from venus_grid_meter.ehz import Ehzmeldung, ehzmeldung_lesen, tasmota_status_lesen
from venus_grid_meter.messwerte import UnbrauchbareNachricht, Zaehlerstaende


def test_einzelmeldung_ist_eine_frische_leistung() -> None:
    assert ehzmeldung_lesen(einzelmeldung(-12)) == Ehzmeldung(leistung=-12, staende=None)


def test_sammelmeldung_beweist_keine_frische_leistung() -> None:
    """Der Fehler, der die Batterie bei verschobenem Lesekopf voll laden oder entladen ließ."""
    meldung = ehzmeldung_lesen(sammelmeldung(3000))
    assert meldung.leistung is None
    assert meldung.staende is not None
    assert meldung.staende.bezug == pytest.approx(1234.5678)
    assert meldung.staende.einspeisung == pytest.approx(7654.3219)


@pytest.mark.parametrize("leistung", [50_000, -50_000, 0])
def test_grenzwerte_sind_erlaubt(leistung: float) -> None:
    assert ehzmeldung_lesen(einzelmeldung(leistung)).leistung == leistung


@pytest.mark.parametrize("stand", [0, 1e9])
def test_grenzwerte_der_zaehlerstaende_sind_erlaubt(stand: float) -> None:
    assert ehzmeldung_lesen(sammelmeldung(0, stand, stand)).staende == Zaehlerstaende(stand / 1000, stand / 1000)


@pytest.mark.parametrize(
    "nutzlast",
    [
        b"",
        b"Offline",
        b"\xff\xfe",
        b"[]",
        b"{}",
        b'{"SML": 5}',
        b'{"SML": {}}',
        b'{"SML": {"Total_in": 5}}',
        b'{"SML": {"Power_curr": "12"}}',
        b'{"SML": {"Power_curr": null}}',
        b'{"SML": {"Power_curr": true}}',
        b'{"SML": {"Power_curr": NaN}}',
        b'{"SML": {"Power_curr": Infinity}}',
        b'{"SML": {"Power_curr": 50001}}',
        b'{"SML": {"Power_curr": -50001}}',
        b'{"SML": {"Power_curr": 1' + b"0" * 400 + b"}}",
        b'{"SML": {"Total_in": -1, "Total_out": 5}}',
        b'{"SML": {"Total_in": 5, "Total_out": 1000000001}}',
        b"[" * 100_000,
    ],
)
def test_unbrauchbares_wird_abgewiesen(nutzlast: bytes) -> None:
    with pytest.raises(UnbrauchbareNachricht):
        ehzmeldung_lesen(nutzlast)


@given(st.binary())
def test_beliebige_bytes_loesen_nie_einen_anderen_fehler_aus(nutzlast: bytes) -> None:
    with contextlib.suppress(UnbrauchbareNachricht):
        ehzmeldung_lesen(nutzlast)


def test_web_api_liefert_leistung_und_zaehlerstaende() -> None:
    assert tasmota_status_lesen(tasmota_status(-7, 1000, 2000)) == Ehzmeldung(-7, Zaehlerstaende(1, 2))


@pytest.mark.parametrize(
    "antwort", [b"", b'{"WARNING": "Need user=<username>"}', b'{"StatusSNS": {}}', sammelmeldung(5)]
)
def test_web_api_ohne_messwerte_ist_unbrauchbar(antwort: bytes) -> None:
    with pytest.raises(UnbrauchbareNachricht):
        tasmota_status_lesen(antwort)
