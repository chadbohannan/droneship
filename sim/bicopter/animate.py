#!/usr/bin/env python3
"""Animated GIFs of the craft's flights, for a reviewer: what the controller does, through the whole flight.

    ./animate.py figures RESULTS/anim                          # the default flights, as a plan step (faults and ranges leave it out)
    ./animate.py --out RESULTS/fig [--hold CASE WIND]... [--burst GRAMS MOMENT HEIGHT]...
    ./animate.py --csv LOG.csv --max-deg 40 --out RESULTS/fig     # a log balloon_control.py wrote

Each flight is flown here as balloon_flights.py flies it (the same functions and options), so it shows the craft as designed now. With no
flight named, it draws the plan's default: a 125 g hold in a draught from the east, and a burst at 10 m with 125 g while flying ahead.

Every frame keeps the axes of the whole flight. The craft is drawn enlarged, posed by its attitude and by each duct's tilt, with thrust
arrows scaled by throttle; a grey path, an orange trail, ghost poses at even times, and strips of tilt and throttle (and, for a burst, the
sink rate against its touchdown limit) with a time cursor. An animation illustrates a flight; the criteria remain the numbers.

Conventions (model.py): world NED, body FRD. The logs keep the controller's tilt command, -1 to 1; the servo turns to command x max_deg x
sign at no more than rate_deg_s, which is copied here. The balloon is not drawn: no log has it.
"""
import argparse
import csv
import json
import math
import re
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.animation import FuncAnimation, PillowWriter  # noqa: E402

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.append(str(REPO / "report"))
sys.path.append(str(REPO / "CAD/bicopter"))
import evidence  # noqa: E402
import params as P  # noqa: E402

FPS, MOST_FRAMES = 12, 180
HALF_SPAN, DUCT_R = P.rotor_span / 2000, 0.05      # m; the duct ring is drawn at about a 4 in rotor's size
GHOSTS = 12                                        # ghost poses along a flight
STYLE = {"ring": dict(color="#1f5fbf", lw=1.4), "thrust": dict(color="#d33", lw=1.6), "tube": dict(color="k", lw=2),
         "nose": dict(color="#2a2", lw=2)}


def servo(cmd, t, tilt):
    """The servo's angle (rad) from its commands, as model.py turns it."""
    out, a, most, step = np.zeros(len(cmd)), 0.0, math.radians(tilt["max_deg"]), math.radians(tilt["rate_deg_s"])
    for i, c in enumerate(cmd):
        dt = t[i] - t[i - 1] if i else 0.0
        want = min(max(c, -1.0), 1.0) * most * tilt["sign"]
        a += min(max(want - a, -step * dt), step * dt)
        out[i] = a
    return out


def log(rows, kind, tilt):
    """A flight's rows as arrays. kind "hold": balloon_control.fly's rows; "burst": balloon_loss.fly's."""
    cols = {"hold": "t phase to_n to_e to_d n e d roll pitch yaw thr_r thr_l cmd_r cmd_l",
            "burst": "t phase n e d v_n v_e v_d roll pitch yaw thr_r thr_l cmd_r cmd_l"}[kind].split()
    f = {c: np.array([float(r[i]) for r in rows]) for i, c in enumerate(cols) if c != "phase"}
    f["phase"] = [str(r[1]) for r in rows]
    f["tilt_r"], f["tilt_l"] = servo(f["cmd_r"], f["t"], tilt), servo(f["cmd_l"], f["t"], tilt)
    f["kind"], f["max_deg"] = kind, tilt["max_deg"]
    return f


def dcm(roll, pitch, yaw):
    """Body (FRD) to world (NED), Z-Y-X Euler angles in degrees."""
    r, p, y = np.radians([roll, pitch, yaw])
    cr, sr, cp, sp, cy, sy = np.cos(r), np.sin(r), np.cos(p), np.sin(p), np.cos(y), np.sin(y)
    return np.array([[cy * cp, cy * sp * sr - sy * cr, cy * sp * cr + sy * sr],
                     [sy * cp, sy * sp * sr + cy * cr, sy * sp * cr - cy * sr],
                     [-sp, cp * sr, cp * cr]])


