#!/usr/bin/env python3
"""Strength and stiffness of one printed bulkhead (V5, R11), by FEM.

  strength.py OUT [--size MM] [--figures DIR]

At full thrust with the gyroscopic moment, through the joint's four bolts, with half the tie tube and the joint's plate, which touches
the bulkhead at the bolts only:
  level     both rotors pulling up, or one of them with the other idle
  travel    both pods at the servo's full travel, forward or aft
  yaw       one pod forward and the other aft, at full travel
  landing   the craft with its payload set down on this side's two feet
Each is the sum of cases that both sides fly alike (the tube's middle stays in its plane) or opposed (it stays on its axis). Held at the
enclosure's four screws. The lean is the turn of the joint's bolts as a rigid group; the first mode is the pod swinging on that spring. Buckling is by hand (`buckling`), as linear FEM does not show it.
Not checked: the enclosure's own give (it is taken as rigid), the tube's bond, a crash, vibration, creep, and that the left side is
turned and not mirrored. The print lies flat, so its layers lie square to y.
"""
import argparse
import math
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent), str(HERE.parent / "tilt-joint")]
import bulkhead as H  # noqa: E402
import evidence  # noqa: E402
import fea  # noqa: E402
import fem  # noqa: E402
import params as P  # noqa: E402
from cadcheck import box, cmd, rod  # noqa: E402

B, K = H.B, H.K
T = P.FLIGHT["max_thrust_N"]
MID = (H.IN + H.OUT) / 2
TOP = H.OUT + K.J["plate_t"]


def hole(x, z, r, y=(H.IN, H.OUT)):
    return {"axis": "y", "cylinder": [x, z, r + 0.05], "along": list(y)}


def through_bolts(axis):
    """Nodal loads on the joint's bolt holes for full thrust along `axis`, with the gyroscopic moment added to its bending."""
    axis = np.array(axis, float)
    at = np.array([[x, MID, z] for x, z in K.BOLTS])
    c, f = at.mean(0), T * axis
    m = np.cross(np.array([0, P.rotor_span / 2, 0]) - c, f) + P.LOADS["gyro_Nmm"] * np.cross([0, 1, 0], axis)
    r = at - c
    xx, zz = (r[:, 0] ** 2).sum(), (r[:, 2] ** 2).sum()
    out = [f / 4 + [m[1] * p[2] / (xx + zz), -m[0] * p[2] / zz + m[2] * p[0] / xx, -m[1] * p[0] / (xx + zz)] for p in r]
    assert np.allclose(sum(np.cross(p, g) for p, g in zip(r, out)), m) and np.allclose(sum(out), f)
    return [{"nodes": [hole(x, z, B["bolt_hole_r"], (H.IN, TOP))], "force_N": list(map(float, g))} for (x, z), g in zip(K.BOLTS, out)]


def joint_plate():
    """The joint's plate, a hair off the bulkhead but for a washer's width round each bolt."""
    J, on = K.J, {"targets": ["joint_plate"]}
    c = [box(J["plate_x"], (H.OUT + 0.15, TOP), (-J["plate_z"], J["plate_z"]), body_name="joint_plate"),
         rod(J["cavity_r"], (H.OUT - 1, TOP + 1), operation="cut", **on)]
    c += [rod(3.0, (H.OUT, H.OUT + 1), x, z, operation="join", **on) for x, z in K.BOLTS]
    return c + [rod(B["bolt_hole_r"], (H.OUT - 1, TOP + 1), x, z, operation="cut", **on) for x, z in K.BOLTS]


def landing_N():
    """Force that stops the craft from the touchdown limit over `stop_mm`, its weight added."""
    L = P.LOADS
    return L["landing_kg"] * (L["touchdown_m_s"] ** 2 / (2 * L["stop_mm"] / 1000) + 9.81)


def buckling():
    """Load that buckles a member under a foot, over its load on landing: the least of the leg, as if it took all of the foot's
    load, and the diagonal, with its share by stiffness. Euler's formula with free-turning ends, about the weaker way."""
    half, high = landing_N() / 2, B["rail_z"][1] - B["rail_z"][2]
    long = math.hypot(high, B["side_x"] - abs(B["mid_x"]))
    leg, w, t = B["low_x"] - B["side_x"] + B["w"] / 2, B["w"], B["t_low"]
    euler = lambda a, l: math.pi ** 2 * P.PRINT["E_MPa"] * a * t * min(a, t) ** 2 / 12 / l ** 2  # noqa: E731
    k_leg, k_diag = leg * t / high, w * t / long * (high / long) ** 2
    diagonal = half * k_diag / (k_leg + k_diag) * long / high
    return min(euler(leg, high) / half, euler(w, long) / diagonal)


