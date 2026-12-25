"""Polls the Shelly all the time, even while the utility meter leads."""

from collections.abc import Callable
from functools import partial

from venus_grid_meter.fault_log import FaultLog
from venus_grid_meter.http_polling import FETCH_ERRORS, fetch, start_polling
from venus_grid_meter.readings import Phases
from venus_grid_meter.shelly import parse_phases

type PhasesReceiver = Callable[[Phases], None]


def start_shelly_polling(address: str, receive: PhasesReceiver) -> None:
    start_polling("Shelly", partial(_poll_once, address, receive, FaultLog("Shelly")))


def _poll_once(address: str, receive: PhasesReceiver, fault_log: FaultLog) -> None:
    try:
        receive(parse_phases(fetch(address, "/status")))
        fault_log.succeeded()
    except FETCH_ERRORS as error:
        fault_log.failed(error)
