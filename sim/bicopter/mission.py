#!/usr/bin/env python3
"""Fly the mission in ArduPilot SITL: hover and move with the balloon in a draught, lose it, and land on the rotors.

    ./mission.py --out FOLDER CASES.json

CASES.json: {"name": {"payload_g": 100, "wind": [north, east], "thrust": 0.7, "release": true, "alt": 30, "set": ["key=json"],
"parm": ["NAME value"], "hover": 20, "dist": 5, "react": 3,
"repeat": 1}, ...}; every key may be left out. "thrust" is the share of full thrust that the battery still gives, for the
whole flight. "balloon": false flies without one. The balloon is sized to carry BUOYANCY of the craft without payload. Writes FOLDER/summary.json and each flight's logs.
The position source is SITL's simulated GPS, and LAND is commanded "react" seconds after the loss: nothing aboard detects it.
"""
import argparse
import csv
import json
import math
import os
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from flights import HERE, HOLDS, free_instances, jobs
from model import load_params

BUOYANCY = 0.9
LANES = 14
SPEEDUP = 5             # times real time at most; fly.py keeps simulated time, so a slower computer only takes longer
PAYLOAD_HANG_M = 0.10   # payload held under the battery, above the skids' feet


def balloon(p):
    """(diameter, envelope mass) that carry BUOYANCY of the craft and envelope, without payload, which the rotors lift; the envelope is 30 g at 0.9 m and grows with its area."""
    b, d = p["balloon"], 1.0
    craft = sum(c["mass_kg"] for c in p["components"])
    for _ in range(100):
        envelope = 0.030 * (d / 0.9) ** 2
        lift = p["air_density_kg_m3"] - b["gas_density_kg_m3"]       # of the gas, per volume
        d = (BUOYANCY * (craft + envelope) / lift * 6 / math.pi) ** (1 / 3)
    return d, envelope


def sets(p, case):
    kg, (n, e), rotors = case.get("payload_g", 0) / 1000, case.get("wind", [0, 0]), p["rotors"]
    out = [f"load.mass_kg={kg}", f"load.hang_m={PAYLOAD_HANG_M}", f"wind.ned_m_s=[{n},{e},0]"]
    if case.get("balloon", True):
        d, envelope = balloon(p)
        out += [f"balloon.diameter_m={d:.4f}", f"balloon.envelope_mass_kg={envelope:.4f}"]
    share = case.get("thrust", 1.0)
    out += [f"rotors.max_thrust_N={rotors['max_thrust_N'] * share}", f"rotors.max_omega_rad_s={rotors['max_omega_rad_s'] * math.sqrt(share)}"]
    return out + case.get("set", [])


def fly(folder, instance, p, case):
    folder.mkdir(parents=True, exist_ok=True)
    args = f"--alt {case.get('alt', 30)} --hover {case.get('hover', 20)} --dist {case.get('dist', 5)} --react {case.get('react', 3)}" + (" --release-ch 9" if case.get("release", True) else "")
    env = {**os.environ, "INSTANCE": str(instance), "SPEEDUP": str(SPEEDUP), "FLY_ARGS": args}
    if case.get("parm"):
        (folder / "extra.parm").write_text("\n".join(case["parm"]) + "\n")
        env["EXTRA_PARM"] = str(folder / "extra.parm")
    try:   # real time: the scheduler serves a lane first and counts it as half a core (report/scheduler.py)
        jobs.run([HERE / "sitl.sh", folder, *sets(p, case)], kind="realtime", env=env, stdout=folder / "fly.log", merge=True, timeout=500)
    except subprocess.TimeoutExpired:
        with open(folder / "fly.log", "a") as log:
            log.write("\ntimed out waiting for the flight\n")


def score(folder, alt):
    log, back = (folder / "fly.log").read_text(), (folder / "backend.log").read_text()
    f, phases = folder / "flight.csv", {}
    for r in csv.DictReader(f.open()) if f.exists() else ():
        phases.setdefault(r["phase"], []).append({k: float(v) for k, v in r.items() if k != "phase" and v})
    off = lambda rows, t: max(math.hypot(r["north_m"] - t, r["east_m"]) for r in rows)  # noqa: E731
    tip = lambda rows: max(max(abs(r["roll_deg"]), abs(r["pitch_deg"])) for r in rows)  # noqa: E731
    d = {"landed": "timed out" not in log and bool(phases.get("land")), "messages": re.findall(r"timed out.*|.*(?:[Cc]rash|[Ff]ailsafe).*", log)}
    for k, t in HOLDS.items():
        if phases.get(k):
            d[f"{k}_off_m"] = round(off([r for r in phases[k] if r["t_s"] > phases[k][-1]["t_s"] - 3], t), 2)
    moves = [r for k in HOLDS for r in phases.get(k, [])]
    if moves:
        d["tip_before_deg"] = round(tip(moves), 1)
        d["height_off_m"] = round(max(abs(r["down_m"] + alt) for r in moves), 1)
        d["furthest_off_m"] = round(max(off(phases[k], t) for k, t in HOLDS.items() if phases.get(k)), 1)
    down = phases.get("lost", []) + phases.get("land", [])
    if phases.get("lost"):
        start = phases["lost"][0]
        d["tip_after_deg"] = round(tip(down), 1)
        d["sink_worst_m_s"] = round(max(r["down_m_s"] for r in down), 2)
        d["drop_in_lost_m"] = round(max(r["down_m"] for r in phases["lost"]) - start["down_m"], 2)
        d["drift_m"] = round(max(math.hypot(r["north_m"] - start["north_m"], r["east_m"] - start["east_m"]) for r in down), 1)
    hits = re.findall(r"touchdown at .*?, ([\d.-]+) m/s", back)
    d["touchdown_m_s"] = float(hits[-1]) if hits else None
    up = re.findall(r"balloon lost at .*?, ([\d.-]+) m up", back)
    d["lost_at_m"] = float(up[0]) if up else None
    return d


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cases")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    p, out, free = load_params(HERE / "bicopter.json"), Path(a.out).resolve(), free_instances()
    cases = {f"{k}-{i + 1}" if c.get("repeat", 1) > 1 else k: c for k, c in json.loads(Path(a.cases).read_text()).items() for i in range(c.get("repeat", 1))}
    with ThreadPoolExecutor(LANES) as pool:
        list(pool.map(lambda job: fly(out / job[0], job[2], p, job[1]), [(k, c, next(free)) for k, c in cases.items()]))
    summary = {k: {"case": c, "sets": sets(p, c), **score(out / k, c.get("alt", 30))} for k, c in cases.items()}
    (out / "summary.json").write_text(json.dumps(summary, indent=1) + "\n")
    for k, s in summary.items():
        print(k, {x: y for x, y in s.items() if x not in ("case", "sets")})


if __name__ == "__main__":
    main()