def lean(r):
    x, u = r["nodes"], r["disp"]
    i = np.unique(np.concatenate([fem.select(x, hole(*b, B["bolt_hole_r"])) for b in K.BOLTS]))
    q = x[i] - x[i].mean(0)
    rows = np.zeros((3 * len(q), 6))
    for k in range(3):
        rows[k::3, k] = 1
    rows[0::3, 4], rows[0::3, 5] = q[:, 2], -q[:, 1]
    rows[1::3, 3], rows[1::3, 5] = -q[:, 2], q[:, 0]
    rows[2::3, 3], rows[2::3, 4] = q[:, 1], -q[:, 0]
    w = np.linalg.lstsq(rows, u[i].reshape(-1), rcond=None)[0][3:]
    return float(np.degrees(np.linalg.norm(w)))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("out")
    ap.add_argument("--size", type=float, default=1.5)
    ap.add_argument("--figures")
    a = ap.parse_args()
    screws = [hole(x, z, B["bolt_hole_r"], (H.IN, H.LOW)) for x, z in B["tray_holes"]]
    middle = {"axis": "y", "cylinder": [0, H.TUBE_Z, P.boom_od], "along": [-0.01, 0.01]}
    ways = {"both": [{**middle, "dof": [2]}], "opposed": [{**middle, "dof": [1, 3]}]}
    feet = [{"cylinder": [s * B["foot_x"], MID, B["foot"][0] / 2], "z": [B["bottom"] - 0.01, B["bottom"] + 0.01]} for s in (-1, 1)]   # the gear's bar bears on the edge
    t = P.servo_travel
    cases, held = {"landing": [{"nodes": [f], "force_N": [0, 0, landing_N() / 2]} for f in feet]}, {"landing": screws + ways["both"]}
    for along, axis in (("up", (0, 0, 1)), ("ahead", (1, 0, 0))):
        for way, at in ways.items():
            cases[f"{along}_{way}"], held[f"{along}_{way}"] = through_bolts(axis), screws + at
    body = H.bulkhead() + [rod(P.boom_od / 2 + B["tube_gap"], (0, H.OUT), 0, H.TUBE_Z, operation="join", targets=["bulkhead_r"]),
                           rod(P.boom_od / 2 - 1, (-1, H.OUT + 1), 0, H.TUBE_Z, operation="cut", targets=["bulkhead_r"])]
    body += joint_plate() + [cmd("solid.combine", target="bulkhead_r", tools=["joint_plate"], operation="join")]
    glass = ({"axis": "y", "cylinder": [0, H.TUBE_Z, P.boom_od / 2]}, P.TUBE_E_MPa, 0.3)
    base = fea.solve(body, cases, a.size, held, glass)
    c, n = math.cos(math.radians(t)), math.sin(math.radians(t))
    mix = {"landing": {"landing": 1}, "level, both": {"up_both": 1}, "level, one idle": {"up_both": 0.5, "up_opposed": 0.5},
           "forward": {"up_both": c, "ahead_both": n}, "aft": {"up_both": c, "ahead_both": -n},
           "yaw, this side forward": {"up_both": c, "ahead_opposed": n}, "yaw, this side aft": {"up_both": c, "ahead_opposed": -n}}
    solved, runs = {}, {}
    for name, parts in mix.items():
        one = base[next(iter(parts))]
        tensor = sum(w * base[k]["s"] for k, w in parts.items())
        solved[name] = {**one, "disp": sum(w * base[k]["disp"] for k, w in parts.items()), "s": tensor, "vm": fem.von_mises(tensor)}
    # not the bulkhead's: the joint's plate, and 1 mm round the washers that tie it to the bulkhead here (a bolt presses, it cannot pull)
    x = base["landing"]["nodes"]
    washer = np.min([np.hypot(x[:, 0] - bx, x[:, 2] - bz) for bx, bz in K.BOLTS], 0) < 4
    above = (x[:, 1] > H.OUT - 0.01) & (np.abs(x[:, 2]) < K.J["plate_z"] + 0.1)
    for r in solved.values():
        r["skip"] = np.unique(np.concatenate([r["skip"], np.nonzero(above | washer & (x[:, 1] > H.OUT - 1))[0]]))
    for n, r in solved.items():
        runs[n] = {**fea.stress(r, "y"), "lean_deg": lean(r)}
    worst = max(runs, key=lambda n: runs[n]["stress_MPa"])
    leans = max(r["lean_deg"] for n, r in runs.items() if n != "landing")
    pod = P.DUCT_MASS + sum(P.STANDINS["tilt-pod"][b][0] for b in ("motor_prop", "beam", "esc", "axle"))
    inertia = pod / 1000 * ((P.rotor_span / 2 - MID) / 1000) ** 2
    bend = (T * (P.rotor_span / 2 - MID) + P.LOADS["gyro_Nmm"]) / 1000
    d = evidence.write(a.out, "CAD/bicopter/boom/strength.py", stress_max_MPa=runs[worst]["stress_MPa"], layer_pull_max_MPa=max(r["layer_pull_MPa"] for r in runs.values()),
                       lean_max_deg=leans, first_mode_Hz=math.sqrt(bend / math.radians(leans) / inertia) / (2 * math.pi), landing_N=landing_N(), buckling_factor=buckling(), size_mm=a.size, runs=runs)
    if a.figures:
        Path(a.figures).mkdir(parents=True, exist_ok=True)
        f = f"{a.figures}/stress.png"
        fem.figure(solved[worst], "stress", f, f"Bulkhead, {worst}", [10, 70], cap_MPa=10)
        evidence.write(f"{f}.json", "CAD/bicopter/boom/strength.py")
    print({k: v for k, v in d.items() if k not in ("inputs", "runs")})
    for n, r in runs.items():
        print(f"  {n:15}", {k: round(v, 2) if isinstance(v, float) else v for k, v in r.items()})


if __name__ == "__main__":
    main()
