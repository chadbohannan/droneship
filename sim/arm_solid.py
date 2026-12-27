#!/usr/bin/env python3
"""The tilt pod with the streamlined arm, drawn and checked beside the pod as built. SOLID below says which; as it stands it is the pod
as built. It changes no part file: it takes the duct, seat, shaft and stop from CAD/bicopter/tilt-pod/pod.py and draws its own arm.

    ./tool try ITER solid-arm --set sim/arm_solid.py:SOLID.arm="'slim'" --only "arm_solid.py {iter}" --note "WHAT IT ASKS"

    ./arm_solid.py DIR [--draw]      # DIR/solid.json: mass, fit, reach of the screws, the sweep in the whole craft, strength and vibration;
                                     # pictures in DIR/fig. --draw: only the shapes, fit and pictures

Frame: pod.py's. The tilt axis is y, z up (the jet blows down), the wall at y = -51.5. The ESC is left off the slim pod: it goes on the
bulkhead (owner, 2026-12-23), which is not drawn here.
"""
import json
import math
import os
import re
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

SIM = Path(__file__).resolve().parent
CAD = SIM.parent / "CAD/bicopter"
sys.path[:0] = [str(SIM), str(CAD), str(CAD / "tilt-pod"), str(SIM.parent / "report")]
import strength  # noqa: E402  (the pod's; first, as pod.py puts the tilt joint's folder, with a strength.py of its own, ahead)
import cadcheck as cad  # noqa: E402
import evidence  # noqa: E402
import fea  # noqa: E402
import fem  # noqa: E402
import jobs  # noqa: E402
import params as P  # noqa: E402
import pod  # noqa: E402
import section  # noqa: E402
from cadcheck import box, cmd, pin, prism  # noqa: E402

if Path(strength.__file__).parent.name != "tilt-pod":
    raise ImportError(f"the pod's strength.py is wanted, not {strength.__file__}")

SOLID = {
    "arm": "beam",          # beam: the pod as built; slim: the streamlined arm
    "width": 6.5, "depth": 32.0, "tail": 0.67,
    "root": -54.0,          # the arm's end outside the duct's wall, y
    "rise": 4.0,            # the nose is this much higher beside the motor, level with the seat's top
    "rise_y": -25.0,        # where the raised nose begins
    "cone_y": -43.0,        # where the shaft's taper has gone into the arm
    "bore_r": 1.4,          # 18 AWG, 2.3 mm over the insulation (assumed), and 0.25 mm all round
    "bore_z": (-11.5, -15.5, -19.5),    # each bore's height at the wall: below the stop's tab, which hangs to z = -9
    "exit_y": (-22.2, -17.35, -12.5),   # where each comes up beside the motor
    "riser_deg": 60.0,
    "light": 0,             # 1: cut away under the motor, where the arm meets no fast air, and hollow in the tail behind the bores
    "skin": 0.9,            # light: the wall round the hollow, mm
}
A = SOLID


def half(z):
    """The section's half width at the height z, nose at 0."""
    p = profile()
    side = p[p[:, 0] >= 0]
    order = np.argsort(side[:, 1])
    return np.interp(z, side[order, 1], side[order, 0])


def profile():
    """The section as (x, z), nose up at z = 0."""
    p = section.outline(A["width"], A["depth"], 0, A["tail"], 1.2, 0.0)
    return np.stack([p[:, 1], -(p[:, 0] + A["depth"] / 2)], 1)


def tube(r, a, b, **k):
    """A bore of radius r from a to b in the plane x = 0, both (y, z)."""
    d = np.array([0, b[0] - a[0], b[1] - a[1]], float)
    n = d / np.linalg.norm(d)
    side = np.cross(n, [1, 0, 0])          # x_dir cross y_dir is the way it is extruded
    at = [[r * math.cos(t), r * math.sin(t)] for t in np.linspace(0, 2 * math.pi, 24, endpoint=False)]
    return prism(at, [0, *map(float, a)], [1, 0, 0], side.tolist(), float(np.linalg.norm(d)), **k)


def bores(grow=0.0):
    """Each bore as its points (y, z): outside the wall, the bend, above the seat."""
    s, out = math.tan(math.radians(A["riser_deg"])), []
    for z, y in zip(A["bore_z"], A["exit_y"]):
        out.append([(A["root"] - 1, z), (y - (pod.TOP - z) / s, z), (y + 1 / s, pod.TOP + 1)])
    return out


