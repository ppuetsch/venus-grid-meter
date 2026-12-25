import logging
from collections.abc import Callable

import pytest
from http_device import http_device
from sample_messages import shelly_status

from venus_grid_meter import shelly_polling
from venus_grid_meter.readings import Phases
from venus_grid_meter.shelly_polling import ShellyPolling, start_shelly_polling


def test_is_polled_five_times_per_second(monkeypatch: pytest.MonkeyPatch) -> None:
    started: list[tuple[str, float, Callable[[], None]]] = []
    monkeypatch.setattr(shelly_polling, "start_polling", lambda *arguments: started.append(arguments))
    received: list[Phases] = []

    with http_device(shelly_status(1, 2, 3)) as device:
        start_shelly_polling(device.address, received.append)
        [(name, interval, poll)] = started
        poll()

    assert (name, interval) == ("Shelly", 0.2)
    assert device.requested_paths == ["/status"]
    assert len(received) == 1


def test_logs_only_changes(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO)
    received: list[Phases] = []

    with http_device(shelly_status(1, 2, 3)) as device:
        polling = ShellyPolling(device.address, received.append)
        polling.poll_once()
        device.response = b"broken"
        polling.poll_once()
        polling.poll_once()
        assert len(received) == 1
        device.response = shelly_status(4, 5, 6)
        polling.poll_once()

    assert [[phase.power for phase in phases] for phases in received] == [[1, 2, 3], [4, 5, 6]]
    assert caplog.messages == [
        "Shelly failed: UnusableMessageError: not a JSON object: b'broken'",
        "Shelly works again",
    ]


def test_passes_on_new_values_at_once_and_unchanged_ones_after_a_while(monkeypatch: pytest.MonkeyPatch) -> None:
    received: list[Phases] = []

    with http_device(shelly_status(1, 2, 3)) as device:
        polling = ShellyPolling(device.address, received.append)
        for now, power, expected_count in (
            (100, 1, 1),
            (101.25, 1, 1),
            (101.5, 1, 2),
            (102.75, 1, 2),
            (102.8, 7, 3),
            (104.25, 7, 3),
            (104.3, 7, 4),
        ):
            monkeypatch.setattr(shelly_polling, "monotonic", lambda now=now: now)
            device.response = shelly_status(power, 2, 3)
            polling.poll_once()
            assert len(received) == expected_count
