import socket
import sys
import threading

import pytest
from http_geraet import http_geraet

from venus_grid_meter import http_abfrage
from venus_grid_meter.http_abfrage import abrufen, im_takt_starten
from venus_grid_meter.messwerte import UnbrauchbareNachricht


def test_ruft_den_pfad_ab() -> None:
    with http_geraet(b"Antwort") as geraet:
        assert abrufen(geraet.adresse, "/status?a=1") == b"Antwort"
        assert geraet.abgefragte_pfade == ["/status?a=1"]


def test_fehlerstatus_ist_unbrauchbar() -> None:
    with http_geraet(b"") as geraet:
        geraet.status = 500
        with pytest.raises(UnbrauchbareNachricht, match=r"^HTTP-Status 500$"):
            abrufen(geraet.adresse, "/")


def test_zu_grosse_antwort_wird_abgeschnitten() -> None:
    with http_geraet(b" " * 65_537) as geraet:
        assert len(abrufen(geraet.adresse, "/")) == 65_536


def test_nicht_erreichbar() -> None:
    with socket.socket() as belegter:
        belegter.bind(("127.0.0.1", 0))
        adresse = f"127.0.0.1:{belegter.getsockname()[1]}"
        with pytest.raises(OSError):  # noqa: PT011 (je nach Betriebssystem eine andere Unterklasse)
            abrufen(adresse, "/")


def test_stummes_geraet_haelt_die_abfrage_nicht_fest(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(http_abfrage, "ANTWORTFRIST", 0.1)
    with socket.create_server(("127.0.0.1", 0)) as stummer:
        adresse = f"127.0.0.1:{stummer.getsockname()[1]}"
        with pytest.raises(TimeoutError):
            abrufen(adresse, "/")


@pytest.mark.filterwarnings("ignore::pytest.PytestUnhandledThreadExceptionWarning")
def test_abfrage_laeuft_im_hintergrund_weiter(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(http_abfrage, "ABFRAGETAKT", 0.01)
    abfragethreads: list[threading.Thread] = []
    zweimal_abgefragt = threading.Event()

    def abfragen() -> None:
        abfragethreads.append(threading.current_thread())
        if len(abfragethreads) == 2:
            zweimal_abgefragt.set()
            sys.exit()  # Beendet nur den Abfragethread, er liefe sonst nach dem Test weiter.

    im_takt_starten("Zähler", abfragen)

    assert zweimal_abgefragt.wait(timeout=5)
    abfragethreads[0].join()
    assert abfragethreads[0].name == "Zähler"
    assert abfragethreads[0].daemon


@pytest.mark.parametrize(("dauer_der_abfrage", "erwartete_pause"), [(0.3, 0.7), (2.0, 0)])
def test_pause_gleicht_die_dauer_der_abfrage_aus(
    monkeypatch: pytest.MonkeyPatch, dauer_der_abfrage: float, erwartete_pause: float
) -> None:
    pausen: list[float] = []

    def pausieren(sekunden: float) -> None:
        pausen.append(sekunden)
        sys.exit()

    monkeypatch.setattr(http_abfrage, "sleep", pausieren)
    monkeypatch.setattr(http_abfrage, "monotonic", iter([100.0, 100.0 + dauer_der_abfrage]).__next__)
    with pytest.raises(SystemExit):
        http_abfrage._im_takt_ausfuehren(lambda: None)
    assert pausen == [pytest.approx(erwartete_pause)]
