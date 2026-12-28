#!/usr/bin/env python3
"""The whole pod's air in 3D, with the rotor's swirl: what an arm costs in thrust with the duct, hub, spokes and its own ends there. FLOW below
says which arm; as it stands it is the pod as designed now. Made for design trials:

    ./tool try ITER flow-slim --set sim/arm_flow.py:FLOW.arm="'slim'" --only "arm_flow.py {iter}" --note "WHAT IT ASKS"

    ./arm_flow.py DIR        # DIR/flow.json and pictures in DIR/fig

Solved by flow3d.py: steady, the rotor a disk that pushes the air down and round (write_rotor), no blades passing, wall functions and no surface
layer, so the friction and any parting of the air from a slim arm are rougher than in blades.py. Compare arms here; do not lean on one figure.
Every run has the same thrust on the disk, so the arms differ in total_N, the thrust of rotor and pod together, and
in power_W, what it takes to push the air down through the disk. A finished solve is kept in sim/results/armflow_<key> and used again.
"""
import hashlib
import json
import math
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

SIM = Path(__file__).resolve().parent
sys.path[:0] = [str(SIM / "bicopter"), str(SIM)]
import arm_solid  # noqa: E402  (first: it sees to the import paths)
import evidence  # noqa: E402
import flow  # noqa: E402
import flow3d  # noqa: E402
import foam  # noqa: E402
import params as P  # noqa: E402
import pod  # noqa: E402
import pod_foam  # noqa: E402
import cadcheck as cad  # noqa: E402
import printable  # noqa: E402
import section  # noqa: E402

FLOW = {
    "arm": "beam",      # beam: the pod as it now stands (air.json); slim: tilt-pod/9's lightened 32 mm arm (arm_solid.py)
    "swirl": 1,         # 0: the disk pushes the air straight down, as in pod_foam.py
    "level": 7,         # the cells on the walls: 50 mm halved this many times (7: 0.39 mm)
    "rpm": 17300, "speed_m_s": 24.0, "lift_drag": 25.0,     # the blades: their rate, a first guess at the air's speed through them, their lift over drag (a guess)
    "tip_mm": 0.0,      # over how much of its outer edge the rotor's load eases to nothing. 0: even to the edge. 5 was tried and made the air by the wall worse:
                        # the pressure under the loaded part drives air back up where the disk no longer holds it (5 to 7 m/s at 48 to 51 mm, against about 1)
    "follow": 3,        # the turning force follows the air's speed through the disk over the first 3 saves; 0 with 20 m/s: the runs of 2026-12-24 morning, whose swirl was 15 to 25 % too weak
    "kept": "",         # read this finished solve in sim/results instead, as it was run; its own settings are in its summary.json
}
SLICES = {22: (18, 26), 40: (36, 44)}       # mm from the axis: where the force along the arm is set beside blades.py's


def shapes(arm):
    """The bodies' commands, outside only: the wire bores and the hollow are left out, and the wires with them."""
    if arm == "beam":
        return json.loads(pod_foam.POD.read_text())
    arm_solid.SOLID.update(arm="slim", light=1)
    motor = arm_solid.cmd("solid.cylinder", base=[0, 0, pod.TOP], axis="Z", radius=P.motor_d / 2, height=23, body_name="motor_prop")
    return pod.duct() + arm_solid.slim(plain=True) + pod.boss() + pod.holes("beam", "boss", "shroud") + [motor]


def surfaces(folder, arm):
    cmds, written = shapes(arm), []
    for b in dict.fromkeys(cad.names(cmds)):
        t = printable.mesh(cmds, b, 0.05)
        if len(t):
            pod_foam.write_stl(folder / f"{b}.stl", (t @ pod_foam.TURN.T) / 1000.0, b)
            written.append({"name": b, "part": "tilt-pod", "bodies": [b], "facets": len(t)})
    disk = {"placement": "pod", "centre_m": [0.0, 0.0, sum(P.POD["prop_z"]) / 2000], "axis": [0, 0, 1], "radius_m": P.POD["prop_r"] / 1000}
    (folder / "surfaces.json").write_text(json.dumps({"tool": "sim/arm_flow.py", "side": "right", "full": True, "disk_share": 1.0, "surfaces": written, "disks": [disk]}))


def same_mesh(kept, surf, s):
    """Whether a finished solve has these surfaces and mesh settings, so that its mesh and air can start this one."""
    if not (kept / "summary.json").exists() or "mean" not in (old := json.loads((kept / "summary.json").read_text())):
        return False
    stl = kept / "case/constant/triSurface"
    return (all(old["flow3d"][k] == s[k] for k in ("regions", "duct_level")) and {x.name for x in stl.glob("*.stl")} == {x.name for x in surf.glob("*.stl")}
            and all((stl / x.name).read_bytes() == x.read_bytes() for x in surf.glob("*.stl")))


