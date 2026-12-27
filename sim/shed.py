#!/usr/bin/env python3
"""Vortex shedding from a strut's cross section: a 2D, time-varying solve (Gmsh, OpenFOAM pimpleFoam, k-omega SST).

    ./shed.py OUT.json --section square --width 7 [--depth 7] [--round 2] [--speed 17] [--cells 16] [--periods 12]
    ./shed.py figures OUT.json DIR     # from the kept solve: the wake's last instant and the forces against time (.png), and with
                                       # --film two clips, the start-up and the settled shedding (-start.gif, -settled.gif)

The air flows along +x past a section `width` mm across the flow and `depth` mm along it. Sections: square (sharp corners, a rectangle
when depth differs), round (corners of --round mm), teardrop (a round nose, straight sides to a point at `depth`).

Writes OUT.json:
  cd_mean, cl_rms, cl_mean   coefficients on the width, over the second half of the run. A symmetric section's cl_mean should be 0
  drag_N_per_m, side_rms_N_per_m   the same as forces on a metre of strut
  shed_Hz, strouhal the side force's main frequency, times width over speed; null when the side force hardly moves
  cycles            shedding cycles in the scored half: few cycles, a rough frequency
  cost              cells, time steps, seconds to mesh and to solve, and core-seconds per million cell-steps, for pricing a finer run

With --film the air's velocity near the section is kept from every save (case/film.npz), at 60 saves a cycle, not 30.

What it leaves out: the third dimension (2D shedding is stronger and more regular than the real one), the blades, swirl, gusts and the
duct's walls. --cells is the cells across the width at the wall: 16 is a smoke test, with no layers in the boundary layer, so that
separation from a rounded shape is not to be trusted. Rank nothing on it.
"""
import argparse
import json
import math
import re
import shutil
import sys
import time
from pathlib import Path

import numpy as np

SIM = Path(__file__).resolve().parent
sys.path[:0] = [str(SIM), str(SIM.parent / "report")]
import evidence  # noqa: E402
import flow3d  # noqa: E402
import foam  # noqa: E402

NU, RHO = 1.5e-5, 1.225
UP, DOWN, SIDE = 6, 16, 7        # the domain, in widths
TURBULENCE, NUT_RATIO = 0.02, 10  # the inflow's: 2 %, as in the square-cylinder experiments; nu_t / nu
SAVES, FILM_SAVES = 30, 60       # force samples in a shedding cycle; with a film
VIEW = (-2.5, 9, -3, 3)          # the part of the wake shown, in widths: x from, to, y from, to


def section(kind, w, d, r=0.0, n=10):
    """The outline as (x, y) points, anticlockwise, centred on x = 0; same unit as given."""
    if kind == "square":
        return [(-d / 2, -w / 2), (d / 2, -w / 2), (d / 2, w / 2), (-d / 2, w / 2)]
    arc = lambda cx, cy, r, a, b: [(cx + r * math.cos(t), cy + r * math.sin(t)) for t in np.linspace(a, b, n)]  # noqa: E731
    if kind == "round":
        if not 0 < r <= min(w, d) / 2:
            raise ValueError(f"--round must be over 0 and at most half the smaller side ({min(w, d) / 2} mm)")
        q, pts = math.pi / 2, []
        for cx, cy, a in ((d / 2 - r, -w / 2 + r, -q), (d / 2 - r, w / 2 - r, 0), (-d / 2 + r, w / 2 - r, q), (-d / 2 + r, -w / 2 + r, 2 * q)):
            pts += arc(cx, cy, r, a, a + q)
        return [p for i, p in enumerate(pts) if math.dist(p, pts[i - 1]) > 1e-9]
    if kind == "teardrop":           # a nose circle, and its tangents to the tail
        r = w / 2
        if d <= w:
            raise ValueError("a teardrop is longer than it is wide")
        a = math.acos(r / (d - r))   # where the tangent from the tail touches
        cx = -d / 2 + r
        return [(d / 2, 0.0)] + [(cx + r * math.cos(t), r * math.sin(t)) for t in np.linspace(a, 2 * math.pi - a, 3 * n)]
    raise ValueError(f"no section {kind!r}")


