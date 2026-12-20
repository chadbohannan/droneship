#!/usr/bin/env python3
"""Strength and stiffness of the enclosure, with the bulkhead it holds (R11), by FEM.

  strength.py OUT [--size MM] [--figures DIR]

boom/strength.py held the bulkhead at its four enclosure screws, as if the enclosure were rigid. Here the enclosure is in the model:
the right bulkhead (with half the tie tube and the joint's plate, as there) and the right half of the enclosure, joined where the
bosses bear on the bulkhead, cut at the craft's middle plane. The same cases as boom/strength.py: full thrust with the gyroscopic
moment, level, at the servo's travel, in yaw, and the worst landing on the wire feet, alone and sliding four ways.

Inertia: when both sides are loaded alike, the craft's masses take the applied force where they sit (`SITES`): the pod and the joint
at the joint's bolts, the Pi at its standoffs, the wiring, receiver and enclosure on the floor, and the battery with its floor, webs
and sensor on the bulkhead's bottom rail. Each takes the share of the force in x and z that its mass gives; across y the halves
balance at the middle plane. The bulkheads, tube and bolts (about 50 g) are left out, so the others take a little more. Opposed
loads, one side up and the other down, are balanced at the middle plane in force, and by the masses' inertia in roll and yaw; when
loaded alike, the masses also take the pitching moment. The pod's mass counts at its own centre but loads the joint's bolts.
Held: at the middle plane, in y when both sides are loaded alike and in x and z when opposed; at the tops of the Pi's standoffs on
this side, every way, which takes what the masses' sites leave over (the moments); and, as in boom/7, in y along the bottom rail,
where the battery floor ties the rails across.

The enclosure prints floor down (layers square to z), the bulkhead flat (layers square to y): each region's pull across its layers
is taken in its own direction. The lean is the turn of the joint's bolts as a rigid group, now with the enclosure's give in it.
Not checked: the screws and inserts themselves, the Pi's own stiffness, vibration, creep, and a crash.
"""
import argparse
import math
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "boom"), str(HERE), str(HERE.parent)]  # boom first: its strength.py, not this one
sys.path.append(str(HERE.parents[2] / "report"))
import evidence  # noqa: E402
import fea  # noqa: E402
import fem  # noqa: E402
import params as P  # noqa: E402
import strength as S  # noqa: E402  (boom/strength.py)
import tray as TR  # noqa: E402
from cadcheck import box, cmd, rod  # noqa: E402

H, B, K = S.H, S.B, S.K
IN = H.IN


def sites():
    """[(mass g, where its centre is, the selectors its load goes in at)] of the masses that take the load, for one side. The pod's
    mass is at its own centre, far outboard, but its load goes in at the joint's bolts."""
    S_ = P.STANDINS
    pod = P.DUCT_MASS + sum(S_["tilt-pod"][b][0] for b in ("motor_prop", "beam", "esc", "axle") if b in P.STANDINS["tilt-pod"])
    joint = sum(m for m, _, _ in S_["tilt-joint"].values())
    if K.SHAFT:   # airframe/9: the pod's load goes into the bulkhead's boss through the bushing's bore
        j = [0.0, sum(K.BOSS) / 2, 0.0]
        r = K.SEAT_R
        bolts = [{"axis": "y", "cylinder": [0.0, 0.0, r + 0.05], "r_min": r - 0.05, "along": list(K.BOSS)}]
    else:
        j = S_["tilt-joint"]["joint_block"][1]
        bolts = [S.hole(x, z, B["bolt_hole_r"], (IN, S.TOP)) for x, z in K.BOLTS]
    outer = (np.array([0.0, P.rotor_span / 2, P.duct_z / 2]) * pod + np.array(j) * joint) / (pod + joint)
    standoffs = [{"cylinder": [x, y, P.TRAY["standoff_r"] + 0.05], "z": [TR.PI_BOTTOM - 0.01, TR.PI_BOTTOM + 0.01]} for x, y in TR.holes() if y > 0]
    pi = S_["tray"]["pi_navio"]
    contents = (S_["tray"]["power_wiring"][0] + S_["tray"]["receiver"][0]) / 2 + TR.enclosure_mass() / 2
    floor = [{"axis": "x", "cylinder": [18.0, TR.F1 - TR.T["floor_t"] / 2, 1.0], "along": [TR.X0 + 2, TR.X1 - 2]}]
    bay = sum(m for m, _, _ in S_["battery-rail"].values()) / 2
    rail = [{"axis": "x", "cylinder": [IN, B["rail_z"][2], 1.6], "along": [-B["side_x"], B["side_x"]]}]
    return [(pod + joint, outer, bolts), (pi[0] / 2, np.array([pi[1][0], pi[2][1] / 4, pi[1][2]]), standoffs),
            (contents, np.array([0.0, 18.0, TR.F1]), floor), (bay, np.array([0.0, 10.0, -80.0]), rail)]


