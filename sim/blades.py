#!/usr/bin/env python3
"""A strut in the wash of passing blades: a 2D, time-varying slice at one radius of a rotor, unrolled flat (Gmsh, OpenFOAM pimpleFoam).

    ./blades.py OUT.json --width 7 --depth 8 [--rotor blades|smooth|foil] [--rpm 19000] [--radius 40] [--film] ...
    ./blades.py figures OUT.json DIR       # forces against time and their spectrum (.png) and, with --film, a clip (.gif)

The air flows along +x through a row of blades, then past the strut (sections and scoring: shed.py). The slice is two blade spacings high
and its sides are joined, so that a blade leaving at the top comes in at the bottom. A blade is not drawn as a shape: it is the force it puts
on the air, spread over a box one chord long and --thick mm deep, moving along +y at the rotor's speed at this radius:

  along the flow   the disk's pressure step (--thrust over the disk) times the blade spacing, N per metre of span
  along its motion that force times tan(inflow angle + drag angle); the inflow angle from --speed and the blade's speed, the drag angle
                   from --lift-drag

--rotor smooth spreads the same mean force evenly and steadily over the row: the control, which says what the blades' passing adds.
The box is cut into columns that switch on and off as the blade passes (fvOptions sources with a start and a duration): this OpenFOAM
package has no headers to compile a moving source with, and its coded sources need the `sha1` that fails.

--rotor foil draws the blade: a section of --blade-angle, --blade-thick and --camber, sliding past on a moving mesh (slide.py). Its force is a result,
blade_axial_N_per_m, to compare with rotor_row's axial_N_per_m, which is what --thrust asks for.

--section foil (with --rotor foil) puts a streamlined arm behind the blades, tilted to meet their swirl, with its surface layer solved as in
section.py. The stream ahead of the blades is calm, so what disturbs the arm is the blades' own wakes, not a guessed turbulence.

A finished solve is kept with its options and used again by a run that asks for the same.

Writes OUT.json: gust_side_m_s and gust_along_m_s, the ripple at the blade rate in the air --probe mm ahead of the strut; cd_mean, cl_mean, cl_rms (coefficients on the width and --speed, after --settle of the run); blade_Hz; cl_blade_rms, the
part of the side force at the blade rate and its next two multiples; cl_rest_rms, what is left; rest_Hz, the main frequency of what is
left below 0.8 of the blade rate; cd_blade_rms; and forces in N per metre of strut; swirl_deg, the flow's mean turning; cost.

What it leaves out: the mean speed is given, not driven: air in a strip of constant width cannot speed up, so the blades raise its pressure and turn it, pulse it and leave
wakes, as in a duct. No blade shape, tip vortices, radial flow or duct wall. The force boxes are wider than real blade wakes, so the
pulses are too soft. As in shed.py, 16 cells across is a smoke test.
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
from scipy.spatial import cKDTree

SIM = Path(__file__).resolve().parent
sys.path[:0] = [str(SIM), str(SIM.parent / "report")]
import evidence  # noqa: E402
import flow3d  # noqa: E402
import section  # noqa: E402
import shed  # noqa: E402
import slide  # noqa: E402

RHO = shed.RHO
SPACINGS, COLUMN = 2, 0.0021     # blade spacings in the slice; a column's width at most, m
SAVES = 16                       # force samples in a blade's passing
VIEW = (-5, 9, -4, 4)          # the part shown, in widths


def rotor(a):
    """The blade row's numbers, SI, forces per metre of span."""
    r, v = a.radius / 1000, 2 * math.pi * a.radius / 1000 * a.rpm / 60
    pitch = 2 * math.pi * r / a.blades
    axial = a.thrust / (math.pi * (a.disk_radius / 1000) ** 2) * pitch
    phi = math.atan(a.speed / v)
    along = axial * math.tan(phi + math.atan(1 / a.lift_drag))
    return {"blade_m_s": v, "spacing_m": pitch, "blade_Hz": v / pitch, "axial_N_per_m": axial, "along_N_per_m": along,
            "covers_m": a.chord / 1000 * math.cos(phi), "inflow_deg": math.degrees(phi),
            "swirl_deg": math.degrees(math.atan(along / (RHO * a.speed * pitch) / a.speed))}


