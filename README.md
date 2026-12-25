# venus-grid-meter

[![CI](https://github.com/ppuetsch/venus-grid-meter/actions/workflows/ci.yml/badge.svg)](https://github.com/ppuetsch/venus-grid-meter/actions/workflows/ci.yml)
[![CodeQL](https://github.com/ppuetsch/venus-grid-meter/actions/workflows/codeql.yml/badge.svg)](https://github.com/ppuetsch/venus-grid-meter/actions/workflows/codeql.yml)

Grid meter driver for Victron Venus OS that keeps working when one of its sources fails.

**Status:** in use on one GX device since 2026-12-25. Failures have been tested with a real broker and D-Bus, but not
yet provoked on that device.

| Source | Path | Role |
|---|---|---|
| Utility meter, read by a Tasmota IR head | MQTT, or Tasmota's web API when MQTT is silent | sets the level: calibrated total power and energy counters |
| Shelly 3EM (Gen1) | HTTP, polled directly | sees load changes about 0.9 s earlier and therefore sets the pace, adds the phase values, takes over when the head goes quiet |

| Failure | What Venus sees |
|---|---|
| IR head moved or Tasmota down | Shelly values after at most about 4 seconds |
| MQTT broker down | Shelly values for about 10 seconds, then the utility meter again through Tasmota's web API |
| Shelly down | total from the utility meter, split evenly, no phase voltages or currents, slower regulation |
| Shelly frozen or contradicting the utility meter | the utility meter alone, after a few seconds |
| Both down | the meter leaves the D-Bus after about 5 seconds, so ESS stops regulating on an old value |
| Source back | used again without a restart |

**The trap this driver avoids:** Tasmota repeats the last meter value in its periodic telemetry message even when the IR
head no longer sees the meter. A driver that trusts this message keeps reporting, say, 3 kW import, and ESS discharges
the battery against it. Here only the messages Tasmota sends for each freshly decoded value count. The web API
repeats old values too, so a value read there counts only if it differs from the previous one.

**Faster regulation:** with both sources, ESS follows a load change about twice as fast as with the utility meter alone.
A 2 kW step then causes 2.1 Wh of unwanted import or export instead of 3.9 Wh (measured, see
[docs/design.md](docs/design.md#fast-control-loop)).

It is written for one specific installation. [src/venus_grid_meter](src/venus_grid_meter/README.md) shows how the
modules work together, [docs/design.md](docs/design.md) gives the reasons behind each rule.

## Requirements

- Venus OS 3.8x with root access. Tried on v3.86 (Python 3.12, paho-mqtt 2.0.0).
- A Tasmota SML script that publishes the power immediately (precision + 16) and the counters only periodically:

  ```text
  1,77070100010800ff@1,Total consumption,Wh,Total_in,4
  1,77070100020800ff@1,Total Feed,Wh,Total_out,4
  1,77070100100700ff@1,Power,W,Power_curr,16
  ```

## Installation

The scripts replace a driver installed in `/data/dbus-homeassistant` and can bring it back.

```sh
ssh root@venus mkdir -p /data/apps/venus-grid-meter
tar cf - src venus | ssh root@venus tar xf - -C /data/apps/venus-grid-meter
# Copy configuration.example.ini to /data/conf/venus-grid-meter.ini, fill it in, chmod 600.
ssh root@venus sh /data/apps/venus-grid-meter/venus/switch_over.sh  # switches back by itself if a source is missing
ssh root@venus sh /data/apps/venus-grid-meter/venus/disable.sh      # the way back
```

Log: `/var/log/venus-grid-meter/current`. State on the D-Bus: `/Source` (`combined`, `utility_meter` or `shelly`),
`/Sources/UtilityMeter/Online`, `/Sources/Shelly/Online`, `/Sources/Deviation`, `/RefreshTime`.

To try it without touching the system, `tools/shadow_run.py` runs both sources and prints what the driver would
report.

## Development

```sh
uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run vulture && uv run pytest --cov
```

The tests in `tests/integration` start the real driver with a real Mosquitto and a private D-Bus, then move the IR head,
stop the broker, hang the Shelly and kill processes:

```sh
docker build -t venus-grid-meter-test tests/integration
docker run --rm -v "$PWD:/repo:ro" venus-grid-meter-test
```

GitHub Actions also runs mutation tests, CodeQL, Semgrep, Trivy, gitleaks, ShellCheck, actionlint, zizmor, OpenSSF
Scorecard and SonarQube Cloud.

License: [AGPL-3.0](LICENSE)
