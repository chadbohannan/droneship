"""The craft as the flight simulator flies it: CAD/bicopter/craft.json, from the parts that airframe/check.py layout places.

Each placed part becomes one component with the mass, centre of mass and inertia that SolidCraft gives it, pods level. Rotors,
servo speed and drag come from params.FLIGHT. sim/bicopter/bicopter.json names the file. Body frame FRD (z down), in SI units.

  craft.py [--out FILE]
"""
import argparse
import hashlib
import json
import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path[:0] = [str(HERE), str(HERE / "airframe"), str(HERE / "tilt-joint")]
sys.path.append(str(REPO / "report"))
import cadcheck as cad  # noqa: E402
sys.path.append(str(REPO / "report/trace"))
import check as C  # noqa: E402
import sources  # noqa: E402
import params as P  # noqa: E402
from joint import friction  # noqa: E402

FLIP = (1, 1, -1)  # the CAD frame's z is up, the body frame's down


# What of params.py the craft is made from, as paths into it: made_from() hashes these values, not the file, so a change to another value
# (a landing speed) leaves craft.json current and a cached craft.py step kept. JOINT is held whole: joint.py reads most of it at import.
# main() checks it against what the run read (the step cache's trace), and stops if something read is missing here.
PARAMS_USED = (
    ('bearing_flange_w',),
    ('bearing_spacing',),
    ('bearing_w',),
    ('FLIGHT', 'body_CdA_m2'),
    ('FLIGHT', 'max_omega_rad_s'),
    ('FLIGHT', 'max_thrust_N'),
    ('FLIGHT', 'motor_time_constant_s'),
    ('FLIGHT', 'rotor_inertia_kg_m2'),
    ('FLIGHT', 'servo_rate_deg_s'),
    ('FLIGHT', 'servo_stall_error_deg'),
    ('FLIGHT', 'servo_stall_Nmm'),
    ('FLIGHT', 'tilt_backlash_deg'),
    ('FLIGHT', 'tilt_deadband_deg'),
    ('FLIGHT', 'torque_to_thrust_m'),
    ('JOINT',),
    ('LOADS', 'gyro_Nmm'),
    ('PARTS',),
    ('PLACEMENTS',),
    ('PRINT', 'density_g_cm3'),
    ('rotor_span',),
    ('STANDINS', 'tray', 'pi_navio'),
    ('tilt_max',),
)


def params_used():
    """{path: hash} of the PARAMS_USED values as they are now (report/trace/paramvalues.py)."""
    from paramvalues import name, plain, vhash
    out = {}
    for path in PARAMS_USED:
        ok = hasattr(P, path[0])          # read as any step reads it, so the step cache's trace records it
        v = getattr(P, path[0], None)
        for k in path[1:]:
            ok = ok and isinstance(v, dict) and k in v
            if not ok:
                break
            v = v[k]
        out[name(list(path))] = vhash(plain(v)) if ok else "-"
    return out


def unlisted_reads():
    """Paths into params.py that this run read and PARAMS_USED does not cover; known only under the step cache's trace."""
    trace, mine = os.environ.get("DRONESHIP_TRACE"), str(Path(P.__file__).resolve())
    if not trace:
        return []
    listed = {tuple(p) for p in PARAMS_USED}
    read = {(tuple(json.loads(n)), h) for ln in Path(trace).read_text().splitlines() if ln.startswith("v\t")
            for _, f, n, h in [ln.split("\t")] if str(Path(f).resolve()) == mine and n != "*"}
    covered = lambda p, h: any(p[:i] in listed for i in range(1, len(p) + 1)) or h == "present" and any(q[:len(p)] == p for q in listed)  # noqa: E731
    return sorted({p for p, h in read if not covered(p, h)})