def write_geo(path, pts, w, cells, box=None, sides=("sides", "sides"), fine=None):
    """Lengths in metres; one cell thick, `w` thick. box: x from, to, y from, to. sides: the patches at the lowest and highest y.
    fine: [(cell size, x from, to, y from, to)] (default: the wake)."""
    h = w / cells
    x0, x1, y0, y1 = box or (-UP * w, DOWN * w, -SIDE * w, SIDE * w)
    box = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    fine = fine or [(2.5 * h, 0, 7 * w, -1.5 * w, 1.5 * w)]
    boxes = "\n".join(f"Field[{i}] = Box; Field[{i}].VIn = {v:.9g}; Field[{i}].VOut = {w * 0.8:.9g}; Field[{i}].XMin = {a:.9g}; "
                      f"Field[{i}].XMax = {b:.9g}; Field[{i}].YMin = {c:.9g}; Field[{i}].YMax = {d:.9g};" for i, (v, a, b, c, d) in enumerate(fine, 10))
    side = {n: ", ".join(f"e[{k}]" for m, k in zip(sides, (2, 4)) if m == n) for n in sides}
    side = " ".join(f'Physical Surface("{n}") = {{{v}}};' for n, v in side.items())
    out, n = [], len(pts)
    for i, (x, y) in enumerate(box + list(pts), 1):
        out.append(f"Point({i}) = {{{x:.9g}, {y:.9g}, 0}};")
    out += [f"Line({i}) = {{{i}, {i % 4 + 1}}};" for i in range(1, 5)]
    out += [f"Line({4 + i}) = {{{4 + i}, {4 + i % n + 1}}};" for i in range(1, n + 1)]
    body = ", ".join(str(4 + i) for i in range(1, n + 1))
    out.append(f"""Line Loop(1) = {{1, 2, 3, 4}}; Line Loop(2) = {{{body}}}; Plane Surface(1) = {{1, 2}};
Field[1] = Distance; Field[1].EdgesList = {{{body}}}; Field[1].NNodesByEdge = 200;
Field[2] = Threshold; Field[2].IField = 1; Field[2].LcMin = {h:.9g}; Field[2].LcMax = {w * 0.8:.9g}; Field[2].DistMin = {w * 0.25:.9g}; Field[2].DistMax = {w * 5:.9g};
{boxes}
Field[4] = Min; Field[4].FieldsList = {{2, {", ".join(str(i) for i in range(10, 10 + len(fine)))}}}; Background Field = 4;
Mesh.CharacteristicLengthExtendFromBoundary = 0; Mesh.CharacteristicLengthFromPoints = 0;
e[] = Extrude {{0, 0, {w:.9g}}} {{ Surface{{1}}; Layers{{1}}; Recombine; }};
Physical Volume("air") = {{e[1]}};
Physical Surface("back") = {{1}}; Physical Surface("front") = {{e[0]}};
{side} Physical Surface("outlet") = {{e[3]}}; Physical Surface("inlet") = {{e[5]}};
Physical Surface("body") = {{{", ".join(f"e[{5 + i}]" for i in range(1, n + 1))}}};
""")
    path.write_text("\n".join(out))


