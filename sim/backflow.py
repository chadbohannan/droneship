#!/usr/bin/env python3
"""How much of each side of the slim arm has air running backwards along it, behind the moving blades: the sign of the flow in the cells on
the wall, at the last instant of each finished blades.py solve. One instant, so good to roughly ten points of a hundred, not better.

    ./backflow.py OUT.json
"""
import json
import sys
from pathlib import Path

import numpy as np

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1] / "report")]
import blades  # noqa: E402
import evidence  # noqa: E402
import flow3d  # noqa: E402
import section  # noqa: E402
import shed  # noqa: E402


def share(along, back, lo, hi, bins=60):
    """Percent of the length lo..hi whose wall cells run backwards, each stretch counting alike however many cells it has; and from where to where."""
    i = np.digitize(along, np.linspace(lo, hi, bins))
    got = [back[i == j].mean() for j in range(1, bins) if (i == j).any()]
    x = along[back & (along > lo) & (along < hi)]
    return {"percent": round(100 * float(np.mean(got))), "span": [round(float(x.min()), 2), round(float(x.max()), 2)] if len(x) else None}


def main():
    rows = []
    for kept in sorted(section.RESULTS.glob("blades_foil_foil_*_film_*/case/kept.json")):
        o = json.loads(json.loads(kept.read_text())["options"])
        a, case, _ = blades.options(["x"] + [x for k, v in o.items() for x in ([f"--{k.replace('_', '-')}"] + ([] if v == "True" else [v]))])
        M = flow3d.Mesh(case)
        sl = M.patch("body")
        U = shed.foam.read_field(shed.saves(case)[-1][1] / "U")[M.owner[sl]][:, :2]
        P = np.array(blades.arm_outline(a))
        nose, tail = P[P[:, 0].argmin()], P[P[:, 0].argmax()]
        e = (tail - nose) / np.hypot(*(tail - nose))
        at = M.centre[sl][:, :2] - nose
        along, over, back = at @ e / (a.depth / 1000), at @ np.array([-e[1], e[0]]), U @ e < 0
        rows.append({"width": a.width, "depth": a.depth, "tilt": a.tilt, "bow": a.bow, "radius": a.radius,
                     **{n: share(along[k], back[k], 0.05, 0.97) for n, k in (("upper", over > 0), ("lower", over < 0))}})
    rows.sort(key=lambda r: (r["radius"], r["width"], r["tilt"]))
    evidence.write(Path(sys.argv[1]), "sim/backflow.py", rows=rows)
    for r in rows:
        print(r)


if __name__ == "__main__":
    main()
