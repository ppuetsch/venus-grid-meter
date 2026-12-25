"""Switches back and forth in a replica of the file system. svc, pkill and dbus are fakes."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).parents[2]
OLD_LINE = "sh /data/dbus-homeassistant/install.sh"
UNRELATED_LINE = "sh /data/apps/another-driver/start.sh &"

pytestmark = pytest.mark.skipif(shutil.which("dbus-run-session") is None, reason="only in the container")


class Venus:
    def __init__(self, root: Path) -> None:
        self.root = root
        for directory in ("data/apps/venus-grid-meter", "data/conf", "data/dbus-homeassistant", "service", "commands"):
            (root / directory).mkdir(parents=True)
        shutil.copytree(REPO / "venus", root / "data/apps/venus-grid-meter/venus")
        self.configuration = root / "data/conf/venus-grid-meter.ini"
        self.configuration.touch()
        self.rc_local = root / "data/rc.local"
        self.rc_local.write_text(f"#!/bin/bash\n{OLD_LINE}\n\n{UNRELATED_LINE}\n")
        self.old_service = root / "service/dbus-homeassistant"
        self.new_service = root / "service/venus-grid-meter"
        installer = f"ln -s {root}/data/dbus-homeassistant {self.old_service}\n"
        (root / "data/dbus-homeassistant/install.sh").write_text(installer)
        self.old_service.symlink_to(root / "data/dbus-homeassistant")
        for command in ("svc", "pkill", "sleep"):
            self.fake_command(command, f'echo "{command} $*" >> {root}/calls')
        self.report_sources("utility_meter", 1)

    def fake_command(self, name: str, script: str) -> None:
        file = self.root / "commands" / name
        file.write_text(f"#!/bin/sh\n{script}\n")
        file.chmod(0o755)

    def report_sources(self, source: str, shelly_online: int) -> None:
        self.fake_command(
            "dbus", f"case $3 in /Source) echo \"value = '{source}'\";; *) echo 'value = {shelly_online}';; esac"
        )

    def run(self, script: str) -> int:
        environment = os.environ | {
            "ROOT": str(self.root),
            "PATH": f"{self.root}/commands:{os.environ['PATH']}",
            "SECONDS_UNTIL_REVERSAL": "2",
        }
        command = ["/bin/sh", str(self.root / "data/apps/venus-grid-meter/venus" / script)]
        return subprocess.run(command, env=environment, check=False).returncode  # noqa: S603

    def start_lines(self) -> list[str]:
        return [line for line in self.rc_local.read_text().splitlines() if line and not line.startswith("#!")]


@pytest.fixture
def venus(tmp_path: Path) -> Venus:
    return Venus(tmp_path)


def new_driver_is_active(venus: Venus) -> bool:
    [first, second] = venus.start_lines()
    return (
        venus.new_service.is_symlink()
        and not venus.old_service.is_symlink()
        and first == UNRELATED_LINE
        and "venus-grid-meter/venus/enable.sh" in second
    )


def old_driver_is_active(venus: Venus) -> bool:
    return (
        venus.old_service.is_symlink()
        and not venus.new_service.is_symlink()
        and venus.start_lines() == [UNRELATED_LINE, OLD_LINE]
    )


def test_there_and_back(venus: Venus) -> None:
    assert venus.run("switch_over.sh") == 0
    assert new_driver_is_active(venus)
    assert f"pkill -f {venus.root}/data/dbus-homeassistant/dbus-mqtt.py" in (venus.root / "calls").read_text()
    assert os.access(venus.new_service / "run", os.X_OK)
    assert os.access(venus.rc_local, os.X_OK)
    assert venus.rc_local.read_text().startswith("#!/bin/bash\n")

    assert venus.run("disable.sh") == 0
    assert old_driver_is_active(venus)


def test_enabling_repeatedly_changes_nothing(venus: Venus) -> None:
    venus.run("enable.sh")
    before = venus.rc_local.read_text()
    assert venus.run("enable.sh") == 0
    assert new_driver_is_active(venus)
    assert venus.rc_local.read_text() == before


def test_stays_when_the_shelly_already_sets_the_pace(venus: Venus) -> None:
    venus.report_sources("combined", 1)
    assert venus.run("switch_over.sh") == 0
    assert new_driver_is_active(venus)


@pytest.mark.parametrize(("source", "shelly_online"), [("shelly", 1), ("utility_meter", 0)])
def test_reverses_by_itself_if_a_source_is_missing(venus: Venus, source: str, shelly_online: int) -> None:
    venus.report_sources(source, shelly_online)
    assert venus.run("switch_over.sh") == 1
    assert old_driver_is_active(venus)


def test_old_driver_stays_without_a_configuration(venus: Venus) -> None:
    venus.configuration.unlink()
    before = venus.rc_local.read_text()
    assert venus.run("switch_over.sh") == 1
    assert venus.old_service.is_symlink()
    assert venus.rc_local.read_text() == before
