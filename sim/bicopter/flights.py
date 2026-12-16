#!/usr/bin/env python3
"""Fly the craft in ArduPilot SITL and score the flights, for the craft requirements.

    ./flights.py --out RESULTS/flights.json [--repeat 3] [--set KEY=JSON ...]

Each flight is sitl.sh's: take off, hover, 5 m north and back, land, in calm air unless --set says otherwise. Logs go to
flights/N/ beside the result.
  failed             flights without data, not disarmed after landing, or tipped past 60 degrees
  settled_m_worst    largest horizontal error in the last 3 s of the three holds; NO_FLIGHT when no flight got that far
  overshoot_m_worst  furthest past the target in the two moves
  thrust_to_weight   both rotors at full thrust over the weight
"""
import argparse
import csv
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

HERE = Path(__file__).resolve().parent
sys.path.append(str(HERE.parents[1] / "report"))
import evidence  # noqa: E402
from model import Bicopter, load_params  # noqa: E402

ARDUPILOT = Path(os.environ.get("ARDUPILOT", Path.home() / "workspace/ardupilot"))  # as in sitl.sh
PYTHON = Path(os.environ.get("PYTHON", Path.home() / "workspace/ardupilot-venv/bin/python"))
LANES = 3             # flights at a time; SITL runs in real time and needs a free core each
NO_FLIGHT = 1000.0    # m, so that a craft that cannot fly fails its limits and does not go unjudged
HOLDS = {"hover": 0, "north": 5, "return": 0}


def free_instances():
    """SITL instance numbers whose ports nothing is using."""
    for n in range(20, 200):
        try:
            for kind, port in ((socket.SOCK_STREAM, 5760 + 10 * n), (socket.SOCK_DGRAM, 9002 + 10 * n)):
                with socket.socket(socket.AF_INET, kind) as s:
                    s.bind(("127.0.0.1", port))
        except OSError:
            continue
        yield n


def fly(folder, instance, sets):
    """One flight; its CSV and log end up in `folder`."""
    folder.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as t:
        with open(folder / "fly.log", "w") as log:
            try:
                subprocess.run([HERE / "sitl.sh", t, *sets], env={**os.environ, "INSTANCE": str(instance)}, stdout=log, stderr=subprocess.STDOUT, timeout=400)
            except subprocess.TimeoutExpired:
                log.write("\ntimed out waiting for the flight\n")
        if (Path(t) / "flight.csv").exists():
            shutil.copy(Path(t) / "flight.csv", folder)


def score(folder):
    f, log = folder / "flight.csv", (folder / "fly.log").read_text()
    phases = {}
    for r in csv.DictReader(f.open()) if f.exists() else ():
        phases.setdefault(r["phase"], []).append({k: float(r[k]) for k in ("t_s", "north_m", "east_m", "roll_deg", "pitch_deg")})
    if not set(HOLDS) <= set(phases):
        return {"failed": 1, "settled_m": NO_FLIGHT, "overshoot_m": NO_FLIGHT}
    every = [r for p in phases.values() for r in p]
    return {"failed": int("timed out" in log or any(max(abs(r["roll_deg"]), abs(r["pitch_deg"])) > 60 for r in every)),
            "settled_m": max(math.hypot(r["north_m"] - t, r["east_m"]) for p, t in HOLDS.items() for r in phases[p] if r["t_s"] > phases[p][-1]["t_s"] - 3),
            "overshoot_m": max(max(r["north_m"] for r in phases["north"]) - 5, -min(r["north_m"] for r in phases["return"])),
            "pitch_max_deg": max(abs(r["pitch_deg"]) for p in HOLDS for r in phases[p])}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True)
    ap.add_argument("--repeat", type=int, default=3)
    ap.add_argument("--set", action="append", default=[], metavar="KEY=JSON")
    a = ap.parse_args()
    config, repo = HERE / "bicopter.json", HERE.parents[1]
    params = load_params(config, a.set)
    craft, craft_file = Bicopter(params), (HERE / json.loads(config.read_text())["craft"]).resolve()
    sys.path.insert(0, str(craft_file.parent))
    import craft as C
    made_from = json.loads(craft_file.read_text())["made_from"]
    if made_from != C.made_from():
        sys.exit(f"{craft_file.relative_to(repo)} is not the craft as designed now; run CAD/bicopter/craft.py")
    for need in (ARDUPILOT / "build/sitl/bin/arducopter", PYTHON):  # a missing simulator is not a failed flight
        if not need.exists():
            sys.exit(f"{need} is missing: install the simulator (README.md)")
    logs = Path(a.out).resolve().parent / "flights"
    shutil.rmtree(logs, ignore_errors=True)
    folders, free = [logs / str(i + 1) for i in range(a.repeat)], free_instances()
    with ThreadPoolExecutor(LANES) as pool:
        list(pool.map(fly, folders, [next(free) for _ in folders], [a.set] * len(folders)))
    runs = {d.name: score(d) for d in folders}
    made = [craft_file, config, *(HERE / f for f in ("backend.py", "fly.py", "sitl.sh", "bicopter.parm")),
            *(repo / k for k in made_from), *(f for d in folders for f in sorted(d.iterdir()))]
    d = dict(flights=len(runs), failed=sum(r["failed"] for r in runs.values()), settled_m_worst=max(r["settled_m"] for r in runs.values()),
             overshoot_m_worst=max(r["overshoot_m"] for r in runs.values()), thrust_to_weight=2 * params["rotors"]["max_thrust_N"] / craft.net_weight_N(),
             hover_throttle=craft.hover_throttle(), mass_g=craft.mass * 1000, com_below_axis_mm=float(craft.cog[2]) * 1000, set=a.set, runs=runs)
    evidence.write(a.out, "sim/bicopter/flights.py (ArduCopter SITL)", made, **d)
    print({k: round(v, 3) if isinstance(v, float) else v for k, v in d.items() if k != "runs"})


if __name__ == "__main__":
    main()