def point(sel):
    """The middle of a selector's region."""
    x, y, _ = sel["cylinder"]
    k = "xyz".index(sel.get("axis", "z"))
    lo, hi = sel.get("along", sel.get("z"))
    p = [x, y]
    p.insert(k, (lo + hi) / 2)
    return np.array(p, float)


def relief(loads, alike):
    """The masses' inertia that balances `loads` (inertia relief), spread over their sites. Loaded `alike` on both sides: the
    craft's acceleration in x and z and its pitch. Opposed: its roll and yaw, as the middle plane takes the forces."""
    F = np.sum([l["force_N"] for l in loads], 0)
    M = np.sum([np.cross(np.mean([point(n) for n in l["nodes"]], 0), l["force_N"]) for l in loads], 0)
    at = sites()
    unit = [np.array(v) for v in ((1, 0, 0), (0, 0, 1), (0, 1, 0))] if alike else [np.array(v) for v in ((1, 0, 0), (0, 0, 1))]

    def forces(q):
        """Inertia forces per site for unit motion q: an acceleration (alike: x, z) or a turn about an axis."""
        out = []
        for m, r, _ in at:
            if alike and q is not unit[2]:
                out.append(-m * q)
            else:
                out.append(-m * np.cross(q, r))
        return out
    cols = []
    put = [np.mean([point(n) for n in sel], 0) for _, _, sel in at]   # where each site's load goes in, for its moment in the model
    rows = (lambda f: [sum(g[0] for g in f), sum(g[2] for g in f), sum(np.cross(p, g)[1] for p, g in zip(put, f))]) if alike else \
           (lambda f: [sum(np.cross(p, g)[0] for p, g in zip(put, f)), sum(np.cross(p, g)[2] for p, g in zip(put, f))])
    for q in unit:
        cols.append(rows(forces(q)))
    want = -np.array([F[0], F[2], M[1]] if alike else [M[0], M[2]])
    k = np.linalg.solve(np.array(cols).T, want)
    total = sum(kk * np.array(forces(q)) for kk, q in zip(k, unit))
    return [{"nodes": sel, "force_N": list(map(float, f))} for (_, _, sel), f in zip(at, total)]


def half():
    """The right half of the enclosure, its bosses reaching 0.05 mm into the bulkhead so that the two join there."""
    c = TR.enclosure("tray")
    c += [box((TR.X0 - 5, TR.X1 + 5), (-60, 0), (-80, 0), operation="cut", targets=["tray"])]
    c += [rod(P.TRAY["boss_r"], (IN - 0.5, IN + 0.05), x, z, operation="join", targets=["tray"]) for x, z in B["tray_holes"]]
    return c + [rod(P.TRAY["insert_r"], (IN - P.TRAY["insert_l"], IN + 0.1), x, z, operation="cut", targets=["tray"]) for x, z in B["tray_holes"]]


