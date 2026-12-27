"""The right-hand tilt pod (PLAN.md, Parts 1) as SolidCraft scripts.

  pod.py            write print.json (the printed part alone), pod.json (printed part and motor as bodies with their
                    masses, for airframe/check.py layout) and air.json (the outside alone, for sim/bicopter/pod_foam.py)
  pod.py check OUT  mass, propeller clearance, fit, the stops and the sweep against the joint, and assembly access
  pod.py figures DIR  assembly.png, print.png and section.png of the pod on the joint

Frame: the tilt axis is y, the origin on it under the rotor, z up, y outboard; the CAD frame moved by half the rotor
span. The duct is gen_ducted_mount's v3 profile. The axle runs at the height of the motor's beam.
"""
import json
import math
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE.parent / "tilt-joint"), str(HERE.parents[1] / "quad/ducted-motor-mount")]
sys.path.append(str(HERE.parents[2] / "report"))
import cadcheck as cad  # noqa: E402
import evidence  # noqa: E402
import joint as K  # noqa: E402
import params as P  # noqa: E402
from gen_ducted_mount import V3, duct_commands  # noqa: E402
from cadcheck import box, cmd, pin, prism, rod  # noqa: E402
from joint import PRINT  # noqa: E402
from params import POD as D  # noqa: E402

CHECK_RULES = ("STEEL", "SWEPT", "bought", "check", "mounted", "steps", "tilted")  # what tests the pod; the rest is its design
STEEL = 7.85
HALF = P.rotor_span / 2
TOP, BOTTOM = D["plate_top"], D["plate_top"] - D["plate_t"]
BOLTS = [(sx * P.motor_pattern / 2 / math.sqrt(2), sy * P.motor_pattern / 2 / math.sqrt(2)) for sx in (-1, 1) for sy in (-1, 1)]
FACE, SPIGOT, TIP = (D[k] - HALF for k in ("boss_face", "spigot_face", "tab_tip"))
R = P.axle_d / 2
AXLE = (P.JOINT["axle_end"] - HALF, D["grip_end"] - D["axle_gap"])
SHAFT = K.SHAFT   # airframe/9: the arm goes on as a printed shaft through the bulkhead's bushing; no axle, grub screws or nuts
SHAFT_END = K.HORN[1] - HALF if SHAFT else None    # the shaft's inner end, against the horn
SLOT = (-R - D["nut_skin"] - D["nut_slot"][1], -R - D["nut_skin"])   # the nuts' slots, z
FLOOR = SLOT[0] - D["grub_floor"]


def duct(name="shroud"):
    c = json.loads(json.dumps(duct_commands({**V3, "wall": D["wall"]})))
    c[0]["params"]["plane"]["origin"] = [0, 0, P.duct_z - P.duct_h / 2]
    c[-1]["params"]["body_name"] = name
    return c


def beam(name="beam"):
    """Motor seat, the beam that grips the axle, the grub screws' boss and three spokes."""
    h, w, k = D["beam_h"] / 2, D["beam_w"] / 2, D["keel_w"] / 2
    join, (y0, y1), hz = dict(operation="join", targets=[name]), D["hump_y"], D["hump_z"]
    c = prism([[-56, -h], [y1, -h], [y1, hz], [y0 + 2 * (hz - h), hz], [y0, h], [-56, h]], [-w, 0, 0], [0, 1, 0], [0, 0, 1], 2 * w, body_name=name)
    c += [box((-k, k), (y1 - 1, D["keel_end"]), (-h, BOTTOM + 0.5), **join)]
    gx, gy = D["gusset"]
    c += prism([[-w, y1 - gy], [w, y1 - gy], [w + gx, y1 + 4], [-w - gx, y1 + 4]], [0, 0, BOTTOM], [1, 0, 0], [0, 1, 0], TOP - BOTTOM, **join)
    c += [pin(D["hub_r"], 0, 0, (BOTTOM, TOP), **join),
          *([] if SHAFT else [box((-D["grub_boss_w"] / 2, D["grub_boss_w"] / 2), D["grub_boss_y"], (FLOOR, -h + 0.5), **join)])]
    return c + spokes(join)


