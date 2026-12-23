#!/usr/bin/env python3
"""The jet's force on one tilt pod's own bodies in hover (OpenFOAM, sim/flow3d.py), for the pod's aerodynamic criterion.

    ./pod_foam.py OUT.json
    ./pod_foam.py figures DIR    # the air speed through the pod, from the kept solve

Writes the pod's surfaces (CAD/bicopter/tilt-pod/pod.json, level, alone: no joint, bulkhead or sibling), one STL per body, turned
90° about the rotor axis so that the beam lies along +x and the pod is near symmetric about y = 0; solves the half pod with
flow3d.py --craft in a full domain (no symmetry plane: the ESC sits to one side), unless a solve of exactly those surfaces is kept in sim/results/podflow_<key>
(keyed as bicopter/flow.py keys the craft's: surfaces, config, flow3d settings and SOLVE_VERSION). Writes OUT.json:

  body_share   the jet's push down on the bodies under the disk (beam, boss, motor, ESC) over the disk's thrust: what they cost
  duct_share   the duct's lift over the disk's thrust (the shroud's force up)
  walls        each body's force (N, the whole pod), the solve's folder, cells and thrust

The disk model (an actuator disk, configs/duct_v3.json's 3 N) gives the jet's speed and where it goes, not the blades' own
flow: the motor's hub under the blades is in the jet as a body, the blades' root losses are not modelled. A half domain mirrored
the ESC, which sits 3 mm off the middle, into two (body_share 0.114 against about 0.09 by its share of the blocked area), so the pod
is solved whole: about twice the cells and time.
"""
import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
SIM = HERE.parent
REPO = SIM.parent
sys.path[:0] = [str(SIM), str(HERE), str(REPO / "report"), str(REPO / "CAD/bicopter")]
import evidence  # noqa: E402
import params as P  # noqa: E402
import printable  # noqa: E402

CONFIG = SIM / "configs/duct_v3.json"
POD = REPO / "CAD/bicopter/tilt-pod/pod.json"
TURN = np.array([[0.0, -1.0, 0.0], [1.0, 0.0, 0.0], [0.0, 0.0, 1.0]])   # 90° about z: the pod's -y (towards the joint) to +x


def write_stl(path, tris, name):
    n = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-30)
    with open(path, "wb") as f:
        f.write(name.encode().ljust(80, b"\0") + np.uint32(len(tris)).tobytes())
        rec = np.zeros(len(tris), dtype=[("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")])
        rec["n"], rec["v"] = n, tris
        f.write(rec.tobytes())


def surfaces(out, chord=0.05):
    cmds = json.loads(POD.read_text())
    bodies = [c["params"]["body_name"] for c in cmds if "body_name" in c["params"]]
    written = []
    for b in bodies:
        t = printable.mesh(cmds, b, chord)
        if len(t):
            write_stl(out / f"{b}.stl", (t @ TURN.T) / 1000.0, b)
            written.append({"name": b, "part": "tilt-pod", "bodies": [b], "facets": len(t)})
    centre = [0.0, 0.0, sum(P.POD["prop_z"]) / 2 / 1000]
    meta = {"tool": "sim/bicopter/pod_foam.py", "side": "right", "full": True, "disk_share": 1.0, "surfaces": written,
            "disks": [{"placement": "pod", "centre_m": centre, "axis": [0, 0, 1], "radius_m": P.POD["prop_r"] / 1000,
                       "thickness_m": (P.POD["prop_z"][1] - P.POD["prop_z"][0]) / 1000}]}
    (out / "surfaces.json").write_text(json.dumps(meta, indent=1) + "\n")


def key(surf):
    import flow3d
    h = hashlib.sha256()
    for f in sorted(surf.iterdir()) + [CONFIG]:
        h.update(f.name.encode() + f.read_bytes())
    h.update(json.dumps([flow3d.DEFAULTS, flow3d.SOLVE_VERSION], sort_keys=True).encode())
    return h.hexdigest()[:12]


def solved(surf):
    out = SIM / "results" / f"podflow_{key(surf)}"
    if not (out / "summary.json").exists() or "mean" not in json.loads((out / "summary.json").read_text()):
        subprocess.run([sys.executable, str(SIM / "flow3d.py"), str(CONFIG), "--craft", str(surf), "--tag", out.name], cwd=SIM, check=True)
        (out / "surfaces").mkdir(exist_ok=True)
        for f in surf.iterdir():
            (out / "surfaces" / f.name).write_bytes(f.read_bytes())
    return out


def figures(out):
    """OUT/pod_flow.png: the air speed on the plane through the rotor's axis along the beam (y = 0), from the kept solve, which
    the plan's run made; and its .json record."""
    import flow
    import flow3d
    import foam
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as t:
        surf = Path(t)
        surfaces(surf)
        case_dir = solved(surf)
    summary = json.loads((case_dir / "summary.json").read_text())
    case = case_dir / "case"
    it, d = foam.times(case)[-1]
    M, U = flow3d.Mesh(case), foam.read_field(d / "U")
    cx, cy, cz = json.loads((case_dir / "surfaces/surfaces.json").read_text())["disks"][0]["centre_m"]
    a, z, speed, h = flow.plane(M, U, 1, cy)
    cuts = flow.walls(M, 1, cy, summary["flow3d"]["surfaces"].keys())
    png = out / "pod_flow.png"
    flow.draw(png, a, z, speed, h, cuts, False, ((-0.09, 0.09), (-0.16, 0.05)),
              "Air speed in hover through one pod, on the plane along its beam (the joint to the right)", [(cx, cz)])
    evidence.write(f"{png}.json", "sim/bicopter/pod_foam.py", [case_dir / "summary.json", case_dir / "surfaces/surfaces.json"],
                   solve=str(case_dir.relative_to(REPO)), cells=summary["cells"], iteration=it)
    print(png)


def main():
    if sys.argv[1:2] == ["figures"]:
        return figures(Path(sys.argv[2]))
    target = Path(sys.argv[1])
    with tempfile.TemporaryDirectory() as t:
        surf = Path(t)
        surfaces(surf)
        out = solved(surf)
    summ = json.loads((out / "summary.json").read_text())
    last = summ["saves"][-1]
    walls = {n: w["thrust_N"] for n, w in last["walls"].items()}
    disk = last["disk_thrust_N"]
    under = sum(v for n, v in walls.items() if n != "shroud")
    d = evidence.write(target, "sim/bicopter/pod_foam.py", body_share=-under / disk, duct_share=walls.get("shroud", 0.0) / disk,
                       walls_N=walls, disk_thrust_N=disk, total_thrust_N=summ["mean"]["total_thrust_N"]["mean"],
                       cells=summ["cells"], settled=summ.get("settled"), solve=str(out.relative_to(REPO)))
    print({k: v for k, v in d.items() if k != "inputs"})


if __name__ == "__main__":
    main()
