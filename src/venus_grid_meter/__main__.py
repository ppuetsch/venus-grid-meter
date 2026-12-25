"""Startet den Treiber: python -m venus_grid_meter <Konfigurationsdatei>"""

import logging
import os
import signal
import sys
import threading
import traceback
from collections.abc import Callable
from pathlib import Path
from time import monotonic

from dbus.mainloop.glib import DBusGMainLoop
from gi.repository import GLib

from venus_grid_meter.dbus_werte import dbus_werte
from venus_grid_meter.ehz import Ehzmeldung
from venus_grid_meter.ehz_empfang import ehz_empfang_starten
from venus_grid_meter.konfiguration import Konfiguration, konfiguration_laden
from venus_grid_meter.messreihe import Zeitpunkt
from venus_grid_meter.messwerte import Phasen
from venus_grid_meter.netzzaehler import Netzstand, Netzzaehler
from venus_grid_meter.shelly_abfrage import shelly_abfrage_starten
from venus_grid_meter.venus import Netzzaehlerdienst, bus_verbinden

TAKT_MILLISEKUNDEN = 500
TAKT_GILT_ALS_HAENGEND_NACH = 10
"""Sekunden. Ein hängender Treiber stünde mit eingefrorenen Werten auf dem Bus."""


class Treiber:
    """Läuft nur im Hauptthread, denn weder D-Bus noch Netzzaehler vertragen gleichzeitige Zugriffe."""

    def __init__(self) -> None:
        self._netzzaehler = Netzzaehler()
        self._dienst = Netzzaehlerdienst(bus_verbinden())

    def ehz_empfangen(self, zeitpunkt: Zeitpunkt, meldung: Ehzmeldung) -> None:
        self._melden(self._netzzaehler.ehz_empfangen(zeitpunkt, meldung))

    def shelly_empfangen(self, zeitpunkt: Zeitpunkt, phasen: Phasen) -> None:
        self._melden(self._netzzaehler.shelly_empfangen(zeitpunkt, phasen))

    def takt(self) -> None:
        _frist_bis_zum_naechsten_takt_setzen()
        if self._netzzaehler.ist_verstummt(monotonic()):
            self._dienst.abmelden()

    def _melden(self, stand: Netzstand | None) -> None:
        if stand is not None:
            self._dienst.melden(dbus_werte(stand))


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    threading.excepthook = lambda fehler: _prozess_beenden(fehler.exc_value)
    DBusGMainLoop(set_as_default=True)
    _messen_und_melden(konfiguration_laden(Path(sys.argv[1])))


def _messen_und_melden(konfiguration: Konfiguration) -> None:
    treiber = Treiber()
    ehz_empfang_starten(konfiguration.broker, _im_hauptthread(treiber.ehz_empfangen))
    shelly_abfrage_starten(konfiguration.shelly_adresse, _im_hauptthread(treiber.shelly_empfangen))
    GLib.timeout_add(TAKT_MILLISEKUNDEN, _oder_beenden(treiber.takt, wiederholen=True))
    GLib.MainLoop().run()


def _im_hauptthread[Messung](verarbeiten: Callable[[Zeitpunkt, Messung], None]) -> Callable[[Messung], None]:
    """Der Zeitpunkt gilt ab Empfang, damit ein Stau im Hauptthread alte Werte nicht frisch aussehen lässt."""

    def uebergeben(messung: Messung) -> None:
        empfangen_um = monotonic()
        GLib.idle_add(_oder_beenden(lambda: verarbeiten(empfangen_um, messung), wiederholen=False))

    return uebergeben


def _frist_bis_zum_naechsten_takt_setzen() -> None:
    """Läuft die Frist ab, beendet der Kernel den Prozess. Das wirkt auch, wenn Python selbst feststeckt."""
    signal.alarm(TAKT_GILT_ALS_HAENGEND_NACH)


def _oder_beenden(aufgabe: Callable[[], None], *, wiederholen: bool) -> Callable[[], bool]:
    """GLib verschluckt Ausnahmen und meldet dann für immer die letzten Werte. Lieber neu starten."""

    def ausfuehren() -> bool:
        try:
            aufgabe()
        except Exception as fehler:
            _prozess_beenden(fehler)
        return wiederholen

    return ausfuehren


def _prozess_beenden(fehler: BaseException | None) -> None:
    traceback.print_exception(fehler)
    os._exit(1)


if __name__ == "__main__":
    main()
