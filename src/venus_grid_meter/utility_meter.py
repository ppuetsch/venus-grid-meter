"""Combines the two routes to the IR head: MQTT, and the web API as a substitute."""

from collections.abc import Callable
from time import monotonic

from venus_grid_meter.configuration import Configuration
from venus_grid_meter.mqtt_subscription import start_mqtt_subscription
from venus_grid_meter.reading_series import ReadingSeries
from venus_grid_meter.readings import Watt
from venus_grid_meter.tasmota import UtilityMeterMessage
from venus_grid_meter.tasmota_polling import start_tasmota_polling


def start_utility_meter(configuration: Configuration, receive: Callable[[UtilityMeterMessage], None]) -> None:
    """What matters is whether values arrive. A connected broker is no use if Tasmota cannot reach it."""
    mqtt_readings = ReadingSeries[Watt]()

    def receive_from_mqtt(message: UtilityMeterMessage) -> None:
        if message.power is not None:
            mqtt_readings.record(monotonic(), message.power)
        receive(message)

    def mqtt_is_silent() -> bool:
        return mqtt_readings.fresh_value(monotonic()) is None

    start_mqtt_subscription(configuration.broker, receive_from_mqtt)
    start_tasmota_polling(configuration.tasmota_address, mqtt_is_silent, receive)
