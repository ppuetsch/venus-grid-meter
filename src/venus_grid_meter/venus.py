"""Meldet den Netzzähler am D-Bus von Venus OS an und ab."""

import logging
import os
import sys
from pathlib import Path

import dbus

from venus_grid_meter import __version__
from venus_grid_meter.dbus_werte import Werte

sys.path.insert(1, "/opt/victronenergy/dbus-systemcalc-py/ext/velib_python")
from vedbus import VeDbusService

DIENSTNAME = "com.victronenergy.grid.ehz"
GERAETEINSTANZ = 40
"""Wie beim abgelösten Treiber, damit VRM und Home Assistant denselben Zähler sehen."""
PRODUKTNUMMER = 45094
GERAETETYP_ET340 = 345
"""Produktnummer und Gerätetyp sind übernommen, mit ihnen regelt Venus bisher."""
ANZAHL_AKTUALISIERUNGSNUMMERN = 256
PFAD_AKTUALISIERUNGSNUMMER = "/UpdateIndex"
PFAD_QUELLE = "/Source"


def bus_verbinden() -> dbus.bus.BusConnection:
    """In Tests läuft ein eigener Bus, auf dem GX-Gerät immer der Systembus."""
    return dbus.SessionBus() if "DBUS_SESSION_BUS_ADDRESS" in os.environ else dbus.SystemBus()


class Netzzaehlerdienst:
    """Steht nur auf dem Bus, solange es Messwerte gibt. So hält es auch Victrons Treiber dbus-cgwacs."""

    def __init__(self, bus: dbus.bus.BusConnection) -> None:
        self._bus = bus
        self._dienst: VeDbusService | None = None

    def melden(self, werte: Werte) -> None:
        if self._dienst is None:
            self._dienst = _angemeldeter_dienst(self._bus, werte)
            logging.info("Zähler angemeldet, Quelle %s", werte[PFAD_QUELLE])
            return
        if self._dienst[PFAD_QUELLE] != werte[PFAD_QUELLE]:
            logging.warning("Quelle wechselt von %s zu %s", self._dienst[PFAD_QUELLE], werte[PFAD_QUELLE])
        with self._dienst as sammelmeldung:
            for pfad, wert in werte.items():
                sammelmeldung[pfad] = wert
            sammelmeldung[PFAD_AKTUALISIERUNGSNUMMER] = (
                self._dienst[PFAD_AKTUALISIERUNGSNUMMER] + 1
            ) % ANZAHL_AKTUALISIERUNGSNUMMERN

    def abmelden(self) -> None:
        if self._dienst is None:
            return
        logging.error("Keine Quelle liefert mehr, Zähler abgemeldet")
        self._dienst.__del__()  # Der von velib_python vorgesehene Weg, siehe Kommentar dort.
        self._dienst = None


def _angemeldeter_dienst(bus: dbus.bus.BusConnection, werte: Werte) -> VeDbusService:
    """Erst mit Messwerten sichtbar, damit Venus nie eine erfundene Null regelt."""
    dienst = VeDbusService(DIENSTNAME, bus, register=False)
    dienst.add_mandatory_paths(
        processname=str(Path(__file__).parent),
        processversion=f"{__version__}, Python {sys.version.split()[0]}",
        connection="MQTT + HTTP",
        deviceinstance=GERAETEINSTANZ,
        productid=PRODUKTNUMMER,
        productname="Grid meter",
        firmwareversion=__version__,
        hardwareversion=None,
        connected=1,
    )
    dienst.add_path("/CustomName", "Grid meter")
    dienst.add_path("/DeviceType", GERAETETYP_ET340)
    dienst.add_path("/Role", "grid")
    dienst.add_path("/ErrorCode", 0)
    dienst.add_path(PFAD_AKTUALISIERUNGSNUMMER, 0)
    for pfad, wert in werte.items():
        dienst.add_path(pfad, wert)
    dienst.register()
    return dienst
