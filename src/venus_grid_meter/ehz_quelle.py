"""Verbindet die beiden Wege zum Lesekopf: MQTT, und ersatzweise die Web-API."""

from collections.abc import Callable
from time import monotonic

from venus_grid_meter.ehz import Ehzmeldung
from venus_grid_meter.ehz_abfrage import ehz_abfrage_starten
from venus_grid_meter.ehz_empfang import ehz_empfang_starten
from venus_grid_meter.konfiguration import Konfiguration
from venus_grid_meter.messreihe import Messreihe
from venus_grid_meter.messwerte import Watt


def ehz_quelle_starten(konfiguration: Konfiguration, empfangen: Callable[[Ehzmeldung], None]) -> None:
    """Entscheidend ist, ob Werte ankommen. Ein verbundener Broker nützt nichts, wenn Tasmota ihn nicht erreicht."""
    ueber_mqtt = Messreihe[Watt]()

    def mqtt_empfangen(meldung: Ehzmeldung) -> None:
        if meldung.leistung is not None:
            ueber_mqtt.aufnehmen(monotonic(), meldung.leistung)
        empfangen(meldung)

    def mqtt_schweigt() -> bool:
        return ueber_mqtt.frischer_wert(monotonic()) is None

    ehz_empfang_starten(konfiguration.broker, mqtt_empfangen)
    ehz_abfrage_starten(konfiguration.tasmota_adresse, mqtt_schweigt, empfangen)
