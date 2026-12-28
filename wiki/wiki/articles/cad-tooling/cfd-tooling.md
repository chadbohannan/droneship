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

## Vortex Shedding From a Strut (2D, time-varying)

`sim/shed.py` solves a 2D slice across a strut with `pimpleFoam` and k-omega SST. A first, deliberately rough set (`bicopter/tilt-pod/9`, 2026-12-23) proved the chain and priced it:

- **Benchmark.** A square section at Reynolds 22,000: a direct simulation gives a mean drag coefficient of 2.09 and a Strouhal number of 0.137; a URANS solve 0.126. Ours gave 2.32 and 0.099 at 16 cells across, 2.19 and 0.113 at 32: moving the right way.
- **Take the speed from a solve, not a picture.** The sections were run at 17 m/s, read off a colour plot; the pod's 3D solve has 24 to 27 m/s reaching most of the beam. Coefficients change little, but frequencies scale with the speed and forces with its square.
- **Rounded shapes need boundary-layer cells.** With none, a symmetric rounded section and a teardrop settled with a steady side force (coefficients 0.29 and -0.97) that should be zero. Check the mean side force of a symmetric body first: drag alone looked plausible (0.47 and 0.38).
- **Sharp sections need long runs.** Their cycles are uneven. Over about 10 cycles, zero crossings and a spectrum gave 0.099 and 0.155 for the same run.
- **Cost.** About 1.5 core-seconds per million cell-steps on one core. Doubling the cells across took 6 times as long (2.6 times the cells, 2.3 times the steps).
- **Show it moving, coloured by spin.** A still of air speed hides which side a vortex came from. Clips of vorticity (red anticlockwise, blue clockwise) above the forces, with a mark at the instant shown, make the link between a vortex and a side-force peak plain, and the start-up can be told from settled shedding. Keep the velocity near the section from every save (tens of MB), not the solver's own snapshots (about 1 GB).
- **Package fault.** Any function object (`forceCoeffs` included) stops this Debian OpenFOAM 1912 with the `sha1` error, as `postProcess` does. Forces are integrated from saved fields instead.

### Passing blades over the strut

`sim/blades.py` unrolls the rotor at one radius into a flat strip with joined sides, and moves each blade across it as a force on the air. First rough set, 40 mm from the axis at 26 m/s (`bicopter/tilt-pod/9`, 2026-12-23):

- **Test a suspected lock-in by moving the forcing frequency.** At 19,000 rpm the beam shed at 532 Hz, on a third of the blade rate (528 Hz). At 17,000 and 21,000 rpm it stayed at 528 and 514 Hz, while a third of the blade rate was 472 and 583 Hz. The match was a coincidence.
- **The blades strengthen the shedding.** The side force was 2.8, 3.3 and 3.5 N/m rms at 17,000, 19,000 and 21,000 rpm, against 2.5 with the same force spread evenly. The pulse at the blade rate itself is under a tenth of it. That share is not to be relied on; see the next point.
- **A force box is not a blade.** The ripple in air speed fell from 9.1 m/s peak to peak at the blade row to 1.8 m/s 10 mm ahead of the strut's centre. A hand estimate of a real blade's wake there (relative speed times the square root of drag coefficient times chord over distance) is 4 m/s or more, in a sheet a few millimetres wide; the box starts about 13 mm wide and a coarse mesh blurs it. Check the gust that reaches the part before reading its force. How hard real blades shake the strut, and whether they can lock its shedding, needs the blade's own section on a moving mesh.
- **Slice where the flow is two-dimensional.** Within about 6 mm of the duct wall the 3D solve has slow, partly reversed air.
- **A strip of constant width cannot speed the air up,** so the mean speed is given and the blades add pressure, swirl and pulses.
- **A moving force without compiling.** This package has no headers and its coded sources need `sha1`. The blade row is cut into columns, each an `fvOptions` source with a start time and a duration. The swirl came out as asked (4.38 against 4.37 m/s).

### Options for modelling the blades better

Compared on 2026-12-23, after the force boxes proved too soft. **Option 2 was chosen** and has been used for every arm since; its results are in the next two sections.

| Option | What it adds | What it leaves out |
|--------|--------------|--------------------|
| 1. Sharper force boxes | A narrower wake, on a finer mesh; the least work | The blade's thickness, surface and boundary layer |
| 2. The blade's section sliding past the strut, 2D, on a moving mesh | A real wake, the pressure pulse and the blade's thickness | Tip vortices, flow along the blade, the duct wall |
| 3. The whole rotor, 3D and time-accurate | Tip vortices, the duct wall, thrust from the blade's shape | Far more computing; needs the blade's shape along its whole length |

