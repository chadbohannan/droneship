#!/usr/bin/env python3
"""Fly one ArduPilot tune at every corner of the actuator estimates, in a draught and with a turn, and score the flights.

    ./corners.py --out RESULTS/corners.json [--repeat 1] [--only CORNER ...] [--parm NAME=VALUE ...] [--draught 1.3]

A corner is an end of the actuators' speed (ENDS) with one craft figure, or all of them, at the end of its range (CRAFT). Each flight
is flights.py's (hover, 5 m north and back, land) with a 90 degree turn on the spot after the return, in a steady draught from the
north-east, so that both axes feel it. Without the balloon. SPEEDUP=4 in the environment gives the same scores sooner.
  failed             flights that flights.py counts as failed
  settled_m_worst    largest horizontal error in the last 3 s of the four holds
  wobble_deg_worst   roll or pitch swinging about its trend in the last 5 s of a hold, standard deviation
  turn_off_deg_worst how far the heading is from the commanded one in the last 3 s of the turn's hold
  turn_drift_m_worst furthest from the point during the turn
  rotor_W_worst      rotor shaft power over the first three holds: a thrashing rotor shows here
Each has the corner it came from beside it (..._at). The ranges are estimates.json's.
"""
import argparse
import csv
import json
import math
import os
import shutil
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import flights as F
from flights import evidence, jobs

ENDS = {"fast": ["rotors.motor_time_constant_s=0.02", "tilt.rate_deg_s=500"],
        "slow": ["rotors.motor_time_constant_s=0.08", "tilt.rate_deg_s=300"]}
# rotor inertia x1.7; the dead band is the servo's 0.5 degrees and the joint's friction
INERTIA, PLAY = ["rotors.rotor_inertia_kg_m2=1.19e-5"], ["tilt.backlash_deg=1.0", "tilt.deadband_deg=0.53"]
WEAK, STRONG = ["rotors.max_thrust_N=6.0"], ["rotors.max_thrust_N=10.0"]
CRAFT = {"base": [], "6N": WEAK, "10N": STRONG, "inertia": INERTIA, "play": PLAY,
         "6N-all": WEAK + INERTIA + PLAY, "10N-all": STRONG + INERTIA + PLAY}
CORNERS = {f"{e}-{c}": s + t for e, s in ENDS.items() for c, t in CRAFT.items()}
TURN_DEG = 90.0


def turned(folder):
    """The turn's scores from a flight's log, or the worst there is when it never got to the turn."""
    f = folder / "flight.csv"
    rows = [{k: v if k == "phase" else float(v) for k, v in r.items() if v} for r in csv.DictReader(f.open())] if f.exists() else []
    turn, before = [r for r in rows if r["phase"] == "turn"], [r for r in rows if r["phase"] == "return"]
    if not turn or not before:
        return {"turn_settled_m": F.NO_FLIGHT, "turn_drift_m": F.NO_FLIGHT, "turn_off_deg": 180.0, "turn_wobble_deg": F.NO_WOBBLE}
    off = [math.hypot(r["north_m"], r["east_m"]) for r in turn]
    late = [i for i, r in enumerate(turn) if r["t_s"] > turn[-1]["t_s"] - 3]
    target = before[-1]["yaw_deg"] + TURN_DEG
    return {"turn_settled_m": max(off[i] for i in late), "turn_drift_m": max(off),
            "turn_off_deg": max(abs((turn[i]["yaw_deg"] - target + 180) % 360 - 180) for i in late),
            "turn_wobble_deg": max(F.wobble(turn, k) for k in ("roll_deg", "pitch_deg"))}


def score(folder):
    s, t = F.score(folder), turned(folder)
    s["settled_m"], s["wobble_deg"] = max(s["settled_m"], t.pop("turn_settled_m")), max(s["wobble_deg"], t.pop("turn_wobble_deg"))
    return {**s, **t}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True)
    ap.add_argument("--repeat", type=int, default=1)
    ap.add_argument("--only", action="append", choices=CORNERS)
    ap.add_argument("--parm", action="append", default=[], metavar="NAME=VALUE")
    ap.add_argument("--set", action="append", default=[], metavar="KEY=JSON", help="over every corner's own")
    ap.add_argument("--draught", type=float, default=1.3, help="m/s")
    a = ap.parse_args()
    tune, craft_file, made_from = F.prepare(a.parm)
    repo, logs = F.HERE.parents[1], Path(a.out).resolve().with_suffix("")
    shutil.rmtree(logs, ignore_errors=True)
    v = -a.draught / math.sqrt(2)
    sets = {c: [f"wind.ned_m_s=[{v:.3f},{v:.3f},0]", *CORNERS[c], *a.set] for c in a.only or CORNERS}
    os.environ["FLY_ARGS"] = f"--turn {TURN_DEG}"   # sitl.sh hands it to fly.py
    flown = [(logs / f"{c}-{i + 1}", s) for c, s in sets.items() for i in range(a.repeat)]
    free = F.free_instances()
    flown = [(d, next(free), s) for d, s in flown]
    with ThreadPoolExecutor(2 * jobs.cores()) as pool:   # a lane is half a core; the scheduler admits what fits
        list(pool.map(lambda j: F.fly(*j, tune), flown))
    runs = {d.name: score(d) for d, _, _ in flown}
    worst = {}
    for k in ("settled_m", "wobble_deg", "turn_off_deg", "turn_drift_m", "rotor_W"):
        at = max(runs, key=lambda n: runs[n].get(k, -1))
        worst[f"{k}_worst"], worst[f"{k}_at"] = runs[at].get(k, math.nan), at
    made = [craft_file, F.HERE / "bicopter.json", *(F.HERE / f for f in ("flights.py", "backend.py", "fly.py", "sitl.sh", "bicopter.parm")),
            *(repo / k for k in made_from), *(f for d, _, _ in flown for f in sorted(d.iterdir()))]
    d = dict(flights=len(runs), failed=sum(r["failed"] for r in runs.values()), **worst, draught_m_s=a.draught, corners=sets, tune=tune, runs=runs)
    evidence.write(a.out, "sim/bicopter/corners.py (ArduCopter SITL)", made, **d)
    for n, r in runs.items():
        print(n, {k: round(x, 3) for k, x in r.items()})
    print({k: round(x, 3) if isinstance(x, float) else x for k, x in d.items() if k not in ("runs", "corners", "tune")})


if __name__ == "__main__":
    main()
