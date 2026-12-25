"""Messages as sent by IR head and Shelly, reduced to the essentials and with invented values."""

import json

from venus_grid_meter.readings import Phase, Phases


def live_message(power: float) -> bytes:
    return json.dumps({"Time": "2026-12-25T08:08:15", "SML": {"Power_curr": power}}).encode()


def telemetry_message(power: float, imported_wh: float = 1_234_567.8, exported_wh: float = 7_654_321.9) -> bytes:
    values = {"Total_in": imported_wh, "Total_out": exported_wh, "Power_curr": power}
    return json.dumps({"Time": "2026-12-25T08:08:20", "SML": values}).encode()


def tasmota_status(power: float, imported_wh: float = 1_234_567.8, exported_wh: float = 7_654_321.9) -> bytes:
    return b'{"StatusSNS": ' + telemetry_message(power, imported_wh, exported_wh) + b"}"


def shelly_status(*powers: float, valid: bool = True) -> bytes:
    meters = [
        {"power": power, "pf": 0.5, "current": 1.5, "voltage": 225.0 + number, "is_valid": valid}
        for number, power in enumerate(powers)
    ]
    return json.dumps({"emeters": meters, "total_power": sum(powers), "uptime": 1_000_000}).encode()


def phases(first: float, second: float, third: float) -> Phases:
    return Phase(first, 1.0, 225.0), Phase(second, 2.0, 226.0), Phase(third, 3.0, 227.0)
