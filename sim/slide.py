"""Real blade sections sliding past a strut, for blades.py --rotor foil (Gmsh, OpenFOAM pimpleFoam with a moving mesh).

Two meshes side by side: the blade row's, which moves along +y with its blades at the rotor's speed, and the strut's, which stands still. They
meet on a line on which each side is repeated as often as needed (cyclicPeriodicAMI). Low and high y are joined on both. A blade is a wall
that moves with its mesh, so its thrust comes from its shape and angle, and is a result: compare it with the thrust asked for.
"""
import contextlib
import math
import re
import threading

import numpy as np

import flow3d
import shed

LEAD, TAIL = 0.050, 0.110        # the domain ahead of the blade row and behind the strut, m
CLEAR = 0.003                    # from the blades to the line on which the meshes meet, m


def outline(chord, thick, camber, angle_deg, h, tail=0.3):
    """A NACA 4-digit section (camber at 0.4 of the chord) as points h apart, h / 2 near the nose; blunt tail `tail` thick. The chord's middle is
    at 0. The nose points along +y and, by angle_deg, against the flow (-x); it bulges towards -x, so that it pushes the air along +x. mm."""
    x = (1 - np.cos(np.linspace(0, math.pi, 800))) / 2
    half = 5 * thick / chord * (0.2969 * np.sqrt(x) - 0.1260 * x - 0.3516 * x ** 2 + 0.2843 * x ** 3 - 0.1036 * x ** 4) + x * tail / chord / 2
    m, p = camber / chord, 0.4
    line = np.where(x < p, m / p ** 2 * (2 * p * x - x ** 2), m / (1 - p) ** 2 * (1 - 2 * p + 2 * p * x - x ** 2))
    up, down = np.stack([x, line + half], 1), np.stack([x, line - half], 1)
    loop = np.concatenate([up[::-1], down[1:]]) * chord        # tail, over the top, nose, underneath, tail
    s = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(loop, axis=0), axis=1))])
    fine = np.where(loop[:, 0] < 0.08 * chord, 2 / h, 1 / h)
    n = np.concatenate([[0], np.cumsum((fine[1:] + fine[:-1]) / 2 * np.diff(s))])
    at = np.interp(np.linspace(0, n[-1], math.ceil(n[-1]) + 1), n, s)
    pts = np.stack([np.interp(at, s, loop[:, i]) for i in (0, 1)], 1)
    along, out = pts[:, 0] - chord / 2, pts[:, 1]
    b = math.radians(angle_deg)
    # nose at (-sin b, cos b) c/2 from the middle; the top side faces (-cos b, -sin b)
    xy = np.stack([along * math.sin(b) - out * math.cos(b), -along * math.cos(b) - out * math.sin(b)], 1)
    area = 0.5 * np.sum(xy[:, 0] * np.roll(xy[:, 1], -1) - xy[:, 1] * np.roll(xy[:, 0], -1))
    return xy if area > 0 else xy[::-1]


def _surface(k, box, holes, fields, sizes, w):
    """Geometry text of one rectangle with holes, extruded one cell. Point and line numbers start at k * 10000."""
    x0, x1, y0, y1 = box
    n0, out, loops = k * 10000, [], []
    n = n0
    for ring in [[(x0, y0), (x1, y0), (x1, y1), (x0, y1)]] + holes:
        first = n + 1
        for x, y in ring:
            n += 1
            out.append(f"Point({n}) = {{{x:.9g}, {y:.9g}, 0}};")
        out += [f"Line({i}) = {{{i}, {i + 1 if i < n else first}}};" for i in range(first, n + 1)]
        loops.append((first, n))
    for j, (a, b) in enumerate(loops):
        out.append(f"Line Loop({n0 + j + 1}) = {{{a}:{b}}};")
    out.append(f"Plane Surface({n0 + 1}) = {{{', '.join(str(n0 + j + 1) for j in range(len(loops)))}}};")
    out.append(f"e{k}[] = Extrude {{0, 0, {w:.9g}}} {{ Surface{{{n0 + 1}}}; Layers{{1}}; Recombine; }};")
    return out, loops


