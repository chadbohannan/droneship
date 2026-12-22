"""Linear static FEM of a printed part: geometry -> mesh -> CalculiX -> fields, metrics, figures.

Two meshes:
- voxel (default): a grid of 8-node hexahedra (C3D8I, incompatible modes, good in bending) built by
  ray-casting an STL along z. It tolerates the sliver and grazing faces that OpenSCAD STLs often
  contain, which break tetrahedral meshers. Surfaces are stair-stepped, so nodal peak stresses at
  steps and constraints are mesh-dependent; use the sphere-averaged peak from m_stress.
- tet: 10-node tetrahedra (C3D10) from a STEP file, meshed by Gmsh with high-order optimization.
  Surfaces follow the CAD geometry, so stresses converge with element size.

Units: mm, N, MPa.
"""
import os
import sys
import time
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
import jobs  # noqa: E402

SOLVE_GB = float(os.environ.get("DRONESHIP_SOLVE_GB") or 2.5)   # memory of the largest solve (frame FEM), with a margin: the scheduler's share
MESH_GB = 1.0


# ---------------------------------------------------------------- STL and voxels

def read_stl(path):
    """Triangles as an (n, 3, 3) array from an ASCII or binary STL."""
    data = Path(path).read_bytes()
    if data[:5] == b"solid" and b"facet" in data[:400]:
        v = [line.split()[1:4] for line in data.decode().splitlines() if line.strip().startswith("vertex")]
        return np.array(v, dtype=float).reshape(-1, 3, 3)
    n = int(np.frombuffer(data[80:84], dtype=np.uint32)[0])
    rec = np.frombuffer(data[84:84 + 50 * n], dtype=np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")]))
    return rec["v"].astype(float)


def geometry_hash(stl):
    """sha256 of the triangle set, independent of the order OpenSCAD writes triangles in."""
    import hashlib
    t = np.round(read_stl(stl), 4) + 0.0  # + 0.0 turns -0.0 into 0.0
    key = t[:, :, 0] * 1e12 + t[:, :, 1] * 1e6 + t[:, :, 2]
    first = np.argmin(key, axis=1)  # rotate each triangle to start at its smallest vertex; keeps orientation
    t = np.stack([np.roll(tri, -k, axis=0) for tri, k in zip(t, first)])
    flat = t.reshape(len(t), 9)
    flat = flat[np.lexsort(flat.T[::-1])]
    return hashlib.sha256(flat.tobytes()).hexdigest()


def voxelize(tris, pitch):
    """Boolean occupancy grid and its origin. Cell (i, j, k) spans origin + pitch * [i, i+1)."""
    lo = np.floor(tris.reshape(-1, 3).min(0) / pitch - 1) * pitch  # grid planes on multiples of pitch
    hi = tris.reshape(-1, 3).max(0) + pitch
    shape = np.ceil((hi - lo) / pitch).astype(int)
    # ray x, y at cell centres, nudged off the grid so rays do not pass through edges exactly
    xs = lo[0] + (np.arange(shape[0]) + 0.5) * pitch + 1.234e-4
    ys = lo[1] + (np.arange(shape[1]) + 0.5) * pitch + 2.345e-4
    zc = lo[2] + (np.arange(shape[2]) + 0.5) * pitch
    hits = [[[] for _ in range(shape[1])] for _ in range(shape[0])]
    for t in tris:
        (x0, y0, z0), (x1, y1, z1), (x2, y2, z2) = t
        i0, i1 = np.searchsorted(xs, [min(x0, x1, x2), max(x0, x1, x2)])
        j0, j1 = np.searchsorted(ys, [min(y0, y1, y2), max(y0, y1, y2)])
        if i0 == i1 or j0 == j1:
            continue
        den = (y1 - y2) * (x0 - x2) + (x2 - x1) * (y0 - y2)
        if abs(den) < 1e-14:
            continue  # triangle seen edge-on from z
        X, Y = np.meshgrid(xs[i0:i1], ys[j0:j1], indexing="ij")
        a = ((y1 - y2) * (X - x2) + (x2 - x1) * (Y - y2)) / den
        b = ((y2 - y0) * (X - x2) + (x0 - x2) * (Y - y2)) / den
        c = 1 - a - b
        inside = (a >= 0) & (b >= 0) & (c >= 0)
        Z = a * z0 + b * z1 + c * z2
        for ii, jj in zip(*np.nonzero(inside)):
            hits[i0 + ii][j0 + jj].append(Z[ii, jj])
    occ = np.zeros(shape, dtype=bool)
    for i in range(shape[0]):
        for j in range(shape[1]):
            h = np.sort(hits[i][j])
            if len(h) % 2:
                h = h[:-1]  # odd crossing count from a defect: drop the last
            for z_in, z_out in zip(h[0::2], h[1::2]):
                occ[i, j] |= (zc > z_in) & (zc < z_out)
    return largest_component(occ), lo


def largest_component(occ):
    """Keep the largest face-connected set of cells (drops slivers and specks)."""
    lab = np.zeros(occ.shape, dtype=np.int32)
    sizes = []
    for seed in zip(*np.nonzero(occ)):
        if lab[seed]:
            continue
        n = len(sizes) + 1
        stack, lab[seed], count = [seed], n, 0
        while stack:
            i, j, k = stack.pop()
            count += 1
            for di, dj, dk in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)):
                a, b, c = i + di, j + dj, k + dk
                if 0 <= a < occ.shape[0] and 0 <= b < occ.shape[1] and 0 <= c < occ.shape[2] \
                        and occ[a, b, c] and not lab[a, b, c]:
                    lab[a, b, c] = n
                    stack.append((a, b, c))
        sizes.append(count)
    return lab == (int(np.argmax(sizes)) + 1)


