#!/usr/bin/env python3
"""Write the ducted motor mount's SolidCraft scripts and the matching CFD duct profiles from one set of numbers.

Frame: part coordinates of `ducted_motor_mount_4in_prop`: mounting pin at the origin, motor axis at x = motor_x
(-58 for v1 and v2, -67 for v3), arm base at z = 0, thrust along +z. Duct profiles are (r, z) about the motor axis.

Outputs (paths relative to the repository root):
  CAD/solidcraft/ducted_motor_mount_v2.json         revised mount (quad-0003)
  CAD/solidcraft/ducted_motor_mount_v2_duct.json    its duct alone, for mass
  CAD/solidcraft/ducted_motor_mount_v2_noduct.json  its arm and post without the duct, for mass
  CAD/solidcraft/ducted_motor_mount_v3.json         67 mm arm, 10 mm lip, flared exit, spokes and root web (quad-0004)
  CAD/solidcraft/ducted_motor_mount_v3_duct.json    its duct alone, for mass
  CAD/solidcraft/ducted_motor_mount_v3_noduct.json  its arm, root web and post without the duct or spokes, for mass
  CAD/solidcraft/ducted_motor_mount_4in_prop_duct.json  the printed (v1) duct alone, for mass
  sim/configs/duct_v1_outboard.json, duct_v1_inboard.json, duct_v2.json, duct_v3.json, open_disk_mixed.json
"""
import json
import math
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]

V1 = {  # printed duct, `CAD/parts/ducted_motor_mount_4in_prop.scad`: inner cone r 51 -> 53 over 43.5 mm, 1 mm wall
    "r_bottom": 51.0, "r_top": 53.0, "height": 43.5, "wall": 1.0,
    "rim_outboard": 28.0,   # top of the trimmed rim on the outboard side (trim cylinder r 370 at z 398)
    "rim_inboard": 42.33,   # on the inboard side, 102 mm across the trim cylinder
}

V2 = {
    "motor_x": -58.0,       # pin to motor axis, `mounting_arm_pin_to_motor_length` in CAD/params.scad (v1 and v2)
    "prop_radius": 50.5,    # listed Gemfan D4-5 radius
    "tip_gap": 1.0,         # radial clearance at the rotor band
    "wall": 1.0,
    "band": (23.0, 31.0),   # straight section around the blade (blade 24-30 mm above the arm base)
    "lip_radius": 6.0,      # quarter-round inlet lip above the band
    "diffuser_deg": 0.0,    # half-angle of the exit below the band; any flare at z < 10 reaches the box corner post
    "beam_depth": 0.8,      # beam height / width (v1: 0.5)
    "beam_z": 2.2,          # beam centre height (v1: 3.5): its top stays below the plate top (z 7) under the
                            # motor, and its outboard end passes 0.6 mm below the duct's bottom edge, not level with it
    "spokes": None,
    "root_web": None,
}

V3 = {
    **V2,
    "motor_x": -67.0,       # 9 mm longer arm: the lip's outer edge (r 51.5 + 10) stays 5.5 mm from the pin, clear of
                            # the top screw's 2.5 mm counterbore, and the exit can flare clear of the box corner post
    "lip_radius": 10.0,
    "diffuser_deg": 6.0,    # exit half-angle below the band: r 51.5 -> 53.9 at the arm base, 12 mm from the pin
    "spokes": {"width": 2.0, "z": (-3.0, 7.0)},     # vertical blades from the motor plate to the duct wall at +-90
                            # degrees from the arm: thrust and torque also reach the duct ring, which is deep along
                            # the thrust axis; narrow in plan view, so little extra area under the prop wash. 3 mm
                            # wide gave 6% less tilt for 1 g more per mount (trial FEM, 1.0 mm tetrahedra)
    "root_web": {"x": (-17.0, -6.0), "width": 4.0, "z_top": 31.0},  # vertical web outside the duct between the beam
                            # root, the duct wall and the top-plate post; stays 6 mm from the pin, clear of the box
                            # corner post (r 5 below z 10) and the top screw's access hole (r 3)
}

