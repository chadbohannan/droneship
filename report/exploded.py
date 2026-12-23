"""Exploded, labelled views of a subassembly, for a part's figures step.

  exploded.view(out, cmds, groups, view="iso", tool=...)

`groups` is [(label, [body, ...], direction or None)]: each group is one item of the catalogue, moved as one, labelled once.
`direction` is "+x", "-z" and so on; None moves it along the axis on which its centre is farthest from the whole's centre,
scaled by the whole's size there. Groups move in order, each until its box clears every box already placed (the groups not
yet moved and those moved before it) by `gap` mm, so groups sent the same way stack instead of meeting. Bodies in no group
stay where they are, unlabelled. Kept out of cadcheck.py, which every CAD step reads, so that changing it leaves those
steps' results current.
"""
import cadcheck as cad

AXES = {"x": 0, "y": 1, "z": 2}


def boxes(cmds):
    """{body: (min, max)} from SolidCraft's evaluation."""
    return {b["name"]: (b["bbox"]["min"], b["bbox"]["max"]) for b in cad.run(cmds, "eval")["bodies"]}


def union(bs):
    return [min(b[0][i] for b in bs) for i in range(3)], [max(b[1][i] for b in bs) for i in range(3)]


def direction(box, whole):
    """The signed axis along which `box`'s centre lies farthest from `whole`'s, relative to the whole's size on that axis."""
    c = [(box[0][i] + box[1][i]) / 2 for i in range(3)]
    w = [(whole[0][i] + whole[1][i]) / 2 for i in range(3)]
    size = [max(whole[1][i] - whole[0][i], 1e-6) for i in range(3)]
    rel = [(c[i] - w[i]) / size[i] for i in range(3)]
    i = max(range(3), key=lambda k: abs(rel[k]))
    return ("+" if rel[i] >= 0 else "-") + "xyz"[i]


def shifts(bx, groups, gap=10.0):
    """[(bodies, [dx, dy, dz])] for each group: along its direction until it clears every box placed so far by `gap`."""
    named = {b for _, bs, _ in groups for b in bs}
    whole = union([bx[b] for b in named])
    placed = {g: union([bx[b] for b in bs]) for g, (_, bs, _) in enumerate(groups)}
    out = []
    for g, (label, bs, d) in enumerate(groups):
        mine = placed[g]
        d = d or direction(mine, whole)
        sign, i = (1 if d[0] == "+" else -1), AXES[d[1]]
        others = [b for k, b in placed.items() if k != g]
        if not others:
            out.append((bs, [0.0, 0.0, 0.0]))
            continue
        if sign > 0:
            move = max(0.0, max(b[1][i] for b in others) + gap - mine[0][i])
        else:
            move = max(0.0, mine[1][i] - (min(b[0][i] for b in others) - gap))
        t = [0.0, 0.0, 0.0]
        t[i] = sign * move
        placed[g] = ([mine[0][k] + t[k] for k in range(3)], [mine[1][k] + t[k] for k in range(3)])
        out.append((bs, t))
    return out


def view(out, cmds, groups, view="iso", tool=None, gap=10.0, size=(2400, 1600), labels_skip=()):
    """Draw `cmds` exploded by `groups` to the PNG `out`, each group labelled once (on its first body) by a leader line; a group
    whose label is in `labels_skip` (a mirrored twin beside its labelled side) moves but is not labelled."""
    moved = list(cmds)
    bx = boxes(cmds)
    for bs, t in shifts(bx, groups, gap):
        if any(t):
            moved.append(cad.cmd("solid.move", bodies=bs, translate=t))
    labels = {b: None for b in bx}
    labels.update({bs[0]: label for label, bs, _ in groups if label not in labels_skip})
    cad.labelled(out, moved, view, labels, size=size, tool=tool)