def write_case(case, w, speed, end, step, save, sides=None, nudge=0.05):
    """sides: {patch: boundary condition of every field} (default: slip). nudge: cross flow to start with, over the speed."""
    sides = "\n    ".join(f"{n} {{ {v} }}" for n, v in (sides or {"sides": "type slip;"}).items())
    k = 1.5 * (TURBULENCE * speed) ** 2
    omega = k / (NUT_RATIO * NU)
    foam._write(case, "constant/transportProperties", f"transportModel Newtonian;\nnu {NU};\n")
    foam._write(case, "constant/turbulenceProperties", "simulationType RAS;\nRAS { RASModel kOmegaSST; turbulence on; printCoeffs off; }\n")

    def field(name, cls, dims, inside, inlet, outlet, body):
        foam._write(case, f"0/{name}", f"""dimensions {dims};
internalField uniform {inside};
boundaryField
{{
    inlet {{ {inlet} }}
    outlet {{ {outlet} }}
    {sides}
    body {{ {body} }}
    front {{ type empty; }}
    back {{ type empty; }}
}}
""", cls)
    v, s = "volVectorField", "volScalarField"
    # a little cross flow to start with, so that shedding does not wait for rounding errors
    field("U", v, "[0 1 -1 0 0 0 0]", f"({speed} {nudge * speed} 0)", f"type fixedValue; value uniform ({speed} 0 0);",
          f"type inletOutlet; inletValue uniform (0 0 0); value uniform ({speed} 0 0);", "type noSlip;")
    field("p", s, "[0 2 -2 0 0 0 0]", 0, "type zeroGradient;", "type fixedValue; value uniform 0;", "type zeroGradient;")
    for name, dims, x, wall in (("k", "[0 2 -2 0 0 0 0]", k, "kqRWallFunction"), ("omega", "[0 0 -1 0 0 0 0]", omega, "omegaWallFunction")):
        field(name, s, dims, x, f"type fixedValue; value uniform {x};", f"type inletOutlet; inletValue uniform {x}; value uniform {x};",
              f"type {wall}; value uniform {x};")
    field("nut", s, "[0 2 -1 0 0 0 0]", k / omega, "type calculated; value uniform 0;", "type calculated; value uniform 0;",
          "type nutUSpaldingWallFunction; value uniform 0;")
    foam._write(case, "system/fvSchemes", """ddtSchemes { default backward; }
gradSchemes { default Gauss linear; }
divSchemes { default none; div(phi,U) Gauss linearUpwind grad(U); div(phi,k) Gauss upwind; div(phi,omega) Gauss upwind;
             div((nuEff*dev2(T(grad(U))))) Gauss linear; }
laplacianSchemes { default Gauss linear limited 0.5; }
interpolationSchemes { default linear; }
snGradSchemes { default limited 0.5; }
wallDist { method meshWave; }
""")
    foam._write(case, "system/fvSolution", """solvers
{
    "(p|pFinal)" { solver GAMG; smoother GaussSeidel; tolerance 1e-5; relTol 0.01; }
    "(U|k|omega)(|Final)" { solver smoothSolver; smoother symGaussSeidel; tolerance 1e-6; relTol 0.01; }
}
PIMPLE { nOuterCorrectors 1; nCorrectors 2; nNonOrthogonalCorrectors 1; }
""")
    foam._write(case, "system/controlDict", f"""application pimpleFoam;
startFrom startTime; startTime 0; stopAt endTime; endTime {end:.9g};
deltaT {step:.9g}; adjustTimeStep yes; maxCo 0.9; maxDeltaT {w / speed / 20:.9g};
writeControl adjustableRunTime; writeInterval {save:.9g}; purgeWrite 0;
writeFormat ascii; writePrecision 7; writeCompression off; timeFormat general; timePrecision 9; runTimeModifiable no;
""")


def patches(case):
    p = case / "constant/polyMesh/boundary"
    text = p.read_text()
    for name, kind in (("front", "empty"), ("back", "empty"), ("body", "wall")):
        text, n = re.subn(rf"(\b{name}\b\s*\{{\s*type\s+)patch;(\s*physicalType\s+patch;)?", rf"\1{kind};", text)
        if n != 1:
            raise RuntimeError(f"patch {name} not found in {p}")
    p.write_text(text)


