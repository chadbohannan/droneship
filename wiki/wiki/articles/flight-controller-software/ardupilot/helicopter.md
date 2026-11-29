# Helicopter (TradHeli) — ArduPilot

ArduCopter flies traditional single-rotor and dual-rotor helicopters with collective pitch, a swashplate, a separate rotor-speed controller, and a tail rotor or direct-drive tail.

## Overview

A traditional helicopter differs from a multirotor in three ways. Thrust comes from collective blade pitch on the main rotor, not from motor speed, so the main motor runs at a near-constant speed. Cyclic pitch tilts the rotor through a swashplate. The tail rotor, or a direct-drive tail motor, cancels main-rotor torque. ArduCopter selects this layout with the heli frame class. Heli-only modes are compiled only when the build uses the heli frame, so they do not appear on multirotor firmware.

The motor and swashplate settings live in the `H_` parameter group. Rotor-speed control, called RSC, has its own `H_RSC_` group. It can run in passthrough, setpoint, throttle-curve, or auto-throttle mode. Autonomous autorotation, the flight mode for a power loss, uses the `AROT_` group for its high-level controller and `H_RSC_AROT_` for the rotor-speed bail-out. Dual-rotor layouts add `H_DUAL_MODE` (tandem, transverse, or intermeshing) and the collective and yaw-mix parameters for the second rotor.

Arming differs from multirotor arming. On TradHeli, the collective stick must be full down. Release 4.7.0-beta7 changed this to apply to both stick and switch arming. To arm with a switch while the collective is raised, uncheck the "Arming check throttle for 0 input" option in `RC_OPTIONS`. The release notes do not recommend this for stick arming, because it allows arming at a non-zero collective setting.

## Frame and Modes

| Setting | Value | Notes |
|---------|-------|-------|
| Heli single-rotor frame class | 6 | `MOTOR_FRAME_HELI` |
| Heli dual-rotor frame class | 11 | `MOTOR_FRAME_HELI_DUAL` |
| Heli quad frame class | 13 | `MOTOR_FRAME_HELI_QUAD` |
| Autorotation mode | 26 | `AUTOROTATE`, autonomous autorotation |

Heli-only flight modes, including the heli Stabilize and Acro modes, are compiled only under `HELI_FRAME`.

## Configuration

### Collective, Swashplate, and Hover

| Parameter | Default | Unit | Notes |
|-----------|---------|------|-------|
| `H_COL_MIN` | 1250 | µs | Collective minimum as a PWM output |
| `H_COL_MAX` | 1750 | µs | Collective maximum as a PWM output |
| `H_COL_ANG_MIN` | −90 | deg | Collective minimum blade pitch |
| `H_COL_ANG_MAX` | 90 | deg | Collective maximum blade pitch |
| `H_COL_LAND_MIN` | −2.0 | deg | Minimum landed blade pitch for modes using altitude hold |
| `H_COL_HOVER` | 0.5 | 0–1 | Estimated hover collective. Learned in flight when `H_HOVER_LEARN` allows |
| `H_HOVER_LEARN` | 2 | enum | 0 disabled, 1 learn only, 2 learn and save |
| `H_CYC_MAX` | 2500 | — | Maximum cyclic swashplate deflection |
| `H_SV_MAN` | 0 | enum | Servo control mode. 0 automated; others pass through or hold servos for setup |
| `H_OPTIONS` | 1 | bitmask | Bit 0 enables the leaky-I term in the attitude controller |

### Rotor Speed Controller (RSC)

| Parameter | Default | Unit | Notes |
|-----------|---------|------|-------|
| `H_RSC_MODE` | 1 | enum | 0 disabled, 1 passthrough, 2 setpoint, 3 throttle curve, 4 auto-throttle |
| `H_RSC_SETPOINT` | 70 | % | Main-rotor throttle setpoint |
| `H_RSC_CRITICAL` | 50 | % | Critical rotor speed |
| `H_RSC_IDLE` | 0 | % | Idle output |
| `H_RSC_RAMP_TIME` | 1 | s | Time to ramp the output to the setpoint |
| `H_RSC_RUNUP_TIME` | 10 | s | Time for the rotor to reach full speed |
| `H_RSC_GOV_RPM` | 1500 | rpm | Governor target head speed |

