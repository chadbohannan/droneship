# Design Iteration Reports

The project's command-line tools that turn one design or test iteration into a PDF report: a hypothesis and pass/fail criteria fixed in advance, renders of the affected assembly, finite element method (FEM) stress analysis, computational fluid dynamics (CFD) where it applies, and a form for the reviewer's decision.

## Overview

Each development iteration in the [Agent Design Loop](agent-design-loop.md) ends with a human review before the next change. The report is what that person reads. It states what the iteration set out to show, what was measured, whether the measurements meet criteria written before the analysis ran, and which inputs are estimates. The reviewer records a decision, and the next iteration starts from it.

The tooling lives in [`report/`](../../../../report/README.md) as one command, `report/tool`, with subcommands an agent composes. The agent chooses which analyses to run, which figures to make and what the report says. The tools enforce the parts a reviewer relies on: criteria locked before results exist, a verdict computed rather than written, every number pulled from a result file, every assumption marked as an estimate or a measurement, and a provenance appendix listing the input hashes and creation time of every result and image.

Everything runs headless on Linux. A full iteration of four structural solves and one CFD run took 519 s on a Ryzen 7 5700G; a rerun with unchanged inputs took 107 s because the solves came from cache.

This article describes the folder workflow of the quad iterations. The bicopter's iterations use the document store instead, which adds craft-wide requirements, recorded design trials, deliberate-fault tests of the checks, runs at the ends of each estimate's range, and blocking of results and figures that no longer match the design. See [Design Iteration Store](design-iteration-store.md) for that process and what it changed.

## Workflow

An iteration is a folder under `report/iterations/`. Work through it in this order:

| Step | Who | Command or file | Result |
|------|-----|-----------------|--------|
| 1. State intent, hypothesis and criteria | Agent | `criteria.json` | What will count as success |
| 2. Lock the criteria | Agent | `tool criteria lock` | `criteria.lock.json` (hash and time) |
| 3. Define load cases | Agent | `cases/*.json` | Supports, loads, material |
| 4. Run analyses | Agent | `tool render`, `fem run`, `fem metric`, `fem figure`, `cfd run` | `results/<name>/` |
| 5. Check progress | Agent | `tool criteria eval` | Pass/fail so far |
| 6. Compose the report | Agent | `report.json` | Ordered content blocks |
| 7. Validate and build | Agent | `tool report check`, `tool report build` | `<id>-report.pdf`, `verdict.json` |
| 8. Decide | Reviewer | `review.json` | accept, revise, reject or more-data |

Keep the sequence of tool calls in a `run.sh` in the iteration folder. Rerunning it rebuilds the report, reusing cached solves where inputs are unchanged.

## Running an Iteration

Run commands from `report/`. `./tool -h` and `./tool <command> -h` describe every option.

**1. Create the folder and write `criteria.json`.** Give the intent (what changed and why), the hypothesis (what the change should achieve), and one entry per criterion. Each criterion points at a value in a result file that does not exist yet.

```json
{
  "intent": "Check that the printed shroud mount carries maximum thrust.",
  "hypothesis": "The mount stays below 12 MPa and tilts the motor less than 1° at 8 N.",
  "criteria": [
    {
      "id": "C1",
      "text": "Peak stress averaged over a 1 mm sphere, at maximum thrust",
      "value": "results/fem_max_thrust/metrics.json:stress.values.vm_avg_max_far_MPa",
      "op": "<=", "limit": 12, "limit_text": "≤ 12 MPa",
      "unit": "MPa", "fmt": ".1f",
      "basis": "About a quarter of solid PLA tensile strength. Estimate."
    }
  ]
}
```

`op` is `<=`, `>=` or `between` (with `limit` as `[low, high]`). `value` is `file:dotted.path`, relative to the iteration folder. `basis` says where the limit comes from and appears in the report.

**2. Lock the criteria** before running any analysis.

```bash
I=iterations/quad-0002
./tool criteria lock $I
```

