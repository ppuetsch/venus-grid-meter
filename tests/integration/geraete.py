"""Lesekopf, Broker und Shelly für die Integrationstests. Jedes Gerät lässt sich einzeln ausfallen lassen."""

import socket
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import paho.mqtt.client as mqtt
from bausteine import einzelmeldung, sammelmeldung, shelly_status
from paho.mqtt.enums import CallbackAPIVersion

TOPIC = "tele/zaehler/SENSOR"
MELDETAKT_SEKUNDEN = 0.5


def freier_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


class Broker:
    def __init__(self, ordner: Path) -> None:
        self.port = freier_port()
        self._einstellungen = ordner / "mosquitto.conf"
        self._einstellungen.write_text(f"listener {self.port} 127.0.0.1\nallow_anonymous true\n")
        self._prozess: subprocess.Popen[bytes] | None = None

    def starten(self) -> None:
        self._prozess = subprocess.Popen(["/usr/sbin/mosquitto", "-c", str(self._einstellungen)])  # noqa: S603

    def beenden(self) -> None:
        if self._prozess is not None:
            self._prozess.kill()
            self._prozess.wait()
            self._prozess = None


class Lesekopf:
    """Verhält sich wie Tasmota: Verschoben schickt er nur noch Sammelmeldungen mit dem letzten Wert."""

    def __init__(self, broker: Broker) -> None:
        self.leistung = 100.0
        self.sieht_den_zaehler = True
        self.ist_eingeschaltet = True
        self.stoerung: bytes | None = None
        self._client = mqtt.Client(CallbackAPIVersion.VERSION2)
        self._client.reconnect_delay_set(max_delay=1)
        self._client.connect_async("127.0.0.1", broker.port)
        self._client.loop_start()
        threading.Thread(target=self._dauernd_melden, daemon=True).start()

    def _dauernd_melden(self) -> None:
        zuletzt_gelesen = self.leistung
        while True:
            time.sleep(MELDETAKT_SEKUNDEN)
            if not (self.ist_eingeschaltet and self._client.is_connected()):
                continue
            if self.stoerung is not None:
                self._client.publish(TOPIC, self.stoerung)
                continue
            if self.sieht_den_zaehler:
                zuletzt_gelesen = self.leistung
                self._client.publish(TOPIC, einzelmeldung(zuletzt_gelesen))
            self._client.publish(TOPIC, sammelmeldung(zuletzt_gelesen))


class Shelly:
    def __init__(self) -> None:
        self.leistungen = (10.0, 20.0, 30.0)
        self.haengt = False
        self.stoerung: bytes | None = None
        self.port = freier_port()
        self._server: ThreadingHTTPServer | None = None

    def starten(self) -> None:
        geraet = self

        class Antwortender(BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                while geraet.haengt:
                    time.sleep(0.1)
                self.send_response(200)
                self.end_headers()
                self.wfile.write(geraet.stoerung or shelly_status(*geraet.leistungen))

            def log_message(self, format: str, *args: object) -> None:
                """Kein Zugriffsprotokoll in der Testausgabe."""

        self._server = ThreadingHTTPServer(("127.0.0.1", self.port), Antwortender)
        self._server.daemon_threads = True
        threading.Thread(target=self._server.serve_forever, daemon=True).start()

    def beenden(self) -> None:
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
            self._server = None
