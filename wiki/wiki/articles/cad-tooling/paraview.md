# ParaView

ParaView is an open-source 3D visualization application for scientific data, used here to view finite element results as coloured 3D models, as of 2026-11-29.

## Overview

ParaView is a Kitware project under the BSD-3-Clause license. It reads simulation output in VTK formats and renders it with colour maps, which makes it the standard open-source tool for viewing FEM and CFD results in 3D. Stress or displacement can be coloured onto the deformed geometry, with a legend, which is the look of a CAD-app stress plot.

ParaView has no native reader for CalculiX `.frd` results. Output has to be converted first, usually with `ccx2paraview` (see below). The `sim/` pipeline's OpenFOAM results are read directly, so this matters only for structural runs.

## Install

| Route | Version | Notes |
|-------|---------|-------|
| Ubuntu 24.04 archive (`apt install paraview`) | 5.11.2 | Verified from the local index. Several releases behind current. |
| conda-forge (`conda install conda-forge::paraview`) | Up to 6.1.1 | Reported in search results; not installed or tested here. |
| Flathub (`org.paraview.ParaView`) | Not checked | Listing seen in search results; maintenance not verified. |
| pip | None official | A Kitware forum reply calls a wheel "really difficult." Current status unverified. |

The official download page was not readable from the research agent's fetch, so the recommended route is not confirmed. ParaView 6.0 requires NVIDIA driver 525.60.13 or later on Linux, and 570.33 is recommended. Version 6.0.0 shipped with a broken default "Fast" colour map, fixed in 6.0.1.

## Reading CalculiX Results

No native reader exists. A feature request from 2021 is still open with no commitment from the maintainers.

[ccx2paraview](https://github.com/Krande/ccx2paraview) (GPL-3.0, by Ihor Mirzov) converts a `.frd` file:

```
ccx2paraview jobname.frd vtu
```

It writes `.vtu`, or `.vtk`, plus a `.pvd` file for multi-step results. Two cautions apply:

- Stress and strain tensors arrive as numbered components (xx, yy, zz, xy, yz, zx), followed by von Mises and principal values. The field names must be set by hand in ParaView.
- The conversion needs a lot of RAM. The maintainer recommends ASCII `.frd` output, which the deck requests with `*NODE FILE` and `*EL FILE`.
- The results are nodal values extrapolated from the integration points, not the raw integration-point stresses.

Alternatives are Calmed (writes a single `.rmed` file) and frd2vtu, whose license was not checked.

## Scripting and Headless Rendering

`pvbatch` runs ParaView scripts without the GUI. ParaView 6.0 uses one package that tries X, then EGL, then OSMesa, so the rendering backend depends on the build:

| Backend | Needs |
|---------|-------|
| EGL | A GPU driver with EGL support |
| OSMesa | A build compiled with OSMesa; suits CPU-only machines |
| xvfb | The `xvfb` package and a non-headless build; the simplest fallback |

The Ubuntu 24.04 apt package (5.11.2) depends on `libglx0`, `libx11-6` and Qt 5, and lists no EGL or OSMesa libraries (checked locally). Expect its `pvbatch` to need `xvfb-run`; this is inferred from the dependencies, not tested. [Visualization and Reporting](visualization-reporting.md) describes a lighter PyVista route.

Installing extra Python packages for the ParaView Python: create a venv with `pvpython`, then install into it with pip or uv. The 2008-era crash message "bad X server connection" appears in old `pvbatch` builds; it is not expected on current releases.

## Agent Integration

[LLNL/paraview_mcp](https://github.com/LLNL/paraview_mcp) is the only ParaView MCP server found. It is BSD-3-Clause with about 74 stars and 12 commits, and it connects an LLM to ParaView through MCP with viewport feedback. It needs a running GUI with `pvserver --multi-clients`, and the README warns that this client/server connection is deprecated in recent ParaView and may be unstable. The project is described in [arXiv:2505.07064](https://arxiv.org/abs/2505.07064).

## Community

Questions go to the [ParaView Discourse](https://discourse.paraview.org) (support category). The old paraview mailing list is retired. Activity levels were not measured.

## Related Concepts

- [FreeCAD](freecad.md) — renders CalculiX results on the 3D model with a colour map, without a separate viewer
- [FEM Solvers](fem-solvers.md) — the solvers whose output ParaView reads
- [Agentic CAD Tooling](agentic-cad-landscape.md) — the CAD generators that produce the geometry
- [Visualization and Reporting](visualization-reporting.md) — PyVista and other headless render routes

## Sources

- [ParaView license](https://paraview.org/license) — 2026-11-29
- [ParaView downloads](https://www.paraview.org/download/) — 2026-11-29
- [ParaView 6.0.0 release notes](https://www.kitware.com/paraview-6-0-0-release-notes/) — 2026-11-29
- [ParaView 6.0.1 release notes](https://www.kitware.com/paraview-6-0-1-release-notes/) — 2026-11-29
- [ParaView Discourse: CalculiX native support request](https://discourse.paraview.org/t/calculix-format-native-support-frd/7807) — 2026-11-29
- [ccx2paraview](https://github.com/Krande/ccx2paraview) — 2026-11-29
- [ccx2paraview on PyPI](https://pypi.org/project/ccx2paraview) — 2026-11-29
- [ParaView offscreen rendering](https://www.paraview.org/paraview-docs/v6.0.0/cxx/Offscreen.html) — 2026-11-29
- [ParaView Discourse: headless EGL rendering](https://discourse.paraview.org/t/straight-forward-headless-x-less-rendering-with-egl-nvidia-gpu-paraview-v5-8-1/5879) — 2026-11-29
- [LLNL/paraview_mcp](https://github.com/LLNL/paraview_mcp) — 2026-11-29
- [arXiv:2505.07064](https://arxiv.org/abs/2505.07064) — 2026-11-29
- [conda-forge paraview](https://anaconda.org/conda-forge/paraview) — 2026-11-29

<!-- linted: 2026-12-27 -->
