"""Score a solved case against momentum theory and draw velocity and pressure images."""
import math
import re

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.tri import LinearTriInterpolator, Triangulation

import foam


def score(case, cfg):
    C, V = foam.cell_geometry(case)
    r, z = C[:, 0], C[:, 2]
    R, h = cfg["disk_radius_m"], cfg["disk_thickness_m"]
    disk = (r < R) & (np.abs(z) < h / 2)
    volume_error = V[disk].sum() / foam.disk_volume_expected(cfg) - 1
    if abs(volume_error) > 1e-3:
        raise RuntimeError(f"disk zone volume is off by {volume_error:.2%}")

    T, rho = cfg["thrust_N"], cfg["air_density_kg_m3"]
    area = math.pi * R ** 2
    v_ideal = math.sqrt(T / (2 * rho * area))
    p_ideal = T * v_ideal

    history = []
    for it, d in foam.times(case):
        w = -foam.read_field(d / "U")[:, 2]          # downward velocity
        w_disk = float(np.sum(w[disk] * V[disk]) / V[disk].sum())
        history.append((it, T * w_disk, w_disk))
    if len(history) < 3:
        raise RuntimeError("need at least three saved iterations to judge convergence")
    it, power, w_disk = history[-1]
    recent = [p for _, p, _ in history[-3:]]
    drift = (max(recent) - min(recent)) / power

    log = (case / "log.simpleFoam").read_text()
    residuals = {}
    for name in ("Ux", "Uz", "p", "k", "omega"):
        found = re.findall(rf"Solving for {name}, Initial residual = ([\d.eE+-]+)", log)
        residuals[name] = float(found[-1])

    return {
        "iterations": it,
        "thrust_N": T,
        "ideal_power_W": p_ideal,
        "sim_power_W": power,
        "power_ratio_sim_over_ideal": power / p_ideal,
        "ideal_disk_velocity_m_s": v_ideal,
        "sim_disk_velocity_m_s": w_disk,
        "thrust_per_watt_N_W": T / power,
        "power_drift_last_3_saves": drift,
        "converged": bool(drift < 0.005),
        "final_initial_residuals": residuals,
        "power_history_W": [[i, p] for i, p, _ in history],
    }


def images(case, cfg, out):
    C, _ = foam.cell_geometry(case)
    _, d = foam.times(case)[-1]
    U = foam.read_field(d / "U")
    p = foam.read_field(d / "p") * cfg["air_density_kg_m3"]
    r, z = C[:, 0], C[:, 2]
    R, h = cfg["disk_radius_m"], cfg["disk_thickness_m"]
    rmax, zlo, zhi = 3.0, -5.0, 2.5                   # view limits in disk radii

    keep = (r < (rmax + 1) * R) & (z > (zlo - 1) * R) & (z < (zhi + 1) * R)
    r, z, U, p = r[keep] / R, z[keep] / R, U[keep], p[keep]
    # Mirror the half-section so the picture shows both sides of the axis.
    x = np.concatenate([-r, r])
    y = np.concatenate([z, z])
    ux = np.concatenate([-U[:, 0], U[:, 0]])
    uz = np.concatenate([U[:, 2], U[:, 2]])
    tri = Triangulation(x, y)

    gx, gy = np.meshgrid(np.linspace(-rmax, rmax, 240), np.linspace(zlo, zhi, 300))
    sx = np.asarray(LinearTriInterpolator(tri, ux)(gx, gy))
    sz = np.asarray(LinearTriInterpolator(tri, uz)(gx, gy))

    speed = np.concatenate([np.linalg.norm(U, axis=1)] * 2)
    pressure = np.concatenate([p] * 2)
    plim = float(np.percentile(np.abs(pressure), 99.5))
    plots = [("velocity", speed, "viridis", (0, speed.max()), "Speed (m/s)", "white"),
             ("pressure", pressure, "RdBu_r", (-plim, plim), "Gauge pressure (Pa)", "black")]
    for name, values, cmap, (lo, hi), label, line in plots:
        fig, ax = plt.subplots(figsize=(6.5, 7), dpi=150)
        im = ax.tripcolor(tri, values, shading="gouraud", cmap=cmap, vmin=lo, vmax=hi)
        ax.streamplot(gx, gy, sx, sz, color=line, density=1.3, linewidth=0.5, arrowsize=0.7)
        ax.plot([-1, 1], [0, 0], color="magenta", linewidth=2.5, label="actuator disk")
        ax.set(xlim=(-rmax, rmax), ylim=(zlo, zhi), aspect="equal",
               xlabel="r / R", ylabel="z / R",
               title=f"{out.name}: {label.split(' (')[0].lower()} at {cfg['thrust_N']:g} N")
        ax.legend(loc="upper right", fontsize=8)
        fig.colorbar(im, ax=ax, label=label)
        fig.tight_layout()
        fig.savefig(out / f"{name}.png")
        plt.close(fig)
