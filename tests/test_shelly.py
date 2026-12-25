import contextlib
import json

import pytest
from hypothesis import given
from hypothesis import strategies as st
from sample_messages import shelly_status

from venus_grid_meter.readings import Phase, UnusableMessageError
from venus_grid_meter.shelly import parse_phases


def test_current_takes_the_sign_of_the_power() -> None:
    assert parse_phases(shelly_status(-94.87, 1.83, 72.89)) == (
        Phase(-94.87, -1.5, 225.0),
        Phase(1.83, 1.5, 226.0),
        Phase(72.89, 1.5, 227.0),
    )


@pytest.mark.parametrize("powers", [(1.0, 2.0), (1.0, 2.0, 3.0, 4.0), ()])
def test_unusable_without_exactly_three_phases(powers: tuple[float, ...]) -> None:
    status = shelly_status(*powers)
    with pytest.raises(UnusableMessageError, match="three phases"):
        parse_phases(status)


def test_phase_reported_as_invalid_by_the_shelly_is_unusable() -> None:
    status = shelly_status(1, 2, 3, valid=False)
    with pytest.raises(UnusableMessageError, match="invalid"):
        parse_phases(status)


@pytest.mark.parametrize(("field", "largest"), [("power", 50_000), ("current", 200), ("voltage", 500)])
def test_impossible_values(field: str, largest: float) -> None:
    assert parse_phases(_status_with(field, largest))
    for impossible in (largest + 1, None, "5"):
        status = _status_with(field, impossible)
        with pytest.raises(UnusableMessageError):
            parse_phases(status)


def _status_with(field: str, value: object) -> bytes:
    status = json.loads(shelly_status(1, 2, 3))
    status["emeters"][1][field] = value
    return json.dumps(status).encode()


@given(st.binary())
def test_arbitrary_bytes_never_cause_any_other_error(payload: bytes) -> None:
    with contextlib.suppress(UnusableMessageError):
        parse_phases(payload)