The build refuses a report if `criteria.json` changes after locking, or if any criterion's result was created before the lock. A changed hypothesis is a new iteration.

**3. Write a load case** for each structural condition. Selectors pick mesh nodes inside a vertical cylinder and a height range, in the part's own coordinates (mm).

```json
{
  "part": "CAD/parts/ducted_motor_mount_4in_prop.scad",
  "pitch_mm": 0.5,
  "material": {"name": "PLA", "E_MPa": 3500, "poisson": 0.36, "density_g_mm3": 0.00124},
  "fixed": [{"cylinder": [0, 0, 2.2], "z": [0, 7]}],
  "load": {
    "nodes": [{"cylinder": [-52.343, 5.657, 2.6], "z": [2.75, 3.25]}],
    "force_N": [0, 0, 8.0],
    "torque_Nmm": 80.0,
    "torque_axis_xy": [-58, 0]
  }
}
```

The force is shared equally over the load nodes. The torque is applied as tangential forces about `torque_axis_xy`, with their mean removed so they add no net side force. `fem run` stops with an error if any selector matches no nodes. Use a height range rather than a single plane, because a plane can fall between grid layers.

**4. Solve, then extract metrics and figures.**

```bash
./tool fem run $I/cases/max_thrust.json --out $I/results/fem_max_thrust
./tool fem run $I/cases/max_thrust.json --out $I/results/fem_max_thrust_p0.6 --pitch 0.6   # mesh check

R=$I/results/fem_max_thrust
SEAT='{"cylinder": [-58, 0, 12], "z": [6.75, 7.25]}'
./tool fem metric $R stress --args '{"exclude_mm": 3.0, "avg_radius_mm": 1.0}'
./tool fem metric $R tilt --as seat_tilt --args "{\"nodes\": $SEAT}"
./tool fem metric $R radial_gap --as tip_gap \
  --args "{\"axis_xy\": [-58, 0], \"ref\": $SEAT, \"z\": [24, 30], \"radius\": [51.5, 53.4]}"

./tool fem figure $R bc --out $R/bc.png --title "Constraints and loads"
./tool fem figure $R stress --out $R/vm_bottom.png --view bottom --cap 12
./tool fem figure $R stress --out $R/vm_beam.png --view below --crop '[[-72,8],[-16,16],[-1,12]]' --cap 12
./tool fem figure $R displacement --out $R/disp_side.png --view side --scale 5
```

`fem metric` reads the saved solution and never re-solves, so try as many metrics and views as you need. `--as` names the entry in `metrics.json` that a criterion points at. `./tool fem metrics` lists the metrics and their arguments.

**5. Render the assembly and run the fluid case** if the iteration changes airflow.

```bash
./tool render CAD/complete_assembly.scad --out $I/results/render/assembly.png --camera 0,0,0,60,0,35,0
./tool cfd run sim/configs/bare_disk.json --out $I/results/cfd_hover --set thrust_N=1.84 --tag quad_hover_it2
./tool criteria eval $I
```

**6. Write `report.json`** with `id`, `title`, `subject`, `prepared_by`, `previous` (the prior iteration, if any), `summary` and `blocks`. Put numbers in text as references, never typed by hand:

```json
{"type": "text", "heading": "Result",
 "body": "The beam root reaches {{results/fem_max_thrust/metrics.json:stress.values.vm_avg_max_far_MPa|.1f}} MPa."}
```

**7. Check and build.**

```bash
./tool report check $I     # lists anything that would block the build
./tool report build $I     # writes $I/<id>-report.pdf
```

**8. Review.** The reviewer reads the PDF and writes `review.json`. The next build prints the decision in the report.

```json
{"decision": "revise", "criteria_comment": "Limits are reasonable.",
 "changes": "Deepen the arm root; move the wiring hole.", "reviewer": "<name>", "date": "2026-12-01"}
```

## Tool Reference