### Tail

| Parameter | Default | Unit | Notes |
|-----------|---------|------|-------|
| `H_TAIL_TYPE` | 0 (servo) | enum | 0 servo, 1 servo with external gyro, 2 direct-drive variable pitch, 3 direct-drive fixed pitch clockwise, 4 direct-drive fixed pitch counter-clockwise, 5 direct-drive variable pitch with external governor |
| `H_GYR_GAIN` | — | — | External gyro gain (servo tail with external gyro) |
| `H_YAW_TRIM` | 0 | — | Yaw trim |
| `H_COL2YAW` | 0 | — | Collective-to-yaw feedforward |

### Dual-Rotor

| Parameter | Default | Unit | Notes |
|-----------|---------|------|-------|
| `H_DUAL_MODE` | 0 | enum | 0 tandem, 1 transverse, 2 intermeshing |
| `H_COL2_MIN` / `H_COL2_MAX` | — | — | Second rotor collective limits |
| `H_DCP_TRIM` | 0 | — | Differential collective trim |

### Autorotation

| Parameter | Default | Unit | Notes |
|-----------|---------|------|-------|
| `AROT_ENABLE` | 0 | flag | Enables the autorotation controller |
| `AROT_HS_SET_PT` | 1500 | rpm | Head-speed setpoint held during autorotation |
| `AROT_FWD_SP_TARG` | 11 | m/s | Target forward speed during autorotation |
| `AROT_XY_ACC_MAX` | 2.0 | m/s² | Horizontal acceleration limit |
| `AROT_HS_SENSOR` | 0 | instance | Rotor-speed sensor instance used as the head-speed input |
| `H_RSC_AROT_ENBL` | 0 | flag | Enables the rotor-speed bail-out ramp |
| `H_RSC_AROT_RAMP` | 2 | s | Throttle ramp time when bailing out of autorotation |
| `H_RSC_AROT_IDLE` | 0 | — | Idle output when bailing out |
| `H_RSC_AROT_RUNUP` | 3 | s | Run-up time when bailing out |

## Master-Only Changes

Master, after 4.7.3, adds `H_TAIL_RAMP_TIME` (default 1 s). It sets the time for the tail direct-drive output to ramp from RSC idle to flight idle when the motor interlock is released. Earlier builds reused the main rotor's ramp time for the tail. These changes do not appear in 4.7.3.

## Related Concepts

- [Rotor Configurations](../../airframes/rotor-configurations.md)
- [Motor Mixing and Output](motor-mixing.md)
- [PID Tuning](pid-tuning.md)
- [Flight Modes](flight-modes.md)
- [Failsafes](failsafes.md)
- [ArduPilot](../ardupilot.md)

## Sources

- [AP_MotorsHeli.cpp at Copter-4.7.3 — ArduPilot GitHub](https://github.com/ArduPilot/ardupilot/blob/Copter-4.7.3/libraries/AP_Motors/AP_MotorsHeli.cpp) — 2026-11-28
- [AP_MotorsHeli_RSC.cpp at Copter-4.7.3 — ArduPilot GitHub](https://github.com/ArduPilot/ardupilot/blob/Copter-4.7.3/libraries/AP_Motors/AP_MotorsHeli_RSC.cpp) — 2026-11-28
- [AC_Autorotation at Copter-4.7.3 — ArduPilot GitHub](https://github.com/ArduPilot/ardupilot/tree/Copter-4.7.3/libraries/AC_Autorotation) — 2026-11-28
- [ArduCopter Release Notes 4.7.x (TradHeli arming change) — ArduPilot GitHub](https://github.com/ArduPilot/ardupilot/blob/Copter-4.7.3/ArduCopter/ReleaseNotes.txt) — 2026-11-28
- [AP_MotorsHeli_Single: add tail rotor ramp time parameter — ArduPilot GitHub](https://github.com/ArduPilot/ardupilot/commit/df51fe040a) — 2026-11-28

<!-- linted: 2026-11-28 -->
