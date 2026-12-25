import pytest
from hypothesis import given
from hypothesis import strategies as st
from sample_messages import phases

from venus_grid_meter.grid_meter import GridMeter, GridState, Source
from venus_grid_meter.readings import EnergyTotals, Phase
from venus_grid_meter.tasmota import UtilityMeterMessage

TOTALS = EnergyTotals(imported=1000, exported=2000)


def live(power: float) -> UtilityMeterMessage:
    return UtilityMeterMessage(power=power, totals=None)


def published(state: GridState | None) -> GridState:
    assert state is not None
    return state


def meter_led_by_utility_meter() -> GridMeter:
    """Last reading of both sources at second 0."""
    meter = GridMeter()
    meter.receive_utility_meter(0, live(100))
    meter.receive_shelly(0, phases(10, 20, 30))
    return meter


def test_utility_meter_alone_splits_the_power_evenly() -> None:
    state = published(GridMeter().receive_utility_meter(0, live(300)))

    assert state.source is Source.UTILITY_METER
    assert state.power == 300
    assert state.phases == (Phase(100), Phase(100), Phase(100))
    assert (state.utility_meter_online, state.shelly_online, state.deviation) == (True, False, None)


def test_shelly_provides_the_phases_and_the_utility_meter_the_sum() -> None:
    state = published(meter_led_by_utility_meter().receive_utility_meter(1, live(90)))

    assert state.power == 90
    assert state.phases == phases(20, 30, 40)
    assert state.shelly_online


def test_shelly_publishes_nothing_while_the_utility_meter_leads() -> None:
    meter = meter_led_by_utility_meter()
    assert meter.receive_shelly(2.5, phases(1, 2, 3)) is None


def test_shelly_takes_over_as_soon_as_the_utility_meter_is_stale() -> None:
    state = published(meter_led_by_utility_meter().receive_shelly(2.6, phases(1, 2, 3)))

    assert state.source is Source.SHELLY
    assert state.power == 6
    assert state.phases == phases(1, 2, 3)
    assert (state.utility_meter_online, state.shelly_online, state.deviation) == (False, True, None)


def test_telemetry_messages_do_not_keep_a_moved_ir_head_alive() -> None:
    meter = meter_led_by_utility_meter()
    for second in range(1, 5):
        assert meter.receive_utility_meter(second, UtilityMeterMessage(power=None, totals=TOTALS)) is None

    assert published(meter.receive_shelly(4, phases(1, 2, 3))).source is Source.SHELLY


def test_utility_meter_leads_on_after_a_short_gap_without_a_change() -> None:
    meter = meter_led_by_utility_meter()
    assert published(meter.receive_utility_meter(4, live(5))).source is Source.UTILITY_METER


def test_utility_meter_leads_again_only_after_ten_seconds_without_a_gap() -> None:
    meter = GridMeter()
    meter.receive_shelly(100, phases(1, 2, 3))
    for second in range(100, 110):
        assert meter.receive_utility_meter(second, live(7)) is None
        assert published(meter.receive_shelly(second, phases(1, 2, 3))).source is Source.SHELLY

    assert published(meter.receive_utility_meter(110, live(7))).source is Source.UTILITY_METER


def test_a_gap_restarts_the_ten_seconds() -> None:
    meter = GridMeter()
    for second in (0, 2, 4, 6, 9, 11):  # The IR head is missing for too long between 6 and 9.
        meter.receive_shelly(second, phases(1, 2, 3))
        assert meter.receive_utility_meter(second, live(7)) is None


def test_utility_meter_takes_over_at_once_without_the_shelly() -> None:
    meter = GridMeter()
    meter.receive_shelly(0, phases(1, 2, 3))
    assert meter.receive_utility_meter(2, live(7)) is None
    assert published(meter.receive_utility_meter(3, live(7))).source is Source.UTILITY_METER


def test_energy_totals_are_kept_when_the_shelly_takes_over() -> None:
    meter = meter_led_by_utility_meter()
    meter.receive_utility_meter(1, UtilityMeterMessage(power=None, totals=TOTALS))

    assert published(meter.receive_shelly(60, phases(1, 2, 3))).totals == TOTALS


def test_energy_totals_do_not_count_without_sight_of_the_meter() -> None:
    """Right after startup Tasmota reports zero."""
    meter = GridMeter()
    meter.receive_utility_meter(0, UtilityMeterMessage(power=None, totals=EnergyTotals(0, 0)))
    assert published(meter.receive_utility_meter(1, live(5))).totals is None


def test_power_and_energy_totals_in_one_message() -> None:
    """That is how the web API delivers them."""
    state = published(GridMeter().receive_utility_meter(0, UtilityMeterMessage(power=5, totals=TOTALS)))
    assert (state.power, state.totals) == (5, TOTALS)


