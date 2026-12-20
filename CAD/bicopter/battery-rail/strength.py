#!/usr/bin/env python3
"""Strength and stiffness of the frame with its battery bay: the bulkhead, the enclosure, the floor and the fore web, by FEM.

  strength.py OUT [--size MM] [--figures DIR]

tray/strength.py's model (the right bulkhead with half the tube and the joint's plate, and the right half of the enclosure) with the
right half of the floor and of the fore web added, welded to the bulkhead where they bear on it. boom/7 and tray/6 held the bottom
rail in y, as if the floor were a rigid tie fixed in space; here the floor itself ties the rails, and nothing else holds them.

Cases, as in tray/strength.py, with one more: landing while sliding sideways. Sliding outward or inward pushes the two sides' feet
apart or together, which the floor's tie answers (both halves alike, mirror-symmetric). Sliding sideways pushes both sides' feet
the same way: that is antisymmetric, and only the floor's diaphragm and the web keep the bay from swaying (held at the middle plane
in x and z, as for opposed thrust).

Inertia relief as in tray/strength.py: the battery, its sensor and the bay's own mass take their share on the cross beams. When the
loads are antisymmetric, the masses take the sideways force and the roll and yaw. Held otherwise only at the middle plane and at three
single points on it, the least that stops the craft moving freely (with the loads balanced, they take next to nothing).

Each print's pull across its layers is taken in its own direction: the enclosure and floor print flat (layers square to z), the web
on its face (square to x), the bulkhead flat (square to y). The welds, where the floor's lips and the web's edges bear on the
bulkhead, are judged by the traction across that face against the layers' limit, an estimate for a solvent weld.
Not checked: the weld's own strength by test, the battery's strap, the sensor's mount, vibration, creep and a crash.
"""
import argparse
import importlib.util
import math
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("tray_strength", HERE.parent / "tray/strength.py")
TS = importlib.util.module_from_spec(spec)
spec.loader.exec_module(TS)
sys.path[:0] = [str(HERE)]
import bay as BY  # noqa: E402
import evidence  # noqa: E402
import fea  # noqa: E402
import fem  # noqa: E402
import params as P  # noqa: E402
from cadcheck import box, cmd  # noqa: E402

S, H, B, K = TS.S, TS.H, TS.B, TS.K
IN, A = TS.IN, P.BAY


def halves():
    """The right halves of the floor and the web, reaching 0.05 mm into the bulkhead where they are welded to it."""
    c = BY.floor() + BY.web()
    lt, lh = A["lip"]
    c += [box((-A["lip_x"], A["lip_x"]), (IN - 0.5, IN + 0.05), (BY.BOTTOM + A["lip_lift"], BY.BOTTOM + A["lip_lift"] + lh), operation="join", targets=["floor"]),
          box((A["web_x"] - A["web_t"] / 2, A["web_x"] + A["web_t"] / 2), (IN - 0.5, IN + 0.05), (BY.TOP - A["beam"][1], A["web_top"]), operation="join", targets=["web_f"])]
    for b in ("floor", "web_f"):
        c += [box((-60, 60), (-60, 0), (-120, 0), operation="cut", targets=[b])]
    return c + [cmd("solid.combine", target="floor", tools=["web_f"], operation="join")]


def model():
    return TS.model() + halves() + [cmd("solid.combine", target="bulkhead_r", tools=["floor"], operation="join")]


def sites():
    """As tray/strength.py, but the bay's mass (battery, sensor, floor and web) sits on the cross beams under the battery."""
    out = TS.sites()[:3]
    bay = sum(m for b, (m, _, _) in P.STANDINS["battery-rail"].items() if b in ("battery", "position_sensor")) / 2 + BY.mass() / 2
    beams = [{"axis": "y", "cylinder": [x, BY.TOP - 0.5, 1.0], "along": [0.0, BY.BATT[2][1] / 2]} for x in A["beam_x"]]
    return out + [(bay, np.array([0.0, BY.BATT[2][1] / 4, BY.BATT[1][2]]), beams)]