def saves(case):
    return sorted((float(d.name), d) for d in case.iterdir() if d.is_dir() and re.fullmatch(r"[\d.]+(e-?\d+)?", d.name) and d.name != "0")


def spin(M, U):
    """The cells' vorticity about z, 1/s (positive anticlockwise), from the velocity on their faces; still at the body."""
    n = len(M.neighbour)
    face = U[M.owner].copy()
    face[:n] = (U[M.owner[:n]] + U[M.neighbour]) / 2
    face[M.patch("body")] = 0
    turn = M.area[:, 0] * face[:, 1] - M.area[:, 1] * face[:, 0]
    out = np.bincount(M.owner, turn, len(M.volume))
    return (out - np.bincount(M.neighbour, turn[:n], len(M.volume))) / M.volume


def forces(case, w, speed, film=False, view=VIEW):
    """[(time, Cd, Cl)] of every save, from the pressure and shear on the body's faces, written to forces.json; the saves but the last
    are then deleted. OpenFOAM's own force log cannot be used: any function object stops this package with a `sha1` error."""
    M = flow3d.Mesh(case)
    sl = M.patch("body")
    area, owner = M.area[sl], M.owner[sl]
    mag = np.linalg.norm(area, axis=1)
    normal = area / mag[:, None]
    y = np.abs(np.einsum("ij,ij->i", M.centre[sl] - M.cell_centre[owner], normal))
    at = M.cell_centre[:, :2] / w
    seen = np.nonzero((at[:, 0] > view[0] - 1) & (at[:, 0] < view[1] + 1) & (at[:, 1] > view[2] - 1) & (at[:, 1] < view[3] + 1))[0]
    rows, shots, all_ = [], [], saves(case)
    for t, d in all_:
        U = foam.read_field(d / "U")
        if film:                 # speed over the stream's, and spin times width over it
            shots.append((np.linalg.norm(U[seen], axis=1) / speed, spin(M, U)[seen] * w / speed))
        Uo = U[owner]
        Ut = Uo - np.einsum("ij,ij->i", Uo, normal)[:, None] * normal
        nut = foam._boundary_values(d / "nut", "body", len(owner))
        f = (foam.read_field(d / "p")[owner][:, None] * area).sum(axis=0) + (((NU + nut) / y * mag)[:, None] * Ut).sum(axis=0)
        rows.append([t, *(f[:2] / (0.5 * speed ** 2 * w * w)).tolist()])
    (case / "forces.json").write_text(json.dumps(rows))
    if film:
        np.savez_compressed(case / "film.npz", at=at[seen], shots=np.array(shots, dtype=np.float16))
    for _, d in all_[:-1]:
        shutil.rmtree(d)


def history(case):
    return tuple(np.array(json.loads((case / "forces.json").read_text())).T)


def score(t, cd, cl, w, speed):
    """What the second half of the history says. The frequency is read from the zero crossings of the side force about its mean, so
    it needs no more than a few cycles; None under two cycles, or when the side force moves less than 0.01."""
    late = t >= t[-1] / 2
    t, cd, cl = t[late], cd[late], cl[late]
    mean = lambda y: float(np.trapezoid(y, t) / (t[-1] - t[0])) if hasattr(np, "trapezoid") else float(np.trapz(y, t) / (t[-1] - t[0]))  # noqa: E731
    side = cl - mean(cl)
    rms = math.sqrt(mean(side ** 2))
    up = np.nonzero((side[:-1] < 0) & (side[1:] >= 0))[0]
    at = t[up] - side[up] * (t[up + 1] - t[up]) / (side[up + 1] - side[up])
    f = (len(at) - 1) / (at[-1] - at[0]) if len(at) >= 3 and rms > 0.01 else None
    q = 0.5 * RHO * speed ** 2 * w
    return {"cd_mean": mean(cd), "cl_rms": rms, "cl_mean": mean(cl), "drag_N_per_m": mean(cd) * q, "side_rms_N_per_m": rms * q,
            "shed_Hz": f and float(f), "strouhal": f and float(f * w / speed), "cycles": max(len(at) - 1, 0)}


