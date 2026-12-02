"""Build and run an OpenFOAM (simpleFoam) case, and read its ASCII fields."""
import math
import os
import re
import subprocess

import numpy as np

import mesh

# Keep a sourced OpenFOAM environment; otherwise use the Debian package location.
ENV = {"WM_PROJECT_DIR": "/usr/share/openfoam", **os.environ}


def run(case, *cmd):
    log = case / f"log.{cmd[0]}"
    with log.open("a") as f:
        code = subprocess.run(cmd, cwd=case, env={**ENV, "PWD": str(case)}, stdout=f, stderr=subprocess.STDOUT).returncode
    if code:
        raise RuntimeError(f"{cmd[0]} failed (exit {code}); see {log}")
    return log


def _write(case, rel, body, cls="dictionary"):
    path = case / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    header = ("FoamFile\n{\n    version 2.0;\n    format ascii;\n"
              f"    class {cls};\n    object {path.name};\n}}\n\n")
    path.write_text(header + body)


def _field(case, name, cls, dims, internal, farfield, wall=None):
    duct = f"\n    duct     {{ {wall} }}" if wall else ""
    _write(case, f"0/{name}", f"""dimensions {dims};
internalField uniform {internal};
boundaryField
{{
    farfield {{ {farfield} }}
    front    {{ type wedge; }}
    back     {{ type wedge; }}{duct}
}}
""", cls)


def has_duct(cfg):
    return bool(cfg.get("duct_profile_mm"))


def disk_volume_expected(cfg):
    """Volume of the disk cell zone: a flat-sided wedge of the full disk."""
    theta = math.radians(cfg["wedge_angle_deg"])
    return 0.5 * math.sin(theta) * cfg["disk_radius_m"] ** 2 * cfg["disk_thickness_m"]


def full_over_wedge(cfg):
    full = math.pi * cfg["disk_radius_m"] ** 2 * cfg["disk_thickness_m"]
    return full / disk_volume_expected(cfg)


def build_mesh(case, cfg):
    mesh.write_geo(cfg, case / "mesh.geo")
    _control(case, cfg)
    _schemes(case)
    run(case, "gmsh", "-3", "-format", "msh22", "mesh.geo", "-o", "mesh.msh")
    run(case, "gmshToFoam", "mesh.msh")
    boundary = case / "constant/polyMesh/boundary"
    text = boundary.read_text()
    for name in ("front", "back"):
        text, n = re.subn(rf"(\b{name}\b\s*\{{\s*type\s+)patch;", r"\1wedge;", text)
        if n != 1:
            raise RuntimeError(f"patch {name} not found in {boundary}")
    if has_duct(cfg):
        text, n = re.subn(r"(\bduct\b\s*\{\s*type\s+)patch;\s*physicalType\s+patch;", r"\1wall;", text)
        if n != 1:
            raise RuntimeError(f"patch duct not found in {boundary}")
    boundary.write_text(text)
    log = run(case, "checkMesh").read_text()
    if "Mesh OK." not in log:
        raise RuntimeError(f"checkMesh reported problems; see {case}/log.checkMesh")
    if "defaultFaces" in boundary.read_text():
        raise RuntimeError("some boundary faces were not assigned to a patch")
    return int(re.search(r"^\s*cells:\s+(\d+)", log, re.M).group(1))


def _control(case, cfg, end=None):
    """controlDict; `end` sets the end iteration for a restarted run (which starts from the latest save).

    The packaged OpenFOAM crashes on any function object (sha1 stream error), so duct forces are integrated
    from the saved fields in `duct_force` instead of with the forces function object.
    """
    _write(case, "system/controlDict", f"""application simpleFoam;
startFrom {'latestTime' if end else 'startTime'};
startTime 0;
stopAt endTime;
endTime {end or cfg['iterations']};
deltaT 1;
writeControl timeStep;
writeInterval {cfg['write_interval']};
writeFormat ascii;
writePrecision 10;
timeFormat general;
runTimeModifiable false;
""")


