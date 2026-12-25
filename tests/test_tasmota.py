import contextlib

import pytest
from hypothesis import given
from hypothesis import strategies as st
from sample_messages import live_message, tasmota_status, telemetry_message

from venus_grid_meter.readings import EnergyTotals, UnusableMessageError
from venus_grid_meter.tasmota import UtilityMeterMessage, parse_mqtt_message, parse_web_status


def test_live_message_is_a_fresh_power_reading() -> None:
    assert parse_mqtt_message(live_message(-12)) == UtilityMeterMessage(power=-12, totals=None)


def test_telemetry_message_does_not_prove_a_fresh_power_reading() -> None:
    """The fault that fully charged or drained the battery when the IR head had moved."""
    message = parse_mqtt_message(telemetry_message(3000))
    assert message.power is None
    assert message.totals is not None
    assert message.totals.imported == pytest.approx(1234.5678)
    assert message.totals.exported == pytest.approx(7654.3219)


@pytest.mark.parametrize("power", [50_000, -50_000, 0])
def test_power_limits_are_allowed(power: float) -> None:
    assert parse_mqtt_message(live_message(power)).power == power


@pytest.mark.parametrize("total", [0, 1e9])
def test_energy_total_limits_are_allowed(total: float) -> None:
    assert parse_mqtt_message(telemetry_message(0, total, total)).totals == EnergyTotals(total / 1000, total / 1000)


@pytest.mark.parametrize(
    "payload",
    [
        b"",
        b"Offline",
        b"\xff\xfe",
        b"[]",
        b"{}",
        b'{"SML": 5}',
        b'{"SML": {}}',
        b'{"SML": {"Total_in": 5}}',
        b'{"SML": {"Power_curr": "12"}}',
        b'{"SML": {"Power_curr": null}}',
        b'{"SML": {"Power_curr": true}}',
        b'{"SML": {"Power_curr": NaN}}',
        b'{"SML": {"Power_curr": Infinity}}',
        b'{"SML": {"Power_curr": 50001}}',
        b'{"SML": {"Power_curr": -50001}}',
        b'{"SML": {"Power_curr": 1' + b"0" * 400 + b"}}",
        b'{"SML": {"Total_in": -1, "Total_out": 5}}',
        b'{"SML": {"Total_in": 5, "Total_out": 1000000001}}',
        b"[" * 100_000,
    ],
)
def test_unusable_messages_are_rejected(payload: bytes) -> None:
    with pytest.raises(UnusableMessageError):
        parse_mqtt_message(payload)


@given(st.binary())
def test_arbitrary_bytes_never_cause_any_other_error(payload: bytes) -> None:
    with contextlib.suppress(UnusableMessageError):
        parse_mqtt_message(payload)


def test_web_api_delivers_power_and_energy_totals() -> None:
    assert parse_web_status(tasmota_status(-7, 1000, 2000)) == UtilityMeterMessage(-7, EnergyTotals(1, 2))


@pytest.mark.parametrize(
    "response", [b"", b'{"WARNING": "Need user=<username>"}', b'{"StatusSNS": {}}', telemetry_message(5)]
)
def test_web_api_without_readings_is_unusable(response: bytes) -> None:
    with pytest.raises(UnusableMessageError):
        parse_web_status(response)