def solve(case, a):
    w = a.width / 1000
    pts = [(x / 1000, y / 1000) for x, y in section(a.section, a.width, a.depth or a.width, a.round)]
    shutil.rmtree(case, ignore_errors=True)
    case.mkdir(parents=True)
    write_geo(case / "mesh.geo", pts, w, a.cells)
    end = a.periods / 0.13 * w / a.speed       # a square sheds at a Strouhal number of about 0.13
    write_case(case, w, a.speed, end, 0.2 * w / a.cells / a.speed, end / a.periods / (FILM_SAVES if a.film else SAVES))
    t0 = time.monotonic()
    flow3d.run(case, "gmsh", "-3", "-format", "msh22", "mesh.geo", "-o", "mesh.msh")
    flow3d.run(case, "gmshToFoam", "mesh.msh")
    patches(case)
    log = flow3d.run(case, "checkMesh")
    cells = int(re.search(r"^\s*cells:\s+(\d+)", log.read_text(), re.M).group(1))
    t1 = time.monotonic()
    log = flow3d.run(case, "pimpleFoam").read_text()
    cpu = float(re.findall(r"^ExecutionTime = ([\d.]+) s", log, re.M)[-1])
    steps = len(re.findall(r"^Time = ", log, re.M))
    forces(case, w, a.speed, a.film)
    return {"cells": cells, "steps": steps, "simulated_s": end, "mesh_s": round(t1 - t0, 1), "solve_s": cpu, "cores": 1,
            "core_s_per_M_cell_steps": cpu / (cells * steps) * 1e6}


