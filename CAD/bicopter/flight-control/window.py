#!/usr/bin/env python3
"""Figures for the flight-control tune.

    python3 CAD/bicopter/flight-control/window.py figures DIR

d_window.png: the worst of seven corners against the yaw rate gain and against roll D, from the exploratory flights in window.json
(not evidence for a criterion), with the design's values from params.TUNE_AP.
"""
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import params as P  # noqa: E402

BLUE, ORANGE, RED, GREEN = "#2a6fdb", "#d9822b", "#c03030", "#2b7a46"


def worst(runs, x, key):
    """[(x, worst `key` of the corners that flew, corners lost)] in order of x."""
    out = []
    for v in sorted({r[x] for r in runs}):
        rs = [r for r in runs if r[x] == v]
        out.append((v, max(r[key] for r in rs if not r["failed"]), sum(r["failed"] for r in rs)))
    return out


def main():
    if len(sys.argv) != 3 or sys.argv[1] != "figures":
        sys.exit(__doc__)
    out = Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    runs = [r for r in json.loads((HERE / "window.json").read_text())["runs"] if r["draught_m_s"] == 1.3]
    seven = {r["corner"] for r in runs if r["failed"]} | {r["corner"] for r in runs if r["ATC_RAT_YAW_P"] == 0.3}
    runs = [r for r in runs if r["corner"] in seven]
    yaw, roll = [r for r in runs if r["ATC_RAT_RLL_D"] == 0.0065], [r for r in runs if r["ATC_RAT_YAW_P"] == 0.15]
    fig, (a, b) = plt.subplots(1, 2, figsize=(9, 3.9))
    w = worst(yaw, "ATC_RAT_YAW_P", "wobble_deg")
    a.plot([v for v, _, n in w if not n], [y for _, y, n in w if not n], "o-", color=BLUE)
    for v, _, n in w:
        if n:
            a.plot(v, 2.6, "x", color=RED, ms=9, mew=2)
            a.annotate(f"{n} of 7\nlost", (v, 2.6), (0, -28), textcoords="offset points", ha="center", color=RED, fontsize=8)
    a.set(xlabel="ATC_RAT_YAW_P (roll D 0.0065)", ylabel="worst wobble in a hold (°)", ylim=(0, 2.9))
    a.set_title("Too much yaw gain loses control", fontsize=10)
    w = worst(roll, "ATC_RAT_RLL_D", "rotor_W")
    b.plot([v for v, *_ in w], [y for _, y, _ in w], "o-", color=ORANGE)
    b.set(xlabel="ATC_RAT_RLL_D (yaw P 0.15)", ylabel="worst rotor shaft power in the holds (W)", ylim=(0, None))
    b.set_title("Too much roll D thrashes fast rotors", fontsize=10)
    for ax, k in ((a, "ATC_RAT_YAW_P"), (b, "ATC_RAT_RLL_D")):
        ax.axvline(P.TUNE_AP[k], color=GREEN, lw=1.5)
        ax.text(P.TUNE_AP[k], ax.get_ylim()[1] * 0.03, f" design {P.TUNE_AP[k]}", color=GREEN, fontsize=8)
        ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(out / "d_window.png", dpi=130)


if __name__ == "__main__":
    main()
