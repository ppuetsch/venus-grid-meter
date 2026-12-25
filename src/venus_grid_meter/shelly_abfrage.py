"""Fragt den Shelly direkt per HTTP ab, ohne Umweg über Broker oder Home Assistant."""

import threading
from collections.abc import Callable
from http.client import OK as HTTP_OK
from http.client import HTTPConnection, HTTPException
from time import monotonic, sleep

from venus_grid_meter.messreihe import Sekunden
from venus_grid_meter.messwerte import Phasen, UnbrauchbareNachricht
from venus_grid_meter.shelly import phasen_lesen
from venus_grid_meter.stoerung import Stoerungsprotokoll

ABFRAGETAKT: Sekunden = 1
"""So oft misst der Shelly 3EM selbst neu."""
ANTWORTFRIST: Sekunden = 2
GROESSTE_ANTWORT_BYTES = 65_536

type Empfaenger = Callable[[Phasen], None]


def shelly_abfrage_starten(adresse: str, empfangen: Empfaenger) -> None:
    threading.Thread(target=_dauernd_abfragen, args=(adresse, empfangen), daemon=True, name="Shelly").start()


def _dauernd_abfragen(adresse: str, empfangen: Empfaenger) -> None:
    protokoll = Stoerungsprotokoll("Shelly")
    while True:
        begonnen_um = monotonic()
        einmal_abfragen(adresse, empfangen, protokoll)
        sleep(max(0, begonnen_um + ABFRAGETAKT - monotonic()))


def einmal_abfragen(adresse: str, empfangen: Empfaenger, protokoll: Stoerungsprotokoll) -> None:
    try:
        empfangen(phasen_lesen(_status_holen(adresse)))
        protokoll.in_ordnung()
    except (OSError, HTTPException, UnbrauchbareNachricht) as fehler:
        protokoll.gestoert(fehler)


def _status_holen(adresse: str) -> bytes:
    verbindung = HTTPConnection(adresse, timeout=ANTWORTFRIST)
    try:
        verbindung.request("GET", "/status")
        antwort = verbindung.getresponse()
        if antwort.status != HTTP_OK:
            raise UnbrauchbareNachricht(f"HTTP-Status {antwort.status}")
        return antwort.read(GROESSTE_ANTWORT_BYTES)
    finally:
        verbindung.close()
