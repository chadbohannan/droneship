"""Checks of the bicopter stand-in parts and their assembly, with SolidCraft. Writes result JSON in the
report tools' form (tool, inputs with sha256, created) and, for --out in an iteration's workspace, records the run.

  airframe/check.py part SCRIPT --out JSON
      mass and centre of mass of one part
  airframe/check.py layout [--part NAME=SCRIPT ...] --out JSON
      places the parts (params.PARTS, unless given with --part; params.PLACEMENTS), and at each tilt of the sweep: total mass, centre of
      mass, each pod's overlap with and distance to every other part (PLAN.md R0, R7, R9; V3, V4), and the
      distance from the compass body to each magnetic source (params.COMPASS, params.MAGNETIC; R13); the
      volume each duct's downwash keep-out (params.WASH_LENGTH) shares with any other part; and, pods
      level, the gap between each body and the body that carries it (params.ATTACH) and the volume any two
      non-pod bodies share, other than a body and its carrier. undeclared_overlap_mm3 is what any two bodies of the
      craft share, within a part too, beyond params.OVERLAP_ALLOWED; `allowances` lists what that and CLEARANCE_EXEMPT let pass.
      --figures DIR adds snapshots of the assembly: level from iso, right (along x), front (along the tilt axis), top and bottom; tilted 45° from iso and front
"""
import argparse
import json
import os
from concurrent.futures import ThreadPoolExecutor
import math
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.append(str(Path(__file__).resolve().parents[3] / "report"))
import cadcheck as cad  # noqa: E402
import evidence  # noqa: E402
import params as P  # noqa: E402


def cmd_part(a):
    with tempfile.TemporaryDirectory() as t:
        out = Path(t) / "eval.json"
        cad.solidcraft("eval", a.script, "--json-out", out, "--quiet")
        d = json.loads(out.read_text())
    m = sum(b["mass_g"] for b in d["bodies"])
    com = [sum(b["mass_g"] * b["center_of_mass"][i] for b in d["bodies"]) / m for i in range(3)]
    evidence.write(a.out, "CAD/bicopter/airframe/check.py part (solidcraft-cli eval)", [a.script], mass_g=m, com_mm=com,
                   bodies={b["name"]: {"mass_g": b["mass_g"], "volume_mm3": b["volume_mm3"]} for b in d["bodies"]})


def renamed(script, prefix):
    """The part's commands with its body and material names prefixed, so each placement's are distinct."""
    out = []
    for c in json.loads(Path(script).read_text()):
        p = dict(c["params"])
        for k in ("body_name", "name", "material") if c["command"].startswith(("solid.", "material.")) else ():
            if k in p and not (c["command"] == "solid.revolve" and k == "name"):
                p[k] = f"{prefix}.{p[k]}"
        for k in ("bodies", "targets", "target", "tools"):       # the last two: a combine's bodies
            if k in p:
                p[k] = f"{prefix}.{p[k]}" if isinstance(p[k], str) else [f"{prefix}.{b}" for b in p[k]]
        out.append(dict(c, params=p))
    return out


def wash_exempt(i):
    """An interference with a downwash keep-out that params.WASH_EXEMPT excuses: either body's name, after its part, starts with a key."""
    return any(b.split(".")[-1].startswith(k) for b in (i["a"], i["b"]) for k in P.WASH_EXEMPT)


