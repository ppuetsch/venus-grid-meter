"""An HTTP device with an adjustable response for the unit tests."""

import threading
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, HTTPServer


@dataclass
class HttpDevice:
    response: bytes
    address: str = ""
    status: int = 200
    requested_paths: list[str] = field(default_factory=list)


@contextmanager
def http_device(response: bytes) -> Iterator[HttpDevice]:
    device = HttpDevice(response)

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            device.requested_paths.append(self.path)
            self.send_response(device.status)
            self.end_headers()
            self.wfile.write(device.response)

        def log_message(self, format: str, *args: object) -> None:
            """No access log in the test output."""

    server = HTTPServer(("127.0.0.1", 0), Handler)
    device.address = f"127.0.0.1:{server.server_port}"
    threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()
    yield device
    server.shutdown()
    server.server_close()
