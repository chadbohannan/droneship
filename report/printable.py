"""Can a printed part be printed as it is laid on the bed? Measures of one solid body, for any craft.

    import printable
    tri = printable.mesh(cmds, "pod")                     # triangles (n, 3, 3), mm, from SolidCraft
    printable.measure(tri, down=(0, 0, -1))               # {fits, footprint_mm, overhang_mm2, wall_mm, pieces, ...}

`down` is the direction, in the script's frame, that faces the bed. The part is turned so that it points to -z and
stands on z = 0, then:

  footprint_mm, height_mm  its size on the bed, turned about z to the angle that fits best (1° steps)
  fits                     whether it fits BED (x, y, z) at that angle
  overhang_mm2             area facing down more steeply than OVERHANG from the vertical, above the first layer:
                           what needs support or a bridge. overhang_flat_mm2 is the part of it that faces straight down,
                           overhang_patch_mm2 the largest piece of it in one patch (holes' tops are many small ones)
  wall_mm                  wall thickness: from points spread evenly over the surface, the distance inward to the
                           other side. wall_min_mm is its WALL_PERCENTILE (a few facets at corners read short);
                           thin_mm2 the area thinner than THIN by more than the mesh can tell (2 CHORD: facets of a
                           curved wall stand inside the true surface on both sides)
  pieces                   separate solids in the mesh: a printed part should be one

Not measured: small holes and slots (whether the printer resolves them), bridges' lengths, warping, how support would
come away. Units: mm and degrees.
"""
import math
import tempfile
from pathlib import Path

import numpy as np

import cadcheck as cad

BED = (220.0, 220.0, 250.0)   # print volume, x y z (owner's assumption, 2026-12-18)
OVERHANG = 45.0               # steepest overhang from the vertical printed without support
LAYER = 0.2                   # faces below this height lie on the bed
THIN = 0.8                    # two lines of a 0.4 mm nozzle
WALL_PERCENTILE = 2.0
SAMPLES = 3000
CHORD = 0.02                  # mesh's chord tolerance, mm


def mesh(cmds, body, chord=CHORD):
    """The body's triangles, (n, 3, 3) in mm, as the commands leave it."""
    with tempfile.TemporaryDirectory() as t:
        f = Path(t) / "body.stl"
        cad.run([*cmds, cad.cmd("file.export_stl", path=str(f), bodies=[body], chord=chord)])
        return read_stl(f.read_bytes())


def read_stl(data):
    n = int(np.frombuffer(data, np.uint32, 1, 80)[0])
    rec = np.frombuffer(data, np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")]), n, 84)
    return rec["v"].astype(float)


def turn(tri, down):
    """Rotate so that `down` points to -z, and stand the part on z = 0."""
    d = np.asarray(down, float) / np.linalg.norm(down)
    t = np.array([0.0, 0.0, -1.0])
    v, c = np.cross(d, t), float(d @ t)
    if c < -1 + 1e-12:
        r = np.diag([1.0, -1.0, -1.0])
    else:
        k = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
        r = np.eye(3) + k + k @ k / (1 + c)
    p = tri @ r.T
    return p - [0, 0, p[..., 2].min()]


def normals(tri):
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    a = np.linalg.norm(n, axis=1)
    return n / np.where(a > 0, a, 1)[:, None], a / 2


def footprint(tri, bed=BED):
    """(x, y) on the bed at the best turn about z, the turn in degrees, and whether it fits."""
    xy = tri.reshape(-1, 3)[:, :2]
    xy = xy[np.unique(np.round(xy, 3), axis=0, return_index=True)[1]]
    best = None
    for deg in range(90):
        a = math.radians(deg)
        q = xy @ np.array([[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]])
        ex, ey = np.ptp(q, axis=0)
        use = min(max(ex / bed[0], ey / bed[1]), max(ey / bed[0], ex / bed[1]))
        if best is None or use < best[0]:
            best = use, (float(max(ex, ey)), float(min(ex, ey))), deg
    return best[1], best[2], best[0] <= 1


def facing_down(tri, steepest=OVERHANG):
    """(overhanging, facing straight down, area) per triangle, above the first layer."""
    n, a = normals(tri)
    above = tri[..., 2].min(axis=1) > LAYER
    return above & (n[:, 2] < -math.sin(math.radians(90 - steepest))), above & (n[:, 2] < -math.cos(math.radians(1))), a


def overhang(tri):
    """(overhang area, of it facing straight down, largest patch of it), mm²."""
    down, flat, a = facing_down(tri)
    lab = shells(tri[down])
    patch = max(np.bincount(np.unique(lab, return_inverse=True)[1], a[down]), default=0.0)
    return float(a[down].sum()), float(a[flat].sum()), float(patch)


def shells(tri):
    """A label for each triangle: triangles that share a corner, directly or through others, share a label."""
    if not len(tri):
        return np.zeros(0, int)
    _, idx = np.unique(np.round(tri.reshape(-1, 3), 4), axis=0, return_inverse=True)
    idx = idx.reshape(-1, 3)
    parent = np.arange(idx.max() + 1)

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    for a, b, c in idx:
        ra, rb, rc = root(a), root(b), root(c)
        parent[rb] = ra
        parent[root(rc)] = ra
    return np.array([root(a) for a in idx[:, 0]])


def pieces(tri):
    return len(set(shells(tri)))


def walls(tri, samples=SAMPLES, seed=0):
    """Thickness inward from points spread over the surface by area: (thickness, area each stands for)."""
    n, a = normals(tri)
    rng = np.random.default_rng(seed)
    pick = rng.choice(len(tri), samples, p=a / a.sum())
    u, v = rng.random((2, samples))
    flip = u + v > 1
    u, v = np.where(flip, 1 - u, u), np.where(flip, 1 - v, v)
    o = tri[pick, 0] + u[:, None] * (tri[pick, 1] - tri[pick, 0]) + v[:, None] * (tri[pick, 2] - tri[pick, 0])
    d = -n[pick]
    o = o + d * 1e-4
    e1, e2, p0 = tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0], tri[:, 0]
    out = np.full(samples, np.inf)
    for s in range(0, samples, 64):
        dd, oo = d[s:s + 64, None], o[s:s + 64, None]
        h = np.cross(dd, e2)
        det = (e1 * h).sum(-1)
        ok = np.abs(det) > 1e-12
        f = np.where(ok, 1 / np.where(ok, det, 1), 0)
        w = oo - p0
        uu = f * (w * h).sum(-1)
        q = np.cross(w, e1)
        vv = f * (dd * q).sum(-1)
        t = f * (e2 * q).sum(-1)
        hit = ok & (uu >= 0) & (vv >= 0) & (uu + vv <= 1) & (t > 1e-6)
        out[s:s + 64] = np.where(hit, t, np.inf).min(1)
    keep = np.isfinite(out)
    return out[keep], a.sum() / samples


