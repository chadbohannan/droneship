#!/usr/bin/env python3
"""Lift and drag of a streamlined section at several angles to the air, in 2D and time (Gmsh, OpenFOAM pimpleFoam): where does it stall?

    ./section.py OUT.json --thick 7 --chord 26 --angles 0,4,8,12 [--camber 0.05] [--tail 0.8] [--model sst|transition] [--speed 26]
    ./section.py figures DIR NAME=OUT.json ..

Unlike shed.py, thin layers of cells lie on the surface (the first --first mm deep), so that the slow air next to it is solved and not
assumed: that air decides whether the flow stays attached. The section is NACA 4-digit (arm.py), its tail thickened
by --tail mm (a NACA section's own tail is 2 % of its thickness, and that is on top).

--model sst takes the air next to the surface as turbulent from the nose on, which helps it to stay attached. --model transition
(kOmegaSSTLM) lets it begin smooth and turn turbulent by itself, with --turbulence of the stream. Behind a rotor the air is somewhere
between, so run both: they bracket the answer.

Writes OUT.json: rows, one an angle: cl and cd on the chord, across and along the stream, over the second half of the run; cl_rms and
cd_first, the drag over the third quarter alone, to see whether it had settled; y_plus of the first cells; cost. on_arm:
N on the whole arm if it had this section (on_arm()). Only for a symmetric section.
"""
import argparse
import json
import math
import os
import re
import shutil
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

SIM = Path(__file__).resolve().parent
sys.path[:0] = [str(SIM), str(SIM.parent / "report")]
import arm  # noqa: E402
import evidence  # noqa: E402
import flow3d  # noqa: E402
import shed  # noqa: E402

# finished solves are kept here: in the repository itself, also when a design trial runs this in a scratch copy of it
REPO = Path(os.environ["DRONESHIP_CACHE"]).parents[2] if os.environ.get("DRONESHIP_CACHE") else SIM.parent
RESULTS = REPO / "sim/results"


def outline(thick, chord, camber, tail, step, angle_deg):
    """Points about `step` apart (closer at the nose), anticlockwise, mm; the nose raised by angle_deg against a stream along +x."""
    p = arm.outline("foil", thick, chord, camber)
    n = len(p) // 2
    low, up = p[:n], p[n:][::-1]
    add = np.outer(low[:, 0] / chord * tail / 2, [0, 1])
    loop = np.concatenate([(up + add)[::-1], (low - add)[1:]])                     # tail, over the top, nose, underneath
    s = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(loop, axis=0), axis=1))])
    fine = np.where(loop[:, 0] < 0.06 * chord, 2.5 / step, 1 / step)
    k = np.concatenate([[0], np.cumsum((fine[1:] + fine[:-1]) / 2 * np.diff(s))])
    at = np.interp(np.linspace(0, k[-1], math.ceil(k[-1]) + 1), k, s)
    q = np.stack([np.interp(at, s, loop[:, i]) for i in (0, 1)], 1) - [chord / 2, 0]
    b = math.radians(-angle_deg)
    return q @ np.array([[math.cos(b), math.sin(b)], [-math.sin(b), math.cos(b)]])


def write_mesh(case, pts, a):
    c, w, step = a.chord / 1000, a.thick / 1000, a.step / 1000
    box = (-6 * c, 10 * c, -7 * c, 7 * c)
    fine = [(2.5 * step, -0.7 * c, 1.2 * c, -0.45 * c, 0.45 * c), (6 * step, 0, 4 * c, -0.7 * c, 0.7 * c)]
    shed.write_geo(case / "mesh.geo", pts, w, a.thick / a.step, box, fine=fine)
    p, n = case / "mesh.geo", len(pts)
    layers = (f"Field[30] = BoundaryLayer; Field[30].EdgesList = {{5:{4 + n}}}; Field[30].hwall_n = {a.first / 1000:.9g}; Field[30].ratio = 1.2;\n"
              f"Field[30].thickness = {a.layers / 1000:.9g}; Field[30].hfar = {step:.9g}; Field[30].Quads = 1; Field[30].FanNodesList = {{5, {4 + n}}};\n"
              "BoundaryLayer Field = 30;\ne[] = Extrude")
    text = p.read_text()
    assert text.count("e[] = Extrude") == 1
    p.write_text(text.replace("e[] = Extrude", layers))


