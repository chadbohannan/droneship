# Agent Design Loop

How an AI coding agent can iterate on airframe components with computational fluid dynamics (CFD) and finite element method (FEM) feedback, and produce visual reports for human review, as of 2026-11-29.

## Overview

Work runs in two phases. In the development phase, the agent iterates on parts and assemblies: it generates geometry, checks and meshes it, solves for airflow and structure, scores the results, and renders a report. The agent changes design parameters, and fixed scripts outside its control run every other stage and return numbers and images. Manufacturing is a separate phase that starts only after a design is frozen, and it is covered in [Fabrication Tooling](fabrication-tooling.md).

No single tool covers the development loop. Every stage has at least one open-source Linux tool, but only some of them have been run in this project.

## Phases

| Phase | Input | Work | Output |
|-------|-------|------|--------|
| Development (iterative) | Requirements, constraints, material properties | Geometry → checks → mesh → CFD and FEM → scores → report, repeated | A frozen design: STEP files, parameters, final scores and report |
| Design freeze (gate) | Development output | Human review of the report and scores | Approval to manufacture, or a return to development |
| Manufacturing (discrete) | Frozen STEP and STL files | Printability checks, slicing, CAM, printing or cutting | Physical parts |

Development does not call slicers or printers. Mass during development comes from CAD mass properties with an assumed density. Material properties are an input to development, because FEM needs them, but they are sourced and recorded in [Fabrication Tooling](fabrication-tooling.md). A problem found during manufacturing, such as a part that cannot print without supports, goes back to development as a new constraint, not as a fix made on the shop side.

Published systems that run similar loops (below) give the agent three kinds of feedback: scalar scores, pass/fail constraint lists, and rendered images judged by a separate model. None of the papers reviewed explains in detail how it stops the agent from editing its own evaluator. That is the main design decision for this project.

## Development Stages

| Stage | Recommended tool | Status here | Article |
|-------|------------------|-------------|---------|
| Early sizing | AeroSandbox; QPROP for propeller tables; DFDC or DuctAPE.jl for ducts | Not tested | [Aero Design Tools](aero-design-tools.md) |
| Geometry | SolidCraft, from JSON scripts through its CLI; build123d (with `build123d-mcp`) is the alternative | SolidCraft 0.53.0 in use for every bicopter part; build123d not tested | [Agentic CAD Tooling](agentic-cad-landscape.md) |
| Geometry checks | trimesh (watertight, winding), ADMesh for repair | ADMesh 0.98.5 in apt | [Meshing](meshing.md) |
| Meshing | Gmsh (apt 4.12.1 CLI in use; pip 4.15.2 has the Python API) | CLI verified in `sim/` | [Meshing](meshing.md) |
| CFD | OpenFOAM `simpleFoam` with an actuator disk, plus foamlib and function objects | Verified in `sim/` (v1912) | [CFD Tooling](cfd-tooling.md) |
| FEM | CalculiX `ccx` 2.21 (apt), C3D8I or C3D20R elements | Verified on a cantilever | [FEM Solvers](fem-solvers.md) |
| Visual report | `report/tool`: Matplotlib stress and displacement images, PDF report with locked criteria | Verified on the shroud mount (quad-0001) | [Design Iteration Reports](design-iteration-reports.md) |

Geometry tools and solvers are complementary, not alternatives. A CAD tool such as SolidCraft or build123d produces the part; Gmsh meshes it; OpenFOAM and CalculiX analyse it. Alternatives exist within each stage: build123d, CadQuery or SolidCraft for geometry, and OpenFOAM, SU2 or a low-fidelity code for airflow.

## Feedback to the Agent

Give the agent numbers it cannot argue with, produced by scripts it cannot edit.

