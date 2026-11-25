# Lab 09 — CDA CoAP client

Branch: `labmodule09` in [2026-IoT-CDA-G4](https://github.com/noeliacorreia/2026-IoT-CDA-G4/tree/labmodule09).

This implements the CDA exercises from the [Lab 9 overview](https://github.com/programming-the-iot/book-exercise-tasks/issues/186), using the author's [aiocoap/asyncio variant](https://github.com/programming-the-iot/book-exercise-tasks/issues/212). The existing `CoapClientConnector` name and `IRequestResponseClient` interface are retained so callers and the supplied tests keep working. The GDA client is an optional course exercise.

| Requirement | Implementation |
|---|---|
| PIOT-CFG-09-001 | `aiocoap` and `LinkHeader` in `requirements.txt` |
| PIOT-CDA-09-000 | `labmodule09` branch |
| PIOT-CDA-09-001 | Configuration, client context, resource paths, listener and manager integration |
| PIOT-CDA-09-002 | GET, discovery link parsing and actuator JSON dispatch |
| PIOT-CDA-09-003 | PUT of JSON sensor and performance data |
| PIOT-CDA-09-004 | POST support |
| PIOT-CDA-09-005 | DELETE support |
| PIOT-CDA-09-006 | OBSERVE registration, notifications, cancellation and TTL |

## Design

`CoapClientConnector` implements `IRequestResponseClient` using an aiocoap context on a background event loop. The public request methods wait for a response within the supplied timeout and return `True` for a successful CoAP response; timeouts, invalid arguments and 4.xx/5.xx responses return `False`. `lastResponse` retains the last server response, including error codes. GET, PUT, POST and DELETE support both CON and NON.

Discovery requests `/.well-known/core` and exposes the parsed resource paths in `discoveredResources`. GET responses for `PIOT/ConstrainedDevice/ActuatorCmd` are decoded into `ActuatorData` and passed to the data listener. Empty initial commands and malformed JSON are ignored. Listener callbacks run outside the event loop so a callback can synchronously send an upstream request without deadlocking.

Observations are tracked by their full relative path, including any optional name. Duplicate observations are rejected. A positive TTL expires the observation; a non-positive TTL keeps it active until stopped. Cancellation removes local interest; aiocoap rejects subsequent CON notifications with RST, allowing the server to remove the relation. `close()` cancels active observations, shuts down the UDP context and stops the loop thread.

`DeviceDataManager` creates the client when `enableCoapClient` is true, observes actuator commands before starting local data producers and sends sensor/system-performance JSON upstream with PUT. Stopping the manager closes the client. MQTT remains selectable independently; the Lab 9 configuration enables CoAP and disables MQTT.

```mermaid
sequenceDiagram
    participant CDA as CDA DeviceDataManager
    participant Client as CoapClientConnector
    participant GDA as GDA CoAP server (Lab 8)
    CDA->>Client: startObserver(ActuatorCmd)
    Client->>GDA: GET ActuatorCmd, Observe=0
    CDA->>Client: SensorData / SystemPerformanceData JSON
    Client->>GDA: PUT SensorMsg / SystemPerfMsg
    GDA-->>Client: 2.04 Changed
    GDA-->>Client: 2.05 Content, actuator JSON notification
    Client->>CDA: handleActuatorCommandMessage(ActuatorData)
    CDA->>Client: close()
```

## Run

From the CDA repository, install `requirements.txt` in a Python virtual environment. Configure `[Coap.GatewayService]` with the GDA address and UDP port (default `localhost:5683`). Start the Lab 8 GDA with `enableCoapServer = True`, then run the CDA as usual:

```bash
python -m programmingtheiot.cda.app.ConstrainedDeviceApp
```

The supplied configuration keeps the existing emulator settings. Running the complete CDA with `enableEmulator = True` also requires the Sense HAT emulator dependencies and environment. For simulation, set `enableEmulator = False`.

## Verification

The local integration suite starts its own UDP server on a temporary loopback port:

```bash
python -m unittest tests.integration.connection.test_CoapClientConnectorLocal -v
python -m unittest tests.unit.app.test_DeviceDataManagerCoap -v
```

With the Lab 8 GDA running, enable the supplied external integration tests explicitly:

```bash
IOT_GDA_INTEGRATION=1 python -m unittest tests.integration.connection.test_CoapClientConnector -v
```

The Lab 8 `SensorMsg` handler implements PUT, so POST and DELETE against that resource correctly return `4.05 Method Not Allowed`. The external tests assert that rejection. The local server tests verify successful POST and DELETE, as well as CON/NON CRUD, discovery, actuator decoding, timeout recovery, OBSERVE notification delivery, concurrent PUT from a listener, cancellation, TTL and shutdown.

Validation performed for this change:

- 6 self-contained UDP integration tests.
- 10 external tests against the Java Lab 8 CoAP server.
- 23 selected data/system regression and manager integration tests.
- An additional Java/Python round-trip check using the real GDA resource handlers: sensor PUT triggers an actuator notification; system-performance PUT also succeeds.

The older `test_DataIntegration` suite requires the GDA-generated `/tmp/gda-data/*.dat` fixture files. Those fixtures were absent during the initial broad data-suite run; its three fixture-reading tests failed for that reason. That suite is separate from the CoAP verification above. No Wireshark capture was performed.

PIOT-CDA-09-100 review: the implementation and tests are prepared on `labmodule09`; integration into the group's `main` remains a review step.
