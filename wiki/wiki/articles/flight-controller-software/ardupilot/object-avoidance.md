# Object Avoidance — ArduPilot

ArduCopter's object avoidance takes obstacle data from proximity sensors, fence boundaries, and an obstacle database, then either stops the vehicle short of the obstacle or reroutes its navigation target around it.

## Overview

Object avoidance has three layers. Input sources feed obstacle positions into the avoidance library. The `AVOID_` group, implemented by `AC_Avoid`, limits the velocity the vehicle can command toward an obstacle or fence. The path planner, selected with `OA_TYPE`, computes an alternative navigation target when the direct route is blocked.

The input sources are selected with `AVOID_ENABLE`, a bitmask. Bit 0 uses the fence. Bit 1 uses proximity sensors (`PRX` group). Bit 2 uses the beacon fence. The default is 3, fence and proximity.

`AVOID_BEHAVE` selects how the vehicle reacts to a stop limit. `SLIDE` lets the vehicle move along the obstacle, and `STOP` halts it. The default depends on the build. `AVOID_MARGIN` sets the clearance kept from obstacles and fence edges, and `AVOID_DIST_MAX` sets how far away an obstacle is still considered. The default distance limit is 5 m.

Path planning is separate and disabled by default. `OA_TYPE` = 1 selects BendyRuler, a local planner that bends the route around obstacles within a lookahead distance. Value 2 selects Dijkstra, which finds a shortest path through the obstacle database and fence. Value 3 runs Dijkstra with BendyRuler. Dijkstra routes need the obstacle database to hold recent obstacle points, which the `OA_DB_` group controls. Stored obstacles expire after `OA_DB_EXPIRE`.

## Configuration

### Avoidance Limits (`AVOID_`)

| Parameter | Default | Unit | Notes |
|-----------|---------|------|-------|
| `AVOID_ENABLE` | 3 | bitmask | Bit 0 fence, bit 1 proximity sensor, bit 2 beacon fence |
| `AVOID_BEHAVE` | build-dependent (SLIDE or STOP) | enum | 0 SLIDE, 1 STOP |
| `AVOID_MARGIN` | 2.0 | m | Clearance kept from obstacles and fence edges |
| `AVOID_DIST_MAX` | 5.0 | m | Obstacle distance limit. The default is the non-GPS limit: obstacles farther than this are ignored |
| `AVOID_ACCEL_MAX` | 3.0 | m/s² | Limit on how fast the avoidance output changes velocity |
| `AVOID_ANG_MAX` | 10 | deg | Maximum lean angle the avoidance output may request |
| `AVOID_ALT_MIN` | 0 | m | Minimum altitude for avoidance |
| `AVOID_BACKUP_SPD` | 0.75 | m/s | Maximum horizontal speed when backing away from an obstacle |
| `AVOID_BACKUP_DZ` | 0.10 | m | Deadzone for the backing-away response |
| `AVOID_BACKZ_SPD` | 0.75 | m/s | Maximum vertical speed when backing away |

### Path Planner (`OA_`)

| Parameter | Default | Unit | Notes |
|-----------|---------|------|-------|
| `OA_TYPE` | 0 | enum | 0 disabled, 1 BendyRuler, 2 Dijkstra, 3 Dijkstra with BendyRuler |
| `OA_MARGIN_MAX` | 5 | m | Maximum clearance the planner keeps from obstacles |
| `OA_OPTIONS` | 1 | bitmask | Bit 0 resets waypoints, bit 1 logs Dijkstra points, bit 2 fast waypoints |

### Obstacle Database (`OA_DB_`)

| Parameter | Default | Unit | Notes |
|-----------|---------|------|-------|
| `OA_DB_SIZE` | 100 | points | Obstacle database capacity |
| `OA_DB_EXPIRE` | 10 | s | Age after which a stored obstacle is dropped |
| `OA_DB_QUEUE_SIZE` | 80 | points | Input queue size |
| `OA_DB_BEAM_WIDTH` | 5.0 | deg | Beam width used for obstacle points |
| `OA_DB_RADIUS_MIN` | 0.01 | m | Minimum obstacle radius |

### BendyRuler (`OA_BR_`)

