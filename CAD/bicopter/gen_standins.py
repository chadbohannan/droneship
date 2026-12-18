"""Write the bicopter's stand-in parts as SolidCraft scripts: <part>/standin.json.

Each body is a block (or the real v3 duct, for the pod) whose material density makes its mass the budget
mass, so assembly mass properties and clearances come out of SolidCraft. Parts are authored in place
(params.py's CAD frame), the pod at the origin so a placement can tilt it about y.
"""
import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent / "quad/ducted-motor-mount"))
import params as P  # noqa: E402
from gen_ducted_mount import V3, duct_commands  # noqa: E402


def body(name, mass, cmd, volume):
    return [cmd, {"command": "material.create", "params": {"name": f"standin_{name}",
                                                           "density_g_cm3": mass / volume * 1000}},
            {"command": "material.assign", "params": {"bodies": name, "material": f"standin_{name}"}}]


def box(name, mass, centre, size):
    return body(name, mass, {"command": "solid.box", "params": {"center": centre, "length": size[0],
                "width": size[1], "height": size[2], "body_name": name}}, size[0] * size[1] * size[2])


def cyl(name, mass, base, axis, r, h):
    return body(name, mass, {"command": "solid.cylinder", "params": {"base": base, "axis": axis, "radius": r,
                "height": h, "body_name": name}}, math.pi * r * r * h)


DUCT_VOLUME = 15501.903  # mm³, solidcraft-cli eval of ducted_motor_mount_v3_duct.json


def pod():
    duct = duct_commands(V3)
    duct[0]["params"]["plane"]["origin"] = [0, 0, P.duct_z - P.duct_h / 2]  # part origin on the tilt axis
    assert duct[-1]["command"] == "solid.revolve"
    cmds = duct[:-1] + body("shroud", P.DUCT_MASS, dict(duct[-1], params=dict(duct[-1]["params"], body_name="shroud")),
                            DUCT_VOLUME)
    m, c, _ = P.STANDINS["tilt-pod"]["motor_prop"]
    cmds += cyl("motor_prop", m, [0, 0, c[2] - 11.5], "Z", P.motor_d / 2, 23)
    for b, (m, c, s) in P.STANDINS["tilt-pod"].items():
        if b == "axle":
            cmds += cyl(b, m, [0, P.JOINT["axle_end"] - P.rotor_span / 2, 0], "Y", P.axle_d / 2, 2 * (c[1] + P.rotor_span / 2 - P.JOINT["axle_end"]))
        elif b != "motor_prop":
            cmds += box(b, m, c, s)
    return cmds


def part(name):
    if name == "tilt-pod":
        return pod()
    cmds = []
    for b, (m, c, s) in P.STANDINS[name].items():
        cmds += (cyl(b, m, [0, -P.BOOM_LENGTH / 2, c[2]], "Y", P.boom_od / 2, P.BOOM_LENGTH) if b == "boom"
                 else box(b, m, c, s))
    return cmds


def main():
    for name in P.STANDINS:
        if name in ("boom", "gear", "tray", "battery-rail"):      # boom/bulkhead.py, gear/gear.py, tray/tray.py and battery-rail/bay.py write the whole part
            continue
        out = HERE / name / "standin.json"
        out.write_text(json.dumps(part(name), indent=1) + "\n")
        print(out.relative_to(HERE))


if __name__ == "__main__":
    main()
