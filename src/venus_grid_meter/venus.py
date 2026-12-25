"""Registers the grid meter on the D-Bus of Venus OS and withdraws it."""

import logging
import os
import sys
from pathlib import Path

import dbus

from venus_grid_meter import __version__
from venus_grid_meter.dbus_values import DbusValues

sys.path.insert(1, "/opt/victronenergy/dbus-systemcalc-py/ext/velib_python")
from vedbus import VeDbusService

SERVICE_NAME = "com.victronenergy.grid.utility_meter"
DEVICE_INSTANCE = 40
"""Same as the replaced driver, so that VRM and Home Assistant see the same meter."""
PRODUCT_ID = 45094
DEVICE_TYPE_ET340 = 345
"""Product id and device type are taken over from the replaced driver, Venus has been regulating with them."""
UPDATE_INDEX_COUNT = 256
UPDATE_INDEX_PATH = "/UpdateIndex"
SOURCE_PATH = "/Source"


def connect_bus() -> dbus.bus.BusConnection:
    """Tests run their own bus, the GX device always uses the system bus."""
    return dbus.SessionBus() if "DBUS_SESSION_BUS_ADDRESS" in os.environ else dbus.SystemBus()


class GridMeterService:
    """Is on the bus only while there are readings. Victron's own driver dbus-cgwacs does the same."""

    def __init__(self, bus: dbus.bus.BusConnection) -> None:
        self._bus = bus
        self._service: VeDbusService | None = None

    def publish(self, values: DbusValues) -> None:
        if self._service is None:
            self._service = _registered_service(self._bus, values)
            logging.info("Meter registered, source %s", values[SOURCE_PATH])
            return
        if self._service[SOURCE_PATH] != values[SOURCE_PATH]:
            logging.warning("Source changes from %s to %s", self._service[SOURCE_PATH], values[SOURCE_PATH])
        with self._service as combined_update:
            for path, value in values.items():
                combined_update[path] = value
            combined_update[UPDATE_INDEX_PATH] = (self._service[UPDATE_INDEX_PATH] + 1) % UPDATE_INDEX_COUNT

    def withdraw(self) -> None:
        if self._service is None:
            return
        logging.error("No source delivers any more, meter withdrawn")
        self._service.__del__()  # The way velib_python intends it, see the comment there.
        self._service = None


def _registered_service(bus: dbus.bus.BusConnection, values: DbusValues) -> VeDbusService:
    """Becomes visible only with readings, so that Venus never regulates on an invented zero."""
    service = VeDbusService(SERVICE_NAME, bus, register=False)
    service.add_mandatory_paths(
        processname=str(Path(__file__).parent),
        processversion=f"{__version__}, Python {sys.version.split()[0]}",
        connection="MQTT + HTTP",
        deviceinstance=DEVICE_INSTANCE,
        productid=PRODUCT_ID,
        productname="Grid meter",
        firmwareversion=__version__,
        hardwareversion=None,
        connected=1,
    )
    service.add_path("/CustomName", "Grid meter")
    service.add_path("/DeviceType", DEVICE_TYPE_ET340)
    service.add_path("/Role", "grid")
    service.add_path("/ErrorCode", 0)
    service.add_path(UPDATE_INDEX_PATH, 0)
    for path, value in values.items():
        service.add_path(path, value)
    service.register()
    return service