| Parameter | Default | Unit | Notes |
|-----------|---------|------|-------|
| `OA_BR_LOOKAHEAD` | 15 | m | Lookahead distance BendyRuler checks for obstacles |
| `OA_BR_CONT_RATIO` | 1.5 | — | Continuation ratio for a bend around an obstacle |
| `OA_BR_CONT_ANGLE` | 75 | deg | Continuation angle for a bend |
| `OA_BR_TYPE` | 1 | enum | BendyRuler type |

### Proximity Sensors (`PRX`)

| Parameter | Default | Unit | Notes |
|-----------|---------|------|-------|
| `PRX_IGN_GND` | 0 | flag | Ignore ground returns |
| `PRX_ALT_MIN` | 1.0 | m | Minimum altitude for proximity data |
| `PRX_FILT` | 0.25 | — | Filter frequency for proximity data |
| `PRX1_TYPE` | 0 | enum | Sensor backend. 0 none, 2 MAVLink, 3 TR tower, 4 rangefinder, 5 RPLidar A2, 6 TR tower EVO, 7 SF40C, 8 SF45B, 10 SITL, 12 AirSim SITL. Repeat for `PRX2_` through `PRX5_` |
| `PRX1_ORIENT` | 0 | enum | Sensor mounting orientation |
| `PRX1_YAW_CORR` | 0 | deg | Yaw correction applied to the sensor |
| `PRX1_IGN_ANG1` / `PRX1_IGN_WID1` | 0 | deg | Ignored sector: centre angle and width. Up to four sectors (`1`–`4`) |
| `PRX1_MIN` | 0.0 | m | Minimum valid distance |

The rangefinder backend is type 4. The MAVLink backend is type 2, which receives obstacle data from a companion computer. See [Companion Computers](companion-computers.md) and [MAVLink](mavlink.md).

## Scripted and Plane Avoidance (Master Only)

Master, after 4.7.3, adds `AP_OAScripting`, a library that lets Lua scripts interact with the avoidance library. It includes fence-distance queries for scripted avoidance. A Plane detect-and-avoid applet uses this scripting path. Neither exists in 4.7.3. Master also changes Dijkstra fence routing. Dijkstra refuses fence entry and exit legs that cross an exclusion zone, and it adjusts the origin and destination when they lie outside the fence.

## ADS-B Avoidance

`AVD_` parameters configure avoidance of ADS-B traffic, separate from `AVOID_`. They rely on the ADS-B receiver described in [ADS-B](adsb.md).

## Related Concepts

- [Sensors](sensors.md)
- [Geofencing](geofence.md)
- [Mission Planning](mission-planning.md)
- [Companion Computers](companion-computers.md)
- [Lua Scripting](lua-scripting.md)
- [ADS-B](adsb.md)
- [ArduPilot](../ardupilot.md)

## Sources

- [AC_Avoid.cpp at Copter-4.7.3 — ArduPilot GitHub](https://github.com/ArduPilot/ardupilot/blob/Copter-4.7.3/libraries/AC_Avoidance/AC_Avoid.cpp) — 2026-11-28
- [AP_OAPathPlanner.cpp at Copter-4.7.3 — ArduPilot GitHub](https://github.com/ArduPilot/ardupilot/blob/Copter-4.7.3/libraries/AC_Avoidance/AP_OAPathPlanner.cpp) — 2026-11-28
- [AP_OABendyRuler.cpp at Copter-4.7.3 — ArduPilot GitHub](https://github.com/ArduPilot/ardupilot/blob/Copter-4.7.3/libraries/AC_Avoidance/AP_OABendyRuler.cpp) — 2026-11-28
- [AP_OADatabase.cpp at Copter-4.7.3 — ArduPilot GitHub](https://github.com/ArduPilot/ardupilot/blob/Copter-4.7.3/libraries/AC_Avoidance/AP_OADatabase.cpp) — 2026-11-28
- [AP_Proximity_Params.cpp at Copter-4.7.3 — ArduPilot GitHub](https://github.com/ArduPilot/ardupilot/blob/Copter-4.7.3/libraries/AP_Proximity/AP_Proximity_Params.cpp) — 2026-11-28
- [AC_Avoidance: add AP_OAScripting scripted-avoidance library — ArduPilot GitHub](https://github.com/ArduPilot/ardupilot/commit/61e868c847) — 2026-11-28
- [AC_Avoidance: Dijkstras refuses a fence entry or exit leg that crosses an exclusion zone — ArduPilot GitHub](https://github.com/ArduPilot/ardupilot/commit/2e1184fee1) — 2026-11-28

<!-- linted: 2026-11-28 -->
