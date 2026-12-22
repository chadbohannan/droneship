"""Checks of a part modelled as SolidCraft commands: fit, assembly access, motion and figures that can be traced.

A part's script builds lists of commands (cmd, box, rod, pin, prism) and describes its own checks with these functions:

  volumes(cmds)                        {body: mm3}; fails when the part is not the bodies expected
  overlaps(cmds, bodies, against)      pairs of bodies that share volume
  gaps(cmds, bodies, against)          nearest distance from each body
  access(cmds, steps)                  every assembly step's swept path or tool against what is already in place
  counts(parts, steps)                 how many things the part is made of and how many steps assemble it
  Moving(...)                          a set of bodies moved against another, with the CAD of each built once
  first_contact(overlap, lo, hi)       where a motion first meets something, by bisection
  figure(out, cmds, ...)               an image, cut open if wanted, with a record of the design it shows

Units: mm. To show that a check can fail, give the iteration's plan a fault (trials.py).
"""
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import jobs  # noqa: E402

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
    r = jobs.run([CLI, *args], kind="cad")   # through the machine's scheduler (scheduler.py)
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


def counts(parts, steps):
    """{"part_count", "step_count"}: how many separate things a part is made of and how many steps put it together, measures of
    how simple it is. `parts` names the part's own bodies, one per thing handled (not neighbours, stand-ins or a body split to
    weigh it); `steps` is access()'s result."""
    return {"part_count": len(set(parts)), "step_count": len(steps)}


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

FIGURES = ("crop", "snapshot", "exploded", "_id_colours", "anchors", "labelled", "cut_open", "figure")  # draw only: see sources.figures


def crop(png, pad=20):
    """Trim a transparent image to its contents."""
    import matplotlib.image as mpimg
    import numpy as np
    img = mpimg.imread(png)
    ys, xs = np.nonzero(img[..., 3] > 0.02)
    mpimg.imsave(png, img[max(ys.min() - pad, 0):ys.max() + pad, max(xs.min() - pad, 0):xs.max() + pad])


def snapshot(out, script, view="iso", size=(1800, 1200), bodies=None):
    """Draw the script to the PNG `out`. `bodies` maps body names to how each is drawn, as snapshot's --body takes it
    ("opacity=0.3,color=#rrggbb")."""
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    style = [a for b, how in (bodies or {}).items() for a in ("--body", f"{b}:{how}")]
    solidcraft("snapshot", script, "--out", out, "--width", size[0], "--height", size[1], "--view", view, "--transparent", "--no-grid", "--no-axes", *style)
    crop(out)


def exploded(cmds, shifts, axis=1):
    """The commands with each body named in `shifts` moved that far (mm) along `axis` (0 x, 1 y, 2 z): an exploded view."""
    out = list(cmds)
    for b, d in shifts.items():
        t = [0.0, 0.0, 0.0]
        t[axis] = d
        out.append(cmd("solid.move", bodies=[b], translate=t))
    return out


def _id_colours(n):
    """`n` colours of distinct hue at full saturation, as #rrggbb and as chromaticity (r, g, b over their sum)."""
    import colorsys
    out = []
    for i in range(n):
        r, g, b = colorsys.hsv_to_rgb(i / n, 1.0, 1.0)
        out.append(("#%02x%02x%02x" % (round(r * 255), round(g * 255), round(b * 255)), (r, g, b)))
    return out


def anchors(script, bodies, view, size):
    """{body: (x, y) pixel} where a leader line should end: the visible point of each body deepest inside its outline, from a
    render with every body in its own colour (shading keeps the hue). A body hidden in this view is left out."""
    import matplotlib.image as mpimg
    import numpy as np
    from scipy import ndimage
    cols = _id_colours(len(bodies))
    with tempfile.TemporaryDirectory() as t:
        png = Path(t) / "id.png"
        args = ["snapshot", script, "--out", png, "--width", size[0], "--height", size[1], "--view", view, "--no-grid", "--no-axes",
                "--transparent"]
        for b, (hexc, _) in zip(bodies, cols):
            args += ["--body", f"{b}:color={hexc}"]
        solidcraft(*args)
        img = mpimg.imread(png)
    rgb, alpha = img[..., :3].astype(float), img[..., 3]
    chroma = rgb / np.maximum(rgb.sum(axis=2, keepdims=True), 1e-6)
    ref = np.array([np.array(c) / sum(c) for _, c in cols])
    dist = np.linalg.norm(chroma[:, :, None, :] - ref[None, None], axis=3)
    owner = np.where((alpha > 0.9) & (dist.min(axis=2) < 0.12) & (rgb.max(axis=2) > 0.25), dist.argmin(axis=2), -1)
    out = {}
    for i, b in enumerate(bodies):
        mask = owner == i
        if mask.sum() < 30:
            continue
        depth = ndimage.distance_transform_edt(mask)
        y, x = np.unravel_index(depth.argmax(), depth.shape)
        out[b] = (float(x), float(y))
    return out


