import socket
import sys
import threading

import pytest
from http_device import http_device

from venus_grid_meter import http_polling
from venus_grid_meter.http_polling import fetch, start_polling
from venus_grid_meter.readings import UnusableMessageError


def test_fetches_the_path() -> None:
    with http_device(b"response") as device:
        assert fetch(device.address, "/status?a=1") == b"response"
        assert device.requested_paths == ["/status?a=1"]


def test_error_status_is_unusable() -> None:
    with http_device(b"") as device:
        device.status = 500
        with pytest.raises(UnusableMessageError, match=r"^HTTP status 500$"):
            fetch(device.address, "/")


def test_oversized_response_is_cut_off() -> None:
    with http_device(b" " * 65_537) as device:
        assert len(fetch(device.address, "/")) == 65_536


def test_unreachable() -> None:
    with socket.socket() as occupied:
        occupied.bind(("127.0.0.1", 0))
        address = f"127.0.0.1:{occupied.getsockname()[1]}"
        with pytest.raises(OSError):  # noqa: PT011 (the subclass depends on the operating system)
            fetch(address, "/")


def test_mute_device_does_not_block_polling(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(http_polling, "RESPONSE_TIMEOUT", 0.1)
    with socket.create_server(("127.0.0.1", 0)) as mute:
        address = f"127.0.0.1:{mute.getsockname()[1]}"
        with pytest.raises(TimeoutError):
            fetch(address, "/")


@pytest.mark.filterwarnings("ignore::pytest.PytestUnhandledThreadExceptionWarning")
def test_polling_continues_in_the_background(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(http_polling, "POLLING_INTERVAL", 0.01)
    polling_threads: list[threading.Thread] = []
    polled_twice = threading.Event()

    def poll() -> None:
        polling_threads.append(threading.current_thread())
        if len(polling_threads) == 2:
            polled_twice.set()
            sys.exit()  # Ends only the polling thread, which would otherwise outlive the test.

    start_polling("Meter", poll)

    assert polled_twice.wait(timeout=5)
    polling_threads[0].join()
    assert polling_threads[0].name == "Meter"
    assert polling_threads[0].daemon


@pytest.mark.parametrize(("poll_duration", "expected_pause"), [(0.3, 0.7), (2.0, 0)])
def test_pause_compensates_for_the_duration_of_the_poll(
    monkeypatch: pytest.MonkeyPatch, poll_duration: float, expected_pause: float
) -> None:
    pauses: list[float] = []

    def pause(seconds: float) -> None:
        pauses.append(seconds)
        sys.exit()

    monkeypatch.setattr(http_polling, "sleep", pause)
    monkeypatch.setattr(http_polling, "monotonic", iter([100.0, 100.0 + poll_duration]).__next__)
    with pytest.raises(SystemExit):
        http_polling._poll_forever(lambda: None)
    assert pauses == [pytest.approx(expected_pause)]
