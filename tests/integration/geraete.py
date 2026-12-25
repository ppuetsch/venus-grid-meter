"""Lesekopf, Broker und Shelly für die Integrationstests. Jedes Gerät lässt sich einzeln ausfallen lassen."""

import socket
import subprocess
import threading
import time
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import paho.mqtt.client as mqtt
from bausteine import einzelmeldung, sammelmeldung, shelly_status, tasmota_status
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


def http_server_starten(port: int, antwort_bilden: Callable[[], bytes | None]) -> ThreadingHTTPServer:
    """Ohne Antwort meldet das Gerät einen Fehlerstatus."""

    class Antwortender(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            antwort = antwort_bilden()
            self.send_response(503 if antwort is None else 200)
            self.end_headers()
            self.wfile.write(antwort or b"")

        def log_message(self, format: str, *args: object) -> None:
            """Kein Zugriffsprotokoll in der Testausgabe."""

    server = ThreadingHTTPServer(("127.0.0.1", port), Antwortender)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


class Lesekopf:
    """Verhält sich wie Tasmota.

    Verschoben schickt er nur noch Sammelmeldungen mit dem letzten Wert, und auch die Web-API nennt nur noch diesen.
    """

    def __init__(self, broker: Broker) -> None:
        self.leistung = 100.0
        self.sieht_den_zaehler = True
        self.ist_eingeschaltet = True
        self.erreicht_den_broker = True
        self.stoerung: bytes | None = None
        self.web_port = freier_port()
        self._gelesene_leistung = self.leistung
        self._bezug_wh = 1_234_567.8
        self._client = mqtt.Client(CallbackAPIVersion.VERSION2)
        self._client.reconnect_delay_set(max_delay=1)
        self._client.connect_async("127.0.0.1", broker.port)
        self._client.loop_start()
        http_server_starten(self.web_port, self._web_antwort)
        threading.Thread(target=self._dauernd_melden, daemon=True).start()

    def _web_antwort(self) -> bytes | None:
        if not self.ist_eingeschaltet:
            return None
        return self.stoerung or tasmota_status(self._gelesene_leistung, self._bezug_wh)

    def _dauernd_melden(self) -> None:
        while True:
            time.sleep(MELDETAKT_SEKUNDEN)
            if self.sieht_den_zaehler:
                self._gelesene_leistung = self.leistung
                self._bezug_wh += 0.1
            if self.ist_eingeschaltet and self.erreicht_den_broker and self._client.is_connected():
                self._ueber_mqtt_melden()

    def _ueber_mqtt_melden(self) -> None:
        if self.stoerung is not None:
            self._client.publish(TOPIC, self.stoerung)
            return
        if self.sieht_den_zaehler:
            self._client.publish(TOPIC, einzelmeldung(self._gelesene_leistung))
        self._client.publish(TOPIC, sammelmeldung(self._gelesene_leistung, self._bezug_wh))


class Shelly:
    def __init__(self) -> None:
        self.leistungen = (10.0, 20.0, 30.0)
        self.haengt = False
        self.stoerung: bytes | None = None
        self.port = freier_port()
        self._server: ThreadingHTTPServer | None = None

    def starten(self) -> None:
        self._server = http_server_starten(self.port, self._antwort)

    def _antwort(self) -> bytes:
        while self.haengt:
            time.sleep(0.1)
        return self.stoerung or shelly_status(*self.leistungen)

    def beenden(self) -> None:
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
            self._server = None
