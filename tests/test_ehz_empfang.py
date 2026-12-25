import logging

import paho.mqtt.client as mqtt
import pytest
from bausteine import einzelmeldung
from paho.mqtt.packettypes import PacketTypes
from paho.mqtt.reasoncodes import ReasonCode

from venus_grid_meter.ehz import Ehzmeldung
from venus_grid_meter.ehz_empfang import ehz_empfang_starten
from venus_grid_meter.konfiguration import Broker

BROKER = Broker("192.0.2.10", 1884, "venus", "geheim", "tele/zaehler/SENSOR")


class Empfang:
    """Der echte Client ohne Netzwerk. Die Verbindung selbst prüft tests/integration mit einem echten Broker."""

    def __init__(self) -> None:
        self.empfangene: list[Ehzmeldung] = []
        self.client = ehz_empfang_starten(BROKER, self.empfangene.append)

    def zustellen(self, nutzlast: bytes, *, aufbewahrt: bool = False) -> None:
        nachricht = mqtt.MQTTMessage()
        nachricht.payload = nutzlast
        nachricht.retain = aufbewahrt
        assert self.client.on_message is not None
        self.client.on_message(self.client, None, nachricht)


@pytest.fixture
def aufrufe(monkeypatch: pytest.MonkeyPatch) -> dict[str, tuple[object, ...]]:
    notierte: dict[str, tuple[object, ...]] = {}

    def notieren(name: str) -> None:
        monkeypatch.setattr(
            mqtt.Client, name, lambda _, *args, **kwargs: notierte.update({name: (*args, *kwargs.items())})
        )

    for name in ("connect_async", "loop_start", "subscribe", "username_pw_set", "reconnect_delay_set"):
        notieren(name)
    return notierte


@pytest.fixture
def empfang(aufrufe: dict[str, tuple[object, ...]]) -> Empfang:
    assert aufrufe == {}
    return Empfang()


def test_verbindet_im_hintergrund(empfang: Empfang, aufrufe: dict[str, tuple[object, ...]]) -> None:
    assert empfang.empfangene == []
    assert aufrufe == {
        "username_pw_set": ("venus", "geheim"),
        "reconnect_delay_set": (("max_delay", 10),),
        "connect_async": ("192.0.2.10", 1884, ("keepalive", 10)),
        "loop_start": (),
    }


def verbinden(empfang: Empfang, ergebnis: str) -> None:
    grund = ReasonCode(PacketTypes.CONNACK, ergebnis)  # type: ignore[no-untyped-call]
    empfang.client.on_connect(empfang.client, None, {}, grund, None)  # type: ignore[misc, arg-type, call-arg]


def trennen(empfang: Empfang) -> None:
    grund = ReasonCode(PacketTypes.DISCONNECT, "Unspecified error")  # type: ignore[no-untyped-call]
    empfang.client.on_disconnect(empfang.client, None, {}, grund, None)  # type: ignore[misc, arg-type, call-arg]


def test_abonniert_bei_jeder_verbindung(
    empfang: Empfang, aufrufe: dict[str, tuple[object, ...]], caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO)
    verbinden(empfang, "Success")
    assert aufrufe["subscribe"] == ("tele/zaehler/SENSOR",)
    del aufrufe["subscribe"]

    trennen(empfang)
    verbinden(empfang, "Success")
    assert aufrufe["subscribe"] == ("tele/zaehler/SENSOR",)
    assert caplog.messages == ["Broker gestört: ConnectionError: Unspecified error", "Broker liefert wieder"]


def test_abgewiesene_anmeldung_steht_nur_einmal_im_protokoll(
    empfang: Empfang, aufrufe: dict[str, tuple[object, ...]], caplog: pytest.LogCaptureFixture
) -> None:
    for _ in range(3):
        verbinden(empfang, "Not authorized")
        trennen(empfang)
    assert "subscribe" not in aufrufe
    assert caplog.messages == ["Broker gestört: ConnectionRefusedError: Not authorized"]


def test_brauchbares_wird_weitergegeben_und_unbrauchbares_uebersprungen(
    empfang: Empfang, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO)
    empfang.zustellen(b"kaputt")
    empfang.zustellen(einzelmeldung(5))
    assert empfang.empfangene == [Ehzmeldung(leistung=5, staende=None)]
    assert caplog.messages == [
        "Lesekopf gestört: UnbrauchbareNachricht: kein JSON-Objekt: b'kaputt'",
        "Lesekopf liefert wieder",
    ]


def test_aufbewahrte_nachrichten_zaehlen_nicht(empfang: Empfang) -> None:
    empfang.zustellen(einzelmeldung(5), aufbewahrt=True)
    assert empfang.empfangene == []
