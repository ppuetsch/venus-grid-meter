import logging
from collections.abc import Callable, Iterator

import pytest
from http_device import HttpDevice, http_device
from sample_messages import tasmota_status

from venus_grid_meter import tasmota_polling
from venus_grid_meter.tasmota import UtilityMeterMessage
from venus_grid_meter.tasmota_polling import TasmotaPolling, start_tasmota_polling


class Poll:
    def __init__(self, tasmota: HttpDevice) -> None:
        self.is_needed = True
        self.received: list[UtilityMeterMessage] = []
        self._tasmota = tasmota
        self._polling = TasmotaPolling(tasmota.address, lambda: self.is_needed, self.received.append)

    def __call__(self, response: bytes) -> list[float | None]:
        """The powers passed on by this single poll."""
        self._tasmota.response = response
        self.received.clear()
        self._polling.poll_once()
        return [message.power for message in self.received]


@pytest.fixture
def tasmota() -> Iterator[HttpDevice]:
    with http_device(b"") as device:
        yield device


@pytest.fixture
def poll(tasmota: HttpDevice) -> Poll:
    return Poll(tasmota)


def test_only_changed_values_prove_that_the_ir_head_is_reading(poll: Poll) -> None:
    assert poll(tasmota_status(3000)) == []
    assert poll(tasmota_status(3000)) == []
    assert poll(tasmota_status(3001)) == [3001]
    assert poll(tasmota_status(3001)) == []


def test_a_changed_energy_total_proves_it_too(poll: Poll) -> None:
    poll(tasmota_status(3000, imported_wh=5))
    assert poll(tasmota_status(3000, imported_wh=6)) == [3000]
    assert poll.received[0].totals is not None


def test_tasmota_is_left_alone_while_mqtt_delivers(poll: Poll, tasmota: HttpDevice) -> None:
    poll.is_needed = False
    poll(tasmota_status(1))
    assert tasmota.requested_paths == []

    poll.is_needed = True
    poll(tasmota_status(1))
    assert tasmota.requested_paths == ["/cm?cmnd=Status%208"]


def test_difference_to_a_value_from_before_the_pause_proves_nothing(poll: Poll) -> None:
    """The IR head may have moved in the meantime."""
    poll(tasmota_status(1))
    poll.is_needed = False
    poll(tasmota_status(2))
    poll.is_needed = True
    assert poll(tasmota_status(3)) == []


def test_difference_to_a_value_from_before_the_fault_proves_nothing(
    poll: Poll, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO)
    poll(tasmota_status(1))
    assert poll(b"broken") == []
    assert poll(tasmota_status(3)) == []
    assert caplog.messages == [
        "Tasmota web API failed: UnusableMessageError: not a JSON object: b'broken'",
        "Tasmota web API works again",
    ]


def test_is_polled_regularly(monkeypatch: pytest.MonkeyPatch, tasmota: HttpDevice) -> None:
    started: list[tuple[str, float, Callable[[], None]]] = []
    monkeypatch.setattr(tasmota_polling, "start_polling", lambda *arguments: started.append(arguments))
    received: list[UtilityMeterMessage] = []
    start_tasmota_polling(tasmota.address, lambda: True, received.append)

    [(name, interval, poll)] = started
    assert (name, interval) == ("Tasmota", 1)
    for power in (1, 2):
        tasmota.response = tasmota_status(power)
        poll()

    assert [message.power for message in received] == [2]
