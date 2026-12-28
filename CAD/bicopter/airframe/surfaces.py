#!/usr/bin/env python3
"""The craft's surfaces for flow simulation (sim/flow3d.py): one STL per placement, in metres, in the CAD frame.

  airframe/surfaces.py DIR [--tilt DEG] [--side right|both] [--chord MM]

Writes DIR/<placement>.stl for the right side and the centre parts (--side right, for a half domain symmetric about
y = 0), or every placement (both), and DIR/surfaces.json: the files, each rotor's disk (centre, axis, radius, thickness,
in metres) and the inputs. The pods are turned to --tilt as airframe/check.py layout turns them. The propeller is not a
surface: the simulation puts an actuator disk where the blades turn (POD prop_z, prop_r). Bodies inside others (the Pi
in the enclosure, the servo in the block) are written too; the mesher keeps only what the air reaches.
"""
import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.append(str(HERE.parents[2] / "report"))
import cadcheck as cad  # noqa: E402
import params as P  # noqa: E402
import printable  # noqa: E402
from check import part_files, placement  # noqa: E402


def write_stl(path, tris, name):
    """Binary STL: tris (n, 3, 3) in metres."""
    n = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    n /= np.maximum(np.linalg.norm(n, axis=1), 1e-30)[:, None]
    rec = np.zeros(len(tris), dtype=[("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")])
    rec["n"], rec["v"] = n, tris
    with open(path, "wb") as f:
        f.write(name.encode()[:80].ljust(80, b" "))
        f.write(np.uint32(len(tris)).tobytes())
        f.write(rec.tobytes())


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("out", type=Path)
    ap.add_argument("--tilt", type=float, default=0.0)
    ap.add_argument("--side", choices=("right", "both"), default="right")
    ap.add_argument("--chord", type=float, default=0.05, help="mm; the mesh's chord tolerance")
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    files = part_files({})
    air = Path(files["tilt-pod"]).with_name("air.json")   # the pod's outside alone: the wires fill the channel in its arm, and neither is in pod.json's bodies
    if air.is_file():
        files["tilt-pod"] = air
    written, disks = [], []
    for part, places in P.PLACEMENTS.items():
        cmds = json.loads(Path(files[part]).read_text())
        bodies = cad.names(cmds)      # what is left once bodies are joined
        for name, zrot in places:
            if a.side == "right" and zrot != 0:
                continue
            M = np.array(placement(name, zrot, a.tilt), float)
            tris = [printable.mesh(cmds, b, a.chord) for b in bodies]
            T = np.concatenate([t for t in tris if len(t)])
            T = (T @ M[:, :3].T + M[:, 3]) / 1000.0
            write_stl(a.out / f"{name}.stl", T, name)
            written.append({"name": name, "part": part, "bodies": bodies, "facets": len(T)})
            if part == "tilt-pod":
                c = M @ np.array([0, 0, sum(P.POD["prop_z"]) / 2, 1.0])
                disks.append({"placement": name, "centre_m": (c / 1000).tolist(), "axis": M[:, 2].tolist(),
                              "radius_m": P.POD["prop_r"] / 1000, "thickness_m": (P.POD["prop_z"][1] - P.POD["prop_z"][0]) / 1000})
    meta = {"tool": "CAD/bicopter/airframe/surfaces.py", "tilt_deg": a.tilt, "side": a.side, "rotor_span_mm": P.rotor_span,
            "parts": {k: str(v) for k, v in files.items()}, "surfaces": written, "disks": disks}
    (a.out / "surfaces.json").write_text(json.dumps(meta, indent=1) + "\n")
    for w in written:
        print(f"{w['name']}: {w['facets']} facets")


if __name__ == "__main__":
    main()
