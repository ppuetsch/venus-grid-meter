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

The web API also always names the last value, fresh or not. A value therefore counts only if the power or an energy total
has **changed since the previous poll**. After a pause or a fault there is nothing to compare with, so the second poll is
the first that can count.

This is sufficient (measured): of 577,000 values, 0.3 % stayed the same for three seconds or longer and 0.03 % for four
seconds or longer, six at most. In these cases the Shelly briefly steps in. If it is missing too, the meter leaves the bus
for a moment in the rarest case. The measurement only covers values above 40 W. At lower power, the value never stayed
the same for more than 2 s in a one-minute sample.

## Which source counts

| Rule | Value | Basis |
|---|---|---|
| A reading counts as fresh | for 2.5 s | measured: live messages arrive every second, larger gaps are rare |
| The IR head leads again | after 10 s without a gap | chosen, so that a loose IR head does not keep switching |
| The meter leaves the bus | after 5 s without a new report | chosen, short Wi-Fi dropouts of 2 to 4 s have no effect |
| Polling the Shelly | every second, waiting 2 s at most | measured: it usually answers within 0.05 s, 0.3 s at most |
| Largest power | 50 kW | chosen, more than a domestic connection with 3 x 63 A |

- **The utility meter leads** because it is calibrated and because billing is based on it.
- **If the Shelly is missing**, the IR head takes over without waiting. A shaky source is better than none.
- **Every reading of the leading source is reported exactly once.** Readings of the other one are only remembered.
  Otherwise the Venus control loop would receive the same value several times.
- **The Shelly is accurate enough:** over ten hours its hourly averages were 3 to 7 W below the utility meter (measured on
  2026-12-25). During fast load changes the difference is briefly several hundred watts, because the two do not measure
  at the same moment.

## Phase values

The utility meter only delivers the sum. Power, current and voltage per phase come from the Shelly. All three phases share
the difference between the sums equally, so that together they always match the utility meter.

Without the Shelly the power is split into thirds, as before. Current and voltage are then missing. The replaced driver
always reported 230 V instead, an invented value.

## Energy totals

They come only from the utility meter. The Shelly has its own, but they do not match: it counts each phase separately,
while the utility meter nets the phases. While the Shelly leads, the totals stand still and then jump to the correct value.
After a restart without the IR head they are missing.

## Both sources fail

The driver takes the meter off the bus. Victron's own driver does the same (source code, `dbus-cgwacs`). For this, the ESS
settings must require a grid meter (`GridMeterRequired = 1`). Venus has the alarm "Grid meter not found #49" for this case.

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
| Any order of readings and gaps | `tests/test_grid_meter.py` with Hypothesis |
| Switching over, the way back and the automatic reversal | `tests/integration/test_switch_over.py` |

`tests/integration` uses the real driver, a real Mosquitto and its own D-Bus. IR head and Shelly are simulated. How Venus
itself reacts is not covered.

## Still open

- **Tasmota without a broker:** whether the failed connection attempts noticeably slow down reading the meter and the web
  API has not been checked on the real device. The Shelly covers any gaps.
- **How Venus reacts when the meter leaves:** that the alarm appears, and what the MultiPlus does then, has not been
  observed on the installation yet.
- **Real phase values:** the replaced driver reported three equal phases. In the first minutes after switching over, the
  setpoints of the three MultiPlus units stayed close together (391, 430 and 416 W) although the phases differed by about
  200 W. This has not been observed at high power yet.
- **A lasting difference between the sources** is reported as `/Sources/Deviation` but triggers nothing. With only two
  sources there is no telling which one is wrong.
