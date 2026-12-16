"""What follows from the parts' masses alone, in seconds: the craft's mass, its centre of mass and the thrust over the weight.

  masses.py RESULTS     write RESULTS/layout.json and RESULTS/flights.json with just those values

For `tool ranges` (estimates.json, "calc"), which first compares it with the full checks on the present design. It runs only in
a trial's copy of the repository, as its files stand in for the full results of airframe/check.py layout and flights.py there.
"""
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path[:0] = [str(HERE), str(HERE / "airframe")]
sys.path.append(str(REPO / "report"))
import cadcheck as cad  # noqa: E402
import check as C  # noqa: E402
import evidence  # noqa: E402
import params as P  # noqa: E402

SIM = REPO / "sim/bicopter/bicopter.json"


def main():
    if len(sys.argv) != 2 or not os.environ.get("DRONESHIP_TRIAL"):
        sys.exit(__doc__)
    files, mass, moment = C.part_files(), 0.0, 0.0
    for part, f in files.items():  # both sides' parts lie at the same height: the left one is the right one turned about z
        for b in cad.run(json.loads(f.read_text()), "eval")["bodies"]:
            m = b["mass_g"] * len(P.PLACEMENTS[part])
            mass, moment = mass + m, moment + m * b["center_of_mass"][2]
    out, made = Path(sys.argv[1]), [*C.made_from(files), SIM]
    weight = mass / 1000 * json.loads(SIM.read_text())["gravity_m_s2"]
    evidence.write(out / "layout.json", "CAD/bicopter/masses.py", made, mass_g=mass, com_below_axis_mm=-moment / mass)
    evidence.write(out / "flights.json", "CAD/bicopter/masses.py", made, thrust_to_weight=2 * P.FLIGHT["max_thrust_N"] / weight)


if __name__ == "__main__":
    main()
