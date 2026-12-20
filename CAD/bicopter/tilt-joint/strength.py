#!/usr/bin/env python3
"""Strength of the joint's printed block at full thrust while tilting (V5), by FEM.

  strength.py OUT [--size MM] [--figures DIR]

Held at its four bolt holes only. The bearings (or, for a plain pivot, the axle) push on their seats with what balances the pod's thrust, gyroscopic moment and rotor torque, with the
pod level and turned 90 degrees. The push is spread round the whole seat. Not checked: bolt preload, crash, the bulkhead's own give. The print is taken to stand along the tilt axis, as block.json lays it.
"""
import argparse
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import fea  # noqa: E402
import fem  # noqa: E402
import evidence  # noqa: E402
import joint as K  # noqa: E402
import params as P  # noqa: E402

T = P.FLIGHT["max_thrust_N"]
YI, YO = sum(K.IN) / 2, sum(K.OUT) / 2


def cases():
    out = (T * (P.rotor_span / 2 - YI) + P.LOADS["gyro_Nmm"]) / (YO - YI)
    side = T * P.FLIGHT["torque_to_thrust_m"] * 1000 / (YO - YI)
    r = (P.bearing_d / 2 if K.BALL else K.SEAT_R if K.SHAFT
         else P.axle_d / 2 + P.JOINT["bore_gap"])   # a plain pivot or the shaft bears on its bore
    seat = lambda y0, y1: [{"axis": "y", "cylinder": [0, 0, r + 0.05], "r_min": r - 0.05, "along": [y0, y1]}]  # noqa: E731
    turn = {"level": lambda f, s: [s, 0, f], "turned": lambda f, s: [f, 0, -s]}
    return {n: [{"nodes": seat(K.SEAT_IN, K.IN[1]), "force_N": v(T - out, -side)}, {"nodes": seat(K.OUT[0], K.SEAT_OUT), "force_N": v(out, side)}]
            for n, v in turn.items()}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("out")
    ap.add_argument("--size", type=float, default=1.2)
    ap.add_argument("--figures")
    a = ap.parse_args()
    if K.SHAFT:   # the boss is the bulkhead's: held where its disc of bulkhead meets the rest of the plate, at the disc's rim
        bolts = [{"axis": "y", "cylinder": [0, 0, K.J["slab_r"] + 0.05], "r_min": K.J["slab_r"] - 0.3, "along": [K.J["case_top"], K.J["bulkhead_out"]]}]
    else:
        bolts = [{"axis": "y", "cylinder": [x, z, K.J["bolt_hole_r"] + 0.05], "along": list(K.PLATE)} for x, z in K.BOLTS]
    solved, runs = fea.solve(K.block(), cases(), a.size, bolts), {}
    for n, r in solved.items():
        rs = K.SEAT_R if K.SHAFT else P.bearing_d / 2
        ends = [r["disp"][fem.select(r["nodes"], {"axis": "y", "cylinder": [0, 0, rs + 0.05], "r_min": rs - 0.05, "along": list(s)})].mean(0)
                for s in ((K.SEAT_IN, K.IN[1]), (K.OUT[0], K.SEAT_OUT))]
        runs[n] = {**fea.stress(r, "y"), "lean_deg": float(np.degrees(np.linalg.norm((ends[1] - ends[0])[[0, 2]]) / (YO - YI)))}
    worst = max(runs, key=lambda n: runs[n]["stress_MPa"])
    d = evidence.write(a.out, "CAD/bicopter/tilt-joint/strength.py", stress_max_MPa=runs[worst]["stress_MPa"], layer_pull_max_MPa=max(r["layer_pull_MPa"] for r in runs.values()), lean_max_deg=max(r["lean_deg"] for r in runs.values()),
                       thrust_N=T, size_mm=a.size, runs=runs)
    if a.figures:
        Path(a.figures).mkdir(parents=True, exist_ok=True)
        f = f"{a.figures}/stress.png"
        fem.figure(solved[worst], "stress", f, f"Joint block, {worst}", "bottom", cap_MPa=5)
        evidence.write(f"{f}.json", "CAD/bicopter/tilt-joint/strength.py")
    print({k: v for k, v in d.items() if k not in ("inputs",)})


if __name__ == "__main__":
    main()
