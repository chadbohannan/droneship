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
    foam.run(case, "simpleFoam")
    result = {"config": cfg, "cells": cells, **post.score(case, cfg)}
    post.images(case, cfg, out)
    (out / "summary.json").write_text(json.dumps(result, indent=2) + "\n")

    for key in ("iterations", "ideal_power_W", "sim_power_W", "power_ratio_sim_over_ideal",
                "sim_disk_velocity_m_s", "ideal_disk_velocity_m_s",
                "power_drift_last_3_saves", "converged", "final_initial_residuals"):
        print(f"{key}: {result[key]}")
    print(f"results: {out}")


if __name__ == "__main__":
    main()
