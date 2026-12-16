"""Checks of a part modelled as SolidCraft commands: fit, assembly access, motion and figures that can be traced.

A part's script builds lists of commands (cmd, box, rod, pin, prism) and describes its own checks with these functions:

  volumes(cmds)                        {body: mm3}; fails when the part is not the bodies expected
  overlaps(cmds, bodies, against)      pairs of bodies that share volume
  gaps(cmds, bodies, against)          nearest distance from each body
  access(cmds, steps)                  every assembly step's swept path or tool against what is already in place
  Moving(...)                          a set of bodies moved against another, with the CAD of each built once
  first_contact(overlap, lo, hi)       where a motion first meets something, by bisection
  figure(out, cmds, ...)               an image, cut open if wanted, with a record of the design it shows

Units: mm. To show that a check can fail, give the iteration's plan a fault (trials.py).
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

CLI = os.environ.get("SOLIDCRAFT_CLI") or shutil.which("solidcraft-cli")


# ---------------------------------------------------------------- commands

def cmd(name, /, **p):
    return {"command": name, "params": p}


def box(x, y, z, **k):
    return cmd("solid.box", center=[sum(x) / 2, sum(y) / 2, sum(z) / 2], length=x[1] - x[0], width=y[1] - y[0], height=z[1] - z[0], **k)


def rod(r, y, x=0.0, z=0.0, **k):
    """Cylinder along y, from y[0] to y[1]."""
    return cmd("solid.cylinder", base=[x, y[0], z], axis="Y", radius=r, height=y[1] - y[0], **k)


def pin(r, x, y, z, **k):
    """Cylinder along z, from z[0] to z[1]."""
    return cmd("solid.cylinder", base=[x, y, z[0]], axis="Z", radius=r, height=z[1] - z[0], **k)


def prism(points, origin, x_dir, y_dir, distance, **k):
    return [cmd("sketch.create", plane={"origin": origin, "x_dir": x_dir, "y_dir": y_dir}),
            cmd("sketch.line", points=points, closed=True), cmd("sketch.finish"), cmd("solid.extrude", distance=distance, **k)]


def names(cmds):
    """The bodies that the commands leave, in order."""
    made = [c["params"]["body_name"] for c in cmds if "body_name" in c["params"]]
    used = {x for c in cmds if c["command"] == "solid.combine" for x in c["params"]["tools"]}
    return [b for b in made if b not in used]


# ---------------------------------------------------------------- SolidCraft

def solidcraft(*args):
    if not CLI:
        sys.exit("SolidCraft CLI not found: set SOLIDCRAFT_CLI or put solidcraft-cli on PATH")
    r = subprocess.run([CLI, *map(str, args)], capture_output=True, text=True)
    if r.returncode:
        sys.exit(f"solidcraft-cli {args[0]} failed:\n{r.stdout[-3000:]}{r.stderr[-3000:]}")
    return r.stdout


def run(cmds, *args):
    """Run the commands and return the result of each; or with `args`, another subcommand's JSON, e.g. "eval"."""
    with tempfile.TemporaryDirectory() as t:
        f = Path(t) / "in.json"
        f.write_text(json.dumps(cmds))
        verb, *rest = args or ("run", "--results", "--quiet")
        out = solidcraft(verb, f, *rest)
    return json.loads(out) if out.strip() else None


def _complete(r):
    if r.get("unchecked") or r.get("unchecked_count"):
        sys.exit("SolidCraft left some pairs unchecked")
    return r


def ask(cmds, queries):
    """The results of `queries` (inspect commands) after `cmds`; stops when a pair could not be checked."""
    return [_complete(r) for r in run([*cmds, *queries])[-len(queries):]] if queries else []


def volumes(cmds, expect=None):
    """{body: volume}. With `expect`, stops unless those are exactly the bodies: a part in two pieces, or one lost."""
    v = {b["name"]: b["volume_mm3"] for b in run(cmds, "eval")["bodies"]}
    if expect is not None and set(v) != set(expect):
        sys.exit(f"the bodies are {sorted(v)}, not {sorted(expect)}: something is in pieces or missing")
    return v


# ---------------------------------------------------------------- checks

def pairs(result):
    return [{"a": i["a"], "b": i["b"], "volume_mm3": i["volume_mm3"]} for i in result["interferences"]]


def total(overlapping):
    return sum(i["volume_mm3"] for i in overlapping)


def overlap_query(bodies, against=None):
    return cmd("inspect.interference", bodies=list(bodies), **({"against": list(against)} if against is not None else {}))


def gap_query(bodies, against, nearest=1):
    return cmd("inspect.clearance", bodies=list(bodies), against=list(against), nearest=nearest)


def overlaps(cmds, bodies, against=None):
    """[{"a", "b", "volume_mm3"}] of the pairs that share volume; without `against`, among `bodies`."""
    return pairs(ask(cmds, [overlap_query(bodies, against)])[0])


def gaps(cmds, bodies, against):
    """{body: distance to the nearest of `against`}."""
    return {b: n[0]["distance_mm"] for b, n in ask(cmds, [gap_query(bodies, against)])[0]["nearest"].items()}


