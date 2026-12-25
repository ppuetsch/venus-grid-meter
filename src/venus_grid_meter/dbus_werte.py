"""Übersetzt den Netzstand in die Pfade, unter denen Venus ihn liest."""

from venus_grid_meter.messwerte import Phase
from venus_grid_meter.netzzaehler import Netzstand

type Pfad = str
type Wert = float | str | None
type Werte = dict[Pfad, Wert]


def dbus_werte(stand: Netzstand) -> Werte:
    """Liefert immer dieselben Pfade. Unbekanntes ist None, Venus zeigt es dann als nicht verfügbar."""
    werte: Werte = {
        "/Ac/Power": round(stand.leistung, 1),
        "/Ac/Energy/Forward": None if stand.staende is None else round(stand.staende.bezug, 4),
        "/Ac/Energy/Reverse": None if stand.staende is None else round(stand.staende.einspeisung, 4),
        "/Source": stand.quelle.value,
        "/Sources/Ehz/Online": int(stand.ehz_liefert),
        "/Sources/Shelly/Online": int(stand.shelly_liefert),
        "/Sources/Deviation": _gerundet(stand.abweichung, 0),
    }
    for nummer, phase in enumerate(stand.phasen, start=1):
        werte |= _phasenwerte(f"/Ac/L{nummer}", phase)
    return werte


def _phasenwerte(praefix: Pfad, phase: Phase) -> Werte:
    return {
        f"{praefix}/Power": round(phase.leistung, 1),
        f"{praefix}/Current": _gerundet(phase.strom, 2),
        f"{praefix}/Voltage": _gerundet(phase.spannung, 1),
    }


def _gerundet(wert: float | None, stellen: int) -> float | None:
    return None if wert is None else round(wert, stellen)
