# FEM Solvers

Finite element solvers for structural and multiphysics analysis, compared on license, Linux packaging and agent integrations, as of 2026-11-29.

## Overview

Finite element analysis (FEM) answers the project's structural questions, such as arm stiffness, tip gap and stress under thrust and landing loads. CalculiX does it, on tetrahedra meshed by Gmsh from SolidCraft's STEP files (see [Design Iteration Reports](design-iteration-reports.md#structural-method)). Airflow, as in the [shroud simulation](../builds/shroud-simulation.md), is computational fluid dynamics (CFD), solved with OpenFOAM. The other solvers here were surveyed and not adopted.

Each solver below was checked against its license file or README and its Linux install route. Community and agent-integration findings come from search results and repository pages, and are marked where unverified. Local apt results are from this workstation (Linux Mint 22.2, Ubuntu 24.04 base).

## Comparison

| Solver | License | Linux install | Community | Agent integrations |
|--------|---------|---------------|-----------|--------------------|
| [FEniCSx / dolfinx](https://github.com/FEniCS/dolfinx) | LGPL-3.0-or-later (README; COPYING.LESSER in repo) | Ubuntu PPA `ppa:fenics-packages/fenics`, package `fenicsx` (per the FEniCS download page; not installed here). Not in the Ubuntu 24.04 (noble) archive on the test machine, so `fenics-dolfinx` (Debian name) is not available via stock apt. conda-forge `fenics-dolfinx` also exists. | [Discourse forum](https://fenicsproject.discourse.group); repository has about 1.2k stars (mirror figures vary) | Most active of the four. See below. |
| [Elmer FEM](https://github.com/ElmerCSC/elmerfem) | GPL-2.0-or-later (LICENSE.md) | Ubuntu PPA, or source build (`cmake`, `gfortran`, OpenMPI, BLAS/LAPACK). Not in this workstation's apt index. | phpBB forum (link not verified; the csc.fi page returned 404); [Open Hub](https://openhub.net/p/elmer) lists it as inactive (Open Hub blocks automated checks, so this is from a search summary) | [FEP Agent Hub](https://github.com/S2mon123/FEP-Agent-Hub) (below) |
| [deal.II](https://github.com/dealii/dealii) | Apache-2.0 with LLVM exception, or LGPL-2.1-or-later (dual; LICENSE.md) | Debian `libdeal.ii-dev` (9.5.1 here; upstream 9.8.0); Spack; [candi](https://github.com/dealii/candi) source installer | [Google Groups list](https://groups.google.com/g/dealii); [Open Hub](https://openhub.net/p/dealii) shows 64 contributors and about 2,582 commits in the last 12 months | [deal.II Assistant v3](https://groups.google.com/g/dealii/c/XLoNXLgwJtc), a retrieval assistant, not MCP |
| [MFEM](https://github.com/mfem/mfem) | BSD-3-Clause (README; LICENSE not read) | Debian `libmfem-dev` (4.5.2 here; upstream 4.10); otherwise source tarball | About 1.7k stars and 149 contributors in the [2024 workshop deck](https://mfem.org/pdf/workshop24/02_Kolev_State_of_MFEM_2024.pdf); the most recent figures found | None found |
| [Code_Aster](https://www.code-aster.org) | Not verified | No apt package. Install from the project's own site; source on [GitLab](https://gitlab.com/codeaster/src). | Not checked | Not checked |
| [OpenSees](https://opensees.berkeley.edu) | Not open source. UC Berkeley copyright grants noncommercial educational, research and nonprofit use; commercial use needs a license. | No Linux binary. Source build only (`makeUbuntu.sh` in repo). Not in apt. | Not checked | Not checked |
| [Z88](https://www.z88.de) | Unresolved. The site calls Z88Aurora "Freeware" and its title says "Open Source"; the license PDF was not read. | Linux binary tarball of Z88Aurora V6, tested on Ubuntu 24.04. Debian `z88` 13.0.0 is in apt. | Not checked | Not checked |
| [CalculiX](https://www.calculix.de) | GPL-2 (Debian copyright file, checked locally); calculix.de says version 2 or later | Debian `calculix-ccx` 2.21 in apt, installed and verified here. Upstream is 2.24. | [Discourse forum](https://calculix.discourse.group) | No MCP server found. Python tools below. |

## Agent Integrations

FEniCSx has the most visible agent tooling. The others have one or two projects each, and none has a stable, widely used integration.

**FEniCSx.** [dolfinx-mcp](https://github.com/ekstanley/ccFenics-plugin) is an MCP server for DOLFINx. The author describes 38 tools across mesh, function space, problem definition, solvers, post-processing and session management, plus a Claude Code plugin. It is MIT-licensed and installs by Docker build. Its repository has 6 stars and 87 commits, and the last commit date was not visible. The author's counts, including 514 tests, are unverified.

A reply on the [introduction thread](https://fenicsproject.discourse.group/t/introducing-mcp-for-fenics/19542) questions whether an MCP server adds value over an AGENTS.md file with a general coding agent. [AgentFEM MCP](https://mcpservers.org/servers/haoming-luo/agentfem-mcp) also exposes FEniCSx to Claude and Codex, but its listing shows 0 GitHub stars.

**Elmer.** [FEP Agent Hub](https://github.com/S2mon123/FEP-Agent-Hub) is MIT-licensed and has an Elmer MCP server covering Gmsh meshing, ElmerGrid conversion, solver input generation, solving and result checks. It also includes FreeCAD and ParaView servers. The project has 7 stars and 3 commits, and [Glama](https://glama.ai/mcp/servers/n65dgr8fqs) lists it as inactive. Its install is Windows-oriented, using PowerShell scripts and native executable paths. Its validation claims are self-reported and unverified.

It registers with Codex, not Claude. A [Birmingham study](https://research.birmingham.ac.uk/en/publications/evaluating-the-performance-of-large-language-models-for-geometry-/) tested nine LLMs on generating Gmsh geometry and Elmer inputs from natural-language prompts.

**deal.II.** [deal.II Assistant v3](https://groups.google.com/g/dealii/c/XLoNXLgwJtc) is a retrieval-augmented assistant for the deal.II documentation, covering 90 tutorials, the test suite and the reference docs. It is hosted as a [Hugging Face Space](https://huggingface.co/spaces/mma666/agentic_dealii_assistant) on a free server, so responses can be slow. The author and Wolfgang Bangerth agree that it recalls documentation well but is weak on new algorithms. Its license is not stated. A search also listed "Open FEM Agent," an MCP server for eight FEM codes including deal.II. Its only trace is a GitHub mirror at `github.gg22.workers.dev`. The canonical `github.com/alhermann/open-fem-agent` does not exist, so treat it as unverified.

**MFEM.** No MFEM-specific agent tooling was found in search.

**CalculiX.** No MCP server or LLM integration was found. Python tooling:

- [ccx2paraview](https://github.com/calculix/ccx2paraview) (GPL-3.0) converts `.frd` results to `.vtu`, and works as a library. It is the only mature `.frd` reader found. See [Visualization and Reporting](visualization-reporting.md).
- PyCCX has a results module for `.frd` and `.dat`; frd2vtu reads binary `.frd`; pygccx wraps a Gmsh and CalculiX solid workflow. Licenses unverified for all three.
- PrePoMax (GPL-3.0) is a pre- and post-processor GUI for CalculiX; Linux support was not confirmed.

## CalculiX Verification

A cantilever check was run with `ccx` 2.21 from apt: a 0.2 m aluminium beam, 10 mm square section, E = 70 GPa, ν = 0.3, 10 N tip load. Beam theory with shear gives a tip deflection of 0.4580 mm.

| Element | Mesh | Tip deflection | Error |
|---------|------|----------------|-------|
| C3D8 | 40×4×4 | — | −10.2% |
| C3D8 | 80×16×16 | — | −2.9% |
| C3D8I | 40×4×4 | 0.4549 mm | −0.68% |

Plain C3D8 bricks lock in shear under bending, so they are too stiff. Incompatible-mode C3D8I bricks remove most of the error on the coarse mesh. The CalculiX manual recommends C3D8I over C3D8 for bending and quadratic C3D20 or C3D20R for best results (from a search result of the manual). Use C3D8I or C3D20R for arms and other bending-dominated parts.

## Materials for Drone Parts

- **Carbon-fibre plate.** CalculiX accepts orthotropic engineering constants (E1, E2, E3, G12, G13, G23, ν12) on S8R or S6 composite shells. A [forum thread](https://calculix.discourse.group/t/orthotropic-shell-plate-analysis/1086) reports non-convergence with a low E3 and no positive-definiteness check. Its workaround is ν13 = ν23 = 0 and E3 = 10 × max(E1, E2). Check keyword syntax (`*ELASTIC, TYPE=ENGINEERING CONSTANTS`, `*ORIENTATION`, `*SHELL SECTION, COMPOSITE`) against the manual; the PDF could not be read by the research agent.
- **FDM-printed parts.** The literature models them as transversely isotropic with the filament direction as the principal axis, fitted from tensile tests printed in several orientations. No CalculiX example was found. Material data is tracked in [Fabrication Tooling](fabrication-tooling.md).

## Coupling CFD and FEM

[preCICE](https://precice.org) couples separate solvers. Its core is LGPL-3 (search result). It publishes a CalculiX adapter as an Ubuntu 24.04 package, `calculix-precice3` 2.20.2, which tracks CalculiX 2.20, so it may not match apt's 2.21. An OpenFOAM adapter exists; its details were not checked. A simpler one-way route is to read OpenFOAM surface pressures and write them as CalculiX distributed loads with a script; no ready-made tool was found.

## Other Options

- **Code_Aster.** conda-forge has 18.0.12 (`conda install conda-forge::code-aster`, Linux x86_64 only). The license is unresolved: EDF says GNU GPL with no version, a directory says GPL-3, a 2026 paper says LGPL, and conda-forge metadata lists GPL-3.0, CeCILL-C, Apache-2.0 and LGPL-3.0 together.
- **scikit-fem.** BSD-3, `pip install scikit-fem` (12.0.0, 2026-01-19), depends only on NumPy and SciPy. Suitable for quick independent cross-checks.
- **SfePy.** New BSD, pip or conda.

## Notes

- For this project, CalculiX from apt is the working FEM solver, verified against beam theory. FEniCSx from the FEniCS PPA (`fenicsx`) remains an option for scripted multiphysics; that PPA is not verified on this machine.
- Elmer is the closest match to the existing Gmsh-based workflow, but its agent tooling is young and Windows-oriented.
- Code_Aster, OpenSees and Z88 need their licenses or packaging checked before any use. OpenSees is not open source and should not be used for commercial work without a license from UC Berkeley.

## Related Concepts

- [Agentic CAD Tooling](agentic-cad-landscape.md) — the CAD generators that would produce the geometry these solvers mesh
- [OpenCASCADE](opencascade.md) — the kernel behind the STEP geometry used with FEniCSx and deal.II
- [FreeCAD](freecad.md) — its FEM workbench drives CalculiX and shows stress on the 3D model
- [ParaView](paraview.md) — a viewer for CalculiX results, through a converter
- [Agent Design Loop](agent-design-loop.md) — how FEM results feed the agent
- [Meshing](meshing.md) — Gmsh output for CalculiX and second-order elements
- [Visualization and Reporting](visualization-reporting.md) — headless stress renders
- [Fan Shroud Simulation Investigation](../builds/shroud-simulation.md) — the CFD pipeline this complements
- [Design Iteration Reports](design-iteration-reports.md) — CalculiX on voxel (C3D8I) and tetrahedral (C3D10) meshes, used for project reports

## Sources

- [FEniCS/dolfinx](https://github.com/FEniCS/dolfinx) — 2026-11-29
- [FEniCS download page](https://fenicsproject.org/download/) — 2026-11-29
- [ElmerCSC/elmerfem license](https://github.com/ElmerCSC/elmerfem/blob/devel/LICENSE.md) — 2026-11-29
- [Elmer Ubuntu compilation instructions](https://github.com/ElmerCSC/elmerfem/blob/devel/compilation_instructions/Ubuntu.md) — 2026-11-29
- [dealii license](https://github.com/dealii/dealii/blob/master/LICENSE.md) — 2026-11-29
- [deal.II current release](https://www.dealii.org/current_release/download/) — 2026-11-29
- [MFEM README](https://github.com/mfem/mfem) — 2026-11-29
- [MFEM download](https://mfem.org/download/) — 2026-11-29
- [OpenSees copyright](https://opensees.berkeley.edu/OpenSees/copyright.php) — 2026-11-29
- [Z88 Aurora download](https://z88.de/z88aurora-herunterladen/) — 2026-11-29
- [dolfinx-mcp introduction thread](https://fenicsproject.discourse.group/t/introducing-mcp-for-fenics/19542) — 2026-11-29
- [ccFenics-plugin (dolfinx-mcp)](https://github.com/ekstanley/ccFenics-plugin) — 2026-11-29
- [FEP Agent Hub](https://github.com/S2mon123/FEP-Agent-Hub) — 2026-11-29
- [deal.II Assistant v3 thread](https://groups.google.com/g/dealii/c/XLoNXLgwJtc) — 2026-11-29
- [Birmingham LLM geometry study](https://research.birmingham.ac.uk/en/publications/evaluating-the-performance-of-large-language-models-for-geometry-/) — 2026-11-29
- [Debian calculix-ccx copyright](https://metadata.ftp-master.debian.org/changelogs/main/c/calculix-ccx/stable_copyright) — 2026-11-29
- [CalculiX](https://www.calculix.de/) — 2026-11-29
- [Dhondtguido/CalculiX](https://github.com/Dhondtguido/CalculiX) — 2026-11-29
- [CalculiX forum: orthotropic shell analysis](https://calculix.discourse.group/t/orthotropic-shell-plate-analysis/1086) — 2026-11-29
- [preCICE CalculiX adapter](https://precice.org/docs/adapters/calculix/get-adapter/) — 2026-11-29
- [Code_Aster copyright](https://codeaster.readthedocs.io/en/latest/copyright.html) — 2026-11-29

<!-- linted: 2026-12-27 -->
