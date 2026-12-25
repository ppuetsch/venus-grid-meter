"""Nachrichten, wie Lesekopf und Shelly sie schicken, auf das Nötige gekürzt und mit erfundenen Werten."""

import json

from venus_grid_meter.messwerte import Phase, Phasen


def einzelmeldung(leistung: float) -> bytes:
    return json.dumps({"Time": "2026-12-25T08:08:15", "SML": {"Power_curr": leistung}}).encode()


def sammelmeldung(leistung: float, bezug_wh: float = 1_234_567.8, einspeisung_wh: float = 7_654_321.9) -> bytes:
    werte = {"Total_in": bezug_wh, "Total_out": einspeisung_wh, "Power_curr": leistung}
    return json.dumps({"Time": "2026-12-25T08:08:20", "SML": werte}).encode()


def tasmota_status(leistung: float, bezug_wh: float = 1_234_567.8, einspeisung_wh: float = 7_654_321.9) -> bytes:
    return b'{"StatusSNS": ' + sammelmeldung(leistung, bezug_wh, einspeisung_wh) + b"}"


def shelly_status(*leistungen: float, gueltig: bool = True) -> bytes:
    zaehler = [
        {"power": leistung, "pf": 0.5, "current": 1.5, "voltage": 225.0 + nummer, "is_valid": gueltig}
        for nummer, leistung in enumerate(leistungen)
    ]
    return json.dumps({"emeters": zaehler, "total_power": sum(leistungen), "uptime": 1_000_000}).encode()


def phasen(erste: float, zweite: float, dritte: float) -> Phasen:
    return Phase(erste, 1.0, 225.0), Phase(zweite, 2.0, 226.0), Phase(dritte, 3.0, 227.0)