def wire_cuts(r, **k):
    c = []
    for a, b, e in bores():
        c += tube(r, a, b, **k) + tube(r, b, e, **k) + [cmd("solid.sphere", center=[0, *b], radius=r, **k)]
    return c


def slim(name="beam", plain=False):
    """The streamlined arm, its raised nose, the shaft's taper into it, the motor's seat and the spokes. plain: its outside only, for the air."""
    D, join, p = pod.D, dict(operation="join", targets=[name]), profile()
    along = lambda y0, y1, up, **k: prism([[-x, z + up] for x, z in p], [0, y0, 0], [-1, 0, 0], [0, 0, 1], y1 - y0, **k)   # noqa: E731
    c = along(A["root"], 11.0, 0.0, body_name=name) + along(A["rise_y"], 11.0, A["rise"], **join)
    cone = cmd("solid.cone", base=[0, -55.0, 0], axis="Y", radius=P.JOINT["shaft_r"], top_radius=1.5, height=A["cone_y"] + 55.0, **join)
    c += [cone, pin(D["hub_r"], 0, 0, (pod.BOTTOM, pod.TOP), **join)]
    y1, w, (gx, gy) = D["hump_y"][1], A["width"] / 2, D["gusset"]
    c += prism([[-w, y1 - gy], [w, y1 - gy], [w + gx, y1 + 4], [-w - gx, y1 + 4]], [0, 0, pod.BOTTOM], [1, 0, 0], [0, 1, 0], pod.TOP - pod.BOTTOM, **join)
    s, z, reach = D["spoke_w"] / 2, D["spoke_z"], 53.9
    c += [box((-s, s), (D["hub_r"] - 1, reach), z, **join), box((D["hub_r"] - 1, reach), (-s, s), z, **join), box((-reach, 1 - D["hub_r"]), (-s, s), z, **join)]
    cut = dict(operation="cut", targets=[name])
    under = [[-18, -40], [0, -8], [11, -5]] if A["light"] else [[-6, -40], [12, -8]]     # under the hub, out of the way
    c += prism(under + [[30, under[-1][1]], [30, -40]], [-20, 0, 0], [0, 1, 0], [0, 0, 1], 40, **cut)
    if A["light"] and not plain:
        zs = np.linspace(min(A["bore_z"]) - A["bore_r"] - 1.0, -(A["depth"] - 3.5), 8)
        x = half(zs) - A["skin"]
        ring = [[a, b] for a, b in zip(-x, zs)] + [[a, b] for a, b in zip(x[::-1], zs[::-1])]
        c += prism(ring, [0, A["root"] - 1, 0], [-1, 0, 0], [0, 0, 1], -17.0 - A["root"] + 1, **cut)   # open at the wall's end
    return c + [pin(D["bolt_head_r"] + 0.15, x, y, (-60, pod.BOTTOM), **cut) for x, y in pod.BOLTS] + ([] if plain else wire_cuts(A["bore_r"], **cut))


def printed(name="pod"):
    if A["arm"] == "beam":
        return pod.printed(name)
    return pod.duct(name) + slim() + pod.boss() + [cmd("solid.combine", target=name, tools=["beam", "boss"], operation="join")] + pod.holes(name)


def bought():
    keep = pod.bought()
    return keep if A["arm"] == "beam" else [c for c in keep if c["params"].get("body_name") != "esc"]


def wires():
    """The three wires in their bores, for the pictures and the fit."""
    c = []
    for i, (a, b, e) in enumerate(bores()):
        n, join = f"wire_{i}", dict(operation="join", targets=[f"wire_{i}"])
        c += tube(1.15, (a[0] - 5, a[1]), b, body_name=n) + tube(1.15, b, e, **join) + [cmd("solid.sphere", center=[0, *b], radius=1.15, **join)]
    return c


def assembly(m_steel):
    """pod.py's assembly with this arm, for the whole craft's check."""
    if A["arm"] == "beam":
        return pod.assembly()
    c = pod.duct() + slim() + pod.boss() + pod.holes("beam", "boss", "shroud")
    c += [cmd("solid.cylinder", base=[0, 0, pod.TOP], axis="Z", radius=P.motor_d / 2, height=23, body_name="motor_prop")]
    v = cad.volumes(c)
    m = {n: v[n] * pod.PRINT / 1000 for n in ("shroud", "boss", "beam")} | {"motor_prop": P.STANDINS["tilt-pod"]["motor_prop"][0]}
    m["beam"] += m_steel
    for b, g in m.items():
        c += [cmd("material.create", name=f"mat_{b}", density_g_cm3=g / v[b] * 1000), cmd("material.assign", bodies=b, material=f"mat_{b}")]
    return c


