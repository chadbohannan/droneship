"""Write an axisymmetric wedge mesh (Gmsh) for an actuator disk in still air."""
import math


def _segment(length, d_start, d_end):
    """Return (points, progression) for a graded edge from d_start to d_end."""
    if math.isclose(d_start, d_end, rel_tol=0.02):
        return max(2, round(length / d_start)) + 1, 1.0
    n = max(2, round(length * math.log(d_end / d_start) / (d_end - d_start)))
    return n + 1, (d_end / d_start) ** (1.0 / (n - 1))


def write_geo(cfg, path):
    if "duct_profile_mm" in cfg:
        return write_geo_ducted(cfg, path)
    R = cfg["disk_radius_m"]
    h = cfg["disk_thickness_m"]
    dom = cfg["domain_radii"]
    theta = math.radians(cfg["wedge_angle_deg"])
    fine = R / cfg["cells_per_radius"]
    thin = fine * 0.4                 # axial size at the disk
    mid, far = 3 * fine, 90 * fine    # sizes at the near-field edge and boundary

    r = [0.0, R, 2 * R, dom["side"] * R]
    r_size = [(fine, fine), (fine, mid), (mid, far)]
    z = [-dom["down"] * R, -6 * R, -h / 2, h / 2, 3 * R, dom["up"] * R]
    z_size = [(far, mid), (mid, thin), (thin, thin), (thin, mid), (mid, far)]
    nr, nz = len(r), len(z)

    out = []
    pid = lambda i, j: 1 + i + j * nr
    for j, zz in enumerate(z):
        for i, rr in enumerate(r):
            out.append(f"Point({pid(i, j)}) = {{{rr}, 0, {zz}}};")

    horiz = lambda i, j: 1000 + i + j * nr
    vert = lambda i, j: 2000 + i + j * nr
    for j in range(nz):
        for i in range(nr - 1):
            n, q = _segment(r[i + 1] - r[i], *r_size[i])
            out.append(f"Line({horiz(i, j)}) = {{{pid(i, j)}, {pid(i + 1, j)}}};")
            out.append(f"Transfinite Curve {{{horiz(i, j)}}} = {n} Using Progression {q};")
    for j in range(nz - 1):
        for i in range(nr):
            n, q = _segment(z[j + 1] - z[j], *z_size[j])
            out.append(f"Line({vert(i, j)}) = {{{pid(i, j)}, {pid(i, j + 1)}}};")
            out.append(f"Transfinite Curve {{{vert(i, j)}}} = {n} Using Progression {q};")

    surfaces = []
    for j in range(nz - 1):
        for i in range(nr - 1):
            s = 3000 + i + j * nr
            out.append(f"Curve Loop({s}) = {{{horiz(i, j)}, {vert(i + 1, j)}, "
                       f"-{horiz(i, j + 1)}, -{vert(i, j)}}};")
            out.append(f"Plane Surface({s}) = {{{s}}};")
            out.append(f"Transfinite Surface {{{s}}};")
            out.append(f"Recombine Surface {{{s}}};")
            surfaces.append((i, j, s))

    all_s = ", ".join(str(s) for *_, s in surfaces)
    out.append(f"Rotate {{{{0, 0, 1}}, {{0, 0, 0}}, {-theta / 2}}} {{ Surface{{{all_s}}}; }}")

    disk, fluid, back, front, farfield = [], [], [], [], []
    for k, (i, j, s) in enumerate(surfaces):
        out.append(f"e{k}[] = Extrude {{{{0, 0, 1}}, {{0, 0, 0}}, {theta}}} "
                   f"{{ Surface{{{s}}}; Layers{{1}}; Recombine; }};")
        (disk if (i == 0 and j == 2) else fluid).append(f"e{k}[1]")
        back.append(str(s))
        front.append(f"e{k}[0]")
        # Lateral faces follow the curve-loop order: bottom, outer, top, inner.
        # The inner face on the axis is degenerate and is not listed by Gmsh.
        if j == 0:
            farfield.append(f"e{k}[2]")
        if i == nr - 2:
            farfield.append(f"e{k}[3]")
        if j == nz - 2:
            farfield.append(f"e{k}[4]")

    for name, items in (("back", back), ("front", front), ("farfield", farfield)):
        out.append(f'Physical Surface("{name}") = {{{", ".join(items)}}};')
    out.append(f'Physical Volume("fluid") = {{{", ".join(fluid)}}};')
    out.append(f'Physical Volume("disk") = {{{", ".join(disk)}}};')
    path.write_text("\n".join(out) + "\n")


def duct_profile_m(cfg):
    """Duct wall cross-section as (r, z) in metres, z measured from the disk centre."""
    z0 = cfg["rotor_z_mm"]
    return [(r / 1000, (z - z0) / 1000) for r, z in cfg["duct_profile_mm"]]