| Command | Does | Writes |
|---------|------|--------|
| `render PART --out PNG` | OpenSCAD view of a `.scad`, or SolidCraft view of a `.json` script, cropped to content | PNG, and `PNG.json` with the source and geometry hashes |
| `fem run CASE --out DIR` | Voxel hex mesh or Gmsh tetrahedra, and CalculiX linear static solve; cached | `result.json`, `result.npz` |
| `fem metric DIR NAME` | `stress`, `displacement`, `tilt` or `radial_gap` from a solved case | An entry in `metrics.json` |
| `fem figure DIR KIND` | `bc`, `stress` or `displacement` image from any view or crop | PNG and `PNG.json` |
| `ratio NAME A B --out JSON` | Divides one result value by another, for criteria that compare iterations or meshes | An entry in the JSON file |
| `calc NAME EXPR --var k=REF --out JSON` | Arithmetic (`+ - * / **`, `min`, `max`) on named result values, such as hover thrust from part masses | An entry in the JSON file |
| `measure PART --out JSON` | Volume and mass of a SolidCraft part, summed over its bodies | Volume, mass, body count, closed or open |
| `cfd run CONFIG --out DIR` | Axisymmetric actuator disk, bare or in a duct, through `sim/run.py`; reuses a matching `sim/results/` run. `--set key=@file:path` takes a value from another result | `result.json`, pressure and velocity PNGs |
| `cfd average DIR` | Continues a solved case at fixed thrust and averages power and thrust over many saves | `average.json` |
| `criteria lock ITER` | Hashes and time-stamps `criteria.json` | `criteria.lock.json` |
| `criteria eval ITER` | Evaluates the criteria against current results | Standard output |
| `report check ITER` | Lists everything that would block a build | Standard output |
| `report build ITER` | Renders HTML and prints it to PDF with headless Google Chrome | `<id>-report.pdf`, `report.html`, `verdict.json` |

### FEM metrics

| Metric | Arguments | Values | Use |
|--------|-----------|--------|-----|
| `stress` | `exclude_mm`, `avg_radius_mm` | `vm_max_MPa`, `vm_p99_MPa`, `vm_max_far_MPa`, `vm_avg_max_far_MPa` and their locations | Use `vm_avg_max_far_MPa` for criteria |
| `displacement` | `nodes` (optional selector) | `max_mm` and location, or `mean_mm` and `magnitude_mm` of a selection | Overall deflection, motor-seat motion |
| `tilt` | `nodes` | `tilt_deg` | Motor-axis tilt from a plane fit of the seat's vertical displacement |
| `radial_gap` | `axis_xy`, `ref`, `z`, `radius` | `min_mm`, `max_mm` | Prop tip gap change: wall-band motion relative to the seat; negative closes the gap |

### Figure views

`--view` takes `top`, `bottom`, `below` (oblique from underneath), `side`, `plan` or `[elevation, azimuth]` in degrees. `--crop` limits the image to a box. `--cap` sets the top of the stress colour scale; set it to the allowable stress so anything over the limit shows in the top colour. `--scale` sets the deformation exaggeration and is printed on the image.

## Report Structure

`report build` produces these sections. Sections marked *auto* come from the tools; the rest come from the agent's blocks in order.

| Section | Source |
|---------|--------|
| Header: id, title, subject, date, previous iteration, verdict badge | *auto* |
| Summary with the criteria table (measured, limit, result) | *auto*, plus `summary` text |
| Intent and hypothesis, with each criterion's basis | *auto*, from `criteria.json` |
| Changes, affected assembly, structural, fluid, findings | Agent blocks |
| Assumptions table | Agent block, required |
| Reviewer decision | *auto*, from `review.json` or a blank form |
| Provenance appendix | *auto*: every result file and image with input hashes and creation time |

### Block types

