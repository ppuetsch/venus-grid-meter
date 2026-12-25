"""Shared by the sources that are asked directly over HTTP, without a detour via broker or Home Assistant."""

import threading
from collections.abc import Callable
from http.client import OK as HTTP_OK
from http.client import HTTPConnection, HTTPException
from time import monotonic, sleep

from venus_grid_meter.reading_series import Seconds
from venus_grid_meter.readings import UnusableMessageError

POLLING_INTERVAL: Seconds = 1
"""Utility meter and Shelly 3EM take new measurements this often themselves."""
RESPONSE_TIMEOUT: Seconds = 2
MAX_RESPONSE_BYTES = 65_536
FETCH_ERRORS = (OSError, HTTPException, UnusableMessageError)


def start_polling(name: str, poll: Callable[[], None]) -> None:
    threading.Thread(target=_poll_forever, args=(poll,), daemon=True, name=name).start()


def _poll_forever(poll: Callable[[], None]) -> None:
    while True:
        started_at = monotonic()
        poll()
        sleep(max(0, started_at + POLLING_INTERVAL - monotonic()))


def fetch(address: str, path: str) -> bytes:
    connection = HTTPConnection(address, timeout=RESPONSE_TIMEOUT)
    try:
        connection.request("GET", path)
        response = connection.getresponse()
        if response.status != HTTP_OK:
            raise UnusableMessageError(f"HTTP status {response.status}")
        return response.read(MAX_RESPONSE_BYTES)
    finally:
        connection.close()
