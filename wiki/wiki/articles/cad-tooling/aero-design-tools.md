# Aero Design Tools

Fast, low-fidelity tools for sizing drones and designing propellers and ducted fans before running full CFD, as of 2026-11-29.

## Overview

A full OpenFOAM run takes minutes to hours, which is too slow for an agent exploring many designs. Low-fidelity codes such as blade-element and momentum methods, lifting-line methods and axisymmetric duct solvers run in seconds. They can rank candidates and narrow the search before the [agent design loop](agent-design-loop.md) spends CFD and FEM time on the best few.

Most of these tools are old academic Fortran codes with interactive menus. Scriptability, not physics, limits their use in an automated loop.

## Sizing and Aircraft Design

- **[AeroSandbox](https://github.com/peterdsharpe/AeroSandbox)** (Peter Sharpe). MIT license (repository page), about 1.4k stars. `pip install aerosandbox`, pure Python with automatic differentiation. It covers aircraft design optimization, airfoil optimization through XFOIL, and motor analysis for propeller matching. It does not produce CAD geometry. Use it to size motors, propellers, power and weight before geometry work.
- **[OpenVSP](https://github.com/OpenVSP/OpenVSP)** (NASA). NASA Open Source Agreement 1.3 (README), about 905 stars. It has a headless Python API (`openvsp` module), but on Linux it is a source build and the Python module must match the build's Python version. STL export is confirmed; STEP export and duct modelling are unverified. Lower priority for this project.

## Propeller and Duct Codes

| Tool | License | Version | Scriptability | Notes |
|------|---------|---------|---------------|-------|
| [DFDC](https://web.mit.edu/drela/Public/web/dfdc) (Ducted Fan Design Code, Drela) | GPL (MIT page; an ACSEL page says BSD) | 0.70, 2005 | Keyword case files plus interactive menus; no documented batch mode | The closest match to the shroud problem |
| [XROTOR](https://web.mit.edu/drela/Public/web/xrotor/) (Drela) | GPL | Unix source 7.55 (2011); Windows 7.69 (2022) | Interactive | Free-tip and ducted propeller design and analysis |
| [QPROP / QMIL](https://web.mit.edu/drela/Public/web/qprop/) (Drela) | GPL | 1.22, 2007 | Text input and output, designed for batch sweeps | Best scriptable option for fixed-pitch propeller performance; no ducts |
| [DuctAPE.jl](https://flow.byu.edu/DuctAPE.jl/stable) (BYU) | Not verified | — | Julia library | Axisymmetric ducted-propulsor analysis; reported to agree with DFDC (search result only) |
| OpenProp | GPL (search result) | 3.3.4 | Requires MATLAB | Marine-focused lifting-line design; not checked |
| JBLADE | Not verified | — | GUI | Derived from QBlade and XFLR5; repository not found |

All three Drela codes are Fortran 77 and need a Fortran compiler (`gfortran`) to build on Linux. They can be wrapped by writing their input files and parsing their text output.

## 2D Airfoil Analysis

XFOIL (Drela, GPL) is the standard 2D airfoil code. Python wrappers include `python-xfoil` (MIT per PyPI, runs XFOIL in batch mode) and gduthe/xfoil-python (GPL-3.0). CMPLXFOIL from the MDO Lab is GPL-2.0-or-later. Check the license of any XFOIL code a wrapper bundles.

## Recommendations

1. Use AeroSandbox for first-pass sizing.
2. Use QPROP for propeller performance tables of candidate props.
3. Evaluate DuctAPE.jl and DFDC for shroud screening, then confirm the best designs with OpenFOAM.

## Related Concepts

- [Agent Design Loop](agent-design-loop.md) — where screening fits before CFD
- [CFD Tooling](cfd-tooling.md) — full CFD and the DUST vortex-particle solver
- [Propellers](../propulsion/propellers.md) — propeller notation and selection
- [Propulsion System Design](../propulsion/propulsion-system-design.md) — thrust-to-weight and matching

## Sources

- [peterdsharpe/AeroSandbox](https://github.com/peterdsharpe/AeroSandbox) — 2026-11-29
- [OpenVSP/OpenVSP](https://github.com/OpenVSP/OpenVSP) — 2026-11-29
- [OpenVSP Python API docs](https://openvsp.org/pyapi_docs/latest/index.html) — 2026-11-29
- [DFDC](https://web.mit.edu/drela/Public/web/dfdc) — 2026-11-29
- [XROTOR](https://web.mit.edu/drela/Public/web/xrotor/) — 2026-11-29
- [QPROP](https://web.mit.edu/drela/Public/web/qprop/) — 2026-11-29
- [DuctAPE.jl](https://flow.byu.edu/DuctAPE.jl/stable) — 2026-11-29
- [gduthe/xfoil-python](https://github.com/gduthe/xfoil-python) — 2026-11-29

<!-- linted: 2026-12-27 -->
