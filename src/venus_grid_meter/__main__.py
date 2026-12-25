"""Starts the driver: python -m venus_grid_meter <configuration file>"""

import logging
import os
import signal
import sys
import threading
import traceback
from collections.abc import Callable
from pathlib import Path
from time import monotonic

from dbus.mainloop.glib import DBusGMainLoop
from gi.repository import GLib

from venus_grid_meter.configuration import Configuration, load_configuration
from venus_grid_meter.dbus_values import dbus_values
from venus_grid_meter.grid_meter import GridMeter, GridState
from venus_grid_meter.reading_series import Timestamp
from venus_grid_meter.readings import Phases
from venus_grid_meter.shelly_polling import start_shelly_polling
from venus_grid_meter.tasmota import UtilityMeterMessage
from venus_grid_meter.utility_meter import start_utility_meter
from venus_grid_meter.venus import GridMeterService, connect_bus

TICK_MILLISECONDS = 500
HANGING_AFTER_SECONDS = 10
"""A hanging driver would stay on the bus with frozen values."""


class Driver:
    """Runs in the main thread only, neither D-Bus nor GridMeter tolerate concurrent access."""

    def __init__(self) -> None:
        self._grid_meter = GridMeter()
        self._service = GridMeterService(connect_bus())

    def receive_utility_meter(self, received_at: Timestamp, message: UtilityMeterMessage) -> None:
        self._publish(self._grid_meter.receive_utility_meter(received_at, message))

    def receive_shelly(self, received_at: Timestamp, phases: Phases) -> None:
        self._publish(self._grid_meter.receive_shelly(received_at, phases))

    def tick(self) -> None:
        _set_deadline_for_next_tick()
        if self._grid_meter.is_silent(monotonic()):
            self._service.withdraw()

    def _publish(self, state: GridState | None) -> None:
        if state is not None:
            self._service.publish(dbus_values(state))


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    threading.excepthook = lambda failure: _exit_process(failure.exc_value)
    DBusGMainLoop(set_as_default=True)
    _measure_and_publish(load_configuration(Path(sys.argv[1])))


def _measure_and_publish(configuration: Configuration) -> None:
    driver = Driver()
    start_utility_meter(configuration, _in_main_thread(driver.receive_utility_meter))
    start_shelly_polling(configuration.shelly_address, _in_main_thread(driver.receive_shelly))
    GLib.timeout_add(TICK_MILLISECONDS, _or_exit(driver.tick, repeat=True))
    GLib.MainLoop().run()


def _in_main_thread[Reading](process: Callable[[Timestamp, Reading], None]) -> Callable[[Reading], None]:
    """Takes the time on receipt, so that a backlog in the main thread does not make old values look fresh."""

    def hand_over(reading: Reading) -> None:
        received_at = monotonic()
        GLib.idle_add(_or_exit(lambda: process(received_at, reading), repeat=False))

    return hand_over


def _set_deadline_for_next_tick() -> None:
    """If it expires, the kernel ends the process. That works even when Python itself is stuck."""
    signal.alarm(HANGING_AFTER_SECONDS)


def _or_exit(task: Callable[[], None], *, repeat: bool) -> Callable[[], bool]:
    """GLib swallows exceptions and would then report the last values forever. Better to restart."""

    def run() -> bool:
        try:
            task()
        except Exception as error:
            _exit_process(error)
        return repeat

    return run


def _exit_process(error: BaseException | None) -> None:
    traceback.print_exception(error)
    os._exit(1)


if __name__ == "__main__":
    main()