def labelled(out, cmds, view="right", labels=None, size=(2400, 1200), tool=None, inputs=(), pad=20):
    """Draw the commands to the PNG `out` with each body named in the margins above and below, joined to it by a leader line
    ending in a dot on the body. `labels` maps body names to the text shown (default: the name with underscores as spaces);
    a body mapped to None is left unlabelled. Labels alternate above and below in the order of their parts across the
    picture, so that the lines do not cross."""
    import evidence
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.image as mpimg
    import matplotlib.pyplot as plt
    import numpy as np
    labels = labels or {}
    bodies = [b for b in names(cmds) if labels.get(b, b) is not None]
    with tempfile.TemporaryDirectory() as t:
        script, png = Path(t) / "in.json", Path(t) / "shot.png"
        script.write_text(json.dumps(cmds))
        solidcraft("snapshot", script, "--out", png, "--width", size[0], "--height", size[1], "--view", view, "--transparent",
                   "--no-grid", "--no-axes")
        img = mpimg.imread(png)
        at = anchors(script, bodies, view, size)
    ys, xs = np.nonzero(img[..., 3] > 0.02)
    y0, y1, x0, x1 = max(ys.min() - pad, 0), ys.max() + pad, max(xs.min() - pad, 0), xs.max() + pad
    img = img[y0:y1, x0:x1]
    h, w = img.shape[:2]
    groups = {}   # one label per text, with a line to every body that bears it
    for bd, (x, y) in at.items():
        groups.setdefault(labels.get(bd) or bd.replace("_", " "), []).append((x - x0, y - y0))
    order = sorted(groups, key=lambda k: sum(p[0] for p in groups[k]) / len(groups[k]))
    margin = max(90, h // 4)
    fig = plt.figure(figsize=(w / 100, (h + 2 * margin) / 100), dpi=100)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, w)
    ax.set_ylim(h + margin, -margin)
    ax.axis("off")
    ax.imshow(img, extent=(0, w, h, 0))
    rend = fig.canvas.get_renderer()

    def width(t):   # px; the axes map one unit to one pixel
        m = ax.text(0, 0, t, fontsize=15)
        out = m.get_window_extent(rend).width
        m.remove()
        return out
    for side, row in (("up", order[0::2]), ("down", order[1::2])):
        # each label over the mean of its parts, then pushed right until it clears the one before, and back left if it ran off
        want = [sum(p[0] for p in groups[k]) / len(groups[k]) for k in row]
        half = [width(k) / 2 + 14 for k in row]
        xs_ = []
        for i, x in enumerate(want):
            x = max(x, half[i])
            if xs_:
                x = max(x, xs_[-1] + half[i - 1] + half[i])
            xs_.append(x)
        for i in range(len(xs_) - 1, -1, -1):
            hi = w - half[i] if i == len(xs_) - 1 else xs_[i + 1] - half[i + 1] - half[i]
            xs_[i] = min(xs_[i], hi)
        ly = -margin * 0.45 if side == "up" else h + margin * 0.45
        for k, lx in zip(row, xs_):
            for x, y in groups[k]:
                ax.plot([x, lx], [y, ly + (12 if side == "up" else -12)], color="#666666", lw=1.2)
                ax.plot([x], [y], "o", color="#222222", ms=5)
            ax.text(lx, ly, k, ha="center", va="bottom" if side == "up" else "top", fontsize=15, color="#1b1f24")
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, transparent=True)
    plt.close(fig)
    evidence.write(f"{out}.json", tool or "cadcheck.labelled", inputs, view=view, labels=sorted(at))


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
