# Fabrication Tooling

Tools for the manufacturing phase that follows design freeze (printability checks, slicing and CAM), material data for the development phase, and the safety limits on letting an agent control a printer, as of 2026-11-29.

## Overview

Manufacturing is a discrete phase. It starts only after a design leaves the iterative development loop described in [Agent Design Loop](agent-design-loop.md) and passes a human design-freeze review. Its input is the frozen STEP and STL files. A manufacturing problem, such as an unprintable overhang, goes back to development as a new constraint rather than being patched here.

Material data is the one part of this article the development phase uses: it sets the stiffness and strength values for FEM. FDM (fused deposition modelling) parts are weaker across layers than along them.

Agent access in this phase stops at checking and slicing. Several MCP servers can start prints and set heater temperatures, which has physical consequences, so an agent should get read-only and slicing tools only.

## Manufacturing Steps

1. Take the frozen STEP and STL files and the design report from the development phase.
2. Run printability checks (watertightness, overhangs, minimum wall thickness).
3. Slice with the target printer and material profile, and record print time and filament mass.
4. Compare the slicer's mass with the CAD mass estimate used during development. A large difference means the infill or density assumption was wrong; return to development if it affects the results.
5. Print or cut, with a human starting the machine.

## Slicer Command-Line Interfaces

| Slicer | License | Linux install | CLI |
|--------|---------|---------------|-----|
| [PrusaSlicer](https://github.com/prusa3d/PrusaSlicer) | AGPL-3.0 | `apt install prusa-slicer` (2.7.2, verified in the local index); upstream recommends Flathub | `--export-gcode`, `--load` config, `--output`, `--info` |
| [OrcaSlicer](https://github.com/SoftFever/OrcaSlicer) | AGPL-3.0 | Flathub or AppImage | `--slice 0`, `--load-settings "process.json;printer.json"`, `--load-filaments`, `--arrange 1`, `--export-3mf` |
| [CuraEngine](https://github.com/Ultimaker/CuraEngine) | AGPL-3.0 | Not in the local apt index; source build | `CuraEngine slice -j <machine.json> -l model.stl -o out.gcode` (man page, unverified); needs Cura's machine definitions |

PrusaSlicer writes the estimated print time and filament used as comments at the end of the G-code, according to forum reports. Grep the G-code for those lines. Estimates are only accurate with the correct printer profile. Verify flags with `prusa-slicer --help` on the installed version, since 2.7.2 is older than upstream.

## Printer MCP Servers

> **Warning:** Do not give an agent tools that start prints, set temperatures or send raw G-code without a human confirmation step. A wrong printer model setting can drive the nozzle into the bed.

| Server | License | Stars | Print control | Safeguards |
|--------|---------|-------|---------------|------------|
| [DMontgomery40/mcp-3D-printer-server](https://github.com/DMontgomery40/mcp-3D-printer-server) | GPL-2.0 | 274 | Starts prints, sets temperatures; covers OctoPrint, Klipper, Prusa, Bambu and others | None: the README says the client's own approval is the only gate |
| [codeofaxel/Kiln](https://github.com/codeofaxel/Kiln) | AGPL-3.0 (commercial option) | 262 | Starts prints | Human approval before each print by default, temperature caps (240 °C hotend, 80 °C bed for unknown printers), build-plate clearance confirmation |
| [schwarztim/bambu-mcp](https://github.com/schwarztim/bambu-mcp) | MIT | 24 | Raw G-code, heaters up to 300 °C | **Do not use.** It embeds a certificate taken from Bambu Connect to get past signed-command firmware. |

Kiln has the strongest safeguards of those reviewed. Its slicing-only tools are safe to expose.

## Printability Checks

Check that each frozen design is printable before slicing it. Watertightness is also checked during development, because meshing needs it.

- **Watertightness:** trimesh `is_watertight` (MIT), ADMesh (GPL-2.0, in apt). See [Meshing](meshing.md).
- **Overhangs and wall thickness:** no library was confirmed, so the project measures both with its own `report/printable.py`; see [Printability](../builds/bicopter-airframe.md#printability). Slicer warnings and support volume are a further check.

## Material Data for FEM

The figures in use, for ABS and PETG from UltiMaker's data sheets, are in [PETG or ABS](../builds/bicopter-airframe.md#petg-or-abs). For PLA no numbers are recorded: values seen in search results could not be confirmed against the source PDFs, and the PLA modulus figures had scrambled labels. Before using a new material's value in FEM:

1. Open the manufacturer technical data sheets (Polymaker, Prusament, Bambu Lab) and record the tensile modulus and strength for both XY and Z orientations, with the test standard (ISO 527 or ASTM D638).
2. Model printed parts as transversely isotropic, with the filament direction as the principal axis. The literature fits these constants from tensile tests on specimens printed in several orientations. No CalculiX worked example was found.
3. Treat orientation effects as study-dependent. [Bembenek et al., Polymers 2022](https://www.mdpi.com/2073-4360/14/12/2446) found orientation affects PLA strength more than modulus, and other PETG studies disagree on the direction of the effect.

### Carbon-Fibre Plate

A Rock West Composites quasi-isotropic laminate page lists a tensile modulus of 6,664,000 and a shear modulus of 2,546,000 with Poisson's ratio 0.309. The page states no units. If the values are psi, they are about 46 GPa and 17.6 GPa. The vendor says they are classical lamination theory estimates for reference only. No independent test data for drone frame plates was found.

## CAM for Carbon Plate

The FreeCAD CAM workbench (LGPL) generates profile toolpaths around 2D outlines, has a simulator, and is scriptable from Python. Which post-processors ship for a given CNC controller was not checked. Kiri:Moto and pycam were not reviewed.

## Related Concepts

- [Agent Design Loop](agent-design-loop.md) — the development phase that precedes manufacturing
- [Meshing](meshing.md) — watertightness checks and repair
- [FEM Solvers](fem-solvers.md) — orthotropic material input in CalculiX
- [FreeCAD](freecad.md) — the CAM workbench
- [Airframes](../airframes/airframes.md) — frame materials and construction

## Sources

- [prusa3d/PrusaSlicer](https://github.com/prusa3d/PrusaSlicer) — 2026-11-29
- [PrusaSlicer command line interface](https://help.prusa3d.com/article/command-line-interface_1789) — 2026-11-29
- [Prusa forum: duration and filament usage from the CLI](https://forum.prusa3d.com/forum/prusaslicer/how-to-get-duration-and-filament-usage-on-cli/) — 2026-11-29
- [OrcaSlicer CLI mode](https://www.orcaslicer.com/wiki/cli/cli_mode) — 2026-11-29
- [SoftFever/OrcaSlicer](https://github.com/SoftFever/OrcaSlicer) — 2026-11-29
- [Ultimaker/CuraEngine](https://github.com/Ultimaker/CuraEngine) — 2026-11-29
- [DMontgomery40/mcp-3D-printer-server](https://github.com/DMontgomery40/mcp-3D-printer-server) — 2026-11-29
- [codeofaxel/Kiln](https://github.com/codeofaxel/Kiln) — 2026-11-29
- [schwarztim/bambu-mcp](https://github.com/schwarztim/bambu-mcp) — 2026-11-29
- [Bembenek et al., Polymers 2022](https://www.mdpi.com/2073-4360/14/12/2446) — 2026-11-29 (abstract only; MDPI blocks automated link checks)
- [Rock West Composites QISO plate](https://www.rockwestcomposites.com/202-11.html) — 2026-11-29 (search result only)

<!-- linted: 2026-12-27 -->
