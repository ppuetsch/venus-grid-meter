"""Schaltet in einem nachgebauten Dateisystem hin und zurück. svc, pkill und dbus sind Attrappen."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).parents[2]
ALTE_ZEILE = "sh /data/dbus-homeassistant/install.sh"
FREMDE_ZEILE = "sh /data/apps/venus-jk-battery/venus/einschalten.sh &"

pytestmark = pytest.mark.skipif(shutil.which("dbus-run-session") is None, reason="nur im Container")


class Venus:
    def __init__(self, wurzel: Path) -> None:
        self.wurzel = wurzel
        for ordner in ("data/apps/venus-grid-meter", "data/conf", "data/dbus-homeassistant", "service", "befehle"):
            (wurzel / ordner).mkdir(parents=True)
        shutil.copytree(REPO / "venus", wurzel / "data/apps/venus-grid-meter/venus")
        self.konfiguration = wurzel / "data/conf/venus-grid-meter.ini"
        self.konfiguration.touch()
        self.rc_local = wurzel / "data/rc.local"
        self.rc_local.write_text(f"#!/bin/bash\n{ALTE_ZEILE}\n\n{FREMDE_ZEILE}\n")
        self.alter_dienst = wurzel / "service/dbus-homeassistant"
        self.neuer_dienst = wurzel / "service/venus-grid-meter"
        installation = f"ln -s {wurzel}/data/dbus-homeassistant {self.alter_dienst}\n"
        (wurzel / "data/dbus-homeassistant/install.sh").write_text(installation)
        self.alter_dienst.symlink_to(wurzel / "data/dbus-homeassistant")
        for befehl in ("svc", "pkill", "sleep"):
            self.befehl_nachbauen(befehl, f'echo "{befehl} $*" >> {wurzel}/aufrufe')
        self.quellen_melden("ehz", 1)

    def befehl_nachbauen(self, name: str, inhalt: str) -> None:
        datei = self.wurzel / "befehle" / name
        datei.write_text(f"#!/bin/sh\n{inhalt}\n")
        datei.chmod(0o755)

    def quellen_melden(self, quelle: str, shelly_liefert: int) -> None:
        self.befehl_nachbauen(
            "dbus", f"case $3 in /Source) echo \"value = '{quelle}'\";; *) echo 'value = {shelly_liefert}';; esac"
        )

    def ausfuehren(self, skript: str) -> int:
        umgebung = os.environ | {
            "WURZEL": str(self.wurzel),
            "PATH": f"{self.wurzel}/befehle:{os.environ['PATH']}",
            "SEKUNDEN_BIS_ZUR_UMKEHR": "2",
        }
        befehl = ["/bin/sh", str(self.wurzel / "data/apps/venus-grid-meter/venus" / skript)]
        return subprocess.run(befehl, env=umgebung, check=False).returncode  # noqa: S603

    def startzeilen(self) -> list[str]:
        return [zeile for zeile in self.rc_local.read_text().splitlines() if zeile and not zeile.startswith("#!")]


@pytest.fixture
def venus(tmp_path: Path) -> Venus:
    return Venus(tmp_path)


def neuer_treiber_ist_aktiv(venus: Venus) -> bool:
    [erste, zweite] = venus.startzeilen()
    return (
        venus.neuer_dienst.is_symlink()
        and not venus.alter_dienst.is_symlink()
        and erste == FREMDE_ZEILE
        and "venus-grid-meter/venus/einschalten.sh" in zweite
    )


def alter_treiber_ist_aktiv(venus: Venus) -> bool:
    return (
        venus.alter_dienst.is_symlink()
        and not venus.neuer_dienst.is_symlink()
        and venus.startzeilen() == [FREMDE_ZEILE, ALTE_ZEILE]
    )


def test_hin_und_zurueck(venus: Venus) -> None:
    assert venus.ausfuehren("umschalten.sh") == 0
    assert neuer_treiber_ist_aktiv(venus)
    assert f"pkill -f {venus.wurzel}/data/dbus-homeassistant/dbus-mqtt.py" in (venus.wurzel / "aufrufe").read_text()
    assert os.access(venus.neuer_dienst / "run", os.X_OK)
    assert os.access(venus.rc_local, os.X_OK)
    assert venus.rc_local.read_text().startswith("#!/bin/bash\n")

    assert venus.ausfuehren("ausschalten.sh") == 0
    assert alter_treiber_ist_aktiv(venus)


def test_wiederholtes_einschalten_aendert_nichts(venus: Venus) -> None:
    venus.ausfuehren("einschalten.sh")
    vorher = venus.rc_local.read_text()
    assert venus.ausfuehren("einschalten.sh") == 0
    assert neuer_treiber_ist_aktiv(venus)
    assert venus.rc_local.read_text() == vorher


@pytest.mark.parametrize(("quelle", "shelly_liefert"), [("shelly", 1), ("ehz", 0)])
def test_kehrt_von_selbst_um_wenn_eine_quelle_fehlt(venus: Venus, quelle: str, shelly_liefert: int) -> None:
    venus.quellen_melden(quelle, shelly_liefert)
    assert venus.ausfuehren("umschalten.sh") == 1
    assert alter_treiber_ist_aktiv(venus)


def test_ohne_konfiguration_bleibt_der_abgeloeste_treiber(venus: Venus) -> None:
    venus.konfiguration.unlink()
    vorher = venus.rc_local.read_text()
    assert venus.ausfuehren("umschalten.sh") == 1
    assert venus.alter_dienst.is_symlink()
    assert venus.rc_local.read_text() == vorher
