# Drone Wiki Index

## Builds
- [Droneship Test-Bench Build](wiki/articles/builds/droneship-test-bench.md) — As-built Navio2 Quad X hardware, prop and shroud data, derived values, and open tasks
- [Fan Shroud Simulation Investigation](wiki/articles/builds/shroud-simulation.md) — Shroud analysis, why the build uses ducted props, simulation pipeline and its validation against Pereira (2008), duct comparisons and length sweep
- [Bicopter Airframe](wiki/articles/builds/bicopter-airframe.md) — The two-rotor tilting craft: its current state, choices, mass, tilt servo, reach, airflow, material and printability
- [Bicopter Under Its Balloon](wiki/articles/builds/bicopter-balloon-flight.md) — Holding position indoors, buoyancy, what the position sensor must do, and landing after a burst
- [Bicopter Frame and Landing Loads](wiki/articles/builds/bicopter-frame.md) — Strength of the pods, joints, bulkheads, battery bay and wire feet, and what fails first
- [Duct Arm](wiki/articles/builds/duct-arm.md) — Shaping the arm that carries the motor across the duct: the chosen 5.4 × 19 mm untilted section inside the duct, what it saves, the motor wires inside it and down through the tilt shaft, and how it leans the jet
- [Duct Arm Studies](wiki/articles/builds/duct-arm-studies.md) — The evidence behind that arm: published low-speed measurements, sections behind moving blades, why no tilt is best, and the first arms solved in 3D

## CAD Tooling
- [Agent Design Loop](wiki/articles/cad-tooling/agent-design-loop.md) — Start here: the iterative development phase (geometry → mesh → CFD/FEM → report), design freeze, then manufacturing; feedback design, optimizers, and published work
- [Agentic CAD Tooling](wiki/articles/cad-tooling/agentic-cad-landscape.md) — Survey of AI-agent CAD projects and AI-native CAD apps (SolidCraft, vcad, Sculta unevaluated, and others), checked for license, Linux install, and STEP/STL export
- [Aero Design Tools](wiki/articles/cad-tooling/aero-design-tools.md) — AeroSandbox, OpenVSP, DFDC, XROTOR, QPROP, and DuctAPE.jl for fast sizing and prop/duct design
- [Meshing](wiki/articles/cad-tooling/meshing.md) — Gmsh, OpenFOAM meshers, meshio, and geometry checks (trimesh, ADMesh) with a check sequence for agent loops
- [CFD Tooling](wiki/articles/cad-tooling/cfd-tooling.md) — OpenFOAM editions and actuator disks, Foam-Agent and other agent systems, MCP servers, foamlib, SU2, DUST, and vortex shedding from a strut
- [FEM Solvers](wiki/articles/cad-tooling/fem-solvers.md) — Elmer, FEniCSx, deal.II, MFEM, and others: license, Linux packaging, community, and agent integrations
- [OpenCASCADE](wiki/articles/cad-tooling/opencascade.md) — The open-source B-rep geometry kernel under many CAD tools
- [FreeCAD](wiki/articles/cad-tooling/freecad.md) — Parametric CAD with a CalculiX FEM workbench that shows stress on the 3D model; install routes and MCP servers
- [ParaView](wiki/articles/cad-tooling/paraview.md) — Open-source 3D visualization of FEM results; CalculiX conversion, headless rendering, and its MCP server
- [OpenSCAD and SolidCraft for Agents](wiki/articles/cad-tooling/openscad-vs-solidcraft.md) — Which geometry source suits an agent's analysis loop, from modelling the shroud mount in both
- [Design Iteration Reports](wiki/articles/cad-tooling/design-iteration-reports.md) — The project's report tools: locked criteria, FEM and CFD runs, figures, and a PDF for human review; how to run an iteration
- [Design Iteration Store](wiki/articles/cad-tooling/design-iteration-store.md) — Start here for the part-development process: steps, working rules, what the tools caught, and a map of the four pages below
- [Lessons from Developing Parts](wiki/articles/cad-tooling/part-development-lessons.md) — Cases behind the working rules: searches, checks, faults and simulated flights
- [Iteration Reports and Web View](wiki/articles/cad-tooling/iteration-web-view.md) — What a report shows and why, its pictures and animations, navigation, badges and page speed
- [Iteration Runs](wiki/articles/cad-tooling/iteration-runs.md) — When a result counts as evidence, the step cache, faults and ranges, the database and the job scheduler
- [Assemblies and Catalogue](wiki/articles/cad-tooling/craft-assemblies.md) — How parts are pinned to the assembly built from them, and the one list of physical items
- [Visualization and Reporting](wiki/articles/cad-tooling/visualization-reporting.md) — Headless stress and flow renders with ccx2paraview and PyVista, `.frd` readers, and report format
- [Fabrication Tooling](wiki/articles/cad-tooling/fabrication-tooling.md) — The manufacturing phase after design freeze: slicer CLIs, printer MCP servers and their safety limits, printability checks; plus FDM and carbon-plate material data