def ease(y, y0, y1):
    """0 before y0, 1 after y1, and a smooth half cosine between."""
    return (1 - math.cos(math.pi * min(max((y - y0) / (y1 - y0), 0), 1))) / 2


def arm_ends(y):
    """The streamlined arm's nose and tail heights at y."""
    y0, y1, end = D["arm_under"]
    return D["arm_nose"] * ease(y, *D["arm_rise"]), -D["arm_h"] + (end + D["arm_h"]) * ease(y, y0, y1)


def section_half(x, y):
    """Half the arm's width at y, at the fraction x of its depth: a NACA four-digit section, its tail thickened to arm_tail."""
    x = np.clip(np.asarray(x, float), 0, 1)
    w = D["arm_w"] + D["arm_flare"] * (1 - ease(y, *D["arm_flare_y"]))
    return 5 * w * (0.2969 * np.sqrt(x) - 0.1260 * x - 0.3516 * x ** 2 + 0.2843 * x ** 3 - 0.1015 * x ** 4) + x * D["arm_tail"] / 2


def arm_half(y, z):
    """Half the arm's width at a point (y, z) in it; negative outside its outline."""
    top, low = arm_ends(y)
    return float(section_half((top - z) / (top - low), y)) if low <= z <= top else -1.0


def arm_ring(y):
    """The section's outline at y as (x, z), the same fractions of the depth at every y so that the loft runs straight along the arm."""
    top, low = arm_ends(y)
    x = np.r_[0, 0.03, 0.1, 0.2, 0.3, 0.45, 0.6, 0.8, 1.0]     # nine: Gmsh failed on the wider root with fourteen
    side = [[float(w), float(top - f * (top - low))] for f, w in zip(x, section_half(x, y))]
    return [[-w, z] for w, z in side] + side[:0:-1]


def loft(rings, name):
    """One body through the closed outlines {y: [(x, z), ...]}, smooth from each to the next."""
    c, at = [], []
    for i, (y, ring) in enumerate(rings.items()):
        sk = f"{name}_s{i}"
        c.append(cmd("sketch.create", plane={"origin": [0, y, 0], "x_dir": [1, 0, 0], "y_dir": [0, 0, 1]}, name=sk))
        c += [cmd("sketch.line", points=ring, closed=True), cmd("sketch.finish")]
        at.append({"sketch": sk})
    return c + [cmd("solid.loft", sections=at, body_name=name)]


def chan_h():
    return 3 * 2 * D["wire_r"] + 2 * D["chan_gap"]


def way(d, n=6):
    """The line at the depth d under the channel's top, as (y, z): level through the wall, round the bend, out above the seat."""
    t, r = math.radians(D["chan_deg"]), D["chan_bend_r"]
    zc, low = D["chan_top"] + r, r + chan_h()
    yc = D["chan_exit"] - low * math.sin(t) - (TOP - zc + low * math.cos(t)) / math.tan(t)       # so that the low edge meets the seat at chan_exit
    p = [(D["arm_root"] - 1, D["chan_top"] - d)] + [(yc + (r + d) * math.sin(a), zc - (r + d) * math.cos(a)) for a in np.linspace(0, t, n + 1)]
    up = TOP + 1 - p[-1][1]
    return [(float(y), float(z)) for y, z in p + [(p[-1][0] + up / math.tan(t), TOP + 1)]]


def wire_depths():
    """The three wires' middles under the channel's top, one above the other, touching."""
    return [D["chan_gap"] + D["wire_r"] * (2 * i + 1) for i in range(3)]


def channel(**k):
    """The channel's room: flat, as wide as one wire and its play."""
    w = D["wire_r"] + D["chan_gap"]
    return prism([list(p) for p in way(0) + way(chan_h())[::-1]], [-w, 0, 0], [0, 1, 0], [0, 0, 1], 2 * w, **k)


