# QuadPlane (VTOL) — ArduPilot

QuadPlane is ArduPilot's VTOL configuration for fixed-wing aircraft, which adds lift motors for vertical takeoff, hover, and landing to a plane airframe.

## Overview

A QuadPlane runs the fixed-wing firmware (ArduPlane) with a multicopter control stack attached. The lift motors handle takeoff, hover, and landing. The wing and forward motor handle cruise. The vehicle switches between the two through a transition, which takes `Q_TRANSITION_MS` (default 5000 ms, 5 s) after the minimum airspeed is reached. Enable the VTOL stack with `Q_ENABLE`, then select the multicopter layout with `Q_FRAME_CLASS` and `Q_FRAME_TYPE`. The motor layout is documented in [Rotor Configurations](../../airframes/rotor-configurations.md).

Several Q_ parameters control how the aircraft handles failures and returns. `Q_ASSIST_SPEED` sets the speed below which the lift motors assist in fixed-wing modes. The default of 0 disables assistance and causes a pre-arm failure, so set it to a positive speed or to -1. `Q_ASSIST_ANGLE` (default 30°) sets the attitude error beyond which assistance also applies. `Q_TRANS_FAIL` and `Q_TRANS_FAIL_ACT` set a timeout for failed transitions and the action taken. The VTOL RTL uses `Q_RTL_MODE`, `Q_RTL_ALT` (default 15 m), and `Q_RTL_ALT_MIN` (default 10 m).

Weathervane, which points the nose into the wind during VTOL flight, is provided by the AC_WeatherVane library. Its gains moved from the quadplane parameter group, so `Q_WVANE_GAIN` and `Q_WVANE_ANG_MIN` are the current names. The position controller tuning uses the `Q_P_NE_JERK` and `Q_P_D_JERK` names, renamed from `Q_P_JERK_NE` and `Q_P_JERK_D` in 4.7.1.

## Configuration

| Parameter | Default | Unit | Notes |
|-----------|---------|------|-------|
| `Q_ENABLE` | 0 | enum | 1 enables the VTOL stack |
| `Q_FRAME_CLASS` | 1 | enum | Multicopter frame class |
| `Q_FRAME_TYPE` | 1 | enum | Motor mixing layout |
| `Q_TRANSITION_MS` | 5000 | ms | Time for the transition once minimum airspeed is reached |
| `Q_ASSIST_SPEED` | 0 | m/s | Below this speed the lift motors assist in fixed-wing modes. 0 disables assistance but causes a pre-arm failure; set -1 to disable without the failure |
| `Q_ASSIST_ANGLE` | 30 | deg | Attitude error above which assistance applies (requires `Q_ASSIST_SPEED` non-zero) |
| `Q_LAND_FINAL_SPD` | 0.5 | m/s | Descent speed for the final stage of a VTOL landing |
| `Q_RTL_ALT` | 15 | m | VTOL return altitude |
| `Q_RTL_ALT_MIN` | 10 | m | Minimum altitude parameter for the VTOL return |
| `Q_RTL_MODE` | 0 | enum | If 1, an RTL becomes QRTL once within `RTL_RADIUS` of the destination |
| `Q_TRANS_FAIL` | 0 | — | Transition failure timeout parameter. 0 is the default |
| `Q_TRANS_FAIL_ACT` | 0 | enum | Action taken on a transition failure |
| `Q_OPTIONS` | 0 | bitmask | QuadPlane options |
| `Q_WVANE_GAIN` | — | — | Weathervane gain (AC_WeatherVane library) |
| `Q_WVANE_ANG_MIN` | — | deg | Weathervane minimum-angle parameter (AC_WeatherVane library) |
| `Q_P_NE_JERK` | — | m/s³ | Horizontal jerk limit for the position controller (renamed from `Q_P_JERK_NE` in 4.7.1) |

Parameters that exist only on master, after 4.7.3, include `Q_RTL_PAUSE_TIME` (default 5 s for tailsitters, which needs a pause before descending) and a dedicated GLIDE flight mode. Do not expect them on 4.7.3.

## Related Concepts

- [Rotor Configurations](../../airframes/rotor-configurations.md)
- [Propulsion System Design](../../propulsion/propulsion-system-design.md)
- [Flight Modes](flight-modes.md)
- [Failsafes](failsafes.md)
- [ArduPilot](../ardupilot.md)

## Sources

- [quadplane.cpp at Copter-4.7.3 — ArduPilot GitHub](https://github.com/ArduPilot/ardupilot/blob/Copter-4.7.3/ArduPlane/quadplane.cpp) — 2026-11-28
- [ArduPlane Release Notes 4.7.x — ArduPilot GitHub](https://github.com/ArduPilot/ardupilot/blob/Copter-4.7.3/ArduPlane/ReleaseNotes.txt) — 2026-11-28
- [Plane: tailsitter: set Q_RTL_PAUSE_TIME to 5 seconds by default — ArduPilot GitHub](https://github.com/ArduPilot/ardupilot/commit/e79917d7a3) — 2026-11-28

<!-- linted: 2026-11-28 -->
