#!/usr/bin/env python3
"""Figures for the flight-control tune.

    python3 CAD/bicopter/flight-control/window.py figures DIR

d_window.png: position error and rotor power against ArduCopter's roll rate D, at the fast and slow ends of the rotor's time
constant, from the exploratory sweep in sweep.json (not evidence for a criterion), with the window both ends fly in and the
design's value from params.TUNE_AP.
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

ENDS = {0.02: ("rotor 0.02 s, servo 500 °/s", "#2a6fdb"), 0.08: ("rotor 0.08 s, servo 300 °/s", "#d9822b")}
SETTLED_LIMIT = 0.1   # m, C11 and F2


def main():
    if len(sys.argv) != 3 or sys.argv[1] != "figures":
        sys.exit(__doc__)
    out = Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    runs = json.loads((HERE / "sweep.json").read_text())["runs"]
    fig, (a, b) = plt.subplots(2, 1, figsize=(7, 6.2), sharex=True)
    for lag, (label, colour) in ENDS.items():
        rs = sorted((r for r in runs if r["rotor_s"] == lag), key=lambda r: r["ATC_RAT_RLL_D"])
        a.plot([r["ATC_RAT_RLL_D"] for r in rs], [r["settled_m_worst"] for r in rs], "o-", color=colour, label=label)
        ok = [r for r in rs if r["rotor_W_mean"] is not None]
        b.plot([r["ATC_RAT_RLL_D"] for r in ok], [r["rotor_W_mean"] for r in ok], "o-", color=colour, label=label)
    d = P.TUNE_AP["ATC_RAT_RLL_D"]
    for ax in (a, b):
        ax.axvspan(0.008, 0.009, color="#3a9d5d", alpha=0.15, lw=0)
        ax.axvline(d, color="#3a9d5d", lw=1.5)
        ax.axvline(0.0036, color="#888", lw=1, ls=":")
        ax.grid(alpha=0.3)
    a.axhline(SETTLED_LIMIT, color="#c03030", lw=1, ls="--")
    a.text(0.0037, SETTLED_LIMIT * 1.3, "limit 0.1 m", color="#c03030", fontsize=8)
    a.set_yscale("log")
    a.set_ylabel("worst position error once settled (m)")
    a.legend(fontsize=8, loc="upper center")
    a.text(0.0037, 3, "stock 0.0036", color="#666", fontsize=8)
    a.text(d + 0.0001, 0.032, f"design {d}", color="#2b7a46", fontsize=8)
    b.set_ylabel("rotor shaft power in the holds (W)")
    b.set_xlabel("ATC_RAT_RLL_D")
    b.text(0.0081, 450, "both ends\nfly", color="#2b7a46", fontsize=8)
    fig.suptitle("Roll D: too little diverges with a slow rotor, too much thrashes a fast one", fontsize=10)
    fig.tight_layout()
    fig.savefig(out / "d_window.png", dpi=130)


if __name__ == "__main__":
    main()
