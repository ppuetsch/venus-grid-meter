"""Fragt Tasmota direkt über seine Web-API, solange über MQTT nichts Frisches kommt."""

from collections.abc import Callable

from venus_grid_meter.ehz import Ehzmeldung, tasmota_status_lesen
from venus_grid_meter.http_abfrage import ABFRAGEFEHLER, abrufen, im_takt_starten
from venus_grid_meter.stoerung import Stoerungsprotokoll

STATUSPFAD = "/cm?cmnd=Status%208"

type Empfaenger = Callable[[Ehzmeldung], None]


def ehz_abfrage_starten(adresse: str, wird_gebraucht: Callable[[], bool], empfangen: Empfaenger) -> None:
    im_takt_starten("Tasmota", EhzAbfrage(adresse, wird_gebraucht, empfangen).einmal_abfragen)


class EhzAbfrage:
    """Gibt nur Werte weiter, die sich seit der vorigen Abfrage geändert haben.

    Die Web-API nennt immer den letzten Wert, auch wenn der Lesekopf den Zähler nicht mehr sieht. Nur eine Änderung
    beweist, dass er gerade liest.
    """

    def __init__(self, adresse: str, wird_gebraucht: Callable[[], bool], empfangen: Empfaenger) -> None:
        self._adresse = adresse
        self._wird_gebraucht = wird_gebraucht
        self._empfangen = empfangen
        self._protokoll = Stoerungsprotokoll("Web-API des Lesekopfs")
        self._vorige: Ehzmeldung | None = None

    def einmal_abfragen(self) -> None:
        """Nach jeder Pause fehlt der Vergleich: Der Unterschied zu einem alten Wert beweist nichts über jetzt."""
        vorige, self._vorige = self._vorige, None
        if not self._wird_gebraucht():
            return
        try:
            self._vorige = tasmota_status_lesen(abrufen(self._adresse, STATUSPFAD))
        except ABFRAGEFEHLER as fehler:
            self._protokoll.gestoert(fehler)
            return
        self._protokoll.in_ordnung()
        if vorige is not None and self._vorige != vorige:
            self._empfangen(self._vorige)