def clip(gif, d, case, first, last, every, title, view=VIEW, mark=None):
    """The saves first..last as a GIF: the air's speed, its spin, and the forces with a mark at the instant shown. mark(axes) may draw
    on the two pictures of the air and return move(t), called for each frame."""
    import matplotlib.pyplot as plt
    from matplotlib.tri import LinearTriInterpolator, Triangulation
    from PIL import Image
    FPS = 20
    film, w = np.load(case / "film.npz"), d["width_mm"]
    shots, tri = film["shots"], Triangulation(*(film["at"] * w).T)
    ext = [v * w for v in view]
    gx, gy = np.meshgrid(np.linspace(ext[0], ext[1], 368), np.linspace(ext[2], ext[3], round(368 * (ext[3] - ext[2]) / (ext[1] - ext[0]))))
    draw = lambda v: LinearTriInterpolator(tri, v.astype(float))(gx, gy)  # noqa: E731
    t, cd, cl = history(case)
    pick = range(first, min(last, len(t) - 1) + 1, every)
    pts = np.array(d.get("outline_mm") or section(d["section"], w, d["depth_mm"], d["round_mm"]))
    fig, axs = plt.subplots(3, 1, figsize=(7, 9.4), height_ratios=(1.25, 1.25, 1), layout="constrained")
    ims = []
    for ax, k, cmap, lo, hi, label, scale in ((axs[0], 0, "viridis", 0, 1.6 * d["speed_m_s"], "air speed, m/s", d["speed_m_s"]),
                                              (axs[1], 1, "RdBu_r", -4, 4, "spin (red anticlockwise)", 1)):
        ims.append((ax.imshow(draw(shots[pick[0], k]) * scale, extent=ext, origin="lower", cmap=cmap, vmin=lo, vmax=hi), k, scale))
        ax.fill(pts[:, 0], pts[:, 1], color="0.8", ec="k")
        ax.set(ylabel="across, mm")
        fig.colorbar(ims[-1][0], ax=ax, label=label)
    move = mark(axs[:2]) if mark else lambda t: None
    for ax in axs[:2]:
        ax.set(xlim=ext[:2], ylim=ext[2:])
    span = slice(pick[0], pick[-1] + 1)
    ax = axs[2]
    ax.plot(t[span] * 1000, cd[span], color="#1f5fbf", label="drag"), ax.plot(t[span] * 1000, cl[span], color="#d1495b", label="side force (+ up)")
    ax.axhline(0, color="0.7", lw=0.8, zorder=0)
    ax.set(xlabel="time, ms", ylabel="force coefficient", xlim=(t[pick[0]] * 1000, t[pick[-1]] * 1000))
    ax.margins(y=0.25)
    ax.legend(loc="upper right", ncols=2, fontsize=8)
    line = ax.axvline(0, color="k", lw=0.8)
    dots = [ax.plot([0], [0], "o", color=c, ms=6)[0] for c in ("#1f5fbf", "#d1495b")]
    slow = 1 / FPS / ((t[pick[-1]] - t[pick[0]]) / (len(pick) - 1))
    fig.suptitle(f"{title}, slowed about {round(slow, -2):.0f} times" + ("\n(rough mesh)" if d["cells_across"] < 40 else ""), fontsize=10)
    frames = []
    for i in pick:
        for im, k, scale in ims:
            im.set_data(draw(shots[i, k]) * scale)
        line.set_xdata([t[i] * 1000] * 2)
        for dot, v in zip(dots, (cd, cl)):
            dot.set_data([t[i] * 1000], [v[i]])
        move(t[i])
        fig.canvas.draw()
        frames.append(Image.fromarray(np.asarray(fig.canvas.buffer_rgba())[..., :3].copy()))
    plt.close(fig)
    # one palette for every frame: steps of the two colour scales, the lines' colours and greys; a fitted one showed coarse bands
    ink = [(31, 95, 191), (209, 73, 91), (143, 175, 223), (232, 164, 173)] + [(v, v, v) for v in np.linspace(0, 255, 32).astype(int)]
    scale = [tuple((np.array(plt.get_cmap(m)(x)[:3]) * 255).round().astype(int)) for m in ("viridis", "RdBu_r") for x in np.linspace(0, 1, 110)]
    pal = Image.new("P", (1, 1))
    pal.putpalette([int(v) for c in ink + scale for v in c])
    q = [f.quantize(palette=pal, dither=Image.Dither.NONE) for f in frames]
    q[0].save(gif, save_all=True, append_images=q[1:], duration=round(1000 / FPS), loop=0, optimize=True)
    return {"frames": len(frames), "slowed": round(slow), "from_ms": float(t[pick[0]] * 1000), "to_ms": float(t[pick[-1]] * 1000)}


def clips(src, out, d, case):
    """The start-up (12 ms at 17 m/s and 7 mm: 29 widths of travel) and the last four cycles, about 100 frames each."""
    t = history(case)[0]
    name = f"{d['section']}, {d['width_mm']:g} x {d['depth_mm']:g} mm, {d['speed_m_s']:g} m/s"
    per = 29 * d["width_mm"] / 1000 / d["speed_m_s"]
    start = int(np.searchsorted(t, per))
    cycle = 1 / (d["shed_Hz"] or 0.13 * d["speed_m_s"] / d["width_mm"] * 1000)
    settled = max(int(np.searchsorted(t, t[-1] - 4 * cycle)), 0)
    for what, a, b, title in (("start", 0, start, f"Start-up: {name}"), ("settled", settled, len(t) - 1, f"Settled shedding: {name}")):
        gif = out / f"{src.stem}-{what}.gif"
        shown = clip(gif, d, case, a, b, max(1, round((b - a) / 100)), title)
        evidence.write(f"{gif}.json", "sim/shed.py", [src], solve=d["solve"], **shown)
        print(gif, shown, f"{gif.stat().st_size / 1e6:.1f} MB")


