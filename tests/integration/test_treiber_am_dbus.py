"""Startet den echten Treiber mit echtem Broker und eigenem D-Bus und lässt Teile davon ausfallen.

Braucht Linux, dbus-python, PyGObject, Mosquitto und velib_python von Victron, siehe Dockerfile.
"""

import os
import signal
import subprocess
import sys
import time
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

dbus = pytest.importorskip("dbus")
pytest.importorskip("vedbus")

from geraete import TOPIC, Broker, Lesekopf, Shelly  # noqa: E402

DIENST = "com.victronenergy.grid.ehz"
FRIST_SEKUNDEN = 25
SUMME_DES_SHELLY = 60
LAENGER_ALS_DIE_FRIST_DES_WACHHUNDS = 12


class Anlage:
    def __init__(self, ordner: Path) -> None:
        self.broker = Broker(ordner)
        self.shelly = Shelly()
        self.lesekopf = Lesekopf(self.broker)
        self.treiber: subprocess.Popen[bytes] | None = None
        self._konfiguration = ordner / "konfiguration.ini"
        self._konfiguration.write_text(
            f"[ehz]\nbroker=127.0.0.1\nport={self.broker.port}\nbenutzer=venus\npasswort=geheim\ntopic={TOPIC}\n"
            f"tasmota=127.0.0.1:{self.lesekopf.web_port}\n"
            f"[shelly]\nadresse=127.0.0.1:{self.shelly.port}\n"
        )

    def treiber_starten(self) -> None:
        self.treiber = subprocess.Popen(  # noqa: S603
            [sys.executable, "-m", "venus_grid_meter", str(self._konfiguration)]
        )

    def alles_starten(self) -> None:
        self.broker.starten()
        self.shelly.starten()
        self.treiber_starten()
        warten_bis(lambda: wert("/Source") == "ehz" and wert("/Sources/Shelly/Online") == 1)

    def beenden(self) -> None:
        if self.treiber is not None:
            self.treiber.kill()
            self.treiber.wait()
        self.broker.beenden()
        self.shelly.beenden()


@pytest.fixture
def ausgeschaltete(tmp_path: Path) -> Iterator[Anlage]:
    anlage = Anlage(tmp_path)
    yield anlage
    anlage.beenden()


@pytest.fixture
def anlage(ausgeschaltete: Anlage) -> Anlage:
    ausgeschaltete.alles_starten()
    return ausgeschaltete


def aufrufen(dienst: str, pfad: str, methode: str, *argumente: object) -> object:
    """Der Test läuft weiter, auch wenn er seinen Bus absichtlich beendet hat."""
    bus = dbus.SessionBus()
    bus.set_exit_on_disconnect(False)
    return bus.call_blocking(dienst, pfad, None, methode, None, argumente)


def wert(pfad: str) -> object:
    """None, solange der Dienst fehlt oder den Wert nicht kennt."""
    try:
        gelesen = aufrufen(DIENST, pfad, "GetValue")
    except dbus.DBusException:
        return None
    return None if isinstance(gelesen, dbus.Array) else gelesen


def ist_angemeldet() -> bool:
    return DIENST in dbus.SessionBus().list_names()


def warten_bis(bedingung: Callable[[], bool]) -> None:
    ende = time.monotonic() + FRIST_SEKUNDEN
    while not bedingung():
        assert time.monotonic() < ende, "Zustand nicht rechtzeitig erreicht"
        time.sleep(0.1)


def warten_auf_quelle(quelle: str) -> None:
    warten_bis(lambda: wert("/Source") == quelle)


def test_beide_quellen_ergeben_einen_zaehler(anlage: Anlage) -> None:
    anlage.lesekopf.leistung = -900
    warten_bis(lambda: wert("/Ac/Power") == -900)

    assert wert("/DeviceInstance") == 40
    assert [wert(f"/Ac/L{nummer}/Power") for nummer in (1, 2, 3)] == [-310, -300, -290]
    assert wert("/Ac/L2/Voltage") == 226
    warten_bis(lambda: wert("/Ac/Energy/Forward") == pytest.approx(1234.6, abs=0.1))


def test_verschobener_lesekopf(anlage: Anlage) -> None:
    """Er meldet weiter 5000 W Bezug. Die Batterie würde dagegen anregeln, bis sie leer ist."""
    anlage.lesekopf.leistung = 5000
    warten_bis(lambda: wert("/Ac/Power") == 5000)
    anlage.lesekopf.sieht_den_zaehler = False

    warten_auf_quelle("shelly")
    assert wert("/Ac/Power") == SUMME_DES_SHELLY
    assert wert("/Sources/Ehz/Online") == 0
    assert wert("/Ac/Energy/Forward") == pytest.approx(1234.6, abs=0.1)

    anlage.lesekopf.sieht_den_zaehler = True
    warten_auf_quelle("ehz")


def test_verschobener_lesekopf_ohne_shelly_nimmt_den_zaehler_vom_bus(anlage: Anlage) -> None:
    anlage.lesekopf.sieht_den_zaehler = False
    anlage.shelly.beenden()
    warten_bis(lambda: not ist_angemeldet())

    anlage.lesekopf.sieht_den_zaehler = True
    warten_auf_quelle("ehz")
    assert wert("/Ac/Power") == 100

    anlage.shelly.starten()
    warten_bis(lambda: wert("/Sources/Shelly/Online") == 1)


@pytest.mark.parametrize("nutzlast", [b"kaputt", b'{"SML":{"Power_curr":99999999}}'])
def test_unbrauchbare_werte_des_lesekopfs(anlage: Anlage, nutzlast: bytes) -> None:
    anlage.lesekopf.stoerung = nutzlast
    warten_auf_quelle("shelly")

    anlage.lesekopf.stoerung = None
    warten_auf_quelle("ehz")


