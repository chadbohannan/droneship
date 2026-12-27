# Vehicle Modeling

How to turn the CAD assembly into a flight-simulator vehicle model: mass properties, links, joints and the model file, as of 2026-11-29.

## Overview

A flight simulator treats the craft as rigid bodies (links) connected by joints. Each link needs a mass, a centre of mass and a 3×3 inertia tensor in kilograms and metres. Props are continuous joints, servos are revolute joints, and the flight controller's IMU is a sensor attached to the main body.

Gazebo uses the Simulation Description Format (SDF); ROS tools use the Unified Robot Description Format (URDF). ArduPilot's built-in multicopter model needs much less: total mass, a diagonal inertia, motor positions and thrust directions (see [Simulators](simulators.md)).

## CAD Exporters

No exporter reviewed reads a STEP file and computes mass properties from it. All export from a running CAD session. Licenses, stars and last push are from the GitHub API.

| Tool | License | Stars | Last push | CAD | Notes |
|------|---------|-------|-----------|-----|-------|
| [RobotCAD](https://github.com/drfenixion/freecad.robotcad) | LGPL-2.1 | 467 | 2026-10-29 | FreeCAD | ROS 2 focused; xacro and URDF output; inertia computation unverified |
| [CROSS](https://github.com/galou/freecad.cross) | LGPL-2.1 | 165 | 2026-11-11 | FreeCAD | Parent of RobotCAD |
| [onshape-to-robot](https://github.com/Rhoban/onshape-to-robot) | MIT | 652 | 2026-11-27 | Onshape | SDF or URDF; needs an Onshape cloud account |
| [fusion2urdf](https://github.com/syuntoku14/fusion2urdf) | MIT | 771 | 2025-03-18 | Fusion 360 | Proprietary CAD, not native on Linux; reported centre-of-mass bugs fixed in a fork |
| [freecad_to_gazebo](https://github.com/Dave-Elec/freecad_to_gazebo) | GPL-3.0 | 43 | 2020-09-09 | FreeCAD | Stale; needs the A2plus workbench |

No exporter for build123d or CadQuery was found.

## Recommended Route: Script the Model

Compute mass properties from the CAD parts and write the simulator's model from a script. This keeps one source of geometry and lets the agent regenerate the model after each design change. The bicopter does this: `CAD/bicopter/masses.py` and `craft.py` take volumes and inertias from SolidCraft and write `craft.json` for its [flight model](flight-simulation.md#what-this-project-runs).

For a Gazebo model from build123d, which this project does not use, the calculation would be:

```python
# per link: solid in metres, density in kg/m^3
rho = 1240.0                      # assumed PLA density, replace with data-sheet value
part = part.scale(0.001)          # STEP and build123d models are usually in mm
mass = part.volume * rho          # kg
com = part.center(CenterOf.MASS)  # m, absolute frame
I = [[v * rho for v in row] for row in part.matrix_of_inertia]  # kg·m², about the CoM
```

`matrix_of_inertia` and `principal_properties` exist in build123d's `shape_core.py`. The script above has not been run.

### Mass-Property Pitfalls

- **Units.** SDF and URDF use kilograms and metres. A part left in millimetres gives an inertia 10⁶ too large in length terms. Scale before computing.
- **Density.** OpenCASCADE computes volume properties with density 1, so mass and inertia must be multiplied by the material density.
- **Reference point.** OpenCASCADE's `GProp_GProps::MatrixOfInertia` returns the tensor about the centre of mass, with axes parallel to the absolute frame (verified in the OCCT header). SDF's `<inertial><pose>` places that frame, so set the pose to the centre of mass. Use the parallel-axis theorem only when combining parts into one link.
- **Product-of-inertia signs.** Conventions differ between tools; check the sign before entering off-diagonal terms.
- **Infill.** A printed part is not solid. Use an effective density from the slicer's mass estimate, or weigh the part.
- **Bought parts.** Motors, battery, Navio2 and Raspberry Pi are not in the CAD as solids with real density. Model each as a box or cylinder with its weighed mass.

## Gazebo Model Pitfalls

- Principal moments must satisfy the triangle inequality (Ixx + Iyy ≥ Izz and permutations), or the physics engine rejects or misbehaves.
- Zero or near-zero inertia can make a model collapse.
- Gazebo's automatic inertia from meshes needs a watertight mesh.
- Use primitive collision shapes (boxes, cylinders) for the frame and props; mesh collisions are slower.

## The ardupilot_gazebo Example

The [`ardupilot_gazebo`](https://github.com/ArduPilot/ardupilot_gazebo) repository (LGPL-3.0) holds example models in `models/`. Its quad, `iris_with_standoffs/model.sdf`, is the template to copy:

| Link | Mass | Ixx | Izz |
|------|------|-----|-----|
| `base_link` | 1.5 kg | 0.008 kg·m² | 0.017 kg·m² |
| `imu_link` | 0.15 kg | 0.00001 kg·m² | 0.00002 kg·m² |
| `rotor_0` … `rotor_3` | 0.025 kg each | 9.75×10⁻⁶ kg·m² | 1.676×10⁻⁴ kg·m² |

`iris_with_gimbal` includes that model plus a gimbal on revolute joints driven by `JointPositionController`, which is the pattern for servos. Each rotor carries two `LiftDrag` systems for blade aerodynamics, and `ArduPilotPlugin` maps ArduPilot outputs to joints (see [Actuator and Power Models](actuator-power-models.md)).

## Related Concepts

- [Flight Simulation](flight-simulation.md) — section overview
- [Actuator and Power Models](actuator-power-models.md) — motor and servo joint control
- [Agentic CAD Tooling](../cad-tooling/agentic-cad-landscape.md) — build123d and other geometry tools
- [OpenCASCADE](../cad-tooling/opencascade.md) — the kernel computing mass properties
- [Validation](validation.md) — measuring real inertia with a pendulum
- [Rotor Configurations](../airframes/rotor-configurations.md) — motor layout and spin direction

## Sources

- [OCCT GProp_GProps.hxx](https://github.com/Open-Cascade-SAS/OCCT/blob/master/src/ModelingData/TKGeomBase/GProp/GProp_GProps.hxx) — 2026-11-29
- [build123d shape_core.py](https://github.com/gumyr/build123d/blob/dev/src/build123d/topology/shape_core.py) — 2026-11-29
- [Gazebo automatic inertia calculation](https://gazebosim.org/api/sim/9/auto_inertia_calculation.html) — 2026-11-29
- [osrf/gazebo_models issue 33: inertia triangle inequality](https://www.github.com/osrf/gazebo_models/issues/33) — 2026-11-29
- [ROS 2 URDF physical properties tutorial](https://docs.ros.org/en/rolling/Tutorials/URDF/Adding-Physical-and-Collision-Properties-to-a-URDF-Model.html) — 2026-11-29
- [iris_with_standoffs model.sdf](https://github.com/ArduPilot/ardupilot_gazebo/blob/main/models/iris_with_standoffs/model.sdf) — 2026-11-29
- [iris_with_gimbal model.sdf](https://github.com/ArduPilot/ardupilot_gazebo/blob/main/models/iris_with_gimbal/model.sdf) — 2026-11-29
- [drfenixion/freecad.robotcad](https://github.com/drfenixion/freecad.robotcad) — 2026-11-29
- [galou/freecad.cross](https://github.com/galou/freecad.cross) — 2026-11-29
- [Rhoban/onshape-to-robot](https://github.com/Rhoban/onshape-to-robot) — 2026-11-29
- [syuntoku14/fusion2urdf](https://github.com/syuntoku14/fusion2urdf) — 2026-11-29
- [Dave-Elec/freecad_to_gazebo](https://github.com/Dave-Elec/freecad_to_gazebo) — 2026-11-29

<!-- linted: 2026-12-27 -->
