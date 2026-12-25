import logging

import pytest

from venus_grid_meter.stoerung import Stoerungsprotokoll


def test_nur_wechsel_werden_protokolliert(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO)
    protokoll = Stoerungsprotokoll("Shelly")

    protokoll.in_ordnung()
    assert caplog.messages == []

    protokoll.gestoert(TimeoutError("zu langsam"))
    protokoll.gestoert(TimeoutError("immer noch"))
    protokoll.in_ordnung()
    protokoll.in_ordnung()
    protokoll.gestoert(OSError("weg"))

    assert caplog.messages == [
        "Shelly gestört: TimeoutError: zu langsam",
        "Shelly liefert wieder",
        "Shelly gestört: OSError: weg",
    ]
