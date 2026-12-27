#!/usr/bin/env python3
"""First estimates for sections of the pod's arm, by hand formulas: no solver. To choose which few sections are worth simulating.

    ./arm.py OUT.json

For each section in SECTIONS (chord along the flow, thickest part, mm):
  stiffness  bending along the flow (thrust) and across it, and twisting, against the beam as built, from the section's outline
  strength   bending stress at the duct wall under full thrust, all of it on the motor (the duct's share taken as 0: the worst end)
  vibration  the arm as a cantilever with the motor and propeller at its end, against the rotor's once-a-turn rate
  drag       over the arm's length in the jet: bluff sections from a drag coefficient on the width, streamlined ones from Hoerner's
             formula for a strut with an attached flow, laminar and turbulent. It holds only if the flow stays attached, which at this
             size (Reynolds number 20,000 to 50,000) a formula cannot say: that is what the simulation is for
  mass       of the arm between the wall and the motor seat
  in swirl   what the 26 mm section feels when it is set straight, at one angle, or twisted to follow the swirl, from a published table
and the swirl's angle along the arm, from the thrust and speed: the angle at which the air meets a section that points straight up.
"""
import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np

SIM = Path(__file__).resolve().parent
sys.path[:0] = [str(SIM), str(SIM.parent / "report"), str(SIM.parent / "CAD/bicopter")]
import evidence  # noqa: E402
import params as P  # noqa: E402

NU, RHO = 1.5e-5, 1.225
WALL, ROOT, SLOW = 51.5, 13.5, 6.0          # mm: the arm's ends in the jet (the motor's radius), and the slow air at the wall
SPEED, RPM, THRUST = 26.0, 17300, 3.0       # m/s through the slice, 1/min, N on the disk: estimates (tilt-pod/9)
LIFT_DRAG = 25.0                            # of the blades, a guess
# NACA 0025 at a chord Reynolds number of 40,000: angle, lift and drag coefficients on the chord. Sheldahl and Klimas, SAND80-2114, table 6:
# computed (Eppler's PROFILE) up to the stall and measured at higher Reynolds numbers past it, so the stall's angle is a prediction
N25 = np.array([(0, 0, .0258), (2, .0821, .0263), (4, .1479, .0278), (6, .1778, .0304), (8, .1929, .0343), (10, .1915, .0396), (11, .1889, .0428),
                (12, .1813, .0850), (14, .1753, .1580), (16, .1669, .1960), (18, .1824, .2380), (20, .2183, .2820), (25, .4026, .4050), (30, .8550, .5700)])
STATOR = (0.4, 0.035)                       # lift and drag coefficients taken for a cambered section kept at its best angle: a guess
SECTIONS = {                                # kind, thickness, chord, camber (share of the chord), drag coefficient on the width if bluff
    "beam as built, by the wall": ("square", 7, 8, 0, 2.1),
    "beam as built, hump": ("square", 7, 11, 0, 2.1),
    "A fairing round the beam": ("foil", 9, 22, 0, None),
    "B slim symmetric": ("foil", 7, 26, 0, None),
    "C stator, cambered and angled": ("foil", 7, 26, 0.05, None),
    "D cut-off tail": ("cut", 7, 16, 0, None),
}


def swirl_deg(r_mm):
    """The swirl's angle to the axis behind the disk at a radius: an evenly loaded disk, blades with LIFT_DRAG."""
    dp = THRUST / (math.pi * (P.POD["prop_r"] / 1000) ** 2)
    phi = math.atan(SPEED / (2 * math.pi * RPM / 60 * r_mm / 1000))
    return math.degrees(math.atan(dp * math.tan(phi + math.atan(1 / LIFT_DRAG)) / (RHO * SPEED) / SPEED))


def in_swirl(chord, pointed, coefficients=None, table=N25):
    """N along the jet on the whole arm (negative: it adds thrust), and the share of its length that is stalled. pointed: radius in mm ->
    the angle at which the section is set, degrees. coefficients: (lift, drag) of a section at its best angle; else from table: rows of angle, lift, drag."""
    rr = np.linspace(ROOT, WALL - SLOW, 200)
    f, stalled = [], 0
    for r in rr:
        th = swirl_deg(r)
        off = th - pointed(r)
        cl, cd = coefficients or (math.copysign(np.interp(abs(off), table[:, 0], table[:, 1]), off), np.interp(abs(off), table[:, 0], table[:, 2]))
        stalled += not coefficients and abs(off) > 11
        b, w = math.radians(th), SPEED / math.cos(math.radians(th))
        f.append(0.5 * RHO * w ** 2 * chord / 1000 * (cd * math.cos(b) - cl * math.sin(b)))
    return float(np.mean(f) * (rr[-1] - rr[0]) / 1000), stalled / len(rr)


def outline(kind, t, c, camber=0.0):
    """(x along the flow, y across), mm. foil: NACA 4-digit; cut: the front 70 % of a longer one, with a blunt end."""
    if kind == "square":
        return np.array([(0, -t / 2), (c, -t / 2), (c, t / 2), (0, t / 2)], float)
    full = c / 0.7 if kind == "cut" else c
    x = (1 - np.cos(np.linspace(0, math.pi, 400))) / 2
    x = x[x <= c / full + 1e-9]
    half = 5 * t / full * (0.2969 * np.sqrt(x) - 0.1260 * x - 0.3516 * x ** 2 + 0.2843 * x ** 3 - 0.1015 * x ** 4)
    line = np.where(x < 0.4, camber / 0.16 * (0.8 * x - x ** 2), camber / 0.36 * (0.2 + 0.8 * x - x ** 2))
    return np.concatenate([np.stack([x, line - half], 1), np.stack([x, line + half], 1)[::-1]]) * full