def figures(src, out):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.tri import Triangulation
    d = json.loads(src.read_text())
    case, w = SIM.parent / d["solve"], d["width_mm"]
    out.mkdir(parents=True, exist_ok=True)
    c, _ = foam.cell_geometry(case)
    last = saves(case)[-1][1]
    speed = np.linalg.norm(foam.read_field(last / "U"), axis=1)
    pts = np.array(section(d["section"], w, d["depth_mm"], d["round_mm"]))
    tri = Triangulation(c[:, 0] * 1000, c[:, 1] * 1000)
    fig, (ax, ax2) = plt.subplots(2, 1, figsize=(8, 7), height_ratios=(1.4, 1), layout="constrained")
    im = ax.tripcolor(tri, speed, shading="gouraud", cmap="viridis", vmin=0, vmax=1.6 * d["speed_m_s"])
    ax.fill(pts[:, 0], pts[:, 1], color="0.8", ec="k")
    ax.set(xlim=(-2.5 * w, 9 * w), ylim=(-3 * w, 3 * w), aspect="equal", xlabel="along the flow, mm", ylabel="across, mm")
    ax.set_title(f"Air speed at the last instant: {d['section']}, {w:g} mm across, {d['depth_mm']:g} mm deep, {d['speed_m_s']:g} m/s"
                 + (" (rough mesh)" if d["cells_across"] < 40 else ""), fontsize=10)
    fig.colorbar(im, ax=ax, label="m/s")
    t, cd, cl = history(case)
    ax2.plot(t * 1000, cd, color="#1f5fbf", label="drag"), ax2.plot(t * 1000, cl, color="#d1495b", label="side force")
    ax2.axvspan(t[-1] * 500, t[-1] * 1000, color="0.93", zorder=0, label="scored")
    y = np.concatenate([cd[t > t[-1] / 5], cl[t > t[-1] / 5]])
    ax2.set(xlabel="time, ms", ylabel="force coefficient", ylim=(y.min() - 0.3, y.max() + 0.3))
    ax2.legend(loc="upper right", ncols=3, fontsize=8)
    png = out / f"{src.stem}.png"
    fig.savefig(png, dpi=130)
    evidence.write(f"{png}.json", "sim/shed.py", [src], solve=d["solve"])
    print(png)
    if (case / "film.npz").exists():
        clips(src, out, d, case)


def main():
    if sys.argv[1:2] == ["figures"]:
        return figures(Path(sys.argv[2]), Path(sys.argv[3]))
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("out", type=Path)
    p.add_argument("--section", choices=("square", "round", "teardrop"), default="square")
    for name, default, what in (("width", None, "mm across the flow"), ("depth", 0, "mm along it (default: the width)"), ("round", 0, "corner radius, mm"),
                                ("speed", 17, "m/s"), ("cells", 16, "across the width"), ("periods", 12, "of a square's shedding")):
        p.add_argument(f"--{name}", type=float, default=default, required=default is None, help=what)
    p.add_argument("--film", action="store_true", help="keep the air's velocity from every save, for the clips")
    a = p.parse_args()
    a.depth = a.depth or a.width
    tag = f"shed_{a.section}_{a.width:g}x{a.depth:g}_r{a.round:g}_u{a.speed:g}_c{a.cells:g}_p{a.periods:g}" + ("_film" if a.film else "")
    case = SIM / "results" / tag / "case"
    cost = solve(case, a)
    w = a.width / 1000
    d = evidence.write(a.out, "sim/shed.py", section=a.section, width_mm=a.width, depth_mm=a.depth, round_mm=a.round, speed_m_s=a.speed,
                       cells_across=a.cells, reynolds=a.speed * w / NU, **score(*history(case), w, a.speed), cost=cost,
                       solve=str(case.relative_to(SIM.parent)))
    print(json.dumps({k: v for k, v in d.items() if k != "inputs"}, indent=1))


if __name__ == "__main__":
    main()
