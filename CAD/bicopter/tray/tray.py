"""The enclosure between the bulkheads (PLAN.md, Parts 4): one printed ABS box, open at the top, holding the Raspberry Pi with its
Navio2, the power wiring and the receiver. The bulkheads are its sides: each is screwed to it at four bosses (params.BULKHEAD
tray_holes), so the enclosure ties them and keeps the frame square.

  tray.py               write tray.json: the enclosure and the electronics' stand-ins, for airframe/check.py layout
  tray.py check OUT     mass, fit of the electronics, and access to the SD card and USB ports (R12)
  tray.py figures DIR

Frame: params.py's CAD frame. The Pi lies with its USB and Ethernet end forward and its SD card aft.
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent)]
sys.path.append(str(HERE.parents[2] / "report"))
import cadcheck as cad  # noqa: E402
import evidence  # noqa: E402
import params as P  # noqa: E402
from cadcheck import box, cmd, pin, rod  # noqa: E402
from params import TRAY as T  # noqa: E402

CHECK_RULES = ("check", "steps", "parts")
PRINT = P.PRINT["density_g_cm3"]
IN = P.BULKHEAD["in"]                 # the bulkhead's inner face
Y = IN - T["side_gap"]                # the box's sides stop short of the bulkheads; only the bosses touch them
X0, X1 = T["x"]
F1 = T["floor_top"]
F0 = F1 - T["floor_t"]
PI = P.STANDINS["tray"]["pi_navio"]   # (mass, centre, size)
PI_BOTTOM = PI[1][2] - PI[2][2] / 2


def holes():
    """The Pi's four mounting holes, (x, y): 58 x 49 mm, 3.5 mm in from the SD card's end."""
    x0 = PI[1][0] - PI[2][0] / 2
    return [(x0 + dx, s * 24.5) for dx in (3.5, 61.5) for s in (-1, 1)]


def enclosure(name="tray"):
    on = dict(targets=[name])
    join, cut = dict(on, operation="join"), dict(on, operation="cut")
    w, top = T["wall_t"], T["top"]
    c = [box((X0, X1), (-Y, Y), (F0, F1), body_name=name)]
    c += [box((X0, X0 + w), (-Y, Y), (F0, top), **join), box((X1 - w, X1), (-Y, Y), (F0, top), **join)]
    rw, rh, rz = T["rail"]
    for s in (-1, 1):
        y = sorted((s * Y, s * (Y - rw)))
        c += [box((X0, X1), y, (rz - rh / 2, rz + rh / 2), **join)]
        if T["brace"]:   # the side's diagonals, from each upper boss down to the floor's corners
            for (x, z) in P.BULKHEAD["tray_holes"][:2]:
                for xe in (X0 + w, X1 - w):
                    c += brace((x, z), (xe, F1), y, join)
    for x, z in P.BULKHEAD["tray_holes"]:
        for s in (-1, 1):
            c += [rod(T["boss_r"], sorted((s * (IN - T["boss_l"]), s * IN)), x, z, **join)]
    px, py, pt = T["corner_pad"]   # the floor made thicker, underneath, at its four corners, where the lower bosses lift it on landing
    if pt:
        for sx in (-1, 1):
            for sy in (-1, 1):
                c += [box(sorted((sx * px, sx * (X1 - 0.01))), sorted((sy * py, sy * Y)), (F0 - pt, F0 + 0.01), **join)]
    if T["boss_to_wall"]:   # each lower boss joined to its end wall, so that the leg's pull goes into the wall's plane
        for x, z in P.BULKHEAD["tray_holes"][2:]:
            xw = X1 - w if x > 0 else X0 + w
            for s in (-1, 1):
                inner = x - T["boss_r"] if x > 0 else x + T["boss_r"]
                c += [box(sorted((inner, xw + (0.01 if x > 0 else -0.01))), sorted((s * (IN - T["boss_l"]), s * Y)), (F1 - 0.5, z + T["boss_r"]), **join)]
    for x, y in holes():
        c += [pin(T["standoff_r"], x, y, (F1 - 0.01, PI_BOTTOM), **join)]
    # cut-outs: the floor's bays, the ports, the screws' inserts and the Pi's screws
    for x, y in T["floor_holes"]:
        c += [box(x, y, (F0 - 1, F1 + 1), **cut)]
    for (x, y, z) in T["openings"].values():
        c += [box(x, y, z, **cut)]
    for x, z in P.BULKHEAD["tray_holes"]:
        for s in (-1, 1):
            c += [rod(T["insert_r"], sorted((s * (IN - T["insert_l"]), s * (IN + 1))), x, z, **cut)]
    for x, y in holes():
        c += [pin(T["pilot_r"], x, y, (F0 - 1, PI_BOTTOM + 1), **cut)]
    return c


def brace(a, b, y, join):
    """A square member of the rail's section from point a to point b, both (x, z), over y."""
    import math
    (x0, z0), (x1, z1) = a, b
    h = T["rail"][1] / 2
    n = (-(z1 - z0), x1 - x0)
    l = math.hypot(*n)
    n = (n[0] / l * h, n[1] / l * h)
    pts = [(x0 + n[0], z0 + n[1]), (x1 + n[0], z1 + n[1]), (x1 - n[0], z1 - n[1]), (x0 - n[0], z0 - n[1])]
    return cad.prism([list(p) for p in pts], [0, y[1], 0], [1, 0, 0], [0, 0, 1], y[1] - y[0], **join)