def access(cmds, steps):
    """Test each assembly step (text, solids that the moving part or the tool sweeps, bodies already in place) against
    the finished assembly `cmds`. Returns [{"step", "overlap_mm3", "hits"}]."""
    tools, queries = [], []
    for i, (_, solids, present) in enumerate(steps):
        ids = [f"sweep_{i}_{k}" for k in range(len(solids))]
        tools += [dict(c, params=dict(c["params"], body_name=b)) for c, b in zip(solids, ids)]
        queries.append(overlap_query(ids, present))
    out = []
    for (text, _, _), r in zip(steps, ask([*cmds, *tools], queries)):
        out.append({"step": text, "overlap_mm3": total(pairs(r)),
                    "hits": sorted({x for i in pairs(r) for x in (i["a"], i["b"]) if not x.startswith("sweep_")})})
    return out


def blocked(steps, allow_mm3=1.0):
    """How many of access()'s steps touch more than `allow_mm3`, which is numerical noise."""
    return sum(s["overlap_mm3"] > allow_mm3 for s in steps)


class Moving:
    """Overlaps of moving bodies with fixed ones at any placement. `matrix(x)` gives the 3x4 placement for position x.

        with Moving(joint_cmds, lambda deg: tilt(deg)) as m:
            m.overlaps("pod", pod_cmds, 30.0, against=["joint_block"])
    """

    def __init__(self, fixed, matrix):
        self.fixed, self.matrix = fixed, matrix

    def __enter__(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.saved = {}
        return self

    def __exit__(self, *e):
        self.tmp.cleanup()

    def _insert(self, name, cmds, m):
        if name not in self.saved:
            src, self.saved[name] = Path(self.tmp.name) / f"{name}.json", Path(self.tmp.name) / f"{name}.sc"
            src.write_text(json.dumps(cmds))
            solidcraft("run", src, "--save", self.saved[name], "--quiet")
        return cmd("component.insert_design", path=str(self.saved[name]), name=name, matrix=m)

    def overlaps(self, name, cmds, x, against, nudge=1e-3):
        """`name` identifies the moving commands: the same name always means the same bodies. SolidCraft can fail to
        intersect bodies whose faces just coincide; the position is then moved by `nudge`, to either side, and tried again."""
        still = [[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 0]]
        for at in (x, x + nudge, x - nudge):
            placed = [self._insert(name, cmds, self.matrix(at)), self._insert("_fixed", self.fixed, still)]
            r = run([*placed, overlap_query(names(cmds), against)])[-1]
            if not r.get("unchecked"):
                break
        return pairs(_complete(r))


def first_contact(overlap, lo, hi, tolerance=0.05, touch_mm3=0.01):
    """Position between lo and hi at which overlap(x), in mm3, first exceeds `touch_mm3`. Gives lo when they touch there
    already and hi when they do not touch by then, so that a bad design fails its limit and does not stop the check:
    choose lo and hi outside what the limit allows."""
    if overlap(lo) > touch_mm3:
        return lo
    if overlap(hi) <= touch_mm3:
        return hi
    while abs(hi - lo) > tolerance:
        mid = (lo + hi) / 2
        lo, hi = (lo, mid) if overlap(mid) > touch_mm3 else (mid, hi)
    return (lo + hi) / 2


def report(values, steps=(), hide=()):
    """Print a check's values and its assembly steps."""
    print({k: round(x, 3) if isinstance(x, float) else x for k, x in values.items() if k not in ("steps", *hide)})
    for s in steps:
        print(f"  {'BLOCKED' if blocked([s]) else 'ok':8}{s['overlap_mm3']:8.2f}  {s['step']}  {', '.join(s['hits'])}")


# ---------------------------------------------------------------- figures

def crop(png, pad=20):
    """Trim a transparent image to its contents."""
    import matplotlib.image as mpimg
    import numpy as np
    img = mpimg.imread(png)
    ys, xs = np.nonzero(img[..., 3] > 0.02)
    mpimg.imsave(png, img[max(ys.min() - pad, 0):ys.max() + pad, max(xs.min() - pad, 0):xs.max() + pad])


def snapshot(out, script, view="iso", size=(1800, 1200)):
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    solidcraft("snapshot", script, "--out", out, "--width", size[0], "--height", size[1], "--view", view, "--transparent", "--no-grid", "--no-axes")
    crop(out)


def cut_open(cmds, keep, hide=()):
    """The commands with every body cut to the region `keep`, ((x0, x1), (y0, y1), (z0, z1)); `hide` is left whole."""
    out = list(cmds)
    for i, b in enumerate(n for n in names(cmds) if n not in hide):
        big, (x, y, z) = 1000.0, keep  # cut away what is outside, one side at a time
        for axis, (lo, hi) in enumerate((x, y, z)):
            for a, b_ in ((-big, lo), (hi, big)):
                if abs(a - b_) > 1e-9 and abs(lo if b_ == lo else hi) < big:
                    r = [(-big, big)] * 3
                    r[axis] = (a, b_)
                    out.append(box(*r, operation="cut", targets=[b]))
    return out


def figure(out, cmds, view="iso", keep=None, hide=(), size=(1800, 1200), tool=None, inputs=()):
    """Draw the commands to the PNG `out`, with `out`.json naming the files they came from, so that the report can tell
    when the design has changed since."""
    import evidence
    with tempfile.TemporaryDirectory() as t:
        f = Path(t) / "in.json"
        f.write_text(json.dumps(cut_open(cmds, keep, hide) if keep else cmds))
        snapshot(out, f, view, size)
    evidence.write(f"{out}.json", tool or "cadcheck.figure", inputs, view=view, keep=keep)