def write_geo(path, strut, blades, meet, height, w, h_strut, h_blade, h_wake, layers=None):
    """strut, blades: outlines, m. meet: x of the line between the meshes. The patches: inlet, outlet, body, blade, front, back,
    low_row, high_row, low, high, row_side, still_side; the moving mesh's cells are the zone `row`. layers: (first, depth) of thin cells on
    a strut whose outline starts and ends at the corners of its blunt tail, m."""
    y0, y1, x0 = -height / 2, height / 2, min(b[:, 0].min() for b in blades) - LEAD
    a, la = _surface(1, (x0, meet, y0, y1), [b.tolist() for b in blades], None, None, w)
    # a micron apart: Gmsh joins meshes that touch, and the line on which they slide then has no faces
    b, lb = _surface(2, (meet + 1e-6, TAIL, y0, y1), [list(strut)], None, None, w)
    if layers:                                                                     # must stand before the extrusion, or Gmsh drops it
        i, j = lb[1]
        b.insert(-1, f"Field[30] = BoundaryLayer; Field[30].EdgesList = {{{i}:{j}}}; Field[30].FanNodesList = {{{i}, {j}}}; Field[30].hwall_n = {layers[0]:.9g};\n"
                 f"Field[30].ratio = 1.2; Field[30].thickness = {layers[1]:.9g}; Field[30].hfar = {h_strut:.9g}; Field[30].Quads = 1; BoundaryLayer Field = 30;")
    row0 = min(q[:, 0].min() for q in blades)
    lines = lambda ls: ", ".join(f"{p}:{q}" for p, q in ls)  # noqa: E731
    far = w * 0.5
    out = a + b + [f"""Field[1] = Distance; Field[1].EdgesList = {{{lines(la[1:])}}}; Field[1].NNodesByEdge = 3;
Field[2] = Threshold; Field[2].IField = 1; Field[2].LcMin = {h_blade:.9g}; Field[2].LcMax = {far:.9g}; Field[2].DistMin = {4 * h_blade:.9g}; Field[2].DistMax = {0.022:.9g};
Field[3] = Distance; Field[3].EdgesList = {{{lines(lb[1:])}}}; Field[3].NNodesByEdge = 200;
Field[4] = Threshold; Field[4].IField = 3; Field[4].LcMin = {h_strut:.9g}; Field[4].LcMax = {far:.9g}; Field[4].DistMin = {w * 0.25:.9g}; Field[4].DistMax = {w * 5:.9g};
Field[5] = Box; Field[5].VIn = {h_wake:.9g}; Field[5].VOut = {far:.9g}; Field[5].XMin = {row0:.9g}; Field[5].XMax = {w:.9g}; Field[5].YMin = {y0 - 1:.9g}; Field[5].YMax = {y1 + 1:.9g};
Field[6] = Box; Field[6].VIn = {2.5 * h_strut:.9g}; Field[6].VOut = {far:.9g}; Field[6].XMin = 0; Field[6].XMax = {7 * w:.9g}; Field[6].YMin = {-2 * w:.9g}; Field[6].YMax = {2 * w:.9g};
Field[7] = Min; Field[7].FieldsList = {{2, 4, 5, 6}}; Background Field = 7;
Mesh.CharacteristicLengthExtendFromBoundary = 0; Mesh.CharacteristicLengthFromPoints = 0;
Physical Volume("row") = {{e1[1]}}; Physical Volume("still") = {{e2[1]}};
Physical Surface("back") = {{10001, 20001}}; Physical Surface("front") = {{e1[0], e2[0]}};
Physical Surface("low_row") = {{e1[2]}}; Physical Surface("row_side") = {{e1[3]}}; Physical Surface("high_row") = {{e1[4]}}; Physical Surface("inlet") = {{e1[5]}};
Physical Surface("low") = {{e2[2]}}; Physical Surface("outlet") = {{e2[3]}}; Physical Surface("high") = {{e2[4]}}; Physical Surface("still_side") = {{e2[5]}};
Physical Surface("blade") = {{e1[{{6:{5 + sum(q - p + 1 for p, q in la[1:])}}}]}};
Physical Surface("body") = {{e2[{{6:{5 + sum(q - p + 1 for p, q in lb[1:])}}}]}};
"""]
    path.write_text("\n".join(out))


