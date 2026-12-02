"""Score a solved case against momentum theory and draw velocity and pressure images."""
import math
import re

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.path import Path as Poly
from matplotlib.tri import Triangulation
from scipy.interpolate import griddata

import foam


def score(case, cfg, schedule=None):
    """Power and convergence. `schedule` lists [iteration, disk thrust] from each thrust change (default: fixed)."""
    C, V = foam.cell_geometry(case)
    r, z = C[:, 0], C[:, 2]
    R, h = cfg["disk_radius_m"], cfg["disk_thickness_m"]
    disk = (r < R) & (np.abs(z) < h / 2)
    volume_error = V[disk].sum() / foam.disk_volume_expected(cfg) - 1
    if abs(volume_error) > 1e-3:
        raise RuntimeError(f"disk zone volume is off by {volume_error:.2%}")

    schedule = schedule or [[0, cfg["thrust_N"]]]
    disk_thrust = lambda it: [t for i, t in schedule if i < it or i == 0][-1]

    history = []
    for it, d in foam.times(case):
        w = -foam.read_field(d / "U")[:, 2]          # downward velocity
        w_disk = float(np.sum(w[disk] * V[disk]) / V[disk].sum())
        history.append((it, disk_thrust(it) * w_disk, w_disk))
    last, last_dir = foam.times(case)[-1]
    Fp, Fv = foam.duct_force(case, cfg, last_dir, (C, V)) if foam.has_duct(cfg) else (0.0, 0.0)
    Td, Fd = disk_thrust(last), Fp + Fv
    T, rho = Td + Fd, cfg["air_density_kg_m3"]
    area = math.pi * R ** 2
    v_ideal = math.sqrt(T / (2 * rho * area))
    p_ideal = T * v_ideal                          # open disk of the same area at the same total thrust
    if len(history) < 3:
        raise RuntimeError("need at least three saved iterations to judge convergence")
    it, power, w_disk = history[-1]
    recent = [p for _, p, _ in history[-3:]]
    drift = (max(recent) - min(recent)) / power

    log = (case / "log.simpleFoam").read_text()
    residuals = {}
    for name in ("Ux", "Uz", "p", "k", "omega"):
        found = re.findall(rf"Solving for {name}, Initial residual = ([\d.eE+-]+)", log)
        if found:                                  # k and omega are absent with Spalart-Allmaras
            residuals[name] = float(found[-1])

    duct = {}
    if foam.has_duct(cfg):
        duct = {"disk_thrust_N": Td, "duct_thrust_N": Fd, "duct_pressure_thrust_N": Fp,
                "duct_viscous_thrust_N": Fv, "duct_share_of_thrust": Fd / T,
                "disk_thrust_schedule": schedule}
    farfield = foam.farfield_thrust(case, cfg, last_dir)
    target = cfg.get("target_total_thrust_N")
    if target:
        duct["thrust_error"] = T / target - 1
        duct["thrust_matched"] = bool(abs(T / target - 1) < 0.005)
    return {
        **duct,
        "iterations": it,
        "thrust_N": T,
        "ideal_power_W": p_ideal,
        "sim_power_W": power,
        "power_ratio_sim_over_ideal": power / p_ideal,
        "ideal_disk_velocity_m_s": v_ideal,
        "sim_disk_velocity_m_s": w_disk,
        "thrust_per_watt_N_W": T / power,
        "farfield_thrust_N": farfield,
        "momentum_balance_error": farfield / T - 1,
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
    duct = None
    if foam.has_duct(cfg):
        import mesh
        prof = np.array(mesh.duct_profile_m(cfg)) / R
        duct = [prof, prof * [-1, 1]]
        t = tri.triangles
        samples = [(x[t].mean(1), y[t].mean(1))] + [((x[t[:, a]] + x[t[:, b]]) / 2, (y[t[:, a]] + y[t[:, b]]) / 2)
                                                    for a, b in ((0, 1), (1, 2), (2, 0))]
        mask = np.zeros(len(t), bool)
        for poly in duct:
            for sx_, sy_ in samples:
                mask |= Poly(poly).contains_points(np.c_[sx_, sy_])
        tri.set_mask(mask)

    # Streamline grid: scipy's interpolation, because matplotlib's tri finder rejects some ducted triangulations
    # ("Triangulation is invalid"); grid points inside the duct wall are masked.
    gx, gy = np.meshgrid(np.linspace(-rmax, rmax, 240), np.linspace(zlo, zhi, 300))
    sx = griddata((x, y), ux, (gx, gy), method="linear")
    sz = griddata((x, y), uz, (gx, gy), method="linear")
    for poly in duct or []:
        inside = Poly(poly).contains_points(np.c_[gx.ravel(), gy.ravel()]).reshape(gx.shape)
        sx[inside] = sz[inside] = np.nan
    sx, sz = np.ma.masked_invalid(sx), np.ma.masked_invalid(sz)

    speed = np.concatenate([np.linalg.norm(U, axis=1)] * 2)
    pressure = np.concatenate([p] * 2)
    plim = float(np.percentile(np.abs(pressure), 99.5))
    plots = [("velocity", speed, "viridis", (0, speed.max()), "Speed (m/s)", "white"),
             ("pressure", pressure, "RdBu_r", (-plim, plim), "Gauge pressure (Pa)", "black")]
    rd = cfg.get("rotor_disk")
    condition = (f"{rd['rpm']} rpm, {rd['collective_deg']}° collective" if rd
                 else f"{cfg.get('target_total_thrust_N') or cfg['thrust_N']:.3g} N")
    for name, values, cmap, (lo, hi), label, line in plots:
        fig, ax = plt.subplots(figsize=(6.5, 7), dpi=150)
        im = ax.tripcolor(tri, values, shading="gouraud", cmap=cmap, vmin=lo, vmax=hi)
        ax.streamplot(gx, gy, sx, sz, color=line, density=1.3, linewidth=0.5, arrowsize=0.7)
        ax.plot([-1, 1], [0, 0], color="magenta", linewidth=2.5, label="actuator disk")
        for k, poly in enumerate(duct or []):
            ax.fill(poly[:, 0], poly[:, 1], color="0.35", label="duct wall" if k == 0 else None)
        ax.set(xlim=(-rmax, rmax), ylim=(zlo, zhi), aspect="equal",
               xlabel="r / R", ylabel="z / R",
               title=f"{out.name}: {label.split(' (')[0].lower()} at {condition}")
        ax.legend(loc="upper right", fontsize=8)
        fig.colorbar(im, ax=ax, label=label)
        fig.tight_layout()
        fig.savefig(out / f"{name}.png")
        plt.close(fig)
