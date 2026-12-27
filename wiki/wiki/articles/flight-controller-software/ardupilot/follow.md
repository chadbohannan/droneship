# Follow Mode — ArduPilot

Follow mode makes one vehicle track another vehicle's MAVLink position at a set offset, using the lead vehicle's broadcast position as its target.

## Overview

Follow mode is a companion feature. A lead vehicle, usually a GCS-controlled or companion-computer-controlled aircraft, broadcasts its `GLOBAL_POSITION_INT` messages. The follower receives them and builds a kinematic estimate of where the lead vehicle is and how it is moving. The follower then flies to that estimate plus an offset. The offset is a north-east-down vector, or one relative to the lead vehicle's heading. Follow is used for formation flight, escort and camera-platform tasks, and tracking a moving ground or sea vehicle.

The follower only uses messages from one target. The target is set by `FOLL_SYSID`, the MAVLink system ID of the lead vehicle. A value of 0 means no target is selected, and following is inactive. Earlier releases could auto-select the first sender when `FOLL_SYSID` was 0. That behavior was removed in 4.7.2 ("Follow loses automatic sysid detection").

A `FOLL_SYSID` change also discards the stored target state. Set the system ID explicitly on every follower.

The estimate is smoothed with limits on horizontal and vertical acceleration and jerk, so the follower does not respond to every jitter in the lead's GPS. Estimates are discarded after `FOLL_DIST_MAX` is exceeded, or after the target has been silent for the estimate timeout (10 s, `AP_FOLLOW_ESTIMATE_TIMEOUT_MS`). The position estimate also has a 3 s timeout (`AP_FOLLOW_TIMEOUT`).

## Configuration

| Parameter | Default | Unit | Notes |
|-----------|---------|------|-------|
| `FOLL_ENABLE` | 0 | enum | 1 enables the follow library |
| `FOLL_SYSID` | 0 | MAVLink ID | System ID of the lead vehicle. 0 = no target (following inactive). Must be set explicitly |
| `FOLL_DIST_MAX` | 0 | m | Maximum separation before the estimate is invalid. 0 disables the check |
| `FOLL_OFS_TYPE` | 0 (NED) | enum | 0 = offset in north-east-down frame; 1 = relative to the lead vehicle's heading |
| `FOLL_OFS_X` / `FOLL_OFS_Y` / `FOLL_OFS_Z` | 0 | m | Forward/north, right/east, and down offsets. Positive Z is below the lead vehicle |
| `FOLL_YAW_BEHAVE` | 1 | enum | Heading behavior while following |
| `FOLL_POS_P` | 0.1 | — | Position error gain. Converts the difference between desired and actual speed into an acceleration demand. Range 0.01–1.00 |
| `FOLL_ALT_TYPE` | — | enum | Altitude frame for the lead vehicle's reported altitude |
| `FOLL_OPTIONS` | 0 | bitmask | Follow options |
| `FOLL_ACCEL_NE` | 5.0 | m/s² | Horizontal acceleration limit for the estimate's kinematic path |
| `FOLL_JERK_NE` | 10.0 | m/s³ | Horizontal jerk limit for the estimate's kinematic path |
| `FOLL_ACCEL_D` | 5.0 | m/s² | Vertical acceleration limit for the estimate's kinematic path |
| `FOLL_JERK_D` | 10.0 | m/s³ | Vertical jerk limit for the estimate's kinematic path |
| `FOLL_ACCEL_H` | 360 | deg/s² | Heading angular acceleration limit |

## Related Concepts

- [Companion Computers](companion-computers.md)
- [MAVLink](mavlink.md)
- [Flight Modes](flight-modes.md)
- [Parameters](parameters.md)
- [ArduPilot](../ardupilot.md)

## Sources

- [AP_Follow.cpp at Copter-4.7.3 — ArduPilot GitHub](https://github.com/ArduPilot/ardupilot/blob/Copter-4.7.3/libraries/AP_Follow/AP_Follow.cpp) — 2026-11-28
- [AP_Follow: remove automatic sysid selection — ArduPilot GitHub](https://github.com/ArduPilot/ardupilot/commit/8965aea8d3) — 2026-11-28
- [AP_Follow: rename sysid timeout to estimate timeout — ArduPilot GitHub](https://github.com/ArduPilot/ardupilot/commit/50d88be5d6) — 2026-11-28
- [ArduCopter Release Notes 4.7.x — ArduPilot GitHub](https://github.com/ArduPilot/ardupilot/blob/Copter-4.7.3/ArduCopter/ReleaseNotes.txt) — 2026-11-28

<!-- linted: 2026-11-28 -->
