"""The right-hand tilt joint (PLAN.md, Parts 2) as SolidCraft scripts.

  joint.py            write block.json (the printed part alone, on its print bed: nose down)
                      and joint.json (block and bought parts in place, for airframe/check.py layout)
  joint.py check OUT  overlaps between all parts, and every assembly step's path and tool access

CAD frame of params.py: the tilt axis is y, the servo inboard (small y), the pod outboard. J holds every dimension, mm.
"""
import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.append(str(HERE.parents[2] / "report"))
import cadcheck as cad  # noqa: E402
import evidence  # noqa: E402
import params as P  # noqa: E402
from cadcheck import box, cmd, pin, rod  # noqa: E402
from params import JOINT as J  # noqa: E402

CHECK_RULES = ("PRINT", "bulkhead", "check", "fasteners", "pod", "steps")  # what tests the joint; the rest is its design

PRINT = P.PRINT["density_g_cm3"]


# positions along the axis
CASE_TOP = J["case_top"]
FLANGE = CASE_TOP - J["flange_below_top"]                      # the servo flange's outboard face
COUPLING = (CASE_TOP + J["coupling_gap"], CASE_TOP + J["coupling_gap"] + J["coupling_l"])
IN = (COUPLING[1] + J["bearing_gap"], COUPLING[1] + J["bearing_gap"] + P.bearing_w)   # inner bearing, flange inboard
OUT = (IN[0] + P.bearing_spacing, IN[1] + P.bearing_spacing)                          # outer bearing, flange outboard
SEAT_IN, SEAT_OUT = IN[0] + P.bearing_flange_w, OUT[1] - P.bearing_flange_w
COLLAR = (OUT[0] - J["collar_l"], OUT[0])
PLATE = (J["bulkhead_out"], J["bulkhead_out"] + J["plate_t"])
CLAMP_SERVO, CLAMP_AXLE = COUPLING[0] + J["clamp_from_end"], COUPLING[1] - J["clamp_from_end"]
SCREWS = [(x, z) for x in J["flange_holes_x"] for z in (-J["flange_hole_z"], J["flange_hole_z"])]
BOLTS = [(x, z) for x in J["bolt_x"] for z in (-J["bolt_z"], J["bolt_z"])]


def block(name="joint_block"):
    on = dict(targets=[name])
    join, cut = dict(on, operation="join"), dict(on, operation="cut")
    c = [box(J["plate_x"], PLATE, (-J["plate_z"], J["plate_z"]), body_name=name)]
    c += [rod(J["barrel_r"], (PLATE[0], SEAT_IN + 2), **join),
          cmd("solid.cone", base=[0, PLATE[1], 0], axis="Y", radius=J["skirt_r"], top_radius=J["barrel_r"],
              height=J["skirt_h"], **join),
          rod(J["nose_r"], (SEAT_IN + 2, SEAT_OUT - J["stop_l"]), **join),
          rod(J["nose_thin_r"], (SEAT_OUT - J["stop_l"], SEAT_OUT), **join)]
    # stops: the nose's last stop_l keeps its full radius only around the top; the pod's tab hangs below the axle and
    # meets the ends of this sector at +-tilt_stop
    half = 180 - P.tilt_stop - J["tab_half_deg"]
    n = 24
    arc = [(math.radians(90 - half + 2 * half * i / n)) for i in range(n + 1)]
    ring = [[r * math.cos(a), r * math.sin(a)] for r, aa in ((J["nose_r"], arc), (J["nose_thin_r"] - 0.5, arc[::-1])) for a in aa]
    c += [cmd("sketch.create", plane={"origin": [0, SEAT_OUT, 0], "x_dir": [1, 0, 0], "y_dir": [0, 0, 1]}),
          cmd("sketch.line", points=ring, closed=True), cmd("sketch.finish"),
          cmd("solid.extrude", distance=J["stop_l"], **join)]
    for x in (J["ear_fore"], J["ear_aft"]):
        c.append(box(x, (FLANGE, PLATE[0] + 0.5), (-J["ear_z"], J["ear_z"]), **join))
    c += [rod(J["cavity_r"], (CASE_TOP, SEAT_IN), **cut), rod(P.bearing_d / 2, (SEAT_IN - 1, SEAT_OUT + 1), **cut)]
    c.append(rod(J["ear_relief_r"], (FLANGE - 1, CASE_TOP + 0.5), **cut))  # lets the coupling slide past the front ear
    c += [rod(J["screw_pilot_r"], (FLANGE - 1, FLANGE + J["screw_depth"]), x, z, **cut) for x, z in SCREWS]
    c += [rod(J["bolt_hole_r"], (PLATE[0] - 1, PLATE[1] + 1), x, z, **cut) for x, z in BOLTS]
    w, r = J["clamp_window"], J["clamp_x"]
    c += [box((r - w / 2, r + w / 2), (PLATE[0] - 1, CLAMP_SERVO + w / 2), (-J["plate_z"] - 1, 0), **cut),
          box((r - w / 2, r + w / 2), (CLAMP_AXLE - w / 2, CLAMP_AXLE + w / 2), (-J["barrel_r"] - 1, 0), **cut),
          pin(J["collar_hole_r"], 0, sum(COLLAR) / 2, (-J["nose_r"] - 1, 0), **cut)]
    return c


