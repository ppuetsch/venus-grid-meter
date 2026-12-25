"""Decides which source counts. No input or output, the time is passed in."""

from dataclasses import dataclass
from enum import StrEnum

from venus_grid_meter.reading_series import ReadingSeries, Seconds, Timestamp
from venus_grid_meter.readings import EnergyTotals, Phase, Phases, Watt
from venus_grid_meter.tasmota import UtilityMeterMessage

UTILITY_METER_LEADS_AGAIN_AFTER: Seconds = 10
"""A loose IR head must not switch between the sources every second."""
SILENT_AFTER: Seconds = 5
WEIGHT_OF_NEW_DEVIATION = 1 / 60
"""At one reading per second this acts like an average over about a minute."""


class Source(StrEnum):
    UTILITY_METER = "utility_meter"
    SHELLY = "shelly"


@dataclass(frozen=True)
class GridState:
    source: Source
    power: Watt
    phases: Phases
    totals: EnergyTotals | None
    utility_meter_online: bool
    shelly_online: bool
    deviation: Watt | None
    """Smoothed, Shelly minus utility meter. None unless both deliver."""


class GridMeter:
    """The calibrated utility meter leads, the Shelly adds the phase values and steps in.

    Every reading of the leading source yields exactly one grid state. Readings of the other one are only remembered,
    otherwise the Venus control loop would see the same value twice.
    """

    def __init__(self) -> None:
        self._utility_meter = ReadingSeries[Watt]()
        self._shelly = ReadingSeries[Phases]()
        self._totals: EnergyTotals | None = None
        self._deviation: Watt | None = None
        self._source: Source | None = None
        self._last_state_at: Timestamp | None = None

    def receive_utility_meter(self, now: Timestamp, message: UtilityMeterMessage) -> GridState | None:
        if message.power is not None:
            self._utility_meter.record(now, message.power)
        if message.totals is not None:
            self._remember_totals(now, message.totals)
        if message.power is None:
            return None
        self._track_deviation(now, message.power)
        if not self._utility_meter_leads(now):
            return None
        phases = _phases_adding_up_to(message.power, self._shelly.fresh_value(now))
        return self._grid_state(now, Source.UTILITY_METER, message.power, phases)

    def receive_shelly(self, now: Timestamp, phases: Phases) -> GridState | None:
        self._shelly.record(now, phases)
        if self._utility_meter_leads(now):
            return None
        return self._grid_state(now, Source.SHELLY, _total_power(phases), phases)

    def is_silent(self, now: Timestamp) -> bool:
        """From then on the meter must leave the bus. A stuck value would fully charge or drain the battery."""
        return self._last_state_at is None or now - self._last_state_at > SILENT_AFTER

    def _remember_totals(self, now: Timestamp, totals: EnergyTotals) -> None:
        """After a restart Tasmota reports zero until the IR head has seen the meter for the first time."""
        ir_head_sees_the_meter = self._utility_meter.fresh_value(now) is not None
        if ir_head_sees_the_meter:
            self._totals = totals

    def _track_deviation(self, now: Timestamp, utility_meter_power: Watt) -> None:
        phases = self._shelly.fresh_value(now)
        if phases is None:
            self._deviation = None
            return
        latest = _total_power(phases) - utility_meter_power
        previous = latest if self._deviation is None else self._deviation
        self._deviation = previous + (latest - previous) * WEIGHT_OF_NEW_DEVIATION

    def _utility_meter_leads(self, now: Timestamp) -> bool:
        if self._utility_meter.fresh_value(now) is None:
            return False
        already_leads = self._source is Source.UTILITY_METER
        is_the_only_one = self._shelly.fresh_value(now) is None
        is_stable = self._utility_meter.has_delivered_without_gap_for(UTILITY_METER_LEADS_AGAIN_AFTER, now)
        return already_leads or is_the_only_one or is_stable

    def _grid_state(self, now: Timestamp, source: Source, power: Watt, phases: Phases) -> GridState:
        self._source = source
        self._last_state_at = now
        utility_meter_online = self._utility_meter.fresh_value(now) is not None
        return GridState(
            source=source,
            power=power,
            phases=phases,
            totals=self._totals,
            utility_meter_online=utility_meter_online,
            shelly_online=self._shelly.fresh_value(now) is not None,
            deviation=self._deviation if utility_meter_online else None,
        )


def _phases_adding_up_to(power: Watt, measured: Phases | None) -> Phases:
    """The utility meter only knows the sum. All phases share the difference to the Shelly equally."""
    if measured is None:
        third_of_power = Phase(power / 3)
        return third_of_power, third_of_power, third_of_power
    correction = (power - _total_power(measured)) / 3
    first, second, third = measured
    return _corrected(first, correction), _corrected(second, correction), _corrected(third, correction)


def _corrected(phase: Phase, correction: Watt) -> Phase:
    return Phase(phase.power + correction, phase.current, phase.voltage)


def _total_power(phases: Phases) -> Watt:
    return sum(phase.power for phase in phases)
