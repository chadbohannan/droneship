# Validation

How to check a flight-simulation model against the real craft using thrust-stand data, flight logs, system identification and measured inertia, as of 2026-11-29.

## Overview

A simulation model ranks designs reliably only after it reproduces the existing craft. The [test-bench build](../builds/droneship-test-bench.md) is the reference: measure it, fly it, and tune the model until simulated and logged values agree. Then change one thing at a time in the model, such as the shroud.

Validation has three inputs: the propulsor on a thrust stand, mass properties on a pendulum, and the whole vehicle in flight logs. ArduPilot has no released tool that fits a simulation model to a flight log; a 2026 Google Summer of Code proposal plans one.

## Thrust Stand

A thrust stand measures thrust, torque, RPM, voltage and current for one motor, prop and ESC, with and without the shroud. These give `C_T`, `C_Q` and the duct thrust ratio (see [Actuator and Power Models](actuator-power-models.md)).

| Option | Notes |
|--------|-------|
| Tyto Robotics Series 1580 / 1585 | Commercial load-cell stands; CSV export; the 1580 works only with the RCbenchmark GUI. Tyto suggests recalibrating load cells if readings disagree by more than 15%. |
| DIY HX711 load-cell stand | Common Arduino approach. [iforce2d/thrustTester](https://github.com/iforce2d/thrustTester) (2016) has no license file, so reuse is not permitted. |

No maintained, licensed open-source stand design was found. Measure torque as well as thrust, since `momentConstant` needs it.

## Flight-Log Comparison

ArduPilot DataFlash logs hold the values to compare. Field names below were read from ArduPilot source.

| Metric | Log field | Use |
|--------|-----------|-----|
| Hover throttle | `CTUN.ThO` | Set `hoverThrOut` in the frame JSON and `MOT_THST_HOVER` |
| Current and voltage at hover | `BAT` message | Set `refCurrent`, `refVoltage`; `BAT.Res` sets `refBatRes` |
| Flight time | `BAT` | Compare simulated and real endurance |
| Rate step response | `RATE.RDes`, `RATE.R`, `RATE.ROut` (and `P`, `Y` equivalents) | Rise time and overshoot for the same PID gains |
| Vibration | `VIBE` | Not simulated; check on the real craft only |

For drag, fly a steady level pass at a known speed in calm air and record the tilt angle; these become `refSpd` and `refAngle`. A forum thread recommends setting `MOT_THST_HOVER` by hand from `CTUN.ThO` with `MOT_HOVER_LEARN` = 0 when hover throttle is very low. A [Lua script](https://discuss.ardupilot.org/t/automatic-mot-thst-expo-estimation-lua-script/100704) estimates `MOT_THST_EXPO` from flight data.

Log viewers: [UAV Log Viewer](https://ardupilot.org/copter/docs/common-uavlogviewer.html) (browser, plot.ardupilot.org), [MAVExplorer](https://ardupilot.org/dev/docs/using-mavexplorer-for-log-analysis.html) (part of MAVProxy), and PlotJuggler. For scripted comparison, read logs with [PyMAVLink](../programming/pymavlink.md); its generator is LGPL-3.0, and generated code is under separate terms. See [Logging](../flight-controller-software/ardupilot/logging.md).

## System Identification

ArduPilot's SystemID flight mode injects a frequency sweep (chirp) on a chosen axis and logs the response for offline model fitting.

| Parameter | Meaning | Range |
|-----------|---------|-------|
| `SID_AXIS` | Axis and injection point; 0 disables | 1–3 attitude, 7–9 rate, 10–13 mixer roll/pitch/yaw/thrust, 14–19 position and velocity |
| `SID_MAGNITUDE` | Sweep amplitude | Unit depends on the injection point |
| `SID_F_START_HZ`, `SID_F_STOP_HZ` | Sweep start and stop | 0.01–100 Hz |
| `SID_T_FADE_IN`, `SID_T_REC`, `SID_T_FADE_OUT` | Ramp-in, sweep length, ramp-out | 0–20 s, 0–255 s, 0–5 s |

The mode writes `SIDS` (sweep settings) once and `SIDD` (time, target, frequency, gyro and accelerometer on three axes) during the sweep, alongside `RATE`, `ATT` and PID messages. Eschmann, Albani and Loianno (IROS 2024) identify inertia, thrust and torque coefficients and a first-order motor delay from onboard data without a thrust stand.

> **Warning:** A SystemID sweep deliberately excites the vehicle. Fly it at a safe altitude with a pilot ready to switch modes.

## Measuring Inertia

A bifilar pendulum gives the moment of inertia about a vertical axis. Hang the craft from two parallel wires, twist it slightly, and time the oscillation:

```
J = m g d² T² / (16 π² L)
```

where `J` is the moment of inertia about the vertical axis through the centre of mass (kg·m²), `m` is the mass (kg), `g` is gravitational acceleration (m/s²), `d` is the distance between the wires (m), `T` is the oscillation period (s) and `L` is the wire length (m). Hang the craft in three orientations to get `Ixx`, `Iyy` and `Izz`, and compare with the CAD estimate from [Vehicle Modeling](vehicle-modeling.md). Time many periods and divide, since `J` scales with `T²`.

## Related Concepts

- [Flight Simulation](flight-simulation.md) — section overview
- [Actuator and Power Models](actuator-power-models.md) — constants the thrust stand supplies
- [Simulators](simulators.md) — the frame JSON these values go into
- [Logging](../flight-controller-software/ardupilot/logging.md) — DataFlash logs
- [PID Tuning](../flight-controller-software/ardupilot/pid-tuning.md) — rate controller response
- [Droneship Test-Bench Build](../builds/droneship-test-bench.md) — the reference craft

## Sources

- [ArduPilot Copter Log.cpp](https://github.com/ArduPilot/ardupilot/blob/master/ArduCopter/Log.cpp) — 2026-11-29
- [ArduPilot AC_AttitudeControl LogStructure.h](https://github.com/ArduPilot/ardupilot/blob/master/libraries/AC_AttitudeControl/LogStructure.h) — 2026-11-29
- [ArduPilot mode_systemid.cpp](https://github.com/ArduPilot/ardupilot/blob/master/ArduCopter/mode_systemid.cpp) — 2026-11-29
- [ArduPilot SystemID mode](https://ardupilot.org/copter/docs/common-systemid-mode.html) — 2026-11-29
- [ArduPilot SystemID operation](https://ardupilot.org/copter/docs/common-systemid-mode-operation.html) — 2026-11-29
- [Tyto Robotics Series 1580](https://www.tytorobotics.com/pages/series-1580-thrust-stand-dynamometer) — 2026-11-29
- [Tyto: measurement discrepancies](https://www.tytorobotics.com/blogs/testing-troubleshooting-guidelines/measurement-discrepancies) — 2026-11-29
- [iforce2d/thrustTester](https://github.com/iforce2d/thrustTester) — 2026-11-29
- [ArduPilot forum: MOT_THST_HOVER](https://discuss.ardupilot.org/t/numerical-value-of-mot-thst-hover/70146) — 2026-11-29
- [ArduPilot forum: MOT_THST_EXPO Lua script](https://discuss.ardupilot.org/t/automatic-mot-thst-expo-estimation-lua-script/100704) — 2026-11-29
- [ArduPilot forum: GSoC 2026 SITL model generation proposal](https://discuss.ardupilot.org/t/gsoc-2026-proposal-sitl-model-generation-from-flight-data/142963) — 2026-11-29
- [UAV Log Viewer](https://ardupilot.org/copter/docs/common-uavlogviewer.html) — 2026-11-29
- [MAVExplorer](https://ardupilot.org/dev/docs/using-mavexplorer-for-log-analysis.html) — 2026-11-29
- [Eschmann et al., arXiv:2404.07837](https://arxiv.org/abs/2404.07837) — 2026-11-29
- [Bifilar pendulum, arXiv:2105.14231](https://arxiv.org/pdf/2105.14231) — 2026-11-29
- [MicroCART: measuring moment of inertia](https://git.ece.iastate.edu/danc/MicroCART/-/raw/b08fdbc769db8f7c83c22ec9d303eb242af0bb17/controls/parameterIdentification/MeasuringMomentOfInertia.md) (link unreachable, 2026-12-27) — 2026-11-29

<!-- linted: 2026-12-27 -->
