# Design: what the driver decides and why

As of 2026-12-25. The "Basis" column says where each number comes from:

- **measured**: determined on the installation
- **source code**: looked up in the code of Tasmota or Victron
- **chosen**: a sensible starting value without a measurement of its own

How the modules work together is described in [src/venus_grid_meter](../src/venus_grid_meter/README.md).

## The fault of the replaced driver

Tasmota sends two kinds of messages on the same topic:

| Message | Content | When | Proves |
|---|---|---|---|
| Live message | only `Power_curr` | right after each telegram read, about every second | the IR head sees the meter |
| Telemetry message | all values | every 10 s | only that Tasmota is running |

The telemetry message contains the **last** value, even if the IR head has not seen anything for hours. The validity
check is commented out in Tasmota (source code, `xsns_53_sml.ino`, version 13.4.0). The replaced driver did not tell the
two apart and had no maximum age either. If the last value was an import, ESS kept pushing the battery further into
discharging; if it was an export, into charging.

Here, power comes only from live messages. Energy totals come only from telemetry messages, and only while live messages
arrive, because after a restart Tasmota reports 0 kWh until it has read the first value. Messages retained by the broker
never count, since their age is unknown.

## Second route to the IR head

If no live message arrives over MQTT for 2.5 s, the driver asks Tasmota directly every second through its web API
(`Status 8`). What matters is whether values arrive, not whether the broker is connected: a running broker is no use if
Tasmota cannot reach it. While MQTT delivers, Tasmota is not asked.

The web API also always names the last value, fresh or not. A value therefore counts only if the power or an energy
total has **changed since the previous poll**. After a pause or a fault there is nothing to compare with, so the second
poll is the first that can count.

This is sufficient (measured): of 577,000 values, 0.3 % stayed the same for three seconds or longer and 0.03 % for four
seconds or longer, six at most. In these cases the Shelly briefly steps in. If it is missing too, the meter leaves the
bus for a moment in the rarest case. The measurement only covers values above 40 W. At lower power, the value never
stayed the same for more than 2 s in a one-minute sample.

## Which source counts

| Rule | Value | Basis |
|---|---|---|
| A reading counts as fresh | for 2.5 s | measured: live messages arrive every second, larger gaps are rare |
| The IR head leads again | after 10 s without a gap | chosen, so that a loose IR head does not keep switching |
| The meter leaves the bus | after 5 s without a new report | chosen, short Wi-Fi dropouts of 2 to 4 s have no effect |
| Polling the Shelly | every 0.2 s, waiting 2 s at most | measured: a new value once per second, usually answers within 0.05 s |
| An unchanged Shelly value is passed on again | after 1.5 s | chosen, longer than its measuring interval and shorter than 2.5 s |
| Largest power | 50 kW | chosen, more than a domestic connection with 3 x 63 A |

