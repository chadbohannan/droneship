"""The battery bay under the enclosure (PLAN.md, Parts 5): a printed ABS floor and a fore web, between the bulkheads' lower trusses.

  bay.py                write bay.json: the floor, the web, the battery and the position sensor, for airframe/check.py layout
  bay.py check OUT      mass, fit of the battery and the sensor, and the battery's way out (R12)
  bay.py figures DIR

The floor is a flat truss: a lip along each bulkhead's bottom rail, solvent-welded to its inner face (ABS to ABS), so that the floor
ties the rails across (boom/7); two cross beams that the battery rests on; a bar at each end; and an X between, which makes the floor
a stiff diaphragm that carries sideways load to the fore end. There an X-braced web, welded to the bulkheads' end members, carries it
up to the enclosure's level, so the bay does not sway when the craft lands sliding sideways. The aft end is open: the battery slides
out aft once its strap is undone, without tools (R12). The position sensor hangs under a plate between the cross beams, looking down.

Frame: params.py's CAD frame. The floor prints flat (layers square to z), the web flat on its face (layers square to x).
"""
import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent)]
sys.path.append(str(HERE.parents[2] / "report"))
import cadcheck as cad  # noqa: E402
import evidence  # noqa: E402
import params as P  # noqa: E402
from cadcheck import box, cmd  # noqa: E402
from params import BAY as A  # noqa: E402

CHECK_RULES = ("check", "steps")
PRINT = P.PRINT["density_g_cm3"]
IN = P.BULKHEAD["in"]
RAIL = P.BULKHEAD["rail_z"][2]           # the bottom rail's centre line
BOTTOM = P.BULKHEAD["bottom"]
Y = IN                                   # the lips bear on the bulkheads' inner faces
BATT = P.STANDINS["battery-rail"]["battery"]
SENSOR = P.STANDINS["battery-rail"]["position_sensor"]
TOP = BATT[1][2] - BATT[2][2] / 2        # the battery's underside, on the cross beams


def bar(a, b, w, h, z, name, join=True):
    """A straight member of width w (in plane) and height h (in z, up to z) from a to b, both (x, y), in the floor's plane."""
    (x0, y0), (x1, y1) = a, b
    l = math.hypot(x1 - x0, y1 - y0)
    nx, ny = -(y1 - y0) / l * w / 2, (x1 - x0) / l * w / 2
    pts = [[x0 + nx, y0 + ny], [x1 + nx, y1 + ny], [x1 - nx, y1 - ny], [x0 - nx, y0 - ny]]
    k = dict(operation="join", targets=[name]) if join else dict(body_name=name)
    return cad.prism(pts, [0, 0, z - h], [1, 0, 0], [0, 1, 0], h, **k)


def strut(a, b, w, t, x, name):
    """A member of width w in the web's plane (y, z) and thickness t along x, centred on x, from a to b, both (y, z)."""
    (y0, z0), (y1, z1) = a, b
    l = math.hypot(y1 - y0, z1 - z0)
    ny, nz = -(z1 - z0) / l * w / 2, (y1 - y0) / l * w / 2
    pts = [[y0 + ny, z0 + nz], [y1 + ny, z1 + nz], [y1 - ny, z1 - nz], [y0 - ny, z0 - nz]]
    return cad.prism(pts, [x - t / 2, 0, 0], [0, 1, 0], [0, 0, 1], t, operation="join", targets=[name])


def floor(name="floor"):
    lx, (lt, lh) = A["lip_x"], A["lip"]
    bw, bh = A["beam"]
    ew, eh = A["end_bar"]
    dw, dh = A["diagonal"]
    yi = Y - lt                            # the lips' inner face
    c = [box((-lx, lx), (yi, Y), (BOTTOM + A["lip_lift"], BOTTOM + A["lip_lift"] + lh), body_name=name)]
    c += [box((-lx, lx), (-Y, -yi), (BOTTOM + A["lip_lift"], BOTTOM + A["lip_lift"] + lh), operation="join", targets=[name])]
    for x in A["beam_x"]:
        c += [box((x - bw / 2, x + bw / 2), (-yi - 0.01, yi + 0.01), (TOP - bh, TOP), operation="join", targets=[name])]
    for x in (-lx + ew / 2, lx - ew / 2):
        c += [box((x - ew / 2, x + ew / 2), (-yi - 0.01, yi + 0.01), (TOP - bh, TOP - bh + eh), operation="join", targets=[name])]
    e = lx - ew / 2
    for s in (-1, 1):
        c += bar((-e, -s * yi), (e, s * yi), dw, dh, TOP - bh + dh, name)
    sx, sy = A["sensor_plate"]
    c += [box((-sx / 2, sx / 2), (-sy / 2, sy / 2), (TOP - bh, TOP - bh + A["sensor_plate_t"]), operation="join", targets=[name])]
    return c