def solve(f):
    if f["kept"]:
        return section.RESULTS / f["kept"]
    cfg = json.loads(pod_foam.CONFIG.read_text())
    if f["swirl"]:
        cfg["swirl"] = {"rpm": f["rpm"], "speed_m_s": f["speed_m_s"], "lift_drag": f["lift_drag"], "hub_m": P.motor_d / 2000, "tip_m": f["tip_mm"] / 1000, "follow": f["follow"]}
    # finer than pod_foam.py's down to the slim arm's tail, 56 mm under the disk, and settled more closely: the arms differ by hundredths of a newton
    s = {"regions": [["disk", 0.058, -0.006, 0.006, 6], ["duct", 0.07, -0.065, 0.02, 5], ["wake", 0.075, -0.45, -0.065, 4], ["far_wake", 0.13, -0.7, 0.2, 3]],
         "duct_level": f["level"], "settle_tol": 0.0015, "settle_saves": 3, "min_iterations": 1500, "max_iterations": 2000}
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        (surf := t / "surf").mkdir()
        surfaces(surf, f["arm"])
        h = hashlib.sha256(json.dumps([cfg, s, flow3d.DEFAULTS, flow3d.SOLVE_VERSION], sort_keys=True).encode())
        for x in sorted(surf.iterdir()):
            h.update(x.name.encode() + x.read_bytes())
        out = section.RESULTS / f"armflow_{h.hexdigest()[:12]}"        # the real repository's, also from a trial's copy
        begin = next((k for k in sorted(section.RESULTS.glob("armflow_*")) if k != out and same_mesh(k, surf, s)), None)
        if not (out / "summary.json").exists() or "mean" not in json.loads((out / "summary.json").read_text()):
            (t / "cfg.json").write_text(json.dumps(cfg))
            subprocess.run([sys.executable, str(SIM / "flow3d.py"), str(t / "cfg.json"), "--craft", str(surf), "--tag", str(out), *(["--start", str(begin)] if begin else []),
                            *(a for k, v in s.items() for a in ("--flow", f"{k}={json.dumps(v)}"))], cwd=SIM, check=True)
    return out


def along_arm(M, case, cfg, d, step=2.0):
    """The arm's force by distance from the axis: rows of r mm, N per metre up the jet (minus: it holds the air back), N per metre sideways."""
    p, U = foam.read_field(d / "p"), foam.read_field(d / "U")
    fp, fv = flow3d.wall_force(cfg, M, d, "beam", p, U)
    c, f = M.centre[M.patch("beam")] * 1000, fp + fv
    own = np.abs(c[:, 1]) < 9.0                             # the arm runs out along +x; the spokes along the other three
    return [[r + step / 2, *(float(f[own & (c[:, 0] >= r) & (c[:, 0] < r + step)][:, k].sum() / step * 1000) for k in (2, 1))] for r in np.arange(14, 51, step)], U


def turning(M, U, z0):
    """The air's angle to the axis just under the disk, degrees, by distance from the axis, mean round the ring."""
    c, out = M.cell_centre, {}
    r, a = np.hypot(c[:, 0], c[:, 1]) * 1000, np.arctan2(c[:, 1], c[:, 0])
    for at in (20, 22, 30, 40, 46):
        k = (np.abs(r - at) < 1.5) & (np.abs(c[:, 2] - (z0 - 0.005)) < 0.001)
        v = M.volume[k]
        round_, down = np.sum(v * (U[k, 1] * np.cos(a[k]) - U[k, 0] * np.sin(a[k]))), -np.sum(v * U[k, 2])
        out[at] = [math.degrees(math.atan2(round_, down)), float(down / v.sum())]
    return out


def main(out):
    out.mkdir(parents=True, exist_ok=True)
    (out / "fig").mkdir(exist_ok=True)
    f = FLOW
    kept = solve(f)
    S = json.loads((kept / "summary.json").read_text())
    case, cfg, last = kept / "case", S["config"], S["saves"][-1]
    M = flow3d.Mesh(case)
    z0 = S["flow3d"]["disks"][0][2]
    rows, U = along_arm(M, case, cfg, foam.times(case)[-1][1])
    R = np.array(rows)
    m = {n: S["mean"][f"{n}_thrust_N"]["mean"] for n in last["walls"]}
    total, power = S["mean"]["total_thrust_N"]["mean"], S["mean"]["power_W"]["mean"]
    d = {"flow": f, "total_N": total, "power_W": power, "g_per_W": total / 9.81 * 1000 / power, "disk_N": last["disk_thrust_N"], "walls_N": m,
         "arm_N": float(R[:, 1].sum() * 0.002), "arm_side_N": float(R[:, 2].sum() * 0.002), "under_disk_N": sum(v for n, v in m.items() if n != "shroud"),
         "along_N_per_m": {str(r): float(-R[(R[:, 0] > a) & (R[:, 0] < b), 1].mean()) for r, (a, b) in SLICES.items()}, "by_radius": rows,
         "air_under_disk": turning(M, U, z0), "torque_N_m": last.get("torque_N_m", 0.0), "shaft_W": last.get("shaft_W"), "cells": S["cells"], "iterations": S["iterations"],
         "settled": S["settled"], "started_from": Path(S["started_from"]).name if S.get("started_from") else None, "spread_N": max(r["total_thrust_N"] for r in S["saves"]) - min(r["total_thrust_N"] for r in S["saves"]), "solve": kept.name}
    evidence.write(out / "flow.json", "sim/arm_flow.py", **d)
    name = {"beam": "the pod's own arm", "slim": "the 32 mm trial arm"}[f["arm"]]
    for file, axis, at, limits, what in (("across_40mm", 0, 0.040, ((-0.055, 0.055), (-0.06, 0.04)), f"Air speed across {name}, 40 mm from the rotor's axis"),
                                         ("across_22mm", 0, 0.022, ((-0.055, 0.055), (-0.06, 0.04)), f"Air speed across {name}, 22 mm from the rotor's axis"),
                                         ("along", 1, 0.0, ((-0.09, 0.09), (-0.16, 0.05)), f"Air speed along {name} (the bulkhead to the right)")):
        png = out / "fig" / f"{file}.png"
        a, z, v, h = flow.plane(M, U, axis, at)
        flow.draw(png, a, z, v, h, flow.walls(M, axis, at, last["walls"]), False, limits, what, [(0, z0)] if axis else [])
        evidence.write(f"{png}.json", "sim/arm_flow.py", solve=kept.name)
    print({k: v for k, v in d.items() if k != "by_radius"})


if __name__ == "__main__":
    main(Path(sys.argv[1]))
