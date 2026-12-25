"""Polls the Shelly all the time, because it adds phase values and speed even while the utility meter delivers."""

from collections.abc import Callable
from time import monotonic

from venus_grid_meter.fault_log import FaultLog
from venus_grid_meter.http_polling import FETCH_ERRORS, fetch, start_polling
from venus_grid_meter.reading_series import Seconds, Timestamp
from venus_grid_meter.readings import Phases
from venus_grid_meter.shelly import parse_phases

POLLING_INTERVAL: Seconds = 0.2
"""The Shelly 3EM measures once per second. Asking more often finds every new measurement early."""
UNCHANGED_VALUE_REPEATED_AFTER: Seconds = 1.5

type PhasesReceiver = Callable[[Phases], None]


def start_shelly_polling(address: str, receive: PhasesReceiver) -> None:
    start_polling("Shelly", POLLING_INTERVAL, ShellyPolling(address, receive).poll_once)


class ShellyPolling:
    """Passes on every measurement once. An unchanged one is repeated later, so that the Shelly stays online."""

    def __init__(self, address: str, receive: PhasesReceiver) -> None:
        self._address = address
        self._receive = receive
        self._fault_log = FaultLog("Shelly")
        self._previous: Phases | None = None
        self._passed_on_at: Timestamp = 0

    def poll_once(self) -> None:
        try:
            phases = parse_phases(fetch(self._address, "/status"))
        except FETCH_ERRORS as error:
            self._fault_log.failed(error)
            return
        self._fault_log.succeeded()
        now = monotonic()
        if phases != self._previous or now - self._passed_on_at >= UNCHANGED_VALUE_REPEATED_AFTER:
            self._previous, self._passed_on_at = phases, now
            self._receive(phases)