| Type | Keys |
|------|------|
| `section` | `title`, `page_break` (optional) |
| `text` | `heading` (optional), `body` |
| `list` | `heading` (optional), `items` |
| `figure` | `path`, `caption`, `width` (optional, CSS) |
| `table` | `heading` (optional), `columns`, `rows`, `caption` (optional) |
| `assumptions` | `items`, each with `quantity`, `value`, `status` (`estimate` or `measured`), `source` |

Text supports `` `code` ``, `**bold**`, lines starting with `- ` as lists, and references of the form `{{file:dotted.path|format}}`, where `format` is a Python format spec such as `.1f`.

### Rules the build enforces

- `criteria.json` is locked and unchanged since the lock.
- Every criterion's result was created after the lock.
- The verdict is computed: **supported** if every criterion passes, **refuted** if any fails, **inconclusive** if any has no result.
- An `assumptions` block is present.
- Every reference and figure path resolves.
- A `review.json` decision, if present, is `accept`, `revise`, `reject` or `more-data`.

## Structural Method

`fem run` has two meshes. Use tetrahedra for stress-critical parts drawn in SolidCraft, and voxels for OpenSCAD parts.

### Tetrahedral mesh

Set `"part"` to a SolidCraft script, `"mesh": "tet"` and `"size_mm"` (the largest element edge) in the load case. `fem run` exports STEP and STL with SolidCraft, meshes the STEP with Gmsh into 10-node C3D10 tetrahedra, and runs Gmsh's high-order optimizer (`-optimize_ho`), which repairs elements that turn inside out when curved to fit the surface. Surfaces follow the CAD geometry, so stresses converge with element size. Check with a second `--size`. Set `SOLIDCRAFT_CLI` to the `solidcraft-cli` executable, or put it on `PATH`.

| Parameter | Value | Unit | Notes |
|-----------|-------|------|-------|
| `size_mm` | 1.0 | mm | Shroud mount: 225,000 nodes, 3.2 GB RAM, 73 s in total |
| `size_mm` (check) | 0.7 | mm | 486,000 nodes, 8.3 GB RAM, about 4 minutes |

SolidCraft draws geometry from primitives and Boolean operations in a JSON script; [`CAD/quad/ducted-motor-mount/ducted_motor_mount_4in_prop.json`](../../../../CAD/quad/ducted-motor-mount/ducted_motor_mount_4in_prop.json) is a worked example. Avoid near-coincident cutting surfaces: two duct cones 0.002 mm apart left a sliver that produced badly shaped elements until both cuts used the same cone.

### Voxel mesh

`fem run` exports the part to STL with OpenSCAD, then voxelizes it: rays cast along z fill a grid of cubes at `pitch_mm`, and only the largest connected piece is kept. Each cube becomes a C3D8I incompatible-mode hexahedron, which avoids the shear locking of plain C3D8 bricks in bending (see [FEM Solvers](fem-solvers.md)). CalculiX `ccx` solves a linear static problem, and the tool reads nodal displacements and stresses from the `.frd` file and computes von Mises stress.

Voxels exist because [Gmsh](meshing.md) failed on the OpenSCAD STL of the shroud mount: both the HXT and Delaunay algorithms reported segment-facet intersections. The likely causes are in the source: two duct cuts that nearly coincide, and a shroud drawn as a 30-sided polygon against a 60-sided cut. Voxels always mesh, but the surface is stepped. Displacement, tilt and gap converge well with pitch; single-node peak stresses do not, because each step is a small notch. The `stress` metric therefore also reports the peak of stress averaged over a sphere (1 mm by default), ignoring nodes within `exclude_mm` of supports and loads. Use that value for criteria and check it at a second pitch.

| Parameter | Value | Unit | Notes |
|-----------|-------|------|-------|
| `pitch_mm` | 0.5 | mm | Default for the 4 in shroud mount; 0.6 for a quick check |
| Fine-pitch memory | about 12 | GB | 0.4 mm on the 22 g shroud mount |
| `exclude_mm` | 3.0 | mm | Skips stress concentrations at supports and loads |
| `avg_radius_mm` | 1.0 | mm | Sphere for the averaged peak; about two voxels |
| PLA `E_MPa` | 3500 | MPa | Estimate for solid printed PLA |
| PLA `poisson` | 0.36 | — | Estimate |
| PLA `density_g_mm3` | 0.00124 | g/mm³ | Used for mass in the result summary |

