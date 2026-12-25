"""Empfängt den Lesekopf über MQTT. Verbindet sich selbst neu, auch wenn der Broker beim Start fehlt."""

from collections.abc import Callable

import paho.mqtt.client as mqtt
from paho.mqtt.enums import CallbackAPIVersion
from paho.mqtt.reasoncodes import ReasonCode

from venus_grid_meter.ehz import Ehzmeldung, ehzmeldung_lesen
from venus_grid_meter.konfiguration import Broker
from venus_grid_meter.messwerte import UnbrauchbareNachricht
from venus_grid_meter.stoerung import Stoerungsprotokoll

LEBENSZEICHEN_SEKUNDEN = 10
LAENGSTE_PAUSE_VOR_NEUEM_VERSUCH_SEKUNDEN = 10

type Empfaenger = Callable[[Ehzmeldung], None]


def ehz_empfang_starten(broker: Broker, empfangen: Empfaenger) -> mqtt.Client:
    client = mqtt.Client(CallbackAPIVersion.VERSION2)
    client.username_pw_set(broker.benutzer, broker.passwort)
    client.reconnect_delay_set(max_delay=LAENGSTE_PAUSE_VOR_NEUEM_VERSUCH_SEKUNDEN)
    _verbindung_ueberwachen(client, broker.topic)
    client.on_message = _nachrichten_weitergeben_an(empfangen)
    client.connect_async(broker.adresse, broker.port, keepalive=LEBENSZEICHEN_SEKUNDEN)
    client.loop_start()
    return client


def _verbindung_ueberwachen(client: mqtt.Client, topic: str) -> None:
    protokoll = Stoerungsprotokoll("Broker")

    def verbunden(_client: mqtt.Client, _daten: object, _flags: object, ergebnis: ReasonCode, _mehr: object) -> None:
        """Abonniert bei jeder neuen Verbindung, der Broker merkt sich nichts."""
        if ergebnis.is_failure:
            protokoll.gestoert(ConnectionRefusedError(str(ergebnis)))
            return
        client.subscribe(topic)
        protokoll.in_ordnung()

    def getrennt(_client: mqtt.Client, _daten: object, _flags: object, grund: ReasonCode, _mehr: object) -> None:
        protokoll.gestoert(ConnectionError(str(grund)))

    client.on_connect = verbunden
    client.on_disconnect = getrennt


def _nachrichten_weitergeben_an(empfangen: Empfaenger) -> Callable[[mqtt.Client, object, mqtt.MQTTMessage], None]:
    protokoll = Stoerungsprotokoll("Lesekopf")

    def weitergeben(_client: mqtt.Client, _daten: object, nachricht: mqtt.MQTTMessage) -> None:
        if nachricht.retain:
            return  # Vom Broker aufbewahrt, also beliebig alt.
        try:
            empfangen(ehzmeldung_lesen(nachricht.payload))
            protokoll.in_ordnung()
        except UnbrauchbareNachricht as fehler:
            protokoll.gestoert(fehler)

    return weitergeben