def test_lesekopf_ohne_strom(anlage: Anlage) -> None:
    anlage.lesekopf.ist_eingeschaltet = False
    warten_auf_quelle("shelly")


@pytest.mark.parametrize("ausfall", ["Broker beendet", "Tasmota erreicht den Broker nicht"])
def test_ohne_mqtt_wird_der_lesekopf_direkt_abgefragt(anlage: Anlage, ausfall: str) -> None:
    if ausfall == "Broker beendet":
        anlage.broker.beenden()
    else:
        anlage.lesekopf.erreicht_den_broker = False
    warten_auf_quelle("shelly")
    warten_auf_quelle("ehz")

    anlage.lesekopf.leistung = -700
    warten_bis(lambda: wert("/Ac/Power") == -700)


def test_ohne_mqtt_und_shelly_bleibt_der_zaehler_durch_die_web_api_angemeldet(anlage: Anlage) -> None:
    anlage.shelly.beenden()
    anlage.broker.beenden()
    ende = time.monotonic() + 8
    while time.monotonic() < ende:
        assert ist_angemeldet()
        time.sleep(0.2)
    assert wert("/Source") == "ehz"
    assert wert("/Sources/Shelly/Online") == 0


def test_verschobener_lesekopf_faellt_auch_ueber_die_web_api_auf(anlage: Anlage) -> None:
    anlage.broker.beenden()
    warten_auf_quelle("shelly")
    warten_auf_quelle("ehz")

    anlage.lesekopf.sieht_den_zaehler = False
    warten_auf_quelle("shelly")
    anlage.shelly.beenden()
    warten_bis(lambda: not ist_angemeldet())


@pytest.mark.parametrize("ausfall", ["weg", "hängt", "unbrauchbar"])
def test_ausfall_des_shelly_kostet_nur_die_phasenwerte(anlage: Anlage, ausfall: str) -> None:
    if ausfall == "weg":
        anlage.shelly.beenden()
    elif ausfall == "hängt":
        anlage.shelly.haengt = True
    else:
        anlage.shelly.stoerung = b"kaputt"
    warten_bis(lambda: wert("/Sources/Shelly/Online") == 0)

    anlage.lesekopf.leistung = 300
    warten_bis(lambda: wert("/Ac/Power") == 300)

    assert wert("/Source") == "ehz"
    assert wert("/Ac/L1/Power") == 100
    assert wert("/Ac/L1/Voltage") is None


def test_start_nur_mit_shelly(ausgeschaltete: Anlage) -> None:
    ausgeschaltete.lesekopf.ist_eingeschaltet = False
    ausgeschaltete.shelly.starten()
    ausgeschaltete.treiber_starten()
    warten_auf_quelle("shelly")

    ausgeschaltete.lesekopf.ist_eingeschaltet = True
    ausgeschaltete.broker.starten()
    warten_auf_quelle("ehz")


@pytest.mark.parametrize("mit_broker", [True, False], ids=["MQTT", "Web-API"])
def test_start_nur_mit_lesekopf(ausgeschaltete: Anlage, mit_broker: bool) -> None:
    if mit_broker:
        ausgeschaltete.broker.starten()
    ausgeschaltete.treiber_starten()
    warten_auf_quelle("ehz")


def test_ohne_quellen_erscheint_kein_zaehler(ausgeschaltete: Anlage) -> None:
    ausgeschaltete.lesekopf.ist_eingeschaltet = False
    ausgeschaltete.treiber_starten()
    time.sleep(3)
    assert not ist_angemeldet()
    assert ausgeschaltete.treiber is not None
    assert ausgeschaltete.treiber.poll() is None


def test_beendeter_treiber_verschwindet_vom_bus(anlage: Anlage) -> None:
    assert anlage.treiber is not None
    anlage.treiber.kill()
    anlage.treiber.wait()
    assert not ist_angemeldet()

    anlage.treiber_starten()
    warten_bis(ist_angemeldet)


def busprozess() -> int:
    name = "org.freedesktop.DBus"
    return int(str(aufrufen(name, "/org/freedesktop/DBus", "GetConnectionUnixProcessID", name)))


def test_ohne_bus_beendet_sich_der_treiber(anlage: Anlage) -> None:
    """Der Dienstverwalter von Venus startet ihn dann neu."""
    os.kill(busprozess(), signal.SIGKILL)
    assert anlage.treiber is not None
    assert anlage.treiber.wait(FRIST_SEKUNDEN) != 0


def test_nach_einem_haengenden_bus_geht_es_mit_aktuellen_werten_weiter(anlage: Anlage) -> None:
    bus = busprozess()
    os.kill(bus, signal.SIGSTOP)
    anlage.lesekopf.leistung = -500
    time.sleep(LAENGER_ALS_DIE_FRIST_DES_WACHHUNDS)
    os.kill(bus, signal.SIGCONT)

    warten_bis(lambda: wert("/Ac/Power") == -500)
    assert anlage.treiber is not None
    assert anlage.treiber.poll() is None


def test_haengender_hauptthread_wird_vom_kernel_beendet() -> None:
    haengendes_programm = (
        "import time, venus_grid_meter.__main__ as treiber;"
        "treiber.TAKT_GILT_ALS_HAENGEND_NACH = 1;"
        "treiber._frist_bis_zum_naechsten_takt_setzen();"
        "time.sleep(20)"
    )
    beendet = subprocess.run([sys.executable, "-c", haengendes_programm], check=False)  # noqa: S603
    assert beendet.returncode == -signal.SIGALRM