def web(name="web_f"):
    """The fore web: an X in the plane square to x, from the floor's fore corners up to the bulkheads' mid rail, with a bar along
    each edge that bears on a bulkhead's end member."""
    x, t = A["web_x"], A["web_t"]
    w, top = A["web_w"], A["web_top"]
    z0 = TOP - A["beam"][1] + A["end_bar"][1]   # on the fore end bar
    c = [box((x - t / 2, x + t / 2), (IN - w, IN), (z0, top), body_name=name),
         box((x - t / 2, x + t / 2), (-IN, -IN + w), (z0, top), operation="join", targets=[name])]
    for s in (-1, 1):
        c += strut((s * (IN - w / 2), z0 + w / 2), (-s * (IN - w / 2), top - w / 2), w, t, x, name)
    return c


def mass():
    """The printed floor's and web's mass together, g."""
    v = cad.volumes(floor() + web())
    return (v["floor"] + v["web_f"]) * PRINT / 1000


def contents():
    """The battery on the cross beams and the sensor under its plate: (name, mass, commands)."""
    out = []
    for b, (m, c, s) in ((k, P.STANDINS["battery-rail"][k]) for k in ("battery", "position_sensor")):
        if b == "position_sensor":
            top = TOP - A["beam"][1]
            c = [c[0], c[1], top - s[2] / 2]
        out.append((b, m, box(*[(c[i] - s[i] / 2, c[i] + s[i] / 2) for i in range(3)], body_name=b)))
    return out


def part():
    c = floor() + web()
    for _, _, made in contents():
        c.append(made)
    v = cad.volumes(c)
    masses = {b: m for b, m, _ in contents()}
    for b, x in v.items():
        rho = PRINT if b in ("floor", "web_f") else masses[b] / x * 1000
        c += [cmd("material.create", name=f"mat_{b}", density_g_cm3=rho), cmd("material.assign", bodies=b, material=f"mat_{b}")]
    return c


def steps():
    """The battery slides out aft, past everything in the bay, once its strap is undone (R12)."""
    m, (x, y, z), (a, b, h) = BATT
    return [("slide the battery out aft", [box((x - a / 2 - 120, x + a / 2 - 0.5), (y - b / 2, y + b / 2), (z - h / 2 + 0.2, z + h / 2))], ["floor", "web_f"])]


def check(out):
    every = part()
    printed = ["floor", "web_f"]
    inside = [b for b, _, _ in contents()]
    v = cad.volumes(every)
    over = cad.overlaps(every, printed, inside)
    st = cad.access(every, steps())
    d = dict(floor_g=v["floor"] * PRINT / 1000, web_g=v["web_f"] * PRINT / 1000, mass_g=(v["floor"] + v["web_f"]) * PRINT / 1000,
             overlap_mm3=cad.total(over), overlaps=[[i["a"], i["b"], i["volume_mm3"]] for i in over],
             gaps_mm=cad.gaps(every, inside, printed), blocked_steps=cad.blocked(st), steps=st)
    evidence.write(out, "CAD/bicopter/battery-rail/bay.py check", **d)
    cad.report(d, st)


def figures(folder):
    t = "CAD/bicopter/battery-rail/bay.py figures"
    cad.figure(f"{folder}/bay.png", floor() + web(), "iso", tool=t)
    cad.figure(f"{folder}/bay_filled.png", part(), "iso", hide=[], tool=t)  # the subassembly: with the battery and the sensor
    cad.figure(f"{folder}/bay_filled_right.png", part(), "right", hide=[], tool=t)


def main():
    if sys.argv[1:2] == ["check"]:
        return check(sys.argv[2])
    if sys.argv[1:2] == ["figures"]:
        return figures(sys.argv[2])
    (HERE / "bay.json").write_text(json.dumps(part(), indent=1) + "\n")


if __name__ == "__main__":
    main()
