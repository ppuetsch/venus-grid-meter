from pathlib import Path

import pytest

from venus_grid_meter.konfiguration import Broker, Konfiguration, konfiguration_laden

BEISPIEL = Path(__file__).parent.parent / "konfiguration.beispiel.ini"


def test_beispiel_ist_gueltig() -> None:
    assert konfiguration_laden(BEISPIEL) == Konfiguration(
        broker=Broker("192.0.2.10", 1883, "venus", "geheim", "tele/tasmota_123456/SENSOR"),
        tasmota_adresse="192.0.2.11",
        shelly_adresse="192.0.2.20",
    )


def test_prozentzeichen_und_umlaute_im_passwort(tmp_path: Path) -> None:
    datei = tmp_path / "konfiguration.ini"
    datei.write_text(BEISPIEL.read_text(encoding="utf-8").replace("geheim", "100%ä"), encoding="utf-8")
    assert konfiguration_laden(datei).broker.passwort == "100%ä"


def test_passwort_erscheint_nicht_im_protokoll() -> None:
    assert "geheim" not in repr(konfiguration_laden(BEISPIEL))


def test_fehlende_datei_faellt_sofort_auf(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        konfiguration_laden(tmp_path / "fehlt.ini")