def switches(y, spacing, v, covers, end):
    """[(on, seconds)] in 0..end at which a blade covers the point y: blades `spacing` apart, their front edges at 0 when t = 0."""
    first = (y % spacing) / v
    n = np.arange(-1, math.ceil(end * v / spacing) + 1)
    on = first + n * spacing / v
    off = np.minimum(on + covers / v, end)
    on = np.maximum(on, 0)
    return [(float(a), float(b - a)) for a, b in zip(on, off) if b - a > 1e-12]


def write_sources(case, a, R, height, thick, end):
    """The blade row's cells as zones, one a column, and the force that each puts on the air."""
    M = flow3d.Mesh(case)
    c, x = M.cell_centre, -a.gap / 1000
    deep = a.thick / 1000
    n = 1 if a.rotor == "smooth" else math.ceil(height / COLUMN)
    wide, zones, opts = height / n, [], []
    row = np.abs(c[:, 0] - x) < deep / 2
    where = np.clip(((c[:, 1] + height / 2) / wide).astype(int), 0, n - 1)
    for i in range(n):
        cells = np.nonzero(row & (where == i))[0]
        if not len(cells):
            raise RuntimeError("a column of the blade row has no cells: the mesh is too coarse there")
        zones.append(f"col{i}\n{{\n    type cellZone;\ncellLabels List<label>\n{len(cells)}\n(\n" + "\n".join(map(str, cells)) + "\n)\n;\n}\n")
        if a.rotor == "smooth":
            share, times = SPACINGS, [(None, None)]
        else:
            share, times = wide / R["covers_m"], switches((i + 0.5) * wide, R["spacing_m"], R["blade_m_s"], R["covers_m"], end)
        f = [share * R[k] * thick / RHO for k in ("axial_N_per_m", "along_N_per_m")]
        for j, (on, long) in enumerate(times):
            when = "" if on is None else f"timeStart {on:.9g}; duration {long:.9g}; "
            opts.append(f"s{i}_{j} {{ type vectorSemiImplicitSource; active yes; {when}selectionMode cellZone; cellZone col{i}; "
                        f"volumeMode absolute; injectionRateSuSp {{ U (({f[0]:.9g} {f[1]:.9g} 0) 0); }} }}\n")
    head = 'FoamFile\n{\n    version 2.0;\n    format ascii;\n    class regIOobject;\n    location "constant/polyMesh";\n    object cellZones;\n}\n\n'
    (case / "constant/polyMesh/cellZones").write_text(head + f"{n}\n(\n" + "".join(zones) + ")\n")
    shed.foam._write(case, "constant/fvOptions", "".join(opts))
    return len(opts)


def joined_sides(case, height):
    p = case / "constant/polyMesh/boundary"
    text = p.read_text()
    for name, other, y in (("low", "high", height), ("high", "low", -height)):
        text, n = re.subn(rf"(\b{name}\b\s*\{{\s*type\s+)patch;(\s*physicalType\s+patch;)?",
                          rf"\1cyclicAMI; neighbourPatch {other}; transform translational; separationVector (0 {y:.9g} 0); matchTolerance 0.001;", text)
        if n != 1:
            raise RuntimeError(f"patch {name} not found in {p}")
    p.write_text(text)


