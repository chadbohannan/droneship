"""Tests of cadcheck.py on simple solids whose answers are known. Run: python3 -m unittest test_cadcheck (needs SolidCraft)."""
import json
import math
import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("DRONESHIP_JOBS", "local")   # SolidCraft runs here, not through a store server (jobs.py) these tests have none of

import cadcheck as cad  # noqa: E402
from cadcheck import box, cmd, pin  # noqa: E402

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


    def test_exploded_view_is_labelled_on_each_part(self):
        moved = cad.exploded(PLATE + PEG, {"peg": 40.0}, axis=2)
        self.assertAlmostEqual(cad.volumes(moved + [box((-100, 100), (-100, 100), (20, 100), operation="cut", targets=["plate"])])["plate"],
                               2000 - math.pi * 4 * 5, places=3)  # the plate stayed; the peg left it
        with tempfile.TemporaryDirectory() as t:
            script = Path(t) / "s.json"
            script.write_text(json.dumps(moved))
            at = cad.anchors(script, ["plate", "peg"], "front", (1200, 900))
            self.assertEqual(set(at), {"plate", "peg"})
            self.assertLess(at["peg"][1], at["plate"][1])   # the raised peg is drawn above the plate
            cad.labelled(f"{t}/x.png", moved, "front", {"plate": "base plate", "peg": None})
            self.assertEqual(json.loads(Path(f"{t}/x.png.json").read_text())["labels"], ["plate"])   # the peg was left unlabelled


def cuboid(lo, hi):
    """A box's twelve triangles, wound outward."""
    import numpy as np
    (x0, y0, z0), (x1, y1, z1) = lo, hi
    v = np.array([[x, y, z] for x in (x0, x1) for y in (y0, y1) for z in (z0, z1)], float)
    quads = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    return np.array([v[[a, b, c]] for a, b, c, d in quads] + [v[[a, c, d]] for a, b, c, d in quads])


class Counts(unittest.TestCase):
    def test_counts_each_thing_once_and_every_step(self):
        steps = [{"step": "press", "overlap_mm3": 0, "hits": []}, {"step": "screw", "overlap_mm3": 0, "hits": []}]
        self.assertEqual(cad.counts(["block", "screw_0", "screw_1", "block"], steps), {"part_count": 3, "step_count": 2})