## Flight Simulation
- [Flight Simulation](wiki/articles/flight-simulation/flight-simulation.md) — Start here: flying a model of the assembled craft in ArduPilot SITL; workflow, recommended path and limits
- [Vehicle Modeling](wiki/articles/flight-simulation/vehicle-modeling.md) — CAD assembly to simulator model: mass properties from build123d, exporters, SDF pitfalls, the Iris template
- [Actuator and Power Models](wiki/articles/flight-simulation/actuator-power-models.md) — ArduPilotPlugin channel mapping, Gazebo motor constants from prop data, servos, battery routes
- [Aerodynamic Coefficients](wiki/articles/flight-simulation/aero-coefficients.md) — Body drag, lift-drag systems, shroud thrust factor, wind, and missing rotor effects
- [Simulators](wiki/articles/flight-simulation/simulators.md) — Gazebo Harmonic, built-in frame JSON, JSBSim, Webots, Isaac Sim and others; the SITL JSON interface
- [Validation](wiki/articles/flight-simulation/validation.md) — Thrust stands, flight-log comparison, SystemID mode, and bifilar-pendulum inertia

## Airframes
- [Airframes](wiki/articles/airframes/airframes.md) — Frame classes, materials, construction types, and size conventions
- [Rotor Configurations](wiki/articles/airframes/rotor-configurations.md) — Motor count, quadcopter geometry layouts, spin direction, and tradeoffs
- [Bicopter Design](wiki/articles/airframes/bicopter-design.md) — Hover power against mass, tilt-axis height, gyroscopic joint loads, servo selection, and adding a balloon
- [Bearings for Tilt Joints](wiki/articles/airframes/bearings-for-tilt-joints.md) — Why the bicopter's printed shaft runs in glued 6701 ball bearings; other bearings from MR84 to polymer xiros; how friction becomes servo dead band (μ·r decides), bushing options from printed ABS to iglide, PTFE and bronze, with friction data and availability

## Propulsion
- [Brushless Motors](wiki/articles/propulsion/motors.md) — KV rating, stator sizing, frame-to-motor matching, construction details, selection workflow
- [Propellers](wiki/articles/propulsion/propellers.md) — Notation, diameter/pitch/blade count tradeoffs, materials, mounting, selection by use case
- [Propulsion System Design](wiki/articles/propulsion/propulsion-system-design.md) — Thrust-to-weight calculation, system matching workflow, reference configurations
- [ESC — Electronic Speed Controller](wiki/articles/propulsion/esc.md) — Protocols, firmware, bidirectional DSHOT, calibration

## Flight Controller Software

- [Vibration, Filtering, and Tuning](wiki/articles/flight-controller-software/vibration-filtering-and-tuning.md) — Noise bands, filter types (LPF, notch, RPM), spectral analysis, firmware params

