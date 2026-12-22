"""Landing gear: four steel spring-wire feet (PLAN.md R10, Parts 6), as a SolidCraft script, and what they do on landing.

  gear.py              write gear.json: the four feet, for airframe/check.py layout and craft.py
  gear.py check OUT    stance, the tips' room beside the downwash, mass, and the landing (below)
  gear.py figures DIR

Each foot is a 90° arc of music wire (params.GEAR). It leaves the bottom of its bulkhead leg straight down from a blind hole and meets
the floor level, turned out from x so that its tip is at GEAR.tip_y. The hole is drilled up into the leg (BULKHEAD.foot).

Landing. The craft comes down at LOADS.touchdown_m_s, sim/bicopter/balloon_loss.py's limit for an emergency landing, with the
payload: LOADS.landing_kg, put at the centre of mass (which raises the share that the feet must stop). Four cases: level on all four feet;
rolled onto one side's two; pitched onto the fore or aft two; on one corner. In the last three the craft turns as it lands, so the feet
stop only an effective mass, 1 / (1/m + d²/I) for the contact at d from the centre of mass. Each foot then stores its share of that
mass's kinetic energy and of the work its weight does over the travel. The arc is solved as an elastica (large deflection, inextensible),
clamped at the hole, with the floor's push vertical at the tip; a 15 to 20 mm travel on a 60 mm radius is too far for the linear formula.
The craft drifting sideways at touchdown (LOADS.side_m_s) pushes the tip across the arc's plane. The foot stops its share of that
drift's energy as a spring, of the arc's stiffness for small loads times GEAR.side_stiffness, and the floor can give no more than
friction (GEAR.floor_mu) times its push: the smaller force acts. It twists and bends the wire at the leg: the stress is the equivalent of bending and torsion together. The leg is a column printed flat
(along the layers); its bending at the root of the hole and the bearing of the wire on the hole's wall are worked out by hand.
Not modelled: the bulkhead's own give (which lowers the force), the glue's grip against twisting, the wire's fatigue.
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
from cadcheck import cmd  # noqa: E402
from params import BULKHEAD as B, GEAR as G  # noqa: E402

CHECK_RULES = ("check",)
G_M_S2 = 9.81
FEET = {"foot_fr": (1, 1), "foot_ar": (-1, 1), "foot_fl": (1, -1), "foot_al": (-1, -1)}   # name -> (x sign, y sign)
BODIES = [b for n in FEET for b in (n, f"{n}_stem")]
CRAFT = HERE.parent / "craft.json"


def socket():
    """The hole's mouth, right fore foot: (x, y, z)."""
    return B["foot_x"], B["in"] + 3 + B["foot"][1] / 2, B["bottom"]


def turn():
    """The angle of the arc's plane from x, out towards y, that puts the tip at GEAR.tip_y."""
    s = (G["tip_y"] - socket()[1]) / G["R"]
    if not 0 < s < 1:
        raise ValueError(f"no arc of radius {G['R']} reaches y = {G['tip_y']} from y = {socket()[1]}")
    return math.asin(s)


def tip():
    x, y, z = socket()
    a = turn()
    return x + G["R"] * math.cos(a), G["tip_y"], z - G["R"]


def foot(name):
    sx, sy = FEET[name]
    x, y, z = socket()
    a, r = turn(), G["wire_d"] / 2
    u = (sx * math.cos(a), sy * math.sin(a), 0.0)
    m = (sx * x, sy * y, z)
    c = [m[0] + G["R"] * u[0], m[1] + G["R"] * u[1], z]
    d = [u[1], -u[0], 0.0]                               # u × z, horizontal; the turn follows the sketch normal (up), hence -90°
    arc = [cmd("sketch.create", plane={"origin": list(m), "x_dir": [1, 0, 0], "y_dir": [0, 1, 0]}),
           cmd("sketch.circle.center", center=[0, 0], radius=r), cmd("sketch.finish"),
           cmd("solid.revolve", axis={"origin": c, "dir": d}, angle="-90 deg", body_name=name)]
    # the stem in the hole is a body of its own, touching the arc: SolidCraft's join of the two fails at some sizes (no inertia at 2.0 mm,
    # an open intersection at 2.2), and the layout check only needs them to touch (params.ATTACH)
    return arc + [cmd("solid.cylinder", base=list(m), axis="Z", radius=r, height=G["socket_l"], body_name=f"{name}_stem")]