def model():
    body = H.bulkhead() + [rod(P.boom_od / 2 + B["tube_gap"], (0, H.OUT), 0, H.TUBE_Z, operation="join", targets=["bulkhead_r"]),
                           rod(P.boom_od / 2 - 1, (-1, H.OUT + 1), 0, H.TUBE_Z, operation="cut", targets=["bulkhead_r"])]
    if not K.SHAFT:   # the shaft drive has no block: its boss is the bulkhead's own
        body += S.joint_plate() + [cmd("solid.combine", target="bulkhead_r", tools=["joint_plate"], operation="join")]
    return body + half() + [cmd("solid.combine", target="bulkhead_r", tools=["tray"], operation="join")]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("out")
    ap.add_argument("--size", type=float, default=1.5)
    ap.add_argument("--figures")
    a = ap.parse_args()
    plane = {"axis": "y", "cylinder": [0, -40, 200], "along": [-0.01, 0.01]}
    ways = {"both": [{**plane, "dof": [2]}], "opposed": [{**plane, "dof": [1, 3]}]}
    standoffs = [{"cylinder": [x, y, P.TRAY["standoff_r"] + 0.05], "z": [TR.PI_BOTTOM - 0.01, TR.PI_BOTTOM + 0.01]} for x, y in TR.holes() if y > 0]
    floor = [{"axis": "x", "cylinder": [IN, B["rail_z"][2], 1.6], "along": [-B["side_x"], B["side_x"]], "dof": [2]}] if B["floor_tie"] else []
    held_by = standoffs + floor
    cases = {k: v + relief(v, True) for k, v in S.foot_cases().items()}
    held = {k: held_by + ways["both"] for k in cases}
    for along, axis in (("up", (0, 0, 1)), ("ahead", (1, 0, 0))):
        for way, at in ways.items():
            bolts = S.through_bolts(axis)
            cases[f"{along}_{way}"], held[f"{along}_{way}"] = bolts + relief(bolts, way == "both"), held_by + at
    glass = ({"axis": "y", "cylinder": [0, H.TUBE_Z, P.boom_od / 2]}, P.TUBE_E_MPa, 0.3)
    base = fea.solve(model(), cases, a.size, held, glass)
    t = P.servo_travel
    c, n = math.cos(math.radians(t)), math.sin(math.radians(t))
    mix = {"landing": {"land": 1}, **{f"landing, sliding {w}": {"land": 1, k: sg} for w, k, sg in
                                      (("forward", "slide_x", -1), ("aft", "slide_x", 1), ("outward", "slide_y", -1), ("inward", "slide_y", 1))},
           "level, both": {"up_both": 1}, "level, one idle": {"up_both": 0.5, "up_opposed": 0.5},
           "forward": {"up_both": c, "ahead_both": n}, "aft": {"up_both": c, "ahead_both": -n},
           "yaw, this side forward": {"up_both": c, "ahead_opposed": n}, "yaw, this side aft": {"up_both": c, "ahead_opposed": -n}}
    x = base["land"]["nodes"]
    enclosure = (x[:, 1] < IN - 0.01) & (x[:, 2] < -14.0)
    if K.SHAFT:   # no block's plate: the boss is part of the bulkhead and counts in its stress
        plate = np.zeros(len(x), bool)
    else:
        washer = np.min([np.hypot(x[:, 0] - bx, x[:, 2] - bz) for bx, bz in K.BOLTS], 0) < 4
        plate = (x[:, 1] > H.OUT - 0.01) & (np.abs(x[:, 2]) < K.J["plate_z"] + 0.1) | washer & (x[:, 1] > H.OUT - 1)
    runs, solved = {}, {}
    for name, parts in mix.items():
        one = base[next(iter(parts))]
        tensor = sum(w * base[k]["s"] for k, w in parts.items())
        r = {**one, "disp": sum(w * base[k]["disp"] for k, w in parts.items()), "s": tensor, "vm": fem.von_mises(tensor)}
        solved[name] = r
        tube = np.asarray(one["skip"], int)
        tray = fea.stress({**r, "skip": np.unique(np.r_[tube, np.nonzero(~enclosure)[0]])}, "z")
        head = fea.stress({**r, "skip": np.unique(np.r_[tube, np.nonzero(enclosure | plate)[0]])}, "y")
        runs[name] = {"tray_stress_MPa": tray["stress_MPa"], "tray_stress_at_mm": tray["stress_at_mm"],
                      "tray_layer_pull_MPa": tray["layer_pull_MPa"], "tray_layer_pull_at_mm": tray["layer_pull_at_mm"],
                      "bulkhead_stress_MPa": head["stress_MPa"], "bulkhead_layer_pull_MPa": head["layer_pull_MPa"], "lean_deg": S.lean(r)}
    flight = {k: v for k, v in runs.items() if not k.startswith("landing")}
    leans = max(r["lean_deg"] for r in flight.values())
    pod = P.DUCT_MASS + sum(P.STANDINS["tilt-pod"][b][0] for b in ("motor_prop", "beam", "esc", "axle") if b in P.STANDINS["tilt-pod"])
    inertia = pod / 1000 * ((P.rotor_span / 2 - S.MID) / 1000) ** 2
    bend = (S.T * (P.rotor_span / 2 - S.MID) + P.LOADS["gyro_Nmm"]) / 1000
    worst = max(runs, key=lambda k: runs[k]["tray_stress_MPa"])
    d = evidence.write(a.out, "CAD/bicopter/tray/strength.py",
                       tray_stress_max_MPa=max(r["tray_stress_MPa"] for r in runs.values()),
                       tray_layer_pull_max_MPa=max(r["tray_layer_pull_MPa"] for r in runs.values()),
                       bulkhead_stress_max_MPa=max(r["bulkhead_stress_MPa"] for r in runs.values()),
                       bulkhead_layer_pull_max_MPa=max(r["bulkhead_layer_pull_MPa"] for r in runs.values()),
                       lean_max_deg=leans, first_mode_Hz=math.sqrt(bend / math.radians(leans) / inertia) / (2 * math.pi),
                       worst=worst, size_mm=a.size, runs=runs)
    if a.figures:
        Path(a.figures).mkdir(parents=True, exist_ok=True)
        f = f"{a.figures}/stress.png"
        fem.figure(solved[worst], "stress", f, f"Enclosure and bulkhead, {worst}", [10, 70], cap_MPa=10)
        evidence.write(f"{f}.json", "CAD/bicopter/tray/strength.py")
    print({k: (round(v, 3) if isinstance(v, float) else v) for k, v in d.items() if k not in ("inputs", "runs")})
    for k, r in runs.items():
        print(f"  {k:24}", {q: round(v, 2) for q, v in r.items() if isinstance(v, float)})


if __name__ == "__main__":
    main()