def score(t, cd, cl, w, speed, blade_hz, settle):
    late = t >= t[0] + settle * (t[-1] - t[0])
    t, cd, cl = t[late], cd[late], cl[late]
    even = np.linspace(t[0], t[-1], 8 * len(t))
    q = 0.5 * RHO * speed ** 2 * w

    def split(y):
        """(rms at the blade rate and two multiples, the rest), by least squares."""
        y = np.interp(even, t, y)
        y = y - y.mean()
        B = np.stack([g(2 * math.pi * blade_hz * k * even) for k in (1, 2, 3) for g in (np.sin, np.cos)], axis=1)
        tone = B @ np.linalg.lstsq(B, y, rcond=None)[0]
        return float(tone.std()), y - tone
    tone, rest = split(cl)
    F = np.abs(np.fft.rfft(rest * np.hanning(len(rest)), 8 * len(rest)))
    f = np.fft.rfftfreq(8 * len(rest), even[1] - even[0])
    ok = (f > 2 / (even[-1] - even[0])) & (f < 0.8 * blade_hz)
    rms = float(np.interp(even, t, cl).std())
    return {"cd_mean": float(np.interp(even, t, cd).mean()), "cl_mean": float(np.interp(even, t, cl).mean()), "cl_rms": rms,
            "cl_blade_rms": tone, "cl_rest_rms": float(rest.std()), "rest_Hz": float(f[ok][F[ok].argmax()]) if rest.std() > 0.01 and ok.any() else None,
            "cd_blade_rms": split(cd)[0], "drag_N_per_m": float(np.interp(even, t, cd).mean()) * q, "side_rms_N_per_m": rms * q,
            "scored_ms": float((t[-1] - t[0]) * 1000)}


def flow_history(case, a, R, film):
    """Before shed.forces deletes the saves: the air arriving --probe mm ahead of the strut's centre, the force on each metre of blade, and,
    with film, the flow near the strut on a fixed grid (the blades' cells move). Written to arriving.npz and film.npz."""
    M, w, v, H = flow3d.Mesh(case), a.width / 1000, R["blade_m_s"], SPACINGS * R["spacing_m"]
    foil = a.rotor == "foil"
    c = M.cell_centre[:, :2]
    at = np.stack([np.full(41, -a.probe / 1000), np.linspace(-1.7 * w, 1.7 * w, 41)], 1)
    still = np.nonzero(c[:, 0] > -a.gap / 1000 + R.get("half_deep_m", 0) + clear(a, R))[0] if foil else np.arange(len(c))
    near = still[cKDTree(c[still]).query(at)[1]]
    t_, U_, F_, shots = [], [], [], []
    if foil:
        sl = M.patch("blade")
        area, own = M.area[sl], M.owner[sl]
        mag = np.linalg.norm(area, axis=1)
        normal = area / mag[:, None]
        y = np.abs(np.einsum("ij,ij->i", M.centre[sl] - M.cell_centre[own], normal))
        row = np.setdiff1d(np.arange(len(c)), still)
        gx, gy = np.meshgrid(np.arange(VIEW[0] - 1, VIEW[1] + 1, 0.06) * w, np.arange(VIEW[2] - 1, VIEW[3] + 1, 0.06) * w)
        grid = np.stack([gx.ravel(), gy.ravel()], 1)
        moves = grid[:, 0] < -a.gap / 1000 + R["half_deep_m"] + clear(a, R)
        fixed = still[cKDTree(c[still]).query(grid[~moves])[1]]
        back = np.concatenate([c[row] + [0, k * H] for k in (-1, 0, 1)])
        tree = cKDTree(back)
    for t, d in shed.saves(case):
        U = shed.foam.read_field(d / "U")
        t_.append(t), U_.append(U[near, :2])
        if foil:
            nut = shed.foam._boundary_values(d / "nut", "blade", len(own))
            slip = U[own] - [0, v, 0]
            slip = slip - np.einsum("ij,ij->i", slip, normal)[:, None] * normal
            f = (shed.foam.read_field(d / "p")[own][:, None] * area).sum(axis=0) + (((shed.NU + nut) / y * mag)[:, None] * slip).sum(axis=0)
            F_.append(f[:2] * RHO / w / SPACINGS)
            if film:
                pick = np.empty(len(grid), int)
                pick[~moves] = fixed
                g = grid[moves] - [0, v * t]
                g[:, 1] = (g[:, 1] + H / 2) % H - H / 2
                pick[moves] = row[tree.query(g)[1] % len(row)]
                shots.append((np.linalg.norm(U[pick], axis=1) / a.speed, shed.spin(M, U)[pick] * w / a.speed))
    np.savez_compressed(case / "arriving.npz", t=t_, U=np.array(U_), blade=np.array(F_))
    if shots:
        np.savez_compressed(case / "film.npz", at=grid / w, shots=np.array(shots, dtype=np.float16))


