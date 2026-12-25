"""Runs sources and decision without registering on the D-Bus. Venus does not notice.

PYTHONPATH=src python3 tools/shadow_run.py /data/conf/venus-grid-meter.ini 60
"""

import json
import logging
import sys
from pathlib import Path
from queue import Empty, SimpleQueue
from time import monotonic

from venus_grid_meter.configuration import load_configuration
from venus_grid_meter.dbus_values import dbus_values
from venus_grid_meter.grid_meter import GridMeter, GridState
from venus_grid_meter.reading_series import Seconds
from venus_grid_meter.readings import Phases
from venus_grid_meter.shelly_polling import start_shelly_polling
from venus_grid_meter.tasmota import UtilityMeterMessage
from venus_grid_meter.utility_meter import start_utility_meter

CHECK_INTERVAL: Seconds = 0.5

type Readings = SimpleQueue[UtilityMeterMessage | Phases]


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    configuration = load_configuration(Path(sys.argv[1]))
    readings: Readings = SimpleQueue()
    start_utility_meter(configuration, readings.put)
    start_shelly_polling(configuration.shelly_address, readings.put)
    _print_states(readings, duration=float(sys.argv[2]))


def _print_states(readings: Readings, duration: Seconds) -> None:
    grid_meter = GridMeter()
    started_at = monotonic()
    while monotonic() - started_at < duration:
        state = _next_state(readings, grid_meter)
        elapsed = {"t": round(monotonic() - started_at, 2)}
        if state is not None:
            print(json.dumps(elapsed | dbus_values(state)), flush=True)
        elif grid_meter.is_silent(monotonic()):
            print(json.dumps(elapsed | {"/Connected": None}), flush=True)


def _next_state(readings: Readings, grid_meter: GridMeter) -> GridState | None:
    try:
        reading = readings.get(timeout=CHECK_INTERVAL)
    except Empty:
        return None
    if isinstance(reading, UtilityMeterMessage):
        return grid_meter.receive_utility_meter(monotonic(), reading)
    return grid_meter.receive_shelly(monotonic(), reading)


if __name__ == "__main__":
    main()
