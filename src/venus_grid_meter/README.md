# How the driver works

Two independent sources deliver readings. `GridMeter` decides which one counts, and `GridMeterService` reports the
result to Venus OS. The reasons behind the rules are in [docs/design.md](../../docs/design.md).

## Overview

```mermaid
flowchart TB
    head["Tasmota IR head<br>on the utility meter"]
    broker["MQTT broker"]
    shelly3em["Shelly 3EM"]
    mqtt["mqtt_subscription<br>(own thread)"]
    web["tasmota_polling<br>(own thread)"]
    shellypoll["shelly_polling<br>(own thread)"]
    meter["grid_meter: GridMeter<br>(main thread)"]
    service["dbus_values, venus: GridMeterService<br>(main thread)"]
    ess["Venus OS / ESS"]

    head -->|publishes| broker --> mqtt
    head -.->|"HTTP, only while<br>MQTT is silent"| web
    shelly3em -->|"HTTP, five times<br>per second"| shellypoll
    mqtt -->|power, energy totals| meter
    web -.->|power, energy totals| meter
    shellypoll -->|"phase values,<br>once per measurement"| meter
    meter -->|GridState| service -->|D-Bus| ess

    classDef driver fill:#dbeafe,stroke:#1d4ed8,color:#1e293b
    class mqtt,web,shellypoll,meter,service driver
```

The blue boxes are this driver.

Each route runs in its own thread, so a hanging device delays nothing else. `__main__` starts the threads and hands
every reading over to the main thread together with the time it was received. Only the main thread decides and talks to
the D-Bus, so neither needs locks.

## Which source leads

```mermaid
stateDiagram-v2
    state "Off the bus" as off
    state "utility_meter: utility meter alone" as utility
    state "combined: Shelly sets the pace,<br>utility meter the level" as combined
    state "shelly: Shelly alone" as shelly

    [*] --> off
    off --> utility: IR head delivers first
    off --> shelly: Shelly delivers first
    utility --> shelly: IR head silent for 2.5 s,<br>Shelly delivers
    shelly --> utility: no gap for 10 s,<br>or Shelly silent
    utility --> combined: 20 comparisons,<br>no contradiction
    combined --> utility: Shelly silent, frozen<br>or contradicting
    combined --> shelly: IR head silent for 2.5 s
    utility --> off: nothing to report for 5 s
    shelly --> off: nothing to report for 5 s
```

The state names are the values of `/Source` on the D-Bus. `combined` is the normal case: every Shelly measurement is
reported at once, shifted by the typical difference to the utility meter. Only then the driver asks Venus for its fast
control loop (`/RefreshTime`). In `utility_meter`, the utility meter sets the total and the Shelly, if online, adds the
phase values. The IR head counts as delivering no matter whether its readings arrive over MQTT or through the web API.

## From boot to the running driver

```mermaid
flowchart TB
    boot["Venus OS boots"] --> rclocal["/data/rc.local"]
    rclocal --> enable["venus/enable.sh"]
    switch["venus/switch_over.sh<br>(once, by hand)"] --> enable
    enable -->|"stops the old driver,<br>creates /service/venus-grid-meter"| supervisor["Venus service supervisor"]
    supervisor -->|"starts, and restarts<br>after every exit"| run["venus/service/run"]
    run -->|"python3 -m venus_grid_meter<br>/data/conf/venus-grid-meter.ini"| entry["__main__.py: main()"]

    classDef driver fill:#dbeafe,stroke:#1d4ed8,color:#1e293b
    class entry driver
```

`main()` loads the configuration, creates the `Driver`, starts the sources and then runs the GLib main loop until the
process ends.

## Which file calls which

Solid arrows are calls, dotted arrows are readings on their way back to `__main__.py`.