### ArduPilot
- [ArduPilot](wiki/articles/flight-controller-software/ardupilot.md) — Overview, history, firmware variants, comparison table, and **full article map**

  **Setup** · [First Flight](wiki/articles/flight-controller-software/ardupilot/first-flight.md) · [Arming & Pre-Flight](wiki/articles/flight-controller-software/ardupilot/arming-preflight.md) · [Parameters](wiki/articles/flight-controller-software/ardupilot/parameters.md) · [GCS](wiki/articles/flight-controller-software/ardupilot/gcs.md)

  **Flight** · [Flight Modes](wiki/articles/flight-controller-software/ardupilot/flight-modes.md) · [EKF & Navigation](wiki/articles/flight-controller-software/ardupilot/ekf-navigation.md) · [GPS/GNSS](wiki/articles/flight-controller-software/ardupilot/gps-gnss.md) · [Optical Flow](wiki/articles/flight-controller-software/ardupilot/optical-flow.md) · [Failsafes](wiki/articles/flight-controller-software/ardupilot/failsafes.md) · [Geofence](wiki/articles/flight-controller-software/ardupilot/geofence.md) · [Missions](wiki/articles/flight-controller-software/ardupilot/mission-planning.md) · [Follow Mode](wiki/articles/flight-controller-software/ardupilot/follow.md) · [Surface Tracking](wiki/articles/flight-controller-software/ardupilot/surface-tracking.md) · [QuadPlane (VTOL)](wiki/articles/flight-controller-software/ardupilot/quadplane.md) · [Helicopter (TradHeli)](wiki/articles/flight-controller-software/ardupilot/helicopter.md) · [Object Avoidance](wiki/articles/flight-controller-software/ardupilot/object-avoidance.md) · [Camera Control](wiki/articles/flight-controller-software/ardupilot/camera.md)

  **Tuning** · [PID Tuning](wiki/articles/flight-controller-software/ardupilot/pid-tuning.md) · [Motor Mixing](wiki/articles/flight-controller-software/ardupilot/motor-mixing.md) · [Logging](wiki/articles/flight-controller-software/ardupilot/logging.md) · [Power Monitor](wiki/articles/flight-controller-software/ardupilot/power-monitoring.md)

  **Sensors** · [Sensors](wiki/articles/flight-controller-software/ardupilot/sensors.md) · [CAN/DroneCAN](wiki/articles/flight-controller-software/ardupilot/can-dronecan.md) · [RC Systems](wiki/articles/flight-controller-software/ardupilot/rc-systems.md) · [Telemetry Radios](wiki/articles/flight-controller-software/ardupilot/telemetry-radios.md) · [ADS-B](wiki/articles/flight-controller-software/ardupilot/adsb.md)

  **Connectivity** · [MAVLink](wiki/articles/flight-controller-software/ardupilot/mavlink.md) · [MAVProxy](wiki/articles/flight-controller-software/ardupilot/mavproxy.md) · [Companion Computers](wiki/articles/flight-controller-software/ardupilot/companion-computers.md) · [Lua Scripting](wiki/articles/flight-controller-software/ardupilot/lua-scripting.md)

  **Internals** · [Architecture](wiki/articles/flight-controller-software/ardupilot/architecture.md) · [AP_HAL](wiki/articles/flight-controller-software/ardupilot/ap-hal.md) · [Hardware](wiki/articles/flight-controller-software/ardupilot/hardware.md) · [Build System](wiki/articles/flight-controller-software/ardupilot/build-system.md) · [Custom Firmware](wiki/articles/flight-controller-software/ardupilot/custom-firmware.md) · [SITL](wiki/articles/flight-controller-software/ardupilot/sitl.md) · [Gazebo SITL](wiki/articles/flight-controller-software/ardupilot/gazebo-sitl.md)

## Flight Controller Hardware