def arriving(case, blade_hz, settle):
    """The ripple at the blade rate (and four multiples) in the air ahead of the strut, m/s peak to peak, and the mean force on a blade."""
    z = np.load(case / "arriving.npz")
    t = z["t"]
    late = t >= t[0] + settle * (t[-1] - t[0])
    B = np.stack([np.ones(late.sum())] + [g(2 * math.pi * blade_hz * k * t[late]) for k in range(1, 6) for g in (np.sin, np.cos)], axis=1)
    out = {}
    for i, name in ((0, "along"), (1, "side")):
        tone = B @ np.linalg.lstsq(B, z["U"][late][..., i], rcond=None)[0]
        out[f"gust_{name}_m_s"] = float(np.ptp(tone, axis=0).mean())
        out[f"arriving_{name}_m_s"] = float(z["U"][late][..., i].mean())
    if len(z["blade"]):
        f = z["blade"][late].mean(axis=0)
        out |= {"blade_axial_N_per_m": float(-f[0]), "blade_along_N_per_m": float(-f[1])}
    return out


def stream(case, a):
    """shed.write_case's stream, 2 % turbulent with an eddy viscosity 10 times the air's, made --turbulence and --mixing."""
    for f in ("k", "omega"):
        p, by = case / "0" / f, (a.turbulence / shed.TURBULENCE) ** 2 * (shed.NUT_RATIO / a.mixing if f == "omega" else 1)
        p.write_text(re.sub(r"uniform ([\d.e+-]+)", lambda m: f"uniform {float(m.group(1)) * by:.6g}", p.read_text()))


def arm_outline(a):
    """A streamlined strut, m: its nose --nose mm ahead of the arm's centre, turned by --tilt towards the blades it meets, whose swirl runs to +y.
    --bow curves it: its middle line stands that far to +y of the chord, so the nose turns further into the swirl than the tail."""
    p = section.outline(a.width, a.depth, a.bow / a.depth, a.tail, 0.3, -a.tilt)
    return [(x / 1000, y / 1000) for x, y in p - [p[:, 0].min() + a.nose, 0]]


def clear(a, R):
    """From the blades to the line on which the meshes meet, m: slide.CLEAR, or half the room when the strut is closer than 5 mm to the blades."""
    room = (a.gap - (a.nose if a.section == "foil" else a.depth / 2)) / 1000 - R.get("half_deep_m", 0)
    return slide.CLEAR if room >= slide.CLEAR + 0.002 else room / 2