def properties(p):
    """Area, the second moments for bending along and across the flow, and the twisting constant (St Venant's A^4 / 40 Ip; for a
    rectangle within 10 %), mm."""
    x, y = p.T
    x1, y1 = np.roll(x, -1), np.roll(y, -1)
    k = x * y1 - x1 * y
    A = k.sum() / 2
    cx, cy = ((x + x1) * k).sum() / 6 / A, ((y + y1) * k).sum() / 6 / A
    along = ((x * x + x * x1 + x1 * x1) * k).sum() / 12 - A * cx ** 2
    across = ((y * y + y * y1 + y1 * y1) * k).sum() / 12 - A * cy ** 2
    return {"area": A, "along": along, "across": across, "twist": A ** 4 / 40 / (along + across), "far": max(x.max() - cx, cx - x.min())}


def drag(kind, t, c, bluff):
    """(low, high) coefficient on the width t."""
    if bluff:
        return bluff, bluff
    re = SPEED * c / 1000 / NU
    out = []
    for cf in (1.328 / re ** 0.5, 0.455 / math.log10(re) ** 2.58):
        full = c / 0.7 if kind == "cut" else c
        cd = 2 * cf * (1 + 2 * t / full + 60 * (t / full) ** 4) * full / t       # Hoerner, Fluid-Dynamic Drag, 6: on the thickness
        if kind == "cut":                                                        # Hoerner, 3: base drag behind a fore-body
            base = 5 * t / full * (0.2969 * 0.7 ** 0.5 - 0.126 * 0.7 - 0.3516 * 0.49 + 0.2843 * 0.343 - 0.1015 * 0.2401) * 2 * full / t
            fore = cd * 0.7 / base
            cd = fore * base + 0.135 / fore ** (1 / 3) * base
        out.append(cd)
    return min(out), max(out)


def assess(name):
    kind, t, c, camber, bluff = SECTIONS[name]
    s, E, rho = properties(outline(kind, t, c, camber)), P.PRINT["E_MPa"], P.PRINT["density_g_cm3"] / 1000
    length, wet = WALL - ROOT, WALL - SLOW - ROOT
    full = P.FLIGHT["max_thrust_N"]
    lo, hi = drag(kind, t, c, bluff)
    q = 0.5 * RHO * SPEED ** 2 * t / 1000 * wet / 1000
    m = P.STANDINS["tilt-pod"]["motor_prop"][0] / 1000
    reach = WALL                                          # the motor's weight and thrust act on the rotor's axis
    hz = lambda I: math.sqrt(1000 * E * I / (length * reach ** 2 - length ** 2 * reach + length ** 3 / 3) / m) / 2 / math.pi  # noqa: E731
    return {"kind": kind, "thick_mm": t, "chord_mm": c, "camber": camber, "reynolds": round(SPEED * c / 1000 / NU), **{f"{k}_mm": v for k, v in s.items()},
            "drag_N": [q * lo, q * hi], "drag_coefficient": [lo, hi], "mass_g": s["area"] * length * rho, "stress_MPa": full * reach * s["far"] / s["along"],
            "bends_along_Hz": hz(s["along"]), "bends_across_Hz": hz(s["across"])}


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("out", type=Path)
    a = p.parse_args()
    rows = {n: assess(n) for n in SECTIONS}
    ref = rows["beam as built, hump"]
    for r in rows.values():
        r |= {f"{k}_ratio": r[f"{k}_mm"] / ref[f"{k}_mm"] for k in ("along", "across", "twist")}
    c = SECTIONS["B slim symmetric"][2]
    inner, outer = swirl_deg(ROOT), swirl_deg(WALL - SLOW)
    ways = {"straight": in_swirl(c, lambda r: 0), "tilted, one angle": in_swirl(c, lambda r: 14), "twisted with the swirl": in_swirl(c, swirl_deg),
            "stator, cambered and twisted": in_swirl(c, swirl_deg, STATOR)}
    ways = {n: {"along_N": f, "stalled_share": st} for n, (f, st) in ways.items()}
    d = evidence.write(a.out, "sim/arm.py", sections=rows, set_in_swirl=ways, swirl_ends_deg=[inner, outer], swirl_deg={str(r): swirl_deg(r) for r in (15, 20, 25, 30, 35, 40, 45, 50)}, turn_Hz=RPM / 60)
    for n, r in rows.items():
        print(f"{n:32s} drag {r['drag_N'][0]:.3f}-{r['drag_N'][1]:.3f} N  mass {r['mass_g']:.1f} g  stiffness along {r['along_ratio']:.2f} across {r['across_ratio']:.2f} "
              f"twist {r['twist_ratio']:.2f}  stress {r['stress_MPa']:.1f} MPa  {r['bends_along_Hz']:.0f} / {r['bends_across_Hz']:.0f} Hz  Re {r['reynolds']}")
    for n, w in ways.items():
        print(f"26 mm section, {n:30s} {w['along_N']:+.3f} N along the jet, {100 * w['stalled_share']:.0f} % of its length stalled")
    print("swirl, degrees:", {k: round(v, 1) for k, v in d["swirl_deg"].items()}, f"one turn {d['turn_Hz']:.0f} Hz")


if __name__ == "__main__":
    main()
