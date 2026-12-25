# How the driver works

Two independent sources deliver readings. `GridMeter` decides which one counts, and `GridMeterService` reports the result
to Venus OS. The reasons behind the rules are in [docs/design.md](../../docs/design.md).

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
    shelly3em -->|"HTTP,<br>every second"| shellypoll
    mqtt -->|power, energy totals| meter
    web -.->|power, energy totals| meter
    shellypoll -->|phase values| meter
    meter -->|GridState| service -->|D-Bus| ess

    classDef driver fill:#dbeafe,stroke:#1d4ed8,color:#1e293b
    class mqtt,web,shellypoll,meter,service driver
```

The blue boxes are this driver.

Each route runs in its own thread, so a hanging device delays nothing else. `__main__` starts the threads and hands every
reading over to the main thread together with the time it was received. Only the main thread decides and talks to the
D-Bus, so neither needs locks.

## Which source leads

```mermaid
stateDiagram-v2
    state "Off the bus" as off
    state "Utility meter leads" as utility
    state "Shelly leads" as shelly

    [*] --> off
    off --> utility: IR head delivers first
    off --> shelly: Shelly delivers first
    utility --> shelly: IR head silent for 2.5 s,<br>Shelly delivers
    shelly --> utility: no gap for 10 s,<br>or Shelly silent
    utility --> off: nothing to report for 5 s
    shelly --> off: nothing to report for 5 s
```

While the utility meter leads, it sets the total and the Shelly adds the phase values. The IR head counts as delivering no
matter whether its readings arrive over MQTT or through the web API.

## Modules

| Layer | Module | Task |
|---|---|---|
| Messages | `readings` | shared types, validation of untrusted JSON |
| | `tasmota`, `shelly` | turn bytes into checked readings or an `UnusableMessageError`, nothing in between |
| Decision | `reading_series` | latest value of a source and how long it has been delivering without a gap |
| | `grid_meter` | chooses the source and combines sum and phases, without input or output; the time is passed in |
| Sources | `utility_meter` | combines the two routes to the IR head |
| | `mqtt_subscription` | first route: MQTT |
| | `tasmota_polling` | second route: Tasmota's web API |
| | `shelly_polling` | polls the Shelly |
| | `http_polling`, `fault_log` | shared: polling once per second; logging only when a source fails or recovers |
| Venus | `dbus_values` | translates a `GridState` into D-Bus paths |
| | `venus` | registers the meter on the D-Bus, updates it and withdraws it |
| Startup | `configuration` | addresses and credentials |
| | `__main__` | connects everything, watchdog, exits on unexpected errors |

## Where to change what

- **Another source or device:** write a parser like `shelly` and a poller like `shelly_polling`, then connect it in
  `__main__`.
- **Other time limits:** constants at the top of `reading_series`, `grid_meter` and `http_polling`.
- **Another D-Bus path:** `dbus_values`.
