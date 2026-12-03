"""Checks of the bicopter stand-in parts and their assembly, with SolidCraft. Writes result JSON in the
report tools' form (tool, inputs with sha256, created).

  airframe/check.py part SCRIPT --out JSON
      mass and centre of mass of one part
  airframe/check.py layout --part NAME=SCRIPT ... --out JSON
      places the parts (params.PLACEMENTS), and at each tilt of the sweep: total mass, centre of
      mass, and each pod's overlap with and distance to every other part (PLAN.md R0, R7, R9; V3, V4).
      --figures DIR adds snapshots of the assembly (from the right, along x; and iso)
"""
import argparse
import datetime
import hashlib
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import params as P  # noqa: E402

CLI = os.environ.get("SOLIDCRAFT_CLI") or shutil.which("solidcraft-cli")


def run(args):
    r = subprocess.run([CLI, *map(str, args)], capture_output=True, text=True)
    if r.returncode:
        sys.exit(f"solidcraft-cli {args[0]} failed:\n{r.stdout[-2000:]}{r.stderr[-2000:]}")
    return r


def sha(f):
    return hashlib.sha256(Path(f).read_bytes()).hexdigest()


def stamp(tool, inputs, **values):
    return {"tool": tool, "inputs": {str(k): sha(v) for k, v in inputs.items()},
            "created": datetime.datetime.now().astimezone().isoformat(timespec="seconds"), **values}


def crop(png, pad=20):
    """Trim a transparent snapshot to its contents, as report/tool's render does."""
    import matplotlib.image as mpimg
    import numpy as np
    img = mpimg.imread(png)
    ys, xs = np.nonzero(img[..., 3] > 0.02)
    mpimg.imsave(png, img[max(ys.min() - pad, 0):ys.max() + pad, max(xs.min() - pad, 0):xs.max() + pad])


def cmd_part(a):
    with tempfile.TemporaryDirectory() as t:
        out = Path(t) / "eval.json"
        run(["eval", a.script, "--json-out", out, "--quiet"])
        d = json.loads(out.read_text())
    m = sum(b["mass_g"] for b in d["bodies"])
    com = [sum(b["mass_g"] * b["center_of_mass"][i] for b in d["bodies"]) / m for i in range(3)]
    res = stamp("CAD/bicopter/airframe/check.py part (solidcraft-cli eval)", {"script": a.script}, mass_g=m, com_mm=com,
                bodies={b["name"]: {"mass_g": b["mass_g"], "volume_mm3": b["volume_mm3"]} for b in d["bodies"]})
    Path(a.out).write_text(json.dumps(res, indent=1) + "\n")


def renamed(script, prefix):
    """The part's commands with its body and material names prefixed, so each placement's are distinct."""
    out = []
    for c in json.loads(Path(script).read_text()):
        p = dict(c["params"])
        for k in ("body_name", "name", "material") if c["command"].startswith(("solid.", "material.")) else ():
            if k in p and not (c["command"] == "solid.revolve" and k == "name"):
                p[k] = f"{prefix}.{p[k]}"
        if "bodies" in p:
            p["bodies"] = f"{prefix}.{p['bodies']}"
        out.append(dict(c, params=p))
    return out


def placement(name, zrot, tilt):
    """Row-major 3x4: turn about z (left side), tilt about y, then move a pod out to its rotor centre."""
    cz, sz = math.cos(math.radians(zrot)), math.sin(math.radians(zrot))
    ct, st = math.cos(math.radians(tilt)), math.sin(math.radians(tilt))
    Rz = [[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]]
    Ry = [[ct, 0, st], [0, 1, 0], [-st, 0, ct]] if name.startswith("pod") else [[1, 0, 0], [0, 1, 0], [0, 0, 1]]
    R = [[sum(Ry[i][k] * Rz[k][j] for k in range(3)) for j in range(3)] for i in range(3)]
    y = (P.rotor_span / 2 if zrot == 0 else -P.rotor_span / 2) if name.startswith("pod") else 0
    return [R[0] + [0], R[1] + [y], R[2] + [0]]