def vibration(size, grip):
    """The first natural frequencies, Hz, and which way the motor goes in each: the print held at its bearings, the motor and propeller a
    stiff lump of their own mass on the seat. Damping, the joint's give and the servo's are left out, so the real ones are lower."""
    top, r = pod.TOP + 23, P.motor_d / 2
    grams = P.STANDINS["tilt-pod"]["motor_prop"][0]
    cmds = printed() + [pin(10.5, 0, 0, (pod.TOP - 0.2, top), operation="join", targets=["pod"])]
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        nodes, elems = fea.mesh(cmds, size, t)
        held = np.unique(np.concatenate([fem.select(nodes, s) for s in grip]))
        mid = nodes[elems[:, :4]].mean(1)
        lump = np.nonzero((np.hypot(mid[:, 0], mid[:, 1]) < r) & (mid[:, 2] > pod.TOP))[0]
        vol = np.abs(np.einsum("ij,ij->i", nodes[elems[:, 1]] - nodes[elems[:, 0]],
                               np.cross(nodes[elems[:, 2]] - nodes[elems[:, 0]], nodes[elems[:, 3]] - nodes[elems[:, 0]]))) / 6
        fem.write_inp(t / "model.inp", nodes, elems, held, np.array([0]), np.zeros((1, 3)), P.PRINT, "C3D10")
        deck = (t / "model.inp").read_text()
        ids = lambda name, k: f"*ELSET, ELSET={name}\n" + "".join(f"{i + 1},\n" for i in k)  # noqa: E731
        both = (f"*DENSITY\n{pod.PRINT * 1e-9:.6e}\n*MATERIAL, NAME=N\n*ELASTIC\n70000,0.3\n*DENSITY\n{grams * 1e-6 / vol[lump].sum():.6e}\n"
                + ids("LUMP", lump) + ids("MAIN", np.setdiff1d(np.arange(len(elems)), lump))
                + "*SOLID SECTION, ELSET=MAIN, MATERIAL=M\n*SOLID SECTION, ELSET=LUMP, MATERIAL=N\n")
        head = deck.replace("*SOLID SECTION, ELSET=EALL, MATERIAL=M\n", both)
        if head == deck:
            raise RuntimeError("fem.write_inp's deck has changed: no solid section to replace")
        (t / "model.inp").write_text(head[:head.index("*STEP")] + "*STEP\n*FREQUENCY\n6\n*NODE FILE\nU\n*END STEP\n")
        run = jobs.run(["ccx", "-i", "model"], cwd=t, kind="solve", mem_gb=fem.SOLVE_GB, env={**os.environ, "OMP_NUM_THREADS": "1"})
        dat = (t / "model.dat").read_text() if (t / "model.dat").exists() else ""
        hz = [float(m.group(1)) for m in re.finditer(r"^\s+\d+\s+[\d.E+-]+\s+[\d.E+-]+\s+([\d.E+-]+)\s+[\d.E+-]+\s*$", dat, re.M)][:6]
        if len(hz) < 6:
            raise RuntimeError(f"ccx gave no frequencies:\n{run.stdout[-1500:]}")
        seat = set((fem.select(nodes, {"cylinder": [0, 0, 10.4], "z": (pod.TOP, top)}) + 1).tolist())
        ways, block, got = [], False, []
        for line in open(t / "model.frd"):
            if line.startswith(" -4  DISP"):
                block, got = True, []
            elif block and line.startswith(" -3"):
                ways.append(np.abs(np.array(got)).mean(0)), (block := False)
            elif block and line.startswith(" -1") and int(line[3:13]) in seat:
                got.append([float(line[13 + 12 * i:25 + 12 * i]) for i in range(3)])
        names = ["fore-aft", "along the arm", "up-down"]
        return [{"Hz": f, "motor_moves": names[int(np.argmax(w))]} for f, w in zip(hz, ways)]


