#!/usr/bin/env python3
"""Animated GIFs of the bicopter's flights, from logs: what the controller does, through the whole flight.

    ./animate.py figures OUT LOG...       # LOG: a log's .csv, or a folder of them

It flies nothing: it draws the logs balloon_flights.py keeps for the plan (--log), which are the flights its criteria come from, or a log
balloon_control.py or balloon_loss.py wrote with --out. A log's .json beside it, if there, gives its title and tilt limit; without one,
the title is the file's name and the limit the craft's.

The craft is drawn as two duct rings on the tie tube, each turned by its servo's angle as the model had it, with thrust arrows scaled by
throttle and a green nose tick. Below: the servos' angles and the throttles, and for a burst the sink rate against its touchdown limit.
The drawing itself is report/flightgif.py, shared by every craft. The balloon is not drawn: no log has it.
"""
import csv
import json
import math
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.append(str(REPO / "report"))
sys.path.append(str(REPO / "CAD/bicopter"))
import evidence  # noqa: E402
import flightgif  # noqa: E402
import params as P  # noqa: E402

HALF_SPAN, DUCT_R, ARROW = P.rotor_span / 2000, 0.05, 0.27   # m; the duct ring is drawn at about a 4 in rotor's size; a full-throttle arrow
REACH = max(HALF_SPAN + DUCT_R, math.hypot(HALF_SPAN, ARROW))
STYLES = {"ring": dict(color="#1f5fbf", lw=1.4), "thrust": dict(color="#d33", lw=1.6), "tube": dict(color="k", lw=2),
          "nose": dict(color="#2a2", lw=2)}
RING = np.linspace(0, 2 * math.pi, 25)


def read(path):
    """A log as {column: values}, with what its .json says: kind ("hold" or "burst"), title, tilt_max_deg and, for a burst, limits."""
    path = Path(path)
    rows = list(csv.reader(path.read_text().splitlines()))
    head, rows = rows[0], rows[1:]
    f = {c: [r[k] for r in rows] if c == "phase" else np.array([float(r[k]) for r in rows]) for k, c in enumerate(head)}
    about = path.with_suffix(".json")
    about = json.loads(about.read_text()) if about.exists() else {}
    f["kind"] = about.get("kind", "hold" if "to_north" in head else "burst")
    f["title"] = about.get("title", path.name)
    f["tilt_max_deg"] = about.get("tilt_max_deg") or P.servo_travel
    f["limits"] = about.get("limits", {})
    return f


def shapes(f, i, grow):
    """The craft's lines at row i, in NED: tie tube, nose, two duct rings and two thrust arrows."""
    p = np.array([f["north"][i], f["east"][i], f["down"][i]])
    M = flightgif.dcm(f["roll_deg"][i], f["pitch_deg"][i], f["yaw_deg"][i])
    out = [("tube", np.array([[0, HALF_SPAN, 0], [0, -HALF_SPAN, 0]])), ("nose", np.array([[0, 0, 0], [0.06, 0, 0]]))]
    for side, servo, thr in ((1, "servo_r_deg", "throttle_r"), (-1, "servo_l_deg", "throttle_l")):
        a, c = math.radians(f[servo][i]), np.array([0, side * HALF_SPAN, 0])
        up = np.array([-math.sin(a), 0, -math.cos(a)])          # thrust direction, body (model.py)
        u = np.array([math.cos(a), 0, -math.sin(a)])
        out += [("ring", c + DUCT_R * (np.outer(np.cos(RING), u) + np.outer(np.sin(RING), [0, 1, 0]))),
                ("thrust", np.array([c, c + up * ARROW * f[thr][i]]))]
    return [(k, p + (grow * (M @ pts.T)).T) for k, pts in out]