def solve_foil(case, a, R):
    w, H = a.width / 1000, SPACINGS * R["spacing_m"]
    slim = a.section == "foil"
    strut = arm_outline(a) if slim else [(x / 1000, y / 1000) for x, y in shed.section(a.section, a.width, a.depth, a.round)]
    blade = slide.outline(a.chord, a.blade_thick, a.camber, a.blade_angle, a.blade_cell) / 1000
    R["half_deep_m"] = float(blade[:, 0].max())
    meet = -a.gap / 1000 + R["half_deep_m"] + clear(a, R)
    if meet > min(x for x, _ in strut) - 0.0012:
        raise ValueError("no room between the blades and the strut")
    shutil.rmtree(case, ignore_errors=True)
    case.mkdir(parents=True)
    slide.write_geo(case / "mesh.geo", strut, [blade + [-a.gap / 1000, (k + 0.5) * R["spacing_m"] - H / 2] for k in range(SPACINGS)], meet, H, w,
                    (0.3 / 1000) if slim else w / a.cells, a.blade_cell / 1000, a.wake_cell / 1000, (0.01 / 1000, 0.8 / 1000) if slim else None)
    shed.write_case(case, w, a.speed, a.ms / 1000, 0.1 * a.blade_cell / 1000 / R["blade_m_s"], 1 / R["blade_Hz"] / SAVES, slide.SIDES, nudge=0)
    slide.moving(case, R["blade_m_s"], a.courant)
    if slim:
        stream(case, a)
        section.resolved(case, a)
        for f in ("gammaInt", "ReThetat"):
            p = case / "0" / f
            if p.exists():
                p.write_text(re.sub(r"\n    blade \{ .* \}", "\n    blade { type zeroGradient; }", p.read_text()))
    t0 = time.monotonic()
    flow3d.run(case, "gmsh", "-3", "-format", "msh22", "mesh.geo", "-o", "mesh.msh")
    flow3d.run(case, "gmshToFoam", "mesh.msh")
    slide.boundary(case, H)
    cells = int(re.search(r"^\s*cells:\s+(\d+)", flow3d.run(case, "checkMesh").read_text(), re.M).group(1))
    t1 = time.monotonic()
    log = slide.solve(case, int(a.cores)).read_text()
    wall, steps = float(re.findall(r"ClockTime = ([\d.]+) s", log)[-1]), len(re.findall(r"^Time = ", log, re.M))
    flow_history(case, a, R, a.film)
    shed.forces(case, w, a.speed)
    return {"cells": cells, "steps": steps, "simulated_s": a.ms / 1000, "mesh_s": round(t1 - t0, 1), "solve_s": wall, "cores": int(a.cores),
            "core_s_per_M_cell_steps": wall * a.cores / (cells * steps) * 1e6}


def solve(case, a, R):
    w, height = a.width / 1000, SPACINGS * R["spacing_m"]
    pts = [(x / 1000, y / 1000) for x, y in shed.section(a.section, a.width, a.depth, a.round)]
    shutil.rmtree(case, ignore_errors=True)
    case.mkdir(parents=True)
    x = -a.gap / 1000
    box = (x - 0.05, 0.11, -height / 2, height / 2)
    fine = [(0.0012, x - a.thick / 2000 - 0.001, 0.03, -height, height), (2.5 * w / a.cells, 0, 7 * w, -2 * w, 2 * w)]
    shed.write_geo(case / "mesh.geo", pts, w, a.cells, box, ("low", "high"), fine)
    end = a.ms / 1000
    ami = "type cyclicAMI;"
    shed.write_case(case, w, a.speed, end, 0.1 * w / a.cells / a.speed, 1 / R["blade_Hz"] / SAVES, {"low": ami, "high": ami}, nudge=0)
    t0 = time.monotonic()
    flow3d.run(case, "gmsh", "-3", "-format", "msh22", "mesh.geo", "-o", "mesh.msh")
    flow3d.run(case, "gmshToFoam", "mesh.msh")
    shed.patches(case)
    joined_sides(case, height)
    sources = write_sources(case, a, R, height, w, end)
    cells = int(re.search(r"^\s*cells:\s+(\d+)", flow3d.run(case, "checkMesh").read_text(), re.M).group(1))
    t1 = time.monotonic()
    log = flow3d.run(case, "pimpleFoam").read_text()
    cpu, steps = float(re.findall(r"^ExecutionTime = ([\d.]+) s", log, re.M)[-1]), len(re.findall(r"^Time = ", log, re.M))
    flow_history(case, a, R, False)
    shed.forces(case, w, a.speed, a.film, VIEW)
    return {"cells": cells, "steps": steps, "simulated_s": end, "sources": sources, "mesh_s": round(t1 - t0, 1), "solve_s": cpu, "cores": 1,
            "core_s_per_M_cell_steps": cpu / (cells * steps) * 1e6}


