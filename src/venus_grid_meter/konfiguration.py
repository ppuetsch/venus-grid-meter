"""Zugangsdaten und Adressen, siehe konfiguration.beispiel.ini."""

from configparser import ConfigParser
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class Broker:
    adresse: str
    port: int
    benutzer: str
    passwort: str = field(repr=False)
    topic: str


@dataclass(frozen=True)
class Konfiguration:
    broker: Broker
    tasmota_adresse: str
    shelly_adresse: str


def konfiguration_laden(datei: Path) -> Konfiguration:
    parser = ConfigParser(interpolation=None)
    parser.read_string(datei.read_text(encoding="utf-8"))
    ehz = parser["ehz"]
    return Konfiguration(
        broker=Broker(
            adresse=ehz["broker"],
            port=int(ehz["port"]),
            benutzer=ehz["benutzer"],
            passwort=ehz["passwort"],
            topic=ehz["topic"],
        ),
        tasmota_adresse=ehz["tasmota"],
        shelly_adresse=parser["shelly"]["adresse"],
    )