def _schemes(case):
    _write(case, "system/fvSchemes", """ddtSchemes { default steadyState; }
gradSchemes { default Gauss linear; grad(U) cellLimited Gauss linear 1; }
divSchemes
{
    default none;
    div(phi,U) bounded Gauss linearUpwind grad(U);
    div(phi,k) bounded Gauss upwind;
    div(phi,omega) bounded Gauss upwind;
    div(phi,nuTilda) bounded Gauss upwind;
    div((nuEff*dev2(T(grad(U))))) Gauss linear;
}
laplacianSchemes { default Gauss linear limited 0.5; }
interpolationSchemes { default linear; }
snGradSchemes { default limited 0.5; }
wallDist { method meshWave; }
""")
    _write(case, "system/fvSolution", """solvers
{
    p { solver GAMG; smoother GaussSeidel; tolerance 1e-9; relTol 0.05; }
    "(U|k|omega|nuTilda)" { solver smoothSolver; smoother symGaussSeidel; tolerance 1e-9; relTol 0.1; }
}
SIMPLE { nNonOrthogonalCorrectors 0; consistent no; }
relaxationFactors
{
    fields { p 0.3; }
    equations { U 0.6; "(k|omega)" 0.5; nuTilda 0.3; }
}
""")


def build_physics(case, cfg):
    turb = cfg.get("turbulence") or {}             # optional {"model": ..., "coeffs": {...}}; default k-omega SST
    model = turb.get("model", "kOmegaSST")
    coeffs = "".join(f" {k} {v};" for k, v in turb.get("coeffs", {}).items())
    coeffs = f" {model}Coeffs {{{coeffs} }}" if coeffs else ""
    _write(case, "constant/transportProperties",
           f"transportModel Newtonian;\nnu {cfg['air_kinematic_viscosity_m2_s']};\n")
    _write(case, "constant/turbulenceProperties",
           f"simulationType RAS;\nRAS {{ RASModel {model}; turbulence on; printCoeffs on;{coeffs} }}\n")
    write_disk_force(case, cfg, cfg["thrust_N"])
    wall = has_duct(cfg)
    resolved = wall and bool(cfg.get("wall_layers"))   # low-Re wall conditions on a wall-resolved mesh
    _field(case, "U", "volVectorField", "[0 1 -1 0 0 0 0]", "(0 0 0)",
           "type pressureInletOutletVelocity; value uniform (0 0 0);", wall and "type noSlip;")
    _field(case, "p", "volScalarField", "[0 2 -2 0 0 0 0]", "0",
           "type totalPressure; p0 uniform 0; value uniform 0;", wall and "type zeroGradient;")
    _field(case, "k", "volScalarField", "[0 2 -2 0 0 0 0]", "1e-4",
           "type inletOutlet; inletValue uniform 1e-4; value uniform 1e-4;",
           wall and ("type fixedValue; value uniform 1e-10;" if resolved
                     else "type kqRWallFunction; value uniform 1e-4;"))
    _field(case, "omega", "volScalarField", "[0 0 -1 0 0 0 0]", "1",
           "type inletOutlet; inletValue uniform 1; value uniform 1;",
           wall and "type omegaWallFunction; value uniform 1;")
    _field(case, "nut", "volScalarField", "[0 2 -1 0 0 0 0]", "1e-4",
           "type calculated; value uniform 1e-4;",
           wall and f"type {'nutLowReWallFunction' if resolved else 'nutkWallFunction'}; value uniform 0;")
    if model == "SpalartAllmaras":                 # free-stream nuTilda = 3 nu; zero at the wall
        nt = 3 * cfg["air_kinematic_viscosity_m2_s"]
        _field(case, "nuTilda", "volScalarField", "[0 2 -1 0 0 0 0]", nt,
               f"type inletOutlet; inletValue uniform {nt}; value uniform {nt};",
               wall and "type fixedValue; value uniform 0;")