def figures(src, out):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    d = json.loads(src.read_text())
    case, w, R = section.REPO / d["solve"], d["width_mm"], d["rotor_row"]
    out.mkdir(parents=True, exist_ok=True)
    t, cd, cl = shed.history(case)
    late = t >= t[0] + d["settle"] * (t[-1] - t[0])
    fig, (ax, ax2) = plt.subplots(2, 1, figsize=(8, 6), layout="constrained")
    ax.plot(t * 1000, cd, color="#1f5fbf", label="drag"), ax.plot(t * 1000, cl, color="#d1495b", label="side force")
    ax.axvspan(t[late][0] * 1000, t[-1] * 1000, color="0.93", zorder=0, label="scored")
    ax.set(xlabel="time, ms", ylabel="force coefficient", xlim=(0, t[-1] * 1000))
    ax.set_ylim(*(np.percentile(np.concatenate([cd[late], cl[late]]), (0, 100)) + (-0.3, 0.6)))
    ax.legend(loc="upper right", ncols=3, fontsize=8)
    ax.set_title(f"{d['section']} {w:g} x {d['depth_mm']:g} mm, {d['speed_m_s']:g} m/s, "
                 + (f"blades passing at {R['blade_Hz']:.0f} Hz" if d["rotor"] != "smooth" else "the same rotor force spread evenly")
                 + (" (rough mesh)" if d["cells_across"] < 40 else ""), fontsize=10)
    even = np.linspace(t[late][0], t[-1], 4096)
    for y, c, n in ((cd, "#1f5fbf", "drag"), (cl, "#d1495b", "side force")):
        y = np.interp(even, t, y)
        F = np.abs(np.fft.rfft((y - y.mean()) * np.hanning(4096), 32768)) / 1024 / 2 ** 0.5
        ax2.plot(np.fft.rfftfreq(32768, even[1] - even[0]), F, color=c, label=n)
    for k in (1, 2, 3):
        ax2.axvline(R["blade_Hz"] * k, color="0.6", lw=0.8, ls="--", label="blade rate and multiples" if k == 1 else None)
    ax2.set(xlim=(0, 3.3 * R["blade_Hz"]), xlabel="frequency, Hz", ylabel="coefficient, rms", ylim=(0, None))
    ax2.legend(fontsize=8)
    png = out / f"{src.stem}.png"
    fig.savefig(png, dpi=130)
    plt.close(fig)
    evidence.write(f"{png}.json", "sim/blades.py", [src], solve=d["solve"])
    print(png)
    if not (case / "film.npz").exists():
        return
    spacing, covers, thick = R["spacing_m"] * 1000, R["covers_m"] * 1000, d["thick_mm"]
    low = -SPACINGS * spacing / 2

    def mark(axes):
        if d["rotor"] == "smooth":
            for ax in axes:
                ax.axvspan(-d["gap_mm"] - thick / 2, -d["gap_mm"] + thick / 2, color="0.5", alpha=0.35, lw=0)
            return lambda t: None
        if d["rotor"] == "foil":
            shape, H = slide.outline(d["chord_mm"], d["blade_thick"], d["camber"], d["blade_angle"], d["blade_cell"]), SPACINGS * spacing
            foils = [(ax.fill(*shape.T, color="0.8", ec="k", zorder=3)[0], k) for ax in axes for k in range(-1, SPACINGS + 1)]

            def slip(t):
                for f, k in foils:
                    f.set_xy(shape + [-d["gap_mm"], (k + 0.5) * spacing - H / 2 + (R["blade_m_s"] * 1000 * t) % spacing])
            return slip
        boxes = [ax.add_patch(plt.Rectangle((-d["gap_mm"] - thick / 2, k * spacing), thick, covers, color="0.25", alpha=0.6, lw=0))
                 for ax in axes for k in range(-1, SPACINGS + 1)]
        ks = [k for _ in axes for k in range(-1, SPACINGS + 1)]

        def move(t):
            for b, k in zip(boxes, ks):
                b.set_y(low + (R["blade_m_s"] * 1000 * t) % spacing + k * spacing - covers)
        return move
    first = int(np.searchsorted(t, t[-1] - 6 / R["blade_Hz"]))      # six blades' passing, every save
    gif = out / f"{src.stem}.gif"
    shown = shed.clip(gif, d, case, first, len(t) - 1, 1, ("slim arm" if d["section"] == "foil" else d["section"]) + f" {w:g} x {d['depth_mm']:g} mm"
                      + (f", tilted {d['tilt']:g} degrees," if "tilt" in d else "") + " under "
                      + ("passing blades" if d["rotor"] != "smooth" else "a smooth rotor"), VIEW, mark)
    evidence.write(f"{gif}.json", "sim/blades.py", [src], solve=d["solve"], **shown)
    print(gif, shown, f"{gif.stat().st_size / 1e6:.1f} MB")


