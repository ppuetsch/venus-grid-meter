"""Status response of the Shelly 3EM (Gen1)."""

from math import copysign

from venus_grid_meter.readings import (
    MAX_POWER,
    Phase,
    Phases,
    UnusableMessageError,
    as_number,
    as_object,
    parse_json_object,
)

PHASE_COUNT = 3
MAX_CURRENT = 200
MAX_VOLTAGE = 500


def parse_phases(payload: bytes) -> Phases:
    """All three phases or none. A missing phase would falsify the sum without anyone noticing."""
    meters = parse_json_object(payload).get("emeters")
    if not isinstance(meters, list) or len(meters) != PHASE_COUNT:
        raise UnusableMessageError(f"three phases expected: {str(meters)[:80]}")
    first, second, third = meters
    return _phase(first), _phase(second), _phase(third)


def _phase(meter: object) -> Phase:
    values = as_object(meter)
    if values.get("is_valid") is not True:
        raise UnusableMessageError("Shelly reports a phase as invalid")
    power = as_number(values.get("power"), MAX_POWER)
    current_magnitude = as_number(values.get("current"), MAX_CURRENT)
    return Phase(
        power=power,
        current=copysign(current_magnitude, power),
        voltage=as_number(values.get("voltage"), MAX_VOLTAGE),
    )
