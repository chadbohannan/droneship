#!/usr/bin/env python3
"""Pictures of the simulated airflow round the whole craft in hover, for the report (OpenFOAM, sim/flow3d.py).

    ./flow.py figures OUT        # "figures": the plan's word for a step that only draws, left out of trials, faults and ranges

Writes the craft's surfaces (CAD/bicopter/airframe/surfaces.py, right half, pods level), and solves the half craft with
flow3d.py --craft unless a solve of exactly those surfaces, disks and flow code is already in sim/results/craftflow_<key>
(the key hashes them, the config and flow3d's settings and SOLVE_VERSION), so the solve, about two hours on 12 cores, runs again only when the craft's shape changes. Then it
draws the air speed on two planes from the last save:

  OUT/flow_end.png   the plane through both rotor axes, end-on (the right half mirrored about the craft's middle)
  OUT/flow_side.png  the plane through the right rotor's axis, along the tilt axis

each with a .json record: the solve's folder, thrust, disk power and the body's force. The disk model (actuator disks,
3 N each, configs/duct_v3.json) underpredicts a flared duct's thrust: read the pictures for where the jets go and what
they meet, not for absolute speeds.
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
sys.path.append(str(SIM))
sys.path.append(str(REPO / "report"))
sys.path.append(str(REPO / "CAD/bicopter"))
import evidence  # noqa: E402
import params as P  # noqa: E402,F401  (loaded so that the record names the design it drew)

CONFIG = SIM / "configs/duct_v3.json"
VIEW_M = {"end": ((-0.30, 0.30), (-0.55, 0.12)), "side": ((-0.20, 0.20), (-0.55, 0.12))}   # (across, z) limits of each picture


def key(surf):
    """A hash of what decides the solve: every surface file, the disks and inputs (surfaces.json), the config, the solver's
    settings (flow3d.DEFAULTS) and flow3d.SOLVE_VERSION, which flow3d.py raises when it changes how a case is meshed or
    solved. Edits to the Python that only read or draw a solve leave it, so they never solve the same craft again."""
    import flow3d
    h = hashlib.sha256()
    for f in sorted(surf.iterdir()) + [CONFIG]:
        h.update(f.name.encode() + f.read_bytes())
    h.update(json.dumps([flow3d.DEFAULTS, flow3d.SOLVE_VERSION], sort_keys=True).encode())
    return h.hexdigest()[:12]


def solved(surf):
    """The folder of the solve of these surfaces, solving them first if no finished one is kept."""
    tag = f"craftflow_{key(surf)}"
    out = SIM / "results" / tag
    if not (out / "summary.json").exists() or "mean" not in json.loads((out / "summary.json").read_text()):
        subprocess.run([sys.executable, str(SIM / "flow3d.py"), str(CONFIG), "--craft", str(surf), "--tag", tag], cwd=SIM, check=True)
        (out / "surfaces").mkdir(exist_ok=True)
        for f in surf.iterdir():
            (out / "surfaces" / f.name).write_bytes(f.read_bytes())
    return out


def plane(M, U, axis, at):
    """Cells cut by the plane `axis` = `at` (0 x, 1 y): their two in-plane coordinates (the other horizontal, z), air speed and size."""
    c, h = M.cell_centre, np.cbrt(np.abs(M.volume))
    cut = np.abs(c[:, axis] - at) <= 0.501 * h               # a plane on the faces between cells takes those on both sides
    other = 1 - axis
    return c[cut, other], c[cut, 2], np.linalg.norm(U[cut], axis=1), h[cut]


def walls(M, axis, at, names):
    """Where the plane `axis` = `at` cuts the wall faces of each named patch, as segments in the plane's coordinates (the other
    horizontal, z): the parts exactly as the solver had them, cell faces and all. {name: array (n, 2, 2)}."""
    other, out = 1 - axis, {}
    for name in names:
        f = np.arange(*M.patch(name).indices(len(M.face_sizes)))
        size, start = M.face_sizes[f], M.face_start[f]
        pts = [[] for _ in f]
        for k in range(size.max()):                         # each edge of each face: where it crosses the plane
            on = size > k
            i = np.nonzero(on)[0]
            p = M.points[M.face_points[start[i] + k]]
            q = M.points[M.face_points[start[i] + (k + 1) % size[i]]]
            dp, dq = p[:, axis] - at, q[:, axis] - at
            x = np.nonzero((dp < 0) != (dq < 0))[0]
            hit = p[x] + (q[x] - p[x]) * (dp[x] / (dp[x] - dq[x]))[:, None]
            for j, h in zip(i[x], hit):
                pts[j].append((h[other], h[2]))
        out[name] = np.array([p[:2] for p in pts if len(p) >= 2]).reshape(-1, 2, 2)
    return out


def draw(png, a, z, speed, h, cuts, mirror, limits, title, disks):
    """Air speed on a 0.5 mm grid: a grid point is air only if it lies inside a cell the plane cuts (the nearest cell centre,
    by the larger of the two offsets, within 0.75 of that cell's size), and a gap in the cells is shown as a part only inside a closed outline
    of meshed wall, so a solid shows however thin it is and open air is never blanked. Over it, the walls' cut faces (`cuts`) in black."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.collections import LineCollection
    from scipy import ndimage
    from scipy.interpolate import LinearNDInterpolator
    from scipy.spatial import cKDTree
    if mirror:
        a, z, speed, h = np.concatenate([a, -a]), np.concatenate([z, z]), np.concatenate([speed, speed]), np.concatenate([h, h])
        cuts = {n: np.concatenate([c, c * [-1, 1]]) for n, c in cuts.items()}
    (x0, x1), (z0, z1) = limits
    keep = (a > x0 - 0.06) & (a < x1 + 0.06) & (z > z0 - 0.06) & (z < z1 + 0.06)
    a, z, speed, h = a[keep], z[keep], speed[keep], h[keep]
    _, once = np.unique(np.round(np.c_[a, z], 7), axis=0, return_index=True)   # mirroring repeats the cells on the middle plane
    a, z, speed, h = a[once], z[once], speed[once], h[once]
    gx, gz = np.meshgrid(np.arange(x0, x1, 0.0005), np.arange(z0, z1, 0.0005))
    dist, near = cKDTree(np.c_[a, z]).query(np.c_[gx.ravel(), gz.ravel()], p=np.inf)
    air = (dist <= 0.75 * h[near]).reshape(gx.shape)   # within its cell, with room for the gaps where cell sizes change; the middle of a 1 mm wall (0.39 mm cells) is still solid
    field = LinearNDInterpolator(np.c_[a, z], speed)(gx, gz)
    wall = np.zeros_like(air)                                # the walls' cut faces, marked on the grid
    for c in cuts.values():
        for t in np.linspace(0, 1, 9):
            pt = c[:, 0] * (1 - t) + c[:, 1] * t
            i, j = np.round((pt[:, 1] - z0) / 0.0005).astype(int), np.round((pt[:, 0] - x0) / 0.0005).astype(int)
            ok = (i >= 0) & (i < air.shape[0]) & (j >= 0) & (j < air.shape[1])
            wall[i[ok], j[ok]] = True
    wall = ndimage.binary_dilation(wall, iterations=1)
    solid = ndimage.binary_fill_holes(wall) & ~air           # a part: no cells, and inside a closed outline of meshed wall;
                                                             # any other gap is where cell sizes change, and is air
    field[solid | np.isnan(field)] = np.nan
    fig, ax = plt.subplots(figsize=(10, 7), dpi=140)
    top = float(np.nanpercentile(field, 99.5))
    cmap = plt.get_cmap("viridis").copy()
    cmap.set_bad("#c8c8c8")
    m = ax.imshow(field, origin="lower", extent=(x0 * 1000, x1 * 1000, z0 * 1000, z1 * 1000), cmap=cmap, vmin=0, vmax=top,
                  interpolation="nearest")
    fig.colorbar(m, ax=ax, label="air speed, m/s", extend="max")
    for c in cuts.values():
        ax.add_collection(LineCollection(c * 1000, colors="k", linewidths=1.0))
    for d in disks:
        ax.plot([d[0] * 1000 - 50.5, d[0] * 1000 + 50.5], [d[1] * 1000] * 2, color="w", lw=1.5, ls="--")
    ax.set_xlim(x0 * 1000, x1 * 1000)
    ax.set_ylim(z0 * 1000, z1 * 1000)
    ax.set_xlabel("mm")
    ax.set_ylabel("height, mm")
    ax.set_title(title + "\nblack: the walls as meshed; grey: inside a part; dashed: rotor disk", fontsize=10)
    fig.tight_layout()
    fig.savefig(png)
    plt.close(fig)


def main():
    if sys.argv[1:2] != ["figures"] or len(sys.argv) != 3:
        sys.exit(__doc__)
    out = Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        surf = Path(tmp) / "surfaces"
        subprocess.run([sys.executable, str(REPO / "CAD/bicopter/airframe/surfaces.py"), str(surf), "--side", "right"], check=True)
        case_dir = solved(surf)
    import flow3d
    import foam
    summary = json.loads((case_dir / "summary.json").read_text())
    case = case_dir / "case"
    t, d = foam.times(case)[-1]
    U = foam.read_field(d / "U")
    M = flow3d.Mesh(case)
    disks = json.loads((case_dir / "surfaces/surfaces.json").read_text())["disks"]
    cx, cy, cz = disks[0]["centre_m"]
    mean = summary["mean"]
    shown = {"solve": str(case_dir.relative_to(REPO)), "cells": summary["cells"], "iteration": t,
             "disk_thrust_N": summary["config"]["thrust_N"], "power_W": mean["power_W"]["mean"],
             "total_thrust_N": mean["total_thrust_N"]["mean"]}
    inputs = [case_dir / "summary.json", case_dir / "surfaces/surfaces.json"]
    for name, axis, at, mirror, title, ds in (
            ("end", 0, cx, True, "Air speed in hover, end-on, on the plane through both rotor axes",
             [(cy, cz), (-cy, cz)]),
            ("side", 1, cy, False, "Air speed in hover along the tilt axis, on the plane through the right rotor's axis",
             [(cx, cz)])):
        a, z, speed, h = plane(M, U, axis, at)
        cuts = walls(M, axis, at, json.loads(json.dumps(summary["flow3d"]["surfaces"])).keys())
        png = out / f"flow_{name}.png"
        draw(png, a, z, speed, h, cuts, mirror, VIEW_M[name], title, ds)
        evidence.write(f"{png}.json", "sim/bicopter/flow.py", inputs, plane=name, at_m=at, **shown)
        print(png, shown)


if __name__ == "__main__":
    main()