- **The utility meter sets the level** because it is calibrated and because billing is based on it.
- **The Shelly sets the pace** because it sees load changes earlier, see [Fast control loop](#fast-control-loop).
- **If the Shelly is missing**, the IR head takes over without waiting. A shaky source is better than none.
- **Every reading of the source that sets the pace is reported exactly once.** Readings of the other one are only
  remembered. Otherwise the Venus control loop would receive the same value several times.
- **The Shelly is accurate enough:** over ten hours its hourly averages were 3 to 7 W below the utility meter (measured
  on 2026-12-25). During fast load changes the difference is briefly several hundred watts, because the two do not
  measure at the same moment.

## Fast control loop

**The problem.** After a load step, ESS took about ten seconds to balance the grid again. Over 30 days this caused on
average 0.22 kWh of import and 0.22 kWh of export per day that nobody wanted (measured, swings above 150 W
and up to 60 s).

**The cause.** `hub4control`, the closed-source control loop of Venus, has two speeds (determined from the program
shipped with Venus OS v3.86, and confirmed by measuring the interval between setpoints):

| Loop | New setpoint | Condition |
|---|---|---|
| normal | every 2.5 s, halfway to the target | default |
| fast | with every new value of the MultiPlus, at most every 0.6 s, here about every 1.5 s | `/RefreshTime` of the grid meter below 250 ms, VE.Bus interface at 115200 baud, `/Debug/FastLoop` = 1 |

A meter without `/RefreshTime` counts as 2000 ms. Reporting 1000 ms, which would be true here, changes nothing.

**What was tried** with the 2 kW heating element of a dishwasher, always measured at the utility meter:

| Variant | Steps | Unwanted energy per step (median) | Overshoot |
|---|---|---|---|
| normal loop, utility meter | 94 | 3.9 Wh | mostly below 250 W |
| fast loop, utility meter | 6 | 3.7 Wh | 510 to 1150 W |
| **fast loop, Shelly corrected by the utility meter** | 6 | **2.1 Wh** | 0 to 630 W |

The utility meter reports a load change about 0.9 s later than the Shelly (measured). With such late values the fast
loop overshoots. The Shelly measures only once per second as well, but early enough.

**How the two are combined.** The driver reports each Shelly measurement minus the *deviation*, the median of the last
60 differences between Shelly and utility meter. In the trial the reported mean stayed within 3 W of the utility meter.

| Rule | Value | Basis |
|---|---|---|
| Readings are compared | with a Shelly reading at least 0.7 s older | measured: the utility meter lags by about 0.9 s |
| The Shelly may set the pace | after 20 comparisons | chosen |
| It loses the lead when frozen | value unchanged for 2.5 s | chosen, a real measurement changes every second |
| It is distrusted for 10 min | after 5 contradictions of more than 300 W in a row | chosen, checked against 13 recorded days |
| `/RefreshTime` | 200 ms while both lead, otherwise 1000 ms | below the limit of 250 ms |

- **Distrust is needed:** on one of the 13 days a quickly pulsing load made the Shelly differ by about 500 W for ten
  seconds and longer. It measures once per second and can always catch the same phase of such a load. On the other days
  distrust occurred at most once.
- **The 200 ms are not true:** new values come once per second. The path is the only way to select the fast loop. An
  update of Venus OS can change its meaning, so repeat the comparison after an update.
- **Without the Shelly** the normal loop is used, because the fast one overshoots with the utility meter alone.

### When a faster utility meter arrives

If the new meter delivers several values per second without the lag, the Shelly is no longer needed for speed:

1. Measure how often new values arrive and how far they lag behind the Shelly.
2. If they arrive at least every 250 ms, let the utility meter lead alone: remove `Source.COMBINED` and
   `source_comparison`, and report the true interval in `/RefreshTime` (`dbus_values`).
3. If not, keep the combination and adjust `UTILITY_METER_LAG`.
4. Adjust `FRESH_FOR` in `reading_series` and the energy registers in the Tasmota script to the new meter.
5. Repeat the comparison with the same load steps.

## Phase values

The utility meter only delivers the sum. Power, current and voltage per phase come from the Shelly. All three phases
share the difference between the sums equally, so that together they always match the utility meter.

Without the Shelly the power is split into thirds, as before. Current and voltage are then missing. The replaced driver
always reported 230 V instead, an invented value.

## Energy totals

They come only from the utility meter. The Shelly has its own, but they do not match: it counts each phase separately,
while the utility meter nets the phases. While the Shelly leads, the totals stand still and then jump to the correct
value. After a restart without the IR head they are missing.

## Both sources fail

The driver takes the meter off the bus. Victron's own driver does the same (source code, `dbus-cgwacs`). For this, the
ESS settings must require a grid meter (`GridMeterRequired = 1`). Venus has the alarm "Grid meter not found #49" for
this case.

Reporting zero would be worse: ESS would take it for a balanced grid, and nobody would notice the failure.

## Crash

Unexpected errors end the whole process, and the Venus service supervisor restarts it. If the main thread hangs, the
kernel ends the process after 10 s (`signal.alarm`, chosen). In both cases the meter disappears from the bus instead of
staying there with frozen values.

## Which failures are tested

| Failure | Test |
|---|---|
| IR head moved, without power, sends garbage | `tests/integration`, `tests/test_grid_meter.py` |
| Broker stopped, missing at startup or unreachable for Tasmota | `tests/integration`, `tests/test_utility_meter.py` |
| Broker gone and IR head moved, broker and Shelly gone | `tests/integration`, `tests/test_tasmota_polling.py` |
| Shelly gone, hanging, sending garbage, missing at startup | `tests/integration`, `tests/test_shelly_polling.py` |
| Both sources gone and back again | `tests/integration` |
| Driver killed, D-Bus killed or paused, main thread hanging | `tests/integration` |
| Shelly frozen or contradicting the utility meter | `tests/integration`, `tests/test_source_comparison.py` |
| Any order of readings and gaps | `tests/test_grid_meter.py` with Hypothesis |
| Switching over, the way back and the automatic reversal | `tests/integration/test_switch_over.py` |

`tests/integration` uses the real driver, a real Mosquitto and its own D-Bus. IR head and Shelly are simulated. How
Venus itself reacts is not covered.

## Still open

- **Tasmota without a broker:** whether the failed connection attempts noticeably slow down reading the meter and the
  web API has not been checked on the real device. The Shelly covers any gaps.
- **How Venus reacts when the meter leaves:** that the alarm appears, and what the MultiPlus does then, has not been
  observed on the installation yet.
- **Real phase values:** the replaced driver reported three equal phases. In the first minutes after switching over, the
  setpoints of the three MultiPlus units stayed close together (391, 430 and 416 W) although the phases differed by
  about 200 W. This has not been observed at high power yet.
- **A lasting difference between the sources** is reported as `/Sources/Deviation` and corrected towards the utility
  meter. With only two sources there is no telling which one is wrong.