class Printable(unittest.TestCase):
    """report/printable.py on meshes made here: no SolidCraft needed."""

    def test_a_ledge_is_overhang_and_a_second_piece(self):
        import numpy as np
        import printable as pr
        t = np.concatenate([cuboid((0, 0, 0), (10, 10, 10)), cuboid((0, 0, 20), (30, 10, 22))])
        m = pr.measure(t)
        self.assertEqual(m["pieces"], 2)
        self.assertAlmostEqual(m["overhang_flat_mm2"], 300.0)
        self.assertAlmostEqual(m["overhang_patch_mm2"], 300.0)
        self.assertAlmostEqual(pr.measure(cuboid((0, 0, 0), (10, 10, 10)))["overhang_mm2"], 0.0)

    def test_turning_the_part_moves_the_overhang(self):
        import numpy as np
        import printable as pr
        cup = np.concatenate([cuboid((0, 0, 0), (20, 20, 2)), cuboid((0, 0, 0), (2, 20, 12))])
        self.assertAlmostEqual(pr.overhang(pr.turn(cup, (0, 0, -1)))[0], 0.0)
        self.assertGreater(pr.overhang(pr.turn(cup, (0, 0, 1)))[0], 300.0)
        self.assertEqual(min(pr.best_down(cup), key=pr.best_down(cup).get), "-z")

    def test_a_long_part_fits_turned_on_the_bed_until_it_cannot(self):
        import printable as pr
        m = pr.measure(cuboid((0, 0, 0), (250, 10, 5)))
        self.assertTrue(m["fits"])
        self.assertEqual(m["turn_deg"], 45)
        self.assertFalse(pr.measure(cuboid((0, 0, 0), (320, 10, 5)))["fits"])
        self.assertFalse(pr.measure(cuboid((0, 0, 0), (10, 10, 260)))["fits"])

    def test_wall_thickness_and_thin_area(self):
        import printable as pr
        self.assertAlmostEqual(pr.measure(cuboid((0, 0, 0), (40, 40, 1.5)))["wall_min_mm"], 1.5, places=3)
        thin = pr.measure(cuboid((0, 0, 0), (40, 40, 0.5)))
        self.assertGreater(thin["thin_mm2"], 2 * 40 * 40 * 0.9)
        self.assertEqual(pr.measure(cuboid((0, 0, 0), (40, 40, 1.5)))["thin_mm2"], 0.0)

    def test_stl_is_read_back(self):
        import numpy as np
        import printable as pr
        t = cuboid((0, 0, 0), (1, 2, 3)).astype(np.float32)
        rec = np.zeros(len(t), np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")]))
        rec["v"] = t
        data = bytes(80) + np.uint32(len(t)).tobytes() + rec.tobytes()
        self.assertTrue(np.allclose(pr.read_stl(data), t))


class Catalogue(unittest.TestCase):
    """report/catalogue.py: each item says what it is and where it sits, once each; every body is accounted for; counts follow placement."""
    BODIES = {"pod": ["shroud", "beam", "motor", "esc"], "boom": ["bulkhead_r", "bulkhead_l", "hardware_r"]}
    PLACE = {"pod": [("pod_r", 0), ("pod_l", 180)], "boom": [("boom", 0)]}
    PRINTS = {"pod": ("pod/print.json", "pod"), "bulkhead": ("boom/print.json", "bulkhead_r")}
    TRACKED = {"CAD/x/pod/pod.py", "CAD/x/pod/print.json", "CAD/x/boom/print.json", "sim/tune.parm"}

    def good(self):
        return {"pod": {"kind": "printed", "files": ["CAD/x/pod/pod.py", "CAD/x/pod/print.json"], "part": "pod", "bodies": ["shroud+beam"],
                        "print": "pod", "material": "ABS"},
                "bulkhead": {"kind": "printed", "files": ["CAD/x/boom/print.json"], "part": "boom", "bodies": ["bulkhead_r", "bulkhead_l"],
                             "print": "bulkhead", "material": "ABS"},
                "motor": {"kind": "electrical", "ref": "M 2207", "part": "pod", "bodies": ["motor"], "estimate": "motor-mass"},
                "esc": {"kind": "electronic", "ref": None, "part": "pod", "bodies": ["esc"]},
                "screw": {"kind": "fastener", "ref": None, "within": "beam", "count": 4},
                "bolt": {"kind": "fastener", "ref": None, "within": ["hardware_r"], "count": 8},
                "firmware": {"kind": "software", "ref": "ArduCopter 4.7.3", "runs_on": "motor"},
                "esc-firmware": {"kind": "software", "ref": None, "runs_on": "esc"},
                "tune": {"kind": "software", "files": ["sim/tune.parm"], "runs_on": None}}

    def problems(self, change=lambda c: None, prints=PRINTS):
        import catalogue as K
        cat = self.good()
        change(cat)
        return K.catalogue_problems(cat, self.BODIES, prints, {"motor-mass"}, self.TRACKED)

    def test_the_assembly_tree_has_one_root_each_part_once_and_every_part_an_item_sits_in(self):
        import catalogue as K
        tree = {"frame": {"boom": {"pod": {}}, "control": {}}}
        folders = ["frame", "boom", "pod", "control"]
        self.assertEqual(K.assembly_problems(tree, self.good(), folders), [])
        self.assertEqual(K.tree_parts(tree), [("frame", ()), ("boom", ("frame",)), ("pod", ("frame", "boom")), ("control", ("frame",))])
        self.assertEqual(K.assembly_problems({"a": {}, "b": {}}, {}, ["a", "b"]), ["children: no part's workflow names children, or more than one part is a root; one part, the whole craft, holds the rest"])
        self.assertEqual(K.assembly_problems({"frame": {"boom": {}, "pod": {"boom": {}}}}, self.good(), folders),
                         ["children: boom is held by 2 parts"])
        self.assertEqual(K.assembly_problems({"frame": {"boom": {}, "pod": {}, "wing": {}}}, self.good(), folders),
                         ["children: wing is not a part folder with a workflow.json"])
        self.assertEqual(K.assembly_problems({"frame": {"boom": {}}}, self.good(), folders),
                         [f"{k}: part 'pod' is in no part's children" for k in ("pod", "motor", "esc")])

    def test_the_tree_comes_from_the_workflows_children_and_aero_parts_run_foam(self):
        import catalogue as K
        workflows = {"frame": {"children": ["boom", "pod"]}, "boom": {}, "pod": {"children": ["prop"]}, "prop": {}}
        self.assertEqual(K.tree_from_workflows(workflows), {"frame": {"boom": {}, "pod": {"prop": {}}}})
        self.assertEqual(K.tree_from_workflows({"a": {}, "b": {}}), {})
        with self.assertRaisesRegex(ValueError, "more than one root"):
            K.tree_from_workflows({"a": {"children": ["x"]}, "b": {"children": ["y"]}})
        with self.assertRaisesRegex(ValueError, "contains itself"):
            K.tree_from_workflows({"r": {"children": ["a"]}, "a": {"children": ["b"]}, "b": {"children": ["a"]}})
        self.assertEqual(K.aero_problems({"pod": {"aero": True, "steps": ["python3 sim/flow3d.py figures x"]}, "boom": {"steps": []}}),
                         ["pod: is aerodynamic (\"aero\": true) but its workflow.json runs no OpenFOAM analysis (a step running sim/foam.py, "
                          "sim/flow3d.py or sim/run.py, writing a result a criterion reads)"])          # drawing only does not count
        self.assertEqual(K.aero_problems({"pod": {"aero": True, "steps": ["python3 sim/run.py configs/duct.json --out x.json"]}}), [])

    def test_a_part_with_several_items_or_parts_under_it_names_an_exploded_view(self):
        import catalogue as K
        tree = {"frame": {"boom": {"pod": {}}}}
        own, both = {"views": [{"path": "f/pod.png"}]}, {"views": [{"path": "f/pod.png"}, {"path": "f/pod_exploded.png"}]}
        workflows = {"pod": both, "boom": both, "frame": {"views": [{"path": "f/frame_exploded.png"}]}}
        self.assertEqual(K.view_problems(tree, self.good(), workflows), [])
        self.assertEqual(K.view_problems(tree, self.good(), {**workflows, "pod": own}),          # motor, esc, the printed pod
                         ["pod: holds 3 items and 0 parts, but its workflow.json names no exploded view"])
        self.assertEqual(K.view_problems(tree, self.good(), {**workflows, "frame": {}}),         # no items, but parts under it
                         ["frame: its workflow.json names no view of the part itself",
                          "frame: holds 0 items and 1 parts, but its workflow.json names no exploded view"])
        one = {"pod": {"kind": "printed", "files": [], "part": "pod", "bodies": ["shroud"]}}
        self.assertEqual(K.view_problems({"pod": {}}, one, {"pod": own}), [])                # one item: its own view is enough

    def test_an_exploded_view_moves_each_group_clear_of_those_placed_before(self):
        import exploded
        bx = {"base": ([0, 0, 0], [10, 10, 2]), "lid": ([0, 0, 2], [10, 10, 4]), "cap": ([4, 4, 4], [6, 6, 5]), "side": ([9, 4, 1], [11, 6, 3])}
        moves = dict((tuple(bs), t) for bs, t in exploded.shifts(bx, [("base", ["base"], None), ("lid", ["lid"], "+z"),
                                                                      ("cap", ["cap"], "+z"), ("side", ["side"], "+x")], gap=1))
        self.assertEqual(moves[("base",)], [0, 0, -2])                   # its own way, down: below the side block's bottom by the gap
        self.assertEqual(moves[("lid",)], [0, 0, 4])                     # up past the cap above it, by the gap
        self.assertEqual(moves[("cap",)], [0, 0, 5])                     # stacks above the lid where it now is
        self.assertEqual(moves[("side",)], [2, 0, 0])
        self.assertEqual(exploded.direction(([4, 4, 8], [6, 6, 10]), ([0, 0, 0], [10, 10, 10])), "+z")

    def test_a_complete_catalogue_has_no_problems_and_counts_by_where_each_item_sits(self):
        import catalogue as K
        self.assertEqual(self.problems(), [])
        self.assertEqual(K.catalogue_counts(self.good(), self.BODIES, self.PLACE),
                         {"pod": 2, "bulkhead": 2, "motor": 2, "esc": 2, "screw": 8, "bolt": 8, "firmware": 2, "esc-firmware": 2, "tune": 1})

    def test_each_gap_is_named(self):
        for change, said in (
                (lambda c: c.pop("motor"), "body 'motor' of pod is not in the catalogue"),
                (lambda c: c.pop("bolt"), "body 'hardware_r' of boom is not in the catalogue"),
                (lambda c: c.update(extra={"kind": "mechanical", "ref": None, "part": "pod", "bodies": ["beam"]}),
                 "body 'beam' of pod is drawn for both pod and extra"),
                (lambda c: c["motor"].update(part="boom"), "motor: body 'motor' is not in boom"),
                (lambda c: c["screw"].update(within="axle"), "screw: within body 'axle', which no part has"),
                (lambda c: c["screw"].pop("count"), "screw: within needs a whole count"),
                (lambda c: c["motor"].update(estimate="motor-weight"), "motor: estimate 'motor-weight' is not in estimates.json"),
                (lambda c: c["pod"].pop("material"), "pod: printed items name their material"),
                (lambda c: c["pod"].update(print="shell"), "pod: print 'shell' is not in PRINTS"),
                (lambda c: c["pod"].update(files=["CAD/x/pod/pod.py"]), "pod: its files leave out pod/print.json, the script PRINTS prints"),
                (lambda c: c["tune"].update(files=["sim/other.parm"]), "tune: file 'sim/other.parm' is not tracked by git"),
                (lambda c: c["firmware"].update(runs_on="tune"), "firmware: runs on 'tune', which is no hardware item"),
                (lambda c: c["firmware"].update(runs_on="computer"), "firmware: runs on 'computer', which is no hardware item"),
                (lambda c: c["firmware"].update(count=1.5), "firmware: runs_on needs a whole count"),
                (lambda c: c["motor"].update(kind="motorish"), "motor: kind 'motorish' is none of printed, stock, software, "
                 "mechanical, electrical, electronic, fastener")):
            with self.subTest(said):
                self.assertIn(said, self.problems(change))
        self.assertIn("PRINTS 'block' is made by no printed item of the catalogue",
                      self.problems(prints={**self.PRINTS, "block": ("joint/block.json", "joint_block")}))

    def test_each_kind_gives_one_answer_it_allows_to_each_question(self):
        for change, said in (
                (lambda c: c["motor"].pop("ref"), "motor: electrical items say what they are by one of ref"),
                (lambda c: c["motor"].update(files=["CAD/x/pod/pod.py"]), "motor: electrical items say what they are by one of ref"),
                (lambda c: c["pod"].update(ref="ABS"), "pod: printed items say what they are by one of files"),
                (lambda c: c["motor"].update(within="beam", count=1), "motor: electrical items say where they sit by one of bodies or within"),
                (lambda c: c["firmware"].pop("runs_on"), "firmware: software items say where they sit by one of runs_on"),
                (lambda c: c["tune"].update(ref="1"), "tune: software items say what they are by one of ref or files"),
                (lambda c: c["screw"].update(runs_on="esc"), "screw: fastener items say where they sit by one of bodies or within")):
            with self.subTest(said):
                self.assertIn(said, self.problems(change))

    def test_a_shared_item_keeps_what_it_is_from_the_library_and_each_craft_says_where(self):
        import catalogue as K
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "CAD/common"))
        import library as L
        lib = {"m": {"kind": "electrical", "title": "Motor", "ref": "M 2207"}}
        here = L.use("motor-2207-2450", part="pod", bodies=["motor"])
        self.assertEqual((here["uses"], here["ref"], here["bodies"]), ("motor-2207-2450", L.LIBRARY["motor-2207-2450"]["ref"], ["motor"]))
        with self.assertRaises(ValueError):
            L.use("motor-2207-2450", ref="other", part="pod", bodies=["motor"])   # a craft cannot redefine a shared item
        with self.assertRaises(KeyError):
            L.use("no-such-item", within="beam", count=1)
        ok = {**self.good(), "motor": {**lib["m"], "uses": "m", "part": "pod", "bodies": ["motor"]}}
        self.assertEqual(K.catalogue_problems(ok, self.BODIES, self.PRINTS, None, self.TRACKED, lib), [])
        ok["motor"]["ref"] = "M 2306"                                   # edited by hand after use()
        self.assertIn("motor: ref differs from the shared library's m", K.catalogue_problems(ok, self.BODIES, self.PRINTS, None, None, lib))
        ok["motor"]["uses"] = "gone"
        self.assertIn("motor: uses 'gone', which the shared library does not have", K.catalogue_problems(ok, self.BODIES, None, None, None, lib))

    def test_a_project_file_is_referenced_by_its_last_commit_and_marked_when_changed(self):
        import subprocess
        import catalogue as K
        with tempfile.TemporaryDirectory() as d:
            git = lambda *a: subprocess.run(["git", "-C", d, "-c", "user.name=t", "-c", "user.email=t@t", *a], check=True, capture_output=True)  # noqa: E731
            git("init", "-q")
            Path(d, "tune.parm").write_text("A 1\n")
            git("add", "tune.parm")
            git("commit", "-qm", "tune")
            head = K.git(d, "rev-parse", "--short", "HEAD")
            Path(d, "new.parm").write_text("B 1\n")
            self.assertEqual(K.git_refs(d, ["tune.parm", "new.parm"]), {"tune.parm": (head, False), "new.parm": (None, True)})
            self.assertEqual(K.tracked(d), {"tune.parm"})
            Path(d, "tune.parm").write_text("A 2\n")
            self.assertEqual(K.git_refs(d, ["tune.parm"]), {"tune.parm": (head, True)})


