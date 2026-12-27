#!/usr/bin/env python3
"""Three-dimensional hover simulation: actuator disks in ducts, and later the whole airframe round them.

The axisymmetric pipeline (run.py) solves one duct on a wedge. This one meshes surfaces (STL) in a box with
blockMesh and snappyHexMesh, so that bodies with no axis of symmetry can be added. The disk model, physics,
relaxation and force integration are the wedge pipeline's (foam.py), so the two agree on the same duct.

    ./flow3d.py configs/duct_v3.json --tag duct3d_v3            # one duct, quarter domain (two symmetry planes)
    ./flow3d.py configs/duct_v3.json --craft DIR --tag craft3d   # the craft (CAD/bicopter/airframe/surfaces.py DIR)
    ./flow3d.py configs/duct_v3.json --flow np=14 --flow settle_tol=0.002

Frame: the disk's centre at the origin, its axis along z, thrust up (the air pushed down). Lengths in metres.
`flow3d` in the config may override the defaults below. The wedge config's `domain_radii`, `cells_per_radius`
and `wedge_angle_deg` are not used.

Writes results/<tag>/summary.json: cells, disk power, duct force (pressure, viscous), total thrust, the far-field
momentum balance, and their means over the saves it stopped on (it runs until they settle).
"""
import argparse
import json
import math
import re
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np

import foam

sys.path.append(str(Path(__file__).resolve().parents[1] / "report"))
import jobs  # noqa: E402

HERE = Path(__file__).resolve().parent

FORCE_BITS = 6      # each cell's force is right to 1 part in 126 of the range over the disk
SOLVE_VERSION = 1  # raise when a change to this file or foam.py changes how a case is meshed or solved: bicopter/flow.py keys its kept solves on it

DEFAULTS = {
    "quarter": True,            # two symmetry planes (x = 0, y = 0); False: a half domain, symmetric about y = 0 only
    "box_m": {"side": 1.0, "up": 1.0, "down": 2.0},
    "cell_m": 0.05,             # background cell
    "surface_level": 7,         # duct wall: 0.05 / 2^7 = 0.39 mm, at least two cells across a 1 mm wall
    # (name, radius m, z from, z to, level): cylinders about the disk's axis refined to `level`
    "regions": [["disk", 0.058, -0.006, 0.006, 6],
                ["duct", 0.07, -0.035, 0.02, 5],
                ["wake", 0.075, -0.45, -0.035, 4],
                ["far_wake", 0.2, -1.2, 0.25, 3]],
    # --craft: pods at duct_level, the rest at body_level (0.78 mm: three cells across a 2.5 mm wire); the body's box
    # (min, max, level) round the bulkheads, enclosure, bay and feet of the right half
    "duct_level": 7, "body_level": 6,
    "body_box": [[-0.07, 0.0, -0.13], [0.07, 0.085, 0.035], 4],
    "segments": 240,            # facets round the full circle of a revolved profile
    "np": 12,                   # processes
    # stop once the last settle_saves saves (every sample_every iterations) agree within settle_tol of the thrust, and average
    # them; at least min_iterations, at most max_iterations (--iterations). The v3 duct had settled to 4 digits by 1500; the half craft
    # stopping on two saves (750, 1000) would have given forces 0.02 % from three (to 1250), so two is the default; --flow settle_saves=3 for runs to lean on
    "sample_every": 250, "settle_saves": 2, "settle_tol": 0.005, "min_iterations": 750, "max_iterations": 4000,
}


def settings(cfg):
    s = json.loads(json.dumps(DEFAULTS))
    s.update(cfg.get("flow3d") or {})
    return s


# ---------------------------------------------------------------- surfaces

def revolve(profile_mm, z0_mm, segments):
    """Triangles (n, 3, 3), in metres, of a closed (r, z) polygon turned about the z axis, shifted by -z0."""
    P = np.array(profile_mm, float) / 1000.0
    P[:, 1] -= z0_mm / 1000.0
    a = np.linspace(0, 2 * math.pi, segments + 1)
    tris = []
    for (r0, z0), (r1, z1) in zip(P, np.roll(P, -1, axis=0)):
        for t0, t1 in zip(a[:-1], a[1:]):
            p00 = (r0 * math.cos(t0), r0 * math.sin(t0), z0)
            p01 = (r0 * math.cos(t1), r0 * math.sin(t1), z0)
            p10 = (r1 * math.cos(t0), r1 * math.sin(t0), z1)
            p11 = (r1 * math.cos(t1), r1 * math.sin(t1), z1)
            tris += [(p00, p10, p11), (p00, p11, p01)]
    T = np.array(tris)
    area = np.linalg.norm(np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]), axis=1)
    return T[area > 1e-14]