def hex_mesh(occ, origin, pitch):
    """Nodes (n, 3) and C3D8 connectivity (m, 8), both 0-based."""
    cells = np.argwhere(occ)
    corners = np.array([(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)])
    ijk = (cells[:, None, :] + corners[None]).reshape(-1, 3)
    uniq, inv = np.unique(ijk, axis=0, return_inverse=True)
    return origin + uniq * pitch, inv.reshape(-1, 8)


def tet_mesh(step, size, work):
    """Nodes (n, 3) and C3D10 connectivity (m, 10), both 0-based, meshed from STEP by Gmsh."""
    inp = Path(work) / "gmsh.inp"
    log = jobs.run(["gmsh", str(step), "-3", "-order", "2", "-clmax", str(size), "-optimize_ho",
                    "-format", "inp", "-o", str(inp)], kind="solve", mem_gb=MESH_GB)
    (Path(work) / "gmsh.log").write_text(log.stdout + log.stderr)
    if log.returncode or not inp.exists():
        raise RuntimeError(f"gmsh failed, see {Path(work) / 'gmsh.log'}")
    ids, xyz, tets, block = [], [], [], None
    for line in inp.read_text().splitlines():
        if line.startswith("*"):
            block = "node" if line.upper().startswith("*NODE") else \
                    "tet" if line.upper().startswith("*ELEMENT") and "C3D10" in line.upper() else None
        elif block == "node":
            f = line.split(",")
            ids.append(int(f[0])); xyz.append([float(v) for v in f[1:4]])
        elif block == "tet":
            tets.append([int(v) for v in line.split(",")[1:11]])
    inp.unlink()
    ids, xyz, tets = np.array(ids), np.array(xyz), np.array(tets)
    used = np.unique(tets)  # drop nodes no tetrahedron uses
    remap = np.full(ids.max() + 1, -1)
    remap[used] = np.arange(len(used))
    pos = np.full(ids.max() + 1, -1)
    pos[ids] = np.arange(len(ids))
    return xyz[pos[used]], remap[tets]


def tet_volume(nodes, elems):
    a, b, c, d = (nodes[elems[:, k]] for k in range(4))
    return float(np.abs(np.einsum("ij,ij->i", b - a, np.cross(c - a, d - a))).sum() / 6)


