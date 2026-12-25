"""Asks Tasmota directly through its web API while nothing fresh arrives over MQTT."""

from collections.abc import Callable

from venus_grid_meter.fault_log import FaultLog
from venus_grid_meter.http_polling import FETCH_ERRORS, fetch, start_polling
from venus_grid_meter.reading_series import Seconds
from venus_grid_meter.tasmota import UtilityMeterMessage, parse_web_status

STATUS_PATH = "/cm?cmnd=Status%208"
POLLING_INTERVAL: Seconds = 1
"""The utility meter takes new measurements this often itself."""

type MessageReceiver = Callable[[UtilityMeterMessage], None]


def start_tasmota_polling(address: str, is_needed: Callable[[], bool], receive: MessageReceiver) -> None:
    start_polling("Tasmota", POLLING_INTERVAL, TasmotaPolling(address, is_needed, receive).poll_once)


class TasmotaPolling:
    """Passes on only values that have changed since the previous poll.

    The web API always names the last value, even when the IR head no longer sees the meter. Only a change proves that
    it is currently reading.
    """

    def __init__(self, address: str, is_needed: Callable[[], bool], receive: MessageReceiver) -> None:
        self._address = address
        self._is_needed = is_needed
        self._receive = receive
        self._fault_log = FaultLog("Tasmota web API")
        self._previous: UtilityMeterMessage | None = None

    def poll_once(self) -> None:
        """Starts over after every pause: A difference to an old value proves nothing about the present."""
        previous, self._previous = self._previous, None
        if not self._is_needed():
            return
        try:
            self._previous = parse_web_status(fetch(self._address, STATUS_PATH))
        except FETCH_ERRORS as error:
            self._fault_log.failed(error)
            return
        self._fault_log.succeeded()
        if previous is not None and self._previous != previous:
            self._receive(self._previous)
