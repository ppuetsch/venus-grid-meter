import logging
import socket
import sys
import threading
from collections.abc import Iterator
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from bausteine import shelly_status

from venus_grid_meter import shelly_abfrage
from venus_grid_meter.messwerte import Phasen
from venus_grid_meter.shelly_abfrage import einmal_abfragen, shelly_abfrage_starten
from venus_grid_meter.stoerung import Stoerungsprotokoll


@dataclass
class Shelly:
    adresse: str = ""
    status: int = 200
    antwort: bytes = shelly_status(1, 2, 3)


@pytest.fixture
def shelly() -> Iterator[Shelly]:
    geraet = Shelly()

    class Antwortender(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            self.send_response(geraet.status if self.path == "/status" else 404)
            self.end_headers()
            self.wfile.write(geraet.antwort)

        def log_message(self, format: str, *args: object) -> None:
            """Kein Zugriffsprotokoll in der Testausgabe."""

    server = HTTPServer(("127.0.0.1", 0), Antwortender)
    geraet.adresse = f"127.0.0.1:{server.server_port}"
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield geraet
    server.shutdown()
    server.server_close()


def abfragen(adresse: str) -> list[Phasen]:
    empfangene: list[Phasen] = []
    einmal_abfragen(adresse, empfangene.append, Stoerungsprotokoll("Shelly"))
    return empfangene


def test_antwort_kommt_an(shelly: Shelly) -> None:
    [empfangen] = abfragen(shelly.adresse)
    assert [phase.leistung for phase in empfangen] == [1, 2, 3]


def test_fehlerstatus_zaehlt_nicht(shelly: Shelly, caplog: pytest.LogCaptureFixture) -> None:
    shelly.status = 500
    assert abfragen(shelly.adresse) == []
    assert caplog.messages == ["Shelly gestört: UnbrauchbareNachricht: HTTP-Status 500"]


@pytest.mark.parametrize("antwort", [b"", b"kaputt", b" " * 65_536 + shelly_status(1, 2, 3)])
def test_unbrauchbare_antwort_zaehlt_nicht(shelly: Shelly, antwort: bytes) -> None:
    shelly.antwort = antwort
    assert abfragen(shelly.adresse) == []


def test_groesste_erlaubte_antwort(shelly: Shelly) -> None:
    shelly.antwort = shelly_status(1, 2, 3).ljust(65_536)
    assert len(abfragen(shelly.adresse)) == 1


def test_nicht_erreichbar() -> None:
    with socket.socket() as belegter:
        belegter.bind(("127.0.0.1", 0))
        assert abfragen(f"127.0.0.1:{belegter.getsockname()[1]}") == []


def test_stummes_geraet_haelt_die_abfrage_nicht_fest(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    monkeypatch.setattr(shelly_abfrage, "ANTWORTFRIST", 0.1)
    with socket.create_server(("127.0.0.1", 0)) as stummer:
        assert abfragen(f"127.0.0.1:{stummer.getsockname()[1]}") == []
    assert caplog.messages == ["Shelly gestört: TimeoutError: timed out"]


def test_erholung_wird_protokolliert(shelly: Shelly, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO)
    protokoll = Stoerungsprotokoll("Shelly")
    protokoll.gestoert(OSError())
    einmal_abfragen(shelly.adresse, lambda _: None, protokoll)
    assert caplog.messages[-1] == "Shelly liefert wieder"


@pytest.mark.filterwarnings("ignore::pytest.PytestUnhandledThreadExceptionWarning")
def test_abfrage_laeuft_im_hintergrund_weiter(shelly: Shelly, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(shelly_abfrage, "ABFRAGETAKT", 0.01)
    abfragethreads: list[threading.Thread] = []
    zweimal_empfangen = threading.Event()

    def empfangen(_phasen: Phasen) -> None:
        abfragethreads.append(threading.current_thread())
        if len(abfragethreads) == 2:
            zweimal_empfangen.set()
            sys.exit()  # Beendet nur den Abfragethread, er liefe sonst nach dem Test weiter.

    shelly_abfrage_starten(shelly.adresse, empfangen)

    assert zweimal_empfangen.wait(timeout=5)
    assert abfragethreads[0].name == "Shelly"
    assert abfragethreads[0].daemon


@pytest.mark.parametrize(("dauer_der_abfrage", "erwartete_pause"), [(0.3, 0.7), (2.0, 0)])
def test_pause_gleicht_die_dauer_der_abfrage_aus(
    shelly: Shelly, monkeypatch: pytest.MonkeyPatch, dauer_der_abfrage: float, erwartete_pause: float
) -> None:
    pausen: list[float] = []

    def pausieren(sekunden: float) -> None:
        pausen.append(sekunden)
        sys.exit()

    monkeypatch.setattr(shelly_abfrage, "sleep", pausieren)
    monkeypatch.setattr(shelly_abfrage, "monotonic", iter([100.0, 100.0 + dauer_der_abfrage]).__next__)
    with pytest.raises(SystemExit):
        shelly_abfrage._dauernd_abfragen(shelly.adresse, lambda _: None)
    assert pausen == [pytest.approx(erwartete_pause)]
