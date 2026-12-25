from collections.abc import Callable

import pytest

from venus_grid_meter import utility_meter
from venus_grid_meter.configuration import Broker, Configuration
from venus_grid_meter.readings import EnergyTotals
from venus_grid_meter.tasmota import UtilityMeterMessage
from venus_grid_meter.utility_meter import start_utility_meter

CONFIGURATION = Configuration(Broker("192.0.2.10", 1883, "venus", "secret", "topic"), "192.0.2.11", "192.0.2.20")
LIVE = UtilityMeterMessage(power=5, totals=None)
TELEMETRY = UtilityMeterMessage(power=None, totals=EnergyTotals(1, 2))

type Receiver = Callable[[UtilityMeterMessage], None]


class Routes:
    """Records what the two routes were started with."""

    now = 100.0

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.received: list[UtilityMeterMessage] = []
        monkeypatch.setattr(utility_meter, "monotonic", lambda: self.now)
        monkeypatch.setattr(utility_meter, "start_mqtt_subscription", self._start_mqtt)
        monkeypatch.setattr(utility_meter, "start_tasmota_polling", self._start_web)
        start_utility_meter(CONFIGURATION, self.received.append)

    def _start_mqtt(self, broker: Broker, receive: Receiver) -> None:
        assert broker == CONFIGURATION.broker
        self.deliver_by_mqtt = receive

    def _start_web(self, address: str, is_needed: Callable[[], bool], receive: Receiver) -> None:
        assert address == "192.0.2.11"
        self.web_is_needed = is_needed
        self.deliver_by_web = receive


@pytest.fixture
def routes(monkeypatch: pytest.MonkeyPatch) -> Routes:
    return Routes(monkeypatch)


def test_both_routes_deliver_to_the_same_receiver(routes: Routes) -> None:
    routes.deliver_by_mqtt(TELEMETRY)
    routes.deliver_by_web(LIVE)
    assert routes.received == [TELEMETRY, LIVE]


def test_web_api_steps_in_as_soon_as_mqtt_is_silent(routes: Routes) -> None:
    assert routes.web_is_needed()
    routes.deliver_by_mqtt(LIVE)
    assert not routes.web_is_needed()
    routes.now += 2.6
    assert routes.web_is_needed()


def test_telemetry_messages_are_no_sign_of_life(routes: Routes) -> None:
    routes.deliver_by_mqtt(TELEMETRY)
    assert routes.web_is_needed()


def test_values_from_the_web_api_do_not_switch_it_off(routes: Routes) -> None:
    routes.deliver_by_web(LIVE)
    assert routes.web_is_needed()