def ring(name, r, y, flange=None):
    c = [rod(r, y, body_name=name)]
    if flange:
        c.append(rod(P.bearing_flange_d / 2, flange, operation="join", targets=[name]))
    return c + [rod(P.axle_d / 2, (y[0] - 1, y[1] + 1), operation="cut", targets=[name])]


def servo():
    f = (FLANGE - J["flange_t"], FLANGE)
    c = [box(J["case_x"], (CASE_TOP - J["case_h"], CASE_TOP), (-4, 4), body_name="servo"),
         box(J["flange_x"], f, (-4, 4), operation="join", targets=["servo"]),
         rod(J["spline_r"], (CASE_TOP - 1, CASE_TOP + J["spline_l"]), operation="join", targets=["servo"])]
    c += [rod(0.75, (f[0] - 0.5, f[1] + 0.5), x, z, operation="cut", targets=["servo"]) for x, z in SCREWS]
    m = P.STANDINS["tilt-joint"]["servo_motor"]
    return c + [cmd("solid.box", center=m[1], length=m[2][0], width=m[2][1], height=m[2][2], body_name="servo_motor")]


def bought():
    return (servo() + ring("coupling", J["coupling_r"], COUPLING)
            + ring("bearing_in", P.bearing_d / 2, IN, (IN[0], SEAT_IN))
            + ring("bearing_out", P.bearing_d / 2, OUT, (SEAT_OUT, OUT[1])) + ring("collar", J["collar_r"], COLLAR))


def fasteners():
    c = []
    for i, (x, z) in enumerate(SCREWS):  # threads at the pilot hole's size
        h = FLANGE - J["flange_t"]
        c += [rod(J["screw_pilot_r"], (h, FLANGE + J["screw_depth"] - 0.5), x, z, body_name=f"screw_{i}"),
              rod(1.3, (h - 1, h), x, z, operation="join", targets=[f"screw_{i}"])]
    for i, (x, z) in enumerate(BOLTS):
        c += [rod(1.25, (PLATE[0] - 6, PLATE[1]), x, z, body_name=f"bolt_{i}"),
              rod(2.25, (PLATE[1], PLATE[1] + 2.5), x, z, operation="join", targets=[f"bolt_{i}"]),
              rod(2.9, (PLATE[0] - 5, PLATE[0] - 3), x, z, body_name=f"nut_{i}"),
              rod(1.25, (PLATE[0] - 6, PLATE[0] - 2), x, z, operation="cut", targets=[f"nut_{i}"])]
    return c


def bulkhead():
    """The bulkhead's upper plate with the window this joint needs, and the cross tube."""
    y, (_, c, s) = (PLATE[0] - 3, PLATE[0]), P.STANDINS["boom"]["upper_r"]
    g, on = J["window_gap"], dict(operation="cut", targets=["bulkhead"])
    tz = P.STANDINS["boom"]["boom"][1][2]
    cy = (y[0] - 1, y[1] + 1)
    return [box((c[0] - s[0] / 2, c[0] + s[0] / 2), y, (c[2] - s[2] / 2, c[2] + s[2] / 2), body_name="bulkhead"),
            box((J["ear_aft"][0] - g, J["ear_fore"][1] + g), cy, (-J["ear_z"] - g, J["ear_z"] + g), **on),
            rod(J["coupling_r"] + J["window_coupling_gap"], cy, **on), rod(P.boom_od / 2, cy, 0, tz, **on)
            ] + [rod(J["bolt_hole_r"], cy, x, z, **on) for x, z in BOLTS] + [
            rod(P.boom_od / 2, (0, PLATE[0]), 0, tz, body_name="tube")]


def weighed(cmds, masses):
    """Give each body the density that makes its mass; the block, the print's."""
    vol = cad.volumes(cmds)
    out = list(cmds)
    for b, v in vol.items():
        rho = PRINT if b == "joint_block" else masses[b] / v * 1000
        out += [cmd("material.create", name=f"mat_{b}", density_g_cm3=rho), cmd("material.assign", bodies=b, material=f"mat_{b}")]
    return out


