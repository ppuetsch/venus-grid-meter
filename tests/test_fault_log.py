import logging

import pytest

from venus_grid_meter.fault_log import FaultLog


def test_only_changes_are_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO)
    fault_log = FaultLog("Shelly")

    fault_log.succeeded()
    assert caplog.messages == []

    fault_log.failed(TimeoutError("too slow"))
    fault_log.failed(TimeoutError("still"))
    fault_log.succeeded()
    fault_log.succeeded()
    fault_log.failed(OSError("gone"))

    assert caplog.messages == [
        "Shelly failed: TimeoutError: too slow",
        "Shelly works again",
        "Shelly failed: OSError: gone",
    ]
