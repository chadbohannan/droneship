#!/usr/bin/env python3
"""The craft's normal state and its emergency, for the craft requirements: hold position under the balloon in a draught, then land
on the rotors after a burst. Flown with balloon_control.py and balloon_loss.py on the physics model alone (no ArduPilot).

    ./balloon_flights.py --out RESULTS/balloon.json [--set KEY=JSON ...] [--logs RESULTS/flights --log "hold:125 g:from east" --log "burst:125:ahead:10.0"]

--log keeps the log of one of the flights flown, for animate.py to draw: "hold:CASE:WIND" from HOLDS and WINDS, or
"burst:GRAMS:MOMENT:HEIGHT" from PAYLOADS, balloon_loss.MOMENTS and HEIGHTS. Each goes to LOGS/NAME.csv, with the columns of
balloon_control.COLUMNS or balloon_loss.COLUMNS at LOG_HZ, and LOGS/NAME.json, which says what it is.

Both use small sensor errors. Holding uses the servo's full travel; so does flight above 2 m, and below that the tilt is held to
params.tilt_max (PLAN.md, R2), as a craft with more tilt carries too much speed into a burst near the floor. The draught comes from four sides, as a fault showed up from one only.
  hold_m_worst        furthest off in the last 5 s of each hold
  hold_failed         flights that missed any other limit that keeps the craft safe: height, touchdown, lean
  landings_failed     landings after a burst outside balloon_loss.LIMITS, and false alarms
  payload_at_twr_g    payload that leaves TWR on the rotors alone, with the empty envelope aboard (R18)
  hold_rotor_W_mean   both rotors' shaft power, over each whole hold flight, averaged over the holds
The controllers' gains are params.TUNE_HOLD and params.TUNE_LAND, over balloon_control.GAINS and balloon_loss.GAINS.
"""
import argparse
import csv
import json
import math
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.append(str(REPO / "report"))
sys.path.append(str(REPO / "CAD/bicopter"))
import budget  # noqa: E402
import evidence  # noqa: E402
import balloon_control as hold  # noqa: E402
import balloon_loss as loss  # noqa: E402
import craft as C  # noqa: E402
import params as P  # noqa: E402

DRAUGHT, SENSORS, TWR = 1.3, "small", 1.5     # m/s (PLAN.md, Mission); balloon_control.SENSORS; R15
WINDS = {"from south": (DRAUGHT, 0), "from north": (-DRAUGHT, 0), "from west": (0, DRAUGHT), "from east": (0, -DRAUGHT)}
HOLDS = {"empty": {}, "125 g": {"payload_g": 125}, "125 g, rotors 25% weaker than told": {"payload_g": 125, "thrust": 0.75}}
PAYLOADS, HEIGHTS = (0, 125, 250), {1.0: P.tilt_max, 2.0: P.servo_travel, 10.0: P.servo_travel}     # m: deg
SAFE = ("height_m", "touchdown_m_s", "tip_deg")
LOG_HZ = 50                                   # a kept log's rows a second; the flights run at balloon_control.RATE


def use(sets, tune_hold=None, tune_land=None):
    os.nice(10)   # below the real-time SITL lanes that a plan may fly beside these, which starve and fail otherwise (report/budget.py)
    hold.SETS[:] = sets
    P.TUNE_HOLD.update(tune_hold or {})
    P.TUNE_LAND.update(tune_land or {})


def held(job):
    case, wind, keep = job
    with budget.slot():   # a core each, shared with every other CPU-bound process on the machine (report/budget.py)
        rows, d = hold.flight((HOLDS[case], WINDS[wind], P.servo_travel, hold.SENSORS[SENSORS], 1, P.TUNE_HOLD, None))
    return rows if keep else None, d


def landed(job):
    grams, moment, height, burst, keep = job
    o = {"wind": WINDS["from east"], "tilt": min(HEIGHTS[height], P.servo_travel), "sensors": SENSORS, "react": None, "off": (0, 0), "gains": P.TUNE_LAND}
    try:
        with budget.slot():
            rows, d = loss.flight(((8, grams), moment, height, burst, 1, o))    # 8: the craft's own thrust, whatever params.py gives
        return rows if keep else None, d
    except loss.Grounded:       # it never got to the burst
        return None, {"payload_g": grams, "moment": moment, "height_m": height, "burst": burst, "false_alarm": False, "failed": ["on the ground before the burst"],
                      **dict.fromkeys((*loss.LIMITS, "noticed_s"), math.inf)}


def wanted(specs, ap):
    """--log's flights as the keys of the flights flown: ("hold", CASE, WIND) or ("burst", GRAMS, MOMENT, HEIGHT)."""
    out = []
    for spec in specs:
        kind, *rest = spec.split(":")
        try:
            if kind == "hold" and rest[0] in HOLDS and rest[1] in WINDS and len(rest) == 2:
                out.append(("hold", *rest))
                continue
            if kind == "burst" and len(rest) == 3 and int(rest[0]) in PAYLOADS and rest[1] in loss.MOMENTS and float(rest[2]) in HEIGHTS:
                out.append(("burst", int(rest[0]), rest[1], float(rest[2])))
                continue
        except (IndexError, ValueError):
            pass
        ap.error(f"--log {spec!r}: hold:CASE:WIND with CASE of {list(HOLDS)} and WIND of {list(WINDS)}, "
                 f"or burst:GRAMS:MOMENT:HEIGHT with GRAMS of {list(PAYLOADS)}, MOMENT of {list(loss.MOMENTS)}, HEIGHT of {list(HEIGHTS)}")
    return out


