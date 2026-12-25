"""Nachrichten des Tasmota-Lesekopfs am Haushaltszähler."""

from dataclasses import dataclass

from venus_grid_meter.messwerte import (
    HOECHSTLEISTUNG,
    JsonObjekt,
    UnbrauchbareNachricht,
    Watt,
    Zaehlerstaende,
    als_objekt,
    als_zahl,
    json_objekt_lesen,
)

HOECHSTER_ZAEHLERSTAND_WH = 1e9
WH_JE_KWH = 1000


@dataclass(frozen=True)
class Ehzmeldung:
    leistung: Watt | None
    """None, wenn die Nachricht nicht beweist, dass der Lesekopf den Zähler gerade sieht."""
    staende: Zaehlerstaende | None


def ehzmeldung_lesen(nutzlast: bytes) -> Ehzmeldung:
    """Trennt frisch gelesene Werte von der regelmäßigen Sammelmeldung.

    Tasmota schickt jeden frisch dekodierten Wert einzeln (Genauigkeit + 16 im Skript). Die Sammelmeldung enthält
    dagegen alle Werte und wiederholt den letzten auch dann, wenn der Lesekopf nichts mehr sieht.
    """
    sml = als_objekt(json_objekt_lesen(nutzlast).get("SML"))
    ist_frisch_gelesen = len(sml) == 1
    if ist_frisch_gelesen:
        return Ehzmeldung(leistung=_leistung(sml), staende=None)
    return Ehzmeldung(leistung=None, staende=_staende(sml))


def tasmota_status_lesen(antwort: bytes) -> Ehzmeldung:
    """Antwort der Web-API auf „Status 8“. Ob die Werte frisch sind, verrät sie nicht."""
    sensoren = als_objekt(json_objekt_lesen(antwort).get("StatusSNS"))
    sml = als_objekt(sensoren.get("SML"))
    return Ehzmeldung(leistung=_leistung(sml), staende=_staende(sml))


def _leistung(sml: JsonObjekt) -> Watt:
    return als_zahl(sml.get("Power_curr"), HOECHSTLEISTUNG)


def _staende(sml: JsonObjekt) -> Zaehlerstaende:
    return Zaehlerstaende(bezug=_stand(sml.get("Total_in")), einspeisung=_stand(sml.get("Total_out")))


def _stand(wert: object) -> float:
    wattstunden = als_zahl(wert, HOECHSTER_ZAEHLERSTAND_WH)
    if wattstunden < 0:
        raise UnbrauchbareNachricht(f"negativer Zählerstand: {wattstunden}")
    return wattstunden / WH_JE_KWH