- **Scalar objectives.** Thrust from the OpenFOAM actuator disk and forces function objects; peak von Mises stress and tip deflection from CalculiX; mass from CAD mass properties.
- **Hard constraints.** Watertight geometry, mesh quality (positive Jacobians, `checkMesh` "Mesh OK"), stress below an allowable with a safety factor, clearances to the propeller tip.
- **Images.** Stress and flow renders for a human, and optionally for a separate vision model. [CADSmith](https://arxiv.org/abs/2603.26512) uses a separate judge model on renders to avoid the generator confirming its own work. A [2026 comparison](https://arxiv.org/abs/2607.05573) found analytic metrics stop improving after one round while vision-model critique keeps helping, except on rotationally symmetric parts, which describes a shroud.

### Preventing Metric Gaming

[CAE-bench](https://github.com/svd-ai-lab/cae-bench) (Apache-2.0) grades simulation agents by re-running the agent's own result-extraction commands on the solver output, and scores zero when no real solver run is evidenced. Apply the same rule here:

1. Keep the evaluator (mesh checks, solver drivers, scoring) in a directory the agent cannot write.
2. Re-run extraction from raw solver files; never trust a value the agent reports.
3. Validate each solver against a known case before using it as feedback. The cantilever check (CalculiX within 0.7% of beam theory with C3D8I) and the bare-disk check in the [shroud simulation](../builds/shroud-simulation.md) are the current baselines.

### Logging Iterations

Record for every iteration: parameters, a hash of the STEP file, tool versions, solver logs, scores and constraint results. A CSV or JSON Lines file is enough to start. MLflow Tracking stores parameters, metrics and artifacts in a local `mlruns` directory if more is needed; its license was not checked.

## Optimization Frameworks

These can drive the loop instead of, or alongside, the agent. Licenses were read from each project's LICENSE file unless noted.

| Framework | License | Install | Notes |
|-----------|---------|---------|-------|
| [Optuna](https://github.com/optuna/optuna) | MIT | `pip install optuna` | Ask/tell interface suits expensive black-box runs; multi-objective samplers (MOTPE, NSGA-II); SQLite storage |
| [pymoo](https://pymoo.org) | Apache-2.0 | `pip install -U pymoo` | Multi-objective genetic algorithms (NSGA-II, NSGA-III, MOEA/D) |
| [OpenMDAO](https://github.com/OpenMDAO/OpenMDAO) | Apache-2.0 | `pip install 'openmdao[all]'` (unverified) | NASA's multidisciplinary framework; surrogate and multi-objective claims unverified |
| [Dakota](https://github.com/snl-dakota/dakota) | LGPL-2.1-or-later (README) | Binaries or source | Sandia; built to wrap external analysis codes; surrogate-based optimization |

No LLM or agent integration was found for any of the four.

## Published Work

Titles below were confirmed on arXiv unless marked. Results are as reported by the authors.

| Work | Loop | Reported result |
|------|------|-----------------|
| [Self-Improving CAD Generation Agents with FEA as Feedback](https://arxiv.org/abs/2605.17448) (2026, work in progress) | Agent builds multi-part STEP from a brief, checked by finite element analysis (FEA) against typed requirements, with a 21-view renderer | Best first attempt met about 20% of requirements; feedback raised box IoU from 0.444 to 0.592 |
| [AI agents can redesign engineering parts with more than a thousand CAD parameters](https://arxiv.org/abs/2611.26003) (2026) | Magnesium stent, about 1,650 parameters, 15-simulation budget, nonlinear FEA | Objective down 32%, against about 10% for a commercial optimizer. One part, one baseline. The model it names could not be verified. |
| [CADSmith](https://arxiv.org/abs/2603.26512) (2026) | CadQuery generation; OpenCASCADE measurements plus a separate vision judge | Median IoU 0.81 to 0.96 on its own 100-prompt set |
| [Foam-Agent](https://arxiv.org/abs/2505.04997) (CMAME 2026) | Multi-agent OpenFOAM setup, run and repair; tools exposed through MCP | 88.2% success on 110 basic tasks (self-reported) |
| [Foundation Models for Automatic CAD Generation](https://arxiv.org/abs/2607.05573) (2026; not re-checked) | Analytic versus vision-model feedback across seven open models | See Feedback above |

Also found but not opened: MDO Agent (arXiv 2511.17511), Physics-in-the-Loop (arXiv 2605.19717), and the multi-agent mechatronics framework (arXiv 2504.14681). No end-to-end text-to-drone-airframe CAD system was found. SRI's AGENT (arXiv 2504.08981) outputs UAV design trees as JSON, not geometry.

## Open Gaps

- Headless stress images now come from Matplotlib in [Design Iteration Reports](design-iteration-reports.md); the PyVista route is untested.
- Gmsh failed on the OpenSCAD shroud-mount STL. The same part redrawn in SolidCraft meshes cleanly from STEP, so stress-critical parts are now drawn in SolidCraft; OpenSCAD parts keep the voxel mesh.
- Of the agent CAD tools, only SolidCraft has had its STEP output meshed by Gmsh in this project. Near-coincident faces in its Booleans still break the mesh now and then ([Meshing](meshing.md)).
- FDM material properties come from UltiMaker's data sheets for ABS and PETG ([PETG or ABS](../builds/bicopter-airframe.md#petg-or-abs)). They hold for UltiMaker's printers; no test piece from the printer to be used exists.
- The OpenFOAM install is v1912 from 2019; current agent tools target newer releases.

## Related Concepts

- [Agentic CAD Tooling](agentic-cad-landscape.md) — geometry generators and AI-native CAD applications
- [Aero Design Tools](aero-design-tools.md) — fast sizing and propeller or duct design codes
- [Meshing](meshing.md) — geometry checks and mesh generation
- [CFD Tooling](cfd-tooling.md) — OpenFOAM, agent systems and result extraction
- [FEM Solvers](fem-solvers.md) — CalculiX and alternatives
- [Design Iteration Reports](design-iteration-reports.md) — the project's report tools and how to run an iteration
- [Design Iteration Store](design-iteration-store.md) — how the bicopter's parts are iterated, with tests of the checks and of the estimates
- [Visualization and Reporting](visualization-reporting.md) — headless renders for human review
- [Fabrication Tooling](fabrication-tooling.md) — the manufacturing phase after design freeze, and material data
- [Fan Shroud Simulation Investigation](../builds/shroud-simulation.md) — the existing CFD pipeline
- [Flight Simulation](../flight-simulation/flight-simulation.md) — assembly-level flight tests in SITL before design freeze

## Sources

- [arXiv:2605.17448](https://arxiv.org/abs/2605.17448) — 2026-11-29
- [arXiv:2611.26003](https://arxiv.org/abs/2611.26003) — 2026-11-29
- [arXiv:2603.26512](https://arxiv.org/abs/2603.26512) — 2026-11-29
- [arXiv:2505.04997](https://arxiv.org/abs/2505.04997) — 2026-11-29
- [arXiv:2607.05573](https://arxiv.org/abs/2607.05573) — 2026-11-29
- [arXiv:2504.08981](https://arxiv.org/html/2504.08981v1) — 2026-11-29
- [svd-ai-lab/cae-bench](https://github.com/svd-ai-lab/cae-bench) — 2026-11-29
- [OpenMDAO license](https://raw.githubusercontent.com/OpenMDAO/OpenMDAO/master/LICENSE.txt) — 2026-11-29
- [Optuna license](https://raw.githubusercontent.com/optuna/optuna/master/LICENSE) — 2026-11-29
- [pymoo license](https://raw.githubusercontent.com/anyoptimization/pymoo/master/LICENSE) — 2026-11-29
- [snl-dakota/dakota](https://github.com/snl-dakota/dakota) — 2026-11-29
- [MLflow Tracking](https://mlflow.org/docs/latest/ml/tracking/) — 2026-11-29

<!-- linted: 2026-12-27 -->
