"""Write an axisymmetric wedge mesh (Gmsh) for an actuator disk in still air."""
import math


def _segment(length, d_start, d_end):
    """Return (points, progression) for a graded edge from d_start to d_end."""
    if math.isclose(d_start, d_end, rel_tol=0.02):
        return max(2, round(length / d_start)) + 1, 1.0
    n = max(2, round(length * math.log(d_end / d_start) / (d_end - d_start)))
    return n + 1, (d_end / d_start) ** (1.0 / (n - 1))


def write_geo(cfg, path):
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
