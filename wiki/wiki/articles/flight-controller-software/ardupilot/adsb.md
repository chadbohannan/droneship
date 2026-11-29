# ADS-B — ArduPilot

ADS-B (Automatic Dependent Surveillance–Broadcast) lets ArduPilot receive nearby crewed and uncrewed traffic positions (ADS-B In) and broadcast its own position (ADS-B Out).

## Overview

ADS-B is a broadcast surveillance system. Aircraft transmit their position, velocity, and identity on 1090 MHz or 978 MHz, and receivers display or act on the traffic. ArduPilot uses ADS-B for two purposes: it builds a list of nearby vehicles that the autopilot can display on a ground station and use for avoidance, and it can transmit the vehicle's own state so that other aircraft and air traffic services see it. Both functions depend on a transceiver. A flight controller with no transceiver still processes ADS-B messages that arrive over MAVLink from a companion computer.

ArduPilot selects the hardware with `ADSB_TYPE`. Supported types are the uAvionix transceivers (over MAVLink or UCP), and Sagetech transceivers including the MX Series. Setting any non-zero type enables processing of incoming `ADSB_VEHICLE` MAVLink messages, even when no transceiver is attached.

Traffic inside the list is filtered by radius (`ADSB_LIST_RADIUS`) and by altitude difference (`ADSB_LIST_ALT`). A single vehicle can be marked as special with `ADSB_ICAO_SPECL`. That vehicle is tracked regardless of the filters. Vehicles outside the filters do not appear in the `SRx_ADSB` telemetry stream to the ground station.

## Type Selection

| `ADSB_TYPE` | Hardware | Notes |
|-------------|----------|-------|
| 0 | Disabled | No ADS-B processing |
| 1 | uAvionix-MAVLink (4.7.3); **MAVLink** on master | Transceiver connected over MAVLink, or `ADSB_VEHICLE` messages forwarded from a companion computer |
| 2 | Sagetech | Sagetech serial transceiver |
| 3 | uAvionix-UCP | uAvionix transceiver over the UCP protocol |
| 4 | Sagetech MX Series | Sagetech MX serial transceiver |

**Version note:** Copter 4.7.3 labels value 1 `uAvionix-MAVLink`. Master renames it to `MAVLink` and documents that value 1 also processes forwarded `ADSB_VEHICLE` messages when no hardware is present. The behavior is the same; only the label and documentation changed. Master also accepts non-ICAO addresses flagged with bit 24.

With no transceiver present, the MAVLink backend is inert. It does not transmit ADS-B Out until the transceiver reports its health. A type-1 vehicle with no transceiver is therefore receive-only.

## Configuration

| Parameter | Default | Unit | Notes |
|-----------|---------|------|-------|
| `ADSB_TYPE` | 0 | enum | Hardware type; see table above |
| `ADSB_LIST_MAX` | 25 | vehicles | Size of the nearby-vehicle list. Longer lists refresh more slowly at low `SRx_ADSB` rates |
| `ADSB_LIST_RADIUS` | build-dependent (2000 or 10000) | m | Vehicles beyond this radius are ignored entirely |
| `ADSB_LIST_ALT` | 0 | m | Vehicles more than this altitude above the vehicle are ignored. 0 disables the filter |
| `ADSB_ICAO_ID` | 0 | integer | 24-bit ICAO address. 0 generates a random address. -1 suppresses static data |
| `ADSB_ICAO_SPECL` | 0 | integer | ICAO address of a special vehicle that is always tracked. 0 disables |
| `ADSB_EMIT_TYPE` | 14 (UAV) | enum | Emitter category broadcast on ADS-B Out |
| `ADSB_LEN_WIDTH` | 1 (L15W23) | enum | Aircraft length and width code. 1 is the smallest size |
| `ADSB_SQUAWK` | 1200 (octal) | octal | VFR squawk code. 1200 is the US default |
| `ADSB_RF_CAPABLE` | 0 | bitmask | Declares the hardware's RF in/out capability |
| `ADSB_RF_SELECT` | Rx enabled | enum | Transceiver receive/transmit selection. Rx-only devices must stay receive-only |
| `ADSB_LOG` | 1 | enum | 0 no logging, 1 log only the special ID, 2 log all |
| `ADSB_OPTIONS` | 0 | bitmask | Emergency failsafe codes and device capabilities |
| `ADSB_OFFSET_LAT` / `ADSB_OFFSET_LON` | — | enum | GPS antenna lateral and longitudinal offset reported in ADS-B Out. Set to the physical antenna position |

## Related Concepts

- [Sensors](sensors.md)
- [MAVLink](mavlink.md)
- [Companion Computers](companion-computers.md)
- [Object Avoidance](object-avoidance.md)
- [Failsafes](failsafes.md)
- [ArduPilot](../ardupilot.md)

## Sources

- [AP_ADSB.cpp at Copter-4.7.3 — ArduPilot GitHub](https://github.com/ArduPilot/ardupilot/blob/Copter-4.7.3/libraries/AP_ADSB/AP_ADSB.cpp) — 2026-11-28
- [AP_ADSB: rename ADSB_TYPE=1 from uAvionix-MAVLink to MAVLink — ArduPilot GitHub](https://github.com/ArduPilot/ardupilot/commit/daf1d76805) — 2026-11-28
- [AP_ADSB: accept non-ICAO addresses flagged with bit 24 — ArduPilot GitHub](https://github.com/ArduPilot/ardupilot/commit/5c2f6a694c) — 2026-11-28
- [ArduCopter Release Notes 4.7.x — ArduPilot GitHub](https://github.com/ArduPilot/ardupilot/blob/Copter-4.7.3/ArduCopter/ReleaseNotes.txt) — 2026-11-28

<!-- linted: 2026-11-28 -->
