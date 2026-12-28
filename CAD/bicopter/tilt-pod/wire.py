"""The free motor wires between the pod and the frame: from under the shaft, past the ESC's front, to the tie on the rail below it.

Each wire is taken as a springy rod of one length (POD loop_l) that leaves the slot along it and is tied hanging down, and settles where it
bends least, on the outboard side of the ESC and its clip, against which it may lie. Its weight, the air on it and its set from storage are
left out, and the three do not touch one another here.
"""
import math

import numpy as np
from scipy.optimize import least_squares

PARTS = 20      # straight pieces to a wire


def turn(deg):
    a = math.radians(deg)
    return np.array([[math.cos(a), 0, math.sin(a)], [0, 1, 0], [-math.sin(a), 0, math.cos(a)]])


def rod(p0, d0, p1, d1, length, start, wall):
    """The least bent wire from p0 along d0 to p1 along d1: its points, its sharpest bend's radius, and how far its pieces had to stretch (a share).
    `wall`: (y, z), the wire's middle stays outboard of y wherever it is below z."""
    h = length / PARTS

    def full(q):
        return np.vstack([p0, p0 + h * d0, q.reshape(-1, 3), p1 - h * d1, p1])

    def off(q):
        p = full(q)
        e = np.diff(p, axis=0)
        into = np.where(p[:, 2] < wall[1], np.maximum(0, wall[0] - p[:, 1]), 0)
        return np.concatenate([(3 * np.diff(e, axis=0) / h**2).ravel(), 60 * (np.linalg.norm(e, axis=1) / h - 1), 20 * into])
    p = full(least_squares(off, start, max_nfev=60).x)
    e = np.diff(p, axis=0)
    size = np.linalg.norm(e, axis=1)
    u = e / size[:, None]
    bend = np.arccos(np.clip((u[1:] * u[:-1]).sum(1), -1, 1))
    return p, float((h / np.maximum(2 * np.tan(bend / 2), 1e-9)).min()), float(abs(size / h - 1).max())


def loops(exits, low, tie, length, wall, reach=65, step=13):
    """{tilt: (points of each wire, its sharpest bend, its stretch)}, in the level pod's frame. `exits`: each wire's y; `low`: how far under the axis it leaves; `tie`: x of each, y, z."""
    out, down = {}, np.array([0, 0, -1.0])
    s = np.linspace(0, 1, PARTS + 1)[:, None]
    for i, y in enumerate(exits):
        p0, p1 = np.array([0, y, -low]), np.array([tie[0][i], tie[1], tie[2]])
        first = (p0 + (p1 - p0) * (3 * s**2 - 2 * s**3) + np.sin(np.pi * s) * np.array([14.0, 0, 0]))[2:-2].ravel()
        for side in (1, -1):
            q = first
            for a in range(0, reach + 1, step):      # each tilt starts from the one before, as the wire does
                m = turn(side * a)
                p, r, st = rod(m @ p0, m @ down, p1, down, length, q, wall)
                q = p[2:-2].ravel()
                out.setdefault(side * a, {})[i] = (p, r, st)
    return out


def figure(path, found, duct_r, rim, low, tool):
    """The wires at the ends of the tilt and level, seen along the tilt axis and from the side."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(1, 2, figsize=(9, 5), sharey=True)
    ends = [min(found), 0, max(found)]
    for a, c in zip(ends, ("#2a78d6", "#444444", "#d6602a")):
        for i, (p, _, _) in found[a].items():
            ax[0].plot(p[:, 0], p[:, 2], color=c, lw=2, label=f"{a:+d}°" if a and not i else "level" if not i else None)
            ax[1].plot(p[:, 1], p[:, 2], color=c, lw=2)
    ax[0].add_patch(plt.Circle((0, 0), low, fill=False, color="#999999"))
    ax[1].plot([-duct_r, -duct_r, -duct_r + 14], [rim + 8, rim, rim], color="#999999", lw=1)
    ax[1].annotate("duct's edge, level", (-duct_r + 1, rim + 1), fontsize=8, color="#666666")
    ax[0].annotate("shaft", (-low + 1, 1), fontsize=8, color="#666666")
    ax[0].set(title="Along the tilt axis", xlabel="fore and aft, mm", ylabel="height over the tilt axis, mm", aspect="equal")
    ax[1].set(title="From the side (the frame to the left)", xlabel="from the rotor's axis, mm", aspect="equal")
    ax[0].legend(frameon=False, loc="lower right", fontsize=8)
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)