def write_disk_force(case, cfg, thrust):
    """fvOptions for a disk thrust `thrust` (N): kinematic force (F / rho) on the wedge's share, pointing down.
    With `rotor_disk` set, a blade-element rotor replaces the fixed force and `thrust` is unused."""
    if cfg.get("rotor_disk"):
        _write(case, "constant/fvOptions", _rotor_disk(cfg) + _disk_turbulence(cfg))
        return
    force = thrust / cfg["air_density_kg_m3"] / full_over_wedge(cfg)
    _write(case, "constant/fvOptions", f"""diskForce
{{
    type vectorSemiImplicitSource;
    active true;
    selectionMode cellZone;
    cellZone disk;
    volumeMode absolute;
    injectionRateSuSp {{ U ((0 0 {-force:.10g}) 0); }}
}}
""" + _disk_turbulence(cfg))


def _rotor_disk(cfg):
    """OpenFOAM's blade-element rotor (`rotorDisk`) on the disk zone. `rotor_disk` holds rpm, blades, chord_m,
    root_cutout (fraction of the disk radius), collective_deg (untwisted blades at fixed pitch), tip_effect, and
    polar: [[alpha_deg, Cd, Cl], ...]. The rotor turns about +z and pushes air down (-z). Chord is zero inboard
    of the cutout. Its thrust over the wedge is printed as `Effective lift` (see `rotor_thrust_history`)."""
    rd, R = cfg["rotor_disk"], cfg["disk_radius_m"]
    r0, c = rd["root_cutout"] * R, rd["chord_m"]
    blade = [(0.0, 0.0), (0.999 * r0, 0.0), (r0, c), (R, c)]
    polar = "\n".join(f"                ({a:g} {cd:g} {cl:g})" for a, cd, cl in rd["polar"])
    sections = "\n".join(f"            (polar ({r:.6g} 0 {ch:g}))" for r, ch in blade)
    return f"""rotor
{{
    type rotorDisk;
    active true;
    selectionMode cellZone;
    cellZone disk;
    fields (U);
    nBlades {rd['blades']};
    tipEffect {rd['tip_effect']};
    inletFlowType local;
    geometryMode specified;
    origin (0 0 0);
    axis (0 0 1);
    refDirection (1 0 0);
    rpm {rd['rpm']};
    trimModel fixedTrim;
    rhoRef {cfg['air_density_kg_m3']};
    rhoInf {cfg['air_density_kg_m3']};
    output true;
    fixedTrimCoeffs {{ theta0 {rd['collective_deg']}; theta1c 0; theta1s 0; }}
    flapCoeffs {{ beta0 0; beta1c 0; beta2s 0; }}
    blade
    {{
        data
        (
{sections}
        );
    }}
    profiles
    {{
        polar
        {{
            type lookup;
            data
            (
{polar}
            );
        }}
    }}
}}
"""


def rotor_thrust_history(case, cfg):
    """[[iteration - 1, thrust], ...] at each save from the rotorDisk `Effective lift` lines in log.simpleFoam,
    scaled from the wedge to the full disk; keyed so that post.score's schedule lookup returns the thrust that
    acted during the saved iteration."""
    log = (case / "log.simpleFoam").read_text()
    lifts = {}
    for block in re.split(r"^Time = ", log, flags=re.M)[1:]:
        m = re.search(r"Effective lift\s*=\s*([-\d.eE+]+)", block)
        if m:
            lifts[int(float(block.split()[0]))] = float(m.group(1)) * full_over_wedge(cfg)
    if not lifts:
        raise RuntimeError("no rotorDisk output in log.simpleFoam")
    saves = [it for it, _ in times(case) if it in lifts]
    return [[0, lifts[min(lifts)]]] + [[it - 1, lifts[it]] for it in saves]