def keep(folder, key, rows, d, inputs):
    """Write one flight's log and what it is, for animate.py."""
    if key[0] == "hold":
        _, case, wind = key
        name, columns, tilt = f"hold-{case}-{wind}", hold.COLUMNS, P.servo_travel
        about = dict(title=f"Holding under the balloon: {case}, draught {wind} at {DRAUGHT} m/s", hold_m=d["hold_m"])
    else:
        _, grams, moment, height = key
        name, columns, tilt = f"burst-{grams}-g-{moment}-{height:g}-m", loss.COLUMNS, min(HEIGHTS[height], P.servo_travel)
        about = dict(title=f"Balloon burst at {height:g} m, {grams} g aboard, {moment}: touchdown {d['touchdown_m_s']:.2f} m/s",
                     touchdown_m_s=d["touchdown_m_s"], limits=loss.LIMITS)
    name = "".join(c if c.isalnum() else "-" for c in name.lower()).strip("-")
    while "--" in name:
        name = name.replace("--", "-")
    folder.mkdir(parents=True, exist_ok=True)
    every = max(1, round(hold.RATE / LOG_HZ))
    with open(folder / f"{name}.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(columns)
        w.writerows([c if isinstance(c, str) else round(float(c), 5) for c in r] for r in rows[::every])
    evidence.write(folder / f"{name}.json", "sim/bicopter/balloon_flights.py (physics model)", inputs, log=f"{name}.csv", kind=key[0],
                   tilt_max_deg=tilt, failed=d["failed"], **about)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True)
    ap.add_argument("--logs", help="folder for the logs --log keeps")
    ap.add_argument("--set", action="append", default=[], metavar="KEY=JSON", help="another value in bicopter.json's parameters, as flights.py --set")
    ap.add_argument("--gain", action="append", default=[], metavar="hold|land:NAME=VALUE", help="a gain over params.TUNE_HOLD or TUNE_LAND, for exploring a tune")
    ap.add_argument("--log", action="append", default=[], metavar="FLIGHT", help='a flight to keep the log of, as "hold:CASE:WIND" or "burst:GRAMS:MOMENT:HEIGHT"')
    a = ap.parse_args()
    show = wanted(a.log, ap)
    for g in a.gain:
        which, nv = g.split(":", 1)
        n, v = nv.split("=", 1)
        {"hold": P.TUNE_HOLD, "land": P.TUNE_LAND}[which][n] = float(v)
    use(a.set)
    if show and not a.logs:
        ap.error("--log needs --logs")
    config = HERE / "bicopter.json"
    craft_file = (HERE / json.loads(config.read_text())["craft"]).resolve()
    made_from = json.loads(craft_file.read_text())["made_from"]
    if made_from != C.made_from():
        sys.exit(f"{craft_file.relative_to(REPO)} is not the craft as designed now; run CAD/bicopter/craft.py")
    inputs = [craft_file, config, *(REPO / k for k in made_from)]
    holds = [(c, w) for c in HOLDS for w in WINDS]
    falls = [(g, m, h, True) for g in PAYLOADS for m in loss.MOMENTS for h in HEIGHTS] + [(g, m, 10.0, False) for g in PAYLOADS for m in ("hover", "ahead", "climbing")]
    keys = [("hold", *x) for x in holds] + [("burst", *x[:3]) if x[3] else None for x in falls]
    with ProcessPoolExecutor(budget.slots(), initializer=use, initargs=(a.set, P.TUNE_HOLD, P.TUNE_LAND)) as pool:
        h = pool.map(held, [(*x, ("hold", *x) in show) for x in holds])
        f = pool.map(landed, [(*x, x[3] and ("burst", *x[:3]) in show) for x in falls])
        flown = list(h) + list(f)
    for key, (rows, d) in zip(keys, flown):
        if rows is not None:
            keep(Path(a.logs), key, rows, d, inputs)
    h, f = [d for _, d in flown[:len(holds)]], [d for _, d in flown[len(holds):]]
    finite = lambda v: v if math.isfinite(v) else 1000.0  # noqa: E731
    runs = {f"{c}, {w}": {k: finite(v) if isinstance(v, float) else v for k, v in d.items()} for (c, w), d in zip(holds, h)}
    down = [d for d in f if d["burst"] and not d["false_alarm"]]
    empty = loss.bare(hold.params()[0])
    most = {k: max(finite(d[k]) for d in down) for k in (*loss.LIMITS, "noticed_s")}
    d = dict(hold_m_worst=max(r["hold_m"] for r in runs.values()), hold_failed=sum(any(n in r["failed"] for n in SAFE) for r in runs.values()), hold_flights=len(runs),
             overshoot_m_worst=max(r["overshoot_m"] for r in runs.values()), turned_deg_worst=max(r["turned_deg"] for r in runs.values()), hold_rotor_W_mean=sum(r["rotor_W"] for r in runs.values()) / len(runs), landings=sum(x["burst"] for x in f), landings_failed=sum(bool(x["failed"]) for x in f),
             landing_worst=most, set=a.set, tune_hold=P.TUNE_HOLD, tune_land=P.TUNE_LAND, payload_at_twr_g=1000 * (2 * P.FLIGHT["max_thrust_N"] / TWR / loss.G - empty.mass_kg), twr=TWR, holds=runs,
             failed_landings=[{k: x[k] for k in ("payload_g", "moment", "height_m", "burst", "failed")} for x in f if x["failed"]])
    evidence.write(a.out, "sim/bicopter/balloon_flights.py (physics model)", inputs, **d)
    print({k: round(v, 3) if isinstance(v, float) else v for k, v in d.items() if k != "holds"})


if __name__ == "__main__":
    main()