def options(argv):
    """The run's options, and where its solve goes."""
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("out", type=Path)
    p.add_argument("--section", choices=("square", "round", "teardrop", "foil"), default="square", help="foil: streamlined, its surface layer solved; --rotor foil only")
    p.add_argument("--model", choices=("sst", "transition"), default="transition", help="for --section foil: section.py")
    p.add_argument("--rotor", choices=("blades", "smooth", "foil"), default="blades")
    p.add_argument("--film", action="store_true", help="keep the air's velocity from every save, for the clip")
    for name, default, what in (("width", None, "mm across the flow"), ("depth", 0, "mm along it (default: the width)"), ("round", 0, "corner radius, mm"),
                                ("speed", 26, "m/s through the slice"), ("rpm", 19000, ""), ("radius", 40, "the slice's, mm"), ("blades", 5, "of the rotor"),
                                ("chord", 14, "mm"), ("thick", 4, "the force box along the flow, mm"), ("gap", 24, "blade row to the strut's centre, mm"),
                                ("thrust", 3, "of the disk, N"), ("disk-radius", 50.5, "mm"), ("lift-drag", 25, "of the blade section"),
                                ("cells", 16, "across the width"), ("ms", 40, "simulated"), ("probe", 10, "where the arriving air is read: mm ahead of the strut's centre"),
                                ("blade-angle", 21, "foil: chord to the rotor's plane, degrees"), ("blade-thick", 1.2, "foil: mm"), ("camber", 0.4, "foil: mm"),
                                ("blade-cell", 0.15, "foil: mesh on the blade, mm"), ("wake-cell", 0.45, "foil: mesh from the blades to the strut, mm"),
                                ("courant", 4, "foil: cells crossed in a time step at most"), ("cores", 8, "foil"), ("settle", 0.3, "share of the run not scored"),
                                ("tilt", 14, "section foil: degrees to the axis"), ("tail", 0.67, "section foil: section.py, mm"), ("nose", 4, "section foil: mm ahead of the centre"),
                                ("bow", 0, "section foil: the middle line's greatest distance from the chord, mm"),
                                ("turbulence", 0.002, "section foil: of the stream before the blades"), ("mixing", 10, "section foil: section.py")):
        p.add_argument(f"--{name}", type=float, default=default, required=default is None, help=what)
    a = p.parse_args(argv)
    a.depth, a.blades = a.depth or a.width, int(a.blades)
    if a.section == "foil" and a.rotor != "foil":
        p.error("--section foil needs --rotor foil")
    tag = f"blades_{a.rotor}_{a.section}_{a.width:g}x{a.depth:g}_r{a.round:g}_u{a.speed:g}_n{a.rpm:g}_c{a.cells:g}_t{a.ms:g}" + ("_film" if a.film else "")
    if a.rotor == "foil":
        tag = f"{tag}_ch{a.chord:g}_b{a.blade_angle:g}_{a.blade_thick:g}_{a.camber:g}_{a.blade_cell:g}_{a.wake_cell:g}_co{a.courant:g}"
    if a.section == "foil":
        tag = f"{tag}_{a.model}_tilt{a.tilt:g}_te{a.tail:g}_nose{a.nose:g}_tu{a.turbulence:g}_mix{a.mixing:g}"
    if a.bow:
        tag += f"_bow{a.bow:g}"
    if a.radius != 40:
        tag += f"_at{a.radius:g}"
    changed = {n: v for n, v in vars(a).items() if v != p.get_default(n) and n not in ("out", "cores", "settle")}
    return a, section.RESULTS / tag / "case", json.dumps({n: str(v) for n, v in changed.items()}, sort_keys=True)


