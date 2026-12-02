#!/usr/bin/env python3
"""Write sim configs for Pereira (2008) shrouded-rotor models, to compare the duct's thrust share with pereira2008.json.

Profile (Fig. 2.1): semicircular lip of radius r_lip from the throat over the top to the outer wall, a cylindrical
outer wall down to a flat exit, and a conical diffuser from the exit back up to the throat. The rotor (actuator
disk) sits at the throat; its radius is the throat radius minus the tip clearance. Part frame: z = 0 at the exit.

Usage: pereira_configs.py   writes, next to this file:
  configs/<model>.json                 fixed-thrust disk, k-omega SST with wall functions
  configs/rotor_<model>.json           blade-element rotor in place of the disk (run with --set iterations=6000)
  configs/rotor_wr_<model>.json        rotor, wall-resolved duct wall (wall_layers)
  configs/rotor_wr_sstnolim_<model>.json  rotor, wall-resolved, SST without its shear-stress limiter: the setting
                                          the duct configs now use by default
"""
import json
import math
from pathlib import Path

HERE = Path(__file__).resolve().parent
DT = 159.0                              # throat diameter, mm
DATA = json.loads((HERE / "pereira2008.json").read_text())["geometry"]
MODELS = {                              # name: (lip, diffuser angle, diffuser length, tip clearance %Dt)
    "LR13-D10-d0.6": ("LR13", "D10", "default", 0.6),
    "LR13-D10-d0.8-L31": ("LR13", "D10", "L31", 0.8),
    "LR09-D00-d0.6": ("LR09", "D00", "default", 0.6),
}
THRUST_N = 0.30                         # CT about 0.020 on the throat area at 3000 rpm (tests ran 2000-4000 rpm)

# Blade-element rotor for the rotor_<model> configs: the rig's blades at the 20 deg collective of the digitized splits.
# Polar: an assumed low-Reynolds flat plate (Re 11k-23k), not measured: lift slope 0.09/deg, Cl near 0.8 past
# 10 deg, sin(2 alpha) post-stall; drag 0.025 plus the normal-force share Cl tan(alpha) (70% while attached).
CL = {0: 0, 2: .18, 4: .36, 6: .53, 8: .68, 10: .78, 12: .82, 15: .80, 20: .85, 25: .90, 30: .87, 45: 1.0, 60: .87}


def polar():
    rows = []
    for a, cl in CL.items():
        cd = 0.025 + (0.7 if a <= 12 else 1.0) * cl * math.tan(math.radians(a))
        rows += [[a, round(cd, 4), cl], [-a, round(cd, 4), -cl]] if a else [[0, 0.025, 0]]
    return sorted(rows + [[90, 2.0, 0], [-90, 2.0, 0]])


ROTOR = {"rpm": 3000, "blades": 3, "chord_m": 0.01, "root_cutout": 0.18, "collective_deg": 20, "tip_effect": 1.0,
         "polar": polar()}
WALL_LAYERS = {"first_m": 2e-5, "ratio": 1.15, "thickness_m": 0.002, "fan_corners": False}   # y+ about 0.3
SST_NO_LIMITER = {"model": "kOmegaSST", "coeffs": {"b1": 1e-6}}


def profile(r_lip, half_angle_deg, length, arc_step_deg=3.0):
    a = DT / 2
    pts = [[a + length * math.tan(math.radians(half_angle_deg)), 0.0]]
    n = round(180 / arc_step_deg)
    for k in range(n + 1):                                   # throat (phi = 180) over the top to the outer wall (0)
        phi = math.radians(180 - k * arc_step_deg)
        pts.append([a + r_lip + r_lip * math.cos(phi), length + r_lip * math.sin(phi)])
    pts.append([a + 2 * r_lip, 0.0])
    return [[round(r, 4), round(z, 4)] for r, z in pts]


def main():
    base = json.loads((HERE.parent / "configs" / "duct_v3.json").read_text())
    (HERE / "configs").mkdir(exist_ok=True)
    for name, (lip, diff, length, gap) in MODELS.items():
        r_lip = DATA["lip_radius_pct_Dt"][lip] / 100 * DT
        half = DATA["diffuser_included_angle_deg"][diff] / 2
        L = DATA["diffuser_length_pct_Dt"][length] / 100 * DT
        cfg = {**base, "name": f"pereira_{name}",
               "disk_radius_m": round((DT / 2 - gap / 100 * DT) / 1000, 6),
               "thrust_N": THRUST_N, "target_total_thrust_N": THRUST_N, "disk_turbulence": None,
               "rotor_z_mm": round(L, 4), "duct_profile_mm": profile(r_lip, half, L),
               "wall_layers": None, "turbulence": None}
        (HERE / "configs" / f"{name}.json").write_text(json.dumps(cfg, indent=1) + "\n")
        rotor = {**cfg, "name": f"pereira_rotor_{name}", "target_total_thrust_N": None, "rotor_disk": ROTOR}
        (HERE / "configs" / f"rotor_{name}.json").write_text(json.dumps(rotor, indent=1) + "\n")
        wr = {**rotor, "name": f"pereira_rotor_wr_{name}", "wall_layers": WALL_LAYERS}
        (HERE / "configs" / f"rotor_wr_{name}.json").write_text(json.dumps(wr, indent=1) + "\n")
        nolim = {**wr, "name": f"pereira_rotor_wr_sstnolim_{name}", "turbulence": SST_NO_LIMITER}
        (HERE / "configs" / f"rotor_wr_sstnolim_{name}.json").write_text(json.dumps(nolim, indent=1) + "\n")
        print(name, "disk R", cfg["disk_radius_m"], "lip", round(r_lip, 2), "L", round(L, 1),
              "exit r", cfg["duct_profile_mm"][0][0])


if __name__ == "__main__":
    main()
