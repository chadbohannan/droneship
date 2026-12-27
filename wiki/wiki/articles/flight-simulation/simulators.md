# Simulators

A comparison of physics simulators that can run ArduPilot SITL on Ubuntu 24.04 x86_64, and ArduPilot's JSON interface for connecting any physics code, as of 2026-11-29.

## Overview

ArduPilot SITL separates the firmware from the physics. A backend, selected with `sim_vehicle.py -f <frame>`, receives motor and servo outputs and returns sensor data. Backends range from ArduPilot's own built-in models to full 3D simulators with cameras.

For agent-driven testing, the backend should run headless and faster than real time. In lockstep mode SITL waits for each physics step, so a fast physics backend speeds up the whole simulation.

## Comparison

Licenses, stars and last push are from the GitHub API unless noted. "Not in apt" means no candidate in this machine's apt index.

| Simulator | License | ArduPilot route | Linux install | GPU | Fit |
|-----------|---------|-----------------|---------------|-----|-----|
| ArduPilot built-in models | GPL-3.0 | `-f quad`, or `-f quad:<file>.json` for a custom frame | Part of SITL | None | Fast, headless; whole-vehicle performance |
| [Gazebo Harmonic](https://gazebosim.org) (gz-sim) | Apache-2.0 | `-f gazebo-iris --model JSON` with the `ardupilot_gazebo` plugin | `gz-harmonic` from packages.osrfoundation.org; not in apt | Not required for physics | Assembly with joints, servos, sensors and cameras; LTS until May 2029 |
| [JSBSim](https://github.com/JSBSim-Team/jsbsim) | LGPL-2.1 | `-f jsbsim`, ArduPlane only | Built from source by ArduPilot tooling; not in apt | None | Fixed-wing aerodynamics with tables |
| [Webots](https://github.com/cyberbotics/webots) | Apache-2.0 | `--model webots-python`, Webots 2023a or later | .deb from Cyberbotics; not in apt | OpenGL (unverified) | GUI-first robot simulator |
| Isaac Sim with [Pegasus Simulator](https://github.com/PegasusSimulator/PegasusSimulator) | Pegasus BSD-3; Isaac Sim under NVIDIA's license | Pegasus ArduPilot interface marked experimental | NVIDIA installer | RTX 4080 16 GB minimum | Best camera and sensor rendering |
| [MuJoCo](https://github.com/google-deepmind/mujoco) | Apache-2.0 | No bridge found; would use the JSON interface | `pip install mujoco` | Not required (unverified) | Fast headless rigid-body physics |
| [Genesis](https://github.com/Genesis-Embodied-AI/Genesis) | Apache-2.0 | No bridge found | pip | Recommended (unverified) | GPU-parallel physics |
| FlightGear | GPL-2.0 | Visualisation for fixed-wing | apt 2020.3.18 (old) | Modest | Not for multirotor physics |
| RealFlight | Commercial | `-f flightaxis:<ip>` | Windows only | Windows | Not usable on Linux |
| X-Plane | Commercial | `-f xplane` | Commercial installer | Yes | Fixed-wing focus |

Microsoft AirSim is archived according to Microsoft, although the GitHub repository is not flagged as archived. Its forks (Cosys-AirSim, Project AirSim) need Unreal Engine and have no documented ArduPilot route; they were not reviewed further. Flightmare was last pushed in 2024 and has no ArduPilot route.

## Recommendation

For a craft the built-in frames do not cover, write a physics model behind SITL's JSON interface. The [bicopter](../builds/bicopter-airframe.md) does this, in [`sim/bicopter/`](../../../../sim/bicopter/README.md), and it is the only route run in this project. For an ordinary multicopter:

1. Use ArduPilot's built-in multicopter model with a custom frame JSON for whole-vehicle performance numbers. It needs no extra install.
2. Use Gazebo Harmonic for the assembly with servos and sensor placement. ArduPilot supports only Gazebo Garden and Harmonic, and Harmonic is the LTS release for Ubuntu 24.04.

Install Gazebo Harmonic from the OSRF apt repository following the [Gazebo install guide](https://gazebosim.org/docs/harmonic/install_ubuntu), then build `ardupilot_gazebo` with `GZ_VERSION=harmonic` as in [Gazebo SITL](../flight-controller-software/ardupilot/gazebo-sitl.md). Neither is installed here.

## Built-In Frame JSON

The built-in model loads a JSON file when the frame string contains a colon and ends in `.json`. The path is tried as given, then as `@ROMFS/models/<name>`. Keys read by `SIM_Frame.cpp`:

| Key | Unit | Meaning |
|-----|------|---------|
| `mass` | kg | Total vehicle mass |
| `diagonal_size` | m | Motor-to-motor diameter; used to estimate inertia when none is given |
| `moment_inertia` | kg·m² | Diagonal inertia `[Ixx, Iyy, Izz]`; note the key is not `moment_of_inertia` |
| `refSpd`, `refAngle` | m/s, degrees | Steady level flight used to set drag |
| `refVoltage`, `refCurrent`, `refAlt`, `refTempC` | V, A, m AMSL, °C | Conditions of the reference flight (`refTempC` unused) |
| `refBatRes` | Ω | Battery resistance, from `BAT.Res` in a log |
| `maxVoltage`, `battCapacityAh` | V, Ah | Full pack voltage; capacity (0 = unlimited) |
| `hoverThrOut` | 0–1 | `CTUN.ThO` at hover |
| `propExpo` | — | `MOT_THST_EXPO` |
| `refRotRate` | deg/s | Approximate maximum yaw rate |
| `pwmMin`, `pwmMax`, `spin_min`, `spin_max` | µs, 0–1 | `MOT_PWM_*` and `MOT_SPIN_*` from the reference vehicle |
| `slew_max` | — | Maximum motor slew rate; 0 disables |
| `disc_area` | m² | Total effective rotor disc area |
| `mdrag_coef`, `bbdrag_coef` | — | Momentum and bluff-body drag (see [Aerodynamic Coefficients](aero-coefficients.md)) |
| `num_motors` | — | Checked against the frame template |

Values for keys stored as `SIM_FRM_*` parameters become those parameters' defaults. [`Tools/autotest/models/freestyle.json`](https://github.com/ArduPilot/ardupilot/blob/master/Tools/autotest/models/freestyle.json) is a commented example for a 5-inch quad. Only the diagonal of the inertia tensor is used.

## JSON Interface

Any physics code can drive SITL over UDP with the JSON backend (`-f JSON:<ip>`). Read from `libraries/SITL/SIM_JSON.cpp` and `SIM_JSON.h`.

- SITL sends binary packets of servo PWM values (frame rate, frame count, 16 or 32 channels) to port 9002 by default.
- The physics code replies with one JSON object per line, ending in `\n`.
- Required keys: `timestamp` (s), `imu.gyro` (rad/s), `imu.accel_body` (m/s²), `velocity` (m/s), and either `position` or `latitude`, `longitude`, `altitude`, plus `attitude` (Euler angles) or `quaternion`.
- Optional keys: `rng_1` … `rng_6`, `rc.rc_1` … `rc.rc_12`, `airspeed`, `velocity_wind`, `windvane.direction`, `windvane.speed`, `battery.voltage`, `battery.current`, `no_lockstep`, `no_time_sync`.
- In lockstep (the default) SITL blocks until the next sensor packet. With `no_lockstep`, it waits up to 100 ms and then advances one loop period.
- The parser skips exactly two characters after each key name, so write compact JSON with no space after the colon. In Python, use `json.dumps(obj, separators=(',', ':'))`.
- SITL's JSON backend does not apply wind.

## Related Concepts

- [Flight Simulation](flight-simulation.md) — section overview
- [SITL](../flight-controller-software/ardupilot/sitl.md) — `sim_vehicle.py`, failure injection and autotest
- [Gazebo SITL](../flight-controller-software/ardupilot/gazebo-sitl.md) — Gazebo install and launch
- [Vehicle Modeling](vehicle-modeling.md) — the model files these load
- [Validation](validation.md) — setting frame JSON values from logs

## Sources

- [Gazebo Harmonic install on Ubuntu](https://gazebosim.org/docs/harmonic/install_ubuntu) — 2026-11-29
- [ArduPilot: SITL with Gazebo](https://ardupilot.org/dev/docs/sitl-with-gazebo.html) — 2026-11-29
- [ArduPilot: SITL with JSON](https://ardupilot.org/dev/docs/sitl-with-JSON.html) — 2026-11-29
- [ArduPilot SIM_JSON.cpp](https://github.com/ArduPilot/ardupilot/blob/master/libraries/SITL/SIM_JSON.cpp) — 2026-11-29
- [ArduPilot SIM_JSON.h](https://github.com/ArduPilot/ardupilot/blob/master/libraries/SITL/SIM_JSON.h) — 2026-11-29
- [ArduPilot SIM_Frame.cpp](https://github.com/ArduPilot/ardupilot/blob/master/libraries/SITL/SIM_Frame.cpp) — 2026-11-29
- [ArduPilot SIM_Frame.h](https://github.com/ArduPilot/ardupilot/blob/master/libraries/SITL/SIM_Frame.h) — 2026-11-29
- [ArduPilot: SITL with JSBSim](https://ardupilot.org/dev/docs/sitl-with-jsbsim.html) — 2026-11-29
- [ArduPilot: SITL with Webots](https://ardupilot.org/dev/docs/sitl-with-webots-python.html) — 2026-11-29
- [ArduPilot: SITL with RealFlight](https://ardupilot.org/dev/docs/sitl-with-realflight.html) — 2026-11-29
- [ArduPilot: SITL with X-Plane](https://ardupilot.org/dev/docs/sitl-with-xplane.html) — 2026-11-29
- [Isaac Sim requirements](https://docs.isaacsim.omniverse.nvidia.com/latest/installation/requirements.html) — 2026-11-29
- [PegasusSimulator/PegasusSimulator](https://github.com/PegasusSimulator/PegasusSimulator) — 2026-11-29
- [Microsoft Aerial Informatics and Robotics Platform](https://www.microsoft.com/en-us/research/project/aerial-informatics-robotics-platform) — 2026-11-29
- [microsoft/AirSim](https://github.com/microsoft/AirSim) — 2026-11-29
- [Cosys-Lab/Cosys-AirSim](https://github.com/Cosys-Lab/Cosys-AirSim) — 2026-11-29
- [google-deepmind/mujoco](https://github.com/google-deepmind/mujoco) — 2026-11-29
- [Genesis-Embodied-AI/Genesis](https://github.com/Genesis-Embodied-AI/Genesis) — 2026-11-29
- [cyberbotics/webots](https://github.com/cyberbotics/webots) — 2026-11-29
- [JSBSim-Team/jsbsim](https://github.com/JSBSim-Team/jsbsim) — 2026-11-29
- [FlightGear download](https://www.flightgear.org/download/) — 2026-11-29
- [uzh-rpg/flightmare](https://github.com/uzh-rpg/flightmare) — 2026-11-29

<!-- linted: 2026-12-27 -->