def boundary_faces(elems):
    """Exterior faces (k, 4 for hexahedra or 3 for tetrahedra, corner nodes) and the element each belongs to."""
    if elems.shape[1] == 8:
        fidx = np.array([(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)])
    else:
        fidx = np.array([(0, 2, 1), (0, 1, 3), (1, 2, 3), (0, 3, 2)])
    faces = elems[:, fidx].reshape(-1, fidx.shape[1])
    key = np.sort(faces, axis=1)
    _, inv, counts = np.unique(key, axis=0, return_inverse=True, return_counts=True)
    keep = counts[inv.ravel()] == 1
    return faces[keep], np.repeat(np.arange(len(elems)), len(fidx))[keep]


# ---------------------------------------------------------------- loads and constraints

def select(nodes, spec):
    """Node indices for a selector: {"cylinder": [x, y, r], "z": [z0, z1]}, axis along z; "r_min" leaves out the
    inside. With "axis": "x" or "y", the centre is given in the other two coordinates, in order, and "along"
    replaces "z"."""
    k = "xyz".index(spec.get("axis", "z"))
    a, b = (i for i in range(3) if i != k)
    x, y, r = spec["cylinder"]
    z0, z1 = spec.get("along", spec.get("z", [-1e9, 1e9]))
    d = np.hypot(nodes[:, a] - x, nodes[:, b] - y)
    return np.nonzero((d <= r) & (d >= spec.get("r_min", 0)) & (nodes[:, k] >= z0 - 1e-6) & (nodes[:, k] <= z1 + 1e-6))[0]


def nodal_loads(nodes, load):
    """Spread a force and a torque about a z axis evenly over the selected nodes. A list of loads is summed."""
    if isinstance(load, list):
        parts = [nodal_loads(nodes, one) for one in load]
        if any(not len(i) for i, _ in parts):
            raise ValueError("a load in the list matched no nodes")
        idx, inv = np.unique(np.concatenate([i for i, _ in parts]), return_inverse=True)
        f = np.zeros((len(idx), 3))
        np.add.at(f, inv, np.concatenate([x for _, x in parts]))
        return idx, f
    idx = np.unique(np.concatenate([select(nodes, s) for s in load["nodes"]]))
    f = np.zeros((len(idx), 3))
    f[:] = np.array(load.get("force_N", [0, 0, 0])) / len(idx)
    if load.get("torque_Nmm"):
        # tangential forces with zero net force and the requested moment about the axis
        cx, cy = load["torque_axis_xy"]
        rel = nodes[idx, :2] - [cx, cy]
        ft = np.c_[-rel[:, 1], rel[:, 0]]
        ft -= ft.mean(0)
        moment = (rel[:, 0] * ft[:, 1] - rel[:, 1] * ft[:, 0]).sum()
        f[:, :2] += ft * load["torque_Nmm"] / moment
    return idx, f


# ---------------------------------------------------------------- CalculiX

