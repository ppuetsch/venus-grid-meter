import logging
from collections.abc import Callable

import pytest
from bausteine import shelly_status
from http_geraet import http_geraet

from venus_grid_meter import shelly_abfrage
from venus_grid_meter.messwerte import Phasen
from venus_grid_meter.shelly_abfrage import shelly_abfrage_starten


def test_fragt_im_takt_und_protokolliert_nur_wechsel(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO)
    gestartete: dict[str, Callable[[], None]] = {}
    monkeypatch.setattr(shelly_abfrage, "im_takt_starten", gestartete.__setitem__)
    empfangene: list[Phasen] = []

    with http_geraet(shelly_status(1, 2, 3)) as geraet:
        shelly_abfrage_starten(geraet.adresse, empfangene.append)
        abfragen = gestartete["Shelly"]
        abfragen()
        assert geraet.abgefragte_pfade == ["/status"]
        geraet.antwort = b"kaputt"
        abfragen()
        abfragen()
        assert len(empfangene) == 1
        geraet.antwort = shelly_status(4, 5, 6)
        abfragen()

    assert [[phase.leistung for phase in phasen] for phasen in empfangene] == [[1, 2, 3], [4, 5, 6]]
    assert caplog.messages == [
        "Shelly gestört: UnbrauchbareNachricht: kein JSON-Objekt: b'kaputt'",
        "Shelly liefert wieder",
    ]
