#!/usr/bin/env python3
"""Fly the craft in ArduPilot SITL and score the flights, for the craft requirements.

    ./flights.py --out RESULTS/flights.json [--repeat 3] [--set KEY=JSON ...]

Each flight is sitl.sh's: take off, hover, 5 m north and back, land, in calm air unless --set says otherwise. Logs go to
flights/N/ beside the result, or --logs DIR/N (two runs writing one folder would empty each other's).
  failed             flights without data, not disarmed after landing, or tipped past 60 degrees
  settled_m_worst    largest horizontal error in the last 3 s of the three holds; NO_FLIGHT when no flight got that far
  overshoot_m_worst  furthest past the target in the two moves
  wobble_deg_worst   roll or pitch swinging about its trend in the last 5 s of a hold, standard deviation, worst of the holds and
                     flights: how near a flight that passes is to losing control. It repeats to about 0.02 degrees
  thrust_to_weight   both rotors at full thrust over the weight
  rotor_W_mean       both rotors' shaft power over the holds, mean of the flights that did not fail
A failed flight's folder also keeps ArduPilot's own log (ardupilot.BIN), sitl.log and backend.log.
ArduPilot flies with its copter defaults, bicopter.parm, then params.TUNE_AP over them.
"""
import argparse
import csv
import fcntl
import json
import math
import os
import shutil
import socket
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.append(str(HERE.parents[1] / "report"))
import jobs  # noqa: E402
import evidence  # noqa: E402
from model import Bicopter, load_params  # noqa: E402

ARDUPILOT = Path(os.environ.get("ARDUPILOT", Path.home() / "workspace/ardupilot"))  # as in sitl.sh
PYTHON = Path(os.environ.get("PYTHON", Path.home() / "workspace/ardupilot-venv/bin/python"))
LANES = 3             # flights at a time; SITL runs in real time and needs a free core each
NO_WOBBLE = 180.0     # degrees, for a flight with no hold to score
NO_FLIGHT = 1000.0    # m, so that a craft that cannot fly fails its limits and does not go unjudged
HOLDS = {"hover": 0, "north": 5, "return": 0}


HELD = []   # the lock files of the instances this process has taken, held until it exits


def free_instances():
    """SITL instance numbers whose ports nothing is using. Each is locked for this process (a file in /tmp/droneship-sitl-UID,
    freed by the kernel when it exits), as a port checked free is free only until another run, checking at once, takes it."""
    locks = Path(f"/tmp/droneship-sitl-{os.getuid()}")
    locks.mkdir(exist_ok=True)
    for n in range(20, 200):
        f = open(locks / str(n), "w")
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            f.close()
            continue
        try:
            for kind, port in ((socket.SOCK_STREAM, 5760 + 10 * n), (socket.SOCK_DGRAM, 9002 + 10 * n)):
                with socket.socket(socket.AF_INET, kind) as s:
                    s.bind(("127.0.0.1", port))
        except OSError:
            f.close()
            continue
        HELD.append(f)
        yield n


def fly(folder, instance, sets, tune):
    """One flight with the ArduPilot parameters `tune` over bicopter.parm; its CSV and log end up in `folder`."""
    folder.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as t:
        parm = Path(t) / "tune.parm"
        parm.write_text("".join(f"{k} {v}\n" for k, v in tune.items()))
        try:   # real time: the scheduler serves a lane first and counts it as half a core (report/scheduler.py)
            jobs.run([HERE / "sitl.sh", t, *sets], kind="realtime", env={**os.environ, "INSTANCE": str(instance), "EXTRA_PARM": str(parm)},
                     stdout=folder / "fly.log", merge=True, timeout=400)
        except subprocess.TimeoutExpired:
            with open(folder / "fly.log", "a") as log:
                log.write("\ntimed out waiting for the flight\n")
        for f in ("flight.csv", "energy.csv"):
            if (Path(t) / f).exists():
                shutil.copy(Path(t) / f, folder)
        if score(folder)["failed"]:
            for f in (*Path(t).glob("logs/*.BIN"), Path(t) / "sitl.log", Path(t) / "backend.log"):
                if f.exists():
                    shutil.copy(f, folder / ("ardupilot.BIN" if f.suffix == ".BIN" else f.name))


def score(folder):
    f, log = folder / "flight.csv", (folder / "fly.log").read_text()
    phases = {}
    for r in csv.DictReader(f.open()) if f.exists() else ():
        phases.setdefault(r["phase"], []).append({k: float(r[k]) for k in ("t_s", "north_m", "east_m", "roll_deg", "pitch_deg")})
    if not set(HOLDS) <= set(phases):
        return {"failed": 1, "settled_m": NO_FLIGHT, "overshoot_m": NO_FLIGHT, "wobble_deg": NO_WOBBLE}
    every = [r for p in phases.values() for r in p]
    power = holds_power(folder / "energy.csv", [(phases[p][0]["t_s"], phases[p][-1]["t_s"]) for p in HOLDS])
    return {"failed": int("timed out" in log or any(max(abs(r["roll_deg"]), abs(r["pitch_deg"])) > 60 for r in every)),
            "settled_m": max(math.hypot(r["north_m"] - t, r["east_m"]) for p, t in HOLDS.items() for r in phases[p] if r["t_s"] > phases[p][-1]["t_s"] - 3),
            "wobble_deg": max(wobble(phases[p], k) for p in HOLDS for k in ("roll_deg", "pitch_deg")),
            "overshoot_m": max(max(r["north_m"] for r in phases["north"]) - 5, -min(r["north_m"] for r in phases["return"])),
            "pitch_max_deg": max(abs(r["pitch_deg"]) for p in HOLDS for r in phases[p]), **power}


