# CFD Tooling

Computational fluid dynamics (CFD) tools for agent-driven iteration on ducted-fan and airframe parts: OpenFOAM editions, LLM agent systems, MCP servers and result extraction, as of 2026-11-29.

## Overview

CFD simulates airflow by solving the flow equations on a mesh. In this project it answers how a shroud changes thrust and how air loads act on a part. The [shroud simulation](../builds/shroud-simulation.md) pipeline already runs OpenFOAM's steady incompressible solver `simpleFoam` with an actuator disk standing in for the propeller, then scores the result in Python.

The installed OpenFOAM is Ubuntu's own `openfoam` package, version 1912.200626 (verified locally). That is ESI OpenFOAM v1912 from 2019. The pipeline's `sim/foam.py` writes `constant/fvOptions`, which matches the ESI line. Current releases are ESI v2606 and Foundation v13, and most agent tooling targets newer versions than v1912.

## OpenFOAM Editions

| | ESI (openfoam.com) | Foundation (openfoam.org) |
|---|---|---|
| Current release | v2606 (June 2026) | v13; v14 lists Ubuntu 24.04 support (unverified) |
| Ubuntu route | System packages or Docker; an ESI apt line was not verified | `dl.openfoam.org` apt repository, then `apt install openfoam13` (from search summaries) |
| Source-term file | `constant/fvOptions` | `constant/fvModels` (v11 and later) |
| Actuator disk | `actuationDiskSource` | `actuationDiskSource`; `rotorDisk` also available |
| License | GPL-3.0 (not confirmed on the download page) | GPL-3.0 (unverified from the Foundation's page) |

ESI's `actuationDiskSource` in v2606 requires `selectionMode` or `cellSet`, `diskArea`, `diskDir`, and `Cp` and `Ct` as Function1 entries. Optional entries include `monitorMethod`, `variant` (`Froude` or `variableScaling`) and `writeFileStart`. Moving to the Foundation edition means rewriting the disk definition as an `fvModels` entry.

## Agent Systems for OpenFOAM

| System | License | Stars | Status | Notes |
|--------|---------|-------|--------|-------|
| [Foam-Agent](https://github.com/csml-rpi/Foam-Agent) | MIT | 376 | Active-looking; no releases | Planning, meshing, input writing, run, error repair, visualization. Supports OpenAI, Anthropic, Bedrock, Ollama and DeepSeek. Defaults to Foundation v10. Self-reported 88.2% success on 110 basic tasks ([arXiv:2505.04997](https://arxiv.org/abs/2505.04997)). |
| [MetaOpenFOAM](https://github.com/Terry-cyx/MetaOpenFOAM) | GPL-3.0 | 210 | Deprecated by its authors | Successor project is sim-cli |
| [ChatCFD](https://github.com/ConMoo/ChatCFD) | Not named on the repo page | 75 | Unknown | DeepSeek models only; recommends v2406; no MCP server |
| OpenFOAMGPT | — | — | Paper only (arXiv 2501.06327) | No repository found |

Use Foam-Agent as a reference for how to structure a repair loop rather than as a dependency, since its default target is older than a current install and its results are self-reported.

### MCP Servers

- [webworn/openfoam-mcp-server](https://github.com/webworn/openfoam-mcp-server): Apache-2.0, 131 stars, targets OpenFOAM 12 and describes itself as "75% Functional." Education-oriented, 12 tools.
- 0xFFD/openfoam-mcp and gpu7/vCFD were seen in search results only.

## Feeding Results Back as Numbers

- **Function objects.** OpenFOAM's `forces`, `surfaceFieldValue` and the actuator disk's own `writeFile` output write text files under `postProcessing/`. This needs no extra software. Dictionary syntax was not re-checked for v1912.
- **[foamlib](https://github.com/gerlero/foamlib).** GPL-3.0-only (LICENSE file; PyPI 1.10.6, checked). A Python library with dictionary-style read and write access to OpenFOAM case files, for both editions. `pip install foamlib`. JOSS paper DOI 10.21105/joss.07633.
- **PyFoam.** PyPI says GPL-2.0-or-later and SourceForge says LGPL-2.0. foamlib is its modern alternative.

## Other Solvers

- **[SU2](https://github.com/su2code/SU2).** LGPL-2.1, 1.9k stars, v8.6.0. Binaries or a meson build. Built for shape optimization; adjoint and actuator-disk support were not confirmed from the repository page. A community MCP server, `su2-mcp` 0.1.0, is on PyPI (checked); its license is unverified.
- **[DUST](https://public.gitlab.polimi.it/DAER/dust)** (Politecnico di Milano). MIT per Polimi pages. A mid-fidelity vortex-particle solver for rotors, much faster than a full CFD run. Linux build unverified.
- **XFOIL** for 2D airfoil checks (GPL), and **DFDC** for ducted fans, are covered in [Aero Design Tools](aero-design-tools.md).

## Recommendations

1. Keep the current pipeline (Gmsh, `simpleFoam`, Python scoring) and add function-object outputs and foamlib for case editing.
2. Plan an upgrade from v1912 before adopting agent tools. ESI v2606 keeps the `fvOptions` syntax the pipeline already uses.
3. Use DUST or DFDC for fast screening runs, and save full CFD for shortlisted designs.

## Related Concepts

- [Agent Design Loop](agent-design-loop.md) — how CFD results feed the agent
- [Meshing](meshing.md) — meshes and `checkMesh` gating
- [Aero Design Tools](aero-design-tools.md) — low-fidelity propeller and duct codes
- [Visualization and Reporting](visualization-reporting.md) — rendering flow fields
- [Fan Shroud Simulation Investigation](../builds/shroud-simulation.md) — the existing OpenFOAM pipeline

## Sources
- [OpenFOAM downloads (ESI)](https://www.openfoam.com/download/) — 2026-11-29
- [ESI actuationDiskSource, v2606](https://doc.openfoam.com/2606/tools/processing/numerics/fvoptions/sources/rtm/actuationDisk) — 2026-11-29
- [csml-rpi/Foam-Agent](https://github.com/csml-rpi/Foam-Agent) — 2026-11-29
- [arXiv:2505.04997](https://arxiv.org/abs/2505.04997) — 2026-11-29
- [Terry-cyx/MetaOpenFOAM](https://github.com/Terry-cyx/MetaOpenFOAM) — 2026-11-29
- [ConMoo/ChatCFD](https://github.com/ConMoo/ChatCFD) — 2026-11-29
- [webworn/openfoam-mcp-server](https://github.com/webworn/openfoam-mcp-server) — 2026-11-29
- [gerlero/foamlib](https://github.com/gerlero/foamlib) — 2026-11-29
- [su2code/SU2](https://github.com/su2code/SU2) — 2026-11-29
- [su2-mcp on PyPI](https://pypi.org/project/su2-mcp/) — 2026-11-29