if __name__ == "__main__":
    unittest.main()


@unittest.skipUnless(cad.CLI and __import__("shutil").which("ccx") and __import__("shutil").which("gmsh"), "needs SolidCraft, CalculiX and Gmsh")
class UnitLoadSolves(unittest.TestCase):
    """fea.solve keeps each case's unit-load fields by its input deck: a trial that only changes how large the loads are solves nothing."""

    def test_a_larger_load_is_scaled_from_the_kept_solve(self):
        import importlib
        import sys
        import unittest.mock
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "CAD/bicopter"))
        bar = [box((0, 40), (0, 6), (0, 6), body_name="bar")]
        held = [{"axis": "x", "cylinder": [3, 3, 20], "along": [-0.01, 0.3]}]
        load = lambda n: {"tip": [{"nodes": [{"axis": "x", "cylinder": [3, 3, 20], "along": [39.7, 40.01]}], "force_N": [0, 0, n]}]}  # noqa: E731
        with tempfile.TemporaryDirectory() as cache, unittest.mock.patch.dict(os.environ, {"DRONESHIP_CACHE": cache}):
            os.environ.pop("DRONESHIP_TRIAL", None)
            import fea
            fea = importlib.reload(fea)
            real = fea.solve(bar, load(10.0), 2.0, held)["tip"]          # the real run: solved, twice
            kept = list(Path(cache, "solve").glob("*.npz"))
            self.assertEqual(len(kept), 1)
            os.environ["DRONESHIP_TRIAL"] = "1"
            try:
                fea = importlib.reload(fea)
                calls = []
                with unittest.mock.patch.object(fea.jobs, "run", side_effect=lambda *a, **k: calls.append(a)):
                    trial = fea.solve(bar, load(25.0), 2.0, held)["tip"]  # 2.5 times the load: no solve
                self.assertEqual(calls, [])
                self.assertAlmostEqual(float(trial["vm"].max()), 2.5 * float(real["vm"].max()), delta=1e-4 * float(real["vm"].max()))
                self.assertAlmostEqual(float(trial["load_f"].sum()), 25.0, places=6)
                with unittest.mock.patch.object(fea.jobs, "run", side_effect=lambda *a, **k: calls.append(a) or (_ for _ in ()).throw(RuntimeError("solved"))):
                    with self.assertRaisesRegex(RuntimeError, "solved"):
                        fea.solve(bar, {"tip": [{**load(10.0)["tip"][0], "force_N": [0, 10.0, 0]}]}, 2.0, held)   # another direction: solved
            finally:
                os.environ.pop("DRONESHIP_TRIAL", None)
                importlib.reload(fea)