def gear():
    return [x for n in FEET for x in foot(n)] + [cmd("material.create", name="music_wire", density_g_cm3=G["density_g_cm3"]),
                                                  cmd("material.assign", bodies=BODIES, material="music_wire")]


# ---------------------------------------------------------------------------------------------------------------- landing

def arc(F, H=0.0, n=120):
    """Elastica of the arc under F (N) up at the tip and H (N) inward. Returns (rise of the tip mm, moment at the hole N·mm)."""
    R, ei = G["R"], G["E_MPa"] * math.pi * G["wire_d"] ** 4 / 64
    ds, th = math.pi * R / 2 / n, [math.pi / 2 * (i + 0.5) / n for i in range(n)]
    for _ in range(2000):
        h, z = [0.0], [0.0]
        for t in th:
            h.append(h[-1] + ds * math.sin(t))
            z.append(z[-1] - ds * math.cos(t))
        M = [F * (h[-1] - (h[i] + h[i + 1]) / 2) - H * ((z[i] + z[i + 1]) / 2 - z[-1]) for i in range(n)]
        new, a = [], 0.0
        for m in M:
            k = 1 / R + m / ei
            new.append(a + k * ds / 2)
            a += k * ds
        step = max(abs(p - q) for p, q in zip(new, th))
        th = [(p + q) / 2 for p, q in zip(new, th)]
        if step < 1e-10:
            return z[-1] + R, M[0]
    raise RuntimeError(f"the arc did not settle under {F} N")


def craft_inertia():
    """(mass kg, Ixx, Iyy kg·m²) of the craft with its payload at the centre of mass, from craft.json."""
    c = json.loads(CRAFT.read_text())["components"]
    m = sum(x["mass_kg"] for x in c)
    cm = [sum(x["mass_kg"] * x["pos_m"][i] for x in c) / m for i in range(3)]
    I = [0.0, 0.0]
    for x in c:
        r = [x["pos_m"][i] - cm[i] for i in range(3)]
        for k in (0, 1):
            I[k] += x["inertia_kg_m2"][k][k] + x["mass_kg"] * (sum(v * v for v in r) - r[k] ** 2)
    return max(m, P.LOADS["landing_kg"]), I[0], I[1]


def cases():
    """Landing case -> (effective mass kg, feet on the floor, feet on one bulkhead)."""
    m, ixx, iyy = craft_inertia()
    tx, ty, _ = (v / 1000 for v in tip())
    return {"level": (m, 4, 2), "rolled": (1 / (1 / m + ty ** 2 / ixx), 2, 2), "pitched": (1 / (1 / m + tx ** 2 / iyy), 2, 1),
            "corner": (1 / (1 / m + ty ** 2 / ixx + tx ** 2 / iyy), 1, 1)}


def strength():
    """Ultimate tensile strength of the wire, MPa, and the bending stress it may reach."""
    sut = G["Sut_MPa_2mm"] * (2.0 / G["wire_d"]) ** G["Sut_exp"]
    return sut, G["bend_share"] * sut


def land(mass, feet, step=0.25):
    """Peak force on each foot (N), its travel (mm) and the moment at its hole (N·mm), when the feet stop `mass` between them."""
    v = P.LOADS["touchdown_m_s"]
    F = work = rise = 0.0
    while True:
        F += step
        r, M = arc(F)
        work += (F - step / 2) * (r - rise)
        rise = r
        if work >= mass * (v * v / 2 * 1000 + G_M_S2 * rise) / feet:
            return F, rise, M


def side_force(F, mass, feet):
    """Sideways force at one tip (N): the drift stopped by the arc as a spring, or the floor's friction if that is less."""
    k = 1.0 / arc(1.0)[0] * G["side_stiffness"] * 1000          # N/m
    return min(G["floor_mu"] * F, P.LOADS["side_m_s"] * math.sqrt(k * mass / feet))


def wire_stress(F, M, S):
    """Equivalent stress at the hole, MPa: the in-plane moment with floor friction across the plane at the tip, which bends the wire
    about a second axis and twists it, each by friction × R (the tip is R out and R down from the hole)."""
    d, R = G["wire_d"], G["R"]
    side = S * R
    bend = math.hypot(M, side)
    return 32 / (math.pi * d ** 3) * math.sqrt(bend ** 2 + 0.75 * side ** 2)


