# Flight Simulation

How to fly a model of the assembled craft, with its motors, servos, battery and real flight-controller firmware, in a simulated environment before building it, as of 2026-11-29.

## Overview

Flight simulation tests the whole assembly, where [CFD and FEM](../cad-tooling/agent-design-loop.md) test single parts. ArduPilot's software-in-the-loop (SITL) build runs the same firmware and parameters that fly on the Navio2 against a physics model of the vehicle. The physics model supplies simulated IMU, GPS and barometer readings, and the firmware's motor and servo outputs drive the model. See [SITL](../flight-controller-software/ardupilot/sitl.md) for running ArduPilot itself.

The physics model is a rigid-body model with actuator and aerodynamic coefficients. It does not run CFD while flying. Duct effects, prop wash on the arms and ground effect are only as good as the coefficients supplied from offline CFD, low-fidelity codes or a thrust stand.

Flight simulation fits in the development phase, after part-level CFD and FEM and before the design-freeze review. Its outputs (hover throttle, current at hover, flight time, step response, behaviour with a failed motor) become further scores for the [agent design loop](../cad-tooling/agent-design-loop.md).

## Workflow

| Step | Work | Article |
|------|------|---------|
| 1. Vehicle model | Mass, centre of mass and inertia from CAD; links, joints and sensor mounts in a model file | [Vehicle Modeling](vehicle-modeling.md) |
| 2. Actuators and power | Motor and prop thrust and torque constants, motor lag, servo limits, battery | [Actuator and Power Models](actuator-power-models.md) |
| 3. Aerodynamics | Body drag, lift surfaces, duct thrust factor, wind | [Aerodynamic Coefficients](aero-coefficients.md) |
| 4. Simulator | ArduPilot SITL with a physics backend | [Simulators](simulators.md) |
| 5. Validation | Match the model to thrust-stand data and real flight logs | [Validation](validation.md) |

## What This Project Runs

The [bicopter](../builds/bicopter-airframe.md) flies in ArduPilot SITL through its JSON interface: SITL sends servo and motor outputs to a Python physics model in [`sim/bicopter/`](../../../../sim/bicopter/README.md), which returns the craft's motion. Mass, centre of mass and inertia come from the SolidCraft parts through `CAD/bicopter/craft.py`. The model has the rotors' and servos' lag, sensor errors, wind and the balloon, which the built-in model and Gazebo's example craft lack. Each complete airframe's report rests on its flights. No thrust-stand or flight data has been compared with it yet, so step 5 is open.

## Recommended Path for a Multicopter

This path was written for the test-bench quad, before the bicopter's model existed. None of its steps has been run.


1. **Start with ArduPilot's built-in multicopter model.** It needs nothing beyond SITL, runs headless and faster than real time, and takes a JSON frame file with mass, inertia, hover throttle, battery and drag. Its reference values come from a real flight log, so it doubles as the first validation target.
2. **Move to Gazebo Harmonic with the `ardupilot_gazebo` plugin** for the assembly with servos, sensor placement or cameras. Gazebo Harmonic is the long-term-support release for Ubuntu 24.04. Generate its model file from the CAD parts by script, since no exporter reads STEP and computes inertia.
3. **Calibrate both against the real craft** with a thrust stand and the test-bench flight logs before trusting design comparisons.

Neither Gazebo nor the `ardupilot_gazebo` plugin is installed on this machine.

## Limits

- No ducted-fan or ground-effect model was found in Gazebo or ArduPilot SITL. The duct is represented by scaling motor thrust and torque constants, which is an assumption.
- With Gazebo, ArduPilot does not see battery sag from Gazebo's battery model; the plugin sends no voltage or current.
- Vibration is not simulated, so vibration-related tuning still needs real flights.
- Blade flapping and translational lift are not modelled by the Gazebo motor model.

## Related Concepts

- [Vehicle Modeling](vehicle-modeling.md) — CAD assembly to simulator model
- [Actuator and Power Models](actuator-power-models.md) — motors, ESCs, servos and battery
- [Aerodynamic Coefficients](aero-coefficients.md) — drag, lift and duct factors
- [Simulators](simulators.md) — simulator comparison and the JSON interface
- [Validation](validation.md) — thrust stands, flight logs and system identification
- [SITL](../flight-controller-software/ardupilot/sitl.md) — running ArduPilot in simulation
- [Gazebo SITL](../flight-controller-software/ardupilot/gazebo-sitl.md) — launching Gazebo with ArduPilot
- [QuadPlane (VTOL)](../flight-controller-software/ardupilot/quadplane.md) — tiltrotor support and its built-in SITL frames
- [Agent Design Loop](../cad-tooling/agent-design-loop.md) — the development phase this feeds
- [Droneship Test-Bench Build](../builds/droneship-test-bench.md) — the craft to model

## Sources

- [ArduPilot: SITL with Gazebo](https://ardupilot.org/dev/docs/sitl-with-gazebo.html) — 2026-11-29
- [Gazebo Harmonic install on Ubuntu](https://gazebosim.org/docs/harmonic/install_ubuntu) — 2026-11-29
- [ArduPilot SIM_Frame.cpp](https://github.com/ArduPilot/ardupilot/blob/master/libraries/SITL/SIM_Frame.cpp) — 2026-11-29
- [ArduPilot/ardupilot_gazebo](https://github.com/ArduPilot/ardupilot_gazebo) — 2026-11-29

<!-- linted: 2026-12-27 -->