def wobble(rows, key, last_s=5.0):
    """Standard deviation of rows' `key` about its straight-line trend over the last `last_s` seconds."""
    t, v = np.array([(r["t_s"], r[key]) for r in rows if r["t_s"] > rows[-1]["t_s"] - last_s]).T
    return float(np.std(v - np.polyval(np.polyfit(t - t[0], v, 1), t - t[0]))) if len(t) > 10 else NO_WOBBLE


def holds_power(f, spans):
    """Mean powers over the hold phases from the backend's running tally: both rotors' shaft power (drag torque times speed, and
    spinning up), the tilt servos' work against the pivots' friction, and how far the servos travel, per second."""
    if not f.exists():
        return {}
    rows = [{k: float(v) for k, v in r.items()} for r in csv.DictReader(f.open())]
    t = np.array([r["t_s"] for r in rows])
    out, span = {}, sum(b - a for a, b in spans)
    for k in rows[0]:
        if k == "t_s":
            continue
        v = np.array([r[k] for r in rows])
        out[k] = sum(np.interp(b, t, v) - np.interp(a, t, v) for a, b in spans) / span
    return {"rotor_W": out["rotor_J"] + out["spinup_J"], "friction_mW": 1000 * out["friction_J"],
            "servo_travel_deg_s": math.degrees(out["servo_travel_rad"])}


def prepare(parms):
    """The tune with NAME=VALUE `parms` over it, craft.json's path and what it was made from. Stops if craft.json is stale or the simulator missing."""
    config, repo = HERE / "bicopter.json", HERE.parents[1]
    craft_file = (HERE / json.loads(config.read_text())["craft"]).resolve()
    sys.path.insert(0, str(craft_file.parent))
    import craft as C
    import params as P
    made_from = json.loads(craft_file.read_text())["made_from"]
    if made_from != C.made_from():
        sys.exit(f"{craft_file.relative_to(repo)} is not the craft as designed now; run CAD/bicopter/craft.py")
    for need in (ARDUPILOT / "build/sitl/bin/arducopter", PYTHON):  # a missing simulator is not a failed flight
        if not need.exists():
            sys.exit(f"{need} is missing: install the simulator (README.md)")
    return {**P.TUNE_AP, **{n: float(v) for n, v in (s.split("=", 1) for s in parms)}}, craft_file, made_from


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True)
    ap.add_argument("--repeat", type=int, default=3)
    ap.add_argument("--logs", help="folder for the flights' logs, emptied first; flights/ beside --out by default")
    ap.add_argument("--set", action="append", default=[], metavar="KEY=JSON")
    ap.add_argument("--parm", action="append", default=[], metavar="NAME=VALUE", help="an ArduPilot parameter over params.TUNE_AP, for exploring a tune")
    a = ap.parse_args()
    config, repo = HERE / "bicopter.json", HERE.parents[1]
    params = load_params(config, a.set)
    craft = Bicopter(params)
    tune, craft_file, made_from = prepare(a.parm)
    logs = Path(a.logs).resolve() if a.logs else Path(a.out).resolve().parent / "flights"
    shutil.rmtree(logs, ignore_errors=True)
    folders, free = [logs / str(i + 1) for i in range(a.repeat)], free_instances()
    with ThreadPoolExecutor(LANES) as pool:
        list(pool.map(fly, folders, [next(free) for _ in folders], [a.set] * len(folders), [tune] * len(folders)))
    runs = {d.name: score(d) for d in folders}
    made = [craft_file, config, *(HERE / f for f in ("backend.py", "fly.py", "sitl.sh", "bicopter.parm")),
            *(repo / k for k in made_from), *(f for d in folders for f in sorted(d.iterdir()))]
    d = dict(flights=len(runs), failed=sum(r["failed"] for r in runs.values()), settled_m_worst=max(r["settled_m"] for r in runs.values()),
             wobble_deg_worst=max(r["wobble_deg"] for r in runs.values()), overshoot_m_worst=max(r["overshoot_m"] for r in runs.values()), thrust_to_weight=2 * params["rotors"]["max_thrust_N"] / craft.net_weight_N(),
             hover_throttle=craft.hover_throttle(),
             **{f"{k}_mean": float(np.mean([r[k] for r in runs.values() if k in r and not r["failed"]] or [math.nan]))
                for k in ("rotor_W", "friction_mW", "servo_travel_deg_s")}, mass_g=craft.mass * 1000, com_below_axis_mm=float(craft.cog[2]) * 1000, set=a.set, tune=tune, runs=runs)
    evidence.write(a.out, "sim/bicopter/flights.py (ArduCopter SITL)", made, **d)
    print({k: round(v, 3) if isinstance(v, float) else v for k, v in d.items() if k != "runs"})


if __name__ == "__main__":
    main()