def resolved(case, a):
    """The wall's conditions for a solved, not assumed, near-wall flow, and the transition model's two fields."""
    for name, wall in (("k", "type fixedValue; value uniform 1e-10;"), ("nut", "type nutLowReWallFunction; value uniform 0;")):
        p = case / "0" / name
        text, n = re.subn(r"\n    body \{ .* \}", f"\n    body {{ {wall} }}", p.read_text())
        assert n == 1
        p.write_text(text)
    if a.model == "transition":
        t = a.turbulence * 100
        re_t = (1173.51 - 589.428 * t + 0.2196 / t ** 2) if t <= 1.3 else 331.5 * (t - 0.5658) ** -0.671      # Langtry and Menter, no pressure gradient
        base = (case / "0/k").read_text()
        for name, dims, v in (("gammaInt", "[0 0 0 0 0 0 0]", 1.0), ("ReThetat", "[0 0 0 0 0 0 0]", re_t)):
            text = re.sub(r"dimensions \[[^\]]*\]", f"dimensions {dims}", base)
            text = re.sub(r"internalField uniform \S+;", f"internalField uniform {v:.6g};", text)
            text = re.sub(r"(inlet|outlet) \{ .* \}", lambda m: f"{m.group(1)} {{ " + ("type fixedValue; " if m.group(1) == "inlet" else f"type inletOutlet; inletValue uniform {v:.6g}; ") + f"value uniform {v:.6g}; }}", text)
            text = re.sub(r"\n    body \{ .* \}", "\n    body { type zeroGradient; }", text)
            (case / "0" / name).write_text(text.replace("object k;", f"object {name};"))
        p = case / "constant/turbulenceProperties"
        p.write_text(p.read_text().replace("kOmegaSST;", "kOmegaSSTLM;"))
        p = case / "system/fvSchemes"
        p.write_text(p.read_text().replace("div(phi,omega) Gauss upwind;", "div(phi,omega) Gauss upwind; div(phi,gammaInt) Gauss upwind; div(phi,ReThetat) Gauss upwind;"))
        p = case / "system/fvSolution"
        p.write_text(p.read_text().replace("(U|k|omega)", "(U|k|omega|gammaInt|ReThetat)"))
    p = case / "system/controlDict"
    p.write_text(re.sub(r"maxCo [\d.]+", f"maxCo {a.courant:g}", p.read_text()))


def solve(a, angle):
    tag = f"section_{a.thick:g}x{a.chord:g}_m{a.camber:g}_te{a.tail:g}_{a.model}_u{a.speed:g}_tu{a.turbulence:g}_h{a.step:g}_{a.first:g}_{a.layers:g}_co{a.courant:g}_n{a.passes:g}" + (f"_mix{a.mixing:g}" if a.mixing != 10 else "")
    case, c = RESULTS / tag / f"a{angle:g}", a.chord / 1000
    end = a.passes * c / a.speed
    key = json.dumps({k: str(v) for k, v in vars(a).items() if k not in ("out", "angles") and (k, v) != ("mixing", 10)}, sort_keys=True)
    if not ((case / "key").exists() and (case / "key").read_text() == key):       # a finished solve of exactly this is kept
        shutil.rmtree(case, ignore_errors=True)
        case.mkdir(parents=True)
        write_mesh(case, [(x / 1000, y / 1000) for x, y in outline(a.thick, a.chord, a.camber, a.tail, a.step, angle)], a)
        shed.write_case(case, a.thick / 1000, a.speed, end, 1e-7, c / a.speed / 12, nudge=0)
        for f in ("k", "omega"):                                                   # shed.py's stream has 2 %, mixing 10 times the air's own viscosity
            p = case / "0" / f
            s = (a.turbulence / shed.TURBULENCE) ** 2 * (10 / a.mixing if f == "omega" else 1)
            p.write_text(re.sub(r"uniform ([\d.e+-]+)", lambda m: f"uniform {float(m.group(1)) * s:.6g}", p.read_text()))
        resolved(case, a)
        flow3d.run(case, "gmsh", "-3", "-format", "msh22", "mesh.geo", "-o", "mesh.msh")
        flow3d.run(case, "gmshToFoam", "mesh.msh")
        shed.patches(case)
        cells = int(re.search(r"^\s*cells:\s+(\d+)", flow3d.run(case, "checkMesh").read_text(), re.M).group(1))
        t0 = time.monotonic()
        log = flow3d.run(case, "pimpleFoam").read_text()
        shed.forces(case, a.thick / 1000, a.speed)
        (case / "cost.json").write_text(json.dumps({"cells": cells, "steps": len(re.findall(r"^Time = ", log, re.M)), "solve_s": round(time.monotonic() - t0)}))
        (case / "key").write_text(key)
    t, cd, cl = shed.history(case)
    s = a.thick / a.chord
    late, third = t >= t[-1] / 2, (t >= t[-1] / 2) & (t < t[-1] * 0.75)
    return {"angle": angle, "cl": float(cl[late].mean() * s), "cd": float(cd[late].mean() * s), "cl_rms": float(cl[late].std() * s),
            "cd_first": float(cd[third].mean() * s), "y_plus": first_cells(case), "cost": json.loads((case / "cost.json").read_text()),
            "solve": str(case.relative_to(REPO))}


def first_cells(case):
    """The 95th percentile of y+ of the cells on the surface at the last save: about 1 or less, or the layers are too thick."""
    M = flow3d.Mesh(case)
    sl = M.patch("body")
    U = shed.foam.read_field(shed.saves(case)[-1][1] / "U")[M.owner[sl]]
    normal = M.area[sl] / np.linalg.norm(M.area[sl], axis=1)[:, None]
    y = np.abs(np.einsum("ij,ij->i", M.centre[sl] - M.cell_centre[M.owner[sl]], normal))
    ut = np.linalg.norm(U - np.einsum("ij,ij->i", U, normal)[:, None] * normal, axis=1)
    return float(np.percentile(np.sqrt(shed.NU * ut / y) * y / shed.NU, 95))