def cmd_layout(a):
    parts = dict(s.split("=", 1) for s in a.part)
    missing = set(P.PLACEMENTS) - set(parts)
    if missing:
        sys.exit(f"missing --part for {sorted(missing)}")
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        bodies = {}  # placement -> its body names
        for part, places in P.PLACEMENTS.items():
            for name, _ in places:
                cmds = renamed(parts[part], name)
                bodies[name] = [c["params"]["body_name"] for c in cmds if "body_name" in c["params"]]
                (t / f"{name}.json").write_text(json.dumps(cmds))
                run(["run", t / f"{name}.json", "--save", t / f"{name}.sc", "--quiet"])
        pods = [b for n in bodies if n.startswith("pod") for b in bodies[n]]
        rest = [b for n in bodies if not n.startswith("pod") for b in bodies[n]]
        sweep = []
        for tilt in P.tilt_sweep:
            script = [{"command": "component.insert_design",
                       "params": {"path": str(t / f"{name}.sc"), "name": name, "matrix": placement(name, z, tilt)}}
                      for part, places in P.PLACEMENTS.items() for name, z in places]
            if a.figures and tilt in (0, 45):
                (t / "place.json").write_text(json.dumps(script))
                for view in ("right", "iso"):
                    png = Path(a.figures) / f"layout_tilt{tilt:+.0f}_{view}.png"
                    png.parent.mkdir(parents=True, exist_ok=True)
                    run(["snapshot", t / "place.json", "--out", png, "--width", 1400, "--height", 900, "--view", view,
                         "--transparent", "--no-grid", "--no-axes"])
                    crop(png)
            script += [{"command": "assembly.mass_properties", "params": {}},
                       {"command": "inspect.interference", "params": {"bodies": pods, "against": rest}},
                       {"command": "inspect.clearance", "params": {"bodies": pods, "against": rest,
                                                                   "nearest": 1}}]
            (t / "layout.json").write_text(json.dumps(script))
            res = json.loads(run(["run", t / "layout.json", "--results", "--quiet"]).stdout)
            mp, itf, clr = res[-3:]
            occ = [o for o in mp["occurrences"] if o["mass"]]
            m = sum(o["mass"]["mass_kg"] for o in occ) * 1000
            com = [sum(o["mass"]["mass_kg"] * o["mass"]["center_of_mass_mm"][i] for o in occ) * 1000 / m
                   for i in range(3)]
            if clr.get("unchecked_count"):
                sys.exit(f"clearance check incomplete at {tilt}°: {clr['unchecked']}")
            near = min(({"pod_body": b, "part_body": n[0]["body"], "gap_mm": n[0]["distance_mm"]}
                        for b, n in clr["nearest"].items() if n), key=lambda g: g["gap_mm"])
            sweep.append({"tilt_deg": tilt, "mass_g": m, "com_mm": com, "com_below_axis_mm": -com[2],
                          "overlap_mm3": sum(i["volume_mm3"] for i in itf["interferences"]),
                          "overlaps": [{"pod": i["a"], "part": i["b"], "volume_mm3": i["volume_mm3"]}
                                       for i in itf["interferences"]],
                          "nearest": near})
    zero = next(s for s in sweep if s["tilt_deg"] == 0)
    res = stamp("CAD/bicopter/airframe/check.py layout (solidcraft-cli run)", {p: s for p, s in parts.items()},
                mass_g=zero["mass_g"], com_below_axis_mm=zero["com_below_axis_mm"],
                overlap_max_mm3=max(s["overlap_mm3"] for s in sweep),
                gap_min_mm=min(s["nearest"]["gap_mm"] for s in sweep), sweep=sweep)
    Path(a.out).write_text(json.dumps(res, indent=1) + "\n")


def main():
    if not CLI:
        sys.exit("SolidCraft CLI not found: set SOLIDCRAFT_CLI or put solidcraft-cli on PATH")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("part")
    p.add_argument("script")
    p.add_argument("--out", required=True)
    p.set_defaults(fn=cmd_part)
    p = sub.add_parser("layout")
    p.add_argument("--part", action="append", default=[], help="NAME=SCRIPT, NAME as in params.PLACEMENTS")
    p.add_argument("--out", required=True)
    p.add_argument("--figures", help="folder for right and iso snapshots at 0° and 45° tilt")
    p.set_defaults(fn=cmd_layout)
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