def write_stl(path, tris, name):
    out = [f"solid {name}"]
    for t in tris:
        n = np.cross(t[1] - t[0], t[2] - t[0])
        n = n / (np.linalg.norm(n) or 1.0)
        out.append(f" facet normal {n[0]:.6e} {n[1]:.6e} {n[2]:.6e}\n  outer loop")
        out += [f"   vertex {v[0]:.8e} {v[1]:.8e} {v[2]:.8e}" for v in t]
        out.append("  endloop\n endfacet")
    out.append(f"endsolid {name}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(out) + "\n")


def orient_outward(tris):
    """Flip a closed surface's facets so their normals point out of the solid (signed volume positive)."""
    v = np.einsum("ij,ij->i", tris[:, 0], np.cross(tris[:, 1], tris[:, 2])).sum() / 6
    return tris if v > 0 else tris[:, ::-1]


# ---------------------------------------------------------------- case files

def _box(s):
    b = s["box_m"]
    x0 = 0.0 if s["quarter"] else -b["side"]
    y0 = -b["side"] if s.get("full") else 0.0     # full: no symmetry plane (a body that is not symmetric about y = 0)
    return (x0, y0, -b["down"]), (b["side"], b["side"], b["up"])


def write_mesh_dicts(case, cfg, s, surfaces):
    surfaces = s["surfaces"]
    (x0, y0, z0), (x1, y1, z1) = _box(s)
    c = s["cell_m"]
    n = [max(1, round((x1 - x0) / c)), max(1, round((y1 - y0) / c)), max(1, round((z1 - z0) / c))]
    sym_x = "symX { type symmetryPlane; faces ((0 4 7 3)); }" if s["quarter"] else ""
    far_x = "(0 4 7 3)" if not s["quarter"] else ""
    sym_y = "" if s.get("full") else "symY { type symmetryPlane; faces ((0 1 5 4)); }"
    far_y = "(0 1 5 4)" if s.get("full") else ""
    foam._write(case, "system/blockMeshDict", f"""convertToMeters 1;
vertices
(
    ({x0} {y0} {z0}) ({x1} {y0} {z0}) ({x1} {y1} {z0}) ({x0} {y1} {z0})
    ({x0} {y0} {z1}) ({x1} {y0} {z1}) ({x1} {y1} {z1}) ({x0} {y1} {z1})
);
blocks ( hex (0 1 2 3 4 5 6 7) ({n[0]} {n[1]} {n[2]}) simpleGrading (1 1 1) );
boundary
(
    {sym_x}
    {sym_y}
    farfield {{ type patch; faces ((1 2 6 5) (3 7 6 2) (0 3 2 1) (4 5 6 7) {far_x} {far_y}); }}
);
""")
    geo = "\n".join(f"    {name}.stl {{ type triSurfaceMesh; name {name}; }}" for name in surfaces)
    zones = []                                     # (name, geometry entry, level): the regions round each disk, and the body's box
    for i, (cx, cy, cz) in enumerate(s["disks"]):
        for r in s["regions"]:
            zones.append((f"{r[0]}{i}", f"type searchableCylinder; point1 ({cx} {cy} {cz + r[2]}); point2 ({cx} {cy} {cz + r[3]}); "
                                        f"radius {r[1]};", r[4]))
    if s.get("body_box"):
        lo, hi, level = s["body_box"]
        zones.append(("body", f"type searchableBox; min ({lo[0]} {lo[1]} {lo[2]}); max ({hi[0]} {hi[1]} {hi[2]});", level))
    regions_geo = "\n".join(f"    {n}_zone {{ {g} }}" for n, g, _ in zones)
    feats = "\n".join(f'        {{ file "{name}.eMesh"; level {lv}; }}' for name, lv in surfaces.items())
    surf = "\n".join(f"        {name} {{ level ({lv} {lv}); patchInfo {{ type wall; }} }}" for name, lv in surfaces.items())
    regs = "\n".join(f"        {n}_zone {{ mode inside; levels ((1e15 {lv})); }}" for n, _, lv in zones)
    inside = (0.6 * x1 if s["quarter"] else 0.3 * x1, 0.61 * y1, 0.37 * z1)   # in the fluid, off every surface
    foam._write(case, "system/snappyHexMeshDict", f"""castellatedMesh true;
snap true;
addLayers false;
geometry
{{
{geo}
{regions_geo}
}}
castellatedMeshControls
{{
    maxLocalCells 20000000; maxGlobalCells 60000000; minRefinementCells 0; maxLoadUnbalance 0.10;
    nCellsBetweenLevels 3;
    features
    (
{feats}
    );
    refinementSurfaces
    {{
{surf}
    }}
    resolveFeatureAngle 30;
    refinementRegions
    {{
{regs}
    }}
    locationInMesh ({inside[0]:.6f} {inside[1]:.6f} {inside[2]:.6f});
    allowFreeStandingZoneFaces true;
}}
snapControls {{ nSmoothPatch 3; tolerance 2.0; nSolveIter 50; nRelaxIter 5; nFeatureSnapIter 10;
               implicitFeatureSnap false; explicitFeatureSnap true; multiRegionFeatureSnap false; }}
addLayersControls {{ relativeSizes true; layers {{ }}; expansionRatio 1.2; finalLayerThickness 0.3; minThickness 0.1;
                    nGrow 0; featureAngle 60; nRelaxIter 3; nSmoothSurfaceNormals 1; nSmoothNormals 3;
                    nSmoothThickness 10; maxFaceThicknessRatio 0.5; maxThicknessToMedialRatio 0.3;
                    minMedialAxisAngle 90; nBufferCellsNoExtrude 0; nLayerIter 50; }}
meshQualityControls
{{
    maxNonOrtho 65; maxBoundarySkewness 20; maxInternalSkewness 4; maxConcave 80; minVol 1e-16;
    minTetQuality 1e-15; minArea -1; minTwist 0.02; minDeterminant 0.001; minFaceWeight 0.05;
    minVolRatio 0.01; minTriangleTwist -1; nSmoothScale 4; errorReduction 0.75;
    relaxed {{ maxNonOrtho 75; }}
}}
mergeTolerance 1e-6;
""")
    foam._write(case, "system/surfaceFeatureExtractDict", "\n".join(
        f"{name}.stl {{ extractionMethod extractFromSurface; extractFromSurfaceCoeffs {{ includedAngle 150; }}"
        f" subsetFeatures {{ nonManifoldEdges no; openEdges yes; }} writeObj no; }}" for name in surfaces) + "\n")
    t = cfg["disk_thickness_m"] / 2
    acts = "".join(f"""    {{ name diskSet; type cellSet; action {'new' if i == 0 else 'add'}; source cylinderToCell;
       sourceInfo {{ p1 ({cx} {cy} {cz - t}); p2 ({cx} {cy} {cz + t}); radius {cfg['disk_radius_m']}; }} }}
""" for i, (cx, cy, cz) in enumerate(s["disks"]))
    foam._write(case, "system/topoSetDict", f"""actions
(
{acts}    {{ name disk; type cellZoneSet; action new; source setToCellZone; sourceInfo {{ set diskSet; }} }}
);
""")
    foam._write(case, "system/decomposeParDict", decompose(s["np"]))


def decompose(n):
    """hierarchical: the packaged OpenFOAM's scotch is a stub. Split n into three factors, most along z (the wake)."""
    f = [1, 1, 1]
    k, m = 2, n
    while m > 1:
        while m % k == 0:
            i = f.index(min(f[:2])) if f[2] > min(f[:2]) * 2 else 2
            f[i] *= k
            m //= k
        k += 1
    return (f"numberOfSubdomains {n};\nmethod hierarchical;\n"
            f"hierarchicalCoeffs {{ n ({f[0]} {f[1]} {f[2]}); delta 0.001; order xyz; }}\n")


def write_fields(case, cfg, s, walls):
    """The wedge pipeline's boundary conditions with wall functions; symmetry planes for the cut faces."""
    sym = ([] if s.get("full") else ["symY"]) + (["symX"] if s["quarter"] else [])

    def field(name, cls, dims, internal, farfield, wall):
        body = "".join(f"    {p} {{ type symmetryPlane; }}\n" for p in sym)
        body += "".join(f"    {w} {{ {wall} }}\n" for w in walls)
        foam._write(case, f"0/{name}", f"dimensions {dims};\ninternalField uniform {internal};\nboundaryField\n{{\n"
                                         f"    farfield {{ {farfield} }}\n{body}}}\n", cls)

    field("U", "volVectorField", "[0 1 -1 0 0 0 0]", "(0 0 0)",
          "type pressureInletOutletVelocity; value uniform (0 0 0);", "type noSlip;")
    field("p", "volScalarField", "[0 2 -2 0 0 0 0]", "0", "type totalPressure; p0 uniform 0; value uniform 0;",
          "type zeroGradient;")
    field("k", "volScalarField", "[0 2 -2 0 0 0 0]", "1e-4", "type inletOutlet; inletValue uniform 1e-4; value uniform 1e-4;",
          "type kqRWallFunction; value uniform 1e-4;")
    field("omega", "volScalarField", "[0 0 -1 0 0 0 0]", "1", "type inletOutlet; inletValue uniform 1; value uniform 1;",
          "type omegaWallFunction; value uniform 1;")
    field("nut", "volScalarField", "[0 2 -1 0 0 0 0]", "1e-4", "type calculated; value uniform 1e-4;",
          "type nutkWallFunction; value uniform 0;")


def disk_force_N(cfg, s):
    """The disks' force inside the domain: each disk's thrust times its share in the domain."""
    return cfg["thrust_N"] * s["disk_share"] * len(s["disks"])


def write_physics(case, cfg, s):
    turb = cfg.get("turbulence") or {}
    model = turb.get("model", "kOmegaSST")
    coeffs = "".join(f" {k} {v};" for k, v in turb.get("coeffs", {}).items())
    coeffs = f" {model}Coeffs {{{coeffs} }}" if coeffs else ""
    foam._write(case, "constant/transportProperties", f"transportModel Newtonian;\nnu {cfg['air_kinematic_viscosity_m2_s']};\n")
    foam._write(case, "constant/turbulenceProperties",
                f"simulationType RAS;\nRAS {{ RASModel {model}; turbulence on; printCoeffs on;{coeffs} }}\n")
    force = disk_force_N(cfg, s) / cfg["air_density_kg_m3"]          # kinematic, over the whole zone in this domain
    foam._write(case, "constant/fvOptions", f"""diskForce
{{
    type vectorSemiImplicitSource;
    active true;
    selectionMode cellZone;
    cellZone disk;
    volumeMode absolute;
    injectionRateSuSp {{ U ((0 0 {-force:.10g}) 0); }}
}}
""")


def swirl_push(cfg, r, speed):
    """The disk's sideways force over its downward force at the radius r (m), for blades meeting air at `speed` (m/s) there."""
    w = cfg["swirl"]
    return np.tan(np.arctan(np.maximum(speed, 0) / (2 * math.pi * w["rpm"] / 60 * r)) + math.atan(1 / w["lift_drag"]))


def ring_speed(M, zone, U, r):
    """The mean downward speed in the disk round the ring that each of its cells is in, m/s, smooth in r. Rings of 1.5 mm."""
    at = np.arange(r.min(), r.max() + 0.0015, 0.0015)
    k = np.digitize(r, at) - 1
    v = M.volume[zone]
    n = np.bincount(k, v, len(at))
    has = n > 0
    return np.interp(r, (at + 0.00075)[has], np.bincount(k, -U[zone, 2] * v, len(at))[has] / n[has])


def write_rotor(case, cfg, s, M, U=None):
    """cfg["swirl"] {rpm, speed_m_s, lift_drag, hub_m, tip_m}: the disk pushes the air down with the config's thrust, eased off to nothing
    over its outer tip_m (0: even; in a duct easing lets more air back up by the wall), and round the axis from hub_m outwards
    (anticlockwise seen from above) as blades would that meet the air at its own speed there: U's, or speed_m_s before there is a solution.
    This OpenFOAM has no source that varies in space without a compiler, so each cell's force is summed from a few: one the same
    everywhere, then for each direction FORCE_BITS sets of cells, each set's force half the next one's. (A set for every ring and sector of the
    disk, 96 of them, made an iteration about twice as long.) Returns the torque put in, N m, and leaves each cell's thrust in M.load."""
    w, (cx, cy, _) = cfg["swirl"], s["disks"][0]
    if len(s["disks"]) != 1 or not s.get("full"):
        raise ValueError("swirl needs one disk in a full domain: a symmetry plane would mirror it")
    zone = M.zone(case, "disk")
    x, y, vol = M.cell_centre[zone, 0] - cx, M.cell_centre[zone, 1] - cy, M.volume[zone]
    r = np.hypot(x, y)
    speed = w["speed_m_s"] if U is None else ring_speed(M, zone, U, r)
    ease = np.sqrt(np.clip((cfg["disk_radius_m"] - r) / w["tip_m"], 0, 1)) if w.get("tip_m") else np.ones(len(r))
    down = ease * disk_force_N(cfg, s) / np.sum(ease * vol)         # N per m3
    push = np.where(r >= w["hub_m"], down * swirl_push(cfg, np.maximum(r, w["hub_m"]), speed), 0.0)
    rho, text, got = cfg["air_density_kg_m3"], "", []

    def add(name, where, force):
        nonlocal text
        text += (f"{name}\n{{\n    type vectorSemiImplicitSource; active true; {where}; volumeMode specific;\n"
                 f"    injectionRateSuSp {{ U (({force[0]:.8g} {force[1]:.8g} {force[2]:.8g}) 0); }}\n}}\n")

    base = []
    for k, want in enumerate((-push * y / r, push * x / r, -down)):
        low = want.min()
        step = (want.max() - low) / (2 ** FORCE_BITS - 1)
        n = np.round((want - low) / step).astype(int) if step > 1e-9 * abs(low) else np.zeros(len(r), int)
        base.append(low / rho)
        got.append(low + n * step)
        for bit in range(FORCE_BITS):
            on = np.nonzero(n >> bit & 1)[0]
            name = f"rotor_{'xyz'[k]}{bit}"
            if len(on):
                foam._write(case, f"constant/polyMesh/sets/{name}", f"{len(on)}\n(\n" + "\n".join(map(str, zone[on])) + "\n)\n", "cellSet")
                add(name, f"selectionMode cellSet; cellSet {name}", [step * 2 ** bit / rho if i == k else 0 for i in range(3)])
    add("rotor_all", "selectionMode cellZone; cellZone disk", base)
    foam._write(case, "constant/fvOptions", text)
    M.load = -got[2] * vol
    return float(np.sum((x * got[1] - y * got[0]) * vol))


def control(case, cfg, s, end):
    foam._write(case, "system/controlDict", f"""application simpleFoam;
startFrom latestTime;
startTime 0;
stopAt endTime;
endTime {end};
deltaT 1;
writeControl timeStep;
writeInterval {s['sample_every']};
purgeWrite {s["settle_saves"]};
writeFormat ascii;
writePrecision 10;
timeFormat general;
runTimeModifiable false;
""")


# ---------------------------------------------------------------- running

SOLVE_GB = 6.0  # declared to the scheduler for a parallel run of the half craft (2.9 million cells)


def run(case, *cmd, np_=1):
    """Run an OpenFOAM utility in the case, appending to its log. Through the machine's scheduler (report/jobs.py) when one
    is serving, holding np_ cores, so that a solve does not crowd out the plan's other work; else directly."""
    full = (["mpirun", "--oversubscribe", "-np", str(np_)] + list(cmd) + ["-parallel"]) if np_ > 1 else list(cmd)
    log = case / f"log.{cmd[0]}"
    part = case / f".{cmd[0]}.out"
    code = jobs.run(full, kind="solve", cores=np_, mem_gb=SOLVE_GB if np_ > 1 else 0.5, cwd=case,
                    env={**foam.ENV, "PWD": str(case)}, stdout=part, merge=True).returncode
    with log.open("a") as f:
        f.write(part.read_text() if part.exists() else "")
    part.unlink(missing_ok=True)
    if code:
        raise RuntimeError(f"{cmd[0]} failed (exit {code}); see {log}")
    return log


def mesh(case, cfg, s, surfaces):
    write_mesh_dicts(case, cfg, s, surfaces)
    control(case, cfg, s, 1)
    foam._schemes(case)
    run(case, "blockMesh")
    run(case, "surfaceFeatureExtract")
    run(case, "decomposePar", "-force")
    run(case, "snappyHexMesh", "-overwrite", np_=s["np"])
    run(case, "reconstructParMesh", "-constant")
    for d in case.glob("processor*"):
        shutil.rmtree(d)
    run(case, "topoSet")
    log = run(case, "checkMesh").read_text()
    if "Mesh OK." not in log:
        print(f"warning: checkMesh reported problems; see {case}/log.checkMesh", file=sys.stderr)
    cells = int(re.search(r"^\s*cells:\s+(\d+)", log, re.M).group(1))
    boundary = (case / "constant/polyMesh/boundary").read_text()
    for w in surfaces:
        if not re.search(rf"\b{w}\b\s*\{{\s*type\s+wall;", boundary):
            raise RuntimeError(f"no wall patch {w} in the mesh: the surface was lost")
    return cells


def settled(rows, s):
    """Whether the last `settle_saves` saves agree: disk power, and each wall's force and the total thrust, within
    `settle_tol` of the total thrust (a part's own force can be near zero, so it is judged against the thrust)."""
    n = s["settle_saves"]
    if len(rows) < n or rows[-1]["iteration"] < s["min_iterations"]:
        return False
    last = rows[-n:]
    T = abs(last[-1]["total_thrust_N"])
    spread = lambda v: max(v) - min(v)
    if spread([r["power_W"] for r in last]) > s["settle_tol"] * abs(last[-1]["power_W"]):
        return False
    if spread([r["total_thrust_N"] for r in last]) > s["settle_tol"] * T:
        return False
    return all(spread([r["walls"][w]["thrust_N"] for r in last]) <= s["settle_tol"] * T for w in last[-1]["walls"])


def solve(case, cfg, s, walls, most, M=None):
    """Run `sample_every` iterations at a time; after each, rebuild the latest save and work out its forces. Stop once
    `settled`, or at `most` iterations. Returns the rows of the saves kept (the last settle_saves) and whether it settled.
    With cfg["swirl"], the rotor's turning force is worked out again from the air's speed after each of the first `follow` saves, then held."""
    rotor, torque, follow = cfg.get("swirl"), None, (cfg.get("swirl") or {}).get("follow", 0)
    if rotor:
        M = M or Mesh(case)
        start = case / "0/U"
        torque = write_rotor(case, cfg, s, M, foam.read_field(start) if "nonuniform" in start.read_text()[:3000] else None)
    control(case, cfg, s, s["sample_every"])
    run(case, "decomposePar", "-force")
    rows, end = [], 0
    while end < most:
        end = min(end + s["sample_every"], most)
        control(case, cfg, s, end)
        run(case, "simpleFoam", np_=s["np"])
        run(case, "reconstructPar", "-latestTime")
        M = M or Mesh(case)
        t, d = foam.times(case)[-1]
        rows.append({"iteration": t, **forces(case, cfg, s, M, d, walls), **({"torque_N_m": torque, "shaft_W": torque * 2 * math.pi * rotor["rpm"] / 60} if rotor else {})})
        for old, od in foam.times(case)[:-s["settle_saves"]]:     # keep only the saves that may be averaged
            shutil.rmtree(od)
        r = rows[-1]
        print(f"iteration {t}: power {r['power_W']:.3f} W, total thrust {r['total_thrust_N']:.4f} N, " +
              ", ".join(f"{w} {r['walls'][w]['thrust_N']:+.4f}" for w in walls) + (f", torque {torque:.5f} N m" if rotor else ""), flush=True)
        if rotor and len(rows) <= follow:
            torque = write_rotor(case, cfg, s, M, foam.read_field(d / "U"))
            run(case, "decomposePar", "-force")                  # the sets and the latest save
            continue
        if settled(rows[follow:], s):
            break
    for d in case.glob("processor*"):
        shutil.rmtree(d)
    return rows[-s["settle_saves"]:], settled(rows[follow:], s)


# ---------------------------------------------------------------- reading the mesh and fields

class Mesh:
    """Face areas and centres, owners and cell centres and volumes of a polyMesh, vectorised for large meshes."""

    def __init__(self, case):
        pm = case / "constant/polyMesh"
        n, body = foam._mesh_list(pm / "points")
        self.points = np.array(body.replace("(", " ").replace(")", " ").split(), float).reshape(n, 3)
        n, body = foam._mesh_list(pm / "faces")
        sizes, idx = [], []
        for m in re.finditer(r"(\d+)\(([^)]*)\)", body):
            sizes.append(int(m.group(1)))
            idx.append(m.group(2))
        sizes = np.array(sizes)
        flat = np.array(" ".join(idx).split(), int)
        self.owner = np.array(foam._mesh_list(pm / "owner")[1].split(), int)
        self.neighbour = np.array(foam._mesh_list(pm / "neighbour")[1].split(), int)
        start = np.concatenate([[0], np.cumsum(sizes)[:-1]])
        self.face_sizes, self.face_points, self.face_start = sizes, flat, start   # each face's corners: face_points[start:start+size]
        nf = len(sizes)
        mid = np.zeros((nf, 3))
        np.add.at(mid, np.repeat(np.arange(nf), sizes), self.points[flat])
        mid /= sizes[:, None]
        area = np.zeros((nf, 3))
        cen = np.zeros((nf, 3))
        wsum = np.zeros(nf)
        for k in range(sizes.max()):                      # triangle fan round the face's mean point, edge by edge
            has = sizes > k
            f = np.nonzero(has)[0]
            a = self.points[flat[start[f] + k]]
            b = self.points[flat[start[f] + (k + 1) % sizes[f]]]
            t = 0.5 * np.cross(a - mid[f], b - mid[f])
            w = np.linalg.norm(t, axis=1)
            area[f] += t
            cen[f] += (a + b + mid[f]) / 3 * w[:, None]
            wsum[f] += w
        self.area = area
        self.centre = cen / np.where(wsum > 0, wsum, 1)[:, None]
        nc = int(max(self.owner.max(), self.neighbour.max())) + 1
        cells = np.concatenate([self.owner, self.neighbour])
        fc = np.concatenate([self.centre, self.centre[:len(self.neighbour)]])
        sf = np.concatenate([self.area, -self.area[:len(self.neighbour)]])
        apex = np.zeros((nc, 3))
        np.add.at(apex, cells, fc)
        apex /= np.bincount(cells, minlength=nc)[:, None]
        pyr = np.einsum("ij,ij->i", sf, fc - apex[cells]) / 3
        self.volume = np.bincount(cells, weights=pyr, minlength=nc)
        wc = np.zeros((nc, 3))
        np.add.at(wc, cells, pyr[:, None] * (0.75 * fc + 0.25 * apex[cells]))
        self.cell_centre = wc / self.volume[:, None]
        self.patches = {}
        for m in re.finditer(r"(\w+)\s*\{[^}]*?nFaces\s+(\d+);\s*startFace\s+(\d+);", (pm / "boundary").read_text()):
            self.patches[m.group(1)] = (int(m.group(3)), int(m.group(2)))

    def patch(self, name):
        start, n = self.patches[name]
        return slice(start, start + n)

    def zone(self, case, name):
        text = (case / "constant/polyMesh/cellZones").read_text()
        block = text[re.search(rf"\b{name}\b\s*\{{", text).end():]
        m = re.search(r"cellLabels\s+List<label>\s*(\d+)\s*\(([^)]*)\)", block)
        return np.array(m.group(2).split(), int)


def wall_force(cfg, M, time_dir, name, p, U):
    """The force on each face of a wall, N: from pressure, from friction."""
    rho, nu = cfg["air_density_kg_m3"], cfg["air_kinematic_viscosity_m2_s"]
    sl = M.patch(name)
    area, centre, owner = M.area[sl], M.centre[sl], M.owner[sl]
    nut = foam._boundary_values(time_dir / "nut", name, len(owner))
    mag = np.linalg.norm(area, axis=1)
    normal = area / mag[:, None]
    y = np.abs(np.einsum("ij,ij->i", centre - M.cell_centre[owner], normal))
    Uo = U[owner]
    Ut = Uo - np.einsum("ij,ij->i", Uo, normal)[:, None] * normal
    return rho * p[owner][:, None] * area, rho * ((nu + nut) / y * mag)[:, None] * Ut


def forces(case, cfg, s, M, time_dir, walls):
    """At one save: disk power and thrust, each wall's force (pressure, viscous; N, full craft), far-field balance."""
    rho, full = cfg["air_density_kg_m3"], s["mirror"]
    p = foam.read_field(time_dir / "p")
    U = foam.read_field(time_dir / "U")
    zone = M.zone(case, "disk")
    vol = M.volume[zone]
    w = -float(np.sum(U[zone, 2] * vol) / vol.sum())                 # mean downward velocity in the disk
    disks = disk_force_N(cfg, s) * full                              # every disk of the full craft
    power = disks * w if getattr(M, "load", None) is None else -float(np.sum(M.load * U[zone, 2])) * full
    out = {"disk_thrust_N": disks, "disk_velocity_m_s": w, "power_W": power,
           "disk_zone_m3": float(vol.sum() * full), "walls": {}}
    total = disks
    for name in walls:
        fp, fv = (f.sum(axis=0) * full for f in wall_force(cfg, M, time_dir, name, p, U))
        out["walls"][name] = {"pressure_N": fp.tolist(), "viscous_N": fv.tolist(), "thrust_N": float(fp[2] + fv[2])}
        total += float(fp[2] + fv[2])
    out["total_thrust_N"] = total
    sl = M.patch("farfield")
    pf = foam._boundary_values(time_dir / "p", "farfield", sl.stop - sl.start)
    Uf = foam._boundary_values(time_dir / "U", "farfield", sl.stop - sl.start)
    a = M.area[sl]
    flux = rho * float(np.sum(Uf[:, 2] * np.einsum("ij,ij->i", Uf, a) + pf * a[:, 2])) * full
    out["farfield_thrust_N"] = -flux
    out["momentum_balance_error"] = -flux / total - 1
    return out


def summarise(rows):
    keys = ("power_W", "disk_velocity_m_s", "total_thrust_N", "farfield_thrust_N")
    out = {k: {"mean": float(np.mean([r[k] for r in rows])), "std": float(np.std([r[k] for r in rows]))} for k in keys}
    for w in rows[0]["walls"]:
        v = [r["walls"][w]["thrust_N"] for r in rows]
        out[f"{w}_thrust_N"] = {"mean": float(np.mean(v)), "std": float(np.std(v))}
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("config", type=Path)
    ap.add_argument("--set", action="append", default=[], metavar="KEY=VALUE", help="override a config value (JSON)")
    ap.add_argument("--flow", action="append", default=[], metavar="KEY=VALUE", help="override a flow3d setting (JSON)")
    ap.add_argument("--tag")
    ap.add_argument("--iterations", type=int, help="default: the config's max_iterations, else iterations")
    ap.add_argument("--mesh-only", action="store_true")
    ap.add_argument("--craft", type=Path, metavar="DIR", help="CAD/bicopter/airframe/surfaces.py's output: the craft's surfaces "
                    "and disks, in a half domain symmetric about y = 0, in place of the config's duct")
    ap.add_argument("--start", type=Path, metavar="DIR", help="a finished result of the same surfaces and mesh settings: take its mesh and begin from its air")
    args = ap.parse_args()
    cfg = json.loads(args.config.read_text())
    for item in args.set:
        k, v = item.split("=", 1)
        cfg[k] = json.loads(v)
    s = settings(cfg)
    for item in args.flow:
        k, v = item.split("=", 1)
        if k not in s:
            ap.error(f"unknown flow3d setting: {k}")
        s[k] = json.loads(v)
    out = HERE / "results" / (args.tag or cfg["name"] + "_3d")
    case = out / "case"
    shutil.rmtree(out, ignore_errors=True)
    (case / "constant/triSurface").mkdir(parents=True)

    if args.craft:                                  # the craft: its right half; disks wholly inside, mirrored about y = 0
        meta = json.loads((args.craft / "surfaces.json").read_text())
        if meta["side"] != "right":
            ap.error("--craft needs surfaces written with --side right")
        # disk_share: each disk's share inside the domain; 1 for the craft's right half, 0.5 for one pod on the symmetry plane
        # full (surfaces.json): the whole of what was written, in a domain with no symmetry plane, for a body that is not symmetric
        full = bool(meta.get("full"))
        lo, hi, lvl = s["body_box"]
        s.update(quarter=False, disk_share=meta.get("disk_share", 1.0), mirror=1.0 if full else 2.0, disks=[d["centre_m"] for d in meta["disks"]],
                 surfaces={x["name"]: s["duct_level"] if x["part"] == "tilt-pod" else s["body_level"] for x in meta["surfaces"]},
                 body_box=[[lo[0], -hi[1], lo[2]], hi, lvl] if full else s["body_box"], craft=str(args.craft))
        if full:
            s["full"] = True
        for x in meta["surfaces"]:
            shutil.copy(args.craft / f"{x['name']}.stl", case / f"constant/triSurface/{x['name']}.stl")
    else:                                           # one duct, quarter domain
        s.update(disk_share=0.25 if s["quarter"] else 0.5, mirror=4.0 if s["quarter"] else 2.0, disks=[[0.0, 0.0, 0.0]],
                 surfaces={"duct": s["surface_level"]} if cfg.get("duct_profile_mm") else {}, body_box=None)
        if cfg.get("duct_profile_mm"):
            write_stl(case / "constant/triSurface/duct.stl",
                      orient_outward(revolve(cfg["duct_profile_mm"], cfg["rotor_z_mm"], s["segments"])), "duct")
    walls = list(s["surfaces"])
    if args.start:                                  # the same surfaces and mesh settings, or the walls' names below would not match
        old = args.start / "case"
        for d in ("constant", "system"):
            shutil.copytree(old / d, case / d, dirs_exist_ok=True)
        for f in (case / "constant/polyMesh/sets").glob("*"):
            if f.name.startswith(("swirl_", "rotor_")):
                f.unlink()
        cells = json.loads((args.start / "summary.json").read_text())["cells"]
    else:
        cells = mesh(case, cfg, s, walls)
    print(f"mesh: {cells} cells", flush=True)
    if args.mesh_only:
        (out / "summary.json").write_text(json.dumps({"config": cfg, "flow3d": s, "cells": cells}, indent=1) + "\n")
        return
    if args.start:
        shutil.copytree(foam.times(old)[-1][1], case / "0")
        shutil.rmtree(case / "0/uniform", ignore_errors=True)      # its count of iterations
    else:
        write_fields(case, cfg, s, walls)
    write_physics(case, cfg, s)
    most = args.iterations or s["max_iterations"]
    rows, ok = solve(case, cfg, s, walls, most)
    if not ok:
        print(f"warning: not settled by {most} iterations; the last saves are averaged anyway", file=sys.stderr)
    result = {"config": cfg, "flow3d": s, "cells": cells, "iterations": rows[-1]["iteration"], "settled": ok,
              "ideal_power_W": cfg["thrust_N"] ** 1.5 / math.sqrt(2 * cfg["air_density_kg_m3"] * math.pi * cfg["disk_radius_m"] ** 2),
              "disk_zone_expected_m3": math.pi * cfg["disk_radius_m"] ** 2 * cfg["disk_thickness_m"],
              **({"started_from": str(args.start)} if args.start else {}), "mean": summarise(rows), "saves": rows}
    (out / "summary.json").write_text(json.dumps(result, indent=1) + "\n")
    m = result["mean"]
    print(f"power {m['power_W']['mean']:.3f} W (ideal open {result['ideal_power_W']:.3f}); total thrust "
          f"{m['total_thrust_N']['mean']:.4f} N; " + "; ".join(f"{w} {m[w + '_thrust_N']['mean']:.4f} N" for w in walls)
          + f"; far field {m['farfield_thrust_N']['mean']:.4f} N; disk zone {rows[-1]['disk_zone_m3']:.3e} of "
          f"{result['disk_zone_expected_m3']:.3e} m³")
    print(f"results: {out}")


if __name__ == "__main__":
    main()
