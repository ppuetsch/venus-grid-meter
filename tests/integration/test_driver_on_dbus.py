"""Starts the real driver with a real broker and its own D-Bus, and lets parts of it fail.

Needs Linux, dbus-python, PyGObject, Mosquitto and Victron's velib_python, see Dockerfile.
"""

import os
import signal
import subprocess
import sys
import time
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

dbus = pytest.importorskip("dbus")
pytest.importorskip("vedbus")

from devices import TOPIC, Broker, IrHead, Shelly  # noqa: E402

SERVICE = "com.victronenergy.grid.utility_meter"
TIMEOUT_SECONDS = 25
SHELLY_TOTAL = 60
LONGER_THAN_THE_WATCHDOG_DEADLINE = 12


class Installation:
    def __init__(self, directory: Path) -> None:
        self.broker = Broker(directory)
        self.shelly = Shelly()
        self.ir_head = IrHead(self.broker)
        self.driver: subprocess.Popen[bytes] | None = None
        self._configuration = directory / "configuration.ini"
        self._configuration.write_text(
            f"[mqtt]\naddress=127.0.0.1\nport={self.broker.port}\nuser=venus\npassword=secret\ntopic={TOPIC}\n"
            f"[tasmota]\naddress=127.0.0.1:{self.ir_head.web_port}\n"
            f"[shelly]\naddress=127.0.0.1:{self.shelly.port}\n"
        )

    def start_driver(self) -> None:
        self.driver = subprocess.Popen(  # noqa: S603
            [sys.executable, "-m", "venus_grid_meter", str(self._configuration)]
        )

    def start_everything(self) -> None:
        self.broker.start()
        self.shelly.start()
        self.start_driver()
        wait_until(lambda: value("/Source") == "utility_meter" and value("/Sources/Shelly/Online") == 1)

    def stop(self) -> None:
        if self.driver is not None:
            self.driver.kill()
            self.driver.wait()
        self.broker.stop()
        self.shelly.stop()


@pytest.fixture
def switched_off(tmp_path: Path) -> Iterator[Installation]:
    installation = Installation(tmp_path)
    yield installation
    installation.stop()


@pytest.fixture
def installation(switched_off: Installation) -> Installation:
    switched_off.start_everything()
    return switched_off


def call(service: str, path: str, method: str, *arguments: object) -> object:
    """The test carries on even after ending its own bus on purpose."""
    bus = dbus.SessionBus()
    bus.set_exit_on_disconnect(False)
    return bus.call_blocking(service, path, None, method, None, arguments)


def value(path: str) -> object:
    """None while the service is missing or does not know the value."""
    try:
        read = call(SERVICE, path, "GetValue")
    except dbus.DBusException:
        return None
    return None if isinstance(read, dbus.Array) else read


def is_registered() -> bool:
    return SERVICE in dbus.SessionBus().list_names()


def wait_until(condition: Callable[[], bool]) -> None:
    deadline = time.monotonic() + TIMEOUT_SECONDS
    while not condition():
        assert time.monotonic() < deadline, "state not reached in time"
        time.sleep(0.1)


def wait_for_source(source: str) -> None:
    wait_until(lambda: value("/Source") == source)


def test_both_sources_form_one_meter(installation: Installation) -> None:
    installation.ir_head.power = -900
    wait_until(lambda: value("/Ac/Power") == -900)

    assert value("/DeviceInstance") == 40
    assert value("/RefreshTime") == 1000
    assert [value(f"/Ac/L{number}/Power") for number in (1, 2, 3)] == [-310, -300, -290]
    assert value("/Ac/L2/Voltage") == 226
    wait_until(lambda: value("/Ac/Energy/Forward") == pytest.approx(1234.6, abs=0.1))


def test_shelly_sets_the_pace_until_it_contradicts_the_utility_meter(installation: Installation) -> None:
    installation.shelly.flickers = True
    wait_for_source("combined")
    assert value("/RefreshTime") == 200
    assert value("/Ac/Power") == pytest.approx(100, abs=0.3)

    installation.shelly.powers = (1010, 20, 30)
    wait_until(lambda: value("/Ac/Power") == pytest.approx(1100, abs=0.3))
    wait_for_source("utility_meter")
    assert value("/Ac/Power") == 100
    assert value("/RefreshTime") == 1000


def test_frozen_shelly_loses_the_lead(installation: Installation) -> None:
    installation.shelly.flickers = True
    wait_for_source("combined")
    installation.shelly.flickers = False
    wait_for_source("utility_meter")
    assert value("/Sources/Shelly/Online") == 1


def test_moved_ir_head(installation: Installation) -> None:
    """It keeps reporting 5000 W import. The battery would work against it until it is empty."""
    installation.ir_head.power = 5000
    wait_until(lambda: value("/Ac/Power") == 5000)
    installation.ir_head.sees_the_meter = False

    wait_for_source("shelly")
    assert value("/Ac/Power") == SHELLY_TOTAL
    assert value("/Sources/UtilityMeter/Online") == 0
    assert value("/Ac/Energy/Forward") == pytest.approx(1234.6, abs=0.1)

    installation.ir_head.sees_the_meter = True
    wait_for_source("utility_meter")


