"""Fragt den Shelly laufend ab, auch solange der Lesekopf führt."""

from collections.abc import Callable
from functools import partial

from venus_grid_meter.http_abfrage import ABFRAGEFEHLER, abrufen, im_takt_starten
from venus_grid_meter.messwerte import Phasen
from venus_grid_meter.shelly import phasen_lesen
from venus_grid_meter.stoerung import Stoerungsprotokoll

type Empfaenger = Callable[[Phasen], None]


def shelly_abfrage_starten(adresse: str, empfangen: Empfaenger) -> None:
    im_takt_starten("Shelly", partial(einmal_abfragen, adresse, empfangen, Stoerungsprotokoll("Shelly")))


def einmal_abfragen(adresse: str, empfangen: Empfaenger, protokoll: Stoerungsprotokoll) -> None:
    try:
        empfangen(phasen_lesen(abrufen(adresse, "/status")))
        protokoll.in_ordnung()
    except ABFRAGEFEHLER as fehler:
        protokoll.gestoert(fehler)