def split(cd, cl, d, q):
    """The mean force on the strut, N/m, as its own drag and its lift, each along the jet: across the arriving air, lift leans one way or the other.
    The arriving air is read close ahead of the strut, which bends it a degree or two, so the two are less sure than their sum."""
    b = math.atan2(d["arriving_side_m_s"], d["arriving_along_m_s"])
    x, y = cd * q, cl * q
    own = (x * math.cos(b) + y * math.sin(b)) * math.cos(b)
    return {"arriving_deg": math.degrees(b), "own_drag_N_per_m": own, "lift_along_N_per_m": x - own, "side_N_per_m": y}


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["figures"]:
        return figures(Path(argv[1]), Path(argv[2]))
    a, case, key = options(argv)
    R, kept = rotor(a), case / "kept.json"
    old = json.loads(kept.read_text()) if kept.exists() else {}
    if old.get("options") != key:          # else a finished solve of exactly this is used again; solved says when it ran
        cost = (solve_foil if a.rotor == "foil" else solve)(case, a, R)
        old = {"options": key, "cost": cost, "half_deep_m": R.get("half_deep_m"), "solved": time.strftime("%Y-%m-%d %H:%M")}
        kept.write_text(json.dumps(old))
    if old["half_deep_m"]:
        R["half_deep_m"] = old["half_deep_m"]
    w = a.width / 1000
    s, air = score(*shed.history(case), w, a.speed, R["blade_Hz"], a.settle), arriving(case, R["blade_Hz"], a.settle)
    slim = {"outline_mm": [[x * 1000, y * 1000] for x, y in arm_outline(a)], **{k: getattr(a, k) for k in ("model", "tilt", "bow", "tail", "nose", "turbulence", "mixing")}} if a.section == "foil" else {}
    d = evidence.write(a.out, "sim/blades.py", section=a.section, rotor=a.rotor, width_mm=a.width, depth_mm=a.depth, round_mm=a.round, speed_m_s=a.speed,
                       rpm=a.rpm, radius_mm=a.radius, chord_mm=a.chord, thick_mm=a.thick, gap_mm=a.gap, cells_across=a.cells, settle=a.settle, **s, **air,
                       **split(s["cd_mean"], s["cl_mean"], air, 0.5 * RHO * a.speed ** 2 * w),
                       **({k: getattr(a, k) for k in ("blade_angle", "blade_thick", "camber", "blade_cell", "wake_cell", "courant")} if a.rotor == "foil" else {}),
                       **slim, rotor_row=R, cost=old["cost"], solved=old["solved"], solve=str(case.relative_to(section.REPO)))
    print(json.dumps({k: v for k, v in d.items() if k not in ("inputs", "outline_mm")}, indent=1))


if __name__ == "__main__":
    main()
