"""Messages of the Tasmota IR head on the utility meter."""

from dataclasses import dataclass

from venus_grid_meter.readings import (
    MAX_POWER,
    EnergyTotals,
    JsonObject,
    UnusableMessageError,
    Watt,
    as_number,
    as_object,
    parse_json_object,
)

MAX_ENERGY_TOTAL_WH = 1e9
WH_PER_KWH = 1000


@dataclass(frozen=True)
class UtilityMeterMessage:
    power: Watt | None
    """None if the message does not prove that the IR head currently sees the meter."""
    totals: EnergyTotals | None


def parse_mqtt_message(payload: bytes) -> UtilityMeterMessage:
    """Tells freshly read values from the periodic telemetry message.

    Tasmota sends every freshly decoded value on its own (precision + 16 in the script). The telemetry message contains
    all values instead, and repeats the last ones even when the IR head no longer sees anything.
    """
    sml = as_object(parse_json_object(payload).get("SML"))
    is_freshly_read = len(sml) == 1
    if is_freshly_read:
        return UtilityMeterMessage(power=_power(sml), totals=None)
    return UtilityMeterMessage(power=None, totals=_totals(sml))


def parse_web_status(response: bytes) -> UtilityMeterMessage:
    """Reads the web API's answer to "Status 8". It does not reveal whether the values are fresh."""
    sensors = as_object(parse_json_object(response).get("StatusSNS"))
    sml = as_object(sensors.get("SML"))
    return UtilityMeterMessage(power=_power(sml), totals=_totals(sml))


def _power(sml: JsonObject) -> Watt:
    return as_number(sml.get("Power_curr"), MAX_POWER)


def _totals(sml: JsonObject) -> EnergyTotals:
    return EnergyTotals(imported=_energy_total(sml.get("Total_in")), exported=_energy_total(sml.get("Total_out")))


def _energy_total(value: object) -> float:
    watt_hours = as_number(value, MAX_ENERGY_TOTAL_WH)
    if watt_hours < 0:
        raise UnusableMessageError(f"negative energy total: {watt_hours}")
    return watt_hours / WH_PER_KWH