def measure(tri, down=(0, 0, -1), bed=BED):
    tri = turn(tri, down)
    (fx, fy), deg, fits = footprint(tri, bed)
    height = float(tri[..., 2].max())
    over, flat, patch = overhang(tri)
    t, each = walls(tri)
    return {"fits": bool(fits and height <= bed[2]), "footprint_mm": [round(fx, 2), round(fy, 2)], "height_mm": round(height, 2),
            "turn_deg": deg, "bed_mm": list(bed), "overhang_mm2": round(over, 1), "overhang_flat_mm2": round(flat, 1),
            "overhang_patch_mm2": round(patch, 1),
            "wall_min_mm": round(float(np.percentile(t, WALL_PERCENTILE)), 3), "thin_mm2": round(float((t < THIN - 2 * CHORD).sum() * each), 1),
            "pieces": pieces(tri), "triangles": len(tri)}


def best_down(tri):
    """{axis: overhang_mm2} for the six axis directions as the side on the bed: which way would need least support."""
    axes = {"-z": (0, 0, -1), "+z": (0, 0, 1), "-x": (-1, 0, 0), "+x": (1, 0, 0), "-y": (0, -1, 0), "+y": (0, 1, 0)}
    return {k: round(overhang(turn(tri, d))[0], 1) for k, d in axes.items()}


def figure(out, tri, down=(0, 0, -1), title=""):
    """The part in its print pose, the bed at z = 0, overhang shaded orange and the straight-down part red."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from mpl_toolkits.mplot3d.art3d import Poly3DCollection
    tri = turn(tri, down)
    over, flat, _ = facing_down(tri)
    n, _ = normals(tri)
    shade = 0.55 + 0.35 * np.clip(n @ np.array([0.3, -0.5, 0.8]) / np.linalg.norm([0.3, -0.5, 0.8]), -1, 1)
    colour = np.repeat(shade[:, None], 3, 1) * [0.75, 0.8, 0.88]
    colour[over], colour[flat] = [1.0, 0.6, 0.15], [0.85, 0.15, 0.1]
    fig = plt.figure(figsize=(5, 4.2), dpi=110)
    ax = fig.add_subplot(projection="3d", computed_zorder=False)
    lo, hi = tri.reshape(-1, 3).min(0), tri.reshape(-1, 3).max(0)
    ax.add_collection3d(Poly3DCollection(tri, facecolors=colour, linewidths=0))
    ax.set(xlim=(lo[0], hi[0]), ylim=(lo[1], hi[1]), zlim=(0, hi[2]), xlabel="x, mm", ylabel="y, mm", zlabel="z, mm")
    ax.set_box_aspect(hi - [lo[0], lo[1], 0])
    ax.view_init(elev=-25, azim=-55)
    ax.set_title(title or "print pose, seen from below", fontsize=9)
    fig.text(0.02, 0.02, f"orange: overhang past {OVERHANG:.0f}°   red: facing straight down   bed: z = 0", fontsize=7)
    fig.savefig(out, bbox_inches="tight")
    plt.close(fig)
