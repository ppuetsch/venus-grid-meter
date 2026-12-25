"""Statusantwort des Shelly 3EM (Gen1)."""

from math import copysign

from venus_grid_meter.messwerte import (
    HOECHSTLEISTUNG,
    Phase,
    Phasen,
    UnbrauchbareNachricht,
    als_objekt,
    als_zahl,
    json_objekt_lesen,
)

ANZAHL_PHASEN = 3
HOECHSTSTROM = 200
HOECHSTSPANNUNG = 500


def phasen_lesen(nutzlast: bytes) -> Phasen:
    """Alle drei Phasen oder keine. Eine fehlende Phase verfälschte die Summe, ohne dass es jemand merkt."""
    zaehler = json_objekt_lesen(nutzlast).get("emeters")
    if not isinstance(zaehler, list) or len(zaehler) != ANZAHL_PHASEN:
        raise UnbrauchbareNachricht(f"drei Phasen erwartet: {str(zaehler)[:80]}")
    erste, zweite, dritte = zaehler
    return _phase(erste), _phase(zweite), _phase(dritte)


def _phase(zaehler: object) -> Phase:
    werte = als_objekt(zaehler)
    if werte.get("is_valid") is not True:
        raise UnbrauchbareNachricht("Shelly erklärt eine Phase für ungültig")
    leistung = als_zahl(werte.get("power"), HOECHSTLEISTUNG)
    strombetrag = als_zahl(werte.get("current"), HOECHSTSTROM)
    return Phase(
        leistung=leistung,
        strom=copysign(strombetrag, leistung),
        spannung=als_zahl(werte.get("voltage"), HOECHSTSPANNUNG),
    )