def _disk_turbulence(cfg):
    """Optional `disk_turbulence` {intensity, length_m}: hold k and omega in the disk zone near the turbulence of a
    rotor wake, which a bare actuator disk does not create. k = 1.5 (I v)^2 with v the ideal open-disk induced
    velocity at the target thrust; omega = sqrt(k) / (0.09^0.25 length). A strong implicit source pins both."""
    t = cfg.get("disk_turbulence")
    if not t:
        return ""
    T = cfg.get("target_total_thrust_N") or cfg["thrust_N"]
    v = math.sqrt(T / (2 * cfg["air_density_kg_m3"] * math.pi * cfg["disk_radius_m"] ** 2))
    k = 1.5 * (t["intensity"] * v) ** 2
    omega = math.sqrt(k) / (0.09 ** 0.25 * t["length_m"])
    c = 1e4                                   # 1/s: relaxes k and omega to the targets within the disk
    return "".join(f"""
disk_{name}
{{
    type scalarSemiImplicitSource;
    active true;
    selectionMode cellZone;
    cellZone disk;
    volumeMode specific;
    injectionRateSuSp {{ {name} ({c * value:.10g} {-c}); }}
}}
""" for name, value in (("k", k), ("omega", omega)))


def _patch(case, name):
    """Face area vectors (pointing out of the fluid), face centres and owner cells of a boundary patch."""
    pm = case / "constant/polyMesh"
    m = re.search(rf"\b{name}\b\s*\{{[^}}]*?nFaces\s+(\d+);\s*startFace\s+(\d+);", (pm / "boundary").read_text())
    n, start = int(m.group(1)), int(m.group(2))
    count, body = _mesh_list(pm / "points")
    points = np.array(body.replace("(", " ").replace(")", " ").split(), float).reshape(count, 3)
    faces = re.findall(r"\d+\(([^)]*)\)", _mesh_list(pm / "faces")[1])[start:start + n]
    owner = np.array(_mesh_list(pm / "owner")[1].split(), int)[start:start + n]
    area, centre = np.empty((n, 3)), np.empty((n, 3))
    for i, f in enumerate(faces):
        p = points[np.array(f.split(), int)]
        mid = p.mean(axis=0)
        area[i] = 0.5 * np.cross(p - mid, np.roll(p, -1, axis=0) - mid).sum(axis=0)
        centre[i] = mid
    return area, centre, owner


def _boundary_values(path, patch, n):
    """Values of a scalar or vector field on one patch (uniform or nonuniform), shape (n,) or (n, 3)."""
    text = path.read_text()
    block = text[text.index("boundaryField"):]
    block = block[re.search(rf"\b{patch}\b\s*\{{", block).end():]
    head = block[:block.index("}")]
    m = re.search(r"\bvalue\s+uniform\s+([^;]+);", head)
    if m:
        v = np.array(m.group(1).strip("() ").split(), float)
        return np.tile(v, (n, 1)) if v.size == 3 else np.full(n, v[0])
    m = re.search(r"\bvalue\s+nonuniform\s+List<(\w+)>\s*(\d+)\s*\(", block)
    body = block[m.end():]
    if m.group(1) == "vector":
        body = body[:body.index(";")]
        v = np.array(body.replace("(", " ").replace(")", " ").split(), float)
        return v[:3 * n].reshape(n, 3)
    return np.array(body.split(")")[0].split(), float)[:n]


def farfield_thrust(case, cfg, time_dir):
    """Axial thrust implied by the far-field momentum flux and pressure (N, full ring).

    Momentum balance on the air: disk thrust + duct thrust = -(sum over far-field faces of rho Uz (U.S) + p Sz).
    Comparing it with the disk and duct forces checks the force integration and the domain size.
    """
    area, _, _ = _patch(case, "farfield")
    n = len(area)
    U = _boundary_values(time_dir / "U", "farfield", n)
    p = _boundary_values(time_dir / "p", "farfield", n)
    rho = cfg["air_density_kg_m3"]
    full = math.pi / math.sin(math.radians(cfg["wedge_angle_deg"]) / 2)
    flux = rho * float(np.sum(U[:, 2] * np.einsum("ij,ij->i", U, area) + p * area[:, 2]))
    return -flux * full


