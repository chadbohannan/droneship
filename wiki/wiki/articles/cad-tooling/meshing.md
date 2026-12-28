# Meshing

Tools for checking CAD geometry and turning it into meshes for OpenFOAM and CalculiX in an automated loop, as of 2026-11-29.

## Overview

Every simulation in the [agent design loop](agent-design-loop.md) starts with a mesh, and mesh failures are the most common way an automated loop breaks. Agent-generated geometry fails in predictable ways: open or non-manifold STL, self-intersections, tiny edges from STEP tolerances, and bad faces after boolean operations. A loop needs a check step before meshing and a quality gate after it.

Gmsh serves both CFD and FEM here. The [shroud simulation](../builds/shroud-simulation.md) pipeline calls the `gmsh` command-line tool from apt to build an axisymmetric wedge mesh, and the structural checks mesh SolidCraft's STEP files with it into C3D10 tetrahedra for CalculiX.

## Gmsh

| Item | Value |
|------|-------|
| License | GPL-2.0-or-later with a linking exception (gmsh.info; LICENSE file not read) |
| Upstream | 4.15.2, released 2026-03-24 |
| Ubuntu 24.04 apt | `gmsh` and `python3-gmsh` 4.12.1 (verified in the local index). Only the CLI is installed here. |
| pip | `pip install gmsh` gives 4.15.2 wheels for Linux x86_64 |
| STEP import | Through the OpenCASCADE kernel (`Merge` or `ShapeFromFile`); Python `gmsh.model.occ.importShapes` (signature unverified) |
| CalculiX output | `-format inp` or `Mesh.Format = 39` writes Abaqus/CalculiX `.inp` |
| OpenFOAM output | `.msh` converted with OpenFOAM's `gmshToFoam` |
| MCP server | None found |

### Quality Metrics

The Python API returns per-element quality with `gmsh.model.mesh.getElementQualities(elementTags, qualityName)`. Accepted names in the 4.15.2 manual include `minDetJac`, `minSJ`, `minSICN`, `minSIGE`, `gamma`, `minEdge`, `maxEdge` and `volume`. Fail any mesh with `minDetJac <= 0` (inverted elements). Thresholds for SICN and gamma are a project choice.

### Second-Order Elements for CalculiX

