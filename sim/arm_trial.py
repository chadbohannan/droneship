#!/usr/bin/env python3
"""One trial of the duct's arm in the rotor's air: ARM below says which arm, where, and in which air. As it stands it is the arm of the present pod (tilt-pod/12).
Made for design trials, each with a page of its own (report/README.md, Trials):

    ./tool try ITER slim-tilt5 --set sim/arm_trial.py:ARM.section="'foil'" --set sim/arm_trial.py:ARM.width=6.5 ... --only "arm_trial.py {iter}/results/trial" --note "WHAT IT ASKS"

    ./arm_trial.py DIR                   # DIR/arm.json, the sums of the run; the run's own results, figures and clips beside it
    ./arm_trial.py chart OUT.json        # every finished solve of the slim arm so far: force along the jet against tilt, OUT.json and OUT.png
"""
import json
import subprocess
import sys
from pathlib import Path

SIM = Path(__file__).resolve().parent
sys.path[:0] = [str(SIM), str(SIM.parent / "report")]
import blades  # noqa: E402
import evidence  # noqa: E402
import section  # noqa: E402

ARM = {
    "section": "foil",     # foil: streamlined; or square, round, teardrop (shed.py)
    "width": 5.4,          # mm across the jet
    "depth": 19.0,         # mm along it
    "round": 0.0,          # round: the corners' radius, mm
    "tilt": 0.0,           # foil: degrees towards the swirl
    "bow": 0.0,            # foil: curve of its middle line, mm; the nose turns into the swirl
    "gap": 12.0,           # foil: the blades' middle to 4 mm behind the arm's nose, mm. The blades' middle is 24 mm over the tilt axis, so a nose at z has 28 - z
    "tail": 0.8,           # foil: how thick its tail edge is, mm
    "radius": 40.0,        # the slice's distance from the rotor's axis, mm
    "air": "foil",         # blades.py's rotor: foil (moving blades), blades (moving patches of force) or smooth; or steady: no rotor
    "blade": "D4-5",       # foil: the blade below, or draft, a first guess
    "rpm": 17300,
    "ms": 16.0,            # simulated
}
# the blade at each slice: chord, mm (measured from a photo of the D4-5), and angle (at 22 mm set to give the thrust wanted: an estimate)
BLADE = {40: (18.2, 21), 22: (20, 40.2)}
SMOOTH = ("--tail 0.67 --first 0.01 --step 0.3 --courant 8 --passes 24 --model transition").split()   # section.py: README.md, "section.py"


def behind_blades(arm):
    """blades.py's options."""
    o = {"width": arm["width"], "depth": arm["depth"], "ms": arm["ms"], "rpm": arm["rpm"], "radius": arm["radius"]}
    if arm["air"] == "foil":
        chord, angle = BLADE[round(arm["radius"])]
        o |= {"chord": chord, "blade-angle": angle, "camber": 0.52} if arm["blade"] == "D4-5" else {"blade-angle": 19.5}
    if arm["section"] == "foil":
        o |= {"courant": 8, "tilt": arm["tilt"], "bow": arm["bow"], "tail": arm["tail"], "gap": arm["gap"]}
        if arm["gap"] < 20:      # the arriving air is read halfway between the blades' rear edge and the nose
            o["probe"] = 4 + (arm["gap"] - 4 - 3.5) / 2
    return ["--section", arm["section"], "--rotor", arm["air"], "--film", "--cores", "6", *(x for k, v in o.items() for x in (f"--{k}", f"{v:g}"))]


def call(script, *args):
    subprocess.run([sys.executable, str(SIM / script), *map(str, args)], check=True)


