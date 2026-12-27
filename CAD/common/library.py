"""Items more than one craft can use: what each is, never where it sits.

A project's catalogue (CAD/PROJECT/components.py) takes one with use(ID, where...), which adds where it sits in that craft
(bodies, within, runs_on, count, part, estimate) and records the id in "uses", so that a bill of materials can group the same item
across craft. What an item is (kind, title, ref, material) is fixed here: use() refuses to change it, so craft cannot drift apart.
An item only one craft has stays in that craft's catalogue. Estimates stay in each project's estimates.json, since they set that
project's design values.
"""

ABS = "ABS, printed solid"
IDENTITY = ("kind", "title", "ref", "files", "material")

LIBRARY = {
    # propulsion
    "motor-2207-2450": {"kind": "electrical", "title": "Brushless motor 2207, 2450 KV", "ref": "XILO Stealth 2207 2450KV"},
    "prop-d4-5": {"kind": "mechanical", "title": "Ducted propeller, 4 in", "ref": "Gemfan D4-5"},
    "esc-35a": {"kind": "electronic", "title": "ESC, single, 35 A, BLHeli_32 or AM32, PWM", "ref": None},
    "esc-capacitor": {"kind": "electrical", "title": "Capacitor, 470 µF 35 V, 10 × 20 mm", "ref": None},
    "battery-4s-1550": {"kind": "electrical", "title": "LiPo 4S 1550 mAh 130C", "ref": "Tattu R-Line V4 4S 1550"},
    "battery-ovonic-4s-1550": {"kind": "electrical", "title": "LiPo 4S 1550 mAh 100C, 72 × 37 × 35 mm", "ref": "Ovonic 4S 1550 mAh 100C"},
    "esc-lumenier-36a": {"kind": "electronic", "title": "ESC, single, 36 A, BLHeli_32, 2–6S", "ref": "Lumenier 36A, part 7847"},
    # avionics
    "raspberry-pi": {"kind": "electronic", "title": "Raspberry Pi", "ref": None},
    "navio2": {"kind": "electronic", "title": "Flight controller HAT", "ref": "Emlid Navio2"},
    "navio2-power-module": {"kind": "electrical", "title": "Power module with XT60 connectors", "ref": "Emlid Navio2 power module"},
    "rc-receiver": {"kind": "electronic", "title": "RC receiver", "ref": None},
    "flow-range-sensor": {"kind": "electronic", "title": "Optical flow and range sensor", "ref": "MicoAir MTF-01"},
    # software
    "arducopter": {"kind": "software", "title": "Flight control firmware", "ref": "ArduCopter 4.7.3"},
    "emlid-raspbian": {"kind": "software", "title": "Emlid Raspbian, the operating system for the Pi and Navio2", "ref": None},
}


def use(id, **where):
    """The library item `id` with where it sits in one craft: {**item, "uses": id, **where}."""
    if id not in LIBRARY:
        raise KeyError(f"{id!r} is not in CAD/common/library.py")
    if fixed := sorted(set(where) & set(IDENTITY)):
        raise ValueError(f"{id}: {', '.join(fixed)} is set by the library; a craft says only where the item sits")
    return {**LIBRARY[id], "uses": id, **where}