def on_arm(a, rows):
    """The force on the whole arm with this section, from its own lift and drag: set at one angle, and twisted with the swirl. beyond: the
    share of its length that meets the air further off than any angle solved, where the last one's figures stand in (too kind, past a stall)."""
    table, out = np.array(sorted((r["angle"], r["cl"], r["cd"]) for r in rows)), {}
    for name, f in (("straight", lambda r: 0), ("tilted 14", lambda r: 14), ("twisted", arm.swirl_deg)):
        off = [abs(arm.swirl_deg(r) - f(r)) for r in np.linspace(arm.ROOT, arm.WALL - arm.SLOW, 200)]
        out[name] = {"along_N": arm.in_swirl(a.chord, f, table=table)[0], "beyond": float(np.mean(np.array(off) > table[-1, 0] + 1e-9))}
    return out


def figures(argv):
    """figures DIR NAME=OUT.json ..: drag against angle for each, and the flow at the end of the run at the greatest angle they share."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    out, runs = Path(argv[0]), {n: json.loads(Path(f).read_text()) for n, f in (x.split("=", 1) for x in argv[1:])}
    out.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(7, 4), layout="constrained")
    for (name, d), c in zip(runs.items(), ("#2a78d6", "#1baf7a", "#eda100")):
        ax.plot([r["angle"] for r in d["rows"]], [r["cd"] for r in d["rows"]], "o-", color=c, label=name, lw=2)
    ax.set(xlabel="angle between the arm and the air, degrees", ylabel="drag coefficient, on the chord", ylim=(0, None))
    ax.grid(alpha=0.25)
    ax.legend(frameon=False)
    fig.savefig(out / "section_drag.png", dpi=130)
    angle = max(set.intersection(*({r["angle"] for r in d["rows"]} for d in runs.values())))
    fig, axes = plt.subplots(len(runs), 1, figsize=(7, 2.3 * len(runs)), layout="constrained", squeeze=False)
    for ax, (name, d) in zip(axes[:, 0], runs.items()):
        case = REPO / next(r["solve"] for r in d["rows"] if r["angle"] == angle)
        M, c = flow3d.Mesh(case), d["chord"]
        U = shed.foam.read_field(shed.saves(case)[-1][1] / "U")
        x, y = M.cell_centre[:len(U), :2].T * 1000
        near = (x > -0.8 * c) & (x < 1.6 * c) & (abs(y) < 0.4 * c)
        h = ax.tripcolor(x[near], y[near], U[near, 0], cmap="RdBu_r", vmin=-d["speed"] * 1.4, vmax=d["speed"] * 1.4, shading="gouraud")
        p = outline(d["thick"], c, d["camber"], d["tail"], d["step"], angle)
        ax.fill(p[:, 0], p[:, 1], color="#52514e")
        ax.set(aspect="equal", title=name, ylabel="mm")
    fig.colorbar(h, ax=axes, label="speed along the stream, m/s (blue: backwards)")
    fig.savefig(out / "section_flow.png", dpi=110)


def main():
    if sys.argv[1:2] == ["figures"]:
        return figures(sys.argv[2:])
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("out", type=Path)
    p.add_argument("--angles", default="0,4,8,12")
    p.add_argument("--model", choices=("sst", "transition"), default="sst")
    for name, default, what in (("thick", 7, "mm"), ("chord", 26, "mm"), ("camber", 0, "share of the chord"), ("tail", 0.8, "mm"), ("speed", 26, "m/s"),
                                ("turbulence", 0.02, "of the stream at the inlet; it fades on the way"), ("mixing", 10, "eddy viscosity of the stream over the air's: more fades more slowly"), ("step", 0.2, "cells along the surface, mm"), ("first", 0.02, "the first layer, mm"),
                                ("layers", 0.8, "depth of the layers, mm"), ("courant", 3, "cells crossed in a time step at most"),
                                ("passes", 24, "chords of travel simulated")):
        p.add_argument(f"--{name}", type=float, default=default, help=what)
    a = p.parse_args()
    angles = [float(x) for x in a.angles.split(",")]
    with ThreadPoolExecutor(len(angles)) as pool:                                  # the scheduler shares out the cores
        rows = list(pool.map(lambda x: solve(a, x), angles))
    evidence.write(a.out, "sim/section.py", **{k: v for k, v in vars(a).items() if k not in ("out", "angles")}, reynolds=a.speed * a.chord / 1000 / shed.NU, rows=rows, on_arm=on_arm(a, rows))
    for r in rows:
        print(f"{r['angle']:5g} deg  cl {r['cl']:+.3f}  cd {r['cd']:.4f} (third quarter {r['cd_first']:.4f})  cl rms {r['cl_rms']:.3f}  y+ {r['y_plus']:.2f}  {r['cost']}")


if __name__ == "__main__":
    main()
