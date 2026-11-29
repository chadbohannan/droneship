# Surface Tracking — ArduPilot

Surface tracking makes Copter hold a fixed height above the ground (or below a ceiling) measured by a rangefinder, instead of holding a barometer or EKF altitude.

## Overview

Surface tracking is a Copter feature for flying over varying terrain, or for keeping a constant distance from a ceiling or a surface. When active, the autopilot reads the rangefinder distance, computes the terrain height below the vehicle, and moves the position controller's vertical target with it. The vehicle therefore climbs over rising ground and descends over falling ground while keeping the height set by the pilot or mission. Use it with a downward-facing rangefinder for ground tracking, or with an upward-facing one for ceiling tracking.

The `SURFTRAK_MODE` parameter selects the surface: 0 disables tracking, 1 tracks the ground, and 2 tracks the ceiling. Tracking can also be engaged from an RC switch assigned to the `SURFACE_TRACKING` auxiliary function, which sets the surface to ground. The tracked offset is smoothed with `SURFTRAK_TC`, a first-order filter time constant. A value of 0 disables the filter. Tracking only updates while the rangefinder is healthy and reports no glitch. If no good rangefinder reading arrives for 1000 ms (`SURFACE_TRACKING_TIMEOUT_MS`, a compile-time constant, not a parameter), the target resets to the current rangefinder altitude.

Rangefinder glitches are readings that jump far from the previous sample. Copter 4.7.3 rejects them using a built-in check. Master adds configurable thresholds, `SURFTRAK_GLDST` and `SURFTRAK_GLSAM`, which are post-4.7.3 and not present on 4.7.3.

## Configuration

| Parameter | Default | Unit | Notes |
|-----------|---------|------|-------|
| `SURFTRAK_MODE` | 1 (Ground) | enum | 0 = do not track, 1 = ground, 2 = ceiling. Requires reboot |
| `SURFTRAK_TC` | 1.0 | s | Time constant to reach 63.2% of a surface change. 0 disables filtering. Range 0–5 |
| `SURFTRAK_GLDST` | 2.00 | m | Glitch threshold: a change larger than this is a glitch. 0 disables the check. Master only, post-4.7.3 |
| `SURFTRAK_GLSAM` | 3 | samples | Consecutive glitched readings before the new reading is accepted. 0 never accepts glitched readings. Master only, post-4.7.3 |

Surface tracking needs a working rangefinder. Set `RNGFND1_MAX` and `RNGFND1_MIN` (metres) to the sensor's real limits so out-of-range readings are rejected (see [Sensors](sensors.md)).

## Related Concepts

- [Sensors](sensors.md)
- [Optical Flow and Non-GPS Navigation](optical-flow.md)
- [Flight Modes](flight-modes.md)
- [ArduPilot](../ardupilot.md)

## Sources

- [Copter Parameters.cpp at Copter-4.7.3 — ArduPilot GitHub](https://github.com/ArduPilot/ardupilot/blob/Copter-4.7.3/ArduCopter/Parameters.cpp) — 2026-11-28
- [ArduCopter surface_tracking.cpp at Copter-4.7.3 — ArduPilot GitHub](https://github.com/ArduPilot/ardupilot/blob/Copter-4.7.3/ArduCopter/surface_tracking.cpp) — 2026-11-28
- [Copter: Expose surface distance glitch-related parameters — ArduPilot GitHub](https://github.com/ArduPilot/ardupilot/commit/ae31e79957) — 2026-11-28

<!-- linted: 2026-11-28 -->
