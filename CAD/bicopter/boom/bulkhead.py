"""The frame between the rotors: two printed bulkheads and the tube that ties their tops (PLAN.md, Parts 3), as SolidCraft scripts.

  bulkhead.py           write print.json (one bulkhead, laid flat) and frame.json (both, the tube and the bolts' mass, for
                        airframe/check.py layout)
  bulkhead.py check OUT   mass, fit with the tilt joint, and assembly access
  bulkhead.py figures DIR

Frame: params.py's CAD frame, right side; the left one is the same print turned 180 degrees about z.
"""
import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE.parent / "tilt-joint")]
sys.path.append(str(HERE.parents[2] / "report"))
import cadcheck as cad  # noqa: E402
import evidence  # noqa: E402
import joint as K  # noqa: E402
import params as P  # noqa: E402
from cadcheck import box, cmd, pin, prism, rod  # noqa: E402
from joint import PRINT  # noqa: E402
from params import BULKHEAD as B, GEAR  # noqa: E402

CHECK_RULES = ("access", "check", "steps")
IN, OUT = B["in"], B["in"] + B["t"]
LOW = B["in"] + B["t_low"]
TUBE_Z = P.STANDINS["boom"]["boom"][1][2]


def plate(points, y, **k):
    """A polygon in x, z extruded over the range y."""
    return prism([list(p) for p in points], [0, y[1], 0], [1, 0, 0], [0, 0, 1], y[1] - y[0], **k)


def inset(poly, d):
    """The convex polygon with every side moved in by d; None when nothing is left."""
    n, cx, cz = len(poly), sum(p[0] for p in poly) / len(poly), sum(p[1] for p in poly) / len(poly)
    lines = []
    for (x0, z0), (x1, z1) in zip(poly, poly[1:] + poly[:1]):
        l = math.hypot(x1 - x0, z1 - z0)
        a, b = (z1 - z0) / l, -(x1 - x0) / l
        c = a * x0 + b * z0
        if a * cx + b * cz > c:
            a, b, c = -a, -b, -c
        lines.append((a, b, c - d))
    out = []
    for (a, b, c), (e, f, g) in zip(lines[-1:] + lines[:-1], lines):
        det = a * f - b * e
        out.append(((c * f - b * g) / det, (a * g - c * e) / det))
    return out if all(a * x + b * z <= c + 1e-6 for x, z in out for a, b, c in lines) and n == len(out) else None


def bays():
    """The triangles between the members' centre lines, below the solid part."""
    (t, m, b), s, (a, c), k = B["rail_z"], B["side_x"], B["top_x"], B["mid_x"]
    tl, tr, ml, mr, bl, br, mid = (a, t), (c, t), (-s, m), (s, m), (-s, b), (s, b), (k, m)
    return [[tl, tr, mid], [tl, mid, ml], [tr, mr, mid], [ml, mid, bl], [mid, mr, br], [mid, br, bl]]


def esc_box():
    """The clipped ESC: x, y and z ranges. It lies on the outer face, its lower edge just above the middle rail's top."""
    c = B["clip"]
    w, t, h = c["esc"]
    z = B["rail_z"][1] + B["w"] / 2 + c["gap"]
    return (-w / 2, w / 2), (LOW, LOW + t), (z, z + h)


def clip(name):
    """Joined to the plate: the lower wall with its lip and end stops, on the middle rail, and the bar with its lip above."""
    c, on = B["clip"], dict(targets=[name], operation="join")
    (x0, x1), (y0, y1), (z0, z1) = esc_box()
    g, front = c["gap"], (y1 + c["gap"], y1 + c["gap"] + c["lip_t"])
    s0, s1 = x0 - g - c["stop"], x1 + g + c["stop"]
    out = [box((s0, s1), (y0 - 1, front[1]), (z0 - g - c["wall"], z0 - g), **on), box((s0, s1), (front[0], front[1]), (z0 - g - 0.5, z0 + c["lip"]), **on)]
    out += [box(x, (y0 - 1, front[1]), (z0 - g - 0.5, z0 + c["stop_h"]), **on) for x in ((s0, x0 - g), (x1 + g, s1))]
    b0, b1 = c["bar_x"]
    out += [box((b0, b1), (IN, front[1]), (z1 + g, z1 + g + c["bar_t"]), **on),
            box((c["bite_x"], b1), (front[0], front[1]), (z1 - c["lip"], z1 + g + 0.5), **on)]
    return out


def bar_stress():
    """MPa at the bar's root while it is lifted clear of the ESC's edge, by hand: a cantilever from the diagonal to its lip's middle."""
    c = B["clip"]
    x_root = B["top_x"][0] + (B["mid_x"] - B["top_x"][0]) * (B["rail_z"][0] - esc_box()[2][1]) / (B["rail_z"][0] - B["rail_z"][1]) + B["w"] / 2
    length, lift = (c["bite_x"] + c["bar_x"][1]) / 2 - x_root, c["lip"]
    return 1.5 * P.PRINT["E_MPa"] * c["bar_t"] * lift / length ** 2


