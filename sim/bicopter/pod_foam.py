#!/usr/bin/env python3
"""The jet's force on one tilt pod's own bodies in hover (OpenFOAM, sim/flow3d.py), for the pod's aerodynamic criterion.

    ./pod_foam.py OUT.json
    ./pod_foam.py figures DIR    # the air speed through the pod, from the kept solve

Writes the pod's surfaces (CAD/bicopter/tilt-pod/air.json, level, alone: no joint, bulkhead or sibling), one STL per body, turned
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
import cadcheck as cad  # noqa: E402
import printable  # noqa: E402

CONFIG = SIM / "configs/duct_v3.json"
POD = REPO / "CAD/bicopter/tilt-pod/air.json"      # the pod's outside: wire bores and hollows closed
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
    bodies = cad.names(cmds)      # what is left once bodies are joined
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
    inputs = [case_dir / "summary.json", case_dir / "surfaces/surfaces.json"]
    for name, make in (("pod_flow_across.png", across), ("pod_flow_below.png", below), ("pod_flow.gif", tracers)):
        make(out / name, M, U, summary, (cx, cy, cz))
        evidence.write(f"{out / name}.json", "sim/bicopter/pod_foam.py", inputs, solve=str(case_dir.relative_to(REPO)), cells=summary["cells"], iteration=it)
    print(png)


def across(png, M, U, summary, at):
    """The air speed on the plane through the rotor's axis across the arm."""
    import flow
    a, z, speed, h = flow.plane(M, U, 0, at[0])
    flow.draw(png, a, z, speed, h, flow.walls(M, 0, at[0], summary["flow3d"]["surfaces"].keys()), False, ((-0.09, 0.09), (-0.16, 0.05)),
              "Air speed in hover through one pod, on the plane across its arm", [(0.0, at[2])])