### Navio2
- [Navio2](wiki/articles/flight-controller-hardware/navio2/navio2.md) — Emlid autopilot HAT for Raspberry Pi running ArduPilot on Linux
- [Navio2 Hardware Setup](wiki/articles/flight-controller-hardware/navio2/hardware-setup.md) — Assembly, wiring, servo rail pinout, connector reference
- [Navio2 Dual IMU (MPU9250 + LSM9DS1)](wiki/articles/flight-controller-hardware/navio2/imu.md) — Redundant 9-DOF IMU pair on dual SPI buses
- [Navio2 AHRS](wiki/articles/flight-controller-hardware/navio2/ahrs.md) — Mahony complementary filter fusing IMU + magnetometer into roll/pitch/yaw
- [Navio2 GNSS Receiver](wiki/articles/flight-controller-hardware/navio2/gnss.md) — Multi-constellation u-blox receiver (GPS/GLONASS/BeiDou/Galileo)
- [Navio2 Barometer (MS5611)](wiki/articles/flight-controller-hardware/navio2/barometer.md) — High-resolution pressure sensor, UV sensitivity, I2C isolation
- [Navio2 ADC](wiki/articles/flight-controller-hardware/navio2/adc.md) — 6-channel ADC: board/servo rail voltage, power module V/I, two general-purpose inputs
- [Navio2 RGB LED](wiki/articles/flight-controller-hardware/navio2/led.md) — sysfs-controlled RGB LED; ArduPilot status patterns and user API
- [Navio2 PWM Output](wiki/articles/flight-controller-hardware/navio2/pwm-output.md) — 14-channel 5 V servo rail driven by onboard co-processor
- [Navio2 RC Input (PPM/SBUS)](wiki/articles/flight-controller-hardware/navio2/rc-input.md) — Co-processor RC decoding for PPM and SBUS receivers
- [Navio2 Power System](wiki/articles/flight-controller-hardware/navio2/power-system.md) — Triple-redundant power, power module specs, servo rail BEC requirement
- [Navio2 ArduPilot Configuration](wiki/articles/flight-controller-hardware/navio2/ardupilot-configuration.md) — Systemd service, UDP GCS, Navio2-specific parameters, relay/GPIO mapping
- [Navio2 Emlid Raspbian OS](wiki/articles/flight-controller-hardware/navio2/raspbian-emlid.md) — Custom Linux image with ArduPilot, ROS, and Navio2 kernel drivers
- [emlidtool](wiki/articles/flight-controller-hardware/navio2/emlidtool.md) — CLI for system diagnostics, vehicle selection, and RCIO firmware management
- [Navio2 RCIO Co-Processor](wiki/articles/flight-controller-hardware/navio2/rcio.md) — Kernel modules, sysfs map, ADC channels, PWM watchdog, firmware update, troubleshooting
- [Navio2 SITL](wiki/articles/flight-controller-hardware/navio2/navio2-sitl.md) — x86 and native RPi SITL, GCS connection, parameter parity, Gazebo integration

## GNSS
- [RTK GPS](wiki/articles/gnss/rtk-gps.md) — Centimetre-level positioning: Fix/Float/Single statuses, base/rover setup, ArduPilot integration
- [PPK — Post-Processed Kinematic](wiki/articles/gnss/ppk.md) — Post-flight log processing for UAV mapping; hot-shoe sync, RTKLIB workflow
- [Emlid Reach M+ and M2](wiki/articles/gnss/reach-m.md) — UAV GNSS rover modules: specs, connectors, antenna placement, radio wiring

## Radio Systems
*(empty)*

## FPV Systems
*(empty)*

## Power Systems
- [Battery](wiki/articles/power-systems/battery.md) — LiPo/Li-Ion chemistry, C-rating, cell config, charging, failure modes

## Programming
- [DroneKit-Python](wiki/articles/programming/dronekit.md) — Python MAVLink library: telemetry, Guided mode commands, mission upload
- [MAVSDK](wiki/articles/programming/mavsdk.md) — Modern multi-language MAVLink SDK: plugins, async patterns, offboard control
- [PyMAVLink](wiki/articles/programming/pymavlink.md) — Low-level MAVLink parser/generator underlying DroneKit and MAVProxy
- [ROS and ROS2 Integration](wiki/articles/programming/ros-integration.md) — MAVROS, ardupilot_ros, sensor topics, setpoint control, CV pipelines
- [Navio2 ROS and MAVROS](wiki/articles/programming/navio2-ros.md) — Running ROS with MAVROS on Navio2's Raspberry Pi
- [Navio2 Python and C++ Programming](wiki/articles/programming/navio2-python.md) — Direct sensor access via Emlid's open-source libraries

## Maintenance
*(empty)*

## Regulations
*(empty)*

## Glossary
- [Glossary](wiki/articles/glossary/glossary.md) — Definitions of abbreviations and technical terms: GNSS/RTK, flight controllers, propulsion, protocols, and more
