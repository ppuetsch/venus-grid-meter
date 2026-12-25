from pathlib import Path

import pytest

from venus_grid_meter.configuration import Broker, Configuration, load_configuration

EXAMPLE = Path(__file__).parent.parent / "configuration.example.ini"


def test_example_is_valid() -> None:
    assert load_configuration(EXAMPLE) == Configuration(
        broker=Broker("192.0.2.10", 1883, "venus", "secret", "tele/tasmota_123456/SENSOR"),
        tasmota_address="192.0.2.11",
        shelly_address="192.0.2.20",
    )


def test_percent_signs_and_umlauts_in_the_password(tmp_path: Path) -> None:
    file = tmp_path / "configuration.ini"
    file.write_text(EXAMPLE.read_text(encoding="utf-8").replace("secret", "100%ä"), encoding="utf-8")
    assert load_configuration(file).broker.password == "100%ä"  # noqa: S105


def test_password_does_not_show_up_in_logs() -> None:
    assert "secret" not in repr(load_configuration(EXAMPLE))


def test_missing_file_is_noticed_at_once(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        load_configuration(tmp_path / "missing.ini")
