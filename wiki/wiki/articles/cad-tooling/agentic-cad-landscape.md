# Agentic CAD Tooling

Software that lets an AI agent or LLM generate, edit or export CAD geometry, as of 2026-11-29.

## Overview

The most complete public survey is the [awesome-cad-agent](https://github.com/mlightcad/awesome-cad-agent) list. It has 41 listings covering 34 unique projects, grouped into applications, MCP servers, agents, skills, harness plugins, SDKs, benchmarks and research. The list shows no licenses, star counts or dates for most entries, so each candidate below was checked against its own repository.

The list states its selection criteria: a preference for more than 100 GitHub stars, and projects that are "actively maintained or technically significant." Star counts are "indicative" and not a hard requirement. Nothing in the list says how submissions are reviewed.

The most-starred entries are general-purpose tools and libraries. Scripted geometry libraries such as [build123d](https://github.com/gumyr/build123d) (3.9k stars) provide the underlying modeling, and most agent tools sit on top of them or on OpenSCAD. The agent-specific repositories checked here are small, with 6 to 203 stars, and most show no commit dates on their pages.

## Categories

| Category | Entries | What it contains |
|----------|---------|------------------|
| AI-native CAD applications | 5 | Full CAD programs with agent access: SolidCraft, vcad, CADCraft, OpenCAD Studio, MLightCAD |
| CAD MCP servers | 10 | Bridges between an MCP client and a CAD program or library |
| CAD agents | 4 | Text- or image-to-CAD systems: CADAM, FreeCAD AI, Forgent3D, Multi-Agent CAD (MAC) |
| CAD agent skills | 6 | Instruction packs for coding agents, including Blender and AutoCAD |
| Illustration | 2 | Anatomy and Inkworks produce visuals, not CAD geometry |
| Harness plugins | 3 | Claude Code and Codex plugin wrappers |
| Infrastructure and SDKs | 4 | Libraries and toolkits for agent-driven modeling |
| Benchmarks | 2 | CADGenBench and BenchCAD, for scoring generated CAD code |
| Research | 1 | NURBGen, a text-to-NURBS model |

## Candidates for This Project

The project needs geometry that can be exported as STEP or STL and meshed by Gmsh on Linux. The table lists only entries checked directly against their repositories. Snapshot date: 2026-11-29.

| Tool | Kernel or backend | License | Stars | Linux install | Exports | Notes |
|------|-------------------|---------|-------|---------------|---------|-------|
| [text-to-cad](https://github.com/earthtojake/text-to-cad) | build123d on OpenCASCADE; also uses Blender, CalculiX and KiCad | MIT | 27.8k | `curl ... install.sh \| sh` | STEP, STL, 3MF, GLB, DXF (2D) | Broadest scope. The installer pipes a script to `sh` and enables auto-updates. |
| [SimpleCADAPI](https://github.com/PhySpace/SimpleCADAPI) | Native C++ OpenCASCADE, bundled in the wheel | Apache-2.0 | 203 | `pip install "simplecadapi[editor]"`; Python 3.10–3.13 | STEP, STL, OBJ | Python SDK plus a skill. Benchmark claims in the README are vendor-reported and unverified. |
| [build123d](https://github.com/gumyr/build123d) | OpenCASCADE | Apache-2.0 | 3.9k | `pip install build123d` | STEP, STL | A scripting library, not an agent. Other tools use it. |
| [OpenSCAD MCP](https://github.com/RobertCoop/openscad-mcp) | OpenSCAD (CSG) | MIT | 178 | `uvx openscad-mcp`; needs OpenSCAD installed; headless PNG needs `xvfb-run` | STL, 3MF, DXF, SVG and others. No STEP. | Matches the planned shroud design, which revolves a profile with OpenSCAD `rotate_extrude`. |
| [mesh2cad](https://github.com/emirmrkaljevic/mesh2cad) | Not named in the README; likely OpenCASCADE, which the cadquery extra uses | MIT | 162 | `pip install mesh2cad` | Writes STEP and CadQuery, OpenSCAD or FreeCAD scripts. Takes STL in. | Converts a mesh to editable CAD. Useful for importing a prop someone else modeled. |

Two scripted-CAD MCP servers were checked on PyPI:

- **[build123d-mcp](https://github.com/pzfreo/build123d-mcp)** 0.3.91 (Apache license, PyPI checked). A research agent read its PyPI page: it keeps a persistent modelling session, renders previews, measures volume and bounding box, checks printability and fit, and exports STEP, STL, DXF and SVG. The source was not read. It is the most agent-ready geometry option found.
- **[cadquery-mcp](https://github.com/CadQuery/cadquery-contrib/tree/master/mcp-server)** 0.1.0 (Apache-2.0, PyPI checked). An official server in CadQuery's `cadquery-contrib` repository; maintenance not checked. CadQuery itself is Apache-2.0 with about 6.2k stars and installs with pip or conda.

FreeCAD MCP servers are covered in [FreeCAD](freecad.md). Other entries were listed but not checked: CADAM, FreeCAD AI, Multi-Agent CAD (MAC) and CAD-Agent-Hub.

## AI-Native CAD Applications

The five applications in the list were checked against their own repositories on 2026-11-29. Star counts and licenses for SolidCraft and CADCraft were confirmed through the GitHub API. All five have an MCP server, and none has FEM or CFD features.

| Application | License | Stars | Linux | 3D and STEP/STL | Agent interface | Fit |
|-------------|---------|-------|-------|-----------------|-----------------|-----|
| [SolidCraft](https://github.com/tangency-labs/solidcraft) | MIT or Apache-2.0; brand assets restricted | 19,122 | x86_64 AppImage, .deb, Flatpak, Snap and a CLI tarball (v0.52.0, 2026-11-29); an aarch64 CLI tarball since at least v0.53.0, in use here on a Raspberry Pi | Parametric 3D, own kernel. STEP, IGES, STL, 3MF, OBJ, glTF, URDF | `solidcraft-cli mcp`; headless sessions or `--connect` to the desktop app; JSON scripts via `solidcraft-cli run` | Best candidate. Tested 2026-12-01 (v0.53.0): STEP meshed by Gmsh and solved; see [Design Iteration Reports](design-iteration-reports.md) |
| [vcad](https://github.com/muni-works/vcad) | Apache-2.0 (LICENSE); npm `@vcad/mcp` says MIT | 455 | Desktop app is macOS 15+ only; `cargo install vcad` on Linux untested | Own B-rep kernel. STEP AP214, STL, GLB | MCP with inspect, render, clearance, design-for-manufacturing and parameter-gradient tools | Not usable until a Linux build is confirmed |
| [OpenCAD Studio](https://github.com/HakanSeven12/OpenCADStudio) | GPL-3.0 (LICENSE) | About 4.3k | AppImage, Flatpak, Snap | DWG/DXF first; 3D primitives and booleans. STEP and STL export per README, not exposed through MCP | `--mcp`, `--serve`, `--http`; 20 MCP tools, mostly 2D | Poor fit today |
| [CADCraft](https://github.com/storytold/cadcraft) | MIT or Apache-2.0 | 8,608 | AppImage, Flatpak, .deb, .rpm | 2D drafting only. No STEP or STL | `cadcraft-cli mcp` | Not a fit |
| [MLightCAD](https://github.com/mlightcad/cad-viewer) | MIT (LICENSE); DWG converter GPL-3.0 | About 1.3k | Browser; npm packages | 2D DWG/DXF only. No STEP or STL | Built-in assistant (user API key) and `@mlightcad/cad-mcp-server` | Not a fit |

Cautions:

- SolidCraft and CADCraft repositories were both created on 2026-10-07 and gained thousands of stars within two months. SolidCraft is pre-1.0 with near-daily releases, so pin a version. A secondary article says it was "written by AI in 10 days" (unverified).
- vcad's crates.io entry links to `ecto/vcad`, not `muni-works/vcad`; likely the same project, unconfirmed.
- MLightCAD is made by the organization that publishes the awesome-cad-agent list.
- SolidCraft 0.53.0 passed the STEP-to-Gmsh test on 2026-12-01: the shroud mount, redrawn as a JSON script of primitives and Booleans, matched the OpenSCAD volume within 0.15% and meshed into valid second-order tetrahedra with `gmsh -optimize_ho`. The CLI tarball unpacks and runs without installation. Headless `snapshot` renders worked. Entries that require Windows or a commercial CAD program are not candidates here: AutoCAD-MCP, the SolidWorks entries and RhinoMCP.

### Not yet evaluated: Sculta

[Sculta](https://github.com/wrong-nebula/sculta) was not in the 2026-11-29 survey and was not considered when SolidCraft was chosen. It was found on 2026-12-17. Everything below is the maker's own claim or a secondary listing. None of it has been tested here.

- A headless CAD engine for agents, written in Rust. Models are written in its own language, Sculta-Pipe.
- It checks that each part is a closed solid.
- Exports STEP, STL, 3MF, GLB and PNG renders.
- Interfaces: CLI, MCP server, WASM and a Rust library.
- License GPL-3.0. That is fine for internal use, but a tighter license than SolidCraft's MIT/Apache-2.0.
- The maker's benchmark reports 95.5% task success, against 79.1% for Blender's Python interface. It has not been reproduced, and SolidCraft was not in the benchmark.

Unknown: whether it can give what [`cadcheck.py`](design-iteration-store.md) needs from SolidCraft. That means volumes, overlaps between parts, gaps, posed tilt sweeps and blocked assembly steps. It is also unknown whether its STEP output meshes in Gmsh.

**Follow-up (open):** evaluate Sculta as an alternative to SolidCraft, as a separate tooling task. Rebuild one part, such as the bicopter tray, in Sculta. Compare script length, the attempts an agent needs, run time, and which `cadcheck` functions it can support. Then run the STEP-to-Gmsh test that SolidCraft passed.

Forgent3D's README says its desktop repository is in maintenance mode and points to a skills repository instead.

## Fit With the Shroud Pipeline

The [shroud simulation](../builds/shroud-simulation.md) pipeline runs `config → mesh (Gmsh) → solve (OpenFOAM) → score`. Any agent tool used with it must end in a STEP or STL file that Gmsh can read. Among the candidates, build123d with `build123d-mcp`, SolidCraft, OpenSCAD MCP and text-to-cad have the most direct route to that output. SolidCraft is the one in use here: its STEP output is meshed by Gmsh for FEM, and the bicopter's parts drawn in it are solved in OpenFOAM. The other tools' output has not been tested with either. The full loop, including FEM, reporting and fabrication, is described in [Agent Design Loop](agent-design-loop.md).

## Cautions

- Star counts are a snapshot, and many agent-specific repositories are small. FEP Agent Hub has 7 stars and 3 commits, and the dolfinx-MCP repository has 6 stars.
- Several entries are listed as active on their pages but show no last-commit date in the fetched text. Check commit history before depending on one.
- Vendor and author benchmark claims (SimpleCADAPI, dolfinx-mcp) have not been verified.

## Related Concepts

- [OpenSCAD and SolidCraft for Agents](openscad-vs-solidcraft.md) — hands-on comparison after modelling one part in both
- [OpenCASCADE](opencascade.md) — the geometry kernel under most of the STEP-producing tools above
- [FEM Solvers](fem-solvers.md) — solvers and their agent integrations, the other half of the agentic pipeline
- [FreeCAD](freecad.md) — parametric CAD with a CalculiX FEM workbench; its MCP servers are covered there
- [ParaView](paraview.md) — visualization of the solver output
- [Agent Design Loop](agent-design-loop.md) — the full iteration loop these tools feed
- [Meshing](meshing.md) — checking and meshing the exported geometry
- [Aero Design Tools](aero-design-tools.md) — sizing and propeller or duct codes used before CAD
- [Fan Shroud Simulation Investigation](../builds/shroud-simulation.md) — the project that would consume this geometry

## Sources

- [mlightcad/awesome-cad-agent](https://github.com/mlightcad/awesome-cad-agent) — 2026-11-29
- [earthtojake/text-to-cad](https://github.com/earthtojake/text-to-cad) — 2026-11-29
- [PhySpace/SimpleCADAPI](https://github.com/PhySpace/SimpleCADAPI) — 2026-11-29
- [gumyr/build123d](https://github.com/gumyr/build123d) — 2026-11-29
- [RobertCoop/openscad-mcp](https://github.com/RobertCoop/openscad-mcp) — 2026-11-29
- [emirmrkaljevic/mesh2cad](https://github.com/emirmrkaljevic/mesh2cad) — 2026-11-29
- [Forgent3D desktop repository](https://github.com/forgent3d/forgent3d-desktop) — 2026-11-29
- [build123d-mcp on PyPI](https://pypi.org/project/build123d-mcp/) — 2026-11-29
- [cadquery-mcp on PyPI](https://pypi.org/project/cadquery-mcp/) — 2026-11-29
- [CadQuery/cadquery](https://github.com/CadQuery/cadquery) — 2026-11-29
- [tangency-labs/solidcraft](https://github.com/tangency-labs/solidcraft) — 2026-11-29
- [muni-works/vcad](https://github.com/muni-works/vcad) — 2026-11-29
- [HakanSeven12/OpenCADStudio](https://github.com/HakanSeven12/OpenCADStudio) — 2026-11-29
- [storytold/cadcraft](https://github.com/storytold/cadcraft) — 2026-11-29
- [mlightcad/cad-viewer](https://github.com/mlightcad/cad-viewer) — 2026-11-29
- [wrong-nebula/sculta SKILL.md](https://raw.githubusercontent.com/wrong-nebula/sculta/main/SKILL.md) (dead link, 2026-12-23) — 2026-12-17
- [Codrops: Sculta](https://tympanus.net/codrops/discover/sculta/) — 2026-12-17
- [ai-tldr: Sculta](https://ai-tldr.dev/tools/sculta/index.md) — 2026-12-17
- [AlternativeTo: Sculta](https://alternativeto.net/software/sculta/about/) — 2026-12-17

<!-- linted: 2026-12-27 -->
