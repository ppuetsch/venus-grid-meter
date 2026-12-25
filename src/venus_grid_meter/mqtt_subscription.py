"""Receives the IR head over MQTT. Reconnects by itself, even if the broker is missing at startup."""

from collections.abc import Callable

import paho.mqtt.client as mqtt
from paho.mqtt.enums import CallbackAPIVersion
from paho.mqtt.reasoncodes import ReasonCode

from venus_grid_meter.configuration import Broker
from venus_grid_meter.fault_log import FaultLog
from venus_grid_meter.readings import UnusableMessageError
from venus_grid_meter.tasmota import UtilityMeterMessage, parse_mqtt_message

KEEPALIVE_SECONDS = 10
MAX_RECONNECT_DELAY_SECONDS = 10

type MessageReceiver = Callable[[UtilityMeterMessage], None]


def start_mqtt_subscription(broker: Broker, receive: MessageReceiver) -> mqtt.Client:
    client = mqtt.Client(CallbackAPIVersion.VERSION2)
    client.username_pw_set(broker.user, broker.password)
    client.reconnect_delay_set(max_delay=MAX_RECONNECT_DELAY_SECONDS)
    _watch_connection(client, broker.topic)
    client.on_message = _forward_messages_to(receive)
    client.connect_async(broker.address, broker.port, keepalive=KEEPALIVE_SECONDS)
    client.loop_start()
    return client


def _watch_connection(client: mqtt.Client, topic: str) -> None:
    fault_log = FaultLog("Broker")

    def connected(_client: mqtt.Client, _data: object, _flags: object, result: ReasonCode, _more: object) -> None:
        """Subscribes on every new connection, the broker remembers nothing."""
        if result.is_failure:
            fault_log.failed(ConnectionRefusedError(str(result)))
            return
        client.subscribe(topic)
        fault_log.succeeded()

    def disconnected(_client: mqtt.Client, _data: object, _flags: object, reason: ReasonCode, _more: object) -> None:
        fault_log.failed(ConnectionError(str(reason)))

    client.on_connect = connected
    client.on_disconnect = disconnected


def _forward_messages_to(receive: MessageReceiver) -> Callable[[mqtt.Client, object, mqtt.MQTTMessage], None]:
    fault_log = FaultLog("IR head")

    def forward(_client: mqtt.Client, _data: object, message: mqtt.MQTTMessage) -> None:
        if message.retain:
            return  # Kept by the broker, so it can be of any age.
        try:
            receive(parse_mqtt_message(message.payload))
            fault_log.succeeded()
        except UnusableMessageError as error:
            fault_log.failed(error)

    return forward
