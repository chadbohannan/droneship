# Aerodynamic Coefficients

How to represent body drag, lift surfaces, the fan shroud and wind in a flight simulator using coefficients from offline analysis, as of 2026-11-29.

## Overview

Flight simulators compute aerodynamic forces from coefficients, not from flow solutions. Offline tools supply those coefficients: OpenFOAM for the shroud ([CFD Tooling](../cad-tooling/cfd-tooling.md)), vortex-lattice codes for wings, and a thrust stand for the propulsor. The simulator then evaluates them at every time step.

A multirotor needs three kinds of coefficient: rotor thrust and torque (see [Actuator and Power Models](actuator-power-models.md)), body drag, and a correction for the duct. Lift-surface models matter only if the craft gains wings or control surfaces.

## Body Drag

### ArduPilot Built-In Model

The built-in model sets drag from a reference flight rather than from a drag coefficient. In a frame JSON file, `refSpd` (m/s) and `refAngle` (degrees) record a steady level flight in zero wind. The model computes the drag force at that point as:

```
F_drag = m g tan(θ_ref)
```

where `m` is mass (kg), `g` is gravitational acceleration (m/s²) and `θ_ref` is the tilt angle at `refSpd`. It splits that force into momentum drag from the rotors (`mdrag_coef`, defined as the ratio to a ducted rotor of the same disc area) and bluff-body drag (`bbdrag_coef` scaling). It also prints suggested `EK3_DRAG_BCOEF_*` and `EK3_DRAG_MCOEF` values for the EKF. Both drag values are also `SIM_FRM_MDRAG` and `SIM_FRM_BBDRAG` parameters.

### Gazebo

Gazebo has no body-drag coefficient model for multirotors. The `WindEffects` system applies a force approximated from link mass and velocity, scaled by `force_approximation_scaling_factor`, not from area and drag coefficient. The motor model's `rotorDragCoefficient` adds drag proportional to rotor speed and in-plane airspeed.

## Lift Surfaces

| gz-sim system | Model | Parameters |
|---------------|-------|------------|
| `LiftDrag` | Piecewise linear in angle of attack; no lookup tables | `a0`, `cla`, `cda`, `alpha_stall`, `cla_stall`, `cda_stall`, `cp`, `area`, `air_density`, `forward`, `upward`, `link_name`, `control_joint_name` |
| `AdvancedLiftDrag` | Full stability derivatives, control-surface terms, flat-plate drag past stall | `CL0`, `CD0`, `CLa`, rate derivatives, `AR`, `mac`, `eff`, and others |

PX4 documents a tool that generates `AdvancedLiftDrag` parameters from AVL, a vortex-lattice code. AVL cannot predict stall, so stall values are estimated separately. The Iris quad uses `LiftDrag` on each rotor blade, which is how it produces rotor thrust.

## Fan Shroud and Ground Effect

No ducted-fan model and no ground-effect model was found in Gazebo or ArduPilot SITL. Represent the shroud by scaling the rotor model:

1. Get the ducted-to-open static thrust ratio at equal power or equal RPM from OpenFOAM ([Fan Shroud Simulation Investigation](../builds/shroud-simulation.md)) or a thrust stand.
2. Multiply `motorConstant` (Gazebo) by the thrust ratio at equal RPM, and adjust `momentConstant` from measured torque.
3. In the built-in model, set `hoverThrOut` from the shrouded craft's measured hover throttle.

This is a static correction. It does not capture how duct gain changes with forward speed or near the ground, and it is unvalidated. Published results disagree on whether small ducts gain or lose thrust in ground effect, so test it on the stand.

## Wind

| Simulator | Parameters |
|-----------|-----------|
| ArduPilot SITL | `SIM_WIND_SPD` (default 0), `SIM_WIND_DIR` (default 180), `SIM_WIND_TURB` (default 0), `SIM_WIND_TC` (default 5), `SIM_WIND_DIR_Z`, `SIM_WIND_T`, `SIM_WIND_T_ALT`, `SIM_WIND_T_COEF` |
| Gazebo | `WindEffects` system in the world file |
| JSON backend | Not supported by SITL's JSON backend; the physics code must apply wind itself |

## Missing Rotor Effects

A thrust proportional to ω² omits blade flapping, induced drag in forward flight and translational lift. gz-sim's motor model has only the rotor drag and rolling-moment terms. RotorPy, a Python quadrotor simulator, models these effects; it was not reviewed further.

## Related Concepts

- [Flight Simulation](flight-simulation.md) — section overview
- [Actuator and Power Models](actuator-power-models.md) — rotor thrust and torque constants
- [CFD Tooling](../cad-tooling/cfd-tooling.md) — OpenFOAM runs that supply duct factors
- [Aero Design Tools](../cad-tooling/aero-design-tools.md) — AeroSandbox, OpenVSP and propeller codes
- [Fan Shroud Simulation Investigation](../builds/shroud-simulation.md) — the shroud pipeline
- [EKF & Navigation](../flight-controller-software/ardupilot/ekf-navigation.md) — the EKF drag parameters

## Sources

- [ArduPilot SIM_Frame.cpp](https://github.com/ArduPilot/ardupilot/blob/master/libraries/SITL/SIM_Frame.cpp) — 2026-11-29
- [ArduPilot freestyle.json frame model](https://github.com/ArduPilot/ardupilot/blob/master/Tools/autotest/models/freestyle.json) — 2026-11-29
- [ArduPilot SITL.cpp](https://github.com/ArduPilot/ardupilot/blob/master/libraries/SITL/SITL.cpp) — 2026-11-29
- [gz-sim LiftDrag.hh](https://github.com/gazebosim/gz-sim/blob/gz-sim8/src/systems/lift_drag/LiftDrag.hh) — 2026-11-29
- [gz-sim AdvancedLiftDrag.hh](https://github.com/gazebosim/gz-sim/blob/gz-sim8/src/systems/advanced_lift_drag/AdvancedLiftDrag.hh) — 2026-11-29
- [gz-sim WindEffects](https://gazebosim.org/api/sim/8/classgz_1_1sim_1_1systems_1_1WindEffects.html) — 2026-11-29
- [PX4 AVL automation tool](https://docs.px4.io/main/en/sim_gazebo_gz/tools_avl_automation) — 2026-11-29
- [ArduPilot SIM_JSON.cpp](https://github.com/ArduPilot/ardupilot/blob/master/libraries/SITL/SIM_JSON.cpp) — 2026-11-29
- [Ducted propellers in ground effect, Politecnico di Torino thesis](https://webthesis.biblio.polito.it/38532/1/tesi.pdf) — 2026-11-29 (search result only)
- [RotorPy](https://github.com/Praful22/rotorpy) (dead link, 2026-12-23) — 2026-11-29 (not reviewed)

<!-- linted: 2026-12-27 -->