def show(ned):
    """NED to the plot's east, north, up."""
    ned = np.atleast_2d(ned)
    return ned[:, 1], ned[:, 0], -ned[:, 2]


def craft(f, i, grow):
    """The craft's lines at row i, in NED: tie tube, nose, two duct rings and two thrust arrows."""
    p = np.array([f["n"][i], f["e"][i], f["d"][i]])
    M = dcm(f["roll"][i], f["pitch"][i], f["yaw"][i])
    out = [("tube", np.array([[0, HALF_SPAN, 0], [0, -HALF_SPAN, 0]])), ("nose", np.array([[0, 0, 0], [0.06, 0, 0]]))]
    q = np.linspace(0, 2 * math.pi, 25)
    for side, tilt, thr in ((1, f["tilt_r"][i], f["thr_r"][i]), (-1, f["tilt_l"][i], f["thr_l"][i])):
        c = np.array([0, side * HALF_SPAN, 0])
        up = np.array([-math.sin(tilt), 0, -math.cos(tilt)])          # thrust direction, body (model.py)
        u = np.array([math.cos(tilt), 0, -math.sin(tilt)])
        out += [("ring", c + DUCT_R * (np.outer(np.cos(q), u) + np.outer(np.sin(q), [0, 1, 0]))),
                ("thrust", np.array([c, c + up * 0.27 * thr]))]
    return [(k, p + (grow * (M @ pts.T)).T) for k, pts in out]


