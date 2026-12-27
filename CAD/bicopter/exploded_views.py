"""Exploded, labelled views of the craft's subassemblies, one per part with several items, and the whole craft with one label per part.

  exploded_views.py figures PART DIR    DIR/<picture>_exploded.png for PART: battery-rail, tray, boom or airframe;
                                        for boom also frame_alone.png and frame_alone_right.png, the frame without the tilt joint

The word `figures` marks the step as drawing only, so trials, faults and ranges leave it out (report/trials.py).

Each draws a part script's own commands, so the pictures follow the design. They are kept out of the part scripts and the
layout check: results record those files as inputs, so drawing code added there would put every result made from them out of
date. Tilt-pod and tilt-joint draw theirs in their own `figures`, which they declare as drawing only (FIGURES).
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE / "airframe"), str(HERE / "battery-rail"), str(HERE / "tray"), str(HERE / "boom"),
                str(HERE / "tilt-joint")]
sys.path.append(str(HERE.parents[1] / "report"))
import cadcheck as cad  # noqa: E402
import exploded  # noqa: E402

TOOL = "CAD/bicopter/exploded_views.py"


def battery_rail(folder):
    import bay   # the floor stays; the web goes fore, the battery up out of the bay, the sensor down below the floor
    exploded.view(f"{folder}/bay_exploded.png", bay.part(), [("bay floor (printed)", ["floor"], None), ("fore web (printed)", ["web_f"], "+x"),
                  ("battery 4S 1550 mAh", ["battery"], "+z"), ("flow and range sensor", ["position_sensor"], "-z")], "iso",
                  tool=f"{TOOL} figures battery-rail", gap=25)


def tray(folder):
    import tray as T   # the enclosure stays; the computer lifts out the top, the wiring and receiver drop out the bottom
    exploded.view(f"{folder}/filled_exploded.png", T.part(), [("enclosure (printed)", ["tray"], None), ("Raspberry Pi + Navio2", ["pi_navio"], "+z"),
                  ("power module and wiring", ["power_wiring"], "-z"), ("RC receiver", ["receiver"], "-z")], "iso", tool=f"{TOOL} figures tray")


def boom(folder):
    """The frame alone, whole and end-on, then exploded: bulkhead.py's own figures add the tilt joint, a sibling part."""
    import bulkhead as B   # out along the tilt axis: each bulkhead with its hardware; the tie tube up
    cad.figure(f"{folder}/frame_alone.png", B.frame(weighed=False), hide=[], tool=f"{TOOL} figures boom")
    cad.figure(f"{folder}/frame_alone_right.png", B.frame(weighed=False), "right", hide=[], tool=f"{TOOL} figures boom")
    exploded.view(f"{folder}/frame_exploded.png", B.frame(weighed=False), [("tie tube (glass fibre)", ["boom"], "+z"), ("bulkhead, left", ["bulkhead_l", "hardware_l"], "-y"),
                  ("bulkhead, right", ["bulkhead_r", "hardware_r"], "+y"),
                  ("ESC, left", ["esc_l"], "-y"), ("ESC, right", ["esc_r"], "+y")], "iso", tool=f"{TOOL} figures boom")


# the whole craft: each placement of params.PLACEMENTS, which way it leaves, and its label (one per part; the left side unlabelled)
OUT = {"pod_r": ("+y", "tilt-pod"), "pod_l": ("-y", None), "joint_r": ("+y", "tilt-joint"), "joint_l": ("-y", None),
       "boom": (None, "boom: bulkheads and tie tube"), "tray": ("+z", "tray: enclosure, computer, receiver"),
       "battery_rail": ("-z", "battery-rail: bay, battery, sensor"), "gear": ("-z", "gear: wire feet")}


def renamed(C, script, prefix):
    """check.renamed, with named sketches and the solids that use them prefixed too: one script holds every placement."""
    out = []
    for c in C.renamed(script, prefix):
        p = dict(c["params"])
        if c["command"] == "sketch.create" and "name" in p:
            p["name"] = f"{prefix}.{p['name']}"
        if isinstance(p.get("sketch"), str):
            p["sketch"] = f"{prefix}.{p['sketch']}"
        if "sections" in p:                                     # a loft's outlines
            p["sections"] = [{**x, "sketch": f"{prefix}.{x['sketch']}"} for x in p["sections"]]
        out.append(dict(c, params=p))
    return out


def airframe(folder):
    """Every placement where the layout check puts it (pods level), then apart: inner first, so each clears those placed before."""
    import check as C
    import params as P
    files, cmds, bodies = C.part_files(), [], {}
    for part, places in P.PLACEMENTS.items():
        for name, z in places:
            c = renamed(C, files[part], name)
            bodies[name] = [x["params"]["body_name"] for x in c if "body_name" in x["params"]]
            m = C.placement(name, z, 0)
            t = [m[0][3], m[1][3], m[2][3]]
            cmds += c + ([cad.cmd("solid.move", bodies=bodies[name], axis=[0, 0, 1], angle=float(z), origin=[0, 0, 0])] if z else []) + \
                ([cad.cmd("solid.move", bodies=bodies[name], translate=t)] if any(t) else [])
    lofted = [x["sketch"] for c in cmds for x in c["params"].get("sections", [])]
    cmds += [cad.cmd("browser.visibility", visible=False, items=lofted)] if lofted else []   # or the arms' outlines stay behind
    order = ["boom", "joint_r", "joint_l", "pod_r", "pod_l", "tray", "battery_rail", "gear"]
    groups = [(OUT[n][1] or "", bodies[n], OUT[n][0]) for n in order if n in bodies]
    exploded.view(f"{folder}/airframe_exploded.png", cmds, groups, "iso", tool=f"{TOOL} figures airframe", gap=15, labels_skip={""})


DRAW = {"battery-rail": battery_rail, "tray": tray, "boom": boom, "airframe": airframe}

if __name__ == "__main__":
    if len(sys.argv) != 4 or sys.argv[1] != "figures" or sys.argv[2] not in DRAW:
        sys.exit(__doc__)
    Path(sys.argv[3]).mkdir(parents=True, exist_ok=True)
    DRAW[sys.argv[2]](sys.argv[3])
