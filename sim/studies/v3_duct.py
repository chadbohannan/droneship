#!/usr/bin/env python3
"""The v3 duct against open props, and the duct-length sweep, with the default duct setting (wall-resolved wall,
k-omega SST without its shear-stress limiter).

  v3_duct.py configs     write the configs to configs/ next to this file
  v3_duct.py analyse     print both tables from results/<name>/average.json

Run each config from sim/, then average it:
  ./run.py studies/configs/<name>.json && ./average.py results/<name> --iterations 3000 --every 50

Thrusts are quad-0004's hover thrust per rotor (report/iterations/quad-0004/results/derived.json): open props on
the 67 mm arm, and the v3 mount with its duct and spokes. The sweep extends v3's 6-degree flare so the wall runs
L mm below the rotor, at the open-prop thrust.
"""
import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SIM = HERE.parent
T_OPEN, T_V3 = 1.7758843848249315, 1.9807991644446756
FLARE = math.tan(math.radians(6))
LENGTHS = {40: True, 55: False, 70: False}   # wall below rotor (mm): Gmsh layer fans (fails the other way)


def configs():
    base = json.loads((SIM / "configs/duct_v3.json").read_text())
    out = {
        "v3_open": {**json.loads((SIM / "configs/open_disk_mixed.json").read_text()),
                    "name": "v3_open", "target_total_thrust_N": T_OPEN, "thrust_N": T_OPEN},
        "v3_hover": {**base, "name": "v3_hover", "target_total_thrust_N": T_V3},
        "v3_L27": {**base, "name": "v3_L27", "target_total_thrust_N": T_OPEN},
    }
    for L, fans in LENGTHS.items():
        d = L - 4 - 23                       # v3: 4 mm straight and 23 mm of flare below the rotor
        prof = [[r, z + d] for r, z in base["duct_profile_mm"]]
        prof[0] = [round(51.5 + (23 + d) * FLARE, 4), 0.0]
        prof[-1] = [round(52.5 + (23 + d) * FLARE, 4), 0.0]
        out[f"v3_L{L}"] = {**base, "name": f"v3_L{L}", "duct_profile_mm": prof, "rotor_z_mm": base["rotor_z_mm"] + d,
                           "target_total_thrust_N": T_OPEN,
                           "wall_layers": {**base["wall_layers"], "fan_corners": fans}}
    (HERE / "configs").mkdir(exist_ok=True)
    for name, cfg in out.items():
        (HERE / "configs" / f"{name}.json").write_text(json.dumps(cfg, indent=1) + "\n")
        print(HERE / "configs" / f"{name}.json")


def added_wall_g(L):
    """Mass of the 1 mm PLA (1.24 g/cm3) conical wall added below v3's exit, g."""
    d = L - 27
    r_mid = 52.0 + (23 + d / 2) * FLARE
    return 2 * math.pi * r_mid * 1.0 * d / math.cos(math.radians(6)) * 1.24e-3 if d > 0 else 0.0


def analyse():
    avg = lambda name: json.loads((SIM / "results" / name / "average.json").read_text())
    p_open = avg("v3_open")["power_at_target_W"]
    print(f"open props: {p_open:.2f} W at {T_OPEN:.3f} N")
    print(f"v3 at its hover thrust {T_V3:.3f} N: {avg('v3_hover')['power_at_target_W'] / p_open:.3f} x open")
    rho, area = 1.225, math.pi * 0.0505 ** 2
    print("L_mm  exit/disk  duct_share  wake/disk  P_equal_T/open  added_g  P_hover/open")
    for L in [27, *LENGTHS]:
        a = avg(f"v3_L{L}")
        T, Td, P = a["total_thrust_N"]["mean"], a["disk_thrust_N"], a["power_W"]["mean"]
        wake = rho * area * (P / Td) ** 2 / T                # wake area / disk area from the disk velocity
        p_eq = a["power_at_target_W"]
        p_hover = p_eq * ((T_V3 + added_wall_g(L) * 9.81e-3) / T_OPEN) ** 1.5
        sigma = ((51.5 + (L - 4) * FLARE) / 50.5) ** 2
        print(f"{L:4d} {sigma:10.3f} {a['duct_thrust_N']['mean'] / T:11.3f} {wake:10.3f} {p_eq / p_open:15.3f}"
              f" {added_wall_g(L):8.1f} {p_hover / p_open:13.3f}")


if __name__ == "__main__":
    {"configs": configs, "analyse": analyse}[sys.argv[1] if len(sys.argv) > 1 else "configs"]()
