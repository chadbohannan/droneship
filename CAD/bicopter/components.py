"""Every item of the bicopter, hardware and software: what each is, and where it sits in the craft.

  components.py           list each item with its count in the craft and the git commit of each project file, then any problem; exits 1 if any

Each entry of CATALOGUE is one kind of item. Its keys (report/catalogue.py checks them, and KINDS there says which answers each kind
may give):
  kind      printed | stock | mechanical | electrical | electronic | fastener | software
  title     what it is, in words
  what it is, one of:
    ref       made outside the project: manufacturer and part number, material, or software name and version; None while not chosen
    files     made by the project: repository paths, each listed with the git commit that last changed it
  where it sits, one of:
    bodies    pieces drawn in `part` (params.PARTS), one string per piece in each placement; "a+b" is one piece split into bodies to weigh it
    within    the body or bodies whose mass already includes it, with `count` in each
    runs_on   software: the item it is loaded onto, None while not decided; `count` on each, 1 if not given
  print     printed items: their entry in params.PRINTS, whose script must be among their files
  material  printed items: what they are printed in
  cut       stock items: what is cut, in words
  estimate  the id in estimates.json that its mass rests on

How the craft's parts (the store's parts, one folder each) nest is in their workflow.json: "children" names the parts each holds, and
the one part no other holds is the whole craft. Every part an item sits in must be held. A part with a drawn item names a view of
itself in its workflow.json; one with two or more, or with parts under it, an exploded one.

An item made with use(ID, ...) comes from CAD/common/library.py, which fixes what it is; this file adds only where it sits.

Masses stay in the CAD bodies (params.STANDINS and the printed volumes): this file says what the bodies are.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "common"))
from library import ABS, LIBRARY, use  # noqa: E402  items shared with other craft
CAD = "CAD/bicopter/"
CATALOGUE = {
    # printed: the generator and the script it writes
    "pod": {"kind": "printed", "title": "Rotor pod: duct, motor beam, printed tilt shaft", "files": [CAD + "tilt-pod/pod.py", CAD + "tilt-pod/print.json"],
            "part": "tilt-pod", "bodies": ["shroud+beam+boss"], "print": "pod", "material": ABS},
    "bulkhead": {"kind": "printed", "title": "Bulkhead with the tilt boss and leg columns; the left is the right mirrored",
                 "files": [CAD + "boom/bulkhead.py", CAD + "boom/print.json"], "part": "boom", "bodies": ["bulkhead_r", "bulkhead_l"],
                 "print": "bulkhead", "material": ABS},
    "tray": {"kind": "printed", "title": "Enclosure, structural lid and floor", "files": [CAD + "tray/tray.py", CAD + "tray/tray.json"],
             "part": "tray", "bodies": ["tray"], "print": "tray", "material": ABS},
    "bay-floor": {"kind": "printed", "title": "Battery bay floor", "files": [CAD + "battery-rail/bay.py", CAD + "battery-rail/bay.json"],
                  "part": "battery-rail", "bodies": ["floor"], "print": "bay floor", "material": ABS},
    "bay-web": {"kind": "printed", "title": "Battery bay fore web", "files": [CAD + "battery-rail/bay.py", CAD + "battery-rail/bay.json"],
                "part": "battery-rail", "bodies": ["web_f"], "print": "bay web", "material": ABS},
    # cut from stock
    "tie-tube": {"kind": "stock", "title": "Tie tube through the bulkhead tops", "ref": "Glass-fibre tube, 10 mm outside, 1 mm wall",
                 "part": "boom", "bodies": ["boom"], "cut": "one length, bulkhead outer face to outer face (params.BOOM_LENGTH)",
                 "estimate": "structure-mass"},
    "foot-wire": {"kind": "stock", "title": "Landing foot", "ref": "Music wire, ASTM A228, 2.5 mm", "part": "gear",
                  "bodies": ["foot_fr+foot_fr_stem", "foot_ar+foot_ar_stem", "foot_fl+foot_fl_stem", "foot_al+foot_al_stem"],
                  "cut": "a 60 mm 90° arc and the 21 mm stem in its socket (params.GEAR)"},
    # bought: propulsion
    "motor": use("motor-2207-2450", part="tilt-pod", bodies=["motor_prop"], estimate="motor-prop-mass"),
    "propeller": use("prop-d4-5", within="motor_prop", count=1, estimate="motor-prop-mass"),
    "esc": use("esc-lumenier-36a", part="boom", bodies=["esc_r", "esc_l"], estimate="esc-mass"),
    "esc-capacitor": use("esc-capacitor", within=["esc_r", "esc_l"], count=1, estimate="esc-mass"),
    "motor-screw": {"kind": "fastener", "title": "Screw M3, motor to beam", "ref": None, "within": "beam", "count": 4},
    # bought: tilt drive
    "servo": {"kind": "electrical", "title": "Servo, 9 g class, metal gear", "ref": "KST X08H Plus", "part": "tilt-joint",
              "bodies": ["servo+servo_motor"], "estimate": "servo-mass"},
    "servo-screw": {"kind": "fastener", "title": "Screw, servo ears to bulkhead", "ref": None, "within": "servo", "count": 2},
    "horn": {"kind": "mechanical", "title": "Servo disc horn", "ref": "KST X08 disc horn", "part": "tilt-joint", "bodies": ["horn"]},
    "horn-screw": {"kind": "fastener", "title": "Screw, horn to the printed shaft's end", "ref": None, "within": "horn", "count": 2},
    "bearing": {"kind": "mechanical", "title": "Ball bearing 12 × 18 × 4, shielded", "ref": "6701ZZ", "part": "tilt-joint",
                "bodies": ["bearing_in", "bearing_out"], "estimate": "joint-parts-mass"},
    # bought: frame hardware
    "frame-hardware": {"kind": "fastener", "title": "Bolts M2–M2.5 and heat-set inserts: housings, servos, tray, floor, bars", "ref": None,
                       "within": ["hardware_r", "hardware_l"], "count": 8, "estimate": "structure-mass"},
    # bought: avionics and power
    "computer": use("raspberry-pi", part="tray", bodies=["pi_navio"], estimate="electronics-mass"),
    "navio2": use("navio2", within="pi_navio", count=1, estimate="electronics-mass"),
    "power-module": use("navio2-power-module", part="tray", bodies=["power_wiring"], estimate="wiring-mass"),
    "esc-lead": {"kind": "electrical", "title": "Lead, 18 AWG silicone, 0.18 m", "ref": None, "within": "power_wiring", "count": 4,
                 "estimate": "wiring-mass"},
    "servo-regulator": {"kind": "electronic", "title": "Regulator 4S to 8.2 V, 3.3 A", "ref": "Pololu D30V33MAS", "within": "power_wiring",
                        "count": 1, "estimate": "wiring-mass"},
    "wiring-sundries": {"kind": "electrical", "title": "Signal leads, solder, sleeves and ties", "ref": None, "within": "power_wiring",
                        "count": 1, "estimate": "wiring-mass"},
    "receiver": use("rc-receiver", part="tray", bodies=["receiver"], estimate="receiver-mass"),
    "position-sensor": use("flow-range-sensor", part="battery-rail", bodies=["position_sensor"], estimate="position-sensor-mass"),
    "battery": use("battery-ovonic-4s-1550", part="battery-rail", bodies=["battery"], estimate="battery-mass"),
    # software
    "ardupilot": use("arducopter", runs_on="computer"),
    "os": use("emlid-raspbian", runs_on="computer"),
    "esc-firmware": {"kind": "software", "title": "ESC firmware, PWM input", "ref": None, "runs_on": "esc"},
    "flight-parameters": {"kind": "software", "title": "ArduCopter parameters: the bicopter frame (FRAME_CLASS 10), then the tune (params.TUNE_AP), as flights.py writes them",
                          "files": ["sim/bicopter/bicopter.parm", CAD + "params.py", "sim/bicopter/flights.py"], "runs_on": "computer"},
    "balloon-controller": {"kind": "software", "title": "Hold and landing controller under the balloon (gains params.TUNE_HOLD, TUNE_LAND)",
                           "files": ["sim/bicopter/balloon_control.py", "sim/bicopter/balloon_loss.py"], "runs_on": None},
}


def main():
    here = Path(__file__).resolve().parent
    repo = here.parents[1]
    sys.path[:0] = [str(here), str(here / "airframe")]
    sys.path.append(str(repo / "report"))
    import cadcheck as cad
    import catalogue as K
    import check as C
    import params as P
    bodies = {p: [b["name"] for b in cad.run(json.loads(f.read_text()), "eval")["bodies"]] for p, f in C.part_files().items()}
    estimates = {e["id"] for e in json.loads((here / "estimates.json").read_text())["estimates"]}
    refs = K.git_refs(repo, sorted({f for e in CATALOGUE.values() for f in e.get("files", ())}))
    for k, n in K.catalogue_counts(CATALOGUE, bodies, P.PLACEMENTS).items():
        e = CATALOGUE[k]
        what = (e["ref"] or "(not chosen)") if "ref" in e else ""
        where = f"on {e['runs_on'] or '(not decided)'}" if "runs_on" in e else ""
        print(f"{n:3d}  {k:18s} {e['kind']:10s} {what:44s} {e['title']} {where}".rstrip())
        for f in e.get("files", ()):
            c, changed = refs[f]
            print(f"{'':34s}{f} @ {c or 'untracked'}{' (changed since)' if changed and c else ''}")
    problems = K.catalogue_problems(CATALOGUE, bodies, P.PRINTS, estimates, K.tracked(repo), LIBRARY)
    workflows = {d.name: json.loads((d / "workflow.json").read_text()) for d in here.iterdir() if (d / "workflow.json").is_file()}
    try:
        tree = K.tree_from_workflows(workflows)
        problems += K.assembly_problems(tree, CATALOGUE, list(workflows)) + K.view_problems(tree, CATALOGUE, workflows) + K.aero_problems(workflows)
    except ValueError as e:
        problems.append(str(e))
    for p in problems:
        print("problem:", p)
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