def channel_wall():
    """The thinnest print beside the channel, mm: the arm's half width less the channel's, at both edges and the middle, inside the duct's wall."""
    pts = [q for d in (0, chan_h() / 2, chan_h()) for a, b in zip(way(d), way(d)[1:]) for q in np.linspace(a, b, 20)]
    return min(arm_half(y, z) for y, z in pts if y > D["arm_root"] and z < arm_ends(y)[0] - 2.5) - D["wire_r"] - D["chan_gap"]   # above that it opens through the nose


def slim(name="beam", plain=False):
    """The streamlined arm, the shaft's taper into it, the motor's seat and three spokes. plain: only its outside, for the air."""
    join, cut = dict(operation="join", targets=[name]), dict(operation="cut", targets=[name])
    (r0, r1), (u0, u1, _) = D["arm_rise"], D["arm_under"]
    at = sorted({*np.linspace(*D["arm_flare_y"], 4), *np.linspace(r0, r1, 5), *np.linspace(u0, u1, 5)})      # five along the tail: with eight, Gmsh failed beside the screws
    c = loft({float(y): arm_ring(float(y)) for y in at}, name)
    c += [cmd("solid.cone", base=[0, -55.0, 0], axis="Y", radius=P.JOINT["shaft_r"], top_radius=1.5, height=D["arm_cone"] + 55.0, **join),
          pin(D["hub_r"], 0, 0, (BOTTOM, TOP), **join)]
    y1, w, (gx, gy) = D["hump_y"][1], D["arm_w"] / 2, D["gusset"]
    c += prism([[-w, y1 - gy], [w, y1 - gy], [w + gx, y1 + 4], [-w - gx, y1 + 4]], [0, 0, BOTTOM], [1, 0, 0], [0, 1, 0], TOP - BOTTOM, **join)
    c += spokes(join)
    r, y0, z0 = D["arm_corner"], D["arm_root"], -D["arm_h"] - 0.3      # 0.3 lower, so that the round crosses the flat bottom: tangent to it, it left edges of no length that Gmsh could not mesh
    arc = [[y0 + r - r * math.sin(a), z0 + r - r * math.cos(a)] for a in np.linspace(0, math.pi / 2, 7)]
    c += prism(arc + [[y0 - 2, z0 + r], [y0 - 2, z0 - 2], [y0 + r, z0 - 2]], [-10, 0, 0], [0, 1, 0], [0, 0, 1], 20, **cut)
    c += [pin(D["bolt_head_r"] + 0.15, x, y, (-60, BOTTOM), **cut) for x, y in BOLTS]      # the screws' heads and driver
    return c if plain else c + channel(**cut)


def spokes(join):
    s, z, reach = D["spoke_w"] / 2, D["spoke_z"], 53.9  # ends inside the duct wall
    return [box((-s, s), (D["hub_r"] - 1, reach), z, **join), box((D["hub_r"] - 1, reach), (-s, s), z, **join), box((-reach, 1 - D["hub_r"]), (-s, s), z, **join)]


def arm(name="beam", plain=False):
    return beam(name) if D["arm"] == "beam" else slim(name, plain)


def wires():
    """The three motor wires in their channel, 5 mm of each standing out of the wall. Square, as wide as the round wire: the channel is
    flat, so they fit alike, and the CAD kernel took minutes to join a round wire from pieces."""
    c, r = [], D["wire_r"] - 0.01      # so that they do not share a face
    for i, d in enumerate(wire_depths() if D["arm"] == "slim" else ()):
        a, b = way(d - r), way(d + r)
        a[0], b[0] = (a[0][0] - 4, a[0][1]), (b[0][0] - 4, b[0][1])
        c += prism([list(p) for p in a + b[::-1]], [-r, 0, 0], [0, 1, 0], [0, 0, 1], 2 * r, body_name=f"wire_{i}")
    return c