```mermaid
flowchart TB
    entry["__main__.py"]
    configuration["configuration.py"]
    utility["utility_meter.py"]
    mqtt["mqtt_subscription.py"]
    web["tasmota_polling.py"]
    shellypoll["shelly_polling.py"]
    http["http_polling.py"]
    tasmota["tasmota.py"]
    shelly["shelly.py"]
    meter["grid_meter.py"]
    comparison["source_comparison.py"]
    values["dbus_values.py"]
    venus["venus.py"]

    entry -->|"1. load"| configuration
    entry -->|"2. start"| utility
    entry -->|"2. start"| shellypoll
    entry -->|"3. decide"| meter
    entry -->|"4. translate"| values
    entry -->|"5. publish, withdraw"| venus

    meter -->|compare| comparison
    utility --> mqtt
    utility --> web
    mqtt -->|parse| tasmota
    web -->|parse| tasmota
    web -->|fetch| http
    shellypoll -->|fetch| http
    shellypoll -->|parse| shelly

    utility -.->|UtilityMeterMessage| entry
    shellypoll -.->|Phases| entry

    classDef start fill:#1d4ed8,stroke:#1e3a8a,color:#ffffff
    class entry start
```

Steps 1 and 2 happen once at startup, step 3 for every reading, steps 4 and 5 for every reading of the leading source.
`grid_meter.py`, `dbus_values.py` and `venus.py` do not call each other: `__main__.py` passes the result of one to the
next.

| File | What it does | Called by | Calls |
|---|---|---|---|
| `__main__.py` | connects everything, hands readings to the main thread, watchdog, exits on unexpected errors | `venus/service/run` | `configuration`, `utility_meter`, `shelly_polling`, `grid_meter`, `dbus_values`, `venus` |
| `configuration.py` | reads addresses and credentials from the ini file | `__main__` | |
| `utility_meter.py` | combines the two routes to the IR head, switches the web API on while MQTT is silent | `__main__` | `mqtt_subscription`, `tasmota_polling`, `reading_series` |
| `mqtt_subscription.py` | first route: receives the messages of the IR head from the broker | `utility_meter` | `tasmota`, `fault_log` |
| `tasmota_polling.py` | second route: asks Tasmota's web API, passes on only changed values | `utility_meter` | `http_polling`, `tasmota`, `fault_log` |
| `shelly_polling.py` | asks the Shelly five times per second, passes on each measurement once | `__main__` | `http_polling`, `shelly`, `fault_log` |
| `http_polling.py` | thread that repeats a poll at a fixed interval, and a single HTTP request with a time limit | `tasmota_polling`, `shelly_polling` | |
| `tasmota.py` | turns Tasmota's bytes into a checked `UtilityMeterMessage` | `mqtt_subscription`, `tasmota_polling` | `readings` |
| `shelly.py` | turns the Shelly's bytes into checked `Phases` | `shelly_polling` | `readings` |
| `grid_meter.py` | chooses the source, combines sum and phases into a `GridState`; no input or output, the time is passed in | `__main__` | `reading_series`, `source_comparison` |
| `source_comparison.py` | learns the typical difference between Shelly and utility meter, decides whether the Shelly may set the pace | `grid_meter` | |
| `reading_series.py` | latest value of a source, and how long it has been delivering without a gap | `grid_meter`, `utility_meter` | |
| `dbus_values.py` | translates a `GridState` into D-Bus paths, chooses the control loop | `__main__` | |
| `venus.py` | registers the meter on the D-Bus, updates it and withdraws it | `__main__` | Victron's `vedbus` |
| `readings.py` | shared types, validation of untrusted JSON, `UnusableMessageError` | `tasmota`, `shelly` | |
| `fault_log.py` | logs only when a source fails or recovers, not every second | `mqtt_subscription`, `tasmota_polling`, `shelly_polling` | |

`tools/shadow_run.py` takes the place of `__main__.py` for a trial run: it starts the same sources and prints the values
instead of publishing them on the D-Bus.

## Where to change what

- **Another source or device:** write a parser like `shelly` and a poller like `shelly_polling`, then connect it in
  `__main__`.
- **Other time limits:** constants at the top of `reading_series`, `grid_meter`, `source_comparison`, `shelly_polling`
  and `tasmota_polling`.
- **A faster utility meter:** see [docs/design.md](../../docs/design.md#when-a-faster-utility-meter-arrives).
- **Another D-Bus path:** `dbus_values`.