ROTOR_Z = 27.0              # disk centre: blade 24-30 mm above the arm base, estimate


def v2_geometry(p=V2):
    r_in = p["prop_radius"] + p["tip_gap"]
    t, (zb, zt), L = p["wall"], p["band"], p["lip_radius"]
    r_exit = r_in + zb * math.tan(math.radians(p["diffuser_deg"]))
    return r_in, t, zb, zt, L, r_exit


def v2_profile(arc_step_deg=3.0, p=V2):
    """Closed (r, z) polygon of the v2 (or v3) duct wall, arcs split into straight pieces for the CFD mesh."""
    r_in, t, zb, zt, L, r_exit = v2_geometry(p)
    c = (r_in + L, zt)
    n = round(90 / arc_step_deg)
    outer_arc = [(c[0] - L * math.cos(math.radians(90 * k / n)), c[1] + L * math.sin(math.radians(90 * k / n)))
                 for k in range(n + 1)]                                  # (r_in, zt) up to (c, zt + L)
    inner_arc = [(c[0] - (L - t) * math.cos(math.radians(90 * k / n)), c[1] + (L - t) * math.sin(math.radians(90 * k / n)))
                 for k in reversed(range(n + 1))]                        # back down to (r_in + t, zt)
    pts = [(r_exit, 0.0), (r_in, zb)] + outer_arc + inner_arc + [(r_in + t, zb), (r_exit + t, 0.0)]
    return [[round(r, 4), round(z, 4)] for r, z in pts]


def v1_profile(rim):
    p = V1
    slope = (p["r_top"] - p["r_bottom"]) / p["height"]
    return [[p["r_bottom"], 0.0], [round(p["r_bottom"] + slope * rim, 4), rim],
            [round(p["r_bottom"] + p["wall"] + slope * rim, 4), rim], [p["r_bottom"] + p["wall"], 0.0]]


def cmd(command, **params):
    return {"command": command, "params": params}


def sketch_plane(p):
    return {"origin": [p["motor_x"], 0, 0], "x_dir": [1, 0, 0], "y_dir": [0, 0, 1]}


def duct_commands(p=V2):
    """Revolve the duct wall about the motor axis. Near the pin it clears the box corner post (r 5 mm about the
    pin, below z = 10) by 0.5 mm, as v1 does; the lip, at z 31-37, is above the box walls and below the top panel."""
    r_in, t, zb, zt, L, r_exit = v2_geometry(p)
    c = [r_in + L, zt]
    return [
        cmd("sketch.create", plane=sketch_plane(p), name="duct_profile"),
        cmd("sketch.line", points=[[r_exit, 0], [r_in, zb], [r_in, zt]]),
        cmd("sketch.arc.center_point", center=c, start=[r_in, zt], sweep=-90),
        cmd("sketch.line", points=[[c[0], zt + L], [c[0], zt + L - t]]),
        cmd("sketch.arc.center_point", center=c, start=[c[0], zt + L - t], sweep=90),
        cmd("sketch.line", points=[[r_in + t, zt], [r_in + t, zb], [r_exit + t, 0], [r_exit, 0]]),
        cmd("sketch.finish"),
        cmd("solid.revolve", sketch="duct_profile", axis="y", body_name="shroud"),
    ]