def boss(name="boss"):
    """Outside the duct: the axle's boss, the spigot that bears on the outer bearing, and the stop's tab."""
    join, t, (ri, ro) = dict(operation="join", targets=[name]), math.radians(K.J["tab_half_deg"]), D["tab_r"]
    if SHAFT:   # the shaft from the horn to inside the duct wall, and the stop's tab hanging under the boss's end
        c = [rod(K.J["shaft_r"], (SHAFT_END, -55.0), body_name=name)]   # ends 1.2 mm inside the duct wall: at -53.8 its end face lay on a wall surface, which Gmsh could not mesh below r 6.05
        c.append(box((-D["tab_web_w"] / 2, D["tab_web_w"] / 2), (FACE, FACE + D["tab_web_t"]), (-ro + 0.1, 0), **join))
        arc = [math.radians(-90) - t + 2 * t * i / 8 for i in range(9)]
        ring = [[r * math.cos(a), r * math.sin(a)] for r, aa in ((ro, arc), (ri, arc[::-1])) for a in aa]
        return c + prism(ring, [0, FACE + 1, 0], [1, 0, 0], [0, 0, 1], FACE + 1 - TIP, **join)
    c = [rod(D["boss_r"], (FACE, -53.8), body_name=name), rod(D["spigot_r"], (SPIGOT, FACE + 1), **join),
         box((-D["tab_web_w"] / 2, D["tab_web_w"] / 2), (FACE, FACE + D["tab_web_t"]), (-ro + 0.1, 0), **join)]
    arc = [math.radians(-90) - t + 2 * t * i / 8 for i in range(9)]
    ring = [[r * math.cos(a), r * math.sin(a)] for r, aa in ((ro, arc), (ri, arc[::-1])) for a in aa]
    sweep = FACE + 1 - TIP
    return c + prism(ring, [0, FACE + 1, 0], [1, 0, 0], [0, 0, 1], sweep, **join)


def holes(*targets):
    cut = dict(operation="cut", targets=list(targets))
    sw, sl = D["nut_slot"][0] / 2, D["grub_boss_w"] / 2
    c = [pin(D["hub_hole_r"], 0, 0, (BOTTOM - 0.5, TOP + 1), **cut)] + [pin(D["bolt_hole_r"], x, y, (BOTTOM - 1, TOP + 1), **cut) for x, y in BOLTS]
    if SHAFT:   # pilot holes for the horn's screws in the shaft's end
        return c + [rod(K.J["screw_pilot_r"] + 0.15, (SHAFT_END - 1, SHAFT_END + 6), x, z, **cut) for x, z in K.HORN_SCREWS]
    c.append(rod(R, (SPIGOT - 1, D["grip_end"]), **cut))
    for y in D["grub_y"]:   # (the shaft drive returned above: no grub screws)
        c += [pin(1.6, 0, y, (FLOOR - 1, -R + 0.3), **cut), box((-sw, sl + 1), (y - sw, y + sw), SLOT, **cut)]
    return c


def printed(name="pod"):
    """The part as printed, in one body."""
    return (duct(name) + arm() + boss() + [cmd("solid.combine", target=name, tools=["beam", "boss"], operation="join")] + holes(name))


def bought():
    """Motor, axle with its flat, screws, nuts and the motor wires in place. Propeller and bell are the volumes they sweep."""
    c = [pin(D["prop_r"], 0, 0, D["prop_z"], body_name="prop"), pin(P.motor_d / 2, 0, 0, D["bell_z"], body_name="bell"),
         pin(D["base_r"], 0, 0, (TOP, D["bell_z"][0]), body_name="motor_base")]
    if not SHAFT:
        c += [rod(R, AXLE, body_name="axle"), box((-3, 3), (D["grub_boss_y"][0], AXLE[1] + 1), (-3, -R + D["flat"]), operation="cut", targets=["axle"])]
    n, nt = D["nut"]
    for i, (x, y) in enumerate(BOLTS):
        c += [pin(1.5, x, y, (BOTTOM, TOP - 0.01), body_name=f"bolt_{i}"),
              pin(D["bolt_head_r"], x, y, (BOTTOM - D["bolt_head_h"], BOTTOM), operation="join", targets=[f"bolt_{i}"])]
    for i, y in enumerate(() if SHAFT else D["grub_y"]):
        c += [box((-n / 2, n / 2), (y - n / 2, y + n / 2), (SLOT[0], SLOT[0] + nt), body_name=f"nut_{i}"),
              pin(1.5, 0, y, (SLOT[0] - 1, SLOT[0] + nt + 1), operation="cut", targets=[f"nut_{i}"]),
              pin(1.5, 0, y, (-R + D["flat"] - 5, -R + D["flat"]), body_name=f"grub_{i}")]
    return c + wires()                          # the ESC is on the bulkhead (owner, 2026-12-23)


