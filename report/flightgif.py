"""Animated GIFs of a flight, for any craft: the craft posed along its path, with strips of what it did below.

The craft supplies what only it knows; this draws the rest the same way for every craft:

    shapes(i, grow) -> [(style, points)]     the craft's lines at row i, in NED, drawn `grow` times larger about its centre
    reach                                   m; the farthest any of those lines goes from the centre at grow 1
    span                                    m; the craft's size, which sets how much larger it is drawn
    styles                                  {style: matplotlib line options}; every colour in them is kept exact in the palette
    strips                                  [(height in inches, fill)]; fill(axes) draws a strip once, its time cursor moves

Every frame keeps the axes of the whole flight. The box fits the track with true proportions; the craft is drawn larger, so it shows
across a flight of many metres; a grey path, an orange trail and ghost poses at even times show where it has been. The figure has a fixed
width and a height that follows the flight's shape. An animation illustrates a flight; the criteria remain the numbers.

Conventions: world NED; the plot shows east, north, up.
"""
import math

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.colors import to_rgb  # noqa: E402
from PIL import Image  # noqa: E402

FPS, MOST_FRAMES = 12, 180
GHOSTS, GHOST = 12, 0.2                                 # ghost poses along a flight, and their opacity
WIDTH, SIDE, HEAD, STRIP_GAP = 7.2, 0.05, 0.6, 0.45     # in; figure width, side margin, title, space under each strip for ticks
MARGIN = 0.03                                           # empty space at each end of an axis, as a share of the track's size
LARGER = 0.25                                           # the craft is drawn this share of the track's size, if that is larger
COLOURS, GREYS = 32, 8                                  # the GIF's palette, and the grey ramp in it
PATH, TRAIL, SHADOW, TARGET = "#888", "#f80", "#ccc", "#2a2"
INK = ["k", "w", PATH, TRAIL, SHADOW, TARGET]           # the colours drawn here; the craft's own come from its styles


def dcm(roll, pitch, yaw):
    """Body (FRD) to world (NED), Z-Y-X Euler angles in degrees."""
    r, p, y = np.radians([roll, pitch, yaw])
    cr, sr, cp, sp, cy, sy = np.cos(r), np.sin(r), np.cos(p), np.sin(p), np.cos(y), np.sin(y)
    return np.array([[cy * cp, cy * sp * sr - sy * cr, cy * sp * cr + sy * sr],
                     [sy * cp, sy * sp * sr + cy * cr, sy * sp * cr - cy * sr],
                     [-sp, cp * sr, cp * cr]])


def show(ned):
    """NED to the plot's east, north, up."""
    ned = np.atleast_2d(ned)
    return ned[:, 1], ned[:, 0], -ned[:, 2]


def frame(E, N, U, floor, span, reach):
    """How much larger the craft is drawn, and each axis's limits: east, north, up.

    One scale on every axis, but each its own length, so no cube of empty space. Each end gets the drawn craft's reach, so it stays
    inside at the edge of the track, plus MARGIN of the track's size. The up axis starts at the floor."""
    box = max(np.ptp(E), np.ptp(N), np.ptp(U), 1.0)
    grow = max(1.0, round(LARGER * box / span, 1))     # fractional, so the margin grows smoothly
    pad = grow * reach + MARGIN * box
    lim = [(a.min() - pad, a.max() + pad) for a in (E, N)]
    lim.append((floor - MARGIN * box, max(U.max(), floor) + pad))
    return grow, lim


def palette(samples, ink):
    """A palette of at most COLOURS: each colour in `ink`, its ghost's tint and a grey ramp, exactly, then the rest fitted to the samples.

    A palette fitted to the frames alone loses rare colours: a one-pixel nose, faded ghosts. One palette for every frame keeps the
    frames' differences small, which is what a GIF compresses."""
    exact = list(dict.fromkeys(tuple(round(255 * c) for c in to_rgb(x)) for x in ink))
    exact += [tuple(round(255 - GHOST * (255 - v)) for v in c) for c in exact if len(set(c)) > 1]
    exact += [(v, v, v) for v in np.linspace(0, 255, GREYS + 2)[1:-1].round().astype(int).tolist()]
    exact = list(dict.fromkeys(exact))[:COLOURS]
    wide = Image.new("RGB", (sum(im.width for im in samples), samples[0].height))
    for i, im in enumerate(samples):
        wide.paste(im, (i * im.width, 0))
    left = COLOURS - len(exact)
    fitted = wide.quantize(left, method=Image.Quantize.MEDIANCUT).getpalette()[:3 * left] if left else []
    pal = Image.new("P", (1, 1))
    pal.putpalette([v for c in exact for v in c] + fitted)
    return pal