def test_moved_ir_head_without_shelly_takes_the_meter_off_the_bus(installation: Installation) -> None:
    installation.ir_head.sees_the_meter = False
    installation.shelly.stop()
    wait_until(lambda: not is_registered())

    installation.ir_head.sees_the_meter = True
    wait_for_source("utility_meter")
    assert value("/Ac/Power") == 100

    installation.shelly.start()
    wait_until(lambda: value("/Sources/Shelly/Online") == 1)


@pytest.mark.parametrize("payload", [b"broken", b'{"SML":{"Power_curr":99999999}}'])
def test_unusable_values_from_the_ir_head(installation: Installation, payload: bytes) -> None:
    installation.ir_head.garbage = payload
    wait_for_source("shelly")

    installation.ir_head.garbage = None
    wait_for_source("utility_meter")


def test_ir_head_without_power(installation: Installation) -> None:
    installation.ir_head.is_switched_on = False
    wait_for_source("shelly")


@pytest.mark.parametrize("failure", ["broker stopped", "Tasmota cannot reach the broker"])
def test_ir_head_is_asked_directly_without_mqtt(installation: Installation, failure: str) -> None:
    if failure == "broker stopped":
        installation.broker.stop()
    else:
        installation.ir_head.reaches_the_broker = False
    wait_for_source("shelly")
    wait_for_source("utility_meter")

    installation.ir_head.power = -700
    wait_until(lambda: value("/Ac/Power") == -700)


def test_web_api_keeps_the_meter_registered_without_mqtt_and_shelly(installation: Installation) -> None:
    installation.shelly.stop()
    installation.broker.stop()
    end = time.monotonic() + 8
    while time.monotonic() < end:
        assert is_registered()
        time.sleep(0.2)
    assert value("/Source") == "utility_meter"
    assert value("/Sources/Shelly/Online") == 0


def test_moved_ir_head_is_noticed_through_the_web_api_too(installation: Installation) -> None:
    installation.broker.stop()
    wait_for_source("shelly")
    wait_for_source("utility_meter")

    installation.ir_head.sees_the_meter = False
    wait_for_source("shelly")
    installation.shelly.stop()
    wait_until(lambda: not is_registered())


@pytest.mark.parametrize("failure", ["gone", "hangs", "garbage"])
def test_failure_of_the_shelly_only_costs_the_phase_values(installation: Installation, failure: str) -> None:
    if failure == "gone":
        installation.shelly.stop()
    elif failure == "hangs":
        installation.shelly.hangs = True
    else:
        installation.shelly.garbage = b"broken"
    wait_until(lambda: value("/Sources/Shelly/Online") == 0)

    installation.ir_head.power = 300
    wait_until(lambda: value("/Ac/Power") == 300)

    assert value("/Source") == "utility_meter"
    assert value("/Ac/L1/Power") == 100
    assert value("/Ac/L1/Voltage") is None


def test_start_with_shelly_only(switched_off: Installation) -> None:
    switched_off.ir_head.is_switched_on = False
    switched_off.shelly.start()
    switched_off.start_driver()
    wait_for_source("shelly")

    switched_off.ir_head.is_switched_on = True
    switched_off.broker.start()
    wait_for_source("utility_meter")


@pytest.mark.parametrize("with_broker", [True, False], ids=["MQTT", "web API"])
def test_start_with_ir_head_only(switched_off: Installation, with_broker: bool) -> None:
    if with_broker:
        switched_off.broker.start()
    switched_off.start_driver()
    wait_for_source("utility_meter")


def test_no_meter_appears_without_sources(switched_off: Installation) -> None:
    switched_off.ir_head.is_switched_on = False
    switched_off.start_driver()
    time.sleep(3)
    assert not is_registered()
    assert switched_off.driver is not None
    assert switched_off.driver.poll() is None


def test_killed_driver_disappears_from_the_bus(installation: Installation) -> None:
    assert installation.driver is not None
    installation.driver.kill()
    installation.driver.wait()
    assert not is_registered()

    installation.start_driver()
    wait_until(is_registered)


def bus_process() -> int:
    name = "org.freedesktop.DBus"
    return int(str(call(name, "/org/freedesktop/DBus", "GetConnectionUnixProcessID", name)))


def test_driver_exits_without_a_bus(installation: Installation) -> None:
    """The Venus service supervisor then restarts it."""
    os.kill(bus_process(), signal.SIGKILL)
    assert installation.driver is not None
    assert installation.driver.wait(TIMEOUT_SECONDS) != 0


def test_continues_with_current_values_after_the_bus_was_stuck(installation: Installation) -> None:
    bus = bus_process()
    os.kill(bus, signal.SIGSTOP)
    installation.ir_head.power = -500
    time.sleep(LONGER_THAN_THE_WATCHDOG_DEADLINE)
    os.kill(bus, signal.SIGCONT)

    wait_until(lambda: value("/Ac/Power") == -500)
    assert installation.driver is not None
    assert installation.driver.poll() is None


def test_hanging_main_thread_is_ended_by_the_kernel() -> None:
    hanging_program = (
        "import time, venus_grid_meter.__main__ as driver;"
        "driver.HANGING_AFTER_SECONDS = 1;"
        "driver._set_deadline_for_next_tick();"
        "time.sleep(20)"
    )
    ended = subprocess.run([sys.executable, "-c", hanging_program], check=False)  # noqa: S603
    assert ended.returncode == -signal.SIGALRM