def masses():
    """(printed g, steel fasteners g, axle g)."""
    v = cad.volumes(printed() + bought())
    shank = len(BOLTS) * math.pi * 1.35 ** 2 * (D["bolt_l"] - D["plate_t"])  # the length in the motor
    steel = sum(x for b, x in v.items() if b.startswith(("bolt_", "nut_", "grub_"))) + shank
    return v["pod"] * PRINT / 1000, steel * STEEL / 1000, v.get("axle", 0.0) * STEEL / 1000


def assembly():
    """Bodies for the layout: the printed part split in three, the fasteners' mass on the beam."""
    c = duct() + arm() + boss() + holes("beam", "boss", "shroud")
    c += [cmd("solid.cylinder", base=[0, 0, TOP], axis="Z", radius=P.motor_d / 2, height=30 - 7, body_name="motor_prop")]
    c += [x for x in bought() if "axle" in (x["params"].get("body_name"), *x["params"].get("targets", ()))]
    v, (m_print, m_steel, m_axle) = cad.volumes(c), masses()
    m = {"shroud": v["shroud"] * PRINT / 1000, "boss": v["boss"] * PRINT / 1000, **({} if SHAFT else {"axle": m_axle}),
         "motor_prop": P.STANDINS["tilt-pod"]["motor_prop"][0]}
    m["beam"] = m_print - m["shroud"] - m["boss"] + m_steel
    for b, g in m.items():
        c += [cmd("material.create", name=f"mat_{b}", density_g_cm3=g / v[b] * 1000), cmd("material.assign", bodies=b, material=f"mat_{b}")]
    return c


def air():
    """The bodies as the air meets them, for the airflow solve: the wires fill their channel, so both are left out."""
    return (duct() + arm(plain=True) + boss() + holes("beam", "boss", "shroud")
            + [cmd("solid.cylinder", base=[0, 0, TOP], axis="Z", radius=P.motor_d / 2, height=30 - 7, body_name="motor_prop")])


# ---------------------------------------------------------------- checks

SWEPT = 64.0    # deg each way that the pod must turn freely: the servo's travel and some (R3)

def joint():
    """What the pod turns against. For the shaft drive, the bulkhead's boss with its stop, as the body joint_block."""
    if SHAFT:
        plate = box(K.J["plate_x"], (K.J["case_top"], K.J["bulkhead_out"]), (-K.J["plate_z"], K.J["plate_z"]), operation="join", targets=["joint_block"])
        return K.housing("joint_block", join=False) + [plate] + K.bore("joint_block") + K.bought() + K.fasteners()   # with a patch of the
        # bulkhead's plate, which joins the aft ear to the boss as the print does
    return K.block() + K.bought() + K.fasteners()


def tilted(deg):
    """The pod's placement on the joint at a tilt angle."""
    a = math.radians(deg)
    return [[math.cos(a), 0, math.sin(a), 0], [0, 1, 0, HALF], [-math.sin(a), 0, math.cos(a), 0]]


