#!/usr/bin/env python3
"""The craft's normal state and its emergency, for the craft requirements: hold position under the balloon in a draught, then land
on the rotors after a burst. Flown with balloon_control.py and balloon_loss.py on the physics model alone (no ArduPilot).

    ./balloon_flights.py --out RESULTS/balloon.json

Both use small sensor errors. Holding uses the servo's full travel; so does flight above 2 m, and below that the tilt is held to
params.tilt_max (PLAN.md, R2), as a craft with more tilt carries too much speed into a burst near the floor. The draught comes from four sides, as a fault showed up from one only.
  hold_m_worst        furthest off in the last 5 s of each hold
  hold_failed         flights that missed any other limit that keeps the craft safe: height, touchdown, lean
  landings_failed     landings after a burst outside balloon_loss.LIMITS, and false alarms
  payload_at_twr_g    payload that leaves TWR on the rotors alone, with the empty envelope aboard (R18)
"""
import argparse
import json
import math
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.append(str(REPO / "report"))
sys.path.append(str(REPO / "CAD/bicopter"))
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


def held(job):
    case, wind = job
    return hold.flight((HOLDS[case], WINDS[wind], P.servo_travel, hold.SENSORS[SENSORS], 1, {}, None))[1]


def landed(job):
    grams, moment, height, burst = job
    o = {"wind": WINDS["from east"], "tilt": min(HEIGHTS[height], P.servo_travel), "sensors": SENSORS, "react": None, "off": (0, 0), "gains": {}}
    try:
        return loss.flight(((8, grams), moment, height, burst, 1, o))[1]    # 8: the craft's own thrust, whatever params.py gives
    except loss.Grounded:       # it never got to the burst
        return {"payload_g": grams, "moment": moment, "height_m": height, "burst": burst, "false_alarm": False, "failed": ["on the ground before the burst"],
                **dict.fromkeys((*loss.LIMITS, "noticed_s"), math.inf)}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    config = HERE / "bicopter.json"
    craft_file = (HERE / json.loads(config.read_text())["craft"]).resolve()
    made_from = json.loads(craft_file.read_text())["made_from"]
    if made_from != C.made_from():
        sys.exit(f"{craft_file.relative_to(REPO)} is not the craft as designed now; run CAD/bicopter/craft.py")
    holds = [(c, w) for c in HOLDS for w in WINDS]
    falls = [(g, m, h, True) for g in PAYLOADS for m in loss.MOMENTS for h in HEIGHTS] + [(g, m, 10.0, False) for g in PAYLOADS for m in ("hover", "ahead", "climbing")]
    with ProcessPoolExecutor() as pool:
        h, f = pool.map(held, holds), pool.map(landed, falls)
        h, f = list(h), list(f)
    finite = lambda v: v if math.isfinite(v) else 1000.0  # noqa: E731
    runs = {f"{c}, {w}": {k: finite(v) if isinstance(v, float) else v for k, v in d.items()} for (c, w), d in zip(holds, h)}
    down = [d for d in f if d["burst"] and not d["false_alarm"]]
    empty = loss.bare(hold.params()[0])
    most = {k: max(finite(d[k]) for d in down) for k in (*loss.LIMITS, "noticed_s")}
    d = dict(hold_m_worst=max(r["hold_m"] for r in runs.values()), hold_failed=sum(any(n in r["failed"] for n in SAFE) for r in runs.values()), hold_flights=len(runs),
             overshoot_m_worst=max(r["overshoot_m"] for r in runs.values()), landings=sum(x["burst"] for x in f), landings_failed=sum(bool(x["failed"]) for x in f),
             landing_worst=most, payload_at_twr_g=1000 * (2 * P.FLIGHT["max_thrust_N"] / TWR / loss.G - empty.mass_kg), twr=TWR, holds=runs,
             failed_landings=[{k: x[k] for k in ("payload_g", "moment", "height_m", "burst", "failed")} for x in f if x["failed"]])
    evidence.write(a.out, "sim/bicopter/balloon_flights.py (physics model)", [craft_file, config, *(REPO / k for k in made_from)], **d)
    print({k: round(v, 3) if isinstance(v, float) else v for k, v in d.items() if k != "holds"})


if __name__ == "__main__":
    main()