def run(out, arm):
    """The trial's runs and figures into the folder `out`: (the files made, their sums)."""
    fig = out / "fig"
    if arm["air"] != "steady":
        f = out / "blades.json"
        call("blades.py", f, *behind_blades(arm))
        call("blades.py", "figures", f, fig)
        d = json.loads(f.read_text())
        q = 0.5 * blades.RHO * d["speed_m_s"] ** 2 * d["width_mm"] / 1000
        return [f], {"along_N_per_m": d["cd_mean"] * q, **{k: d[k] for k in ("own_drag_N_per_m", "lift_along_N_per_m", "side_N_per_m", "side_rms_N_per_m")},
                     "shed_Hz": d["rest_Hz"], "blade_axial_N_per_m": d.get("blade_axial_N_per_m")}
    if arm["section"] != "foil":
        f = out / "shed.json"
        call("shed.py", f, "--section", arm["section"], "--width", arm["width"], "--depth", arm["depth"], "--round", arm["round"], "--periods", 20, "--film")
        call("shed.py", "figures", f, fig)
        d = json.loads(f.read_text())
        return [f], {k: d[k] for k in ("cd_mean", "side_rms_N_per_m", "shed_Hz")}
    size = ["--thick", f"{arm['width']:g}", "--chord", f"{arm['depth']:g}", *SMOOTH]
    rough, calm = out / "disturbed.json", out / "calm.json"
    call("section.py", rough, *size, "--turbulence", 0.06, "--mixing", 50, "--angles", "0,5,10,14")
    call("section.py", calm, *size, "--turbulence", 0.002, "--angles", "0,5,10")
    call("section.py", "figures", fig, f"disturbed air={rough}", f"calm air={calm}")
    return [rough, calm], {f"whole_arm_{n}_N": json.loads(f.read_text())["on_arm"]["tilted 14"]["along_N"] for n, f in (("disturbed", rough), ("calm", calm))}


def chart(out):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import shed
    rows = []
    for kept in sorted(section.RESULTS.glob("blades_foil_foil_*/case/kept.json")):
        o = {k: v for k, v in json.loads(json.loads(kept.read_text())["options"]).items()}
        if o.get("film") != "True":
            continue
        w, tilt, radius = float(o["width"]), float(o.get("tilt", 14)), float(o.get("radius", 40))
        t, cd, _ = shed.history(kept.parent)
        late = t >= t[0] + 0.3 * (t[-1] - t[0])
        rows.append({"width": w, "depth": float(o["depth"]), "tilt": tilt, "bow": float(o.get("bow", 0)), "radius": radius, "along_N_per_m": float(cd[late].mean() * 0.5 * blades.RHO * 26 ** 2 * w / 1000)})
    rows.sort(key=lambda r: (r["radius"], r["width"], r["tilt"]))
    fig, ax = plt.subplots(figsize=(7.5, 4.2), layout="constrained")
    for radius, c in ((40, "#2a78d6"), (22, "#eb6834")):
        line = [r for r in rows if r["radius"] == radius and r["width"] == 6.5 and not r["bow"]]
        ax.plot([r["tilt"] for r in line], [-r["along_N_per_m"] for r in line], "o-", color=c, lw=2, label=f"{radius} mm from the rotor's axis")
        for r in rows:
            if r["bow"] and r["radius"] == radius:
                ax.plot(r["tilt"], -r["along_N_per_m"], "D", color=c, mfc="white", mew=2)
                ax.annotate(f"curved {r['bow']:g} mm", (r["tilt"], -r["along_N_per_m"]), xytext=(7, 5), textcoords="offset points", fontsize=9)
    ax.axhline(0, color="0.4", lw=1)
    ax.set(xlabel="tilt of the arm towards the swirl, degrees", ylabel="thrust gained, N per metre of arm (below 0: lost)", title="6.5 x 32 mm arm behind moving blades")
    ax.grid(alpha=0.25)
    ax.legend(frameon=False)
    fig.savefig(out.with_suffix(".png"), dpi=130)
    evidence.write(out, "sim/arm_trial.py", rows=rows)


def main():
    if sys.argv[1:2] == ["chart"]:
        return chart(Path(sys.argv[2]))
    out = Path(sys.argv[1])
    made, sums = run(out, ARM)
    evidence.write(out / "arm.json", "sim/arm_trial.py", made, arm=ARM, **{k: v for k, v in sums.items() if v is not None})


if __name__ == "__main__":
    main()