def test_silent_only_after_five_seconds_without_any_source() -> None:
    meter = meter_led_by_utility_meter()
    assert not meter.is_silent(5)
    assert meter.is_silent(5.1)

    meter.receive_shelly(6, phases(1, 2, 3))
    assert not meter.is_silent(6)


def test_silent_before_the_first_reading() -> None:
    assert GridMeter().is_silent(0)


def test_deviation_only_while_the_shelly_delivers() -> None:
    meter = meter_led_by_utility_meter()
    assert published(meter.receive_utility_meter(1, live(0))).deviation == 60
    assert published(meter.receive_utility_meter(3, live(0))).deviation is None
    meter.receive_shelly(4, phases(1, 1, 1))
    assert published(meter.receive_utility_meter(4, live(0))).deviation == 60


def test_no_deviation_without_the_utility_meter() -> None:
    meter = meter_led_by_utility_meter()
    assert published(meter.receive_utility_meter(1, live(0))).deviation == 60
    assert published(meter.receive_shelly(4, phases(1, 2, 3))).deviation is None


def meter_led_by_both() -> GridMeter:
    """The Shelly is 40 W below the utility meter. Last readings at second 30, the IR head 0.1 s earlier."""
    meter = GridMeter()
    for second in range(31):
        meter.receive_utility_meter(second - 0.1, live(100))
        meter.receive_shelly(second, phases(10 + second % 2 / 10, 20, 30))
    return meter


def test_shelly_sets_the_pace_and_the_utility_meter_the_level() -> None:
    meter = meter_led_by_both()
    state = published(meter.receive_shelly(31, phases(2010, 20, 30)))

    assert state.source is Source.COMBINED
    assert state.power == pytest.approx(2100, abs=0.2)
    assert sum(phase.power for phase in state.phases) == pytest.approx(state.power)
    assert state.phases[0].power - state.phases[1].power == pytest.approx(1990)
    assert (state.utility_meter_online, state.shelly_online) == (True, True)
    assert state.deviation == pytest.approx(-40, abs=0.2)


def test_utility_meter_publishes_nothing_while_the_shelly_sets_the_pace() -> None:
    assert meter_led_by_both().receive_utility_meter(30.9, live(100)) is None


def test_utility_meter_leads_as_soon_as_the_shelly_goes_quiet() -> None:
    meter = meter_led_by_both()
    assert meter.receive_utility_meter(32.4, live(100)) is None
    state = published(meter.receive_utility_meter(32.6, live(100)))
    assert (state.source, state.power, state.shelly_online) == (Source.UTILITY_METER, 100, False)


def test_frozen_shelly_only_adds_the_phases() -> None:
    meter = meter_led_by_both()
    for second in (31, 32):
        meter.receive_utility_meter(second - 0.1, live(100))
        assert published(meter.receive_shelly(second, phases(10, 20, 30))).source is Source.COMBINED
    assert meter.receive_utility_meter(32.4, live(500)) is None
    assert published(meter.receive_utility_meter(32.6, live(500))).source is Source.UTILITY_METER
    assert meter.receive_shelly(33, phases(10, 20, 30)) is None


def test_shelly_leads_alone_and_uncorrected_without_the_utility_meter() -> None:
    meter = meter_led_by_both()
    state = published(meter.receive_shelly(33, phases(1, 2, 3)))
    assert (state.source, state.power, state.deviation) == (Source.SHELLY, 6, None)


def test_both_lead_on_after_a_short_gap_of_the_utility_meter() -> None:
    meter = meter_led_by_both()
    assert meter.receive_utility_meter(32.5, live(100)) is None
    assert published(meter.receive_shelly(33, phases(1, 2, 3))).source is Source.COMBINED


type Event = tuple[float, bool, float]
EVENTS = st.lists(st.tuples(st.floats(0, 6), st.booleans(), st.floats(-50_000, 50_000)), max_size=60)


@given(EVENTS)
def test_exactly_the_reading_just_received_is_published(events: list[Event]) -> None:
    """However the sources fail: never an old value, and the phases always add up to the sum."""
    meter = GridMeter()
    now = 0.0
    for pause, from_utility_meter, power in events:
        now += pause
        state = (
            meter.receive_utility_meter(now, live(power))
            if from_utility_meter
            else meter.receive_shelly(now, phases(power, 0, 0))
        )
        if state is not None:
            correction = state.deviation if state.source is Source.COMBINED else 0
            assert correction is not None
            assert state.power == power - correction
            assert (state.source is Source.UTILITY_METER) is from_utility_meter
            assert sum(phase.power for phase in state.phases) == pytest.approx(power, abs=1e-6)
            assert not meter.is_silent(now)


@given(EVENTS)
def test_never_silent_while_one_source_delivers_every_second(events: list[Event]) -> None:
    meter = GridMeter()
    for second, (_, utility_meter_fails, power) in enumerate(events):
        if not utility_meter_fails:
            meter.receive_utility_meter(second, live(power))
        meter.receive_shelly(second, phases(power, 0, 0))
        assert not meter.is_silent(second + 1)