The material model is isotropic and linear. Printed parts are weaker between layers and depend on infill, so treat the stress limit as a screening value and mark it as an estimate in the assumptions.

## Fluid Method

`cfd run` calls the axisymmetric OpenFOAM actuator-disk pipeline described in [Fan Shroud Simulation Investigation](../builds/shroud-simulation.md). `--set` overrides config keys such as `thrust_N` and `iterations`. The result reports the ratio of simulated to ideal momentum-theory power and whether the run converged (power drift below 0.005 over the last three saves).

A config with `duct_profile_mm` adds a duct wall, and `target_total_thrust_N` makes the solver adjust the disk thrust until disk plus duct thrust meets a hover thrust. Compare designs by the power each needs at its own hover thrust, with each design's mass from `measure` and the thrust from `calc`. Ducted cases oscillate in the steady solver and do not converge. Average them with `cfd average`, and lock the averaging window in the criteria before running. The ducted model has not been checked against measurements.

## Caching and Provenance

Every tool output has a JSON record with the tool name, creation time, sha256 hashes of its inputs, and tool versions. `fem run` keys its cache on a geometry hash plus a hash of the load case. The geometry hash sorts and rounds the STL triangles first, because OpenSCAD writes the same part's triangles in a different order on each export. A cache hit needs both `result.json` and `result.npz`; a re-solve deletes the old `metrics.json` so no stale metric survives.

The solver files are large (about 24 MB per case) and are excluded from git by `report/.gitignore`. The iteration's `run.sh` regenerates them.

## Sample: quad-0001

The first iteration, [`report/iterations/quad-0001/`](../../../../report/iterations/quad-0001/run.sh), checks the printed 4 in shroud mount (`CAD/parts/ducted_motor_mount_4in_prop.scad`) of the [Droneship Test-Bench Build](../builds/droneship-test-bench.md) at an estimated 8 N maximum thrust and 1.84 N hover thrust per motor. The verdict is **refuted**.

| Criterion | Measured | Limit | Result |
|-----------|----------|-------|--------|
| C1 Averaged peak stress, 8 N | 13.2 MPa | ≤ 12 MPa | Fail |
| C2 Motor-axis tilt, 8 N | 1.73° | ≤ 1° | Fail |
| C3 Prop tip gap change, 8 N | −0.79 mm | ≥ −0.7 mm | Fail |
| C4 Simulated over ideal hover power | 1.031 | 0.95–1.05 | Pass |

The arm and shroud pivot about the mounting block as one cantilever held by two screws. The peak stress is at the root of the arm, where the 6 mm wiring hole breaks through the underside of the beam. At hover every structural value is within its limit. Tilt and gap changed by less than 4% across pitches of 0.6, 0.5 and 0.4 mm; the averaged stress settled more slowly and stayed above the limit. The report recommends measuring thrust first, then deepening the arm root, moving the wiring hole, and adding a second support for the shroud.

The criteria for this sample were written after a preliminary coarse solve made while the tools were being built, and the report says so. Later iterations should lock criteria before any solve.

## Sample: quad-0002

The second iteration, [`report/iterations/quad-0002/`](../../../../report/iterations/quad-0002/run.sh), redraws the same part in SolidCraft and repeats the 8 N case on tetrahedra. The verdict is **supported**: SolidCraft can replace OpenSCAD as the source for structural analysis.