def bulkhead(name="bulkhead_r"):
    on = dict(targets=[name])
    join, cut = dict(on, operation="join"), dict(on, operation="cut")
    (x0, x1), top, lx, lz, bot = B["up_x"], B["up_top"], B["low_x"], B["low_top"], B["bottom"]
    c = plate([(x0, lz - 1), (x1, lz - 1), (x1, top - 8), (x1 - 8, top), (x0 + 14, top), (x0, top - 14)], (IN, OUT), body_name=name)
    c += plate([(-lx, bot), (lx, bot), (lx, B["rail_z"][1]), (B["up_x"][1] + 1, lz), (B["up_x"][0] - 1, lz), (-lx, B["rail_z"][1])], (IN, LOW), **join)
    for bay in bays():
        p = inset(bay, B["w"] / 2)
        if p:
            c += plate(p, (IN + B["skin"] if B["skin"] else IN - 1, LOW + 1), **cut)
    c += [rod(B["node_r"], (IN, LOW), x, z, **join) for x, z in B["tray_holes"]]
    c += [rod(B["socket_r"], (IN - B["socket_l"], OUT), 0, TUBE_Z, **join)]
    fx, fy, fz = B["foot"]
    c += [box((s * B["foot_x"] - fx / 2, s * B["foot_x"] + fx / 2), (LOW - 0.5, IN + 3 + fy), (bot, bot + fz), **join) for s in (-1, 1)]
    if B["clip"]:
        c += clip(name)
    if K.SHAFT:   # airframe/9: the bushing's boss, the servo's ears and the stop are printed here; no window, no joint screws
        y = (IN - B["socket_l"] - 1, OUT)   # ends at the face: beyond it the cut would nick the boss's top and leave a sliver
        c += K.housing(name) + [rod(P.boom_od / 2 + B["tube_gap"], y, 0, TUBE_Z, **cut)] + K.bore(name)
    else:
        y, g, J = (IN - B["socket_l"] - 1, OUT + 1), B["window_gap"], K.J
        # the coupling's clearance runs inboard along it when the servo sits inside the body (tilt-joint/7), under the tube's socket
        c += [box((J["ear_aft"][0] - g, J["ear_fore"][1] + g), (IN - 1, OUT + 1), (-J["ear_z"] - g, J["ear_z"] + g), **cut),
              rod(J["coupling_r"] + B["coupling_gap"], (min(IN, K.COUPLING[0]) - 1, OUT + 1), **cut), rod(P.boom_od / 2 + B["tube_gap"], y, 0, TUBE_Z, **cut)]
        c += [rod(B["bolt_hole_r"], (IN - 1, OUT + 1), x, z, **cut) for x, z in K.BOLTS]
    c += [rod(B["bolt_hole_r"], (IN - 1, LOW + 1), x, z, **cut) for x, z in B["tray_holes"]]
    c += [pin(B["foot_hole_r"], s * B["foot_x"], IN + 3 + fy / 2, (bot - 1, bot + GEAR["socket_l"] + 0.5), **cut) for s in (-1, 1)]   # the wire foot's blind hole
    return c


def plain():
    """The bulkhead without its clip, to weigh the clip."""
    keep, B["clip"] = B["clip"], None
    try:
        return bulkhead()
    finally:
        B["clip"] = keep


def tube(name="boom"):
    return [rod(P.boom_od / 2, (-OUT, OUT), 0, TUBE_Z, body_name=name), rod(P.boom_od / 2 - 1, (-OUT - 1, OUT + 1), 0, TUBE_Z, operation="cut", targets=[name])]


def frame(weighed=True):
    """Both bulkheads, the tube, the ESCs in their clips, and the bolts' mass spread on each as in the stand-in."""
    left = [*bulkhead("bulkhead_l"), cmd("solid.move", bodies=["bulkhead_l"], matrix=[[-1, 0, 0, 0], [0, -1, 0, 0], [0, 0, 1, 0]])]
    c = bulkhead() + left + tube()
    S = P.STANDINS["boom"]
    for s in "rl":
        m, (x, y, z), (a, b, h) = S[f"hardware_{s}"]
        c += [box((x - a / 2, x + a / 2), (y - b / 2, y + b / 2), (z - h / 2, z + h / 2), body_name=f"hardware_{s}")]
    if B["clip"]:
        for side, turn in (("r", 1), ("l", -1)):
            x, y, z = esc_box()
            c += [box(*(tuple(sorted((turn * a, turn * b))) for a, b in (x, y)), z, body_name=f"esc_{side}")]
    if not weighed:
        return c
    v = cad.volumes(c)
    for b, x in v.items():
        rho = PRINT if b.startswith("bulkhead") else S[b][0] / x * 1000
        c += [cmd("material.create", name=f"mat_{b}", density_g_cm3=rho), cmd("material.assign", bodies=b, material=f"mat_{b}")]
    return c


