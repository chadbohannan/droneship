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


def _field(case, name, cls, dims, internal, farfield):
    _write(case, f"0/{name}", f"""dimensions {dims};
internalField uniform {internal};
boundaryField
{{
    farfield {{ {farfield} }}
    front    {{ type wedge; }}
    back     {{ type wedge; }}
}}
""", cls)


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
    boundary.write_text(text)
    log = run(case, "checkMesh").read_text()
    if "Mesh OK." not in log:
        raise RuntimeError(f"checkMesh reported problems; see {case}/log.checkMesh")
    if "defaultFaces" in boundary.read_text():
        raise RuntimeError("some boundary faces were not assigned to a patch")
    return int(re.search(r"^\s*cells:\s+(\d+)", log, re.M).group(1))


def _control(case, cfg):
    _write(case, "system/controlDict", f"""application simpleFoam;
startFrom startTime;
startTime 0;
stopAt endTime;
endTime {cfg['iterations']};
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
    "(U|k|omega)" { solver smoothSolver; smoother symGaussSeidel; tolerance 1e-9; relTol 0.1; }
}
SIMPLE { nNonOrthogonalCorrectors 0; consistent no; }
relaxationFactors
{
    fields { p 0.3; }
    equations { U 0.6; "(k|omega)" 0.5; }
}
""")


def build_physics(case, cfg):
    _write(case, "constant/transportProperties",
           f"transportModel Newtonian;\nnu {cfg['air_kinematic_viscosity_m2_s']};\n")
    _write(case, "constant/turbulenceProperties",
           "simulationType RAS;\nRAS { RASModel kOmegaSST; turbulence on; printCoeffs off; }\n")
    # Kinematic force (F / rho) on the wedge's share of the disk, pointing down.
    force = cfg["thrust_N"] / cfg["air_density_kg_m3"] / full_over_wedge(cfg)
    _write(case, "constant/fvOptions", f"""diskForce
{{
    type vectorSemiImplicitSource;
    active true;
    selectionMode cellZone;
    cellZone disk;
    volumeMode absolute;
    injectionRateSuSp {{ U ((0 0 {-force:.10g}) 0); }}
}}
""")
    _field(case, "U", "volVectorField", "[0 1 -1 0 0 0 0]", "(0 0 0)",
           "type pressureInletOutletVelocity; value uniform (0 0 0);")
    _field(case, "p", "volScalarField", "[0 2 -2 0 0 0 0]", "0",
           "type totalPressure; p0 uniform 0; value uniform 0;")
    _field(case, "k", "volScalarField", "[0 2 -2 0 0 0 0]", "1e-4",
           "type inletOutlet; inletValue uniform 1e-4; value uniform 1e-4;")
    _field(case, "omega", "volScalarField", "[0 0 -1 0 0 0 0]", "1",
           "type inletOutlet; inletValue uniform 1; value uniform 1;")
    _field(case, "nut", "volScalarField", "[0 2 -1 0 0 0 0]", "1e-4",
           "type calculated; value uniform 1e-4;")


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
