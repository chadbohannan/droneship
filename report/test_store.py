"""Tests of the store's iteration loop: what carries from one iteration to the next, source snapshots and
comparison. Run: python3 -m unittest test_store (needs no CAD or solver tools)."""
import datetime
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import compose
import estimates
import sources
import store
import trials
import web

CRITERIA = {"intent": "lighter", "hypothesis": "it is lighter", "criteria": [
    {"id": "C1", "text": "Mass", "value": "results/m.json:mass_g", "op": "<=", "limit": 580, "limit_text": "≤ 580 g",
     "unit": "g", "fmt": ".1f", "basis": "R0"},
    {"id": "C2", "text": "Gap", "value": "results/m.json:gap_mm", "op": ">=", "limit": 2, "limit_text": "≥ 2 mm",
     "unit": "mm", "fmt": ".1f", "basis": "R9"}]}


class Loop(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name).resolve()
        self.repo = root / "repo"
        saved = (store.ROOT, store.DB, store.OBJECTS, store.REPO, sources.REPO)
        self.addCleanup(lambda: (setattr(store, "ROOT", saved[0]), setattr(store, "DB", saved[1]),
                                 setattr(store, "OBJECTS", saved[2]), setattr(store, "REPO", saved[3]),
                                 setattr(sources, "REPO", saved[4])))
        store.ROOT, store.DB, store.OBJECTS = root / "store", root / "store/d.db", root / "store/objects"
        store.REPO = sources.REPO = self.repo
        self.write("CAD/craft/params.py", "limit = 580.0\nB = {'tray': {'gps': (20.0, [0, 0, 70])}}\n")
        self.write("CAD/craft/gen.py", "import json\nimport params\nfrom duct import V3\n")
        self.write("CAD/quad/duct.py", "V3 = 1\n")
        self.write("CAD/quad/unrelated.py", "x = 1\n")
        (self.repo / "CAD/craft/airframe").mkdir()
        store.ROOT.mkdir()
        self.db = store.connect()
        self.addCleanup(self.db.close)

    def write(self, path, text):
        (self.repo / path).parent.mkdir(parents=True, exist_ok=True)
        (self.repo / path).write_text(text)

    def new(self, part="airframe", **kw):
        return store.new_iteration(self.db, "craft", part, **kw)

    def tick(self):
        """A later time at each call: results a second apart, as real runs are."""
        self.seconds = getattr(self, "seconds", 0) + 1
        return (datetime.datetime.now().astimezone() + datetime.timedelta(seconds=self.seconds)).isoformat(timespec="seconds")

    def results(self, it, created=None, **values):
        f = store.workspace(it) / "results/m.json"
        f.parent.mkdir(parents=True, exist_ok=True)
        inputs = {p: store.sha(self.repo / p) for p in ("CAD/craft/params.py", "CAD/craft/gen.py")}
        f.write_text(json.dumps({"tool": "t", "created": created or self.tick(), "inputs": inputs, **values}))
        store.sync(self.db, it)

    def done(self, mass=577.0, gap=3.0, **kw):
        """An iteration with locked criteria, results and everything a report needs."""
        it = self.new(**kw)
        store.set_criteria(self.db, it, json.dumps(CRITERIA))
        store.lock_criteria(self.db, it)
        self.results(it, mass_g=mass, gap_mm=gap)
        store.set_meta(self.db, it, {"title": "t", "subject": "s", "prepared_by": "p", "summary": "s"})
        store.add_block(self.db, it, "assumptions", {"items": [
            {"quantity": "Servo mass", "value": "15 g", "status": "estimate", "source": "guess"},
            {"quantity": "Prop mass", "value": "5.5 g", "status": "measured", "source": "scale"}]})
        return store.find(self.db, store.address(it))

    def review(self, it, decision, kind="human", **doc):
        store.add_review(self.db, it, {"decision": decision, **doc}, kind=kind)

    # ---------------------------------------------------------------- carrying forward

    def test_no_criteria_is_inconclusive(self):
        self.assertEqual(compose.verdict([]), "inconclusive")
        self.assertEqual(store.show(self.db, store.address(self.new()))["verdict"], "inconclusive")

    def test_child_shows_what_the_parent_left(self):
        a = self.done(mass=590.0)
        self.review(a, "revise", changes="move the servo inboard")
        self.review(a, "accept", kind="agent")
        up = store.show(self.db, store.address(self.new()))["from_parent"]
        self.assertEqual(up["iteration"], "craft/airframe/1")
        self.assertEqual([(r["kind"], r["decision"]) for r in up["reviews"]], [("human", "revise"), ("agent", "accept")])
        self.assertEqual(up["reviews"][0]["changes"], "move the servo inboard")
        self.assertEqual([c["id"] for c in up["unmet_criteria"]], ["C1"])
        self.assertEqual([e["quantity"] for e in up["open_estimates"]], ["Servo mass"])

    def test_measured_estimate_is_no_longer_open(self):
        self.done()
        b = self.new()
        store.add_block(self.db, b, "assumptions", {"items": [
            {"quantity": "Servo mass", "value": "14 g", "status": "measured", "source": "scale"}]})
        self.assertEqual(store.carried(self.db, b)["open_estimates"], [])

    def test_child_starts_with_source_parts_and_draft_criteria(self):
        joint = self.done(part="joint")
        a = self.done(source="CAD/craft/gen.py")
        store.add_dependency(self.db, a, joint, "tilt joint")
        b = self.new()
        self.assertEqual(b["source_path"], "CAD/craft/gen.py")
        self.assertEqual([(d["iteration"], d["role"]) for d in store.dependencies(self.db, b)],
                         [("craft/joint/1", "tilt joint")])
        c = store.criteria(self.db, b)
        self.assertEqual(c["criteria"], CRITERIA["criteria"])
        self.assertEqual((c["intent"], c["hypothesis"]), ("", ""))
        with self.assertRaisesRegex(ValueError, "intent and hypothesis"):
            store.lock_criteria(self.db, b)

    def test_default_parent_skips_rejected(self):
        a, b = self.done(), self.done()
        self.assertEqual(b["parent_id"], a["id"])
        self.review(b, "reject")
        self.assertEqual(self.new()["parent_id"], a["id"])
        self.assertIsNone(self.new(root=True)["parent_id"])

    def test_newer_part_warns_and_only_a_person_accepts(self):
        j1 = self.done(part="joint")
        a = self.done()
        store.add_dependency(self.db, a, j1)
        j2 = self.done(part="joint")
        self.review(j2, "accept", kind="agent")
        self.assertIsNone(store.dependencies(self.db, a)[0]["newer_accepted"])
        self.review(j2, "accept")
        self.review(j2, "revise", kind="agent")  # advice does not undo the decision
        self.assertEqual(store.dependencies(self.db, a)[0]["newer_accepted"], "craft/joint/2")
        self.assertEqual(store.check(self.db, a), [])
        self.assertTrue(any("newer and accepted" in w for w in store.warnings(self.db, a)))

    # ---------------------------------------------------------------- snapshots and comparison

    def test_snapshot_has_project_and_imports(self):
        self.assertEqual(list(store.source_text(self.db, self.done())),
                         ["CAD/craft/gen.py", "CAD/craft/params.py", "CAD/quad/duct.py"])

    def test_tracked_file_is_kept_by_children(self):
        self.write("sim/craft.json", "{}")
        a = self.new()
        store.snapshot(self.db, a, ["sim/craft.json"])
        b = self.new()
        store.snapshot(self.db, b)
        self.assertIn("sim/craft.json", store.source_text(self.db, b))

    def test_history_is_not_overwritten(self):
        a = self.done()
        self.new()
        self.write("CAD/craft/params.py", "limit = 600.0\n")
        self.results(a, mass_g=1.0, gap_mm=1.0)
        self.assertIn("580", store.source_text(self.db, a)["CAD/craft/params.py"])
        with self.assertRaisesRegex(ValueError, "fixed"):
            store.snapshot(self.db, a)

    def test_a_used_part_is_history(self):
        joint = self.done(part="joint")
        store.add_dependency(self.db, self.new(), joint)
        self.write("CAD/craft/params.py", "limit = 1\n")  # the next part's design must not disturb it
        self.assertEqual((store.refresh(self.db, joint), store.check(self.db, joint)), ([], []))
        self.assertIn("580", store.source_text(self.db, joint)["CAD/craft/params.py"])

    def test_compare(self):
        a = self.done()
        b = self.new()
        c = json.loads(json.dumps(CRITERIA))
        c["criteria"][0].update(limit=600, limit_text="≤ 600 g")
        del c["criteria"][1]
        store.set_criteria(self.db, b, json.dumps(c))
        with self.assertRaisesRegex(ValueError, r"C2 \(Gap\) are no longer checked"):
            store.lock_criteria(self.db, b)
        with self.assertRaisesRegex(ValueError, "not a criterion"):
            store.drop_criterion(self.db, b, "C1", "x")
        store.drop_criterion(self.db, b, "C2", "measured on the bench instead")
        store.lock_criteria(self.db, b)
        self.write("CAD/craft/params.py", "limit = 600.0\nB = {'tray': {'gps': (17.0, [40, 0, 1.5])}}\n")
        self.results(b, mass_g=590.0, gap_mm=1.0)
        d = store.compare(self.db, b, a, everything=True)
        m = d["metrics"][0]
        self.assertEqual((m["base"], m["now"], m["change"], m["trend"], m["margin"]), (577.0, 590.0, 13.0, "worse", 10.0))
        self.assertEqual((m["base_limit"], m["relaxed"]), ("≤ 580 g", True))
        self.assertEqual([(x["id"], x["reason"], x["late"]) for x in d["dropped_criteria"]],
                         [("C2", "measured on the bench instead", False)])
        self.assertEqual([(p["name"], p["old"], p["new"]) for p in d["parameters"]],
                         [("limit", "580.0", "600.0"), ("B.tray.gps", "(20.0, [0, 0, 70])", "(17.0, [40, 0, 1.5])")])
        self.assertEqual(d["other_results"], [{"value": "results/m.json:gap_mm", "base": 3.0, "now": 1.0}])
        self.assertTrue(any("relaxed" in w for w in store.warnings(self.db, b)))

    # ---------------------------------------------------------------- evidence

    def test_changed_source_puts_results_out_of_date(self):
        a = self.done()
        self.assertEqual(store.check(self.db, a), [])
        self.write("CAD/craft/params.py", "limit = 580.0  # a comment\n\nB = {'tray': {'gps': (20.0, [0, 0, 70])}}\n")
        self.assertEqual(store.check(self.db, a), [])  # changes nothing that could matter
        self.write("CAD/craft/params.py", "limit = 580.0\nB = {'tray': {'gps': (40.0, [0, 0, 70])}}\n")
        s = store.show(self.db, store.address(a))
        self.assertEqual((s["verdict"], {c["result"] for c in s["criteria"]}), ("inconclusive", {"out of date"}))
        self.assertTrue(any("C1, C2: results/m.json is out of date: CAD/craft/params.py changed (B.tray.gps)" in p for p in s["problems"]))
        store.refresh(self.db, a)  # a newer snapshot does not hide it
        self.assertEqual(len(store.check(self.db, a)), 1)
        self.results(a, mass_g=597.0, gap_mm=3.0)
        self.assertEqual(store.check(self.db, a), [])

    def test_out_of_date_follows_results_made_from_results(self):
        a = self.done()
        ws = store.workspace(a)
        made = lambda inputs, **v: json.dumps({"tool": "t", "created": self.tick(), "inputs": inputs, **v})  # noqa: E731
        (ws / "results/solve.json").write_text(made({"CAD/craft/gen.py": store.sha(self.repo / "CAD/craft/gen.py")}))
        (ws / "results/m.json").write_text(made({"results/solve.json": store.sha(ws / "results/solve.json")}, mass_g=1.0, gap_mm=3.0))
        store.sync(self.db, a)
        self.assertEqual(store.check(self.db, a), [])
        self.write("CAD/craft/gen.py", "import json\nimport params\nx = 2\n")
        self.assertIn("CAD/craft/gen.py changed", store.check(self.db, a)[0])

    def test_result_must_name_its_inputs(self):
        a = self.done()
        self.results(a, mass_g=577.0, gap_mm=3.0, inputs={"tray": "0" * 64})
        self.assertIn("does not name the files", store.check(self.db, a)[0])
        self.review(a, "accept")  # history: told, but not blocked or rejudged
        self.assertEqual((store.check(self.db, a), store.show(self.db, store.address(a))["verdict"]), ([], "supported"))

    def test_every_run_is_kept(self):
        a = self.done(gap=1.0)
        self.assertEqual(compose.verdict(store.evaluate(self.db, a)), "refuted")
        self.results(a, mass_g=577.0, gap_mm=3.0)
        store.sync(self.db, a)
        runs = store.notable(self.db, a)
        self.assertEqual([(h["id"], [(r["shown"], r["result"]) for r in h["runs"]]) for h in runs],
                         [("C2", [("1.0", "fail"), ("3.0", "pass")])])
        self.assertEqual([r["checks"] for r in runs[0]["runs"]], [[], []])
        self.assertIn("Runs since the criteria were locked", web.report_page(self.db, a))

    def test_changed_check_is_flagged_and_changed_design_is_not(self):
        rules = "CHECK_RULES = ('CARRIED',)\nwall = {}\nCARRIED = {{'pin': '{}'}}\n"
        self.write("CAD/craft/params.py", rules.format(1, "block"))
        a = self.done(gap=1.0)
        self.write("CAD/craft/params.py", rules.format(2, "block"))
        self.results(a, mass_g=577.0, gap_mm=1.5)
        self.assertFalse(any("the check changed" in w for w in store.warnings(self.db, a)))
        self.write("CAD/craft/params.py", rules.format(2, "axle"))
        self.results(a, mass_g=577.0, gap_mm=3.0)
        self.assertIn("C2: the check changed after it gave 1.5 (fail); it then gave 3.0 (pass): CAD/craft/params.py (CARRIED.pin)",
                      store.warnings(self.db, a))
        self.assertEqual(store.check(self.db, a), [])

    def test_check_script_in_the_workspace(self):
        a = self.done()
        script = store.workspace(a) / "cases/fit.py"
        script.parent.mkdir()
        for allowance, gap in ((0, 1.0), (2, 3.0), (5, 3.0)):  # the last edit changes no result
            script.write_text(f"allowance = {allowance}\n")
            self.results(a, mass_g=577.0, gap_mm=gap, inputs={"cases/fit.py": store.sha(script)})
        said = [w for w in store.warnings(self.db, a) if "the check changed" in w]
        self.assertEqual(said, ["C2: the check changed after it gave 1.0 (fail); it then gave 3.0 (pass): cases/fit.py (allowance)"])

    def test_check_changed_between_locking_and_first_run_is_flagged(self):
        a = self.new()
        store.set_criteria(self.db, a, json.dumps(CRITERIA))
        store.lock_criteria(self.db, a)
        self.write("CAD/craft/gen.py", "import json\nimport params\ntolerance = 9\n")
        self.results(a, mass_g=577.0, gap_mm=3.0)
        self.assertTrue(any("between locking and the first run" in w and "tolerance" in w for w in store.warnings(self.db, a)))

    def test_estimates_cannot_vanish(self):
        a = self.done()
        b = self.done()  # lists Servo mass again
        self.assertEqual((b["parent_id"], store.check(self.db, b)), (a["id"], []))
        key = next(x["key"] for x in store.blocks(self.db, b) if x["type"] == "assumptions")
        item = {"quantity": "Prop mass", "value": "5.5 g", "status": "measured", "source": "scale"}
        store.edit_block(self.db, b, key, {"items": [item]})
        self.assertIn("do not mention: Servo mass", store.check(self.db, b)[0])
        gone = {"quantity": "Servo mass", "value": "", "status": "dropped", "source": ""}
        with self.assertRaisesRegex(ValueError, "say why"):
            store.edit_block(self.db, b, key, {"items": [item, gone]})
        store.edit_block(self.db, b, key, {"items": [item, {**gone, "source": "no servo in this version"}]})
        self.assertEqual(store.check(self.db, b), [])
        self.assertEqual(store.carried(self.db, self.new())["open_estimates"], [])

    def test_evidence_records_what_the_script_loaded(self):
        a = self.new()
        store.set_criteria(self.db, a, json.dumps(CRITERIA))
        store.lock_criteria(self.db, a)
        out = store.workspace(a) / "results/m.json"
        self.write("CAD/craft/run.py", f"""import sys
from pathlib import Path
sys.path[:0] = [{str(store.HERE)!r}, {str(self.repo / 'CAD/craft')!r}]
import common
common.REPO = Path({str(self.repo)!r})
import evidence, store, sources
for m in (evidence, store, sources):
    m.REPO = common.REPO
store.ROOT, store.DB, store.OBJECTS = (Path(p) for p in {[str(store.ROOT), str(store.DB), str(store.OBJECTS)]!r})
import params
evidence.write({str(out)!r}, "run.py", mass_g=float(sys.argv[1]), gap_mm=3.0)
""")
        for mass in (590, 570):
            subprocess.run([sys.executable, self.repo / "CAD/craft/run.py", str(mass)], check=True)
        self.assertEqual(list(json.loads(out.read_text())["inputs"]), ["CAD/craft/params.py", "CAD/craft/run.py"])
        n = self.db.execute("SELECT COUNT(*) FROM attempt WHERE path='results/m.json'").fetchone()[0]
        self.assertEqual(n, 2)  # both runs, with no sync in between

    def test_margins(self):
        c = {"op": "between", "limit": [30, 50]}
        self.assertEqual((compose.margin(c, 37), compose.margin_pct(c, 37)), (7, 35))
        self.assertEqual(compose.margin({"op": ">=", "limit": 0}, -1), -1)
        self.assertIsNone(compose.margin_pct({"op": ">=", "limit": 0}, -1))

    # ---------------------------------------------------------------- pages

    def test_pages_render(self):
        a = self.done(mass=590.0)
        self.review(a, "revise", changes="use <b> bolts")
        self.review(a, "accept", kind="agent", changes="fine")
        b = self.new()  # draft criteria, no meta, no results
        page = web.report_page(self.db, b)
        for text in ("Carried from iteration 1", "use &lt;b&gt; bolts", "they are not locked yet", "Still estimates"):
            self.assertIn(text, page)
        page = web.report_page(self.db, a)
        self.assertIn("review", page)
        self.assertIn("An agent reviewed this iteration", page)
        self.assertNotIn("Carried from", page)
        web.tree(self.db, "craft", "airframe")
        web.report_page(self.db, self.new(part="empty"))

    # ---------------------------------------------------------------- requirements of the project

    REQS = {"check": ["python3 CAD/craft/measure.py {iter}"], "faults": [{"name": "a thick wall", "set": {"B.tray.wall": "3.0"}, "must_fail": ["craft-fit"]}], "requirements": [
        {**CRITERIA["criteria"][0], "id": "craft-mass"},
        {"id": "craft-fit", "text": "Overlap", "value": "results/m.json:overlap_mm3", "op": "<=", "limit": 1, "limit_text": "≤ 1 mm³",
         "unit": "mm³", "fmt": ".1f", "basis": "R9"}]}
    MEASURE = """import hashlib, json, sys
from pathlib import Path
import params as P
here, out = Path(__file__).resolve().parent, Path(sys.argv[1]) / "results/m.json"
if P.limit < 0:
    sys.exit("no such part")
h = lambda f: hashlib.sha256((here / f).read_bytes()).hexdigest()
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(json.dumps({"tool": "t", "created": CREATED, "inputs": {f"CAD/craft/{f}": h(f) for f in ("params.py", "measure.py")},
                           "mass_g": P.limit - 3, "gap_mm": 3.0, "overlap_mm3": P.B["tray"]["wall"] * 10}))
"""

    def craft(self, wall="0.0"):
        """A project with requirements and a check that measures them."""
        self.write("CAD/craft/requirements.json", json.dumps(self.REQS))
        self.write("CAD/craft/params.py", f"limit = 580.0\nB = {{'tray': {{'wall': {wall}}}}}\n")
        self.measure()

    def measure(self, it=None):
        """Write the check, with the time its next results will have, and run it for `it`."""
        self.write("CAD/craft/measure.py", self.MEASURE.replace("CREATED", repr(self.tick())))
        if it:
            subprocess.run([sys.executable, self.repo / "CAD/craft/measure.py", store.workspace(it)], check=True)
            store.sync(self.db, it)

    def wrote(self, it, **more):
        store.set_criteria(self.db, it, json.dumps({**store.criteria(self.db, it), "intent": "i", "hypothesis": "h", **more}))

    def test_every_part_starts_with_the_craft_requirements(self):
        self.craft()
        it = self.new(part="rail")  # a new part, with no parent
        got = store.criteria(self.db, it)["criteria"]
        self.assertEqual([(c["id"], c["text"]) for c in got], [("C1", "Mass"), ("C2", "Overlap")])
        loose = [{**got[0], "limit": 700, "limit_text": "≤ 700 g"}]
        self.wrote(it, criteria=loose)
        with self.assertRaisesRegex(ValueError, r"craft-mass \(Mass, ≤ 580 g\), craft-fit"):
            store.lock_criteria(self.db, it)
        store.drop_criterion(self.db, it, "craft-fit", "nothing here can overlap")
        self.wrote(it, criteria=got[:1])
        with self.assertRaisesRegex(ValueError, "measure the starting design .*craft-mass"):
            store.lock_criteria(self.db, it)

    def test_a_looser_parent_limit_is_set_back(self):
        a = self.done()  # limits 580 g and 2 mm, before the project had requirements
        self.craft()
        self.write("CAD/craft/requirements.json", json.dumps({**self.REQS, "requirements": [{**self.REQS["requirements"][0], "limit": 500, "limit_text": "≤ 500 g"}]}))
        self.assertEqual([c["limit"] for c in store.criteria(self.db, self.new())["criteria"]], [500, 2])
        self.assertEqual(store.uncovered(self.db, a), [])  # history is judged by the requirements of its time

    def test_a_design_that_starts_out_impossible_is_reported(self):
        self.craft(wall="90.0")
        it = self.new()
        self.measure(it)
        self.wrote(it)
        self.db.execute("UPDATE iteration SET created=created")
        real, store.now = store.now, self.tick  # lock after the measurement
        self.addCleanup(setattr, store, "now", real)
        store.lock_criteria(self.db, it)
        self.assertEqual([(r["id"], r["result"], r["shown"]) for r in store.starting_point(self.db, it)],
                         [("craft-mass", "pass", "577.0"), ("craft-fit", "fail", "900.0")])
        self.assertTrue(any("failed craft requirement craft-fit when work" in w for w in store.warnings(self.db, it)))
        self.assertIn("C1, C2: results/m.json is out of date: it was made before the criteria were locked. Run it again", store.check(self.db, it))
        self.assertEqual(store.show(self.db, store.address(it))["verdict"], "inconclusive")
        self.measure(it)
        self.assertEqual(store.show(self.db, store.address(it))["verdict"], "refuted")

    def test_the_crafts_own_faults_come_with_every_part(self):
        self.craft()
        it = self.new(part="rail")
        self.measure(it)
        self.wrote(it)
        self.assertEqual([(f["name"], f["criterion"], f["shown"], f["caught"]) for f in trials.faults(self.db, it, say=lambda s: None)],
                         [("a thick wall", "C2", "30.0", True)])  # craft-fit is C2 here

    # ---------------------------------------------------------------- what comes with a part used

    def test_estimates_rules_and_reviews_of_parts_used_are_shown(self):
        rules = "CHECK_RULES = ('EXEMPT',)\nEXEMPT = {}\nwall = {}\n"
        self.write("CAD/craft/params.py", rules.format("('axle',)", 1))
        joint = self.done(part="joint")
        pod = self.new(part="pod")
        store.add_dependency(self.db, pod, joint)
        self.assertEqual([(e["from"], e["quantity"]) for e in store.inherited_estimates(self.db, pod)], [("craft/joint/1", "Servo mass")])
        self.write("CAD/craft/params.py", rules.format("('axle', 'boss')", 2))
        self.assertEqual([(r["name"], r["old"], r["new"]) for r in store.rule_changes(self.db, pod, joint)],
                         [("EXEMPT", "('axle',)", "('axle', 'boss')")])  # the wall is design
        said = " ".join(store.warnings(self.db, pod))
        self.assertIn("craft/joint/1, which no person has reviewed", said)
        self.assertIn("the checks differ from those of craft/joint/1: CAD/craft/params.py (EXEMPT)", said)
        page = web.report_page(self.db, pod)
        for text in ("Checks changed since craft/joint/1", "Estimates in the parts used", "Before you decide"):
            self.assertIn(text, page)
        store.add_block(self.db, pod, "assumptions", {"items": [
            {"quantity": "Servo mass", "value": "14 g", "status": "measured", "source": "scale"}]})
        self.assertEqual(store.inherited_estimates(self.db, pod), [])
        self.review(joint, "accept")
        self.assertFalse(any("no person has reviewed" in w for w in store.warnings(self.db, pod)))

    # ---------------------------------------------------------------- trials and faults

    def tried(self):
        """An iteration with a plan and its results, whose design is 580 g."""
        self.craft()
        it = self.new()
        self.wrote(it, criteria=CRITERIA["criteria"])
        store.drop_criterion(self.db, it, "craft-fit", "for the test")
        self.measure(it)
        store.lock_criteria(self.db, it)
        self.measure(it)
        return it

    def run_trial(self, it, name, changes=None, **kw):
        return trials.run(self.db, it, name, changes, say=lambda s: None, **kw)

    def test_a_trial_leaves_the_design_and_results_alone(self):
        it = self.tried()
        before = [(self.repo / "CAD/craft/params.py").read_text(), store.show(self.db, store.address(it))["criteria"],
                  self.db.execute("SELECT COUNT(*) FROM attempt").fetchone()[0]]
        self.run_trial(it, "light", {"limit": "500.0", "B.tray.wall": "0.5"}, note="thinner")
        self.run_trial(it, "broken", {"limit": "-1"})
        self.assertEqual(before, [(self.repo / "CAD/craft/params.py").read_text(), store.show(self.db, store.address(it))["criteria"],
                                  self.db.execute("SELECT COUNT(*) FROM attempt").fetchone()[0]])
        self.assertEqual(list((store.ROOT / "scratch").iterdir()), [])
        light, broken = store.trials(self.db, it)
        self.assertEqual([(r["id"], r["shown"]) for r in store.trial_rows(self.db, it, light)], [("C1", "497.0"), ("C2", "3.0"), ("craft-fit", "5.0")])
        self.assertEqual(store.trial_changes(self.db, it, light), [("limit", "500.0", "580.0"), ("B.tray.wall", "0.5", "0.0")])
        self.assertEqual(store.trial_changes(self.db, it, light, own=False), [])
        self.assertIn("no such part", broken["log"])
        self.assertEqual({r["result"] for r in store.trial_rows(self.db, it, broken)}, {"not run"})
        page = web.report_page(self.db, it)
        for text in ("Design trials", "thinner", "497.0", "stopped at"):
            self.assertIn(text, page)
        store.add_block(self.db, it, "text", {"body": "It would be {{try/light/results/m.json:mass_g|.0f}} g."})
        self.assertIn("It would be 497 g.", web.report_page(self.db, it))
        bad = [{**CRITERIA["criteria"][0], "value": "try/light/results/m.json:mass_g"}]
        with self.assertRaisesRegex(ValueError, "a trial is not evidence"):
            store.set_criteria(self.db, self.new(), json.dumps({**CRITERIA, "criteria": bad}))
        with self.assertRaisesRegex(ValueError, "no value named B.tray.roof"):
            self.run_trial(it, "x", {"B.tray.roof": "1"})

    def test_a_trial_can_be_restored(self):
        it = self.tried()
        self.run_trial(it, "light", {"limit": "500.0"})
        out = trials.restore(self.db, store.trials(self.db, it)[0], store.ROOT / "back")
        self.assertIn("limit = 500.0", (out / "CAD/craft/params.py").read_text())

    def test_faults_must_be_caught_and_stay_current(self):
        it = self.tried()
        plan = store.workspace(it) / "cases/plan.json"
        plan.parent.mkdir(exist_ok=True)
        fault = lambda value, name="heavy": plan.write_text(json.dumps({"faults": [  # noqa: E731
            {"name": name, "set": {"limit": value}, "must_fail": ["C1"]}]}))
        self.assertEqual(store.never_failed(self.db, it), ["C1", "C2"])
        fault("581.0")
        self.assertEqual([(f["shown"], f["caught"]) for f in trials.faults(self.db, it, say=lambda s: None)], [("578.0", False), ("30.0", True)])
        self.assertTrue(any('"heavy" was not caught' in p for p in store.check(self.db, it)))
        fault("700.0")
        self.assertEqual([(f["shown"], f["now"], f["caught"]) for f in trials.faults(self.db, it, say=lambda s: None)], [("697.0", "577.0", True), ("30.0", "0.0", True)])
        self.assertFalse(any("not caught" in p for p in store.check(self.db, it)))
        self.assertEqual(store.never_failed(self.db, it), ["C2"])
        self.MEASURE = self.MEASURE.replace("P.limit - 3", "P.limit - 4")
        self.measure(it)  # the check is another one now
        self.assertTrue(store.faults(self.db, it)[0]["stale"])
        self.assertEqual(store.never_failed(self.db, it), ["C1", "C2"])
        fault("582.0", "a bit heavy")
        trials.faults(self.db, it, say=lambda s: None)
        fault("700.0")
        store.sync(self.db, it)
        self.assertEqual([f["name"] for f in store.faults(self.db, it)], ["heavy", "a thick wall"])
        self.assertTrue(any('"a bit heavy" was taken out of the plan after C1 did not catch it' in w for w in store.warnings(self.db, it)))
        plan.write_text(json.dumps({"faults": [{"name": "x", "must_fail": ["C9"]}]}))
        with self.assertRaisesRegex(ValueError, "must_fail is a list of criteria"):
            trials.faults(self.db, it, say=lambda s: None)

    def estimated(self, *entries, **params):
        """tried(), with a mass that three named values add to, and an estimates.json with `entries`."""
        self.MEASURE = type(self).MEASURE.replace("P.limit - 3", "P.limit - 3 + P.M['a'] + P.M['b'][0] + P.c")
        it = self.tried_with(f"limit = 560.0\nM = {{'a': {params.get('a', 5.0)}, 'b': (6.0, [1, 2])}}\nc = 0.0\nB = {{'tray': {{'wall': 0.0}}}}\n")  # 568 g; the limit is 580
        base = {"unit": "g", "basis": "listings", "settle": "weigh it"}
        self.write("CAD/craft/estimates.json", json.dumps({"estimates": [{**base, "quantity": e["id"], **e} for e in entries]}))
        return it

    def tried_with(self, params):
        craft = self.craft

        def other(wall="0.0"):
            self.write("CAD/craft/requirements.json", json.dumps(self.REQS))
            self.write("CAD/craft/params.py", params)
            self.measure()
        self.craft = other
        try:
            return self.tried()
        finally:
            self.craft = craft

    def test_an_estimate_that_could_overturn_a_result_is_named_and_ranked(self):
        it = self.estimated({"id": "battery", "low": 4, "high": 8, "sets": ["M.a"]}, {"id": "motor", "low": 2, "high": 30, "sets": ["M.b.0"]},
                            {"id": "wall", "low": 0, "high": 0.05, "unit": "mm", "sets": ["B.tray.wall"]})
        before = store.show(self.db, store.address(it))["criteria"]
        self.assertTrue(any("ranges of 3 estimates are not tested" in w for w in store.warnings(self.db, it)))
        fx = trials.ranges(self.db, it, say=lambda s: None)
        self.assertEqual([e["id"] for e in fx["estimates"]], ["motor", "wall", "battery"])
        motor, wall, battery = fx["estimates"]
        top = motor["effects"][0]
        self.assertEqual((top["criterion"], top["end"], top["shown"], top["flips"], top["at"]), ("C1", "high", "592.0", True, "18 g"))
        self.assertAlmostEqual(top["used"], 2.0)
        self.assertAlmostEqual(wall["used"], 0.5)
        self.assertAlmostEqual(battery["used"], 0.25)
        self.assertEqual(wall["ends"], {"high": {"B.tray.wall": "0.05"}})  # its low end is the design
        self.assertEqual(before, store.show(self.db, store.address(it))["criteria"])
        notes = store.warnings(self.db, it)
        self.assertIn("C1 (Mass) is 568.0 g but 592.0 with motor at 30 g; limit ≤ 580 g, reached at about 18 g. To settle it: weigh it", notes[0])
        self.assertFalse(any("not tested" in w for w in notes))
        page = web.report_page(self.db, it)
        for text in ("Estimates at the ends of their ranges", "1 estimate could overturn it", "overturned", "All estimates at once"):
            self.assertIn(text, page)

    def test_estimates_that_only_fail_together_are_run_together(self):
        it = self.estimated({"id": "battery", "low": 4, "high": 12, "sets": ["M.a"]}, {"id": "motor", "low": 2, "high": 14, "sets": ["M.b.0"]})
        fx = trials.ranges(self.db, it, say=lambda s: None)
        self.assertFalse(any(x["flips"] for e in fx["estimates"] for x in e["effects"]))
        c, = fx["criteria"]
        self.assertEqual((c["id"], c["sum"], c["root"], c["run"], c["run_fails"], c["root_fails"]), ("C1", "583.0", "578.6", "583.0", True, False))
        self.assertTrue(any("no single estimate overturns C1" in w and "they give 583.0; limit" in w for w in store.warnings(self.db, it)))

    def test_ranges_are_kept_until_the_design_the_check_or_the_range_changes(self):
        entry = {"id": "motor", "low": 2, "high": 14, "sets": ["M.b.0"]}
        it = self.estimated(entry)
        runs = lambda: self.db.execute("SELECT COUNT(*) FROM trial WHERE kind='range'").fetchone()[0]  # noqa: E731
        stale = lambda: estimates.effects(self.db, it)["estimates"][0]["stale"]  # noqa: E731
        go = lambda: trials.ranges(self.db, it, say=lambda s: None)  # noqa: E731
        go(), go()
        self.assertEqual((runs(), stale()), (2, []))
        self.write("CAD/craft/params.py", (self.repo / "CAD/craft/params.py").read_text().replace("'a': 5.0", "'a': 1.0"))
        self.measure(it)
        self.assertIn("M.a", stale())
        self.assertFalse(any("could overturn" in w for w in store.warnings(self.db, it)))
        go()
        self.assertEqual((runs(), stale()), (4, []))
        self.MEASURE = self.MEASURE.replace("P.limit - 3", "P.limit - 2")
        self.measure(it)
        self.assertTrue(stale())
        go()
        self.write("CAD/craft/estimates.json", json.dumps({"estimates": [{"quantity": "motor", "basis": "b", "settle": "s", **entry, "high": 20}]}))
        self.assertEqual(stale(), ["another range"])
        go()
        self.assertEqual(runs(), 7)  # only the end that moved

    CALC = """import json, os, sys
from pathlib import Path
import params as P
assert os.environ["DRONESHIP_TRIAL"]
out = Path(sys.argv[1]) / "results/m.json"
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(json.dumps({"tool": "calc", "created": "2026", "inputs": {}, "mass_g": P.limit - 3 + P.M['a'] + P.M['b'][0] + P.c}))
"""

    def ranged(self, it, **kw):
        """(effects by id, names of the trials that this run added)."""
        have = {r["id"] for r in self.db.execute("SELECT id FROM trial")}
        fx = trials.ranges(self.db, it, say=lambda s: None, **kw)
        return {e["id"]: e for e in fx["estimates"]}, [r["name"] for r in self.db.execute("SELECT id, name FROM trial ORDER BY id") if r["id"] not in have]

    def test_only_the_worse_end_is_run_unless_the_other_could_matter(self):
        entry = {"id": "motor", "sets": ["M.b.0"], "worse": "high", "why": "heavier"}
        it = self.estimated({**entry, "low": 2, "high": 10})
        fx, ran = self.ranged(it)
        self.assertEqual((ran, fx["motor"]["missing"], fx["motor"]["skipped"]), (["motor high"], [], [("low", None)]))
        self.assertIn("low end not run, as the high one is worse: heavier", web.report_page(self.db, it))
        self.assertEqual(self.ranged(it)[1], [])
        self.assertEqual(self.ranged(it, full=True)[1], ["motor low"])
        # the end said to be worse takes mass off: the other one would use 4/12 of the margin, and then 10/12
        for high, more in ((10, []), (16, ["motor high"])):
            it = self.estimated({**entry, "low": 2, "high": high, "worse": "low"})
            fx, ran = self.ranged(it)
            self.assertEqual(ran, ["motor low", *more])
            if not more:
                (end, (criterion, share)), = fx["motor"]["skipped"]
                self.assertEqual((end, criterion, round(share, 3)), ("high", "C1", 0.333))

    def test_what_is_left_out_still_counts_towards_the_sum(self):
        it = self.estimated({"id": "battery", "low": 4, "high": 12, "sets": ["M.a"]}, {"id": "motor", "low": 4, "high": 11.5, "sets": ["M.b.0"], "worse": "low", "why": "wrong"})
        fx, ran = self.ranged(it)
        self.assertEqual(fx["motor"]["skipped"][0][0], "high")
        c, = estimates.effects(self.db, it)["criteria"]
        self.assertEqual((c["sum"], c["run"]), ("580.5", "580.5"))
        self.assertEqual(ran[-1], "together C1")

    def test_a_group_is_run_at_once_and_split_when_it_matters(self):
        one = {"low": 4, "group": "g", "worse": "high", "why": "heavier"}
        it = self.estimated({**one, "id": "battery", "high": 7, "sets": ["M.a"]}, {**one, "id": "motor", "high": 8, "sets": ["M.b.0"]})
        fx, ran = self.ranged(it)
        self.assertEqual((ran, fx["motor"]["with"], fx["motor"]["missing"]), (["group g"], ["battery"], []))
        self.assertAlmostEqual(fx["motor"]["used"], 4 / 12)
        self.assertIn("run together with battery", web.report_page(self.db, it))
        self.assertEqual(self.ranged(it)[1], [])
        it = self.estimated({**one, "id": "battery", "high": 8, "sets": ["M.a"]}, {**one, "id": "motor", "high": 11, "sets": ["M.b.0"]})
        fx, ran = self.ranged(it)
        self.assertEqual((ran, fx["motor"]["with"]), (["group g", "battery high", "motor high"], []))
        self.assertAlmostEqual(fx["motor"]["used"], 5 / 12)
        self.assertEqual(self.ranged(it)[1], [])

    def test_calculated_ends_must_agree_with_the_checks(self):
        it = self.estimated({"id": "motor", "low": 2, "high": 30, "sets": ["M.b.0"], "calc": ["nothing"]})
        with self.assertRaisesRegex(ValueError, "names no command to calculate"):
            estimates.listed(self.db, it)
        doc = json.loads((self.repo / "CAD/craft/estimates.json").read_text())
        doc["estimates"][0]["calc"] = ["measure.py"]
        self.write("CAD/craft/estimates.json", json.dumps({**doc, "calc": "python3 CAD/craft/sums.py {iter}"}))
        self.write("CAD/craft/sums.py", self.CALC)
        fx, ran = self.ranged(it)
        self.assertEqual(ran, ["calculated", "motor low", "motor high"])
        self.assertEqual((fx["motor"]["effects"][0]["shown"], fx["motor"]["calculated"], fx["motor"]["stale"]), ("592.0", ["C1"], []))
        self.assertEqual(self.ranged(it)[1], [])
        self.write("CAD/craft/sums.py", self.CALC.replace("- 3", "- 4"))
        store.refresh(self.db, it)
        self.assertTrue(estimates.effects(self.db, it)["estimates"][0]["stale"])
        with self.assertRaisesRegex(ValueError, "the calculation gives C1 = 567, the checks 568"):
            self.ranged(it)
        fx, ran = self.ranged(it, full=True)
        self.assertEqual((ran, fx["motor"]["calculated"], fx["motor"]["stale"]), (["motor low", "motor high"], [], []))

    def test_caught_faults_are_kept_until_the_fault_or_its_check_changes(self):
        it = self.tried_with("CHECK_RULES = ()\nlimit = 580.0\nB, c = {'tray': {'wall': 0.0}}, 1\n")  # the fault's value shares a line
        runs = lambda: self.db.execute("SELECT COUNT(*) FROM trial WHERE kind='fault'").fetchone()[0]  # noqa: E731
        go = lambda **kw: trials.faults(self.db, it, say=lambda s: None, **kw)  # noqa: E731
        go(), go()
        self.assertEqual(runs(), 1)
        self.assertFalse(any("earlier state" in w for w in store.warnings(self.db, it)))
        self.write("CAD/craft/params.py", (self.repo / "CAD/craft/params.py").read_text().replace("580.0", "570.0"))
        subprocess.run([sys.executable, self.repo / "CAD/craft/measure.py", store.workspace(it)], check=True)  # measure() would write the check anew
        store.sync(self.db, it)
        go()
        self.assertEqual(runs(), 1)
        self.assertTrue(any("1 fault test ran on an earlier state of the design" in w for w in store.warnings(self.db, it)))
        go(again=True)
        self.assertEqual(runs(), 2)
        self.assertFalse(any("earlier state" in w for w in store.warnings(self.db, it)))
        self.MEASURE = self.MEASURE.replace("P.limit - 3", "P.limit - 4")
        self.measure(it)
        go()
        self.assertEqual(runs(), 3)

    def test_factors_scale_several_values_and_steps_limit_the_criteria(self):
        it = self.estimated({"id": "parts", "times": True, "low": 0.5, "high": 2, "sets": ["M.a", "M.b.0"], "steps": ["nothing here"]})
        self.assertEqual(estimates.listed(self.db, it)[0]["ends"], {"low": {"M.a": "2.5", "M.b.0": "3"}, "high": {"M.a": "10", "M.b.0": "12"}})
        fx = trials.ranges(self.db, it, say=lambda s: None)
        self.assertEqual(fx["estimates"][0]["missing"], ["low", "high"])  # no step of this plan reads it

    def test_a_wrong_estimates_file_is_refused(self):
        it = self.estimated({"id": "motor", "low": 2, "high": 14, "sets": ["M.b.0"]})
        for entry, why in (({"sets": ["M.x"]}, "set in 0 design files"), ({"sets": ["M.b"]}, "not a plain number"), ({"sets": ["M.a"], "low": 6, "high": 7}, "outside the range"),
                           ({"sets": ["M.a", "M.b.0"], "low": 5, "high": 7}, "its values differ"), ({"sets": ["M.a"], "worse": "high"}, 'say "why"'),
                           ({"sets": ["M.a"], "high": 5, "worse": "high", "why": "x"}, "not an end that differs"), ({"sets": ["M.a"], "group": "g"}, "names its worse end")):
            self.write("CAD/craft/estimates.json", json.dumps({"estimates": [{"id": "e", "quantity": "e", "basis": "b", "settle": "s", "low": 0, "high": 99, **entry}]}))
            with self.assertRaisesRegex(ValueError, why):
                estimates.listed(self.db, it)
            self.assertTrue(any(why in w for w in store.warnings(self.db, it)))
            web.report_page(self.db, it)
        two = [{"id": i, "quantity": i, "basis": "b", "settle": "s", "low": 0, "high": 99, "sets": ["M.a"]} for i in "xy"]
        self.write("CAD/craft/estimates.json", json.dumps({"estimates": two}))
        with self.assertRaisesRegex(ValueError, "belongs to both x and y"):
            estimates.listed(self.db, it)

    def test_assumptions_name_their_ranges(self):
        it = self.estimated({"id": "motor", "low": 2, "high": 14, "sets": ["M.b.0"]})
        item = {"quantity": "Motor mass", "value": "6 g", "status": "estimate", "source": "listing"}
        with self.assertRaisesRegex(ValueError, "no estimate moter in"):
            store.add_block(self.db, it, "assumptions", {"items": [{**item, "range": "moter"}]})
        store.add_block(self.db, it, "assumptions", {"items": [{**item, "range": "motor"}, {**item, "quantity": "Stiff mount"}]})
        trials.ranges(self.db, it, say=lambda s: None)
        self.assertTrue(any(w == "estimates without a tested range: Stiff mount" for w in store.warnings(self.db, it)))
        self.assertIn("tested 2 g to 14 g", web.report_page(self.db, it))

    def test_share_of_the_margin(self):
        c = lambda op, limit: {"op": op, "limit": limit}  # noqa: E731
        for crit, was, then, share in ((c("<=", 10), 8, 9, 0.5), (c("<=", 10), 8, 7, 0), (c(">=", 10), 12, 8, 2), (c("between", [30, 50]), 34, 32, 0.5),
                                       (c("between", [30, 50]), 34, 42, 0.5), (c("<=", 0), 0, 0, 0), (c("<=", 0), 0, 3, float("inf"))):
            self.assertAlmostEqual(estimates.used(crit, was, then), share)

    def test_a_store_from_before_ranges_is_upgraded(self):
        it = self.tried()
        self.run_trial(it, "light", {"limit": "500.0"})
        old = self.db.execute("SELECT sql FROM sqlite_master WHERE name='trial'").fetchone()["sql"]
        self.db.execute("PRAGMA foreign_keys = OFF")
        self.db.execute("CREATE TABLE t " + old[old.index("("):].replace(", 'range'", ""))
        for s in ("INSERT INTO t SELECT * FROM trial", "DROP TABLE trial", "ALTER TABLE t RENAME TO trial"):
            self.db.execute(s)
        self.db.commit()
        self.db.close()
        self.db = store.connect()
        self.addCleanup(self.db.close)
        self.assertEqual([r["shown"] for r in store.trial_rows(self.db, it, store.trials(self.db, it)[0])][0], "497.0")
        self.run_trial(it, "r", kind="range")
        self.assertEqual(self.db.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_plan_carries_to_the_next_iteration(self):
        it = self.tried()
        (store.workspace(it) / "cases").mkdir()
        (store.workspace(it) / "cases/plan.json").write_text(json.dumps({"steps": ["python3 CAD/craft/a.py", "python3 CAD/craft/a.py check"]}))
        (store.workspace(it) / "cases/load.py").write_text("x = 1\n")
        store.sync(self.db, it)
        b = self.new()
        self.assertTrue((store.workspace(b) / "cases/load.py").is_file())
        steps = trials.plan(b)["steps"]
        self.assertEqual(steps[2:], self.REQS["check"])  # the project's check is always last
        self.assertEqual((trials.pick(steps, ["a.py$"]), trials.pick(steps, ["a.py"])), (steps[:1], steps[:2]))
        with self.assertRaisesRegex(ValueError, "no step of the plan"):
            trials.pick(steps, ["b.py"])

    # ---------------------------------------------------------------- figures

    def test_figures_must_show_the_present_design(self):
        a = self.done()
        ws = store.workspace(a)
        (ws / "results/a.png").write_bytes(b"png")
        (ws / "results/photo.png").write_bytes(b"png")
        (ws / "results/a.png.json").write_text(json.dumps({"tool": "t", "inputs": {"CAD/craft/gen.py": store.sha(self.repo / "CAD/craft/gen.py")}}))
        store.sync(self.db, a)
        store.add_block(self.db, a, "figure", {"path": "results/a.png", "caption": "c"})
        key = store.add_block(self.db, a, "figure", {"path": "results/photo.png", "caption": "c"})
        self.assertEqual([p[:35] for p in store.check(self.db, a)], [f"{key}: figure results/photo.png cannot"[:35]])
        store.edit_block(self.db, a, key, {"path": "results/photo.png", "caption": "c", "source": "photo of the printed part"})
        self.assertEqual(store.check(self.db, a), [])
        self.write("CAD/craft/gen.py", "import json\nimport params\nx = 2\n")
        self.assertTrue(any("figure results/a.png is out of date: CAD/craft/gen.py changed" in p for p in store.check(self.db, a)))

    def test_assign(self):
        text = "a, b = 1, 2.0  # é\nP = {'é': 1, 'wall': 0.8,\n     'q': {'r': (3, 4)}}\n"
        for name, value in (("b", "5"), ("P.wall", "1.0"), ("P.q.r", "6, 7")):
            text = sources.assign(text, name, value)
        self.assertEqual([sources.number(text, n) for n in ("b", "P.q.r.1", "P.q.r", "P.q.r.2", "P.x")], [5, 7, None, None, None])
        self.assertIn("(6, 9)", sources.assign(text, "P.q.r.1", "9"))
        self.assertEqual(text, "a, b = 1, 5  # é\nP = {'é': 1, 'wall': 1.0,\n     'q': {'r': (6, 7)}}\n")
        for name in ("c", "P.none", "P.wall.x"):
            with self.assertRaises(KeyError):
                sources.assign(text, name, "1")


if __name__ == "__main__":
    unittest.main()