The propeller is the Gemfan D4-5: 4 in, listed 3.8 in pitch, which implies a blade angle of about 21° at 40 mm from the axis. No published blade shape or thrust data was found (searched 2026-12-23), so the first runs guessed the chord (14 mm) and thickness. A photo has since given about 18.2 mm at 40 mm from the axis ([Blade width, from a photo](../builds/droneship-test-bench.md#blade-width-from-a-photo)); the thickness is still a guess.

### Blade sections on a moving mesh (option 2, first draft)

`sim/blades.py --rotor foil` with `sim/slide.py`, 12 ms, one generic section, 40 mm from the axis (`bicopter/tilt-pod/9`, 2026-12-23):

- **The gust doubles, the pulse on the strut does not.** The sideways ripple at the blade rate, 10 mm ahead of the strut's centre, was 5.5 m/s peak to peak against 2.9 for the force boxes. The part of the side force at the blade rate stayed near 0.1 of 0.8 in coefficient, within the boxes' own scatter between windows of the same length (0.04 to 0.12). The likely reason, not tested: a wake a few millimetres thick crosses the 7 mm strut in a small part of a shedding cycle.
- **Compare short runs with windows of the same length.** A few shedding cycles leak into other frequencies.
- **Measure the gust by component.** Total speed hides most of a sideways gust: the boxes' looked like 1.8 m/s.
- **The blade's thrust is a result, so check it.** At the angle that the listed pitch implies (21°) the generic section pushed a third too hard; 19.5° gave 17.7 N/m against the 18.8 assumed.
- **Setting up the sliding line.** `cyclicPeriodicAMI` on both sides, with the joined low side as `periodicPatch` and `cyclicAMI` as the fields' type. Gmsh joins meshes that touch, which leaves the line without faces; start one a micron away.
- **Cost.** 52,000 cells took 13 minutes on 8 cores for 12 ms, about ten times the core time per cell and step of the fixed mesh: small mesh, and the join is rebuilt at every step.

**With the measured blade width, 40 ms** (18.2 mm chord, 21°, 17,300 rpm, 18.8 N/m as assumed): the ripple was 6.4 m/s, the strut shed at 609 Hz with no simple ratio to the blade rate (1,442 Hz), and the side force was 2.5 N/m rms, the same as under a smooth rotor. Drag rose from 5.8 to 6.8 N/m. So for this sharp strut a steady rotor with the right thrust and swirl gives the side force well enough, and drag about 15 % low. A streamlined strut is different: it lives on the flow's angle (next section).

### A streamlined arm behind the moving blades

`sim/blades.py --section foil` puts the thin wall cells of `sim/section.py` round the arm, inside the moving-blade mesh (2026-12-23, ten runs under `bicopter/tilt-pod/9`). The results are in [Duct Arm Studies](../builds/duct-arm-studies.md#three-thinner-sections-and-real-blade-wakes); what the method taught:

- **Split the force along the arriving air.** The force along the jet is the arm's own drag plus a part of its lift. The total alone made an over-tilted arm look stalled when most of its loss was lift leaning backwards. The split needs the air's angle just ahead of the arm, which the arm bends by a degree or two, so trust the total more than the parts.
- **Measure separation at the wall; do not read it off a picture.** The wakes looked thin, so the flow was called attached. The cells on the wall showed air running backwards along a quarter to a half of one side (`sim/backflow.py`, one instant for each run).
- **At another radius, set the blade's angle by the thrust it gives.** Three 1.2 ms runs at 34°, 37° and 40° chose the angle at 22 mm. The full run still came out 16 % short, so short runs only narrow it down.
- **In Gmsh, set the `BoundaryLayer` field before the extrusion.** Set after it, the mesh comes out with no wall layers and no error. Check the first cell's height in the mesh. With `nutLowReWallFunction` on the wall, `nut` suits cells this thin.
- **Cost:** 47,000 to 66,000 cells; 8 to 48 minutes for 16 to 30 ms on 6 to 12 cores.
- **Disk was the limit, not time.** A run's saves take 4 to 10 GB before its results are read, and three at once nearly filled the disk. `sim/slide.py` now drops the fields nothing reads while the solver runs, and a finished run keeps about 0.1 GB. Run one at a time.
- **Clean up all processors' saves alike.** The clean-up first judged each processor's folder on its own. A save written midway left one mesh missing, and `reconstructPar` refused the run after 32 minutes of solving. Which saves are old is now settled once for all. Such a run is not lost: strip the odd save everywhere and reconstruct again.
- **Keep finished solves under a key of all their options.** `blades.py` first solved again on every call, so redrawing a figure cost as much as a run. It now reuses a solve whose options match, and the radius is part of the folder's name: two slices could have shared one.
- **Take the air's density from one place.** Sums done by hand with 1.2 kg/m³ ran 2 % under the tool's.

## Smooth Sections: Does the Flow Stay Attached?

`sim/section.py` solves a streamlined section in 2D with thin cells on its surface (12 to 20 µm deep), so the air next to the wall is solved and not assumed. The mesh of `shed.py` is too coarse there for a rounded shape. First check, 2026-12-23: a NACA 0025 at a Reynolds number of 40,000.

| Source | Drag coefficient at 0° / 4° / 10° | Upper surface separated |
|---|---|---|
| `sst`: turbulent from the nose on | 0.031 / 0.035 / 0.049 | none / none / 7 % |
| `transition` (kOmegaSSTLM), 0.2 % turbulence at the inlet | 0.102 / 0.094 / 0.153 | 57 / 77 / 90 % |
| Sandia table, computed | 0.026 / 0.028 / 0.040 | attached to about 11° |
| Wind tunnel, at 57,000 and under 0.05 % turbulence | not given | about 40 % at 0°, 50 % at 5°, 60 % at 10° |

- **In smooth air the transition model is right in kind and too pessimistic in extent**, as far as this compares: the tunnel's Reynolds number is higher and its turbulence lower.
- **`sst` and the computed table both miss the separation**, so their agreement with each other proves nothing. Check a low-speed section against a measurement, not another calculation.
- **Use the two models as a bracket** for air of unknown disturbance. The transition runs had not all settled after 16 chords of travel, and one shows a brief numerical spike in lift.
- **Turbulence set at the inlet fades before the section.** By the model's decay formula, 5 % set six chords upstream arrives as about 1.5 % when the eddy viscosity is 10 times the air's, and 3 % at 50 times (`--mixing`).
- **Cost:** about 37,000 cells; 20 to 45 minutes an angle on one core with twelve running at once.

The measurements and what they mean for the arm are in [Duct Arm Studies](../builds/duct-arm-studies.md#separation-at-this-size).

## A Rotor That Turns the Air (3D, steady)

`sim/flow3d.py` takes `swirl` in its config: the disk pushes the air round the axis as well as down. Found on 2026-12-24, on the [duct arm](../builds/duct-arm.md):

- **Take the blades' air speed from the solution, not from a guess.** The push round depends on it. A guess of 20 m/s, where the solution had 23 to 27, made the swirl 15 to 25 % too weak. The push now follows the ring-mean speed over the first three saves.
- **Check the angle under the disk against the angle that the push should give, ring by ring.** Being near an earlier estimate is not a check: 8° against 10° was passed as good and was the fault above.
- **Do not ease the disk's load at its edge in a duct.** It was meant to calm the backflow by the wall and made it worse: 5 to 7 m/s upwards at 48 to 51 mm, against about 1 before. The pressure under the loaded part drives air up wherever the disk does not hold it.
- **The packaged OpenFOAM (1912) cannot compile a source that varies in space.** Overlapping cell sets do it: for each direction six sets, each with half the force of the next, sum to any value within 1 part in 126 of the range. One set for each ring and sector, 96 in all, took about twice as long per iteration.
- **Cost.** 2.2 million cells take about 4.5 s an iteration on 12 processes, about two and a half hours for 2,000. Starting from a finished solve of the same mesh (`--start`) saves the meshing. The bicopter's pod no longer runs it as a standard step: it changed no choice ([Duct Arm](../builds/duct-arm.md#wires-down-through-the-shaft)).
- **`simpleFoam`'s log restarts its clock with each run.** The solver is started again for every 250 iterations, so the last `ClockTime` is that of one stretch, not of the solve.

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
- [Duct Arm Studies](../builds/duct-arm-studies.md) — what the shedding, blade and swirl runs were for

## Sources

- Separation on a NACA 0025: [Yarusevych, Kawall and Sullivan, ICAS 2002](https://icas.org/icas_archive/ICAS2002/PAPERS/R68.PDF); computed table: [Sheldahl and Klimas, SAND80-2114](https://www.osti.gov/servlets/purl/6548367) — 2026-12-23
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
- [Nudging-based data assimilation of the turbulent flow around a square cylinder (arXiv 2110.10651)](https://arxiv.org/pdf/2110.10651) — 2026-12-23

<!-- linted: 2026-12-27 -->