def below(png, M, U, summary, at, depths=(0.03, 0.06, 0.10)):
    """The jet seen from above at three depths under the tilt axis, with its middle marked: how far it has leaned towards the craft."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from scipy.interpolate import LinearNDInterpolator
    c, r, h = M.cell_centre, 0.09, np.cbrt(np.abs(M.volume))
    gx, gy = np.meshgrid(np.linspace(-r, r, 361), np.linspace(-r, r, 361))
    fig, axes = plt.subplots(1, len(depths), figsize=(11, 4.4), dpi=140, layout="constrained", sharey=True)
    for ax, d in zip(axes, depths):
        k = (np.abs(c[:, 2] + d) <= np.maximum(0.501 * h, 0.003)) & (np.hypot(c[:, 0], c[:, 1]) < 0.16)
        down = np.maximum(-U[k, 2], 0)
        push = M.volume[k] * down ** 2 * (np.hypot(c[k, 0], c[k, 1]) < 0.13)
        mid = float((push * c[k, 0]).sum() / push.sum())
        field = LinearNDInterpolator(c[k, :2], down)(gx, gy)
        im = ax.imshow(field, origin="lower", extent=(-90, 90, -90, 90), cmap="viridis", vmin=0, vmax=25, interpolation="bilinear")
        ax.add_patch(plt.Circle((0, 0), 51.5, fill=False, color="w", ls="--", lw=1.2))
        ax.plot(0, 0, "+", color="w", ms=12, mew=1.5)
        ax.plot(mid * 1000, 0, "o", color="#ff5a36", mec="w", ms=8)
        ax.set_title(f"{d * 1000:.0f} mm below the tilt axis\njet's middle {mid * 1000:+.1f} mm", fontsize=10)
        ax.set_xlabel("mm, the craft to the right")
    axes[0].set_ylabel("mm, fore and aft")
    fig.colorbar(im, ax=axes, label="air speed downwards, m/s", shrink=0.85)
    fig.suptitle("The jet from above. Dashed: the duct; white cross: the rotor's axis; red: the jet's middle", fontsize=10)
    fig.savefig(png)
    plt.close(fig)


def tracers(gif, M, U, summary, at, seeds=650, frames=30, period=0.006, box=(-0.09, 0.09, -0.16, 0.07)):
    """A clip of specks carried by the solved air through the whole pod, seen from the side and slowed down, over the air speed on the plane
    along the arm. Air from beside the arm fills in below it, so the paths are followed in three dimensions. The solution is steady: the clip
    shows where the air goes, not swirls that come and go."""
    import flow
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.collections import LineCollection
    from PIL import Image
    from scipy import ndimage
    from scipy.interpolate import LinearNDInterpolator
    from scipy.spatial import cKDTree
    c, (x0, x1, z0, z1) = M.cell_centre, box
    a, z, speed, h = flow.plane(M, U, 1, at[1])
    k = (a > x0 - 0.05) & (a < x1 + 0.05) & (z > z0 - 0.05) & (z < z1 + 0.05)
    gx, gz = np.meshgrid(np.arange(x0, x1, 0.0005), np.arange(z0, z1, 0.0005))
    back = LinearNDInterpolator(np.c_[a[k], z[k]], speed[k])(gx, gz)
    cuts = flow.walls(M, 1, at[1], summary["flow3d"]["surfaces"].keys())
    wall = np.zeros(gx.shape, bool)
    for w in cuts.values():
        for t in np.linspace(0, 1, 9):
            p = w[:, 0] * (1 - t) + w[:, 1] * t
            i, j = np.round((p[:, 1] - z0) / 0.0005).astype(int), np.round((p[:, 0] - x0) / 0.0005).astype(int)
            ok = (i >= 0) & (i < wall.shape[0]) & (j >= 0) & (j < wall.shape[1])
            wall[i[ok], j[ok]] = True
    dist, near = cKDTree(np.c_[a[k], z[k]]).query(np.c_[gx.ravel(), gz.ravel()], p=np.inf)
    air = (dist <= 0.75 * h[k][near]).reshape(gx.shape)
    back[ndimage.binary_fill_holes(ndimage.binary_dilation(wall)) & ~air] = np.nan
    around = (np.abs(c[:, 0]) < 0.12) & (np.abs(c[:, 1]) < 0.12) & (c[:, 2] > z0 - 0.03) & (c[:, 2] < z1 + 0.03)
    tree, v = cKDTree(c[around]), U[around]

    def vel(q):
        d, i = tree.query(q, k=4)
        w = 1 / np.maximum(d, 1e-6) ** 2
        return (v[i] * w[..., None]).sum(1) / w.sum(1)[:, None]

    rng, sub = np.random.default_rng(1), 6
    step = period / frames / sub
    r, th = 0.105 * np.sqrt(rng.uniform(0, 1, seeds)), rng.uniform(0, 2 * np.pi, seeds)
    q = np.c_[r * np.cos(th), r * np.sin(th), np.full(seeds, 0.068)]
    path = [q]                                                 # the flow is steady, so one path serves every speck that starts there
    for _ in range(int(0.030 / step)):
        q = q + step * vel(q + 0.5 * step * vel(q))
        path.append(q)
    path = np.array(path)[..., [0, 2]] * 1000
    phase, tail, shots = rng.uniform(0, 1, seeds), 5, []
    for f in range(frames):
        fig, ax = plt.subplots(figsize=(7.2, 7.8), dpi=90, layout="constrained")
        ax.set_facecolor("#c8c8c8")
        im = ax.imshow(back, origin="lower", extent=(x0 * 1000, x1 * 1000, z0 * 1000, z1 * 1000), cmap="viridis", vmin=0, vmax=28)
        lines = []
        for s in range(seeds):
            for i in np.arange((phase[s] + f / frames) * frames * sub, len(path) - 1, frames * sub).astype(int):
                seg = path[max(i - tail, 0):i + 1, s]
                if len(seg) > 1 and np.ptp(seg, axis=0).max() > 0.05:
                    lines.append(seg)
        ax.add_collection(LineCollection(lines, colors="w", linewidths=1.3, capstyle="round", alpha=0.9))
        for w in cuts.values():
            ax.add_collection(LineCollection(w * 1000, colors="k", linewidths=1.0))
        ax.plot([(at[0] - 0.0505) * 1000, (at[0] + 0.0505) * 1000], [at[2] * 1000] * 2, color="#ff5a36", ls="--", lw=1.4)
        ax.set(xlim=(x0 * 1000, x1 * 1000), ylim=(z0 * 1000, z1 * 1000), xlabel="mm, the craft to the right", ylabel="height, mm")
        ax.set_title(f"Where the air goes in hover, from the side; slowed {0.08 * frames / period:.0f} times\ncolours: speed on the plane along the arm; red: the rotor", fontsize=10)
        fig.colorbar(im, ax=ax, label="air speed, m/s", shrink=0.6)
        fig.canvas.draw()
        shots.append(Image.fromarray(np.asarray(fig.canvas.buffer_rgba())[..., :3].copy()))
        plt.close(fig)
    pal = shots[0].quantize(200)
    shots = [s.quantize(palette=pal, dither=0) for s in shots]
    shots[0].save(gif, save_all=True, append_images=shots[1:], duration=80, loop=0)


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