def made_from():
    """{file: hash of what it means}. No time and no comments count, so craft.json changes only when the craft may have; of params.py
    only the PARAMS_USED values count. flights.py compares it with the files as they are, and refuses to fly an old craft."""
    used = [Path(__file__), Path(C.__file__), Path(cad.__file__), *C.made_from(C.part_files())]
    out = {str(f.relative_to(REPO)): hashlib.sha256(repr(sources.meaning(f.name, f.read_text())).encode()).hexdigest()[:16]
           for f in sorted({f.resolve() for f in used})}
    out[str(Path(P.__file__).resolve().relative_to(REPO))] = hashlib.sha256(json.dumps(params_used(), sort_keys=True).encode()).hexdigest()[:16]
    return dict(sorted(out.items()))


def components(files):
    """(components, height of the lowest body in mm), from the parts placed as in the layout check."""
    with tempfile.TemporaryDirectory() as t:
        script, low = [], 0.0
        for part, places in P.PLACEMENTS.items():
            for name, zrot in places:
                f = Path(t) / f"{name}.json"
                f.write_text(json.dumps(C.renamed(files[part], name)))
                cad.solidcraft("run", f, "--save", f.with_suffix(".sc"), "--quiet")
                script.append(cad.cmd("component.insert_design", path=str(f.with_suffix(".sc")), name=name, matrix=C.placement(name, zrot, 0)))
            low = min([low] + [b["bbox"]["min"][2] for b in cad.run(json.loads(files[part].read_text()), "eval")["bodies"]])
        found = cad.run([*script, cad.cmd("assembly.mass_properties")])[-1]["occurrences"]
    out = []
    for o in found:
        if not o["mass"]:
            continue
        m, inertia = o["mass"], o["mass"]["inertia_world_kg_mm2"]
        out.append({"name": o["name"].split(":")[0], "mass_kg": m["mass_kg"], "source": "CAD", "pos_m": [FLIP[i] * m["center_of_mass_mm"][i] / 1000 for i in range(3)],
                    "inertia_kg_m2": [[FLIP[i] * FLIP[j] * inertia[i][j] / 1e6 for j in range(3)] for i in range(3)]})
    if len(out) != sum(len(x) for x in P.PLACEMENTS.values()):
        sys.exit(f"{len(out)} placed parts have a mass, not all of {P.PLACEMENTS}")
    return out, low


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default=HERE / "craft.json")
    files, F = C.part_files(), P.FLIGHT
    out = ap.parse_args().out
    parts, low = components(files)
    _, centre, size = P.STANDINS["tray"]["pi_navio"]
    y = P.rotor_span / 2000
    doc = dict(tool="CAD/bicopter/craft.py", made_from=made_from(), components=parts,
                   imu_pos_m=[0, 0, -(centre[2] + size[2] / 2 - 5) / 1000], gear_pos_m=[0, 0, -low / 1000],  # the Navio2, on top of the Pi
                   rotors={"right": {"pos_m": [0, y, 0], "spin": 1, "throttle_ch": 1, "tilt_ch": 3}, "left": {"pos_m": [0, -y, 0], "spin": -1, "throttle_ch": 2, "tilt_ch": 4},
                           **{k: F[k] for k in ("max_thrust_N", "max_omega_rad_s", "torque_to_thrust_m", "motor_time_constant_s", "rotor_inertia_kg_m2")}},
                   tilt={"max_deg": P.tilt_max, "rate_deg_s": F["servo_rate_deg_s"], "sign": 1,
                         "backlash_deg": F["tilt_backlash_deg"], "deadband_deg": F["tilt_deadband_deg"] + friction()[1], "friction_Nmm": friction()[0]}, drag={"body_CdA_m2": F["body_CdA_m2"]})
    if missing := unlisted_reads():
        sys.exit(f"craft.py read values of params.py that PARAMS_USED leaves out, so a change to them would not show in made_from: "
                 f"{', '.join('.'.join(map(str, p)) for p in missing)}. Add them to PARAMS_USED")
    Path(out).write_text(json.dumps(doc, indent=1) + "\n")
    m = sum(c["mass_kg"] for c in parts)
    print(f"{m * 1000:.1f} g, centre of mass {sum(c['mass_kg'] * c['pos_m'][2] for c in parts) / m * 1000:.1f} mm below the axis, {len(parts)} parts")


if __name__ == "__main__":
    main()