def steps():
    """(step, swept volume of what moves or of the tool, bodies already in place), in the pod's frame."""
    far, n = 80, D["nut"]
    if SHAFT:
        s = []
    else:
        s = [(f"slide nut {i + 1} in from the side", [box((-n[0] / 2, far), (y - n[0] / 2, y + n[0] / 2), (SLOT[0], SLOT[0] + n[1]))], ["pod"])
             for i, y in enumerate(D["grub_y"])]
        s += [("slide the axle in from the joint's side", [rod(R, (AXLE[0] - 60, AXLE[1]))], ["pod"])]
        s += [(f"drive grub screw {i + 1} from below", [pin(1.5, 0, y, (-far, -R + D["flat"]))], ["pod", "axle"]) for i, y in enumerate(D["grub_y"])]
    s += [("lower the motor in from above", [pin(P.motor_d / 2, 0, 0, (D["bell_z"][0], far)), pin(D["base_r"], 0, 0, (TOP, far))], ["pod"])]
    s += [(f"drive motor screw {i + 1} from below", [pin(D["bolt_head_r"], x, y, (-far, BOTTOM))], ["pod"] + ([] if SHAFT else ["axle"])) for i, (x, y) in enumerate(BOLTS)]
    s += [("lower the propeller in from above", [pin(D["prop_r"], 0, 0, (D["prop_z"][0], far))], ["pod", "bell"])]
    return s


def mounted():
    """Steps with the pod on the joint: (step, tool, bodies in its way), in the pod's frame."""
    far, c, y = 60, K.J, lambda cad_y: cad_y - HALF
    if SHAFT:   # the horn's screws are driven from inside the body (joint.py's steps)
        return []
    return [("tighten the joint's collar, pod on, from below", [pin(0.75, 0, y(sum(K.COLLAR) / 2), (-far, -c["collar_r"]))], ["pod"]),
            ("tighten the coupling on the axle, pod on, from below", [pin(1.25, c["clamp_x"], y(K.CLAMP_AXLE), (-far, -4.8))], ["pod"])]


def slack():
    """What each wire needs over its level length between the arm's end and the bulkhead at a stop, mm: their way out swings round the tilt axis."""
    level = HALF + D["arm_root"] - K.J["bulkhead_out"]
    return [math.hypot(level, 2 * (d - D["chan_top"]) * math.sin(math.radians(P.tilt_stop / 2))) - level for d in wire_depths()]


def check(out):
    every, things = printed() + bought(), cad.names(bought())
    v, (m_print, m_steel, m_axle) = cad.volumes(every, ["pod", *things]), masses()
    fit, spin = cad.overlaps(every, ["pod"], things), cad.gaps(every, ["prop", "bell"], ["pod"])
    st = cad.access(every, steps())
    fixed = [b for b in cad.names(joint()) if b not in ("axle", "horn", "horn_screw_0", "horn_screw_1")]   # the horn turns with the pod
    with cad.Moving(joint(), tilted) as m:
        sweep = []
        for a in [s * x for s in (-1, 1) for x in (*range(0, int(P.servo_travel), 15), P.servo_travel, SWEPT)]:
            h = m.overlaps("pod", printed(), a, fixed)
            sweep.append({"tilt_deg": a, "overlap_mm3": cad.total(h), "with": sorted({x for i in h for x in (i["a"], i["b"])} - {"pod"})})
        stops = {w: cad.first_contact(lambda a: cad.total(m.overlaps("boss", boss(), sign * a, ["joint_block"])), SWEPT - 14, SWEPT + 16)  # noqa: B023
                 for w, sign in (("plus", 1), ("minus", -1))}
        # the pod goes onto the joint along the axis: its tab, spigot and axle, swept outboard from where they end
        on = (boss("slide") + ([] if SHAFT else [rod(D["spigot_r"], (SPIGOT, SPIGOT + 40), operation="join", targets=["slide"])])
              + prism([[x, z] for x, z in ((-2.33, -D["tab_r"][1]), (2.33, -D["tab_r"][1]), (1.65, -D["tab_r"][0]), (-1.65, -D["tab_r"][0]))],
                      [0, TIP + 40, 0], [1, 0, 0], [0, 0, 1], 40, operation="join", targets=["slide"]))
        h = m.overlaps("slide", on, 0, fixed)
        st.append({"step": "slide the pod's boss over the joint's nose", "overlap_mm3": cad.total(h), "hits": sorted({x for i in h for x in (i["a"], i["b"])} - {"slide"})})
    st += cad.access(every, mounted())
    d = dict(printed_volume_mm3=v["pod"], printed_mass_g=m_print, fasteners_g=m_steel, axle_g=m_axle, axle_length_mm=0.0 if SHAFT else AXLE[1] - AXLE[0],
             spin_gap_min_mm=min(spin.values()), spin_gaps=spin, fit_overlap_mm3=cad.total(fit), fit_overlaps=[[i["a"], i["b"], i["volume_mm3"]] for i in fit],
             stops_deg=stops, stop_min_deg=min(stops.values()), stop_max_deg=max(stops.values()),
             **({"bore_wall_min_mm": channel_wall(), "bore_below_tab_mm": -D["tab_r"][1] - D["chan_top"], "wire_slack_mm": slack(),
                 "arm_below_duct_mm": P.duct_z - P.duct_h / 2 + D["arm_h"]} if D["arm"] == "slim" else {}),
             sweep_overlap_mm3=max(s["overlap_mm3"] for s in sweep), sweep=sweep, blocked_steps=cad.blocked(st), steps=st)
    evidence.write(out, "CAD/bicopter/tilt-pod/pod.py check", **d)
    cad.report(d, st, hide=["sweep"])


