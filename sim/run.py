#!/usr/bin/env python3
"""Run one simulation case: config -> mesh -> solve -> score and images.

Usage: run.py configs/bare_disk.json [--mesh-scale 1.5] [--set key=value ...]
"""
import argparse
import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import foam  # noqa: E402
import post  # noqa: E402


def solve(case, cfg):
    """Run simpleFoam. With `target_total_thrust_N`, run in chunks of `adjust_interval` iterations and scale the
    disk thrust after each until disk plus duct thrust is within 0.2% of the target, then run at least three more
    saves unchanged and until `iterations` is reached. Returns [[iteration, disk thrust], ...] from each change."""
    T = cfg["thrust_N"]
    schedule = [[0, T]]
    target = cfg.get("target_total_thrust_N")
    if cfg.get("rotor_disk"):                    # the rotor sets its own thrust; no matching loop
        if target:
            raise ValueError("rotor_disk runs at a fixed collective; set target_total_thrust_N to null")
        foam.run(case, "simpleFoam")
        return foam.rotor_thrust_history(case, cfg)
    if not target:
        foam.run(case, "simpleFoam")
        return schedule
    chunk, settle = cfg.get("adjust_interval", 1000), 3 * cfg["write_interval"]
    limit = cfg.get("max_iterations", 3 * cfg["iterations"])
    end, last = chunk, 0
    geometry = foam.cell_geometry(case)
    while True:
        foam._control(case, cfg, end)
        foam.run(case, "simpleFoam")
        total = T + (sum(foam.duct_force(case, cfg, foam.times(case)[-1][1], geometry))
                     if foam.has_duct(cfg) else 0.0)
        matched = abs(total / target - 1) <= 0.002
        if (matched and end - last >= settle and end >= cfg["iterations"]) or end >= limit:
            return schedule
        if not matched:
            T *= target / total
            foam.write_disk_force(case, cfg, T)
            schedule.append([end, T])
            last = end
            print(f"iteration {end}: total thrust {total:.4f} N; disk thrust set to {T:.4f} N", flush=True)
        end += chunk


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("config", type=Path)
    ap.add_argument("--mesh-scale", type=float, default=1.0,
                    help="multiply cells per radius (refinement check)")
    ap.add_argument("--set", action="append", default=[], metavar="KEY=VALUE",
                    help="override a config value (JSON syntax)")
    ap.add_argument("--tag", help="results folder name (default: config name)")
    args = ap.parse_args()

    cfg = json.loads(args.config.read_text())
    for item in args.set:
        key, value = item.split("=", 1)
        if key not in cfg:
            ap.error(f"unknown config key: {key}")
        cfg[key] = json.loads(value)
    cfg["cells_per_radius"] = round(cfg["cells_per_radius"] * args.mesh_scale)

    out = HERE / "results" / (args.tag or cfg["name"])
    case = out / "case"
    shutil.rmtree(out, ignore_errors=True)
    case.mkdir(parents=True)

    cells = foam.build_mesh(case, cfg)
    foam.build_physics(case, cfg)
    print(f"mesh: {cells} cells; solving {cfg['iterations']} iterations", flush=True)
    schedule = solve(case, cfg)
    result = {"config": cfg, "cells": cells, **post.score(case, cfg, schedule)}
    (out / "summary.json").write_text(json.dumps(result, indent=2) + "\n")   # before images: keep a solve if
    post.images(case, cfg, out)                                                # drawing fails

    for key in ("iterations", "ideal_power_W", "sim_power_W", "power_ratio_sim_over_ideal",
                "sim_disk_velocity_m_s", "ideal_disk_velocity_m_s",
                "power_drift_last_3_saves", "converged", "final_initial_residuals"):
        print(f"{key}: {result[key]}")
    print(f"results: {out}")


if __name__ == "__main__":
    main()