def arm_commands(p=V2):
    """v1 arm with a deeper beam whose outboard end stops inside the duct wall."""
    r_in, t, zb, zt, L, r_exit = v2_geometry(p)
    mx = p["motor_x"]
    x0 = mx - (r_exit + t / 2)                      # beam starts mid-way through the outboard duct wall
    holes = [(round(mx + dx, 3), dy) for dx, dy in ((5.657, 5.657), (-5.657, 5.657), (-5.657, -5.657), (5.657, -5.657))]
    out = [
        cmd("solid.cylinder", body_name="arm", base=[mx, 0, 0], axis="Z", radius=12, height=7),
        cmd("solid.cone", body_name="beam", base=[x0, 0, 0], axis="X", radius=3.5, top_radius=7, height=0.2 - x0),
        cmd("solid.scale", bodies=["beam"], factors=[1, 1, p["beam_depth"]], origin=[0, 0, 0]),
        cmd("solid.move", bodies=["beam"], translate=[0, 0, p["beam_z"]]),
        cmd("solid.box", body_name="block", center=[0, 0, 3.5], length=10, width=10, height=7),
        cmd("solid.move", bodies=["block"], origin=[0, 0, 0], axis=[0, 0, 1], angle=45),
        cmd("solid.combine", target="arm", tools=["beam", "block"], operation="join"),
    ] + stiffener_commands(p) + [
        cmd("solid.cylinder", body_name="pin_hole", base=[0, 0, -3], axis="Z", diameter=3, height=13),
        cmd("solid.cylinder", body_name="wire_hole", base=[-3, 0, -4], axis=[-0.9396926, 0, 0.3420201],
            diameter=6, height=40),
    ]
    tools = ["pin_hole", "wire_hole"]
    for i, (x, y) in enumerate(holes, 1):
        out.append(cmd("solid.cylinder", body_name=f"m{i}", base=[x, y, -3], axis="Z", diameter=3, height=10))
        out.append(cmd("solid.cylinder", body_name=f"c{i}", base=[x, y, -3], axis="Z", diameter=5, height=6))
        tools += [f"m{i}", f"c{i}"]
    out.append(cmd("solid.combine", target="arm", tools=tools, operation="cut"))
    return out


def stiffener_commands(p):
    """v3 only: the side spokes and the root web, joined to the arm before its holes are cut. The web is trimmed to
    the duct's inner surface, so it joins the duct wall from outside; the noduct variant (no `spokes`) keeps the web
    and drops the spokes, which would hang free without the duct."""
    out = []
    if p.get("root_web"):
        r_in, t, zb, zt, L, r_exit = v2_geometry(p)
        w, (xa, xb) = p["root_web"], p["root_web"]["x"]
        out += [
            cmd("solid.box", body_name="root_web", corner=[xa, -w["width"] / 2, 0], length=xb - xa, width=w["width"],
                height=w["z_top"]),
            cmd("sketch.create", plane=sketch_plane(p), name="bore_profile"),
            cmd("sketch.line", points=[[0, -5], [r_exit, -5], [r_exit, 0], [r_in, zb], [r_in, 60], [0, 60]],
                closed=True),
            cmd("sketch.finish"),
            cmd("solid.revolve", sketch="bore_profile", axis="y", body_name="bore"),
            cmd("solid.combine", target="root_web", tools=["bore"], operation="cut"),
            cmd("solid.combine", target="arm", tools=["root_web"], operation="join"),
        ]
    if p.get("spokes"):
        r_in, t, zb, zt, L, r_exit = v2_geometry(p)
        s, (za, zb_) = p["spokes"], p["spokes"]["z"]
        reach = r_exit + t / 2 - 10.0               # from inside the motor plate (r 10) to mid-way through the wall
        out += [cmd("solid.box", body_name=f"spoke{k}", corner=[p["motor_x"] - s["width"] / 2, y0, za],
                    length=s["width"], width=reach, height=zb_ - za)
                for k, y0 in ((1, 10.0), (2, -10.0 - reach))]
        out.append(cmd("solid.combine", target="arm", tools=["spoke1", "spoke2"], operation="join"))
    return out


