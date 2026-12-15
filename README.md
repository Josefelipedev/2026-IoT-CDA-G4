# Constrained Device App (CDA) — Python

Edge-device side of an end-to-end IoT system built in the **Internet of Things** course of my MSc (2026), following *Programming the Internet of Things* (Andy King, O'Reilly). Group project (G4).

It works together with the gateway: **[2026-IoT-GDA-G4](https://github.com/Josefelipedev/2026-IoT-GDA-G4)** (Java).

## What it does

- **Sensors and actuators** — temperature, humidity and pressure readings from simulated data, emulators (Sense HAT emulator) or real I²C sensors; HVAC, humidifier and LED display actuators.
- **System performance** — periodic CPU and memory usage collection.
- **Data model** — `SensorData`, `ActuatorData`, `SystemPerformanceData` with JSON conversion (`DataUtil`).
- **MQTT** — publish/subscribe client (paho-mqtt) with callbacks and **TLS** support; subscribes to actuator commands from the gateway and publishes telemetry, performance data and actuator responses.
- **CoAP** — client and server (requests, discovery and observation) exchanging data with the gateway.
- **DeviceDataManager** — central orchestration: validates incoming actuator commands, runs them, and routes messages to the gateway.

## Architecture

```
sensors / emulators ─▶ SensorAdapterManager ─┐
system CPU / memory ─▶ SystemPerformanceMgr ─┼─▶ DeviceDataManager ─▶ MQTT / CoAP ─▶ GDA
actuators ◀─ ActuatorAdapterManager ◀────────┘          ▲
                                                        └── actuator commands from GDA
```

## Run

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
# edit config/PiotConfig.props (broker host, TLS, enabled modules)
python -m programmingtheiot.cda.app.ConstrainedDeviceApp
```

Tests are under `tests/` (unit and integration).

## Branches

Each lab module has its own branch (`labmodule02` … `labmodule10`); `main` has the merged work.

## Stack

Python · paho-mqtt · CoAP · Sense HAT emulator · psutil · unittest