| Criterion | Measured | Limit | Result |
|-----------|----------|-------|--------|
| C1 Meshed volume, tetrahedral over voxel | 1.0006 | 0.99–1.01 | Pass |
| C2 Motor tilt, tetrahedral 1.0 mm over voxel 0.4 mm | 0.967 | 0.95–1.05 | Pass |
| C3 Tip gap change, same comparison | 0.974 | 0.95–1.05 | Pass |
| C4 Averaged peak stress, 0.7 mm over 1.0 mm tetrahedra | 0.992 | 0.95–1.05 | Pass |

On tetrahedra the single-node peak stress settles (15.1 then 15.2 MPa) where the voxel peak drifted (23.6 then 19.6 MPa). The tetrahedral model is about 3% stiffer than the finest voxel model, which was trending toward it. The design result of quad-0001 stands: the averaged peak stress at 8 N is 12.9 MPa against the 12 MPa allowable.

## Sample: quad-0003

The third iteration, [`report/iterations/quad-0003/`](../../../../report/iterations/quad-0003/run.sh), revises the mount: a beam 1.6 times deeper, a 1.0 mm tip gap, a 6 mm inlet lip on a level rim and a straight exit. The geometry comes from [`CAD/quad/ducted-motor-mount/gen_ducted_mount.py`](../../../../CAD/quad/ducted-motor-mount/gen_ducted_mount.py), which writes both the SolidCraft scripts and the fluid model's duct profiles. The verdict is **refuted**: the arm passes and the duct does not.

| Criterion | Measured | Limit | Result |
|-----------|----------|-------|--------|
| C1 Averaged peak stress, 8 N | 5.5 MPa | ≤ 12 MPa | Pass |
| C2 Motor tilt, 8 N | 0.43° | ≤ 1° | Pass |
| C3 Tip gap change, 8 N | −0.15 mm | ≥ −0.5 mm | Pass |
| C4 Averaged peak stress, 0.7 over 1.0 mm | 0.998 | 0.95–1.05 | Pass |
| C5 Hover power, revised duct over open props | 1.295 | ≤ 0.95 | Fail |
| C6 Hover power, revised over printed duct | 1.128 | ≤ 0.95 | Fail |
| C7 Hover power, fine over base mesh | 0.910 | 0.97–1.03 | Fail |
| C8 Power drift, revised duct | 12.8% | ≤ 0.5% | Fail |

The ducted runs did not settle, so C5 to C8 rest on unconverged runs that missed their thrust targets. A post-hoc average over 60 more saves, added after the locked runs, gives a consistent picture. Counting their weight, the revised duct needs 1.19 times the open-prop hover power and the printed duct 1.17–1.21 times. At equal thrust, ignoring its weight, the revised duct still needs 1.04 times the open-prop power. Averaged, the fine mesh changes the revised duct's power by 1.4%.

The flow leaves the duct wall just below the disk, so the jet never fills the exit. The mount weighs 28.0 g against 22.3 g. The report's recommendation to consider open props is superseded: the duct is kept for safety and tilt behaviour, and quad-0004 followed its alternative of giving the duct more room (see [Why Ducted](../builds/shroud-simulation.md#why-ducted)).

## Sample: quad-0004

The fourth iteration, [`report/iterations/quad-0004/`](../../../../report/iterations/quad-0004/run.sh), lengthens the arm from 58 to 67 mm, which changes the frame (`CAD/params.scad`). The extra length makes room for a 10 mm inlet lip and a 6° flared exit. Two side spokes and a root web stiffen the mount. The fluid criteria use averaged power from the start, with a half-window test (C8) in place of the three-save drift test. The verdict is **refuted**: the structure passes and the duct still costs power once its weight is counted.

