# Moving to an x86_64 machine

The pipeline has been run on x86_64 (AMD Ryzen 7 5700G, Ubuntu 24.04 base, OpenFOAM 1912): the smoke test and full benchmark both completed. Results are in [performance.md](performance.md#x86_64-workstation-measured). Other machines and OpenFOAM versions remain untested.

## Steps

1. Copy `sim/` to the new machine (Git, or `rsync` without `results/`).
2. Install the [tools](tools.md). The same Debian package versions give the closest comparison; check what your distribution offers.
3. Run `./run.py configs/bare_disk.json --set iterations=300 --set write_interval=100 --tag smoke`.
4. Run `./bench.py --label <machine-name> --concurrency 1 2 4 8`, extending or trimming the list to the physical core count.
5. Repeat the [verification runs](workflow.md#verification-before-comparing-designs) and compare power ratios with [performance.md](performance.md).

## Other OpenFOAM versions

| Point | Detail |
|-------|--------|
| Environment | Source the installation's `etc/bashrc` first. `foam.py` keeps an existing `WM_PROJECT_DIR` and otherwise assumes `/usr/share/openfoam`. |
| Distribution | The code targets the openfoam.com (ESI) line. The openfoam.org (Foundation) line differs in solver and source-term setup and would need changes to `foam.py`. |
| Newer ESI releases | Check the `fvOptions` source syntax in `foam.build_physics` and the log line `selected N cell(s)`. |
| `postProcess` | The `sha1` crash may be specific to this package. The Python geometry code works either way. |

## CPU

Each case is a serial process, so independent variants can run side by side. `bench.py` measures how well that scales. The code has no job scheduler for sweeps and does not use `decomposePar`; meshes of 10,000 to 50,000 cells are small candidates for domain decomposition.

On the Raspberry Pi, extra concurrent copies added almost no throughput, apparently from [memory-system contention](performance.md#concurrency-and-memory-test-measured). Compare memory channels and cache as well as core count.

Single-thread pinning, memory bandwidth, and core types (performance against efficiency cores) can all affect scaling.

## GPU

**The current pipeline does not use a GPU.** Installing it on a machine with one changes nothing.

The notes on the two linked sources come from web search summaries. The documents themselves could not be read, so check them before acting.

| Option | Notes |
|--------|-------|
| [AmgX or PETSc offload](https://wiki.openfoam.com/images/a/a4/OpenFOAM_2020_NVIDIA_Martineau.pdf) | Needs separate builds. Offloads linear solves; matrix assembly stays on the CPU. |
| [SPUMA](https://arxiv.org/pdf/2512.22215) | A separate GPU port of OpenFOAM. Its reported efficiency assumes more than 10 million cells per GPU. |
| A GPU-native solver | Replaces the case setup and requires revalidation. |

The current meshes are about 200 to 1,000 times smaller than that 10-million-cell figure. It comes from different hardware and software, but it suggests that GPU offload would not pay off for axisymmetric cases. Reconsider for large 3D models (arms, uneven rim, or resolved blades). Measure on the CPU first.

## Likely speed improvements to test

None of these has been measured.

- Stop each run when power settles instead of running 4000 iterations.
- Start fine-mesh runs from a converged coarser solution.
- Try SIMPLEC (`consistent yes`) with higher relaxation.
- Write binary fields (requires a binary reader in `foam.py`).
- Compute cell geometry once per run, in vectorized form. Scoring and images each repeat it in Python, taking 10 to 43 seconds per case on the Raspberry Pi.

## Sources

- [AmgX GPU Solver Developments for OpenFOAM](https://wiki.openfoam.com/images/a/a4/OpenFOAM_2020_NVIDIA_Martineau.pdf) — 2026-11-29
- [SPUMA: a minimally invasive approach to the GPU porting of OpenFOAM](https://arxiv.org/pdf/2512.22215) — 2026-11-29
