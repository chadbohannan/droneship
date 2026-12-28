#!/usr/bin/env python3
"""How the pod prints (report/printable.py): on the duct's rim, lip up, as params.PRINTS lays it, and the other way up for comparison.

  printing.py OUT [--figures DIR]

For each way up: the overhang past 45°, the thinnest wall, and the support it takes by a simple rule: columns straight down from every
overhang to the bed or to the part below, FILL of them solid. A slicer would place supports better. Not measured: how support comes away, the face it
leaves, warping, bridges and small holes. DIR/print_support.png: straight up from the bed, what needs support coloured by how tall it is.
"""
import argparse
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent), str(HERE.parent / "tilt-joint")]
sys.path.append(str(HERE.parents[2] / "report"))
import evidence  # noqa: E402
import params as P  # noqa: E402
import pod  # noqa: E402
import printable as R  # noqa: E402

FILL, GRID, SAMPLES = 0.15, 0.5, 4_000_000


def support(tri, down):
    """(x, y, height of the support column under each overhanging grid square), mm, in the print pose."""
    t = R.turn(tri, down)
    e1, e2 = t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]
    n = np.cross(e1, e2)
    area = np.linalg.norm(n, axis=1) / 2
    up = n[:, 2] / np.maximum(2 * area, 1e-30)
    rng = np.random.default_rng(0)
    k = rng.choice(len(t), SAMPLES, p=area / area.sum())
    u, v = rng.random((2, SAMPLES))
    u, v = np.where(u + v > 1, 1 - u, u), np.where(u + v > 1, 1 - v, v)
    p = t[k, 0] + u[:, None] * e1[k] + v[:, None] * e2[k]
    ij = np.floor((p[:, :2] - p[:, :2].min(0)) / GRID).astype(int)
    cells = tuple(ij.max(0) + 1)
    cell = np.ravel_multi_index(ij.T, cells)
    over = (up[k] < -np.sin(np.radians(R.OVERHANG))) & (p[:, 2] > R.LAYER)
    top, below = np.full(np.prod(cells), np.inf), np.zeros(np.prod(cells))
    np.minimum.at(top, cell[over], p[over, 2])                 # the lowest overhang in each square
    under = (up[k] > 0.05) & (p[:, 2] < top[cell] - 0.5) & np.isfinite(top[cell])
    np.maximum.at(below, cell[under], p[under, 2])             # the part's own surface under it, or the bed
    has = np.flatnonzero(np.isfinite(top))
    x, y = np.unravel_index(has, cells)
    return np.c_[(x + 0.5) * GRID + p[:, 0].min(), (y + 0.5) * GRID + p[:, 1].min(), top[has] - below[has]]


def one_way(tri, down):
    s = support(tri, down)
    return {**R.measure(tri, down), "support_g": float(s[:, 2].sum() * GRID ** 2 / 1000 * FILL * P.PRINT["density_g_cm3"]),
            "support_tallest_mm": float(s[:, 2].max())}, s


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("out")
    ap.add_argument("--figures")
    a = ap.parse_args()
    tri = R.mesh(pod.printed(), "pod")
    with ProcessPoolExecutor(2) as pool:
        down, up = pool.map(one_way, (tri, tri), ((0, 0, 1), (0, 0, -1)))
    d, kept = {"lip_down": down[0], "lip_up": up[0]}, up[1]
    evidence.write(a.out, "CAD/bicopter/tilt-pod/printing.py", support_fill=FILL, **d)
    print({k: (v["overhang_mm2"], v["support_g"], v["support_tallest_mm"], v["wall_min_mm"]) for k, v in d.items() if isinstance(v, dict)})
    if a.figures:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        Path(a.figures).mkdir(parents=True, exist_ok=True)
        t = R.turn(tri, (0, 0, -1)).mean(1)
        fig, ax = plt.subplots(figsize=(7.4, 7), dpi=130, layout="constrained")
        ax.plot(*t[::2, :2].T, ",", color="0.8")
        im = ax.scatter(kept[:, 0], kept[:, 1], c=kept[:, 2], s=2.2, marker="s", cmap="plasma_r", vmin=0, vmax=40, lw=0)
        ax.set(aspect="equal", xlabel="mm", ylabel="mm", title="Looking straight up from the bed, lip up: coloured where support is needed")
        fig.colorbar(im, ax=ax, label="height of the support under it, mm", shrink=0.8)
        fig.savefig(f"{a.figures}/print_support.png")
        evidence.write(f"{a.figures}/print_support.png.json", "CAD/bicopter/tilt-pod/printing.py")


if __name__ == "__main__":
    main()