def _corners(prof, min_turn_deg=45):
    """Indices of polygon vertices where the outline turns by more than `min_turn_deg` (wall-layer fans go there)."""
    out = []
    for k in range(len(prof)):
        (ax, az), (bx, bz), (cx, cz) = prof[k - 1], prof[k], prof[(k + 1) % len(prof)]
        a1, a2 = math.atan2(bz - az, bx - ax), math.atan2(cz - bz, cx - bx)
        if abs((a2 - a1 + math.pi) % (2 * math.pi) - math.pi) > math.radians(min_turn_deg):
            out.append(k)
    return out


def write_geo_ducted(cfg, path):
    """Wedge mesh with an optional duct wall: a structured column over the disk radius on the axis,
    and an unstructured region outside it with the duct cross-section as a hole.

    `duct_profile_mm` is a closed polygon of (r, z) points in the part's frame; `rotor_z_mm` is the
    height of the disk centre in that frame. An empty polygon gives the same mesh layout without a duct.
    """
    R = cfg["disk_radius_m"]
    h = cfg["disk_thickness_m"]
    dom = cfg["domain_radii"]
    theta = math.radians(cfg["wedge_angle_deg"])
    fine = R / cfg["cells_per_radius"]
    thin = fine * 0.4                 # axial size at the disk and inside the duct
    wall = fine * 0.2                 # size at the duct wall and the disk edge
    far = 90 * fine
    prof = duct_profile_m(cfg)

    zs = [z for _, z in prof] or [0.0]
    zlo = min(min(zs) - 0.3 * R, -0.3 * R)
    zhi = max(max(zs) + 0.3 * R, 0.3 * R)
    Rd = dom["side"] * R
    z = [-dom["down"] * R, zlo, -h / 2, h / 2, zhi, dom["up"] * R]
    z_size = [(far, thin), (thin, thin), (thin, thin), (thin, thin), (thin, far)]

    out = ["Mesh.MeshSizeFromPoints = 0;", "Mesh.MeshSizeExtendFromBoundary = 0;",
           "Mesh.MeshSizeFromCurvature = 0;", "Mesh.Algorithm = 6;", "Mesh.RecombinationAlgorithm = 1;"]
    # Column on the axis, r in [0, R]: points 1.., left (axis) and right (r = R) per z level.
    L = lambda j: 1 + 2 * j
    Rp = lambda j: 2 + 2 * j
    for j, zz in enumerate(z):
        out.append(f"Point({L(j)}) = {{0, 0, {zz}}};")
        out.append(f"Point({Rp(j)}) = {{{R}, 0, {zz}}};")
    nr = max(2, round(R / fine)) + 1
    for j in range(len(z)):
        out.append(f"Line({100 + j}) = {{{L(j)}, {Rp(j)}}};")
        out.append(f"Transfinite Curve {{{100 + j}}} = {nr};")
    for j in range(len(z) - 1):
        n, q = _segment(z[j + 1] - z[j], *z_size[j])
        for base, pt in ((200, L), (300, Rp)):
            out.append(f"Line({base + j}) = {{{pt(j)}, {pt(j + 1)}}};")
            out.append(f"Transfinite Curve {{{base + j}}} = {n} Using Progression {q};")
    column = []
    for j in range(len(z) - 1):
        s = 400 + j
        out.append(f"Curve Loop({s}) = {{{100 + j}, {300 + j}, -{100 + j + 1}, -{200 + j}}};")
        out.append(f"Plane Surface({s}) = {{{s}}};")
        out.append(f"Transfinite Surface {{{s}}};")
        out.append(f"Recombine Surface {{{s}}};")
        column.append((j, s))

    # Outer region: corners, far-field lines, then down the column's right edge.
    top = len(z) - 1
    out += [f"Point(20) = {{{Rd}, 0, {z[0]}}};", f"Point(21) = {{{Rd}, 0, {z[top]}}};",
            f"Line(500) = {{{Rp(0)}, 20}};", "Line(501) = {20, 21};", f"Line(502) = {{21, {Rp(top)}}};"]
    outer = ["500", "501", "502"] + [f"-{300 + j}" for j in reversed(range(len(z) - 1))]
    out.append(f"Curve Loop(510) = {{{', '.join(outer)}}};")
    loops = ["510"]
    hole = []
    if prof:
        for k, (r, zz) in enumerate(prof):
            out.append(f"Point({1000 + k}) = {{{r}, 0, {zz}}};")
        for k in range(len(prof)):
            out.append(f"Line({2000 + k}) = {{{1000 + k}, {1000 + (k + 1) % len(prof)}}};")
            hole.append(str(2000 + k))
        out.append(f"Curve Loop(520) = {{{', '.join(hole)}}};")
        loops.append("520")
    out.append(f"Plane Surface(600) = {{{', '.join(loops)}}};")
    out.append("Recombine Surface {600};")

    # Sizes in the outer region: fine at the wall and the disk edge, then growing.
    edge = [2000 + k for k in range(len(prof))]
    out += ["Field[1] = Distance;",
            f"Field[1].PointsList = {{{Rp(2)}, {Rp(3)}}};",
            f"Field[1].CurvesList = {{{', '.join(map(str, edge))}}};" if edge else "",
            "Field[1].Sampling = 200;",
            "Field[2] = Threshold;", "Field[2].InField = 1;",
            f"Field[2].SizeMin = {wall};", f"Field[2].SizeMax = {fine};",
            f"Field[2].DistMin = {wall};", f"Field[2].DistMax = {0.2 * R};", "Field[2].StopAtDistMax = 1;",
            "Field[6] = Threshold;", "Field[6].InField = 1;",
            f"Field[6].SizeMin = {fine};", f"Field[6].SizeMax = {far};",
            f"Field[6].DistMin = {0.2 * R};", f"Field[6].DistMax = {dom['side'] * R * 0.6};",
            "Field[3] = Box;", f"Field[3].VIn = {thin};", f"Field[3].VOut = {far};",
            f"Field[3].XMin = {R}; Field[3].XMax = {1.15 * R};",
            f"Field[3].ZMin = {zlo}; Field[3].ZMax = {zhi}; Field[3].YMin = -1; Field[3].YMax = 1;",
            f"Field[3].Thickness = {0.5 * R};",
            "Field[4] = Box;", f"Field[4].VIn = {fine};", f"Field[4].VOut = {far};",
            f"Field[4].XMin = {R}; Field[4].XMax = {1.4 * R};",
            f"Field[4].ZMin = {-6 * R}; Field[4].ZMax = {zhi}; Field[4].YMin = -1; Field[4].YMax = 1;",
            f"Field[4].Thickness = {2 * R};",
            "Field[5] = Min;", "Field[5].FieldsList = {2, 3, 4, 6};", "Background Field = 5;"]
    layers = cfg.get("wall_layers")
    if layers and edge:                # quad layers on the duct wall, for a wall-resolved (low-Re) mesh
        out += ["Field[7] = BoundaryLayer;", f"Field[7].CurvesList = {{{', '.join(map(str, edge))}}};",
                f"Field[7].Size = {layers['first_m']};", f"Field[7].Ratio = {layers['ratio']};",
                f"Field[7].Thickness = {layers['thickness_m']};", "Field[7].Quads = 1;",
                f"Field[7].FanPointsList = {{{', '.join(str(1000 + k) for k in _corners(prof))}}};"
                if layers.get("fan_corners") else "",
                "BoundaryLayer Field = 7;"]
    out = [line for line in out if line]

    surfaces = [s for _, s in column] + [600]
    out.append(f"Rotate {{{{0, 0, 1}}, {{0, 0, 0}}, {-theta / 2}}} "
               f"{{ Surface{{{', '.join(map(str, surfaces))}}}; }}")
    disk, fluid, back, front, farfield, duct = [], [], [], [], [], []
    for k, (j, s) in enumerate(column):
        out.append(f"c{k}[] = Extrude {{{{0, 0, 1}}, {{0, 0, 0}}, {theta}}} "
                   f"{{ Surface{{{s}}}; Layers{{1}}; Recombine; }};")
        (disk if j == 2 else fluid).append(f"c{k}[1]")
        back.append(str(s))
        front.append(f"c{k}[0]")
        # Lateral faces in curve-loop order: bottom, right, top; the axis face is degenerate.
        if j == 0:
            farfield.append(f"c{k}[2]")
        if j == len(z) - 2:
            farfield.append(f"c{k}[4]")
    out.append("o[] = Extrude {{0, 0, 1}, {0, 0, 0}, " f"{theta}" "} { Surface{600}; Layers{1}; Recombine; };")
    fluid.append("o[1]")
    back.append("600")
    front.append("o[0]")
    farfield += ["o[2]", "o[3]", "o[4]"]                  # bottom, side, top
    first_hole = 2 + len(outer)
    duct += [f"o[{first_hole + k}]" for k in range(len(hole))]

    groups = [("back", back), ("front", front), ("farfield", farfield)] + ([("duct", duct)] if duct else [])
    for name, items in groups:
        out.append(f'Physical Surface("{name}") = {{{", ".join(items)}}};')
    out.append(f'Physical Volume("fluid") = {{{", ".join(fluid)}}};')
    out.append(f'Physical Volume("disk") = {{{", ".join(disk)}}};')
    path.write_text("\n".join(out) + "\n")
