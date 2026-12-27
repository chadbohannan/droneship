# FreeCAD

FreeCAD is an open-source parametric 3D CAD application whose FEM workbench runs CalculiX and displays results as a stress colour map on the model, as of 2026-11-29.

## Overview

FreeCAD is licensed under LGPL-2.0-or-later and is developed by the FreeCAD Team. It models parts parametrically, imports and exports STEP and STL, and has a Python API. Its FEM workbench can build an analysis from a model, write a CalculiX input deck, run the solver, and show results on the 3D geometry.

FreeCAD's documentation describes the CAD-app stress view the project is after, but that view has not been run in this project. The trade-off is that it needs a display. The headless `freecadcmd` executable runs scripts without the GUI, but it can't show GUI objects, and a headless render path has not been verified.

## Install on Linux

| Route | Version | Notes |
|-------|---------|-------|
| AppImage (official downloads page) | 1.1.4 (stable) | The recommended route for x86_64 and aarch64. |
| Flathub (`org.freecad.FreeCAD`) | Not checked | Listed as an option. |
| Ubuntu 24.04 archive | None | `freecad` has no candidate in the local index. |
| Stable PPA `ppa:freecad-maintainers/freecad-stable` | Not checked | Some wiki translations warn it is unmaintained; current status unverified. |
| Snap | Not checked | Listed on the FreeCAD Linux install page. |

The 1.1 release came out on 24 March 2026. A later point release is reported in a search result, but its number differs between sources, so confirm the current version on the downloads page before installing.

## FEM Workbench

- **Solvers:** CalculiX is the default. Version 1.1 adds Elmer support, and the wiki navigation also lists Mystran and Z88.
- **Files:** the workbench writes a CalculiX `.inp` deck and reads the results back. The input can be edited before the solve.
- **Results:** stress results appear as a colour-mapped model with a Show Result dialog and a Post Pipeline From Result object. Von Mises is available. The colour map has no legend, and the minimum and maximum are read from the task panel.
- **Units:** CalculiX does not handle units, so the model's units must be kept consistent by hand.

The version that first added stress colour maps was not identified.

## Scripting and Export

- **GUI:** `freecad` opens the application.
- **Headless:** `freecadcmd script.py` runs a script and exits. Running without a display by setting `QT_QPA_PLATFORM=offscreen` is unverified.
- **STEP and STL:** both import and export through the standard menus. Python export calls (`Part.export` and `Mesh.export`) are not verified.
- **Bundled OpenCASCADE:** not verified. The only version found was OCCT 7.3 on an older development-cycle page. The FreeCAD-Bundle release notes are the place to check.

## Agent Integration

Three FreeCAD MCP servers were found. None of them clearly exposes FEM.

| Server | License | Stars | Requires | Notes |
|--------|---------|-------|----------|-------|
| [neka-nat/freecad-mcp](https://github.com/neka-nat/freecad-mcp) | MIT | About 3.5k | Running GUI with an RPC add-on | Its README says it can "run FEM analyses." Not headless. |
| [ContextForm/freecad-mcp](https://github.com/ContextForm/freecad-mcp) | Not verified | About 145 | Running GUI | PartDesign, Part, view control, and Python execution. No FEM listed. |
| [spkane/freecad-addon-robust-mcp-server](https://github.com/spkane/freecad-addon-robust-mcp-server) (PyPI `freecad-robust-mcp` 0.8.0, 2026-11-23) | Apache-2.0 and MIT; icons CC-BY-SA-4.0 | 280 | FreeCAD 0.21+ or 1.0+, Python 3.11 | GUI and headless operation; primitives, PartDesign, patterns, views, import/export, macros and a parts library. No FEM or result tools. |

## Known Problems

- **Wayland:** under KWin Wayland the viewport can go blank or white. The workaround is `QT_QPA_PLATFORM=xcb`. A Launchpad report says 0.21.2 crashed on startup under Wayland on Ubuntu 24.04. These reports are dated, and no 2026 status was found.
- **AppImage on some distributions:** a Manjaro forum thread reports launch failures. The report is dated.
- **CalculiX round trip:** an early issue reported that only the mesh, not the full analysis, could be exported to `.inp`. Another round-tripped an `.inp` through standalone CalculiX and back. A forum report describes a PySide2 crash on submit from the GUI, but not from the command line. Current status of all three is unverified.

## Community

The main forum is [devtalk.freecad.org](https://devtalk.freecad.org). A 2025 post reports outages from AI scrapers. The issue tracker is at [tracker.freecad.org](https://tracker.freecad.org). The Discord is bridged to Matrix, but its invite access depends on an admin. Development news comes from the [FreeCAD blog](https://blog.freecad.org). The 2026 annual report mentions turmoil in the community and developers leaving in 2025.

## Related Concepts

- [ParaView](paraview.md) — an alternative for viewing CalculiX results, through a converter
- [Visualization and Reporting](visualization-reporting.md) — headless render routes without FreeCAD
- [FEM Solvers](fem-solvers.md) — the solvers FreeCAD drives
- [OpenCASCADE](opencascade.md) — the geometry kernel FreeCAD is built on
- [Agentic CAD Tooling](agentic-cad-landscape.md) — the wider set of CAD agent tools

## Sources

- [FreeCAD downloads](https://www.freecad.org/downloads.php) — 2026-11-29
- [FreeCAD 1.1 release](https://blog.freecad.org/2026/03/25/freecad-version-1-1-released/) — 2026-11-29
- [FreeCAD 1.1.1 release](https://blog.freecad.org/2026/04/15/freecad-1-1-1-released/) — 2026-11-29
- [FreeCAD wiki: FEM CalculiX](https://reqrefusion.github.io/FreeCAD-Documentation-html/wiki/FEM_CalculiX.html) — 2026-11-29
- [FreeCAD wiki: Import and export](https://reqrefusion.github.io/FreeCAD-Documentation-html/wiki/Import_Export.html) — 2026-11-29
- FreeCAD 1.1 FEM upgrades (AlternativeTo news item; the page returns 403 to automated checks, so its content is unverified) — 2026-11-29
- [FreeCAD Linux install](https://wiki.freecad.org/Install_on_Linux) — 2026-11-29
- [neka-nat/freecad-mcp](https://github.com/neka-nat/freecad-mcp) — 2026-11-29
- [ContextForm/freecad-mcp](https://github.com/ContextForm/freecad-mcp) — 2026-11-29
- [freecad-robust-mcp on PyPI](https://pypi.org/project/freecad-robust-mcp/) — 2026-11-29
- [spkane/freecad-addon-robust-mcp-server](https://github.com/spkane/freecad-addon-robust-mcp-server) — 2026-11-29
- [FreeCAD issue #13893 (Wayland)](https://github.com/FreeCAD/FreeCAD/issues/13893) — 2026-11-29
- [FreeCAD issue #14130 (CalculiX round trip)](https://github.com/FreeCAD/FreeCAD/issues/14130) — 2026-11-29
- [FreeCAD issue #14132 (CalculiX export)](https://github.com/FreeCAD/FreeCAD/issues/14132) — 2026-11-29
- [FreeCAD forum performance issues](https://blog.freecad.org/2025/01/30/freecad-forum-performance-issues/) — 2026-11-29

<!-- linted: 2026-12-27 -->