def animate(f, out, title):
    """Write the GIF `out`. Returns what it shows, for the evidence file."""
    t = f["t"]
    E, N, U = show(np.c_[f["n"], f["e"], f["d"]])
    box = max(np.ptp(E), np.ptp(N), np.ptp(U), 1.0)
    grow = max(1, round(0.25 * box / (2 * HALF_SPAN)))
    pad = grow * (HALF_SPAN + DUCT_R) + 0.2
    lim = [(a.min() - pad, a.max() + pad) for a in (E, N, U)]
    span = max(hi - lo for lo, hi in lim)
    lim = [((lo + hi - span) / 2, (lo + hi + span) / 2) for lo, hi in lim]   # one scale on every axis
    floor = U.min() if f["kind"] == "burst" else 0.0                         # a burst ends on the floor
    lim[2] = (floor - 0.1, floor - 0.1 + span)
    frames = int(min(MOST_FRAMES, max(2, round((t[-1] - t[0]) * FPS))))
    pick = np.searchsorted(t, np.linspace(t[0], t[-1], frames)).clip(0, len(t) - 1)
    ghosts = np.searchsorted(t, np.linspace(t[0], t[-1], GHOSTS + 1)[1:-1])
    speed = (t[-1] - t[0]) / (frames / FPS)
    burst = f["kind"] == "burst"
    noticed = next((t[i] for i, ph in enumerate(f["phase"]) if ph == "land"), None) if burst else None

    fig = plt.figure(figsize=(7.2, 7.4), dpi=80)
    ax = fig.add_axes([0.0, 0.34, 1.0, 0.58], projection="3d")
    st = fig.add_axes([0.10, 0.19, 0.80, 0.13])
    st2 = st.twinx()
    sv = fig.add_axes([0.10, 0.05, 0.80, 0.10]) if burst else None
    import balloon_loss as loss
    lims = loss.LIMITS if burst else {}

    def draw(k):
        i = pick[k]
        ax.cla()
        ax.set_xlim(*lim[0]); ax.set_ylim(*lim[1]); ax.set_zlim(*lim[2])
        ax.set_box_aspect((1, 1, 1)); ax.view_init(elev=20, azim=-60)
        ax.set_xlabel("east (m)", fontsize=7); ax.set_ylabel("north (m)", fontsize=7); ax.set_zlabel("up (m)", fontsize=7)
        ax.tick_params(labelsize=6)
        if not burst:
            ax.plot(*show([f["to_n"][i], f["to_e"][i], f["to_d"][i]]), "x", color="#2a2", ms=9)
        ax.plot(E[:i + 1], N[:i + 1], U[:i + 1], color="#888", lw=0.8, alpha=0.6)
        recent = t[:i + 1] >= t[i] - max(2.0, (t[-1] - t[0]) / 20)
        ax.plot(E[:i + 1][recent], N[:i + 1][recent], U[:i + 1][recent], color="#f80", lw=1.8)
        ax.plot(E[:i + 1], N[:i + 1], np.full(i + 1, lim[2][0]), color="#ccc", lw=0.6)
        for g in ghosts[ghosts <= i]:
            for kind, pts in craft(f, g, grow):
                ax.plot(*show(pts), **{**STYLE[kind], "alpha": 0.2, "lw": 1})
        for kind, pts in craft(f, i, grow):
            ax.plot(*show(pts), **STYLE[kind])
        when = (" — burst" if burst and t[i] >= 0 else "") + (" — noticed, landing" if noticed is not None and t[i] >= noticed else "")
        fig.suptitle(f"{title}\nt = {t[i]:6.2f} s  {f['phase'][i]}{when}   roll {f['roll'][i]:+.1f}°  pitch {f['pitch'][i]:+.1f}°  "
                     f"yaw {f['yaw'][i]:+.0f}°  tilt R {math.degrees(f['tilt_r'][i]):+.0f}° L {math.degrees(f['tilt_l'][i]):+.0f}°\n"
                     f"craft drawn ×{grow}; red: thrust; green: nose{'; ×: target' if not burst else ''}; {speed:.1f}× real time",
                     fontsize=8, y=0.995)
        for a in (st, st2):
            a.cla()
        st.plot(t, np.degrees(f["tilt_r"]), color="#1f5fbf", lw=0.8, label="tilt R")
        st.plot(t, np.degrees(f["tilt_l"]), color="#7aa7e8", lw=0.8, label="tilt L")
        for s in (1, -1):
            st.axhline(s * f["max_deg"], color="#1f5fbf", ls=":", lw=0.8)
        st2.plot(t, 100 * f["thr_r"], color="#d33", lw=0.8, label="throttle R")
        st2.plot(t, 100 * f["thr_l"], color="#f99", lw=0.8, label="throttle L")
        st2.set_ylim(0, 105)
        st.set_ylim(-1.1 * f["max_deg"], 1.1 * f["max_deg"])
        st.set_ylabel("tilt (°)", fontsize=7); st2.set_ylabel("throttle (%)", fontsize=7)
        st.legend(loc="upper left", fontsize=6, ncol=2); st2.legend(loc="upper right", fontsize=6, ncol=2)
        panels = [st, st2]
        if sv is not None:
            sv.cla()
            sv.plot(t, f["v_d"], color="k", lw=0.9, label="sink (m/s)")
            sv.axhline(lims["touchdown_m_s"], color="#d33", ls=":", lw=0.9, label=f"touchdown limit {lims['touchdown_m_s']} m/s")
            sv.axvline(0, color="#888", lw=0.8)
            if noticed is not None:
                sv.axvline(noticed, color="#2a2", lw=0.8)
            sv.set_ylabel("sink (m/s)", fontsize=7)
            sv.legend(loc="upper left", fontsize=6, ncol=2)
            panels.append(sv)
        for a in panels:
            a.axvline(t[i], color="k", lw=1)
            a.set_xlim(t[0], t[-1])
            a.tick_params(labelsize=6)
        (sv or st).set_xlabel("time (s)" + (", from the burst" if burst else ""), fontsize=7)

    out.parent.mkdir(parents=True, exist_ok=True)
    FuncAnimation(fig, draw, frames).save(out, writer=PillowWriter(fps=FPS))
    plt.close(fig)
    return {"frames": frames, "seconds": float(t[-1] - t[0]), "speed": speed, "drawn_larger": grow,
            "tilt_most_deg": float(np.degrees(np.abs(np.r_[f["tilt_r"], f["tilt_l"]])).max())}


