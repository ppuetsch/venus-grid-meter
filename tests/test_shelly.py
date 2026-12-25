import contextlib
import json

import pytest
from bausteine import shelly_status
from hypothesis import given
from hypothesis import strategies as st

from venus_grid_meter.messwerte import Phase, UnbrauchbareNachricht
from venus_grid_meter.shelly import phasen_lesen


def test_strom_bekommt_das_vorzeichen_der_leistung() -> None:
    assert phasen_lesen(shelly_status(-94.87, 1.83, 72.89)) == (
        Phase(-94.87, -1.5, 225.0),
        Phase(1.83, 1.5, 226.0),
        Phase(72.89, 1.5, 227.0),
    )


@pytest.mark.parametrize("leistungen", [(1.0, 2.0), (1.0, 2.0, 3.0, 4.0), ()])
def test_ohne_genau_drei_phasen_unbrauchbar(leistungen: tuple[float, ...]) -> None:
    status = shelly_status(*leistungen)
    with pytest.raises(UnbrauchbareNachricht, match="drei Phasen"):
        phasen_lesen(status)


def test_vom_shelly_fuer_ungueltig_erklaerte_phase_ist_unbrauchbar() -> None:
    status = shelly_status(1, 2, 3, gueltig=False)
    with pytest.raises(UnbrauchbareNachricht, match="ungültig"):
        phasen_lesen(status)


@pytest.mark.parametrize(("feld", "groesster"), [("power", 50_000), ("current", 200), ("voltage", 500)])
def test_unmoegliche_werte(feld: str, groesster: float) -> None:
    assert phasen_lesen(_status_mit(feld, groesster))
    for unmoeglicher in (groesster + 1, None, "5"):
        status = _status_mit(feld, unmoeglicher)
        with pytest.raises(UnbrauchbareNachricht):
            phasen_lesen(status)


def _status_mit(feld: str, wert: object) -> bytes:
    status = json.loads(shelly_status(1, 2, 3))
    status["emeters"][1][feld] = wert
    return json.dumps(status).encode()


@given(st.binary())
def test_beliebige_bytes_loesen_nie_einen_anderen_fehler_aus(nutzlast: bytes) -> None:
    with contextlib.suppress(UnbrauchbareNachricht):
        phasen_lesen(nutzlast)