def check(out, draw):
    every, extra = printed() + bought(), wires() if A["arm"] == "slim" else []
    things = cad.names(bought()) + cad.names(extra)
    v = cad.volumes(every + extra)
    steel = pod.masses()[1]
    fit = cad.overlaps(every + extra, ["pod"], things)
    steps = [s for s in pod.steps() if A["arm"] == "beam" or "ESC" not in s[0]]
    st = cad.access(every, steps)
    d = {"solid": SOLID, "printed_g": v["pod"] * pod.PRINT / 1000, "spin_gap_min_mm": min(cad.gaps(every, ["prop", "bell"], ["pod"]).values()),
         "fit_overlap_mm3": cad.total(fit), "fit_overlaps": [[i["a"], i["b"], i["volume_mm3"]] for i in fit], "blocked_steps": cad.blocked(st), "steps": st}
    # the arm fills its place from the wall to the seat: a slab through its middle is all print but for the bores
    slab = box((-1, 1), (-50, -12), (0.5, 3.5) if A["arm"] == "beam" else (-8, -4), body_name="slab")
    d["arm_filled"] = cad.total(cad.overlaps(printed() + [slab], ["pod"], ["slab"])) / cad.volumes([slab])["slab"]
    if d["arm_filled"] < 0.7:
        raise RuntimeError(f"the arm does not reach from the wall to the seat: {d['arm_filled']:.2f} of its middle is there")
    if A["arm"] == "slim":
        zs = [(z, float(half(np.array([z - A["bore_r"], z, z + A["bore_r"]])).min())) for z in A["bore_z"]]
        d["bore_side_wall_min_mm"] = min(float(half(np.array(z)) - A["bore_r"]) for z, _ in zs)
        d["below_duct_mm"] = A["depth"] - 3.0
    figs = out / "fig"
    figs.mkdir(parents=True, exist_ok=True)
    tool, seen = "sim/arm_solid.py", printed() + [c for c in bought() if c["params"].get("body_name") != "prop"] + extra
    for name, cmds, view, keep in (("pod", seen, "iso", None), ("print_below", printed(), "bottom", None), ("print_side", printed(), "right", None),
                                   ("cut_along_the_arm", seen, "right", ((-1000, 0), (-1000, 1000), (-1000, 1000)))):
        cad.figure(str(figs / f"{name}.png"), cmds, view, keep=keep, tool=tool)
    if not draw:
        part = out / "pod_part.json"
        part.write_text(json.dumps(assembly(steel)))
        grip = [{"axis": "y", "cylinder": [0, 0, P.JOINT["shaft_r"] + 0.05], "r_min": P.JOINT["shaft_r"] - 0.3, "along": [a - pod.HALF, b - pod.HALF]} for a, b in (pod.K.IN, pod.K.OUT)]
        with ThreadPoolExecutor(3) as ex:
            craft = ex.submit(subprocess.run, [sys.executable, str(CAD / "airframe/check.py"), "layout", "--part", f"tilt-pod={part}", "--out", str(out / "craft.json"),
                                               "--figures", str(figs / "craft")], capture_output=True, text=True)
            force = ex.submit(fea.solve, printed(), strength.cases(), 1.2, grip)
            shake = ex.submit(vibration, 1.6, grip)
            runs = {n: {**fea.stress(r, "z"), "gap_lost_mm": strength.gap_lost(r)[0]} for n, r in force.result().items()}
            worst = max(runs, key=lambda n: runs[n]["stress_MPa"])
            fem.figure(force.result()[worst], "stress", str(figs / "stress.png"), f"{A['arm']} arm, {worst}", "bottom", cap_MPa=5)
            evidence.write(figs / "stress.png.json", tool)
            d |= {"stress_max_MPa": runs[worst]["stress_MPa"], "layer_pull_max_MPa": max(r["layer_pull_MPa"] for r in runs.values()),
                  "gap_lost_mm": max(r["gap_lost_mm"] for r in runs.values()), "runs": runs, "modes": shake.result()}
            d["first_Hz"] = d["modes"][0]["Hz"]
            if craft.result().returncode:
                raise RuntimeError(craft.result().stderr[-1500:])
        c = json.loads((out / "craft.json").read_text())
        d |= {"craft_overlap_mm3": c["overlap_max_mm3"], "craft_gap_min_mm": c["gap_min_mm"], "undeclared_overlap_mm3": c["undeclared_overlap_mm3"],
              "craft_g": c["mass_g"] + (0 if A["arm"] == "beam" else 2 * P.STANDINS["tilt-pod"]["esc"][0]),
              "craft_overlaps": [[s["tilt_deg"], s["overlaps"], s["nearest"]] for s in c["sweep"]]}
    d["fit_overlap_mm3"] = round(d["fit_overlap_mm3"], 3)
    evidence.write(out / "solid.json", tool, **d)
    cad.report(d, st, hide=["runs", "craft_overlaps", "steps", "solid"])


if __name__ == "__main__":
    check(Path(sys.argv[1]), "--draw" in sys.argv)