def write_gif(shots, out, ink):
    """The frames as a GIF with one palette and no dithering: about a third of the size of a 256-colour one, the same look."""
    pal = palette([shots[0], shots[len(shots) // 2], shots[-1]], ink)
    q = [im.quantize(palette=pal, dither=Image.Dither.NONE) for im in shots]
    q[0].save(out, save_all=True, append_images=q[1:], duration=round(1000 / FPS), loop=0, optimize=True)


def fit(fig, ax, strips, draw):
    """Lay the figure out in inches: the title, the 3D view as wide as the figure, then the strips, top to bottom, each (axes, height).

    The 3D view's ink (box, ticks and labels) is measured, not guessed: its rectangle grows until the ink spans the width, or shrinks if
    it overflows, then the figure is cropped to the ink, so its height follows the flight's shape. The limits are fixed for the whole
    flight, so one measurement holds for every frame. A strip's twin axes follow it."""
    W, usable = WIDTH, WIDTH - 2 * SIDE
    low, place = 0.0, []
    for a, h in reversed(strips):                    # from the bottom up
        low += STRIP_GAP
        place.append((a, low, h))
        low += h
    low += STRIP_GAP / 2
    rw, rh, last = W, 2.0, None
    for _ in range(12):
        fig.set_size_inches(W, rh + 1)
        ax.set_position([0, 0, rw / W, rh / (rh + 1)])
        draw()
        fig.canvas.draw()
        ink = ax.get_tightbbox(fig.canvas.get_renderer()).transformed(fig.dpi_scale_trans.inverted())
        g = usable / ink.width
        if abs(g - 1) < 0.01 or (g > 1 and last and ink.width < last * 1.005):   # it fits, or the width no longer grows
            break
        last = ink.width
        if g > 1:
            rh = min(rh * g, 20.0)
        else:
            rw, rh = rw * g, rh * g
    H = HEAD + ink.height + low
    fig.set_size_inches(W, H)
    ax.set_position([(SIDE + (usable - ink.width) / 2 - ink.x0) / W, (low - ink.y0) / H, rw / W, rh / H])
    for a, y, h in place:
        a.set_position([0.10, y / H, 0.80, h / H])


def animate(out, title, t, ned, shapes, *, span, reach, styles, strips=(), status=lambda i: "", target=None, floor=0.0,
            time_label="time (s)", note=""):
    """Write the GIF `out` of a flight: times `t`, positions `ned` (rows of north, east, down). `target`, if given, is NED rows too.
    `status(i)` is the title's line for row i; `note` adds to the key. Returns what it shows, for the evidence file."""
    t, ned = np.asarray(t, float), np.asarray(ned, float)
    E, N, U = show(ned)
    grow, lim = frame(E, N, U, floor, span, reach)
    frames = int(min(MOST_FRAMES, max(2, round((t[-1] - t[0]) * FPS))))
    pick = np.searchsorted(t, np.linspace(t[0], t[-1], frames)).clip(0, len(t) - 1)
    ghosts = np.searchsorted(t, np.linspace(t[0], t[-1], GHOSTS + 1)[1:-1])
    speed = (t[-1] - t[0]) / (frames / FPS)
    key = f"craft drawn ×{grow:g}{'; ' + note if note else ''}{'; ×: target' if target is not None else ''}; {speed:.1f}× real time"

    fig = plt.figure(figsize=(WIDTH, WIDTH), dpi=80)
    ax = fig.add_axes([0, 0, 1, 1], projection="3d")
    panels, cursors = [], []
    for k, (h, fill) in enumerate(strips):
        a = fig.add_axes([0, 0, 1, 1])
        fill(a)
        for b in [a, *a._twinned_axes.get_siblings(a)]:
            b.tick_params(labelsize=6)
        a.set_xlim(t[0], t[-1])
        if k == len(strips) - 1:
            a.set_xlabel(time_label, fontsize=7)
        cursors.append(a.axvline(t[0], color="k", lw=1))
        panels.append((a, h))

    def draw(k):
        i = pick[k]
        ax.cla()
        ax.patch.set_visible(False)
        ax.set_xlim(*lim[0]); ax.set_ylim(*lim[1]); ax.set_zlim(*lim[2])
        ax.set_box_aspect([hi - lo for lo, hi in lim]); ax.view_init(elev=20, azim=-60)
        ax.set_xlabel("east (m)", fontsize=7); ax.set_ylabel("north (m)", fontsize=7); ax.set_zlabel("up (m)", fontsize=7)
        ax.tick_params(labelsize=6)
        if target is not None:
            ax.plot(*show(target[i]), "x", color=TARGET, ms=9)
        ax.plot(E[:i + 1], N[:i + 1], U[:i + 1], color=PATH, lw=0.8, alpha=0.6)
        recent = t[:i + 1] >= t[i] - max(2.0, (t[-1] - t[0]) / 20)
        ax.plot(E[:i + 1][recent], N[:i + 1][recent], U[:i + 1][recent], color=TRAIL, lw=1.8)
        ax.plot(E[:i + 1], N[:i + 1], np.full(i + 1, lim[2][0]), color=SHADOW, lw=0.6)
        for g in ghosts[ghosts <= i]:
            for style, pts in shapes(g, grow):
                ax.plot(*show(pts), **{**styles[style], "alpha": GHOST, "lw": 1})
        for style, pts in shapes(i, grow):
            ax.plot(*show(pts), **styles[style])
        fig.suptitle(f"{title}\nt = {t[i]:6.2f} s  {status(i)}\n{key}", fontsize=8, y=1 - 0.05 / fig.get_figheight(), va="top")
        for c in cursors:
            c.set_xdata([t[i], t[i]])

    fit(fig, ax, panels, lambda: draw(0))
    shots = []
    for k in range(frames):
        draw(k)
        fig.canvas.draw()
        shots.append(Image.frombuffer("RGBA", fig.canvas.get_width_height(), fig.canvas.buffer_rgba()).convert("RGB"))
    plt.close(fig)
    out.parent.mkdir(parents=True, exist_ok=True)
    write_gif(shots, out, INK + [s["color"] for s in styles.values() if "color" in s] + [l.get_color() for a, _ in panels
                                                                                         for b in [a, *a._twinned_axes.get_siblings(a)] for l in b.get_lines()])
    return {"frames": frames, "seconds": float(t[-1] - t[0]), "speed": speed, "drawn_larger": grow}
