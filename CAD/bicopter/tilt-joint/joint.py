"""The right-hand tilt joint (PLAN.md, Parts 2) as SolidCraft scripts.

  joint.py            write block.json (the printed part alone, on its print bed: nose down)
                      and joint.json (block and bought parts in place, for airframe/check.py layout)
  joint.py check OUT  overlaps between all parts, every assembly step's path and tool access, the fasteners' hold, the
                      pivot's friction, and the joint's part and step counts
  joint.py figures DIR  joint.png (angled), joint_front/top/right.png (along each axis), joint_exploded.png (labelled) and
                        joint_section.png (cut along the axis)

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
CASE_TOP = J["case_top"] - J["servo_in"]
FLANGE = CASE_TOP - J["flange_below_top"]                      # the servo flange's outboard face
COUPLING = (CASE_TOP + J["coupling_gap"], CASE_TOP + J["coupling_gap"] + J["coupling_l"])
IN = (COUPLING[1] + J["bearing_gap"], COUPLING[1] + J["bearing_gap"] + P.bearing_w)   # inner bearing, flange inboard
OUT = (IN[0] + P.bearing_spacing, IN[1] + P.bearing_spacing)                          # outer bearing, flange outboard
SEAT_IN, SEAT_OUT = IN[0] + P.bearing_flange_w, OUT[1] - P.bearing_flange_w
COLLAR = (OUT[0] - J["collar_l"], OUT[0])
PLATE = (J["bulkhead_out"], J["bulkhead_out"] + J["plate_t"])
CLAMP_SERVO, CLAMP_AXLE = COUPLING[0] + J["clamp_from_end"], COUPLING[1] - J["clamp_from_end"]
SCREWS = [(x, z) for x in J["flange_holes_x"] for z in (-J["flange_hole_z"], J["flange_hole_z"])]
SCREWS = SCREWS if J["servo_screws"] == 4 else SCREWS[::3]   # two: across a diagonal
BALL = J["pivot"] == "ball"
BOLTS = [(x, z) for x in J["bolt_x"] for z in (-J["bolt_z"], J["bolt_z"])]
SHAFT = J["drive"] == "shaft"
BEARING = False
COUPLING_BODY = "horn" if SHAFT else "coupling"   # what turns inside the body and must clear the bulkhead
if SHAFT:   # airframe/9: the pod's arm is the shaft, in a bushing bored through a boss of the bulkhead; the horn is on its inner end
    BOSS = (J["case_top"] - J["boss_in"], J["bulkhead_out"] + J["boss_out"])      # the boss's ends, y
    BEARING = J["shaft_bearing"]   # 6701 ball bearings in the boss's end pockets, in place of the greased bore
    BOSS_R = (J["shaft_bearing_d"] / 2 if BEARING else J["shaft_r"] + J["shaft_gap"]) + J["boss_wall"]
    SEAT = J["shaft_bearing_w"] if BEARING else J["seat_l"]
    SEAT_R = J["shaft_bearing_d"] / 2 if BEARING else J["shaft_r"] + J["shaft_gap"]   # where the boss takes the load
    IN, OUT = (BOSS[0], BOSS[0] + SEAT), (BOSS[1] - SEAT, BOSS[1])   # where the shaft bears: the boss's ends
    SEAT_IN, SEAT_OUT = BOSS
    HORN = (BOSS[0] - J["horn_gap"] - J["horn_t"], BOSS[0] - J["horn_gap"])
    CASE_TOP = HORN[0] - J["horn_hub"]   # the servo's output face, the horn's hub below it; servo_in should put the stand-ins here
    FLANGE = CASE_TOP - J["flange_below_top"]
    COUPLING = HORN               # what turns inside the body, for the bulkhead's clearance
    SCREWS = [(x, z) for x in J["flange_holes_x"] for z in (-J["flange_hole_z"], J["flange_hole_z"])]
    SCREWS = SCREWS if J["servo_screws"] == 4 else SCREWS[::3]
    BOLTS = []                    # the boss is printed with the bulkhead
    HORN_SCREWS = [(J["horn_screw_r"], 0.0), (-J["horn_screw_r"], 0.0)]
    BALL = False


def housing(name, join=True):
    """Shaft drive: the boss round the bushing, the ears that hold the servo's flange, and the stop's sector on the boss's outer
    end, as solids joined to `name` (the bulkhead), or as the start of a new body. The bore is cut by bore(name)."""
    on = dict(targets=[name])
    j = dict(on, operation="join")
    first = j if join else dict(body_name=name)
    c = [rod(BOSS_R, BOSS, **first)]
    for x in (J["ear_fore"], J["ear_aft"]):   # from the flange to the bulkhead's inner face
        c.append(box(x, (FLANGE, J["case_top"] + 0.5), (-J["ear_z"], J["ear_z"]), **j))
    half = 180 - P.tilt_stop - J["tab_half_deg"]
    n = 24
    arc = [(math.radians(90 - half + 2 * half * i / n)) for i in range(n + 1)]
    # the sector stops 0.3 mm inside the boss's surface: two coincident cylinders leave Gmsh a sliver it cannot mesh
    ring = [[r * math.cos(a), r * math.sin(a)] for r, aa in ((BOSS_R - 0.3, arc), (J["shaft_r"] + J["shaft_gap"] + 0.6, arc[::-1])) for a in aa]
    c += [cmd("sketch.create", plane={"origin": [0, BOSS[1] + J["stop_l"], 0], "x_dir": [1, 0, 0], "y_dir": [0, 0, 1]}),   # extrudes inboard,
          cmd("sketch.line", points=ring, closed=True), cmd("sketch.finish"), cmd("solid.extrude", distance=J["stop_l"], **j)]  # beyond the boss's end
    return c


def bore(name):
    cut = dict(targets=[name], operation="cut")
    return ([rod(J["shaft_r"] + J["shaft_gap"], (BOSS[0] - 1, BOSS[1] + J["stop_l"] + 1), **cut),
             rod(J["horn_r"] + 0.6, (HORN[0] - J["horn_gap"], BOSS[0]), **cut)]    # nothing in the horn's way, up to the boss's end (a deeper cut leaves a sliver)
            + ([rod(J["shaft_bearing_d"] / 2, y, **cut) for y in ((HORN[0] - J["horn_gap"], IN[1]), (OUT[0], BOSS[1]))] if BEARING else [])   # the inner pocket runs on through the horn's cut: no sliver between them
            + [rod(J["screw_pilot_r"], (FLANGE - 1, FLANGE + J["screw_depth"]), x, z, **cut) for x, z in SCREWS])


def block(name="joint_block"):
    if SHAFT:   # for the FEM and the figures: the housing with a disc of the bulkhead round it, held at its rim
        c = housing(name, join=False) + [rod(J["slab_r"], (J["case_top"], J["bulkhead_out"]), operation="join", targets=[name])]
        return c + bore(name)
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
    # the sector stops 0.3 mm inside the boss's surface: two coincident cylinders leave Gmsh a sliver it cannot mesh
    ring = [[r * math.cos(a), r * math.sin(a)] for r, aa in ((J["nose_r"], arc), (J["nose_thin_r"] - 0.5, arc[::-1])) for a in aa]
    c += [cmd("sketch.create", plane={"origin": [0, SEAT_OUT, 0], "x_dir": [1, 0, 0], "y_dir": [0, 0, 1]}),
          cmd("sketch.line", points=ring, closed=True), cmd("sketch.finish"),
          cmd("solid.extrude", distance=J["stop_l"], **join)]
    for x in (J["ear_fore"], J["ear_aft"]):
        c.append(box(x, (FLANGE, PLATE[0] + 0.5), (-J["ear_z"], J["ear_z"]), **join))
    c += [rod(J["cavity_r"], (CASE_TOP, SEAT_IN), **cut),
          rod(P.bearing_d / 2, (SEAT_IN - 1, SEAT_OUT + 1), **cut) if BALL else rod(P.axle_d / 2 + J["bore_gap"], (SEAT_IN - 1, SEAT_OUT + 1), **cut)]
    c.append(rod(J["ear_relief_r"], (FLANGE - 1, CASE_TOP + 0.5), **cut))  # lets the coupling slide past the front ear
    c += [rod(J["screw_pilot_r"], (FLANGE - 1, FLANGE + J["screw_depth"]), x, z, **cut) for x, z in SCREWS]
    c += [rod(J["bolt_hole_r"] if J["mount"] == "bolt" else J["pilot_r"], (PLATE[0] - 1, PLATE[1] + 1), x, z, **cut) for x, z in BOLTS]
    w, r = J["clamp_window"], J["clamp_x"]
    c += [box((r - w / 2, r + w / 2), (PLATE[0] - 1, CLAMP_SERVO + w / 2), (-J["plate_z"] - 1, 0), **cut),
          box((r - w / 2, r + w / 2), (CLAMP_AXLE - w / 2, CLAMP_AXLE + w / 2), (-(J["plate_z"] if CLAMP_AXLE - w / 2 < PLATE[1] else J["barrel_r"]) - 1, 0), **cut),  # through the plate once the servo sits inboard (tilt-joint/7)
          *([pin(J["collar_hole_r"], 0, sum(COLLAR) / 2, (-J["nose_r"] - 1, 0), **cut)] if BALL else [])]
    return c


def friction_shaft():
    """Shaft drive: the seats are the boss's ends, the friction acts at the shaft's radius."""
    F, yi, yo = P.FLIGHT, sum(IN) / 2, sum(OUT) / 2
    out = (F["max_thrust_N"] * (P.rotor_span / 2 - yi) + P.LOADS["gyro_Nmm"]) / (yo - yi)
    torque = J["friction"]["ball" if BEARING else "shaft"] * (out + out - F["max_thrust_N"]) * J["shaft_r"]
    return torque, 2 * torque / F["servo_stall_Nmm"] * F["servo_stall_error_deg"]


def friction():
    """(friction torque at the pivot at full thrust in N·mm, the dead band it adds to the servo's in degrees). The seats carry
    the thrust's moment about them and the gyroscopic moment, as strength.py loads them; the servo leaves an error alone until
    its torque, rising to stall over servo_stall_error_deg, overcomes the friction either way."""
    if SHAFT:
        return friction_shaft()
    F, yi, yo = P.FLIGHT, sum(IN) / 2, sum(OUT) / 2
    out = (F["max_thrust_N"] * (P.rotor_span / 2 - yi) + P.LOADS["gyro_Nmm"]) / (yo - yi)
    torque = J["friction"][J["pivot"]] * (out + out - F["max_thrust_N"]) * P.axle_d / 2
    return torque, 2 * torque / F["servo_stall_Nmm"] * F["servo_stall_error_deg"]


def fastener_load():
    """With the shaft drive there are no fasteners: (0, 0), and no margin. Otherwise: (tension on the worst fastener holding the block to the bulkhead, what one holds), N, by hand. The thrust at the rotor and the
    gyroscopic moment bend the block about the bulkhead's face; the two rows of fasteners, bolt_z either side of the axis, take it
    as a couple. A bolt holds what an M2.5 class 8.8 bolt does (3.39 mm² at 640 MPa); a thread-forming screw what shears the ABS
    round half its engaged length, across the layers (the block prints nose down, so its plate's layers are square to the screw)."""
    if SHAFT:
        return 0.0, 0.0
    m = P.FLIGHT["max_thrust_N"] * (P.rotor_span / 2 - PLATE[0]) + P.LOADS["gyro_Nmm"]
    tension = m / (2 * 2 * J["bolt_z"]) + P.FLIGHT["max_thrust_N"] / len(BOLTS)
    if J["mount"] == "bolt":
        return tension, 3.39 * 640
    engaged = PLATE[1] - 0.5 - PLATE[0]
    return tension, math.pi * 2.5 * engaged * 0.5 * P.PRINT["break_across_MPa"] / math.sqrt(3)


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
    if SHAFT:   # the disc horn on the spline, two screws through it into the shaft's end
        c = servo() + [rod(J["horn_r"], HORN, body_name="horn"), rod(J["spline_r"] + 1.1, (CASE_TOP, HORN[0] + 0.01), operation="join", targets=["horn"]),
                       rod(J["spline_r"] + 0.05, (CASE_TOP - 0.1, HORN[1] + 0.1), operation="cut", targets=["horn"])]   # disc and its hub on the spline
        c += [rod(0.85, (HORN[0] - 0.1, HORN[1] + 0.1), x, z, operation="cut", targets=["horn"]) for x, z in HORN_SCREWS]
        if BEARING:   # the bearings' bore is the shaft's: the printed shaft is a slide fit in the inner race
            for name, y in (("bearing_in", IN), ("bearing_out", OUT)):
                c += [rod(J["shaft_bearing_d"] / 2, y, body_name=name), rod(J["shaft_bearing_bore"] / 2, (y[0] - 0.1, y[1] + 0.1), operation="cut", targets=[name])]
        return c
    c = servo() + ring("coupling", J["coupling_r"], COUPLING)
    if BALL:
        c += (ring("bearing_in", P.bearing_d / 2, IN, (IN[0], SEAT_IN)) + ring("bearing_out", P.bearing_d / 2, OUT, (SEAT_OUT, OUT[1]))
              + ring("collar", J["collar_r"], COLLAR))
    return c


def fasteners():
    c = []
    if SHAFT:   # servo screws into the ears; the horn's two screws into the shaft's end
        for i, (x, z) in enumerate(SCREWS):
            h = FLANGE - J["flange_t"]
            c += [rod(J["screw_pilot_r"], (h, FLANGE + J["screw_depth"] - 0.5), x, z, body_name=f"screw_{i}"),
                  rod(1.3, (h - 1, h), x, z, operation="join", targets=[f"screw_{i}"])]
        for i, (x, z) in enumerate(HORN_SCREWS):
            c += [rod(0.8, (HORN[0], BOSS[0] + 5), x, z, body_name=f"horn_screw_{i}"), rod(1.4, (HORN[0] - 1, HORN[0]), x, z, operation="join", targets=[f"horn_screw_{i}"])]   # head beside the hub
        return c
    for i, (x, z) in enumerate(SCREWS):  # threads at the pilot hole's size
        h = FLANGE - J["flange_t"]
        c += [rod(J["screw_pilot_r"], (h, FLANGE + J["screw_depth"] - 0.5), x, z, body_name=f"screw_{i}"),
              rod(1.3, (h - 1, h), x, z, operation="join", targets=[f"screw_{i}"])]
    for i, (x, z) in enumerate(BOLTS):
        if J["mount"] == "screw":   # head inside the bulkhead, where the nut was; threads at the pilot's size in the block's plate
            c += [rod(J["pilot_r"], (PLATE[0] - 3, PLATE[1] - 0.5), x, z, body_name=f"bolt_{i}"),
                  rod(2.25, (PLATE[0] - 5, PLATE[0] - 3), x, z, operation="join", targets=[f"bolt_{i}"])]
            continue
        c += [rod(1.25, (PLATE[0] - 6, PLATE[1]), x, z, body_name=f"bolt_{i}"),
              rod(2.25, (PLATE[1], PLATE[1] + 2.5), x, z, operation="join", targets=[f"bolt_{i}"]),
              rod(2.9, (PLATE[0] - 5, PLATE[0] - 3), x, z, body_name=f"nut_{i}"),
              rod(1.25, (PLATE[0] - 6, PLATE[0] - 2), x, z, operation="cut", targets=[f"nut_{i}"])]
    return c


def bulkhead():
    """The designed bulkhead (boom/bulkhead.py), as the body "bulkhead", and the cross tube. Until airframe/8 this was a plate drawn
    from the bulkhead's stand-in, which boom/6 replaced, so the check could not run."""
    sys.path.insert(0, str(HERE.parent / "boom"))
    import bulkhead as BH
    tz = P.STANDINS["boom"]["boom"][1][2]
    return BH.bulkhead("bulkhead") + [rod(P.boom_od / 2, (0, PLATE[0]), 0, tz, body_name="tube")]


def weighed(cmds, masses):
    """Give each body the density that makes its mass; the block, the print's."""
    vol = cad.volumes(cmds)
    out = list(cmds)
    for b, v in vol.items():
        rho = PRINT if b == "joint_block" else masses[b] / v * 1000
        out += [cmd("material.create", name=f"mat_{b}", density_g_cm3=rho), cmd("material.assign", bodies=b, material=f"mat_{b}")]
    return out


def steps_shaft():
    """Shaft drive: the pod's shaft goes in from outside, the horn on its end from inside, then the servo onto the horn."""
    far, bh = 60, ["bulkhead", "tube"]
    s = [("slide the pod's shaft in from outside", [rod(J["shaft_r"], (BOSS[0], BOSS[1] + far))], bh)]
    s += [(f"drive horn screw {i + 1} from inside", [rod(1.4, (HORN[0] - 25, HORN[0]), x, z), rod(1.0, (HORN[0] - far, HORN[0] - 25), x, z)], bh + ["horn"])
          for i, (x, z) in enumerate(HORN_SCREWS)]
    s += [("offer the servo up onto the horn", [box(J["case_x"], (CASE_TOP - 40, CASE_TOP), (-4, 4)), box(J["flange_x"], (FLANGE - 40, FLANGE), (-4, 4)),
                                                 rod(J["spline_r"], (CASE_TOP - 1, CASE_TOP + J["spline_l"]))], bh + ["horn"])]
    head = FLANGE - J["flange_t"]
    s += [(f"drive servo screw {i + 1}", [rod(1.3, (head - 3, head), x, z), rod(1.25, (head - far, head - 1), x, z)], bh + ["horn", "servo", "servo_motor"])
          for i, (x, z) in enumerate(SCREWS)]
    return s


def steps():
    """(step, what moves or which tool, its swept volume as solids, bodies already in place)."""
    if SHAFT:
        return steps_shaft()
    blk, far = ["joint_block"], 60
    drv = lambda x, y: pin(1.25, x, y, (-far, -math.sqrt(J["coupling_r"] ** 2 - J["clamp_x"] ** 2)))  # noqa: E731
    inner = ["bearing_in"] if BALL else []
    s = [("press the inner bearing in from the servo side", [rod(P.bearing_flange_d / 2, (CASE_TOP - 30, SEAT_IN))], blk),
         ("drop the collar in from outside", [rod(J["collar_r"], (COLLAR[0], OUT[1] + 20))], blk + ["bearing_in"]),
         ("press the outer bearing in from outside", [rod(P.bearing_flange_d / 2, (SEAT_OUT, OUT[1] + 20)), rod(P.bearing_d / 2, OUT)],
          blk + ["bearing_in", "collar"])] if BALL else []
    s += [("slide the coupling in from the servo side", [rod(J["coupling_r"], (CASE_TOP - 30, COUPLING[1]))], blk + inner),
          ("offer the servo up", [box(J["case_x"], (CASE_TOP - 40, CASE_TOP), (-4, 4)), box(J["flange_x"], (FLANGE - 40, FLANGE), (-4, 4)),
                                  rod(J["spline_r"], (CASE_TOP - 1, CASE_TOP + J["spline_l"]))], blk + ["coupling"] + inner)]
    head = FLANGE - J["flange_t"]
    s += [(f"drive servo screw {i + 1}", [rod(1.3, (head - 3, head), x, z), rod(1.25, (head - far, head - 1), x, z)],
           blk + ["servo", "servo_motor"]) for i, (x, z) in enumerate(SCREWS)]
    s += [("tighten the coupling on the spline, from below", [drv(J["clamp_x"], CLAMP_SERVO)], blk + ["servo", "servo_motor"]),
          ("pass the unit through the bulkhead window",
           [box((J["ear_aft"][0], J["ear_fore"][1]), (PLATE[0] - 40, PLATE[0]), (-J["ear_z"], J["ear_z"])),
            rod(J["coupling_r"], (COUPLING[0], PLATE[0] + 20))], ["bulkhead", "tube"])]
    built = blk + ["servo", "servo_motor", "bulkhead", "tube", "coupling"]
    if J["mount"] == "bolt":
        s += [(f"hold nut {i + 1} from inside", [rod(3.2, (PLATE[0] - 23, PLATE[0] - 3), x, z)], built) for i, (x, z) in enumerate(BOLTS)]
        s += [(f"drive bolt {i + 1} from outside", [rod(2.25, (PLATE[1], PLATE[1] + far), x, z)], built) for i, (x, z) in enumerate(BOLTS)]
    else:   # the driver's bit and shank come in along the screw from inside, past the servo
        s += [(f"drive screw {i + 1} into the block from inside", [rod(2.25, (PLATE[0] - 23, PLATE[0] - 3), x, z), rod(1.25, (PLATE[0] - 60, PLATE[0] - 23), x, z)],
               built) for i, (x, z) in enumerate(BOLTS)]
    pod = ["shroud", "beam", "esc"]
    s += [("slide the pod's axle in", [rod(P.axle_d / 2, (J["axle_end"], OUT[1] + far))], built + (["bearing_in", "bearing_out", "collar"] if BALL else []))]
    if BALL:
        s.append(("tighten the collar, from below, pod on", [pin(0.75, 0, sum(COLLAR) / 2, (-far, -J["collar_r"]))], built + pod))
    s += [("tighten the coupling on the axle, from below, pod on", [drv(J["clamp_x"], CLAMP_AXLE)],
           [b for b in built if b != "coupling"] + pod)]
    return s


def pod():
    cmds = json.loads((HERE.parent / "tilt-pod/standin.json").read_text())
    names = [c["params"]["body_name"] for c in cmds if "body_name" in c["params"]]
    return cmds + [cmd("solid.move", bodies=names, translate=[0, P.rotor_span / 2, 0])]


def check(out):
    own = ([] if SHAFT else block()) + bought() + fasteners() + bulkhead()   # the shaft drive's boss is in the bulkhead
    every = own + pod()
    over = cad.overlaps(every, cad.names(own) + ([] if SHAFT else ["axle"]))
    st = cad.access(every, steps())
    v = (cad.volumes(housing("housing", join=False) + bore("housing"), ["housing"])["housing"] if SHAFT
         else cad.volumes(block(), ["joint_block"])["joint_block"])   # the shaft drive's: what the boss, ears and stop add to the bulkhead
    d = {"block_volume_mm3": v, "block_mass_g": v * PRINT / 1000, "bearing_spacing_mm": (sum(OUT) - sum(IN)) / 2,
         "assembly_overlap_mm3": cad.total(over), "overlaps": over,
         "coupling_gap_min_mm": cad.gaps(every, [COUPLING_BODY], ([] if SHAFT else ["joint_block"]) + ["bulkhead", "tube"])[COUPLING_BODY],
         "blocked_steps": cad.blocked(st), "steps": st,
         **dict(zip(("fastener_tension_N", "fastener_hold_N"), fastener_load())), "fastener_margin": (lambda t, h: h / t if t else None)(*fastener_load()),
         **dict(zip(("pivot_friction_Nmm", "pivot_deadband_deg"), friction())),
         **cad.counts([b for b in cad.names(block() + bought() + fasteners()) if b != "servo_motor"], st),  # the motor is the servo's mass
         "boss_gap_mm": P.POD["boss_face"] - SEAT_OUT - (J["stop_l"] if SHAFT else 0), "servo_in_mm": J["case_top"] - CASE_TOP, "shaft_fit_mm": (J["shaft_bearing_bore"] - 2 * J["shaft_r"]) if BEARING else None, "reach_mm": P.reach, "rotor_span_mm": P.rotor_span, "axial_mm": {"servo_flange": FLANGE, "coupling": COUPLING, "bearing_in": IN, "collar": COLLAR, "bearing_out": OUT, "block_end": SEAT_OUT}}
    evidence.write(out, "CAD/bicopter/tilt-joint/joint.py check", [HERE.parent / "tilt-pod/standin.json"], **d)
    cad.report(d, st, hide=["axial_mm"])


FIGURES = ("figures",)   # draws only: changing it does not put results out of date (report/sources.py)


def figures(folder):
    """The joint alone: whole, and cut along the axis to show the pivot, fasteners and coupling."""
    Path(folder).mkdir(parents=True, exist_ok=True)
    every, tool = block() + bought() + fasteners(), "CAD/bicopter/tilt-joint/joint.py figures"   # the bulkhead would fill the picture
    cad.figure(f"{folder}/joint.png", every, tool=tool)
    for v in ("front", "top", "right"):   # along each axis: SolidCraft's front looks along y (the tilt axis) from inboard, top down z, right along x
        cad.figure(f"{folder}/joint_{v}.png", every, v, tool=tool)
    keep = ((-1000, 0), (15, 80), (-30, 30))
    box_ = {b["name"]: b["bbox"] for b in cad.run(every, "eval")["bodies"]}
    out = [n for n, b in box_.items() if any(b["min"][i] >= hi or b["max"][i] <= lo for i, (lo, hi) in enumerate(keep))]  # nothing left to cut
    # exploded along the axis in assembly order: the servo side comes out inboard, the outer bearing and collar outboard, each
    # clear of the block (which spans the servo's flange to its nose), so every part shows
    g = J["coupling_l"] + 6
    shifts = {"servo": -3 * g, "servo_motor": -3 * g, **{f"screw_{i}": -4 * g for i in range(len(SCREWS))},
              "coupling": -2 * g, **{f"bolt_{i}": -12.0 for i in range(len(BOLTS))}}
    shifts.update({"bearing_in": -(IN[1] - FLANGE) - 6, "collar": SEAT_OUT - COLLAR[0] + 8,
                   "bearing_out": SEAT_OUT - OUT[0] + 8 + J["collar_l"] + 8} if BALL else {})
    names = {"joint_block": "printed block", "servo": "servo (KST X08 Plus)", "servo_motor": None, "coupling": "beam coupling",
             "bearing_in": "inner bearing", "bearing_out": "outer bearing", "collar": "shaft collar",
             **{f"screw_{i}": "servo screw" for i in range(len(SCREWS))}, **{f"bolt_{i}": "block screw (M2.5)" for i in range(len(BOLTS))}}
    cad.labelled(f"{folder}/joint_exploded.png", cad.exploded(every, shifts), "right", names, tool=tool)
    cad.figure(f"{folder}/joint_section.png", every + [cmd("solid.remove", bodies=out)] if out else every, "right", keep=keep, hide=out, tool=tool)


def main():
    if sys.argv[1:2] == ["check"]:
        return check(sys.argv[2])
    if sys.argv[1:2] == ["figures"]:
        return figures(sys.argv[2])
    flip = cmd("solid.move", bodies=["joint_block"], matrix=[[1, 0, 0, 0], [0, 0, 1, 0], [0, -1, 0, SEAT_OUT]])
    (HERE / "block.json").write_text(json.dumps(block() + [flip], indent=1) + "\n")
    masses = {b: m for b, (m, _, _) in P.STANDINS["tilt-joint"].items()}
    own = bought() if SHAFT else block() + bought()   # the shaft drive's boss is printed, and weighed, with the bulkhead
    (HERE / "joint.json").write_text(json.dumps(weighed(own, masses), indent=1) + "\n")


if __name__ == "__main__":
    main()