def slug(*parts):
    return re.sub(r"[^a-z0-9]+", "-", "-".join(str(p) for p in parts).lower()).strip("-")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True, help="folder for the GIFs")
    ap.add_argument("--hold", nargs=2, action="append", metavar=("CASE", "WIND"), help="a hold of balloon_flights.HOLDS in one of its WINDS")
    ap.add_argument("--burst", nargs=3, action="append", metavar=("GRAMS", "MOMENT", "HEIGHT"), help="a burst landing as balloon_flights flies it")
    ap.add_argument("--csv", help="a log written by balloon_control.py instead")
    ap.add_argument("--max-deg", type=float, help="with --csv: the servo's limit it flew with")
    if sys.argv[1:2] == ["figures"]:              # the plan's convention for a step that only draws
        sys.argv[1:3] = ["--out", sys.argv[2]]
    a = ap.parse_args()
    out = Path(a.out)
    if a.csv:
        rows = list(csv.reader(open(a.csv)))[1:]
        tilt = {"max_deg": a.max_deg or 40.0, "rate_deg_s": P.servo_rate if hasattr(P, "servo_rate") else 435.0, "sign": 1}
        gif = out / f"{Path(a.csv).stem}.gif"
        shown = animate(log(rows, "hold", tilt), gif, f"{Path(a.csv).name}")
        evidence.write(f"{gif}.json", "sim/bicopter/animate.py --csv", [a.csv], **shown)
        return
    import balloon_flights as BF
    import balloon_control as hold
    import balloon_loss as loss
    import craft as C
    config = HERE / "bicopter.json"
    craft_file = (HERE / json.loads(config.read_text())["craft"]).resolve()
    made_from = json.loads(craft_file.read_text())["made_from"]
    if made_from != C.made_from():
        sys.exit(f"{craft_file.relative_to(REPO)} is not the craft as designed now; run CAD/bicopter/craft.py")
    inputs = [craft_file, config, *(REPO / k for k in made_from)]
    holds = a.hold or ([] if a.burst else [["125 g", "from east"]])
    bursts = a.burst or ([] if a.hold else [["125", "ahead", "10.0"]])
    for case, wind in holds:
        if case not in BF.HOLDS or wind not in BF.WINDS:
            ap.error(f"--hold: CASE is one of {list(BF.HOLDS)}, WIND one of {list(BF.WINDS)}")
        job = (BF.HOLDS[case], BF.WINDS[wind], P.servo_travel, hold.SENSORS[BF.SENSORS], 1, {}, None)
        real = hold.params(**BF.HOLDS[case], wind=BF.WINDS[wind], tilt_deg=P.servo_travel)[0]
        rows, _ = hold.flight(job)
        gif = out / f"hold-{slug(case, wind)}.gif"
        shown = animate(log(rows, "hold", real["tilt"]), gif, f"Holding under the balloon: {case}, draught {wind} at {BF.DRAUGHT} m/s")
        evidence.write(f"{gif}.json", "sim/bicopter/animate.py (physics model)", inputs, flight=f"hold {case}, {wind}", **shown)
        print(gif, shown)
    for grams, moment, height in bursts:
        grams, height = int(grams), float(height)
        if moment not in loss.MOMENTS or height not in BF.HEIGHTS:
            ap.error(f"--burst: MOMENT is one of {list(loss.MOMENTS)}, HEIGHT one of {list(BF.HEIGHTS)}")
        o = {"wind": BF.WINDS["from east"], "tilt": min(BF.HEIGHTS[height], P.servo_travel), "sensors": BF.SENSORS, "react": None,
             "off": (0, 0), "gains": {}}
        rows, d = loss.flight(((8, grams), moment, height, True, 1, o))
        real = loss.params(payload_g=grams, thrust=1, wind=o["wind"], tilt_deg=o["tilt"])[0]
        gif = out / f"burst-{slug(grams, 'g', moment, height, 'm')}.gif"
        title = f"Balloon burst at {height:g} m, {grams} g aboard, {moment}: touchdown {d['touchdown_m_s']:.2f} m/s"
        shown = animate(log(rows, "burst", real["tilt"]), gif, title)
        evidence.write(f"{gif}.json", "sim/bicopter/animate.py (physics model)", inputs, flight=f"burst {grams} g, {moment}, {height} m",
                       touchdown_m_s=d["touchdown_m_s"], failed=d["failed"], **shown)
        print(gif, shown)


if __name__ == "__main__":
    main()
