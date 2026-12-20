#!/usr/bin/env python3
"""Strength and stiffness of the printed pod at full thrust while tilting (V5), by FEM.

  strength.py OUT [--size MM] [--figures DIR]

The pod is clamped where it grips the axle. The motor's share of the thrust, the rotor's torque and the gyroscopic moment,
either way, act at the motor's screw holes; the duct's share of the thrust acts on its inlet lip. The gap lost is what
the duct's wall moves towards the propeller, which follows its seat as a rigid body. Not checked: a crash or hard landing (PLAN.md gives
no load), vibration, creep. The print is taken to stand along the duct's axis.
"""
import argparse
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent), str(HERE.parent / "tilt-joint")]
import fea  # noqa: E402
import fem  # noqa: E402
import evidence  # noqa: E402
import params as P  # noqa: E402
import pod  # noqa: E402

D, T = P.POD, P.FLIGHT["max_thrust_N"]
SEAT = (pod.BOTTOM - 0.01, pod.TOP + 0.01)


def cases():
    b = abs(pod.BOLTS[0][0])
    holes = [{"cylinder": [x, y, D["bolt_hole_r"] + 0.05], "z": SEAT} for x, y in pod.BOLTS]
    lip = P.LOADS["lip_share"] * T
    load = [{"nodes": holes, "force_N": [0, 0, T - lip], "torque_Nmm": T * P.FLIGHT["torque_to_thrust_m"] * 1000, "torque_axis_xy": [0, 0]}]
    if lip:
        top = P.duct_z + P.duct_h / 2
        load.append({"nodes": [{"cylinder": [0, 0, 63], "r_min": 52, "z": [top - 2, top + 0.1]}], "force_N": [0, 0, lip]})
    return {n: load + fea.couple_x(b, (-b, b), s * P.LOADS["gyro_Nmm"], D["bolt_hole_r"] + 0.05, SEAT) for n, s in (("gyro_up", 1), ("gyro_down", -1))}


def gap_lost(r):
    """Most that the wall in the blades' band comes nearer to the propeller's tips, mm."""
    x, u = r["nodes"], r["disp"]
    seat = fem.select(x, {"cylinder": [0, 0, D["hub_r"]], "z": SEAT})
    c = x[seat].mean(0)
    q = x[seat] - c
    cross = lambda v: np.stack([np.c_[0 * v[:, 0], v[:, 2], -v[:, 1]], np.c_[-v[:, 2], 0 * v[:, 0], v[:, 0]], np.c_[v[:, 1], -v[:, 0], 0 * v[:, 0]]], 1)  # noqa: E731
    a = np.concatenate([np.tile(np.eye(3), (len(q), 1)), cross(q).reshape(-1, 3)], 1)     # u = u0 + w x q
    fit = np.linalg.lstsq(a, u[seat].reshape(-1), rcond=None)[0]
    rad = np.hypot(x[:, 0], x[:, 1])
    band = np.nonzero((rad > 50) & (rad < 51.7) & (x[:, 2] > D["prop_z"][0]) & (x[:, 2] < D["prop_z"][1]))[0]
    rel = u[band] - fit[:3] - np.cross(fit[3:], x[band] - c)
    return float(-((rel[:, :2] * x[band, :2]).sum(1) / rad[band]).min()), len(band)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("out")
    ap.add_argument("--size", type=float, default=1.2)
    ap.add_argument("--figures")
    a = ap.parse_args()
    if pod.SHAFT:   # airframe/9: held where the printed shaft bears in the bulkhead's bushing, so its bending is in the model
        rs, h = P.JOINT["shaft_r"], pod.HALF
        grip = [{"axis": "y", "cylinder": [0, 0, rs + 0.05], "r_min": rs - 0.3, "along": [y0 - h, y1 - h]} for y0, y1 in (pod.K.IN, pod.K.OUT)]
    else:
        grip = [{"axis": "y", "cylinder": [0, 0, pod.R + 0.05], "along": [pod.SPIGOT, D["grip_end"]]}]
    solved, runs = fea.solve(pod.printed(), cases(), a.size, grip), {}
    for n, r in solved.items():
        g, k = gap_lost(r)
        runs[n] = {**fea.stress(r, "z"), "gap_lost_mm": g, "wall_nodes": k}
    worst = max(runs, key=lambda n: runs[n]["stress_MPa"])
    arm = P.rotor_span / 2 - pod.K.SEAT_OUT
    axle = (T * arm + P.LOADS["gyro_Nmm"]) * 32 / (np.pi * (2 * P.JOINT["shaft_r"] if pod.SHAFT else P.axle_d) ** 3)   # the shaft's, by hand
    d = evidence.write(a.out, "CAD/bicopter/tilt-pod/strength.py", stress_max_MPa=runs[worst]["stress_MPa"], layer_pull_max_MPa=max(r["layer_pull_MPa"] for r in runs.values()), gap_lost_mm=max(r["gap_lost_mm"] for r in runs.values()),
                       axle_stress_MPa=float(axle), thrust_N=T, size_mm=a.size, runs=runs)
    if a.figures:
        Path(a.figures).mkdir(parents=True, exist_ok=True)
        f = f"{a.figures}/stress.png"
        fem.figure(solved[worst], "stress", f, f"Pod, {worst}", "bottom", cap_MPa=5)
        evidence.write(f"{f}.json", "CAD/bicopter/tilt-pod/strength.py")
    print({k: v for k, v in d.items() if k not in ("inputs",)})


if __name__ == "__main__":
    main()
