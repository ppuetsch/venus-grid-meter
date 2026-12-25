"""IR head, broker and Shelly for the integration tests. Each device can be made to fail on its own."""

import socket
import subprocess
import threading
import time
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import paho.mqtt.client as mqtt
from paho.mqtt.enums import CallbackAPIVersion
from sample_messages import live_message, shelly_status, tasmota_status, telemetry_message

TOPIC = "tele/meter/SENSOR"
PUBLISHING_INTERVAL_SECONDS = 0.5


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


class Broker:
    def __init__(self, directory: Path) -> None:
        self.port = free_port()
        self._settings = directory / "mosquitto.conf"
        self._settings.write_text(f"listener {self.port} 127.0.0.1\nallow_anonymous true\n")
        self._process: subprocess.Popen[bytes] | None = None

    def start(self) -> None:
        self._process = subprocess.Popen(["/usr/sbin/mosquitto", "-c", str(self._settings)])  # noqa: S603

    def stop(self) -> None:
        if self._process is not None:
            self._process.kill()
            self._process.wait()
            self._process = None


def start_http_server(port: int, build_response: Callable[[], bytes | None]) -> ThreadingHTTPServer:
    """Without a response the device reports an error status."""

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            response = build_response()
            self.send_response(503 if response is None else 200)
            self.end_headers()
            self.wfile.write(response or b"")

        def log_message(self, format: str, *args: object) -> None:
            """No access log in the test output."""

    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


class IrHead:
    """Behaves like Tasmota.

    Once moved, it only sends telemetry messages with the last value, and the web API names only this one as well.
    """

    def __init__(self, broker: Broker) -> None:
        self.power = 100.0
        self.sees_the_meter = True
        self.is_switched_on = True
        self.reaches_the_broker = True
        self.garbage: bytes | None = None
        self.web_port = free_port()
        self._last_read_power = self.power
        self._imported_wh = 1_234_567.8
        self._client = mqtt.Client(CallbackAPIVersion.VERSION2)
        self._client.reconnect_delay_set(max_delay=1)
        self._client.connect_async("127.0.0.1", broker.port)
        self._client.loop_start()
        start_http_server(self.web_port, self._web_response)
        threading.Thread(target=self._read_forever, daemon=True).start()

    def _web_response(self) -> bytes | None:
        if not self.is_switched_on:
            return None
        return self.garbage or tasmota_status(self._last_read_power, self._imported_wh)

    def _read_forever(self) -> None:
        while True:
            time.sleep(PUBLISHING_INTERVAL_SECONDS)
            if self.sees_the_meter:
                self._last_read_power = self.power
                self._imported_wh += 0.1
            if self.is_switched_on and self.reaches_the_broker and self._client.is_connected():
                self._publish()

    def _publish(self) -> None:
        if self.garbage is not None:
            self._client.publish(TOPIC, self.garbage)
            return
        if self.sees_the_meter:
            self._client.publish(TOPIC, live_message(self._last_read_power))
        self._client.publish(TOPIC, telemetry_message(self._last_read_power, self._imported_wh))


class Shelly:
    def __init__(self) -> None:
        self.powers = (10.0, 20.0, 30.0)
        self.flickers = False
        """Real measurements never stay exactly the same, constant ones count as frozen."""
        self.hangs = False
        self.garbage: bytes | None = None
        self.port = free_port()
        self._server: ThreadingHTTPServer | None = None

    def start(self) -> None:
        self._server = start_http_server(self.port, self._response)

    def _response(self) -> bytes:
        while self.hangs:
            time.sleep(0.1)
        first, second, third = self.powers
        flicker = int(time.monotonic()) % 2 / 10 if self.flickers else 0
        return self.garbage or shelly_status(first + flicker, second, third)

    def stop(self) -> None:
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
            self._server = None
