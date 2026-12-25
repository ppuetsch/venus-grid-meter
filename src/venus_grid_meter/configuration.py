"""Credentials and addresses, see configuration.example.ini."""

from configparser import ConfigParser
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class Broker:
    address: str
    port: int
    user: str
    password: str = field(repr=False)
    topic: str


@dataclass(frozen=True)
class Configuration:
    broker: Broker
    tasmota_address: str
    shelly_address: str


def load_configuration(file: Path) -> Configuration:
    parser = ConfigParser(interpolation=None)
    parser.read_string(file.read_text(encoding="utf-8"))
    mqtt = parser["mqtt"]
    return Configuration(
        broker=Broker(
            address=mqtt["address"],
            port=int(mqtt["port"]),
            user=mqtt["user"],
            password=mqtt["password"],
            topic=mqtt["topic"],
        ),
        tasmota_address=parser["tasmota"]["address"],
        shelly_address=parser["shelly"]["address"],
    )