| Criterion | Measured | Limit | Result |
|-----------|----------|-------|--------|
| C1 Averaged peak stress, 8 N | 4.9 MPa | ≤ 12 MPa | Pass |
| C2 Motor tilt, 8 N | 0.37° | ≤ 0.43° (quad-0003) | Pass |
| C3 Tip gap change, 8 N | −0.08 mm | ≥ −0.5 mm | Pass |
| C4 Averaged peak stress, 0.7 over 1.0 mm | 1.017 | 0.95–1.05 | Pass |
| C5 Averaged hover power, v3 duct over open props | 1.141 | ≤ 0.95 | Fail |
| C6 Same, at equal thrust | 0.969 | ≤ 1.00 | Pass |
| C7 Averaged power, fine over base mesh | 0.969 | 0.97–1.03 | Fail |
| C8 Mean power change across the averaging window | −0.0002 | within ±2% | Pass |

The larger lip keeps the jet on the duct wall, so at equal thrust the duct now saves about 3% in this model. Its 21 g of duct and spokes per motor cost about 18% in hover power against an ideal open disk. That baseline has no blades, and the craft's Gemfan D4-5 is a prop designed for a duct, so C5 overstates the duct's penalty. The report keeps the duct as the working design, recommends cutting its weight, and leaves the duct-or-open decision to a thrust-stand test. Five trial structural runs chose the stiffeners before the criteria were locked, and the report discloses them.

## Limits

- The ducted fluid model matches a published straight duct but gives 30–50% too little duct thrust with a flared exit (see [Fan Shroud Simulation Investigation](../builds/shroud-simulation.md#validation-against-pereira-2008)). Average ducted runs, treat flared-duct results as a lower bound, and confirm on a thrust stand. The locked quad-0003 and quad-0004 fluid numbers predate the validated setting.
- Stress values from a voxel mesh are screening values; confirm a marginal result on a tetrahedral mesh.
- The tetrahedral route needs the part redrawn as a SolidCraft script. SolidCraft is pre-1.0; pin the version (0.53.0 was tested).
- Material properties and the 8 N thrust are estimates until measured on a thrust stand.
- `render` handles OpenSCAD and SolidCraft; parts from other CAD tools need `stl` (and `step` for tetrahedra) in the load case and their own renders.

## Requirements

OpenSCAD, CalculiX (`ccx`), Gmsh and SolidCraft (for tetrahedral meshes), OpenFOAM (for `cfd run`), Python 3 with NumPy, SciPy and Matplotlib, and Google Chrome (for PDF output).

## Related Concepts

- [Design Iteration Store](design-iteration-store.md) — the bicopter's process, which replaced the folder workflow
- [OpenSCAD and SolidCraft for Agents](openscad-vs-solidcraft.md) — which CAD source to use for analysed parts
- [Agent Design Loop](agent-design-loop.md) — where the report sits in the development phase
- [Visualization and Reporting](visualization-reporting.md) — other headless rendering routes
- [FEM Solvers](fem-solvers.md) — CalculiX and element choice
- [Meshing](meshing.md) — why Gmsh failed on the OpenSCAD part, and works from STEP
- [CFD Tooling](cfd-tooling.md) — OpenFOAM and actuator disks
- [Fan Shroud Simulation Investigation](../builds/shroud-simulation.md) — the CFD pipeline `cfd run` calls
- [Droneship Test-Bench Build](../builds/droneship-test-bench.md) — the part analysed in quad-0001

## Sources

- [Report tooling README](../../../../report/README.md) — 2026-12-01
- Project tools `report/tool`, `report/fem.py`, `report/compose.py` — 2026-12-01
- [Sample iteration quad-0002](../../../../report/iterations/quad-0002/run.sh) and its PDF report — 2026-12-01
- [Sample iteration quad-0003](../../../../report/iterations/quad-0003/run.sh) and its PDF report — 2026-12-01
- [Sample iteration quad-0004](../../../../report/iterations/quad-0004/run.sh) and its PDF report — 2026-12-01
- [tangency-labs/solidcraft v0.53.0 release](https://github.com/tangency-labs/solidcraft/releases/tag/v0.53.0) — 2026-12-01
- [Sample iteration quad-0001](../../../../report/iterations/quad-0001/run.sh) and its PDF report — 2026-12-01

<!-- linted: 2026-12-27 -->
