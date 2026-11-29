#!/usr/bin/env python3
"""Time the bare-disk pipeline so that machines can be compared.

Usage: bench.py --label NAME [--iterations 300] [--concurrency 1 4]

Runs each mesh size alone, then repeats the base mesh with several copies at once.
Writes docs/benchmarks/NAME.json and prints a Markdown table.
"""
import argparse
import json
import os
import platform
import re
import resource
import shutil
import subprocess
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import foam  # noqa: E402
import post  # noqa: E402

MESHES = {"coarse": 20, "base": 30, "fine": 45}     # cells per disk radius


def command_output(*cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True).stdout.strip()
    except FileNotFoundError:
        return ""


def machine():
    cpu = re.search(r"^Model name:\s*(.+)$", command_output("lscpu"), re.M)
    mem = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
    return {"architecture": platform.machine(), "cpu": cpu.group(1) if cpu else None,
            "logical_cpus": os.cpu_count(), "ram_GiB": round(mem / 2 ** 30, 1),
            "kernel": platform.release(), "python": platform.python_version(),
            "gmsh": command_output("gmsh", "--version") or None}


def thermal():
    """Raspberry Pi temperature and throttle flags; empty on other machines."""
    return " ".join(filter(None, (command_output("vcgencmd", c)
                                  for c in ("measure_temp", "get_throttled"))))


def one_case(job):
    name, copy, iterations = job
    cfg = json.loads((HERE / "configs/bare_disk.json").read_text())
    cfg.update(cells_per_radius=MESHES[name], iterations=iterations,
               write_interval=iterations // 3)
    out = HERE / "results" / "bench" / f"{name}_{copy}"
    case = out / "case"
    shutil.rmtree(out, ignore_errors=True)
    case.mkdir(parents=True)

    t0 = time.perf_counter()
    cells = foam.build_mesh(case, cfg)
    foam.build_physics(case, cfg)
    t1 = time.perf_counter()
    log = foam.run(case, "simpleFoam").read_text()
    t2 = time.perf_counter()
    result = post.score(case, cfg)
    post.images(case, cfg, out)
    t3 = time.perf_counter()
    cpu_s = float(re.findall(r"ExecutionTime = ([\d.]+) s", log)[-1])
    return {"mesh": name, "cells": cells, "mesh_s": t1 - t0, "solve_s": t2 - t1,
            "post_s": t3 - t2, "solver_cpu_s": cpu_s,
            # Largest child process of this worker, in practice the solver or mesher.
            "peak_child_RSS_MiB": resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss / 1024,
            "case_MiB": sum(f.stat().st_size for f in out.rglob("*") if f.is_file()) / 2 ** 20,
            "power_W_at_end": result["sim_power_W"]}


def batch(jobs):
    before = thermal()
    start = time.perf_counter()
    # A fresh worker per job keeps the peak memory figure specific to that job.
    with ProcessPoolExecutor(max_workers=len(jobs), max_tasks_per_child=1) as pool:
        runs = list(pool.map(one_case, jobs))
    return {"concurrency": len(jobs), "wall_s": time.perf_counter() - start,
            "thermal_before": before, "thermal_after": thermal(), "runs": runs}


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--label", required=True, help="name for this machine's results file")
    ap.add_argument("--iterations", type=int, default=300)
    ap.add_argument("--concurrency", type=int, nargs="*", default=[1, 4],
                    help="copy counts for the base-mesh scaling test")
    args = ap.parse_args()

    batches = [batch([(name, 0, args.iterations)]) for name in MESHES]
    for n in args.concurrency:
        if n > 1:
            batches.append(batch([("base", i, args.iterations) for i in range(n)]))

    report = {"date": time.strftime("%Y-%m-%d"), "iterations": args.iterations,
              "machine": machine(), "batches": batches}
    out = HERE / "docs" / "benchmarks" / f"{args.label}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2) + "\n")

    print("| Mesh | Cells | Copies | Mesh s | Solve s | s/iteration | Post s | Peak MiB | Cases/hour* |")
    print("|---|---|---|---|---|---|---|---|---|")
    for b in batches:
        mean = lambda k: sum(r[k] for r in b["runs"]) / len(b["runs"])
        print(f"| {b['runs'][0]['mesh']} | {b['runs'][0]['cells']} | {b['concurrency']} "
              f"| {mean('mesh_s'):.1f} | {mean('solve_s'):.1f} "
              f"| {mean('solve_s') / args.iterations:.3f} | {mean('post_s'):.1f} "
              f"| {mean('peak_child_RSS_MiB'):.0f} "
              f"| {3600 * b['concurrency'] / b['wall_s']:.1f} |")
    print(f"* {args.iterations}-iteration cases, including meshing and post-processing")
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
