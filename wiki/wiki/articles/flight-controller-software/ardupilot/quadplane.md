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

## Tiltrotors

A tiltrotor QuadPlane uses the same motors for hover and cruise: servos tilt them from vertical to horizontal during the transition, so no separate forward motor is needed. Tiltrotor support exists only in ArduPlane. ArduCopter's tricopter tilts its rear motor with a servo, but only to control yaw, not to fly on a wing.

Enable it with `Q_ENABLE` = 1 and `Q_TILT_ENABLE` = 1, then mark the tilting motors in `Q_TILT_MASK`. The mask uses the standard motor order for the `Q_FRAME_CLASS` and `Q_FRAME_TYPE` layout, so motors left out of the mask stay vertical. Assign the tilt servo outputs with `SERVOn_FUNCTION` (see the table below). Multicopter control stays active until the motors pass `Q_TILT_MAX`. Beyond that angle the aircraft flies as a fixed-wing, and the motors continue to full forward at the tilt rate.

### Tilt Types

| `Q_TILT_TYPE` | Name | Behaviour |
|---------------|------|-----------|
| 0 | Continuous | The servo moves to any commanded angle, no faster than the tilt rate |
| 1 | Binary | A retract-style servo that is either fully up or fully forward |
| 2 | Vectored yaw | Tilting the motors controls yaw in hover; also set `Q_TILT_YAW_ANGLE` |
| 3 | Bicopter | Two tilting motors; requires the tailsitter frame class (10) |

### Tilt Servo Outputs

| `SERVOn_FUNCTION` | Output |
|-------------------|--------|
| 41 | Motor tilt (all tilting motors on one servo channel) |
| 45, 46, 47 | Vectored thrust: rear, rear-left and rear-right tilt |
| 75, 76 | Vectored thrust: left and right tilt |

### Tiltrotor Parameters

Defaults were read from `ArduPlane/tiltrotor.cpp` at the Copter-4.7.3 tag. Ranges are from the parameter documentation comments.

| Parameter | Default | Unit | Notes |
|-----------|---------|------|-------|
| `Q_TILT_ENABLE` | 0 | enum | 1 enables tiltrotor support |
| `Q_TILT_MASK` | 0 | bitmask | Motors that tilt, in standard motor order |
| `Q_TILT_TYPE` | 0 | enum | Tilt mechanism type (see Tilt Types) |
| `Q_TILT_RATE_UP` | 40 | deg/s | Maximum tilt rate from forward flight to hover; range 10–300 |
| `Q_TILT_RATE_DN` | 0 | deg/s | Maximum tilt rate from hover to forward flight; 0 uses `Q_TILT_RATE_UP` |
| `Q_TILT_MAX` | 45 | deg | Tilt angle beyond which multicopter control stops; range 20–80 |
| `Q_TILT_YAW_ANGLE` | 0 | deg | Back-tilt at minimum output for vectored yaw (type 2); also limits forward travel on bicopters (type 3); range 0–30 |
| `Q_TILT_FIX_ANGLE` | 0 | deg | Forward-flight tilt-down at maximum output; non-zero enables roll and pitch vectoring in forward flight; range 0–30 |
| `Q_TILT_FIX_GAIN` | 0 | — | Gain for tilt vectoring in forward flight; range 0–1 |
| `Q_TILT_WING_FLAP` | 0 | deg | Tilt-wings: angle used as a flap; transition completes when the wing reaches it; 0 disables; range 0–15 |

### Simulating a Tiltrotor

ArduPilot's built-in SITL physics includes tiltrotor frames, each with a parameter file in `Tools/autotest/default_params/`. Start one with, for example:

```bash
sim_vehicle.py -v ArduPlane -f quadplane-tilttri
```

| Frame | Layout | Key default parameters |
|-------|--------|------------------------|
| `quadplane-tilt` | Tilting quad | `quadplane-tilt.parm` |
| `quadplane-tilttri` | Tilting tricopter, front two motors tilt | `Q_FRAME_CLASS` 7, `Q_TILT_MASK` 3, `Q_TILT_TYPE` 0, `SERVO12_FUNCTION` 41 |
| `quadplane-tilttrivec` | Tilting tricopter with vectored yaw | `quadplane-tilttrivec.parm` |
| `quadplane-tilthvec` | H-layout quad, all four tilt, vectored yaw | `Q_FRAME_CLASS` 1, `Q_FRAME_TYPE` 3, `Q_TILT_MASK` 15, `Q_TILT_TYPE` 2, `Q_TILT_YAW_ANGLE` 10, `SERVO12_FUNCTION` 76, `SERVO13_FUNCTION` 75 |
| `cl84` | Tilt-wing modelled on the Canadair CL-84 | Runs as the `tilttri` layout |

These models simulate the tilt servos, so transitions and servo rate limits can be tested before building. No tiltrotor model in `ardupilot_gazebo` was checked. See [Flight Simulation](../../flight-simulation/flight-simulation.md) for building a custom model.

## Related Concepts

- [Rotor Configurations](../../airframes/rotor-configurations.md)
- [Propulsion System Design](../../propulsion/propulsion-system-design.md)
- [Flight Modes](flight-modes.md)
- [Failsafes](failsafes.md)
- [ArduPilot](../ardupilot.md)
- [SITL](sitl.md) — running the tiltrotor simulation frames
- [Flight Simulation](../../flight-simulation/flight-simulation.md) — modelling a custom craft with tilt servos

## Sources

- [quadplane.cpp at Copter-4.7.3 — ArduPilot GitHub](https://github.com/ArduPilot/ardupilot/blob/Copter-4.7.3/ArduPlane/quadplane.cpp) — 2026-11-28
- [ArduPlane Release Notes 4.7.x — ArduPilot GitHub](https://github.com/ArduPilot/ardupilot/blob/Copter-4.7.3/ArduPlane/ReleaseNotes.txt) — 2026-11-28
- [Plane: tailsitter: set Q_RTL_PAUSE_TIME to 5 seconds by default — ArduPilot GitHub](https://github.com/ArduPilot/ardupilot/commit/e79917d7a3) — 2026-11-28
- [tiltrotor.cpp at Copter-4.7.3 — ArduPilot GitHub](https://github.com/ArduPilot/ardupilot/blob/Copter-4.7.3/ArduPlane/tiltrotor.cpp) — 2026-11-29
- [SRV_Channel.h at Copter-4.7.3 — ArduPilot GitHub](https://github.com/ArduPilot/ardupilot/blob/Copter-4.7.3/libraries/SRV_Channel/SRV_Channel.h) — 2026-11-29
- [SIM_QuadPlane.cpp — ArduPilot GitHub](https://github.com/ArduPilot/ardupilot/blob/master/libraries/SITL/SIM_QuadPlane.cpp) — 2026-11-29
- [SITL default parameters — ArduPilot GitHub](https://github.com/ArduPilot/ardupilot/tree/master/Tools/autotest/default_params) — 2026-11-29

<!-- linted: 2026-11-28 -->
