"""What the sources deliver, and the shared validation of untrusted JSON data."""

import json
from dataclasses import dataclass

type Watt = float
type Ampere = float
type Volt = float
type KilowattHours = float
type JsonObject = dict[object, object]

MAX_POWER: Watt = 50_000
"""More than a domestic connection fused at 3 x 63 A can carry. Larger values are transmission errors."""


class UnusableMessageError(ValueError):
    """The source answered, but with nothing usable."""


@dataclass(frozen=True)
class Phase:
    power: Watt
    current: Ampere | None = None
    """Has the same sign as the power."""
    voltage: Volt | None = None


type Phases = tuple[Phase, Phase, Phase]


@dataclass(frozen=True)
class EnergyTotals:
    imported: KilowattHours
    exported: KilowattHours


def parse_json_object(payload: bytes) -> JsonObject:
    try:
        return as_object(json.loads(payload))
    except (ValueError, RecursionError) as error:
        raise UnusableMessageError(f"not a JSON object: {payload[:80]!r}") from error


def as_object(value: object) -> JsonObject:
    if not isinstance(value, dict):
        raise UnusableMessageError(f"object expected: {str(value)[:80]}")
    return value


def as_number(value: object, max_magnitude: float) -> float:
    """Compares before converting, which also rejects NaN, infinity and huge integers."""
    is_boolean = isinstance(value, bool)
    if isinstance(value, int | float) and not is_boolean and abs(value) <= max_magnitude:
        return float(value)
    raise UnusableMessageError(f"impossible value: {str(value)[:80]}")