def strips(f, noticed):
    """The strips below the flight: servo angle and throttle; for a burst, sink rate."""
    t, most = f["t_s"], f["tilt_max_deg"]

    def tilt(a):
        a.plot(t, f["servo_r_deg"], color="#1f5fbf", lw=0.8, label="tilt R")
        a.plot(t, f["servo_l_deg"], color="#7aa7e8", lw=0.8, label="tilt L")
        for s in (1, -1):
            a.axhline(s * most, color="#1f5fbf", ls=":", lw=0.8)
        a.set_ylim(-1.1 * most, 1.1 * most)
        a.set_ylabel("tilt (°)", fontsize=7)
        a.legend(loc="upper left", fontsize=6, ncol=2)
        b = a.twinx()
        b.plot(t, 100 * f["throttle_r"], color="#d33", lw=0.8, label="throttle R")
        b.plot(t, 100 * f["throttle_l"], color="#f99", lw=0.8, label="throttle L")
        b.set_ylim(0, 105)
        b.set_ylabel("throttle (%)", fontsize=7)
        b.legend(loc="upper right", fontsize=6, ncol=2)

    def sink(a):
        a.plot(t, f["v_down"], color="k", lw=0.9, label="sink (m/s)")
        if "touchdown_m_s" in f["limits"]:
            most = f["limits"]["touchdown_m_s"]
            a.axhline(most, color="#d33", ls=":", lw=0.9, label=f"touchdown limit {most} m/s")
        a.axvline(0, color="#888", lw=0.8)
        if noticed is not None:
            a.axvline(noticed, color="#2a2", lw=0.8)
        a.set_ylabel("sink (m/s)", fontsize=7)
        a.legend(loc="upper left", fontsize=6, ncol=2)

    return [(0.96, tilt)] + ([(0.74, sink)] if f["kind"] == "burst" else [])


def draw(f, out):
    """Write the GIF of the log `f` to `out`. Returns what it shows."""
    t, burst = f["t_s"], f["kind"] == "burst"
    noticed = next((t[i] for i, ph in enumerate(f["phase"]) if ph == "land"), None) if burst else None
    ned = np.c_[f["north"], f["east"], f["down"]]

    def status(i):
        when = (" — burst" if burst and t[i] >= 0 else "") + (" — noticed, landing" if noticed is not None and t[i] >= noticed else "")
        return (f"{f['phase'][i]}{when}   roll {f['roll_deg'][i]:+.1f}°  pitch {f['pitch_deg'][i]:+.1f}°  yaw {f['yaw_deg'][i]:+.0f}°  "
                f"tilt R {f['servo_r_deg'][i]:+.0f}° L {f['servo_l_deg'][i]:+.0f}°")

    shown = flightgif.animate(out, f["title"], t, ned, lambda i, grow: shapes(f, i, grow), span=2 * HALF_SPAN, reach=REACH,
                              styles=STYLES, strips=strips(f, noticed), status=status, note="red: thrust; green: nose",
                              target=None if burst else np.c_[f["to_north"], f["to_east"], f["to_down"]],
                              floor=float(-ned[:, 2].max()) if burst else 0.0,           # a burst ends on the floor, its lowest point
                              time_label="time (s)" + (", from the burst" if burst else ""))
    return {**shown, "tilt_most_deg": float(np.abs(np.r_[f["servo_r_deg"], f["servo_l_deg"]]).max())}


def main():
    if sys.argv[1:2] != ["figures"] or len(sys.argv) < 4:     # "figures": the plan's word for a step that only draws
        sys.exit(__doc__)
    out = Path(sys.argv[2])
    logs = [p for a in sys.argv[3:] for p in (sorted(Path(a).glob("*.csv")) if Path(a).is_dir() else [Path(a)])]
    if not logs:
        sys.exit(f"no logs in {' '.join(sys.argv[3:])}")
    for log in logs:
        gif = out / f"{log.stem}.gif"
        shown = draw(read(log), gif)
        about = log.with_suffix(".json")
        evidence.write(f"{gif}.json", "sim/bicopter/animate.py", [log, *([about] if about.exists() else [])], log=log.name, **shown)
        print(gif, shown)


if __name__ == "__main__":
    main()