def post_commands(p=V2):
    """v1 top-plate post, cut by the duct bore (the same radius as the duct's band, so the faces coincide). It fills
    the lip over its own width, about 14 mm of the lip's 360 mm circumference, which ties it to the duct; cutting
    the lip's air space out of it as well leaves the top of the post unattached."""
    r_in, t, zb, zt, L, r_exit = v2_geometry(p)
    return [
        cmd("solid.cylinder", body_name="post", base=[-12, 0, 30.5], axis=[0.5, 0, 0.8660254], diameter=14, height=20),
        cmd("sketch.create", plane=sketch_plane(p), name="air_profile"),
        cmd("sketch.line", points=[[0, zb], [r_in, zb], [r_in, 60], [0, 60]], closed=True),
        cmd("sketch.finish"),
        cmd("solid.revolve", sketch="air_profile", axis="y", body_name="air"),
        cmd("solid.box", body_name="post_top", corner=[-13, -10, 43.5], length=25, width=20, height=10),
        cmd("solid.combine", target="post", tools=["air", "post_top"], operation="cut"),
    ]


def screw_commands(target):
    """Top-plate screw hole and counterbore, and room below them to put the screw in; cut after joining,
    so the lip is cut too where it passes the pin."""
    return [
        cmd("solid.cylinder", body_name="top_hole", base=[0, 0, 33], axis="Z", diameter=3, height=10.5),
        cmd("solid.cylinder", body_name="top_bore", base=[0, 0, 33], axis="Z", diameter=5, height=6.9),
        cmd("solid.cylinder", body_name="screw_access", base=[0, 0, 10], axis="Z", diameter=6, height=23),
        cmd("solid.combine", target=target, tools=["top_hole", "top_bore", "screw_access"], operation="cut"),
    ]


def cfd_config(name, profile, **extra):
    cfg = json.loads((REPO / "sim/configs/bare_disk.json").read_text())
    cfg.update(name=name, rotor_z_mm=ROTOR_Z, duct_profile_mm=profile, iterations=4000, write_interval=500,
               target_total_thrust_N=None, adjust_interval=1000, max_iterations=12000,
               # Wall-resolved duct wall and k-omega SST without its shear-stress limiter: the setting closest to
               # Pereira (2008) in sim/validation, still low on diffuser duct thrust.
               wall_layers={"first_m": 2e-5, "ratio": 1.15, "thickness_m": 0.002, "fan_corners": False},
               turbulence={"model": "kOmegaSST", "coeffs": {"b1": 1e-6}}, **extra)
    return cfg


def mount_scripts(p, tag):
    return {
        f"ducted_motor_mount_{tag}.json": duct_commands(p) + arm_commands(p) + post_commands(p)
        + [cmd("solid.combine", target="shroud", tools=["arm", "post"], operation="join")]
        + screw_commands("shroud"),
        f"ducted_motor_mount_{tag}_duct.json": duct_commands(p),
        f"ducted_motor_mount_{tag}_noduct.json": arm_commands({**p, "spokes": None}) + post_commands(p)
        + [cmd("solid.combine", target="arm", tools=["post"], operation="join")]
        + screw_commands("arm"),
    }


def main():
    sc = REPO / "CAD/solidcraft"
    scripts = {
        **mount_scripts(V2, "v2"),
        "ducted_motor_mount_4in_prop_duct.json":
            json.loads((sc / "ducted_motor_mount_4in_prop.json").read_text())[:4],
        **mount_scripts(V3, "v3"),
    }
    for name, commands in scripts.items():
        (sc / name).write_text("[\n" + ",\n".join("  " + json.dumps(c) for c in commands) + "\n]\n")
    configs = {
        "duct_v1_outboard": v1_profile(V1["rim_outboard"]),
        "duct_v1_inboard": v1_profile(V1["rim_inboard"]),
        "duct_v2": v2_profile(),
        "duct_v3": v2_profile(p=V3),
        "open_disk_mixed": [],
    }
    for name, profile in configs.items():
        cfg = cfd_config(name, profile)
        # Gmsh's wall layers need fans at v3's blunt lip and trailing edge; fans break the other ducts' meshes.
        # duct_v1_outboard fails checkMesh with layers either way.
        cfg["wall_layers"]["fan_corners"] = name == "duct_v3"
        (REPO / f"sim/configs/{name}.json").write_text(json.dumps(cfg, indent=1) + "\n")


if __name__ == "__main__":
    main()