def steps():
    """(step, what moves or which tool, its swept volume as solids, bodies already in place)."""
    blk, far = ["joint_block"], 60
    drv = lambda x, y: pin(1.25, x, y, (-far, -math.sqrt(J["coupling_r"] ** 2 - J["clamp_x"] ** 2)))  # noqa: E731
    s = [("press the inner bearing in from the servo side", [rod(P.bearing_flange_d / 2, (CASE_TOP - 30, SEAT_IN))], blk),
         ("drop the collar in from outside", [rod(J["collar_r"], (COLLAR[0], OUT[1] + 20))], blk + ["bearing_in"]),
         ("press the outer bearing in from outside", [rod(P.bearing_flange_d / 2, (SEAT_OUT, OUT[1] + 20)), rod(P.bearing_d / 2, OUT)],
          blk + ["bearing_in", "collar"]),
         ("slide the coupling in from the servo side", [rod(J["coupling_r"], (CASE_TOP - 30, COUPLING[1]))], blk + ["bearing_in"]),
         ("offer the servo up", [box(J["case_x"], (CASE_TOP - 40, CASE_TOP), (-4, 4)), box(J["flange_x"], (FLANGE - 40, FLANGE), (-4, 4)),
                                 rod(J["spline_r"], (CASE_TOP - 1, CASE_TOP + J["spline_l"]))], blk + ["coupling", "bearing_in"])]
    head = FLANGE - J["flange_t"]
    s += [(f"drive servo screw {i + 1}", [rod(1.3, (head - 3, head), x, z), rod(1.25, (head - far, head - 1), x, z)],
           blk + ["servo", "servo_motor"]) for i, (x, z) in enumerate(SCREWS)]
    s += [("tighten the coupling on the spline, from below", [drv(J["clamp_x"], CLAMP_SERVO)], blk + ["servo", "servo_motor"]),
          ("pass the unit through the bulkhead window",
           [box((J["ear_aft"][0], J["ear_fore"][1]), (PLATE[0] - 40, PLATE[0]), (-J["ear_z"], J["ear_z"])),
            rod(J["coupling_r"], (COUPLING[0], PLATE[0] + 20))], ["bulkhead", "tube"])]
    built = blk + ["servo", "servo_motor", "bulkhead", "tube", "coupling"]
    s += [(f"hold nut {i + 1} from inside", [rod(3.2, (PLATE[0] - 23, PLATE[0] - 3), x, z)], built) for i, (x, z) in enumerate(BOLTS)]
    s += [(f"drive bolt {i + 1} from outside", [rod(2.25, (PLATE[1], PLATE[1] + far), x, z)], built) for i, (x, z) in enumerate(BOLTS)]
    pod = ["shroud", "beam", "esc"]
    s += [("slide the pod's axle in", [rod(P.axle_d / 2, (J["axle_end"], OUT[1] + far))], built + ["bearing_in", "bearing_out", "collar"]),
          ("tighten the collar, from below, pod on", [pin(0.75, 0, sum(COLLAR) / 2, (-far, -J["collar_r"]))], built + pod),
          ("tighten the coupling on the axle, from below, pod on", [drv(J["clamp_x"], CLAMP_AXLE)],
           [b for b in built if b != "coupling"] + pod)]
    return s


def pod():
    cmds = json.loads((HERE.parent / "tilt-pod/standin.json").read_text())
    names = [c["params"]["body_name"] for c in cmds if "body_name" in c["params"]]
    return cmds + [cmd("solid.move", bodies=names, translate=[0, P.rotor_span / 2, 0])]


def check(out):
    own = block() + bought() + fasteners() + bulkhead()
    every = own + pod()
    over = cad.overlaps(every, cad.names(own) + ["axle"])
    st = cad.access(every, steps())
    v = cad.volumes(block(), ["joint_block"])["joint_block"]
    d = {"block_volume_mm3": v, "block_mass_g": v * PRINT / 1000, "bearing_spacing_mm": (sum(OUT) - sum(IN)) / 2,
         "assembly_overlap_mm3": cad.total(over), "overlaps": over,
         "coupling_gap_min_mm": cad.gaps(every, ["coupling"], ["joint_block", "bulkhead", "tube"])["coupling"],
         "blocked_steps": cad.blocked(st), "steps": st,
         "axial_mm": {"servo_flange": FLANGE, "coupling": COUPLING, "bearing_in": IN, "collar": COLLAR, "bearing_out": OUT, "block_end": SEAT_OUT}}
    evidence.write(out, "CAD/bicopter/tilt-joint/joint.py check", [HERE.parent / "tilt-pod/standin.json"], **d)
    cad.report(d, st, hide=["axial_mm"])


def main():
    if sys.argv[1:2] == ["check"]:
        return check(sys.argv[2])
    flip = cmd("solid.move", bodies=["joint_block"], matrix=[[1, 0, 0, 0], [0, 0, 1, 0], [0, -1, 0, SEAT_OUT]])
    (HERE / "block.json").write_text(json.dumps(block() + [flip], indent=1) + "\n")
    masses = {b: m for b, (m, _, _) in P.STANDINS["tilt-joint"].items()}
    (HERE / "joint.json").write_text(json.dumps(weighed(block() + bought(), masses), indent=1) + "\n")


if __name__ == "__main__":
    main()
