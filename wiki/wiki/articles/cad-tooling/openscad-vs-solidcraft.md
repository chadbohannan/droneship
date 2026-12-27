# OpenSCAD and SolidCraft for Agents

A comparison of OpenSCAD and SolidCraft as the geometry source an AI agent writes and analyses, based on modelling the same shroud mount in both, as of 2026-12-01.

## Overview

The project's parts were first written in OpenSCAD, a script language for solid modelling. OpenSCAD exports only triangle meshes, and Gmsh could not turn its STL of the 4 in shroud mount into a tetrahedral mesh. Structural analysis therefore fell back to a voxel mesh whose stepped surface makes peak stresses depend on mesh size (see [Design Iteration Reports](design-iteration-reports.md)).

Iteration quad-0002 redrew the same part in SolidCraft 0.53.0, a parametric CAD application with a headless CLI and an MCP server (see [Agentic CAD Tooling](agentic-cad-landscape.md)). Its STEP export meshed cleanly and gave stresses that converge with element size. This article records what each tool is like for an agent to write, check and analyse. Every bicopter part has since been drawn in SolidCraft.

**Verdict:** SolidCraft is the more agent-friendly source for parts that go through structural analysis. OpenSCAD is easier to write and far more mature.

## Comparison

| Aspect | OpenSCAD 2021.01 | SolidCraft 0.53.0 |
|--------|------------------|-------------------|
| Input | Compact script language with modules, variables, functions and `for` loops | JSON list of commands (`{"command", "params"}`), about 30 for the shroud mount; parameters and expressions available |
| Command reference | Language manual | `solidcraft-cli commands --id <command>` prints each command's documentation and input and output JSON schemas |
| Errors | Undefined values often fall back silently to defaults | Structured error naming the failing step and parameter; optional `--param-check strict` |
| Self-measurement | None from the CLI; volume and bounds need an external script | `solidcraft-cli eval` reports volume, mass, area, bounding box, closed or open, and face types |
| Export | Meshes only: STL, OFF, AMF, 3MF; no STEP | STEP, IGES, STL, 3MF, OBJ, glTF, URDF |
| FEM route | Voxel hexahedra; stress is a screening value | Gmsh C3D10 tetrahedra from STEP; stress converges |
| Repeatability | Triangle order changes on every STL export; needs a sorted hash | Identical geometry hash across four exports |
| Headless images | `--camera` renders | `snapshot` with named views, transparent background and section cuts |
| Agent interface | Third-party MCP servers | Built-in `solidcraft-cli mcp` server |
| Maturity | Many years of use; 2026.11 at release candidate | First release about two months old, pre-1.0, near-daily releases, own geometry kernel (75 of 76 reference parts match, per its README) |
| Agent familiarity | Widely used, with many public examples | New; agents rely on the command schemas |

## Findings From quad-0002

- **Translation cost.** Rebuilding the part took one pass of primitives (cones, cylinders, boxes) and Boolean combines. Two command errors were caught on the first runs: a JSON layout mistake and an axis given as `"Z"` where `solid.move` needs `[0, 0, 1]`.
- **Lost design intent.** The OpenSCAD source derives positions from parameters (arm length, screw pattern). The SolidCraft script was written with fixed numbers such as `-52.343`. Use SolidCraft's `parameters.add` and expressions in new scripts so dimensions stay linked.
- **Hidden flaws in the OpenSCAD source.** `fan_shroud` is called without its `fn` argument, so OpenSCAD's default of 30 segments draws the shroud as a 30-sided polygon against a 60-sided duct cut. Two duct-cut cones also differ by about 0.002 mm, leaving a sliver of material. These are the likely causes of the Gmsh failures.
- **Neither tool flags slivers.** The first SolidCraft model copied the sliver faithfully. It showed up only as badly shaped Gmsh elements, and disappeared when both cuts used one cone.
- **Agreement.** The two models' volumes agree within 0.15%; the difference is the polygonal shroud.

## Recommendation

| Use | Tool | Notes |
|-----|------|-------|
| Parts that need stress analysis: arms, tilt pods, mounts | SolidCraft | Write with named parameters; pin the version at 0.53.0 |
| Parts that don't need stress analysis, and existing assemblies | OpenSCAD | Keep; voxel FEM is enough for stiffness checks |
| Any source | — | Avoid near-coincident cutting surfaces; reuse one cutter for faces meant to coincide |

Recheck this comparison when SolidCraft reaches 1.0 or OpenSCAD 2026.11 is released. The 2026.11 release candidate adds Manifold geometry changes but no STEP export.

## Known Quirks

Found modelling the bicopter's wire feet (store iteration `bicopter/gear/5`, 2026-12-16). SolidCraft 0.53.0 loses the inertia of a 2.0 mm wire arc joined to its straight stem, and fails the same boolean join at 2.2 mm with an open intersection loop. Keeping the stem a separate touching body avoids both. `solid.revolve` turns by its default convention (`sketch_normal`) about the sketch's normal, whichever way the axis `dir` points: reversing `dir` did not reverse the arc, a negative angle did. Check a revolved body's bounding box; the overlap check caught it here.

## Related Concepts

- [Design Iteration Reports](design-iteration-reports.md) — the quad-0002 report and the tetrahedral mesh route
- [Agentic CAD Tooling](agentic-cad-landscape.md) — SolidCraft among other agent CAD tools
- [Meshing](meshing.md) — Gmsh and geometry checks
- [FEM Solvers](fem-solvers.md) — CalculiX element choice
- [Droneship Test-Bench Build](../builds/droneship-test-bench.md) — the shroud mount's build

## Sources

- [SolidCraft model of the shroud mount](../../../../CAD/quad/ducted-motor-mount/ducted_motor_mount_4in_prop.json) and OpenSCAD source `CAD/parts/ducted_motor_mount_4in_prop.scad` — 2026-12-01
- [Sample iteration quad-0002](../../../../report/iterations/quad-0002/run.sh) and its PDF report — 2026-12-01
- [tangency-labs/solidcraft v0.53.0 release](https://github.com/tangency-labs/solidcraft/releases/tag/v0.53.0) — 2026-12-01
- [OpenSCAD-2026.11-RC1 announcement](https://lists.openscad.org/empathy/thread/MEJGNY2JMK6SUG4IMEJVMIUII2BHFBLC) — 2026-12-01
- [OpenSCAD issue #6934: STEP export](https://github.com/openscad/openscad/issues/6934) — 2026-12-01
- Store iteration `bicopter/gear/5`, `CAD/bicopter/gear/gear.py` — 2026-12-16

<!-- linted: 2026-12-27 -->
