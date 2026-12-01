# Fan Shroud Simulation Investigation

An investigation into the droneship fan shroud and a simulation pipeline for comparing new designs, paused on 2026-11-29 before moving to an x86_64 machine.

## Overview

The [test-bench build](droneship-test-bench.md) flew with printed fan shrouds. A review of the CAD raised concerns about those shrouds, which led to a pipeline in `sim/` that is meant to rank shroud profiles in hover before printing them.

The pipeline currently simulates only a bare actuator disk: a thin zone that pushes air without modeling blades. It runs end to end on a Raspberry Pi Compute Module 5. Shroud geometry and OpenSCAD export are not built, so no shroud design has been simulated.

## Shroud Analysis

These findings come from CAD dimensions and general ducted-fan principles, assuming the motors sit on top of the arms and push air downward. No thrust was measured. The printed shroud is `CAD/parts/ducted_motor_mount_4in_prop.scad`, whose shroud geometry is the same as `v3`.

| Concern | Detail | Candidate change |
|---------|--------|------------------|
| Low rim on `v3` | A curved cut leaves 28 mm outboard and 43 mm inboard; the modeled blade spans 20–26 mm | Measure the real prop height; keep the rim above the prop all round |
| No inlet lip | Both versions have a square edge | Rounded lip, starting near 10 mm radius |
| Narrowing exit on `v3` | Inner diameter falls from 106 mm to 102 mm toward the exit | Straight or mildly expanding exit |
| Tip clearance | Nominal 1.4–1.8% of diameter near the blade | About 1% or less, with a stiffer shroud |
| Thin wall | 1 mm | Stiffening ring |

For an ideal duct at equal power, static thrust relative to an open prop is:

```
T_ducted / T_open = (2σ)^(1/3)
```

where `σ` is exit area divided by prop disk area. The ratio is 1.26 for a straight duct (σ = 1) and 1.34 for σ = 1.2. Real gains are smaller because of losses, tip clearance, and flow separation. A flare of 5–7° per side over the roughly 20 mm below the modeled blade gives σ near 1.1, about 3% more ideal thrust than a straight exit. The lip radius, clearance, and flare figures are starting points that have not been verified for this build.

## Simulation Pipeline

```
config -> mesh (Gmsh) -> solve (OpenFOAM simpleFoam) -> score and images (Python)
```

| Topic | Document |
|-------|----------|
| Quick start | [sim/README.md](../../../../sim/README.md) |
| Tool versions and known problems | [Tools](../../../../sim/docs/tools.md) |
| Commands, settings, model, and limits | [Workflow](../../../../sim/docs/workflow.md) |
| Timings and validation data | [Performance](../../../../sim/docs/performance.md) |
| Porting steps and GPU notes | [Moving to x86_64](../../../../sim/docs/porting-x86.md) |

The planned design keeps one source of geometry: a Python function produces the shroud cross-section, the mesher reads it, and the OpenSCAD file revolves it with `rotate_extrude`.

The model cannot judge tip clearance, motor arm blockage, or the uneven `v3` rim. Check design rankings on a thrust stand.

## Findings

### Bare-Disk Validation

Ideal power at 3 N thrust is 37.09 W. The thrust is a test value, not a measurement.

| Case | Cells | Simulated power | Above ideal | Converged |
|------|-------|-----------------|-------------|-----------|
| Coarse | 10,070 | 39.42 W | 6.3% | Yes |
| Base | 22,594 | 38.22 W | 3.1% | No (0.60% drift, limit 0.5%) |
| Fine | 50,813 | 38.38 W | 3.5% | Yes |
| Large domain | 31,296 | 38.35 W | 3.4% | Yes |

The cause of the gap to momentum theory is not identified. The abrupt edge of the uniform disk force and the turbulence model are untested candidates.

### Raspberry Pi Performance

- One base case takes an estimated 17 minutes for 4000 iterations.
- Four different cases run together took up to 110 minutes.
- In a 40-iteration test, total solver throughput was 1.02× with two copies and 0.82× with four, relative to one.
- Shared memory-system contention is the most plausible cause. RAM bandwidth and L3 cache contention were not separated.

### GPU

The pipeline runs on CPU only. GPU offload is unlikely to help meshes of this size, based on search summaries of sources that were not read directly. See [Moving to x86_64](../../../../sim/docs/porting-x86.md).

## Resume on the New Machine

1. Get the repository, including `sim/`, onto the machine. `sim/results/` is not tracked, so Raspberry Pi fields and images do not transfer through Git.
2. Install Gmsh, OpenFOAM, NumPy, and Matplotlib as described in [Tools](../../../../sim/docs/tools.md).
3. From `sim/`, run a short case: `./run.py configs/bare_disk.json --set iterations=300 --set write_interval=100 --tag smoke`.
4. Benchmark: `./bench.py --label <machine-name> --concurrency 1 2 4 8`, limited to the physical core count.
5. Repeat the [verification runs](../../../../sim/docs/workflow.md#verification-before-comparing-designs) and compare power with the table above.

## Open Tasks

- [ ] Confirm the pipeline runs on x86_64.
- [ ] Stop runs automatically when power settles, with a stronger convergence test than three saved values.
- [ ] Compute mesh geometry once per run to shorten post-processing.
- [ ] Explain the 3.5% gap: taper the disk force at the edge and try a run without the turbulence model.
- [ ] Add parametric shroud geometry and `.scad` export.
- [ ] Simulate the printed shroud revision, then sweep inlet lip radius.
- [ ] Measure prop height above the arm and the all-up weight.
- [ ] Compare thrust and current with and without a shroud on a thrust stand.

## Related Concepts

- [Droneship Test-Bench Build](droneship-test-bench.md)
- [Propellers](../propulsion/propellers.md)
- [Propulsion System Design](../propulsion/propulsion-system-design.md)
- [Agentic CAD Tooling](../cad-tooling/agentic-cad-landscape.md) — candidate tools that could generate the shroud geometry
- [FEM Solvers](../cad-tooling/fem-solvers.md) — structural solvers, if stress analysis is ever needed
- [Agent Design Loop](../cad-tooling/agent-design-loop.md) — how this pipeline fits an agent-driven design loop
- [CFD Tooling](../cad-tooling/cfd-tooling.md) — OpenFOAM editions, agent systems and result extraction

## Sources

- Project CAD files `CAD/motor_mount_arm_v2.scad` and `CAD/motor_mount_arm_v3.scad` (in git history before `f0997a8`) — 2026-11-29
- Project CAD file `CAD/parts/ducted_motor_mount_4in_prop.scad` — 2026-11-30
- [Raspberry Pi simulation performance and validation](../../../../sim/docs/performance.md) — 2026-11-29
