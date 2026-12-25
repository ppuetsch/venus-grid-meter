import logging

import paho.mqtt.client as mqtt
import pytest
from paho.mqtt.packettypes import PacketTypes
from paho.mqtt.reasoncodes import ReasonCode
from sample_messages import live_message

from venus_grid_meter.configuration import Broker
from venus_grid_meter.mqtt_subscription import start_mqtt_subscription
from venus_grid_meter.tasmota import UtilityMeterMessage

BROKER = Broker("192.0.2.10", 1884, "venus", "secret", "tele/meter/SENSOR")

type Calls = dict[str, tuple[object, ...]]


class Subscription:
    """The real client without a network. tests/integration checks the connection itself with a real broker."""

    def __init__(self) -> None:
        self.received: list[UtilityMeterMessage] = []
        self.client = start_mqtt_subscription(BROKER, self.received.append)

    def deliver(self, payload: bytes, *, retained: bool = False) -> None:
        message = mqtt.MQTTMessage()
        message.payload = payload
        message.retain = retained
        assert self.client.on_message is not None
        self.client.on_message(self.client, None, message)

    def connect(self, result: str) -> None:
        reason = ReasonCode(PacketTypes.CONNACK, result)  # type: ignore[no-untyped-call]
        self.client.on_connect(self.client, None, {}, reason, None)  # type: ignore[misc, arg-type, call-arg]

    def disconnect(self) -> None:
        reason = ReasonCode(PacketTypes.DISCONNECT, "Unspecified error")  # type: ignore[no-untyped-call]
        self.client.on_disconnect(self.client, None, {}, reason, None)  # type: ignore[misc, arg-type, call-arg]


@pytest.fixture
def calls(monkeypatch: pytest.MonkeyPatch) -> Calls:
    recorded: Calls = {}

    def record(name: str) -> None:
        monkeypatch.setattr(
            mqtt.Client, name, lambda _, *args, **kwargs: recorded.update({name: (*args, *kwargs.items())})
        )

    for name in ("connect_async", "loop_start", "subscribe", "username_pw_set", "reconnect_delay_set"):
        record(name)
    return recorded


@pytest.fixture
def subscription(calls: Calls) -> Subscription:
    assert calls == {}
    return Subscription()


def test_connects_in_the_background(subscription: Subscription, calls: Calls) -> None:
    assert subscription.received == []
    assert calls == {
        "username_pw_set": ("venus", "secret"),
        "reconnect_delay_set": (("max_delay", 10),),
        "connect_async": ("192.0.2.10", 1884, ("keepalive", 10)),
        "loop_start": (),
    }


def test_subscribes_on_every_connection(
    subscription: Subscription, calls: Calls, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO)
    subscription.connect("Success")
    assert calls["subscribe"] == ("tele/meter/SENSOR",)
    del calls["subscribe"]

    subscription.disconnect()
    subscription.connect("Success")
    assert calls["subscribe"] == ("tele/meter/SENSOR",)
    assert caplog.messages == ["Broker failed: ConnectionError: Unspecified error", "Broker works again"]


def test_rejected_login_is_logged_only_once(
    subscription: Subscription, calls: Calls, caplog: pytest.LogCaptureFixture
) -> None:
    for _ in range(3):
        subscription.connect("Not authorized")
        subscription.disconnect()
    assert "subscribe" not in calls
    assert caplog.messages == ["Broker failed: ConnectionRefusedError: Not authorized"]


def test_usable_messages_are_forwarded_and_unusable_ones_skipped(
    subscription: Subscription, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO)
    subscription.deliver(b"broken")
    subscription.deliver(live_message(5))
    assert subscription.received == [UtilityMeterMessage(power=5, totals=None)]
    assert caplog.messages == [
        "IR head failed: UnusableMessageError: not a JSON object: b'broken'",
        "IR head works again",
    ]


def test_retained_messages_do_not_count(subscription: Subscription) -> None:
    subscription.deliver(live_message(5), retained=True)
    assert subscription.received == []
