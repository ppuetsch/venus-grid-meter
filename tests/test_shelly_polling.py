import logging
from collections.abc import Callable

import pytest
from http_device import http_device
from sample_messages import shelly_status

from venus_grid_meter import shelly_polling
from venus_grid_meter.readings import Phases
from venus_grid_meter.shelly_polling import start_shelly_polling


def test_polls_regularly_and_logs_only_changes(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO)
    started: dict[str, Callable[[], None]] = {}
    monkeypatch.setattr(shelly_polling, "start_polling", started.__setitem__)
    received: list[Phases] = []

    with http_device(shelly_status(1, 2, 3)) as device:
        start_shelly_polling(device.address, received.append)
        poll = started["Shelly"]
        poll()
        assert device.requested_paths == ["/status"]
        device.response = b"broken"
        poll()
        poll()
        assert len(received) == 1
        device.response = shelly_status(4, 5, 6)
        poll()

    assert [[phase.power for phase in phases] for phases in received] == [[1, 2, 3], [4, 5, 6]]
    assert caplog.messages == [
        "Shelly failed: UnusableMessageError: not a JSON object: b'broken'",
        "Shelly works again",
    ]