def joint():
    return ([] if K.SHAFT else K.block()) + K.bought() + K.fasteners()   # the shaft drive's boss is this part


def steps():
    far, y0, G_R = 60, IN, GEAR["wire_d"] / 2
    unit = [box((K.J["ear_aft"][0], K.J["ear_fore"][1]), (y0 - 30, y0 + 20), (-K.J["ear_z"], K.J["ear_z"])), rod(K.J["coupling_r"], (K.COUPLING[0], y0 + 25))]
    s = [("slide the tube into its socket from inside", [rod(P.boom_od / 2, (0, OUT), 0, TUBE_Z)], ["bulkhead_r"]),
         *([] if K.SHAFT else [("pass the joint through the window", unit, ["bulkhead_r", "boom"])])]
    s += [(f"hold joint nut {i + 1} from inside", [rod(3.2, (IN - 20, IN), x, z)], ["bulkhead_r", "boom", "servo", "servo_motor", "joint_block"]) for i, (x, z) in enumerate(K.BOLTS)]
    s += [(f"drive enclosure screw {i + 1} from outside", [rod(2.5, (LOW, LOW + 25), x, z)], ["bulkhead_r"] + ([] if K.SHAFT else ["joint_block"])) for i, (x, z) in enumerate(B["tray_holes"])]
    s += [(f"push wire foot {i + 1} up into its leg", [pin(G_R, x, IN + 3 + B["foot"][1] / 2, (B["bottom"] - far, B["bottom"]))], ["bulkhead_r"]) for i, x in enumerate((-B["foot_x"], B["foot_x"]))]
    if B["clip"]:
        (x0, x1), (y0, y1), (z0, z1) = esc_box()
        s += [("lay the ESC in its clip", [box((x0, x1), (y0 + 0.01, y1), (z0, z1))], ["bulkhead_r"])]
    m, (x, y, z), (a, b, h) = P.STANDINS["battery-rail"]["battery"]
    return s + [("slide the battery out forward", [box((x - a / 2, x + a / 2 + 100), (y - b / 2, y + b / 2), (z - h / 2, z + h / 2))], ["bulkhead_r"])]


def check(out):
    every = bulkhead() + tube() + joint()
    v = cad.volumes(every, ["bulkhead_r", "boom", *cad.names(joint())])
    over, st = cad.overlaps(every, ["bulkhead_r", "boom"], ["bulkhead_r", "boom", *cad.names(joint())]), cad.access(every, steps())
    d = dict(volume_mm3=v["bulkhead_r"], mass_g=v["bulkhead_r"] * PRINT / 1000, overlap_mm3=cad.total(over), overlaps=[[i["a"], i["b"], i["volume_mm3"]] for i in over],
             coupling_gap_mm=cad.gaps(every, [K.COUPLING_BODY], ["bulkhead_r"])[K.COUPLING_BODY], blocked_steps=cad.blocked(st), steps=st)
    if B["clip"]:
        d.update(clip_mass_g=(v["bulkhead_r"] - cad.volumes([*plain()], ["bulkhead_r"])["bulkhead_r"]) * PRINT / 1000, bar_stress_MPa=bar_stress())
    evidence.write(out, "CAD/bicopter/boom/bulkhead.py check", **d)
    cad.report(d, st)


def figures(folder):
    t = "CAD/bicopter/boom/bulkhead.py figures"
    if B["clip"]:
        about = [[-1, 0, 0, 0], [0, -1, 0, 0], [0, 0, 1, 0]]   # turned round, to look at the outer face
        for png, more in (("clip", [box(*esc_box(), body_name="esc")]), ("clip_empty", [])):
            c = bulkhead() + more
            cad.figure(f"{folder}/{png}.png", c + [cmd("solid.move", bodies=cad.names(c), matrix=about)], hide=[], tool=t)
    cad.figure(f"{folder}/bulkhead.png", bulkhead(), "right", tool=t)
    cad.figure(f"{folder}/frame.png", frame(weighed=False) + joint(), hide=[], tool=t)
    cad.figure(f"{folder}/frame_right.png", frame(weighed=False) + joint(), "right", hide=[], tool=t)


def main():
    if sys.argv[1:2] == ["check"]:
        return check(sys.argv[2])
    if sys.argv[1:2] == ["figures"]:
        return figures(sys.argv[2])
    flip = cmd("solid.move", bodies=["bulkhead_r"], matrix=[[1, 0, 0, 0], [0, 0, 1, 0], [0, -1, 0, OUT]])
    (HERE / "print.json").write_text(json.dumps([*bulkhead(), flip], indent=1) + "\n")
    (HERE / "frame.json").write_text(json.dumps(frame(), indent=1) + "\n")


if __name__ == "__main__":
    main()