def wash_commands(name):
    """The keep-out: the duct's exit circle carried WASH_LENGTH downstream, in the pod's frame."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "quad/ducted-motor-mount"))
    from gen_ducted_mount import V3, v2_geometry
    r_exit = v2_geometry(V3)[5]
    return [{"command": "solid.cylinder", "params": {"base": [0, 0, P.duct_z - P.duct_h / 2 - P.WASH_LENGTH], "axis": "Z",
                                                     "radius": r_exit, "height": P.WASH_LENGTH, "body_name": f"{name}.wash"}}]


def part_files(given=None):
    """{part: its SolidCraft script}: params.PARTS, with `given` ones in their place."""
    here = Path(P.__file__).parent
    return {n: Path((given or {}).get(n) or here / f) for n, f in P.PARTS.items()}


def made_from(files):
    """The part scripts and the Python files beside them that write them, so that an edited generator shows too."""
    return [x for f in files.values() for x in (f, *sorted(f.parent.glob("*.py")))]


def carriers(bodies):
    """(body, carrier) pairs from params.ATTACH, with placement prefixes."""
    pairs = []
    for name, bs in bodies.items():
        side = name[-2:] if name.endswith(("_r", "_l")) else None
        for b in bs:
            parents = P.ATTACH.get(b.split(".")[1], ())
            for parent in (parents,) if isinstance(parents, str) else parents:
                if side == "_l" and parent.endswith("_r"):
                    parent = parent[:-2] + "_l"
                here = [x for x in bs if x.split(".")[1] == parent]
                there = [x for n, xs in bodies.items() if side is None or n[-2:] == side or not n.endswith(("_r", "_l"))
                         for x in xs if x.split(".")[1] == parent]
                pairs.append((b, (here or there)[0]))
    return pairs


def declared_overlaps(interferences):
    """(undeclared, allowances) among the overlaps of the whole craft, pods level: the pairs beyond params.OVERLAP_ALLOWED, and
    each allowed pair with the most it shares."""
    twin = lambda b: b.split(".")[1][:-2] + "_r" if b.endswith("_l") else b.split(".")[1]  # noqa: E731
    found, undeclared = dict.fromkeys(P.OVERLAP_ALLOWED, 0.0), []
    for i in interferences:
        key = "+".join(sorted((twin(i["a"]), twin(i["b"]))))
        if key in found:
            found[key] = max(found[key], i["volume_mm3"])
        if i["volume_mm3"] > P.OVERLAP_ALLOWED.get(key, (0,))[0]:
            undeclared.append(i)
    said = [{"what": f"overlap of {k.replace('+', ' and ')}", "limit": f"{most} mm³", "found": f"{found[k]:.0f} mm³", "why": why}
            for k, (most, why) in P.OVERLAP_ALLOWED.items()]
    return undeclared, said + [{"what": f"{b} left out of the pod's smallest gap", "limit": "", "found": "", "why": why}
                               for b, why in P.CLEARANCE_EXEMPT.items()]


def placement(name, zrot, tilt):
    """Row-major 3x4: turn about z (left side), tilt about y, then move a pod out to its rotor centre."""
    cz, sz = math.cos(math.radians(zrot)), math.sin(math.radians(zrot))
    ct, st = math.cos(math.radians(tilt)), math.sin(math.radians(tilt))
    Rz = [[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]]
    Ry = [[ct, 0, st], [0, 1, 0], [-st, 0, ct]] if name.startswith("pod") else [[1, 0, 0], [0, 1, 0], [0, 0, 1]]
    R = [[sum(Ry[i][k] * Rz[k][j] for k in range(3)) for j in range(3)] for i in range(3)]
    y = (P.rotor_span / 2 if zrot == 0 else -P.rotor_span / 2) if name.startswith("pod") else 0
    return [R[0] + [0], R[1] + [y], R[2] + [0]]


FIGURES = ("wash_figures",)   # draws only: see report/sources.py
WASH_LOOK = {"keepout": "opacity=0.22,color=#3b8fe0", "intruder": "color=#e0302a", "excused": "color=#f0a030"}


def wash_figures(folder, t, placed, sweep, files):
    """End-on pictures of the craft with each duct's downwash keep-out drawn see-through in blue, the parts inside one in red and
    those inside but excused (params.WASH_EXEMPT) in orange: pods level ("level"), and at the tilt with the most volume inside, if any
    ("worst"; its tilt is in the picture's record)."""
    worst = max(sweep, key=lambda s: s["wash_overlap_mm3"] + s["wash_exempt_mm3"])
    for tilt in sorted({0, worst["tilt_deg"]} if worst["wash_overlap_mm3"] + worst["wash_exempt_mm3"] > 0 else {0}):
        s = next(x for x in sweep if x["tilt_deg"] == tilt)
        within = s["wash_within"]
        style = {w: WASH_LOOK["keepout"] for w in ("wash_r.wash", "wash_l.wash")}
        part = lambda i: i["b"] if i["a"].startswith("wash_") else i["a"]  # noqa: E731  (the pair comes in either order)
        for i in within:
            style[part(i)] = WASH_LOOK["excused" if wash_exempt(i) else "intruder"]
        (t / f"wash{tilt:+.0f}.json").write_text(json.dumps(placed[tilt]))
        for view in ("right", "front"):   # end-on, and along the tilt axis, where the tilt shows
            png = folder / f"layout_wash_{'level' if tilt == 0 else 'worst'}_{view}.png"
            cad.snapshot(png, t / f"wash{tilt:+.0f}.json", view, (1400, 900), style)
            evidence.write(f"{png}.json", "CAD/bicopter/airframe/check.py layout", made_from(files), view=view, tilt_deg=tilt,
                           inside_mm3=s["wash_overlap_mm3"], excused_mm3=s["wash_exempt_mm3"],
                           inside=sorted({part(i) for i in within if not wash_exempt(i)}), excused=sorted({part(i) for i in within if wash_exempt(i)}))


def cmd_layout(a):
    given = dict(s.split("=", 1) for s in a.part)
    if set(given) - set(P.PLACEMENTS):
        sys.exit(f"unknown parts {sorted(set(given) - set(P.PLACEMENTS))}")
    files = part_files(given)
    parts = {n: evidence.rel(f) for n, f in files.items()}
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        bodies = {}  # placement -> its body names
        for part, places in P.PLACEMENTS.items():
            for name, _ in places:
                cmds = renamed(files[part], name)
                bodies[name] = cad.names(cmds)
                (t / f"{name}.json").write_text(json.dumps(cmds))
                cad.solidcraft("run", t / f"{name}.json", "--save", t / f"{name}.sc", "--quiet")
        pods = [b for n in bodies if n.startswith("pod") for b in bodies[n]]
        pods_clear = [b for b in pods if b.split(".")[1] not in P.CLEARANCE_EXEMPT]
        for n, _ in P.PLACEMENTS["tilt-pod"]:
            w = f"wash{n[3:]}"
            (t / f"{w}.json").write_text(json.dumps(wash_commands(w)))
            cad.solidcraft("run", t / f"{w}.json", "--save", t / f"{w}.sc", "--quiet")
        pairs = carriers(bodies)
        rest = [b for n in bodies if not n.startswith("pod") for b in bodies[n]]
        compass = [b for bs in bodies.values() for b in bs if b.split(".")[1] == P.COMPASS]
        sources = [b for bs in bodies.values() for b in bs if b.split(".")[1] in P.MAGNETIC]
        placed = {}   # tilt -> the script of the placed parts and the keep-outs, for the keep-out figures

        def at(tilt):
            """SolidCraft's results at one tilt; the tilts are independent, so they run at once."""
            script = [{"command": "component.insert_design",
                       "params": {"path": str(t / f"{name}.sc"), "name": name, "matrix": placement(name, z, tilt)}}
                      for part, places in P.PLACEMENTS.items() for name, z in places]
            washes = [{"command": "component.insert_design",
                       "params": {"path": str(t / f"wash{n[3:]}.sc"), "name": f"wash{n[3:]}", "matrix": placement(n, z, tilt)}}
                      for n, z in P.PLACEMENTS["tilt-pod"]]
            if a.figures and tilt in (0, 45):
                (t / f"place{tilt:+.0f}.json").write_text(json.dumps(script))
                for view in (("iso", "right", "front", "top", "bottom") if tilt == 0 else ("iso", "front")):  # every face level; tilted, the side shows the tilt
                    png = Path(a.figures) / f"layout_tilt{tilt:+.0f}_{view}.png"
                    cad.snapshot(png, t / f"place{tilt:+.0f}.json", view, (1400, 900))
                    evidence.write(f"{png}.json", "CAD/bicopter/airframe/check.py layout", made_from(files), view=view, tilt_deg=tilt)
            placed[tilt] = script + washes
            script += washes + [{"command": "assembly.mass_properties", "params": {}},
                       {"command": "inspect.interference", "params": {"bodies": pods, "against": rest}},
                       {"command": "inspect.clearance", "params": {"bodies": pods_clear, "against": rest,
                                                                   "nearest": 1}},
                       {"command": "inspect.clearance", "params": {"bodies": compass, "against": sources,
                                                                   "nearest": len(sources)}},
                       {"command": "inspect.interference", "params": {"bodies": ["wash_r.wash", "wash_l.wash"],
                                                                      "against": rest}}]
            if tilt == 0:
                script += [{"command": "inspect.clearance", "params": {"bodies": [b], "against": [p], "nearest": 1}}
                           for b, p in pairs] + [{"command": "inspect.interference", "params": {"bodies": rest,
                                                                                                "against": rest}},
                    cad.overlap_query(pods + rest)]
            (t / f"layout{tilt:+.0f}.json").write_text(json.dumps(script))
            return json.loads(cad.solidcraft("run", t / f"layout{tilt:+.0f}.json", "--results", "--quiet"))

        with ThreadPoolExecutor(min(len(P.tilt_sweep), max(1, (os.cpu_count() or 4) // 4))) as pool:
            found = dict(zip(P.tilt_sweep, pool.map(at, P.tilt_sweep)))
        sweep = []
        for tilt in P.tilt_sweep:
            res = found[tilt]
            if tilt == 0:
                carried, whole, res = {frozenset(x) for x in pairs}, res[-1], res[:-1]
                if whole.get("unchecked") or res[-1].get("unchecked"):
                    sys.exit("some pairs of bodies were not checked")
                undeclared, allowed = declared_overlaps(cad.pairs(whole))
                clash = [{"a": i["a"], "b": i["b"], "volume_mm3": i["volume_mm3"]} for i in res[-1]["interferences"]
                         if i["a"] != i["b"] and frozenset((i["a"], i["b"])) not in carried]
                clash = list({frozenset((x["a"], x["b"])): x for x in clash}.values())
                res = res[:-1]
                attach = [{"body": b, "carrier": p, "gap_mm": r["nearest"][b][0]["distance_mm"]}
                          for (b, p), r in zip(pairs, res[len(res) - len(pairs):])]
                res = res[:len(res) - len(pairs)]
            mp, itf, clr, mag, wash = res[-5:]
            occ = [o for o in mp["occurrences"] if o["mass"] and not o["name"].startswith("wash")]
            m = sum(o["mass"]["mass_kg"] for o in occ) * 1000
            com = [sum(o["mass"]["mass_kg"] * o["mass"]["center_of_mass_mm"][i] for o in occ) * 1000 / m
                   for i in range(3)]
            if clr.get("unchecked_count") or mag.get("unchecked_count"):
                sys.exit(f"clearance check incomplete at {tilt}°: {clr['unchecked']}")
            near = min(({"pod_body": b, "part_body": n[0]["body"], "gap_mm": n[0]["distance_mm"]}
                        for b, n in clr["nearest"].items() if n), key=lambda g: g["gap_mm"])
            sweep.append({"tilt_deg": tilt, "mass_g": m, "com_mm": com, "com_below_axis_mm": -com[2],
                          "overlap_mm3": sum(i["volume_mm3"] for i in itf["interferences"]),
                          "overlaps": [{"pod": i["a"], "part": i["b"], "volume_mm3": i["volume_mm3"]}
                                       for i in itf["interferences"]],
                          "nearest": near,
                          "wash_overlap_mm3": sum(i["volume_mm3"] for i in wash["interferences"] if not wash_exempt(i)),
                          "wash_overlaps": [{"wash": i["a"], "part": i["b"], "volume_mm3": i["volume_mm3"]}
                                            for i in wash["interferences"] if not wash_exempt(i)],
                          "wash_exempt_mm3": sum(i["volume_mm3"] for i in wash["interferences"] if wash_exempt(i)),
                          "wash_within": [{"a": i["a"], "b": i["b"], "volume_mm3": i["volume_mm3"]} for i in wash["interferences"]],
                          "compass": {n["body"].split(".")[1]: min(x["distance_mm"] for x in mag["nearest"][compass[0]]
                                                                  if x["body"].split(".")[1] == n["body"].split(".")[1])
                                      for n in mag["nearest"][compass[0]]}})
        if a.figures:
            wash_figures(Path(a.figures), t, placed, sweep, files)
    zero = next(s for s in sweep if s["tilt_deg"] == 0)
    evidence.write(a.out, "CAD/bicopter/airframe/check.py layout (solidcraft-cli run)", made_from(files), parts=parts,
                mass_g=zero["mass_g"], com_below_axis_mm=zero["com_below_axis_mm"],
                overlap_max_mm3=max(s["overlap_mm3"] for s in sweep),
                gap_min_mm=min(s["nearest"]["gap_mm"] for s in sweep),
                wash_overlap_max_mm3=max(s["wash_overlap_mm3"] for s in sweep),
                wash_exempt_max_mm3=max(s["wash_exempt_mm3"] for s in sweep), wash_exempt=P.WASH_EXEMPT,
                attach_gap_max_mm=max(x["gap_mm"] for x in attach), attach=attach,
                clash_mm3=sum(x["volume_mm3"] for x in clash), clashes=clash,
                undeclared_overlap_mm3=cad.total(undeclared), undeclared_overlaps=undeclared, allowances=allowed,
                compass_mm={k: min(s["compass"][k] for s in sweep) for k in sweep[0]["compass"]}, sweep=sweep)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("part")
    p.add_argument("script")
    p.add_argument("--out", required=True)
    p.set_defaults(fn=cmd_part)
    p = sub.add_parser("layout")
    p.add_argument("--part", action="append", default=[], help="NAME=SCRIPT instead of params.PARTS's")
    p.add_argument("--out", required=True)
    p.add_argument("--figures", help="folder for the assembly snapshots (level: iso, right, front, top, bottom; 45° tilt: iso, front)")
    p.set_defaults(fn=cmd_layout)
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
