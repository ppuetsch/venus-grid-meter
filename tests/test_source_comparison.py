import pytest

from venus_grid_meter.source_comparison import SourceComparison


def record_seconds(comparison: SourceComparison, first: int, last: int, shelly: float, utility_meter: float) -> None:
    """The Shelly value flickers by a tenth of a watt like a real one, the utility meter answers 0.9 s later."""
    for second in range(first, last + 1):
        comparison.record_shelly(second, shelly + second % 2 / 10)
        comparison.record_utility_meter(second + 0.9, utility_meter)


def test_shelly_may_lead_after_twenty_comparisons() -> None:
    comparison = SourceComparison()
    record_seconds(comparison, 1, 19, shelly=90, utility_meter=100)
    assert not comparison.shelly_may_lead(19.9)

    record_seconds(comparison, 20, 20, shelly=90, utility_meter=100)
    assert comparison.shelly_may_lead(20.9)


def test_deviation_ignores_the_outliers_of_a_load_change() -> None:
    comparison = SourceComparison()
    record_seconds(comparison, 1, 20, shelly=90, utility_meter=100)
    record_seconds(comparison, 21, 22, shelly=2090, utility_meter=100)
    assert comparison.deviation() == pytest.approx(-10, abs=0.11)


def test_deviation_follows_within_a_minute() -> None:
    comparison = SourceComparison()
    record_seconds(comparison, 1, 100, shelly=90, utility_meter=100)
    record_seconds(comparison, 101, 129, shelly=90, utility_meter=50)
    assert comparison.deviation() == pytest.approx(-10, abs=0.11)
    record_seconds(comparison, 130, 131, shelly=90, utility_meter=50)
    assert comparison.deviation() == pytest.approx(40, abs=0.11)


@pytest.mark.parametrize(("age", "is_compared"), [(0.6, False), (0.75, True), (2.5, True), (2.6, False)])
def test_compares_only_readings_of_about_the_same_moment(age: float, is_compared: bool) -> None:
    comparison = SourceComparison()
    comparison.record_shelly(10, 90)
    comparison.record_utility_meter(10 + age, 100)
    assert comparison.deviation() == (-10 if is_compared else None)


def test_compares_with_the_latest_suitable_reading() -> None:
    comparison = SourceComparison()
    for second, power in ((1, 10), (2, 20), (3, 30)):
        comparison.record_shelly(second, power)
    comparison.record_utility_meter(3.2, 0)
    assert comparison.deviation() == 20


def test_nothing_to_compare_without_the_shelly() -> None:
    comparison = SourceComparison()
    comparison.record_utility_meter(1, 100)
    assert comparison.deviation() is None
    assert not comparison.shelly_may_lead(1)


def test_frozen_shelly_may_not_lead() -> None:
    comparison = SourceComparison()
    record_seconds(comparison, 1, 30, shelly=90, utility_meter=100)
    for second in range(31, 33):
        comparison.record_shelly(second, 90)
    assert comparison.shelly_may_lead(32.5)
    assert not comparison.shelly_may_lead(32.6)


def test_contradicting_shelly_is_distrusted_for_ten_minutes() -> None:
    comparison = SourceComparison()
    record_seconds(comparison, 1, 30, shelly=0, utility_meter=0)
    record_seconds(comparison, 31, 34, shelly=1000, utility_meter=0)
    assert comparison.shelly_may_lead(34.9)

    record_seconds(comparison, 35, 35, shelly=1000, utility_meter=0)
    assert not comparison.shelly_may_lead(35.9)
    assert comparison.deviation() == pytest.approx(1000, abs=0.11)

    record_seconds(comparison, 36, 635, shelly=0, utility_meter=0)
    assert not comparison.shelly_may_lead(635.8)
    record_seconds(comparison, 636, 640, shelly=0, utility_meter=0)
    assert comparison.shelly_may_lead(640)


def test_single_contradictions_do_not_add_up() -> None:
    comparison = SourceComparison()
    record_seconds(comparison, 1, 30, shelly=0, utility_meter=0)
    for first in range(31, 81, 5):
        record_seconds(comparison, first, first + 3, shelly=1000, utility_meter=0)
        record_seconds(comparison, first + 4, first + 4, shelly=0, utility_meter=0)
        assert comparison.shelly_may_lead(first + 4.9)


@pytest.mark.parametrize(("difference", "is_trusted"), [(300, True), (301, False), (-300, True), (-301, False)])
def test_smaller_differences_are_no_contradiction(difference: float, is_trusted: bool) -> None:
    comparison = SourceComparison()
    for second in range(30):
        comparison.record_shelly(second, second)
        comparison.record_utility_meter(second + 0.9, second)
    for second in range(30, 35):
        comparison.record_shelly(second, second + difference)
        comparison.record_utility_meter(second + 0.9, second)
    record_seconds(comparison, 35, 60, shelly=0, utility_meter=0)
    assert comparison.shelly_may_lead(60.9) is is_trusted