FIGURES = ("figures",)   # draws only: changing it does not put results out of date (report/sources.py)


def figures(folder):
    """The pod alone, as it is held: the printed part, then with what it carries (motor, ESC; the propeller left out so the hub
    shows), whole and cut along the axle. The tilt joint is a sibling part: the pod on it is the whole craft's picture."""
    held = printed() + [c for c in bought() if c["params"].get("body_name") != "prop"]
    lofted = [s["sketch"] for c in held if c["command"] == "solid.loft" for s in c["params"]["sections"]]
    clean = [cmd("browser.visibility", visible=False, items=lofted)] if lofted else []   # or the arm's outlines are drawn over it, and stay behind when it moves
    held = held + clean
    tool = "CAD/bicopter/tilt-pod/pod.py figures"
    cad.figure(f"{folder}/print.png", printed() + clean, tool=tool)
    cad.figure(f"{folder}/pod.png", held, tool=tool)
    over = [[1, 0, 0, 0], [0, -1, 0, 0], [0, 0, -1, 0]]   # turned upside down, to look at the arm from below
    cad.figure(f"{folder}/pod_below.png", held + [cmd("solid.move", bodies=cad.names(held), matrix=over)], tool=tool)
    for name, view in (("arm_side", "right"), ("arm_end", "back"), ("top", "top"), ("bottom", "bottom")):   # square on
        cad.figure(f"{folder}/pod_{name}.png", held, view, tool=tool)
    y = (D["arm_root"] + D["arm_cone"]) / 2 + 18   # across the arm, inside the duct
    cad.figure(f"{folder}/pod_across.png", held, "back", keep=((-1000, 1000), (-1000, y), (-1000, 1000)), tool=tool)
    cad.figure(f"{folder}/pod_section.png", held, "right", keep=((-1000, 0), (-1000, 1000), (-1000, 1000)), tool=tool)
    import exploded   # up the motor axis: the printed pod stays, the motor with its bolts and the propeller rise out of the duct
    parts = printed() + bought() + clean
    have = set(exploded.boxes(parts))
    exploded.view(f"{folder}/pod_exploded.png", parts, [("pod (printed)", ["pod"], None),
                  ("motor", ["motor_base", "bell"] + [b for b in have if b.startswith("bolt_")], "+z"),
                  ("propeller", ["prop"], "+z"), ("motor wires", [b for b in have if b.startswith("wire_")], "-z")], "right", tool=tool, gap=15)   # from the side: seen from above the disc hides the motor


def main():
    if sys.argv[1:2] == ["check"]:
        return check(sys.argv[2])
    if sys.argv[1:2] == ["figures"]:
        return figures(sys.argv[2])
    (HERE / "print.json").write_text(json.dumps(printed(), indent=1) + "\n")
    (HERE / "air.json").write_text(json.dumps(air(), indent=1) + "\n")
    (HERE / "pod.json").write_text(json.dumps(assembly(), indent=1) + "\n")


if __name__ == "__main__":
    main()
