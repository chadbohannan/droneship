"""Tests of cadcheck.py on simple solids whose answers are known. Run: python3 -m unittest test_cadcheck (needs SolidCraft)."""
import json
import math
import tempfile
import unittest
from pathlib import Path

import cadcheck as cad
from cadcheck import box, cmd, pin

PLATE = [box((0, 20), (0, 20), (0, 5), body_name="plate"), pin(2, 10, 10, (-1, 6), operation="cut", targets=["plate"])]
PEG = [pin(1.5, 10, 10, (0, 5), body_name="peg")]


@unittest.skipUnless(cad.CLI, "SolidCraft is not installed")
class Checks(unittest.TestCase):
    def test_volume_fit_and_gap(self):
        v = cad.volumes(PLATE + PEG, ["plate", "peg"])
        self.assertAlmostEqual(v["plate"], 2000 - math.pi * 4 * 5, places=3)
        self.assertEqual(cad.overlaps(PLATE + PEG, ["plate"], ["peg"]), [])
        self.assertAlmostEqual(cad.gaps(PLATE + PEG, ["peg"], ["plate"])["peg"], 0.5, places=4)
        fat = [pin(3, 10, 10, (0, 5), body_name="peg")]
        self.assertAlmostEqual(cad.total(cad.overlaps(PLATE + fat, ["plate", "peg"])), math.pi * (9 - 4) * 5, places=3)

    def test_a_lost_body_stops_the_check(self):
        with self.assertRaisesRegex(SystemExit, "in pieces or missing"):
            cad.volumes(PLATE, ["plate", "peg"])

    def test_access(self):
        st = cad.access(PLATE + PEG, [("from above", [pin(1.5, 10, 10, (0, 40))], ["plate"]), ("from the side", [box((-30, 10), (9, 11), (1, 3))], ["plate"])])
        self.assertEqual([(s["overlap_mm3"] > 1, s["hits"]) for s in st], [(False, []), (True, ["plate"])])
        self.assertEqual(cad.blocked(st), 1)

    def test_first_contact(self):
        slide = lambda x: [[1, 0, 0, x], [0, 1, 0, 0], [0, 0, 1, 0]]  # noqa: E731
        with cad.Moving([box((30, 40), (0, 20), (0, 5), body_name="wall")], slide) as m:
            at = cad.first_contact(lambda x: cad.total(m.overlaps("plate", PLATE, x, ["wall"])), 0, 15)
            self.assertAlmostEqual(at, 10, delta=0.06)
            for lo, hi, gives in ((0, 5, 5), (12, 15, 12)):  # never, and from the start
                self.assertEqual(cad.first_contact(lambda x: cad.total(m.overlaps("plate", PLATE, x, ["wall"])), lo, hi), gives)

    def test_names_leave_out_joined_bodies(self):
        self.assertEqual(cad.names(PLATE + PEG + [cmd("solid.combine", target="plate", tools=["peg"], operation="join")]), ["plate"])

    def test_figure_names_its_design(self):
        with tempfile.TemporaryDirectory() as t:
            cad.figure(f"{t}/cut.png", PLATE, "right", keep=((-100, 10), (-100, 100), (-100, 100)))
            side = json.loads(Path(f"{t}/cut.png.json").read_text())
            self.assertTrue(Path(f"{t}/cut.png").stat().st_size and "report/test_cadcheck.py" in side["inputs"])
        half = cad.volumes(cad.cut_open(PLATE, ((-100, 10), (-100, 100), (-100, 100))))["plate"]
        self.assertAlmostEqual(half, (2000 - math.pi * 4 * 5) / 2, places=3)


if __name__ == "__main__":
    unittest.main()