def duct_force(case, cfg, time_dir, geometry=None):
    """Axial force of the air on the full duct ring at a saved time (N, + up, so thrust): (pressure, viscous).

    Pressure uses the wall-adjacent cell value (zero-gradient wall); shear uses the wall-function viscosity:
    tau = (nu + nut_wall) * U_tangential / y. `geometry` is cell_geometry(case), to avoid recomputing it.
    """
    area, centre, owner = _patch(case, "duct")
    C, _ = geometry or cell_geometry(case)
    rho, nu = cfg["air_density_kg_m3"], cfg["air_kinematic_viscosity_m2_s"]
    p = read_field(time_dir / "p")[owner]
    U = read_field(time_dir / "U")[owner]
    nut = _boundary_values(time_dir / "nut", "duct", len(owner))
    mag = np.linalg.norm(area, axis=1)
    normal = area / mag[:, None]
    y = np.einsum("ij,ij->i", centre - C[owner], normal)
    y = np.abs(y)
    Ut = U - np.einsum("ij,ij->i", U, normal)[:, None] * normal
    full = math.pi / math.sin(math.radians(cfg["wedge_angle_deg"]) / 2)
    pressure = rho * float(np.sum(p * area[:, 2])) * full
    viscous = rho * float(np.sum((nu + nut) * Ut[:, 2] / y * mag)) * full
    return pressure, viscous


def _mesh_list(path):
    """Return the body of a polyMesh list file: text between the outer parentheses."""
    text = path.read_text()
    text = text[text.index("}", text.index("FoamFile")) + 1:]
    m = re.search(r"(\d+)\s*\(", text)
    return int(m.group(1)), text[m.end():text.rindex(")")]


def cell_geometry(case):
    """Cell centres and volumes from polyMesh, by splitting faces and cells into pyramids.

    Computed here because the packaged postProcess utility crashes (sha1 stream error).
    """
    pm = case / "constant/polyMesh"
    n, body = _mesh_list(pm / "points")
    points = np.array(body.replace("(", " ").replace(")", " ").split(), float).reshape(n, 3)
    n, body = _mesh_list(pm / "faces")
    faces = [np.array(f.split(), int) for f in re.findall(r"\d+\(([^)]*)\)", body)]
    assert len(faces) == n
    owner = np.array(_mesh_list(pm / "owner")[1].split(), int)
    neighbour = np.array(_mesh_list(pm / "neighbour")[1].split(), int)

    area = np.empty((n, 3))
    centre = np.empty((n, 3))
    for i, f in enumerate(faces):
        p = points[f]
        q = np.roll(p, -1, axis=0)
        mid = p.mean(axis=0)
        tri_area = 0.5 * np.cross(p - mid, q - mid)
        weight = np.linalg.norm(tri_area, axis=1)
        area[i] = tri_area.sum(axis=0)
        centre[i] = ((p + q + mid) / 3 * weight[:, None]).sum(axis=0) / weight.sum()

    ncells = int(max(owner.max(), neighbour.max())) + 1
    cells = np.concatenate([owner, neighbour])
    fc = np.concatenate([centre, centre[:len(neighbour)]])
    sf = np.concatenate([area, -area[:len(neighbour)]])
    apex = np.zeros((ncells, 3))
    np.add.at(apex, cells, fc)
    apex /= np.bincount(cells, minlength=ncells)[:, None]
    pyr = np.einsum("ij,ij->i", sf, fc - apex[cells]) / 3
    volume = np.bincount(cells, weights=pyr, minlength=ncells)
    weighted = np.zeros((ncells, 3))
    np.add.at(weighted, cells, pyr[:, None] * (0.75 * fc + 0.25 * apex[cells]))
    return weighted / volume[:, None], volume


def read_field(path):
    """Read the internal field of an ASCII OpenFOAM field file."""
    text = path.read_text()
    m = re.search(r"internalField\s+nonuniform\s+List<(\w+)>\s*(\d+)\s*\(", text)
    if not m:
        raise ValueError(f"no non-uniform internal field in {path}")
    kind, n = m.group(1), int(m.group(2))
    body = text[m.end():]
    body = body[:body.index("boundaryField")]
    body = body[:body.rindex(";")].rstrip()[:-1]          # drop the closing ")"
    values = np.array(body.replace("(", " ").replace(")", " ").split(), dtype=float)
    return values.reshape(n, 3) if kind == "vector" else values.reshape(n)


def times(case):
    return sorted((int(d.name), d) for d in case.iterdir() if d.name.isdigit() and d.name != "0")
