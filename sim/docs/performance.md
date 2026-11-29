# Performance on the Raspberry Pi

Timings and bare-disk results from 2026-11-29. Figures are single observations, and full-run times for one case alone are estimates.

## Machine

| Item | Value |
|------|-------|
| Board | Raspberry Pi Compute Module 5 Lite Rev 1.0 |
| CPU | 4 × Cortex-A76, 2.4 GHz maximum, `ondemand` governor |
| RAM | 16 GB class (15.8 GiB visible) |
| Storage | 256 GB class NVMe SSD (Samsung MZAL8256HDJD) |
| OS | Kali GNU/Linux Rolling, kernel 6.12.34+rpt-rpi-2712, aarch64 |
| Other load | Desktop session and a k3s server (about 5% of one CPU when sampled) |
| Thermal | 56–63 °C and no throttle flags when sampled; not logged during long runs |

## One case at a time (measured, short runs)

| Mesh | Cells | Iterations timed | Solver wall time | Seconds per iteration |
|------|-------|------------------|------------------|-----------------------|
| Coarse | 10,070 | 300 | 32 s | 0.11 |
| Base | 22,594 | 152 (run stopped early) | 39 s | 0.26 |

| Mesh | Meshing and conversion | Scoring and images | Peak memory of largest OpenFOAM or Gmsh process |
|------|------------------------|--------------------|-------------------------------------------------|
| Coarse | 1.8 s | 10 s | 113 MiB |
| Base | 2.6 s | 20 s | 133 MiB |
| Fine | 4.7 s | 43 s | 190 MiB |

The second table comes from a 3-iteration test of `bench.py`. Memory excludes the Python process.

## Full 4000-iteration run, one case (estimated)

| Mesh | Estimated solve time | Basis |
|------|----------------------|-------|
| Coarse | About 7 min | 0.11 s × 4000 |
| Base | About 17 min | 0.26 s × 4000 |
| Fine | About 40 min | Base rate scaled by cell count |

Early iterations need more pressure-solver work than later ones in some runs, so extrapolating from them is rough.

## Four cases at once (measured)

Coarse, base, fine, and large-domain cases started together, each serial.

| Case | Cells | Solver wall time | Average seconds per iteration | Results folder size |
|------|-------|------------------|-------------------------------|---------------------|
| Coarse | 10,070 | 39 min | 0.59 | 23 MiB |
| Base | 22,594 | 78 min | 1.17 | 45 MiB |
| Large domain | 31,296 | 94 min | 1.42 | 61 MiB |
| Fine | 50,813 | 110 min | 1.65 | 96 MiB |

Later averages include periods with fewer cases running, as shorter cases finished.

**Running four at once scaled badly.** The base case took about 4.5 times longer per iteration than alone. The batch finished in 110 minutes, while the one-at-a-time estimates suggest it would have taken no longer in sequence. A later short test, below, points to contention in the shared memory system.

## Concurrency and memory test (measured)

The solver ran 40 iterations of the base mesh from the start, in identical copies. Memory throughput is a 3-second NumPy copy of 64 MB arrays per process, counting bytes read and written, run twice.

| Copies | Solver wall time | Total solver throughput vs. one copy | Total memory copy throughput |
|--------|------------------|--------------------------------------|------------------------------|
| 1 | 12 s | 1.00 | 8.1–8.8 GB/s |
| 2 | 23–24 s | 1.02 | 7.1–7.4 GB/s |
| 4 | 57–59 s | 0.82 | 5.9–6.2 GB/s |

- Cores held 2.4 GHz and showed no throttle flags 6 seconds into each solver test (59–64 °C).
- One process reaches the highest total memory throughput, so extra copies compete for it.
- Hardware counters were not available (`perf` is not installed), so DRAM bandwidth and contention for the shared 2 MiB L3 cache are not separated.
- With four copies, CPU time was about 44 s of 57–59 s wall time. That waiting is unexplained.
- Fake NUMA with interleaving (`numa=fake=8`, `numa_policy=interleave`) was already enabled.
- Run one case at a time on this board.

## Bare-disk validation

Thrust 3 N, ideal power 37.09 W, 4000 iterations.

| Case | Simulated power | Above ideal | Drift over last three saves | Converged (< 0.5%) |
|------|-----------------|-------------|-----------------------------|--------------------|
| Coarse | 39.42 W | 6.3% | 0.004% | yes |
| Base | 38.22 W | 3.1% | 0.60% | no |
| Fine | 38.38 W | 3.5% | 0.15% | yes |
| Large domain | 38.35 W | 3.4% | 0.35% | yes |

- Base and fine meshes differ by 0.4%; the coarse mesh is too coarse.
- Enlarging the domain changed power by 0.3%, within the base run's drift.
- Centerline speed below the disk is 97–100% of the theoretical far-wake speed at 1, 2, and 4 radii.
- Disk velocity is uneven: about 1.23–1.30 times ideal inside 0.8 R, and slightly reversed in the outer 5% of the radius.
- The cause of the 3.5% gap is not identified. The abrupt edge of the uniform force and the turbulence model are untested candidates.

Another machine should reproduce these power figures closely with the same OpenFOAM version. Differences with other versions have not been assessed.

## Benchmarking another machine

```
./bench.py --label <machine-name> --concurrency 1 4
```

This runs each mesh alone for 300 iterations, then concurrent copies of the base mesh. It writes `docs/benchmarks/<machine-name>.json` and prints a table. No full report from this machine is saved. Expect it to take roughly 15 minutes here.