Set `Mesh.ElementOrder = 2` and `Mesh.SecondOrderIncomplete = 1` for 10-node tetrahedra (C3D10). A [CalculiX forum thread](https://calculix.discourse.group/t/gmsh-and-only-c3d10-elements/2859) reports that Gmsh writes the last two C3D10 node IDs swapped relative to CalculiX's ordering. Whether 4.15 still does this is unverified, so check a known case before trusting C3D10 stresses. A Physical Volume is required for volume elements to be written to `.inp`.

> **Note:** On the cantilever check, plain linear bricks (C3D8) showed shear locking: −10.2% tip-deflection error at 40×4×4. Incompatible-mode bricks (C3D8I) on the same mesh gave −0.68%. See [FEM Solvers](fem-solvers.md).

### Boundary-Layer Fields

A `BoundaryLayer` field grows thin cell layers from walls in 2D meshes. If the total layer thickness exceeds about half the thinnest wall section, layers grown from both sides of the wall and around sharp corners intersect. Gmsh 4.12.1 does not stop on this. With quad recombination on (`Recombine Surface`), it segfaults in `removeTwoQuadsNodes` during `recombineIntoQuads` (exit −11 from a subprocess, 139 from a shell), with no error in the log beyond the last "Meshing surface" line. With recombination off, the same mesh fails with "intersections in the 1D mesh" on Gmsh's internal boundary-layer curves (tags such as 444444) and "Edge not recovered".

The failure depends on mesh resolution: the same geometry and layer thickness can mesh at one cell size and crash at a finer one. The warning "Cannot apply Blossom: odd number of triangles" is harmless and appears in good meshes too.

To catch it:

1. Keep the layer thickness below half the thinnest wall section the layers grow from.
2. Before meshing in 3D, run `gmsh -2` on the `.geo` and fail on "intersections" in the log.
3. When the `gmsh` subprocess exits with −11, report the last log lines with the failure.

See [Fan Shroud Simulation Investigation](../builds/shroud-simulation.md#fine-mesh-crash-with-wall-layers) for the case that found this.

## OpenFOAM Meshers

- **snappyHexMesh** needs STL or OBJ surfaces in `constant/triSurface`, a background `blockMesh` and a `snappyHexMeshDict`. `-checkGeometry` checks the surfaces. It is driven entirely by text dictionaries.
- **cfMesh** is GPL-3.0-or-later (SourceForge listing). Its maintenance signals are weaker than snappyHexMesh's.
- **checkMesh** prints non-orthogonality, skewness and a final "Mesh OK" or a failure list. Whether its exit code reflects failure is unverified, so parse the text.

## Other Meshers and Converters

| Tool | License | Install | Notes |
|------|---------|---------|-------|
| [meshio](https://pypi.org/project/meshio/) | MIT | `pip install meshio` | 5.3.5 (2024-01-31). Reads and writes `.inp`, `.msh`, `.vtu`, STL and more. Does not read CalculiX `.frd`. |
| [Netgen](https://pypi.org/project/netgen-occt/) | LGPL-2.1 | `pip install netgen-occt` (8.0.1.post1) | OpenCASCADE-based; STEP support not stated on PyPI |
| [NGSolve](https://pypi.org/project/ngsolve/) | LGPL-2.1-only | `pip install ngsolve` (6.2.2608) | Netgen's FEM companion |

## Geometry Check and Repair

| Tool | License | Install | Use |
|------|---------|---------|-----|
| [trimesh](https://github.com/mikedh/trimesh) | MIT | `pip install trimesh` (not in apt here) | `is_watertight`, `is_winding_consistent`; simple repairs |
| [ADMesh](https://github.com/admesh/admesh) | GPL-2.0 (COPYING) | `apt install admesh` (0.98.5, verified in the local index) | STL check, hole fill, normal repair |
| [PyMeshFix](https://pypi.org/project/pymeshfix/) | GPL/AGPL (sources disagree) | `pip install pymeshfix` (0.18.1, 2026-04-23) | Repairs self-intersections and degenerate faces |
| PyMeshLab | GPL-3.0 (unverified) | pip | MeshLab filters from Python |

Run copyleft tools as separate programs rather than importing them into permissively licensed code.

**Near-coincident faces in SolidCraft Booleans break Gmsh.** SolidCraft's STEP keeps a sliver or a seam wherever two joined or cut solids have faces, or a face and an edge, that almost touch. Gmsh then fails with "Invalid boundary mesh (overlapping facets)" and "No elements in volume". The bicopter has hit this six times (airframe/9, 2026-12-19, and tilt-pod/12 and 13, 2026-12-27):

- A cut that stopped a fraction of a millimetre short of a face left a thin skin.
- The tilt stop's sector shared the boss's cylinder.
- The tie tube's socket nicked the boss.
- The pod's printed shaft ended with its end face on a surface of the duct wall. That one meshed at a 6.05 mm radius only by chance, and failed at every radius from 5.976 to 6.0.
- The arm's far end met the round motor seat almost exactly at its edge. The slot cut the same day was suspected first, because leaving it out made the mesh work.
- **Raising a part onto a shared plane (tilt-pod/13).** With the shaft's underside 0.015 mm over the plane of the duct's rim, and spokes that ended at 53.90 mm against a leaning wall that starts at 53.91 there, the mesh failed. It worked with a flat foot under the shaft, level with the rim, and the spokes carried 0.15 mm into the wall. The two were changed together, so which one mattered is not known.

**Find the place, do not guess it.** Mesh with Gmsh's `-format inp`, compute each tetrahedron's volume over its longest edge cubed, and list the centres of the worst 25. The bad ones cluster at the fault.

The fixes share one rule: end a cut on a face, or carry it at least 0.3 mm past; inset coincident cylinders by about 0.3 mm; bury a joined feature's end inside the body it joins. When a mesh fails after a small dimension change, look for a face the change brought into contact before suspecting the dimension itself.

## Recommended Check Sequence

1. Export STEP and STL from the CAD tool.
2. Check the STL with trimesh: `is_watertight` and `is_winding_consistent` must both be true.
3. On failure, repair with ADMesh or PyMeshFix and check again. Report repeated failure to the agent as a constraint violation.
4. Mesh with Gmsh from the STEP file. Fail on `minDetJac <= 0`. With boundary-layer fields, check the 2D mesh for intersections first (see [Boundary-Layer Fields](#boundary-layer-fields)).
5. For OpenFOAM, run `checkMesh` and require "Mesh OK".
6. Log the versions of every tool used.

## Related Concepts

- [Agent Design Loop](agent-design-loop.md) — where meshing sits in the iteration loop
- [CFD Tooling](cfd-tooling.md) — the OpenFOAM solvers these meshes feed
- [FEM Solvers](fem-solvers.md) — CalculiX element choice
- [OpenCASCADE](opencascade.md) — the kernel behind Gmsh's STEP import
- [Fan Shroud Simulation Investigation](../builds/shroud-simulation.md) — the existing Gmsh wedge mesh

## Sources

- [Gmsh](https://gmsh.info/) — 2026-11-29
- [Gmsh reference manual](https://gmsh.info/doc/texinfo/gmsh.html) — 2026-11-29
- [gmsh on PyPI](https://pypi.org/project/gmsh/) — 2026-11-29
- [Ubuntu noble gmsh package](https://packages.ubuntu.com/noble/gmsh) — 2026-11-29
- [CalculiX forum: Gmsh and C3D10 elements](https://calculix.discourse.group/t/gmsh-and-only-c3d10-elements/2859) — 2026-11-29
- [meshio on PyPI](https://pypi.org/project/meshio/) — 2026-11-29
- [netgen-occt on PyPI](https://pypi.org/project/netgen-occt/) — 2026-11-29
- [ngsolve on PyPI](https://pypi.org/project/ngsolve/) — 2026-11-29
- [mikedh/trimesh](https://github.com/mikedh/trimesh) — 2026-11-29
- [admesh/admesh](https://github.com/admesh/admesh) — 2026-11-29
- [pymeshfix on PyPI](https://pypi.org/project/pymeshfix/) — 2026-11-29

<!-- linted: 2026-12-27 -->
