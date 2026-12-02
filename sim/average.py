#!/usr/bin/env python3
"""Continue a finished case at fixed disk thrust and average power and thrust over many saves.

Usage: average.py results/<name> [--iterations 3000] [--every 50]

Ducted cases do not settle in the steady solver: the duct force swings by tens of percent between saves. This
continues the case from its last save with the disk thrust it ended with, saves every `--every` iterations,
and writes results/<name>/average.json: the mean and spread of disk power, duct thrust and total thrust over
those saves, the mean power scaled to the target total thrust by momentum theory, P ~ T^1.5, and the change
in mean power from the first half of the saves to the second, a check that the window is long enough. Averaging
solver iterations is an estimate of the mean flow, not a time average of a transient solution.
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import foam  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("result", type=Path)
    ap.add_argument("--iterations", type=int, default=3000)
    ap.add_argument("--every", type=int, default=50)
    a = ap.parse_args()

    summary = json.loads((a.result / "summary.json").read_text())
    cfg, case = summary["config"], a.result / "case"
    schedule = summary.get("disk_thrust_schedule") or [[0, cfg["thrust_N"]]]
    start = foam.times(case)[-1][0]
    Td = [t for i, t in schedule if i < start or i == 0][-1]     # the thrust the last save was run at
    foam.write_disk_force(case, cfg, Td)
    run_cfg = {**cfg, "write_interval": a.every}
    foam._control(case, run_cfg, start + a.iterations)
    foam.run(case, "simpleFoam")

    C, V = foam.cell_geometry(case)
    R, h = cfg["disk_radius_m"], cfg["disk_thickness_m"]
    disk = (C[:, 0] < R) & (abs(C[:, 2]) < h / 2)
    rows = []
    for it, d in foam.times(case):
        if it <= start:
            continue
        w = -foam.read_field(d / "U")[:, 2]
        w_disk = float(np.sum(w[disk] * V[disk]) / V[disk].sum())
        duct = sum(foam.duct_force(case, cfg, d, (C, V))) if foam.has_duct(cfg) else 0.0
        rows.append((it, Td * w_disk, duct, Td + duct))
    it, power, duct, total = (np.array(c) for c in zip(*rows))
    target = cfg.get("target_total_thrust_N") or cfg["thrust_N"]
    stats = lambda x: {"mean": float(x.mean()), "std": float(x.std()), "min": float(x.min()), "max": float(x.max())}
    out = {
        "from_iteration": int(start), "to_iteration": int(it[-1]), "every": a.every, "samples": len(it),
        "disk_thrust_N": Td, "target_total_thrust_N": target,
        "power_W": stats(power), "duct_thrust_N": stats(duct), "total_thrust_N": stats(total),
        "power_at_target_W": float(power.mean() * (target / total.mean()) ** 1.5),
        "power_half_change": float(power[len(power) // 2:].mean() / power[:len(power) // 2].mean() - 1),
        "power_history_W": [[int(i), float(p)] for i, p in zip(it, power)],
        "duct_thrust_history_N": [[int(i), float(f)] for i, f in zip(it, duct)],
    }
    (a.result / "average.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps({k: v for k, v in out.items() if not k.endswith("history_W") and not k.endswith("history_N")},
                     indent=1))


if __name__ == "__main__":
    main()
