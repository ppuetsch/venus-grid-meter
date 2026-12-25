"""Learns how far the Shelly is off the calibrated utility meter, and whether it may set the pace."""

from collections import deque

from venus_grid_meter.reading_series import FRESH_FOR, Seconds, Timestamp
from venus_grid_meter.readings import Watt

UTILITY_METER_LAG: Seconds = 0.7
"""The utility meter reports a load change about 0.9 s after the Shelly. Readings of the same moment are compared."""
COMPARISONS_KEPT = 60
COMPARISONS_NEEDED = 20
CONTRADICTION: Watt = 300
CONTRADICTIONS_UNTIL_DISTRUST = 5
"""In a row. A load change only causes one or two, because the two sources never measure at exactly the same moment."""
DISTRUSTED_FOR: Seconds = 600


class SourceComparison:
    def __init__(self) -> None:
        self._shelly_readings: deque[tuple[Timestamp, Watt]] = deque(maxlen=10)
        self._shelly_changed_at: Timestamp | None = None
        self._differences: deque[Watt] = deque(maxlen=COMPARISONS_KEPT)
        self._contradictions_in_a_row = 0
        self._distrusted_until: Timestamp | None = None

    def record_shelly(self, now: Timestamp, power: Watt) -> None:
        has_changed = not self._shelly_readings or self._shelly_readings[-1][1] != power
        if has_changed:
            self._shelly_changed_at = now
        self._shelly_readings.append((now, power))

    def record_utility_meter(self, now: Timestamp, power: Watt) -> None:
        shelly_power = self._shelly_power_measured_with_the_reading_of(now)
        if shelly_power is None:
            return
        difference = shelly_power - power
        self._watch_for_contradictions(now, difference)
        self._differences.append(difference)

    def deviation(self) -> Watt | None:
        """Shelly minus utility meter. The median ignores the outliers during load changes."""
        if not self._differences:
            return None
        return sorted(self._differences)[len(self._differences) // 2]

    def shelly_may_lead(self, now: Timestamp) -> bool:
        """A frozen Shelly keeps answering, only a changed value proves that it is measuring."""
        is_measuring = self._shelly_changed_at is not None and now - self._shelly_changed_at <= FRESH_FOR
        is_distrusted = self._distrusted_until is not None and now < self._distrusted_until
        return is_measuring and not is_distrusted and len(self._differences) >= COMPARISONS_NEEDED

    def _shelly_power_measured_with_the_reading_of(self, now: Timestamp) -> Watt | None:
        for received_at, power in reversed(self._shelly_readings):
            if UTILITY_METER_LAG <= now - received_at <= FRESH_FOR:
                return power
        return None

    def _watch_for_contradictions(self, now: Timestamp, difference: Watt) -> None:
        deviation = self.deviation()
        contradicts = deviation is not None and abs(difference - deviation) > CONTRADICTION
        self._contradictions_in_a_row = self._contradictions_in_a_row + 1 if contradicts else 0
        if self._contradictions_in_a_row == CONTRADICTIONS_UNTIL_DISTRUST:
            self._distrusted_until = now + DISTRUSTED_FOR
            self._differences.clear()
            self._contradictions_in_a_row = 0
