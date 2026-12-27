# OpenCASCADE

OpenCASCADE (OCC, now OpenCASCADE Technology or OCCT) is an open-source C++ geometry library that serves as the modeling kernel for many CAD tools.

## Overview

OpenCASCADE is a boundary-representation (B-rep) kernel. Solids and surfaces are stored as exact faces, edges and vertices rather than as triangle meshes. Booleans (union, cut, intersect), fillets, chamfers and offsets all operate on that exact representation.

It reads and writes STEP and IGES. That is the main reason it matters for this project: Gmsh reads STEP files through it. The project's own CAD tool, SolidCraft, has a kernel of its own and exports STEP. It is not a finite element or CFD tool. Its built-in mesher, `BRepMesh`, produces surface triangulations for display and export only.

The library began as the CAD kernel of Matra Datavision. It is released under LGPL 2.1 with an exception clause, which allows use in commercial software. Scripting access comes from `pythonocc-core` and from higher-level wrappers such as build123d and CadQuery.

## Tools Built on It

| Tool | How it uses OpenCASCADE |
|------|------------------------|
| [build123d](https://github.com/gumyr/build123d) | Python modeling library, Apache-2.0; exports STEP and STL |
| [SimpleCADAPI](https://github.com/PhySpace/SimpleCADAPI) | Native C++ OpenCASCADE bundled in its wheel; exports STEP, STL and OBJ |
| [text-to-cad](https://github.com/earthtojake/text-to-cad) | Models with build123d on OpenCASCADE |
| [mesh2cad](https://github.com/emirmrkaljevic/mesh2cad) | Writes STEP; the README does not name the kernel, but the repository uses the CadQuery extra, which runs on OpenCASCADE |
| FreeCAD | Uses OpenCASCADE as its geometry kernel |

For the agent tools in this list, see [Agentic CAD Tooling](agentic-cad-landscape.md).

## Limits

- OpenCASCADE does not solve physics. [FEM Solvers](fem-solvers.md) and OpenFOAM do the analysis, using meshes made by Gmsh.
- Its B-rep geometry is exact, but meshes derived from it still need checking. Gmsh can fail on small or badly joined faces, and the pipeline's `checkMesh` step is the check for that.

## Related Concepts

- [Agentic CAD Tooling](agentic-cad-landscape.md) — tools that generate OpenCASCADE geometry
- [FEM Solvers](fem-solvers.md) — the analysis side of the same workflow
- [Meshing](meshing.md) — Gmsh reads STEP through this kernel
- [Fan Shroud Simulation Investigation](../builds/shroud-simulation.md) — the CFD pipeline

## Sources

- [OpenCASCADE Technology](https://dev.opencascade.org) — 2026-11-29
- [gumyr/build123d](https://github.com/gumyr/build123d) — 2026-11-29
- [PhySpace/SimpleCADAPI](https://github.com/PhySpace/SimpleCADAPI) — 2026-11-29
- [emirmrkaljevic/mesh2cad](https://github.com/emirmrkaljevic/mesh2cad) — 2026-11-29

<!-- linted: 2026-12-27 -->
