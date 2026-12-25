import pytest
from sample_messages import phases

from venus_grid_meter.dbus_values import dbus_values
from venus_grid_meter.grid_meter import GridState, Source
from venus_grid_meter.readings import EnergyTotals, Phase


def test_complete_state() -> None:
    state = GridState(
        source=Source.UTILITY_METER,
        power=60.04,
        phases=phases(10.04, 20, 30),
        totals=EnergyTotals(imported=1234.56784, exported=7654.32194),
        utility_meter_online=True,
        shelly_online=True,
        deviation=-10.4,
    )
    assert dbus_values(state) == {
        "/Ac/Power": 60.0,
        "/Ac/Energy/Forward": 1234.5678,
        "/Ac/Energy/Reverse": 7654.3219,
        "/RefreshTime": 1000,
        "/Source": "utility_meter",
        "/Sources/UtilityMeter/Online": 1,
        "/Sources/Shelly/Online": 1,
        "/Sources/Deviation": -10,
        "/Ac/L1/Power": 10.0,
        "/Ac/L1/Current": 1.0,
        "/Ac/L1/Voltage": 225.0,
        "/Ac/L2/Power": 20,
        "/Ac/L2/Current": 2.0,
        "/Ac/L2/Voltage": 226.0,
        "/Ac/L3/Power": 30,
        "/Ac/L3/Current": 3.0,
        "/Ac/L3/Voltage": 227.0,
    }


def test_unknown_values_are_missing_instead_of_invented() -> None:
    phase = Phase(1.26)
    values = dbus_values(GridState(Source.SHELLY, 3.78, (phase, phase, phase), None, False, False, None))

    assert values["/Source"] == "shelly"
    assert values["/Sources/UtilityMeter/Online"] == values["/Sources/Shelly/Online"] == 0
    assert values["/Ac/L2/Power"] == 1.3
    unknown = {path for path, value in values.items() if value is None}
    assert unknown == {"/Ac/Energy/Forward", "/Ac/Energy/Reverse", "/Sources/Deviation"} | {
        f"/Ac/L{number}/{quantity}" for number in (1, 2, 3) for quantity in ("Current", "Voltage")
    }


def test_decimal_places() -> None:
    phase = Phase(1.26, 1.236, 225.26)
    values = dbus_values(GridState(Source.UTILITY_METER, 3.78, (phase, phase, phase), None, True, True, 1.6))
    assert values["/Ac/Power"] == 3.8
    assert values["/Ac/L3/Current"] == 1.24
    assert values["/Ac/L3/Voltage"] == 225.3
    assert values["/Sources/Deviation"] == 2


@pytest.mark.parametrize(
    ("source", "refresh_time"), [(Source.COMBINED, 200), (Source.UTILITY_METER, 1000), (Source.SHELLY, 1000)]
)
def test_fast_control_loop_only_with_both_sources(source: Source, refresh_time: int) -> None:
    """Venus overshoots by up to 1150 W when the fast loop works with the late readings of the utility meter."""
    values = dbus_values(GridState(source, 6, phases(1, 2, 3), None, True, True, None))
    assert values["/RefreshTime"] == refresh_time
