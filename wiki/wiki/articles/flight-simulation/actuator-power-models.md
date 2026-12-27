# Actuator and Power Models

How motors, props, electronic speed controllers (ESCs), servos and the battery are represented in ArduPilot SITL and Gazebo, and where their numbers come from, as of 2026-11-29.

## Overview

The firmware sends PWM values; the simulator turns them into rotor speed, thrust, torque and servo angle. In Gazebo, the `ArduPilotPlugin` from `ardupilot_gazebo` maps each PWM channel to a joint command, and either a blade lift-drag model or the multicopter motor model turns rotor speed into force. In ArduPilot's built-in model, a JSON frame file sets hover throttle, thrust curve and battery values directly.

Motor response is usually modelled as quadratic thrust and torque in rotor speed with a first-order lag of tens of milliseconds. That is the baseline used in published quadrotor system-identification work (see [Validation](validation.md)).

## ArduPilotPlugin Channel Mapping

Read from `src/ArduPilotPlugin.cc` and the Iris example model.

```
raw = clamp((pwm - servo_min) / (servo_max - servo_min), 0, 1)
cmd = multiplier * (raw + offset)        # pwm == 0 gives cmd = 0
```

| SDF tag | Default | Meaning |
|---------|---------|---------|
| `servo_min`, `servo_max` | 1000, 2000 | PWM range in µs (Iris uses 1100, 1900) |
| `multiplier` | 1 | Scale to joint units; Iris uses 838 (rad/s at full throttle), negative for reversed rotors |
| `offset` | 0 | Added to `raw` before scaling |
| `type` | VELOCITY | VELOCITY (PID on joint speed), POSITION (PID on angle), EFFORT (force = cmd), COMMAND (publish to a topic) |
| `p_gain`, `i_gain`, `d_gain`, `cmd_max`, `cmd_min` | — | Joint PID and output clamp; Iris uses `p_gain` 0.20, `cmd_max` 2.5 |
| `rotorVelocitySlowdownSim` | 1 if absent | Divides the velocity target |
| `fdm_port_in` | 9002 | UDP port from SITL |

The Iris model writes `<controlVelocitySlowdownSim>`, a tag the plugin does not read. The plugin falls back to 1, which is the value the model intended, so the mismatch has no effect.

## Motors and Props

### Gazebo MulticopterMotorModel

Defaults read from gz-sim source (`src/systems/multicopter_motor_model/MulticopterMotorModel.cc`).

| Parameter | Default | Unit | Notes |
|-----------|---------|------|-------|
| `motorConstant` | 8.54858×10⁻⁶ | N/(rad/s)² | Thrust coefficient k_T |
| `momentConstant` | 0.016 | m | Reaction torque divided by thrust |
| `maxRotVelocity` | 838 | rad/s | Speed cap |
| `timeConstantUp` | 1/80 | s | Spin-up lag |
| `timeConstantDown` | 1/40 | s | Spin-down lag |
| `rotorDragCoefficient` | 1×10⁻⁴ | — | Drag proportional to rotor speed times in-plane airspeed |
| `rollingMomentCoefficient` | 1×10⁻⁶ | — | Rolling moment in forward flight |
| `rotorVelocitySlowdownSim` | 10 | — | Joint spins slower than the modelled rotor for numerical stability; thrust uses the scaled-up speed |

The Iris example does not use this system; it uses two `LiftDrag` systems per rotor and a VELOCITY joint controller. Whether `ArduPilotPlugin`'s COMMAND type can drive `MulticopterMotorModel` was not verified, so the Iris structure is the tested route. With it, tune the blade `LiftDrag` area and lift slope until simulated static thrust matches the thrust stand.

### Constants from Prop Data

Propeller coefficients are defined with rotation rate `n` in revolutions per second:

```
T = C_T ρ n² D⁴
Q = C_Q ρ n² D⁵
```

With `ω = 2πn`, the Gazebo constants are:

```
motorConstant  = C_T ρ D⁴ / (4π²)
momentConstant = (C_Q / C_T) · D
```

where `T` is thrust (N), `Q` is torque (N·m), `ρ` is air density (kg/m³), `D` is prop diameter (m), `ω` is rotor speed (rad/s), and `C_T`, `C_Q` are the thrust and torque coefficients. As a check, the default `motorConstant` with ρ = 1.225 kg/m³ and D = 0.254 m corresponds to C_T ≈ 0.066.

Sources for `C_T` and `C_Q`, in order of preference:

1. A thrust stand measuring thrust, torque and RPM on the actual motor, prop and shroud (see [Validation](validation.md)).
2. The [UIUC Propeller Database](https://m-selig.ae.illinois.edu/props/propDB.html) wind-tunnel data, for listed props.
3. [APC performance files](https://www.apcprop.com/technical-information/performance-data/), which are computed, not measured.
4. QPROP or another code from [Aero Design Tools](../cad-tooling/aero-design-tools.md).

For the shroud, multiply `motorConstant` by the ducted-to-open static thrust ratio from CFD or the stand (see [Aerodynamic Coefficients](aero-coefficients.md)).

## Servos

Servos are revolute joints driven by POSITION channels in `ArduPilotPlugin`, or by gz-sim's `JointPositionController` as in the Iris gimbal.

| `JointPositionController` parameter | Default |
|-------------------------------------|---------|
| `p_gain`, `i_gain`, `d_gain` | 1, 0.1, 0.01 |
| `i_max`, `i_min` | 1, −1 |
| `cmd_max`, `cmd_min` | 1000, −1000 |
| `initial_position` | 0 |

Neither has a separate rate or torque limit. A real servo's speed (for example 0.1 s per 60°) and stall torque must be approximated with the output clamp and gains, then checked against the servo's data sheet. The joint's `<limit>` in SDF sets travel.

## Battery

| Route | Parameters | Reaches ArduPilot? |
|-------|-----------|--------------------|
| ArduPilot built-in frame model | `maxVoltage`, `battCapacityAh`, `refBatRes` in the frame JSON | Yes |
| ArduPilot SITL battery parameters | `SIM_BATT_VOLTAGE` (default 12.6 V), `SIM_BATT_CAP_AH` (0 = unlimited), `SIM_BATT_RES_OHM` | Yes, as fallback |
| Gazebo `LinearBatteryPlugin` | `voltage`, `capacity` (Ah), `resistance` (Ω), `power_load` (W) | No: `ArduPilotPlugin` sends no voltage or current |
| External physics over JSON | `battery.voltage`, `battery.current` keys | Yes |

With Gazebo, ArduPilot uses `SIM_BATT_*` values, so flight-time estimates need the built-in model or a custom JSON backend. See [Battery](../power-systems/battery.md) for pack behaviour.

## Related Concepts

- [Flight Simulation](flight-simulation.md) — section overview
- [Vehicle Modeling](vehicle-modeling.md) — the links and joints these drive
- [Aerodynamic Coefficients](aero-coefficients.md) — duct thrust factor and drag
- [Validation](validation.md) — thrust-stand measurement
- [Brushless Motors](../propulsion/motors.md) — KV and motor sizing
- [Propellers](../propulsion/propellers.md) — prop selection
- [ESC — Electronic Speed Controller](../propulsion/esc.md) — PWM and DShot outputs
- [Battery](../power-systems/battery.md) — pack chemistry and sag

## Sources

- [ardupilot_gazebo ArduPilotPlugin.cc](https://github.com/ArduPilot/ardupilot_gazebo/blob/main/src/ArduPilotPlugin.cc) — 2026-11-29
- [iris_with_ardupilot model.sdf](https://github.com/ArduPilot/ardupilot_gazebo/blob/main/models/iris_with_ardupilot/model.sdf) — 2026-11-29
- [gz-sim MulticopterMotorModel.cc](https://github.com/gazebosim/gz-sim/blob/main/src/systems/multicopter_motor_model/MulticopterMotorModel.cc) — 2026-11-29
- [gz-sim JointPositionController](https://gazebosim.org/api/sim/8/classgz_1_1sim_1_1systems_1_1JointPositionController.html) — 2026-11-29
- [gz-sim LinearBatteryPlugin](https://gazebosim.org/api/sim/8/classgz_1_1sim_1_1systems_1_1LinearBatteryPlugin.html) — 2026-11-29
- [ArduPilot SITL.cpp](https://github.com/ArduPilot/ardupilot/blob/master/libraries/SITL/SITL.cpp) — 2026-11-29
- [ArduPilot SIM_JSON.h](https://github.com/ArduPilot/ardupilot/blob/master/libraries/SITL/SIM_JSON.h) — 2026-11-29
- [SFTE handbook: propellers](https://society-of-flight-test-engineers.github.io/handbook-2013/propellers.html) (dead link, 2026-12-23) — 2026-11-29
- [UIUC Propeller Database](https://m-selig.ae.illinois.edu/props/propDB.html) — 2026-11-29
- [APC performance data](https://www.apcprop.com/technical-information/performance-data/) — 2026-11-29

<!-- linted: 2026-12-27 -->