def relief(loads, alike):
    """Inertia that balances `loads`. Alike: acceleration in x and z, and pitch. Antisymmetric: acceleration in y, roll and yaw."""
    F = np.sum([l["force_N"] for l in loads], 0)
    M = np.sum([np.cross(np.mean([TS.point(n) for n in l["nodes"]], 0), l["force_N"]) for l in loads], 0)
    at = sites()
    put = [np.mean([TS.point(n) for n in sel], 0) for _, _, sel in at]
    moves = [("a", (1, 0, 0)), ("a", (0, 0, 1)), ("w", (0, 1, 0))] if alike else [("a", (0, 1, 0)), ("w", (1, 0, 0)), ("w", (0, 0, 1))]
    pick = (lambda f, m: [f[0], f[2], m[1]]) if alike else (lambda f, m: [f[1], m[0], m[2]])

    def forces(kind, q):
        q = np.array(q, float)
        return [-m * q if kind == "a" else -m * np.cross(q, r) for m, r, _ in at]
    cols = []
    for kind, q in moves:
        f = forces(kind, q)
        cols.append(pick(np.sum(f, 0), np.sum([np.cross(p, g) for p, g in zip(put, f)], 0)))
    k = np.linalg.solve(np.array(cols).T, -np.array(pick(F, M)))
    total = sum(kk * np.array(forces(kind, q)) for kk, (kind, q) in zip(k, moves))
    return [{"nodes": sel, "force_N": list(map(float, f))} for (_, _, sel), f in zip(at, total)]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("out")
    ap.add_argument("--size", type=float, default=1.5)
    ap.add_argument("--figures")
    a = ap.parse_args()
    plane = {"axis": "y", "cylinder": [0, -40, 200], "along": [-0.01, 0.01]}
    ways = {"both": [{**plane, "dof": [2]}], "opposed": [{**plane, "dof": [1, 3]}]}
    # Inertia relief leaves only the free movements to stop, and holding more (tray/6 held the Pi's standoffs every way) makes the
    # held points take load as the frame bends. So three single holds on the middle plane: at the tube's middle and at the
    # enclosure floor's fore and aft ends. Alike, they stop movement in x and z and pitch; opposed, sideways movement, roll and yaw.
    pt = lambda x, z, dof: {"axis": "y", "cylinder": [x, z, 0.8], "along": [-0.01, 0.01], "dof": [dof]}  # noqa: E731
    zf = TS.TR.F1 - P.TRAY["floor_t"] / 2
    fore, aft = TS.TR.X1 - 2.0, TS.TR.X0 + 2.0
    minimal = {"both": [pt(0.0, H.TUBE_Z, 1), pt(fore, zf, 3), pt(aft, zf, 3)], "opposed": [pt(0.0, H.TUBE_Z, 2), pt(fore, zf, 2), pt(aft, zf, 2)]}
    feet = S.foot_cases()
    cases = {k: v + relief(v, True) for k, v in feet.items()}
    held = {k: minimal["both"] + ways["both"] for k in cases}
    cases["slide_side"], held["slide_side"] = feet["slide_y"] + relief(feet["slide_y"], False), minimal["opposed"] + ways["opposed"]
    for along, axis in (("up", (0, 0, 1)), ("ahead", (1, 0, 0))):
        for way, at in ways.items():
            bolts = S.through_bolts(axis)
            cases[f"{along}_{way}"], held[f"{along}_{way}"] = bolts + relief(bolts, way == "both"), minimal[way] + at
    glass = ({"axis": "y", "cylinder": [0, H.TUBE_Z, P.boom_od / 2]}, P.TUBE_E_MPa, 0.3)
    base = fea.solve(model(), cases, a.size, held, glass)
    t = P.servo_travel
    c, n = math.cos(math.radians(t)), math.sin(math.radians(t))
    mix = {"landing": {"land": 1}, **{f"landing, sliding {w}": {"land": 1, k: sg} for w, k, sg in
                                      (("forward", "slide_x", -1), ("aft", "slide_x", 1), ("outward", "slide_y", -1), ("inward", "slide_y", 1),
                                       ("sideways", "slide_side", 1))},
           "level, both": {"up_both": 1}, "level, one idle": {"up_both": 0.5, "up_opposed": 0.5},
           "forward": {"up_both": c, "ahead_both": n}, "aft": {"up_both": c, "ahead_both": -n},
           "yaw, this side forward": {"up_both": c, "ahead_opposed": n}, "yaw, this side aft": {"up_both": c, "ahead_opposed": -n}}
    x = base["land"]["nodes"]
    spots = np.array([[0.0, 0.0, H.TUBE_Z], [fore, 0.0, zf], [aft, 0.0, zf]])
    near_points = np.nonzero(np.min(np.linalg.norm(x[:, None, :] - spots[None], axis=2), 1) < 3.0)[0]
    inside = x[:, 1] < IN - 0.01
    web = inside & (x[:, 0] > A["web_x"] - A["web_t"] / 2 - 0.01) & (x[:, 2] < -51.5) & (x[:, 2] > BY.TOP - A["beam"][1] + 0.01)
    floor = inside & (x[:, 2] < BY.TOP + 0.01) & ~web
    tray = inside & (x[:, 2] < -14.0) & ~web & ~floor
    if K.SHAFT:   # no block's plate: the boss is part of the bulkhead and counts in its stress
        plate = np.zeros(len(x), bool)
    else:
        washer = np.min([np.hypot(x[:, 0] - bx, x[:, 2] - bz) for bx, bz in K.BOLTS], 0) < 4
        plate = (x[:, 1] > H.OUT - 0.01) & (np.abs(x[:, 2]) < K.J["plate_z"] + 0.1) | washer & (x[:, 1] > H.OUT - 1)
    head = ~inside & ~plate
    weld = (np.abs(x[:, 1] - IN) < 0.06) & ((x[:, 2] < BY.BOTTOM + A["lip_lift"] + A["lip"][1] + 0.01) & (np.abs(x[:, 0]) < A["lip_x"] + 0.01)
                                            | (np.abs(x[:, 0] - A["web_x"]) < A["web_t"] / 2 + 0.01) & (x[:, 2] < A["web_top"] + 0.01))
    regions = {"tray": (tray, "z"), "floor": (floor, "z"), "web": (web, "x"), "bulkhead": (head, "y")}
    runs, solved = {}, {}
    for name, parts in mix.items():
        one = base[next(iter(parts))]
        tensor = sum(w * base[k]["s"] for k, w in parts.items())
        r = {**one, "disp": sum(w * base[k]["disp"] for k, w in parts.items()), "s": tensor, "vm": fem.von_mises(tensor)}
        solved[name] = r
        tube = np.r_[np.asarray(one["skip"], int), near_points]   # the glass tube, and 3 mm round the single holds
        out = {}
        for reg, (mask, layers) in regions.items():
            got = fea.stress({**r, "skip": np.unique(np.r_[tube, np.nonzero(~mask)[0]])}, layers)
            out |= {f"{reg}_stress_MPa": got["stress_MPa"], f"{reg}_stress_at_mm": got["stress_at_mm"], f"{reg}_layer_pull_MPa": got["layer_pull_MPa"]}
        s = tensor[weld]   # traction on the weld's face, normal y: (yy, xy, yz)
        tr = np.sqrt(np.maximum(s[:, 1], 0) ** 2 + s[:, 3] ** 2 + s[:, 4] ** 2)
        out["weld_MPa"] = float(np.percentile(tr, 99.5)) if len(tr) else 0.0
        runs[name] = {**out, "lean_deg": S.lean(r)}
    flight = {k: v for k, v in runs.items() if not k.startswith("landing")}
    leans = max(r["lean_deg"] for r in flight.values())
    pod = P.DUCT_MASS + sum(P.STANDINS["tilt-pod"][b][0] for b in ("motor_prop", "beam", "esc", "axle") if b in P.STANDINS["tilt-pod"])
    inertia = pod / 1000 * ((P.rotor_span / 2 - S.MID) / 1000) ** 2
    bend = (S.T * (P.rotor_span / 2 - S.MID) + P.LOADS["gyro_Nmm"]) / 1000
    top = {f"{reg}_{q}_max_MPa": max(r[f"{reg}_{q}_MPa"] for r in runs.values()) for reg in regions for q in ("stress", "layer_pull")}
    worst = max(runs, key=lambda k: max(runs[k][f"{reg}_stress_MPa"] for reg in regions))
    d = evidence.write(a.out, "CAD/bicopter/battery-rail/strength.py", **top, weld_max_MPa=max(r["weld_MPa"] for r in runs.values()),
                       lean_max_deg=leans, first_mode_Hz=math.sqrt(bend / math.radians(leans) / inertia) / (2 * math.pi),
                       worst=worst, size_mm=a.size, runs=runs)
    if a.figures:
        Path(a.figures).mkdir(parents=True, exist_ok=True)
        f = f"{a.figures}/stress.png"
        fem.figure(solved[worst], "stress", f, f"Frame with its bay, {worst}", [10, 70], cap_MPa=10)
        evidence.write(f"{f}.json", "CAD/bicopter/battery-rail/strength.py")
    print({k: (round(v, 3) if isinstance(v, float) else v) for k, v in d.items() if k not in ("inputs", "runs")})
    for k, r in runs.items():
        print(f"  {k:26}", {q: round(v, 1) for q, v in r.items() if isinstance(v, float)})


if __name__ == "__main__":
    main()
