"""The latest value of a source, and for how long the source has been delivering without a gap."""

type Seconds = float
type Timestamp = float
"""From time.monotonic(), so that a clock change triggers nothing."""

FRESH_FOR: Seconds = 2.5


class ReadingSeries[Value]:
    def __init__(self) -> None:
        self._latest: Value | None = None
        self._received_at: Timestamp = 0
        self._without_gap_since: Timestamp = 0

    def record(self, now: Timestamp, value: Value) -> None:
        if self.fresh_value(now) is None:
            self._without_gap_since = now
        self._latest = value
        self._received_at = now

    def fresh_value(self, now: Timestamp) -> Value | None:
        return self._latest if now - self._received_at <= FRESH_FOR else None

    def has_delivered_without_gap_for(self, duration: Seconds, now: Timestamp) -> bool:
        return self.fresh_value(now) is not None and now - self._without_gap_since >= duration