def enclosure_mass():
    """The printed enclosure's mass, g."""
    return cad.volumes(enclosure())["tray"] * PRINT / 1000


def contents():
    """The electronics' stand-ins: the Pi on its standoffs, the power wiring and the receiver on the floor."""
    out = []
    for b, (m, c, s) in P.STANDINS["tray"].items():
        if b != "tray":
            out.append((b, m, box(*[(c[i] - s[i] / 2, c[i] + s[i] / 2) for i in range(3)], body_name=b)))
    return out


def part():
    """The enclosure and its contents, each with its mass, for the layout check."""
    c = enclosure()
    for b, m, made in contents():
        c.append(made)
    v = cad.volumes(c)
    masses = {b: m for b, m, _ in contents()}
    for b, x in v.items():
        rho = PRINT if b == "tray" else masses[b] / x * 1000
        c += [cmd("material.create", name=f"mat_{b}", density_g_cm3=rho), cmd("material.assign", bodies=b, material=f"mat_{b}")]
    return c


def steps():
    """Assembly and use, each a swept path against what is in place: the SD card and a USB plug reach the Pi from outside (R12),
    and each enclosure screw is driven through the bulkhead from outside."""
    sd = box((PI[1][0] - PI[2][0] / 2 - 40, PI[1][0] - PI[2][0] / 2 + 2), (-6, 6), (PI_BOTTOM - 2.5, PI_BOTTOM - 0.5))
    (y, z) = T["usb_plug"]
    plug = box((PI[1][0] + PI[2][0] / 2 - 1, PI[1][0] + PI[2][0] / 2 + 40), y, z)
    lid = box((X0 + 1, X1 - 1), (-PI[2][1] / 2, PI[2][1] / 2), (PI_BOTTOM, PI_BOTTOM + 80))
    return [("insert the SD card from aft", [sd], ["tray"]),
            ("plug a USB lead in from forward", [plug], ["tray"]),
            ("lower the Pi onto its standoffs from above", [lid], ["tray"])]


def check(out):
    every = part()
    inside = [b for b, _, _ in contents()]
    v = cad.volumes(every)
    over = cad.overlaps(every, ["tray"], inside)
    g = cad.gaps(every, inside, ["tray"])
    st = cad.access(every, steps())
    d = dict(volume_mm3=v["tray"], mass_g=v["tray"] * PRINT / 1000, overlap_mm3=cad.total(over),
             overlaps=[[i["a"], i["b"], i["volume_mm3"]] for i in over], gaps_mm=g, blocked_steps=cad.blocked(st), steps=st)
    evidence.write(out, "CAD/bicopter/tray/tray.py check", **d)
    cad.report(d, st)


def figures(folder):
    t = "CAD/bicopter/tray/tray.py figures"
    cad.figure(f"{folder}/enclosure.png", enclosure(), "iso", tool=t)
    cad.figure(f"{folder}/filled.png", part(), "iso", hide=[], tool=t)
    cad.figure(f"{folder}/filled_right.png", part(), "right", hide=[], tool=t)  # the second view of the subassembly


def main():
    if sys.argv[1:2] == ["check"]:
        return check(sys.argv[2])
    if sys.argv[1:2] == ["figures"]:
        return figures(sys.argv[2])
    (HERE / "tray.json").write_text(json.dumps(part(), indent=1) + "\n")


if __name__ == "__main__":
    main()