def boundary(case, height):
    """The patches' kinds, after gmshToFoam."""
    p = case / "constant/polyMesh/boundary"
    text = p.read_text()
    joined = "cyclicAMI; neighbourPatch {}; transform translational; separationVector (0 {:.9g} 0); matchTolerance 0.001;"
    meets = "cyclicPeriodicAMI; neighbourPatch {}; periodicPatch {}; transform noOrdering; matchTolerance 0.001; maxIter 200;"
    kinds = {"front": "empty;", "back": "empty;", "body": "wall;", "blade": "wall;",
             "low": joined.format("high", height), "high": joined.format("low", -height),
             "low_row": joined.format("high_row", height), "high_row": joined.format("low_row", -height),
             "row_side": meets.format("still_side", "low_row"), "still_side": meets.format("row_side", "low")}
    for name, kind in kinds.items():
        text, n = re.subn(rf"(\b{name}\b\s*\{{\s*type\s+)patch;(\s*physicalType\s+patch;)?", rf"\1{kind}", text)
        if n != 1:
            raise RuntimeError(f"patch {name} not found in {p}")
    for name in ("row_side", "still_side"):
        if not int(re.search(rf"\b{name}\b\s*\{{[^}}]*?nFaces\s+(\d+);", text).group(1)):
            raise RuntimeError("the two meshes were joined where they should slide")
    p.write_text(text)


SIDES = {n: "type cyclicAMI;" for n in ("low", "high", "low_row", "high_row", "row_side", "still_side")}     # the fields' type on the sliding line too


def moving(case, speed, courant):
    """The rest of a case that shed.write_case wrote: the blades' wall and the row's motion."""
    for f in (case / "0").iterdir():
        text = f.read_text()
        wall = re.search(r"\n    body \{ (.*) \}", text).group(1)
        f.write_text(text.replace("\n    body {", "\n    blade { " + ("type movingWallVelocity; value uniform (0 0 0);" if f.name == "U" else wall) + " }\n    body {", 1))
    shed.foam._write(case, "constant/dynamicMeshDict", f"""dynamicFvMesh dynamicMotionSolverFvMesh;
motionSolverLibs (fvMotionSolvers);
solver solidBody;
solidBodyCoeffs {{ cellZone row; solidBodyMotionFunction linearMotion; linearMotionCoeffs {{ velocity (0 {speed:.9g} 0); }} }}
""")
    p = case / "system/fvSolution"
    text = p.read_text().replace('"(p|pFinal)" {', '"(p|pFinal|pcorr|pcorrFinal)" {', 1)
    p.write_text(text.replace("PIMPLE {", "PIMPLE { correctPhi yes;", 1))
    p = case / "system/controlDict"
    p.write_text(re.sub(r"maxCo [\d.]+", f"maxCo {courant:g}", p.read_text()))


KEEP = {"U", "p", "nut"}         # what the results are read from; a moving mesh saves its points and fluxes too, most of a save's size


def thin_out(case, spare=3):
    """Delete all but KEEP from the processors' saves, except the start and the `spare` newest, which the solver may still be writing. Which
    saves are old is settled once for all processors: reconstructPar refuses a save whose mesh only some of them still have."""
    parts = list(case.glob("processor*"))
    names = [{x.name for x in d.iterdir() if x.is_dir() and re.fullmatch(r"[\d.]+(e-?\d+)?", x.name) and float(x.name) > 0} for d in parts]
    for name in sorted(set.intersection(*names) if names else (), key=float)[:-spare]:
        for d in parts:
            for f in (d / name).iterdir():
                if f.is_dir():
                    shed.shutil.rmtree(f, ignore_errors=True)
                elif f.name not in KEEP:
                    f.unlink(missing_ok=True)


@contextlib.contextmanager
def thinning(case, every=20):
    """thin_out while the solver runs: a run's saves otherwise take 4 to 10 GB before its results are read."""
    stop = threading.Event()

    def loop():
        while not stop.wait(every):
            thin_out(case)
    t = threading.Thread(target=loop, daemon=True)
    t.start()
    try:
        yield
    finally:
        stop.set()
        t.join()


def solve(case, np_):
    across = max((k for k in range(1, np_ + 1) if np_ % k == 0 and k * k <= np_))      # never through the slice's thickness
    shed.foam._write(case, "system/decomposeParDict", f"numberOfSubdomains {np_};\nmethod hierarchical;\n"
                     f"hierarchicalCoeffs {{ n ({np_ // across} {across} 1); delta 0.001; order xyz; }}\n")
    flow3d.run(case, "decomposePar", "-force")
    with thinning(case):
        log = flow3d.run(case, "pimpleFoam", np_=np_)
    flow3d.run(case, "reconstructPar", "-fields", "(U p nut)")
    for d in case.glob("processor*"):
        shed.shutil.rmtree(d)
    return log
