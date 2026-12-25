"""Ein HTTP-Gerät mit einstellbarer Antwort für die Unit-Tests."""

import threading
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, HTTPServer


@dataclass
class HttpGeraet:
    antwort: bytes
    adresse: str = ""
    status: int = 200
    abgefragte_pfade: list[str] = field(default_factory=list)


@contextmanager
def http_geraet(antwort: bytes) -> Iterator[HttpGeraet]:
    geraet = HttpGeraet(antwort)

    class Antwortender(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            geraet.abgefragte_pfade.append(self.path)
            self.send_response(geraet.status)
            self.end_headers()
            self.wfile.write(geraet.antwort)

        def log_message(self, format: str, *args: object) -> None:
            """Kein Zugriffsprotokoll in der Testausgabe."""

    server = HTTPServer(("127.0.0.1", 0), Antwortender)
    geraet.adresse = f"127.0.0.1:{server.server_port}"
    threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()
    yield geraet
    server.shutdown()
    server.server_close()