def leg(F, M, S):
    """(bending stress at the leg's root, MPa; bearing of the wire on the hole's wall, MPa). The column is the leg's square section
    less the hole; the moment is the wire's at the hole, with friction's across it, and the floor's push acting off the plate's
    middle. The bearing is the moment carried as a couple over the hole's length, as a triangle of pressure each end."""
    fx, fy, _ = B["foot"]
    hole = B["foot_hole_r"]
    side = S * G["R"]
    off = socket()[1] - (B["in"] + B["t_low"] / 2)
    Ix = fx * fy ** 3 / 12 - math.pi * hole ** 4 / 4
    Iy = fy * fx ** 3 / 12 - math.pi * hole ** 4 / 4
    a = turn()
    mx = abs(M * math.sin(a)) + abs(side * math.cos(a)) + F * off           # about x, the floor's push in y
    my = abs(M * math.cos(a)) + abs(side * math.sin(a))
    sigma = mx * (fy / 2) / Ix + my * (fx / 2) / Iy
    bearing = 6 * math.hypot(M, side) / (2 * hole * G["socket_l"] ** 2)
    return sigma, bearing


def landing():
    sut, allow = strength()
    out = {}
    for name, (mass, feet, side) in cases().items():
        F, rise, M = land(mass, feet)
        S = side_force(F, mass, feet)
        s = wire_stress(F, M, S)
        lg, br = leg(F, M, S)
        out[name] = dict(mass_kg=mass, feet=feet, force_N=F, side_N=S, travel_mm=rise, moment_Nmm=M, wire_MPa=s, wire_use=s / allow,
                         bulkhead_N=F * side, leg_MPa=lg, bearing_MPa=br)
    return out, sut, allow


def check(out):
    v = cad.volumes(gear(), BODIES)
    mass = {n: x * G["density_g_cm3"] / 1000 for n, x in v.items()}
    x, y, z = tip()
    wash = P.rotor_span / 2 - wash_r()
    runs, sut, allow = landing()
    worst = lambda k: max(r[k] for r in runs.values())  # noqa: E731
    low = min(P.STANDINS["battery-rail"]["position_sensor"][1][2] - P.STANDINS["battery-rail"]["position_sensor"][2][2] / 2, B["bottom"])
    d = dict(mass_g=sum(mass.values()), masses_g={n: mass[n] + mass[f"{n}_stem"] for n in FEET}, turn_deg=math.degrees(turn()), tip_mm=[x, y, z],
             stance_x_mm=2 * x, stance_y_mm=2 * (y - G["wire_d"] / 2), wash_edge_y_mm=wash, tip_room_mm=wash - (y + G["wire_d"] / 2),
             swivel_room_deg=math.degrees((wash - y - G["wire_d"] / 2) / (G["R"] * math.cos(turn()))),
             sut_MPa=sut, wire_allow_MPa=allow, wire_use_max=worst("wire_use"), wire_MPa_max=worst("wire_MPa"),
             foot_N_max=worst("force_N"), bulkhead_N_max=worst("bulkhead_N"), travel_mm_max=worst("travel_mm"),
             leg_MPa_max=worst("leg_MPa"), bearing_MPa_max=worst("bearing_MPa"),
             floor_clear_mm=low - (z + worst("travel_mm")), cases=runs)
    evidence.write(out, "CAD/bicopter/gear/gear.py check", [CRAFT], **d)
    cad.report({k: v for k, v in d.items() if k not in ("cases", "masses_g")})
    for n, r in runs.items():
        print(f"  {n:8s} " + "  ".join(f"{k} {v:.3g}" for k, v in r.items()))


def wash_r():
    sys.path.insert(0, str(HERE.parents[1] / "quad/ducted-motor-mount"))
    from gen_ducted_mount import V3, v2_geometry
    return v2_geometry(V3)[5]


def figures(folder):
    t = "CAD/bicopter/gear/gear.py figures"
    sys.path.insert(0, str(HERE.parent / "boom"))
    import bulkhead
    cad.figure(f"{folder}/gear.png", gear() + bulkhead.frame(), "front", tool=t)
    cad.figure(f"{folder}/gear_iso.png", gear() + bulkhead.frame(), tool=t)


def main():
    if sys.argv[1:2] == ["check"]:
        return check(sys.argv[2])
    if sys.argv[1:2] == ["figures"]:
        return figures(sys.argv[2])
    (HERE / "gear.json").write_text(json.dumps(gear(), indent=1) + "\n")


if __name__ == "__main__":
    main()
