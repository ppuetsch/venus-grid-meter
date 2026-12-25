"""Was die Quellen liefern, und die gemeinsame Prüfung unbekannter JSON-Daten."""

import json
from dataclasses import dataclass

type Watt = float
type Ampere = float
type Volt = float
type Kilowattstunden = float
type JsonObjekt = dict[object, object]

HOECHSTLEISTUNG: Watt = 50_000
"""Mehr gibt ein Hausanschluss mit 3 x 63 A nicht her. Größere Werte sind Übertragungsfehler."""


class UnbrauchbareNachricht(ValueError):
    """Die Quelle hat geantwortet, aber nichts Verwertbares."""


@dataclass(frozen=True)
class Phase:
    leistung: Watt
    strom: Ampere | None = None
    """Vorzeichen wie die Leistung."""
    spannung: Volt | None = None


type Phasen = tuple[Phase, Phase, Phase]


@dataclass(frozen=True)
class Zaehlerstaende:
    bezug: Kilowattstunden
    einspeisung: Kilowattstunden


def json_objekt_lesen(nutzlast: bytes) -> JsonObjekt:
    try:
        return als_objekt(json.loads(nutzlast))
    except (ValueError, RecursionError) as fehler:
        raise UnbrauchbareNachricht(f"kein JSON-Objekt: {nutzlast[:80]!r}") from fehler


def als_objekt(wert: object) -> JsonObjekt:
    if not isinstance(wert, dict):
        raise UnbrauchbareNachricht(f"Objekt erwartet: {str(wert)[:80]}")
    return wert


def als_zahl(wert: object, hoechstbetrag: float) -> float:
    """Vergleicht vor dem Umwandeln, das weist auch NaN, unendlich und riesige Ganzzahlen ab."""
    ist_wahrheitswert = isinstance(wert, bool)
    if isinstance(wert, int | float) and not ist_wahrheitswert and abs(wert) <= hoechstbetrag:
        return float(wert)
    raise UnbrauchbareNachricht(f"unmöglicher Wert: {str(wert)[:80]}")
