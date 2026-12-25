"""Gemeinsames für Quellen, die direkt per HTTP gefragt werden, ohne Umweg über Broker oder Home Assistant."""

import threading
from collections.abc import Callable
from http.client import OK as HTTP_OK
from http.client import HTTPConnection, HTTPException
from time import monotonic, sleep

from venus_grid_meter.messreihe import Sekunden
from venus_grid_meter.messwerte import UnbrauchbareNachricht

ABFRAGETAKT: Sekunden = 1
"""So oft messen Haushaltszähler und Shelly 3EM selbst neu."""
ANTWORTFRIST: Sekunden = 2
GROESSTE_ANTWORT_BYTES = 65_536
ABFRAGEFEHLER = (OSError, HTTPException, UnbrauchbareNachricht)


def im_takt_starten(name: str, abfragen: Callable[[], None]) -> None:
    threading.Thread(target=_im_takt_ausfuehren, args=(abfragen,), daemon=True, name=name).start()


def _im_takt_ausfuehren(abfragen: Callable[[], None]) -> None:
    while True:
        begonnen_um = monotonic()
        abfragen()
        sleep(max(0, begonnen_um + ABFRAGETAKT - monotonic()))


def abrufen(adresse: str, pfad: str) -> bytes:
    verbindung = HTTPConnection(adresse, timeout=ANTWORTFRIST)
    try:
        verbindung.request("GET", pfad)
        antwort = verbindung.getresponse()
        if antwort.status != HTTP_OK:
            raise UnbrauchbareNachricht(f"HTTP-Status {antwort.status}")
        return antwort.read(GROESSTE_ANTWORT_BYTES)
    finally:
        verbindung.close()
