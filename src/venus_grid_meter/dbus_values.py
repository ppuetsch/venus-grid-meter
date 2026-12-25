"""Translates the grid state into the paths under which Venus reads it."""

from venus_grid_meter.grid_meter import GridState, Source
from venus_grid_meter.readings import Phase

FAST_CONTROL_LOOP_MS = 200
"""Below 250 ms the ESS control loop of Venus follows new values at once instead of every 2.5 s, see docs/design.md."""
NORMAL_CONTROL_LOOP_MS = 1000

type DbusPath = str
type DbusValue = float | str | None
type DbusValues = dict[DbusPath, DbusValue]


def dbus_values(state: GridState) -> DbusValues:
    """Always returns the same paths. Unknown values are None, which Venus shows as unavailable."""
    values: DbusValues = {
        "/Ac/Power": round(state.power, 1),
        "/Ac/Energy/Forward": None if state.totals is None else round(state.totals.imported, 4),
        "/Ac/Energy/Reverse": None if state.totals is None else round(state.totals.exported, 4),
        "/RefreshTime": FAST_CONTROL_LOOP_MS if state.source is Source.COMBINED else NORMAL_CONTROL_LOOP_MS,
        "/Source": state.source.value,
        "/Sources/UtilityMeter/Online": int(state.utility_meter_online),
        "/Sources/Shelly/Online": int(state.shelly_online),
        "/Sources/Deviation": _rounded(state.deviation, 0),
    }
    for number, phase in enumerate(state.phases, start=1):
        values |= _phase_values(f"/Ac/L{number}", phase)
    return values


def _phase_values(prefix: DbusPath, phase: Phase) -> DbusValues:
    return {
        f"{prefix}/Power": round(phase.power, 1),
        f"{prefix}/Current": _rounded(phase.current, 2),
        f"{prefix}/Voltage": _rounded(phase.voltage, 1),
    }


def _rounded(value: float | None, digits: int) -> float | None:
    return None if value is None else round(value, digits)