def write_inp(path, nodes, elems, fixed, load_idx, load_f, mat, etype="C3D8I"):
    with open(path, "w") as fh:
        fh.write("*NODE, NSET=NALL\n")
        for i, (x, y, z) in enumerate(nodes, 1):
            fh.write(f"{i},{x:.6f},{y:.6f},{z:.6f}\n")
        fh.write(f"*ELEMENT, TYPE={etype}, ELSET=EALL\n")
        for i, e in enumerate(elems + 1, 1):
            fh.write(f"{i}," + ",".join(map(str, e)) + "\n")
        fh.write("*NSET, NSET=FIXED\n")
        for chunk in np.array_split(fixed + 1, max(1, len(fixed) // 12)):
            fh.write(",".join(map(str, chunk)) + "\n")
        fh.write(f"*MATERIAL, NAME=M\n*ELASTIC\n{mat['E_MPa']},{mat['poisson']}\n")
        fh.write("*SOLID SECTION, ELSET=EALL, MATERIAL=M\n")
        fh.write("*BOUNDARY\nFIXED,1,3\n")
        fh.write("*STEP\n*STATIC\n*CLOAD\n")
        for n, fv in zip(load_idx + 1, load_f):
            for dof in range(3):
                if fv[dof]:
                    fh.write(f"{n},{dof + 1},{fv[dof]:.6e}\n")
        fh.write("*NODE FILE\nU\n*EL FILE\nS\n*END STEP\n")


def read_frd(path, n_nodes):
    """Nodal displacement (n, 3) and stress (n, 6: xx yy zz xy yz zx) from a CalculiX .frd file."""
    out, block = {}, None
    with open(path) as fh:
        for line in fh:
            if line.startswith(" -4"):
                block = line.split()[1]
                out[block] = np.zeros((n_nodes, 6 if block == "STRESS" else 3))
            elif line.startswith(" -3"):
                block = None
            elif block and line.startswith(" -1"):
                node = int(line[3:13])
                vals = [float(line[13 + 12 * k:25 + 12 * k]) for k in range((len(line.rstrip()) - 13) // 12)]
                out[block][node - 1, :len(vals)] = vals
    return out["DISP"], out["STRESS"]


def von_mises(s):
    xx, yy, zz, xy, yz, zx = s.T
    return np.sqrt(0.5 * ((xx - yy) ** 2 + (yy - zz) ** 2 + (zz - xx) ** 2) + 3 * (xy ** 2 + yz ** 2 + zx ** 2))



# ---------------------------------------------------------------- solve

def solve(stl, case, out, step=None):
    """Mesh and solve one load case into folder `out`: result.npz (fields) and result.json (summary).
    case["mesh"] is "voxel" (default; meshes `stl` at pitch_mm) or "tet" (meshes `step` at size_mm)."""
    out = Path(out)
    work = out / "work"
    work.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    if case.get("mesh", "voxel") == "tet":
        nodes, elems = tet_mesh(step, case["size_mm"], work)
        etype, volume, size = "C3D10", tet_volume(nodes, elems), {"size_mm": case["size_mm"]}
    else:
        occ, origin = voxelize(read_stl(stl), case["pitch_mm"])
        nodes, elems = hex_mesh(occ, origin, case["pitch_mm"])
        etype, volume, size = "C3D8I", float(occ.sum() * case["pitch_mm"] ** 3), {"pitch_mm": case["pitch_mm"]}
    fixed = np.unique(np.concatenate([select(nodes, s) for s in case["fixed"]]))
    load_idx, load_f = nodal_loads(nodes, case["load"])
    if not len(fixed) or not len(load_idx):
        raise ValueError(f"selectors matched {len(fixed)} fixed and {len(load_idx)} load nodes; both must be > 0")
    write_inp(work / "model.inp", nodes, elems, fixed, load_idx, load_f, case["material"], etype)
    t_mesh = time.time() - t0
    log = jobs.run(["ccx", "-i", "model"], cwd=work, kind="solve", mem_gb=SOLVE_GB)   # through the machine's scheduler (scheduler.py)
    (work / "ccx.log").write_text(log.stdout + log.stderr)
    if log.returncode or not (work / "model.frd").exists():
        raise RuntimeError(f"ccx failed, see {work / 'ccx.log'}")
    t_solve = time.time() - t0 - t_mesh
    disp, stress = read_frd(work / "model.frd", len(nodes))
    np.savez_compressed(out / "result.npz", nodes=nodes, elems=elems, disp=disp, vm=von_mises(stress),
                        fixed=fixed, load_idx=load_idx, load_f=load_f)
    for f in ("model.frd", "model.dat", "model.sta", "model.cvg", "spooles.out"):
        (work / f).unlink(missing_ok=True)  # large; the fields are in result.npz
    rho = case["material"].get("density_g_mm3", 0)
    return {
        "element_type": etype, "elements": int(len(elems)), "nodes": int(len(nodes)), **size,
        "volume_mm3": volume, "mass_solid_g": volume * rho,
        "fixed_nodes": int(len(fixed)), "load_nodes": int(len(load_idx)),
        "applied_force_N": load_f.sum(0).round(4).tolist(),
        "mesh_s": round(t_mesh, 1), "solve_s": round(t_solve, 1),
    }


def load(out):
    return dict(np.load(Path(out) / "result.npz"))


# ---------------------------------------------------------------- metrics
# Each metric takes the result fields and keyword arguments and returns a dict of values.

def m_stress(r, exclude_mm=3.0, avg_radius_mm=1.0):
    """Peak von Mises: anywhere, away from constraints/loads, and averaged over a sphere (mesh-stable)."""
    nodes, vm = r["nodes"], r["vm"]
    near = cKDTree(nodes[np.r_[r["fixed"], r["load_idx"]]]).query(nodes)[0] < exclude_mm
    far = np.where(near, 0, vm)
    pairs = cKDTree(nodes).query_pairs(avg_radius_mm, output_type="ndarray")
    total = vm + np.bincount(pairs[:, 0], vm[pairs[:, 1]], len(nodes)) + np.bincount(pairs[:, 1], vm[pairs[:, 0]], len(nodes))
    count = 1 + np.bincount(pairs[:, 0], minlength=len(nodes)) + np.bincount(pairs[:, 1], minlength=len(nodes))
    avg = np.where(near, 0, total / count)
    i, j = int(np.argmax(far)), int(np.argmax(avg))
    return {"vm_max_MPa": float(vm.max()), "vm_p99_MPa": float(np.percentile(vm, 99)),
            "vm_max_far_MPa": float(far[i]), "vm_max_far_at_mm": nodes[i].round(1).tolist(),
            "vm_avg_max_far_MPa": float(avg[j]), "vm_avg_max_far_at_mm": nodes[j].round(1).tolist(),
            "exclude_mm": exclude_mm, "avg_radius_mm": avg_radius_mm}


def m_displacement(r, nodes=None):
    """Largest displacement, or the mean displacement of a selection."""
    if nodes is None:
        u = np.linalg.norm(r["disp"], axis=1)
        i = int(np.argmax(u))
        return {"max_mm": float(u[i]), "at_mm": r["nodes"][i].round(1).tolist()}
    idx = select(r["nodes"], nodes)
    d = r["disp"][idx].mean(0)
    return {"mean_mm": d.round(4).tolist(), "magnitude_mm": float(np.linalg.norm(d)), "count": int(len(idx))}


def m_tilt(r, nodes):
    """Rotation of a nominally flat face about horizontal axes, from a plane fit of its vertical displacement."""
    idx = select(r["nodes"], nodes)
    A = np.c_[r["nodes"][idx, :2], np.ones(len(idx))]
    a, b, _ = np.linalg.lstsq(A, r["disp"][idx, 2], rcond=None)[0]
    return {"tilt_deg": float(np.degrees(np.arctan(np.hypot(a, b)))), "count": int(len(idx))}


def m_radial_gap(r, axis_xy, ref, z, radius):
    """Radial motion of a wall band (z range, radius range about axis_xy) relative to the mean
    sideways motion of `ref` nodes. Negative means the wall moved toward the axis."""
    nodes, disp = r["nodes"], r["disp"]
    ref_xy = disp[select(nodes, ref), :2].mean(0)
    rel = nodes[:, :2] - axis_xy
    rr = np.hypot(rel[:, 0], rel[:, 1])
    band = np.nonzero((nodes[:, 2] >= z[0]) & (nodes[:, 2] <= z[1]) & (rr >= radius[0]) & (rr <= radius[1]))[0]
    ur = ((disp[band, :2] - ref_xy) * rel[band] / rr[band, None]).sum(1)
    return {"min_mm": float(ur.min()), "max_mm": float(ur.max()), "count": int(len(band))}


METRICS = {"stress": m_stress, "displacement": m_displacement, "tilt": m_tilt, "radial_gap": m_radial_gap}


# ---------------------------------------------------------------- figures

VIEWS = {"top": (28, -60), "bottom": (-28, -60), "below": (-55, -75), "side": (0, -90), "plan": (90, -90)}
def _surface(ax, nodes, faces, colors, lim):
    from mpl_toolkits.mplot3d.art3d import Poly3DCollection
    q = nodes[faces]
    n = np.cross(q[:, 2] - q[:, 0], q[:, -1] - q[:, 1])  # quad diagonals; for a triangle, two edges
    n /= np.linalg.norm(n, axis=1)[:, None] + 1e-12
    shade = 0.65 + 0.35 * np.abs(n @ np.array([0.3, -0.5, 0.8]) / np.linalg.norm([0.3, -0.5, 0.8]))
    colors = np.array(colors, dtype=float)
    colors[:, :3] *= shade[:, None]
    ax.computed_zorder = False
    ax.add_collection3d(Poly3DCollection(q, facecolors=colors, edgecolors="none", linewidths=0, zorder=1))
    ax.set_xlim(*lim[0]); ax.set_ylim(*lim[1]); ax.set_zlim(*lim[2])
    ax.set_box_aspect(np.ptp(lim, axis=1))
    ax.set_xlabel("x (mm)"); ax.set_ylabel("y (mm)"); ax.set_zlabel("z (mm)")
    ax.tick_params(labelsize=7)



def figure(r, kind, path, title="", view="top", crop=None, cap_MPa=None, scale=None):
    """One image of a solved case. kind: bc (constraints and loads), stress (von Mises), displacement.
    view: a name in VIEWS or [elev, azim]. crop: [[x0,x1],[y0,y1],[z0,z1]] keeps faces inside.
    Returns the deformation scale used."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib import cm, colors as mcolors

    nodes, disp, vm = r["nodes"], r["disp"], r["vm"]
    faces, _ = boundary_faces(r["elems"])
    lim = np.c_[nodes.min(0), nodes.max(0)]
    if crop is not None:
        lim = np.array(crop, dtype=float)
        cen = nodes[faces].mean(1)
        faces = faces[np.all((cen >= lim[:, 0]) & (cen <= lim[:, 1]), axis=1)]
    unorm = np.linalg.norm(disp, axis=1)
    if scale is None:
        scale = round(0.05 * np.ptp(nodes, axis=0).max() / unorm.max())
    el, az = VIEWS[view] if isinstance(view, str) else view
    fig = plt.figure(figsize=(7.5, 5.0), dpi=150)
    ax = fig.add_subplot(projection="3d")
    if kind == "bc":
        _surface(ax, nodes, faces, np.full((len(faces), 4), (0.78, 0.8, 0.83, 1.0)), lim)
        fx, li, lf = r["fixed"], r["load_idx"], r["load_f"]
        F = lf.sum(0)
        ax.scatter(*nodes[fx].T, s=3, c="#d62728", depthshade=False, zorder=5, label=f"fixed ({len(fx)} nodes)")
        ax.scatter(*nodes[li].T, s=3, c="#1f77b4", depthshade=False, zorder=5,
                   label=f"load ({len(li)} nodes), resultant {np.linalg.norm(F):.2f} N")
        ax.quiver(*nodes[li].mean(0), *(F / np.linalg.norm(F) * 25), color="#1f77b4", linewidth=2,
                  arrow_length_ratio=0.25, zorder=6)
        ax.legend(loc="upper left", fontsize=8)
        scale = 0
    elif kind == "stress":
        norm = mcolors.Normalize(0, cap_MPa or float(np.percentile(vm, 99.5)))
        _surface(ax, nodes + scale * disp, faces, cm.turbo(norm(vm[faces].mean(1))), lim)
        fig.colorbar(cm.ScalarMappable(norm=norm, cmap="turbo"), ax=ax, shrink=0.6, pad=0.12,
                     label="von Mises (MPa)" + (f", capped at {cap_MPa:g}" if cap_MPa else ""))
    elif kind == "displacement":
        norm = mcolors.Normalize(0, unorm.max())
        _surface(ax, nodes + scale * disp, faces, cm.viridis(norm(unorm[faces].mean(1))), lim)
        fig.colorbar(cm.ScalarMappable(norm=norm, cmap="viridis"), ax=ax, shrink=0.6, pad=0.12, label="displacement (mm)")
    else:
        raise ValueError(f"unknown figure kind {kind}")
    ax.view_init(el, az)
    ax.set_title(title + (f" (deformation x{scale:g})" if scale else ""), fontsize=10)
    fig.savefig(path, bbox_inches="tight", pad_inches=0.15)
    plt.close(fig)
    return scale
