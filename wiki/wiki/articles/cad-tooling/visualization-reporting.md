# Visualization and Reporting

Headless routes to CAD-style stress heatmaps and flow-field images for human review of agent iterations, as of 2026-11-29.

## Overview

A human overseeing an agent needs to see each design as a picture: the part coloured by von Mises stress, and the flow around it. The images must come from scripts with no display, so the loop can run unattended. The project's working route is [Design Iteration Reports](design-iteration-reports.md), which draws stress and displacement images with Matplotlib from CalculiX results and prints a PDF report. The PyVista, ParaView and FreeCAD routes below have not been run here.

The most promising route converts CalculiX results to VTK format and renders them off-screen with PyVista. [ParaView](paraview.md) can do the same with more setup. [FreeCAD](freecad.md) shows stress colour maps in its GUI, but no headless export of those images has been confirmed.

## Recommended Route

1. Request stress output in the CalculiX deck (`*EL FILE` with `S`, and `*NODE FILE` with `U`).
2. Convert `.frd` to `.vtu` with ccx2paraview.
3. Load the `.vtu` in PyVista with off-screen rendering, colour by von Mises, optionally warp by displacement, and save a PNG.
4. Read OpenFOAM results with PyVista's OpenFOAM reader (API name unverified) and render the same way.
5. Assemble the PNGs and the scores into a static HTML or Markdown report per iteration.

```python
import pyvista as pv
pv.OFF_SCREEN = True
mesh = pv.read("cantilever.vtu")
p = pv.Plotter(off_screen=True)
p.add_mesh(mesh, scalars="<von Mises field name>", cmap="jet")
p.screenshot("stress.png")
```

The field name depends on how ccx2paraview labels the stress components; check it with `mesh.array_names`. Confidence in this route is medium: each piece is documented, but they have not been run together here.

## Tools

| Tool | License | Install | Headless | Notes |
|------|---------|---------|----------|-------|
| [PyVista](https://github.com/pyvista/pyvista) | MIT | `pip install pyvista` (0.49.x) | Yes, with `pv.OFF_SCREEN = True`; `pv.start_xvfb()` needs the `xvfb` package | About 3.9k stars. EGL or OSMesa use with pip VTK wheels unverified. |
| [ccx2paraview](https://github.com/calculix/ccx2paraview) | GPL-3.0 | `pip install ccx2paraview` (3.2.0, 2024-12-19) | Yes (conversion only) | Library use: `Converter(frd_file, ['vtu']).run()` |
| [trame](https://github.com/Kitware/trame) | Apache-2.0 | `pip install trame` | Server-based | Interactive web apps in Python; heavier than static reports |
| [ParaView](paraview.md) | BSD-3-Clause | apt 5.11.2 | Probably needs `xvfb-run` | See below |

### Other `.frd` Readers

- PyVista's docs list an FRD reader for ASCII files only (search result, unverified).
- `frd2vtu` 0.1.7 on PyPI reads binary FRD; license unverified.
- PyCCX includes a results module that reads `.frd` and `.dat`; license unverified.
- `frd-reader` was reported by a research agent but is not on PyPI under that name.
- meshio does not read `.frd`.

### ParaView from apt

The Ubuntu 24.04 `paraview` 5.11.2 package depends on `libglx0`, `libx11-6` and Qt 5, with no EGL or OSMesa libraries in its dependency list (checked locally). This suggests `pvbatch` needs an X display, so run it under `xvfb-run`. That is an inference from the dependencies, not a test. `xvfb` is available in apt (21.1.12) but not installed.

## MCP Servers

- [LLNL/paraview_mcp](https://github.com/LLNL/paraview_mcp) needs a running ParaView GUI (see [ParaView](paraview.md)).
- [pyvista/pyvista-mcp-server](https://github.com/pyvista/pyvista-mcp-server) is a small demo with a hello-world tool that writes an HTML scene.
- No FreeCAD MCP server renders FEM results. The spkane FreeCAD server has no FEM tools.

## Report Format

A static HTML or Markdown page per iteration is the simplest choice: parameters, scores, constraint pass/fail, stress and flow PNGs, and links to raw files. Jupyter `nbconvert` and Quarto are common alternatives for simulation reports; neither was evaluated here. This project builds an HTML page per iteration and prints it to PDF with headless Google Chrome; see [Design Iteration Reports](design-iteration-reports.md).

## Related Concepts

- [Agent Design Loop](agent-design-loop.md) — where reports fit in the loop
- [Design Iteration Reports](design-iteration-reports.md) — the report tools in use here
- [ParaView](paraview.md) — the full visualization application
- [FreeCAD](freecad.md) — GUI stress colour maps
- [FEM Solvers](fem-solvers.md) — CalculiX output requests
- [CFD Tooling](cfd-tooling.md) — OpenFOAM results

## Sources

- [pyvista/pyvista](https://github.com/pyvista/pyvista) — 2026-11-29
- [PyVista installation](https://docs.pyvista.org/getting-started/installation) — 2026-11-29
- [calculix/ccx2paraview](https://github.com/calculix/ccx2paraview) — 2026-11-29
- [ccx2paraview on PyPI](https://pypi.org/project/ccx2paraview/) — 2026-11-29
- [Kitware/trame](https://github.com/Kitware/trame) — 2026-11-29
- [Ubuntu noble paraview package](https://launchpad.net/ubuntu/noble/+package/paraview) — 2026-11-29
- [frd2vtu on PyPI](https://pypi.org/project/frd2vtu/) — 2026-11-29

<!-- linted: 2026-12-27 -->
