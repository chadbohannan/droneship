"""Tests of the store's iteration loop: what carries from one iteration to the next, source snapshots and
comparison. Run: python3 -m unittest test_store (needs no CAD or solver tools)."""
import contextlib
import datetime
import html
import io
import json
import math
import numpy as np
import os
import re
import shutil
import sqlite3
import threading
import time
import subprocess
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path

import compose
import estimates
import sources
import store
import storedb
import trials
import web
import urllib.request

CRITERIA = {"intent": "lighter", "hypothesis": "it is lighter", "criteria": [
    {"id": "C1", "text": "Mass", "value": "results/m.json:mass_g", "op": "<=", "limit": 580, "limit_text": "≤ 580 g",
     "unit": "g", "fmt": ".1f", "basis": "R0"},
    {"id": "C2", "text": "Gap", "value": "results/m.json:gap_mm", "op": ">=", "limit": 2, "limit_text": "≥ 2 mm",
     "unit": "mm", "fmt": ".1f", "basis": "R9"}]}


SERVER = None   # the store's server, started by the first test and shared by all (Loop.serve)


def tearDownModule():
    if SERVER is not None:
        SERVER.shutdown()
        SERVER.server_close()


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
        self.serve()
        self.db = store.connect()
        self.addCleanup(self.db.close)

    def serve(self):
        """Every connection goes through the store's server: one for all the tests (SERVER), owning this test's store."""
        global SERVER
        if SERVER is None:
            SERVER = web.server(0)
            threading.Thread(target=SERVER.serve_forever, daemon=True).start()
        else:
            web.own()
        was = os.environ.get("DRONESHIP_URL")
        os.environ["DRONESHIP_URL"] = f"http://127.0.0.1:{SERVER.server_address[1]}"
        self.addCleanup(lambda: (web.SESSIONS.close(),
                                 os.environ.pop("DRONESHIP_URL") if was is None else os.environ.__setitem__("DRONESHIP_URL", was)))

    def tree(self, children):
        """Each part folder's workflow.json naming its children: the craft's assembly tree."""
        for part, kids in children.items():
            f = self.repo / f"CAD/craft/{part}/workflow.json"
            doc = json.loads(f.read_text()) if f.is_file() else {"steps": []}
            self.write(f"CAD/craft/{part}/workflow.json", json.dumps({**doc, "children": kids}))

    def write(self, path, text):
        (self.repo / path).parent.mkdir(parents=True, exist_ok=True)
        (self.repo / path).write_text(text)

    def blocking(self, it):
        """store.check() less the work the agent has left (not finished), which test_unfinished_work_blocks_a_hand_over covers."""
        return [e for e in store.check(self.db, it) if not e.startswith("not finished: ")]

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

    def note(self, it, text, kind="human", **doc):
        store.add_note(self.db, it, {"text": text, **doc}, kind=kind)

    def history(self, it):
        """Make `it` history, as asking for the next iteration does."""
        return store.new_iteration(self.db, it["project_id"], it["part_id"], parent=it["number"])

    # ---------------------------------------------------------------- carrying forward

    def test_no_criteria_is_inconclusive(self):
        self.assertEqual(compose.verdict([]), "inconclusive")
        self.assertEqual(store.show(self.db, store.address(self.new()))["verdict"], "inconclusive")

    def test_child_shows_what_the_parent_left(self):
        a = self.done(mass=590.0)
        self.note(a, "move the servo inboard")
        self.note(a, "fine", kind="agent")
        up = store.show(self.db, store.address(self.new()))["from_parent"]
        self.assertEqual(up["iteration"], "craft/airframe/1")
        self.assertEqual([(r["kind"], r["text"]) for r in up["reviews"]], [("human", "move the servo inboard"), ("agent", "fine")])
        self.assertEqual([c["id"] for c in up["unmet_criteria"]], ["C1"])
        self.assertEqual([e["quantity"] for e in up["open_estimates"]], ["Servo mass"])

    def test_open_items_must_be_answered_by_the_child_and_the_part_owed(self):
        a = self.done()
        store.add_block(self.db, a, "open", {"items": [
            {"kind": "not checked", "text": "the glue's grip"},
            {"kind": "owed", "part": "craft/boom", "text": "check the bulkhead with the wire's moment"}]})
        self.assertEqual(self.blocking(a), [])
        b = self.done()                                   # the child answers its parent's items, but not the one owed to the boom
        self.assertEqual([i["id"] for i in store.unanswered(self.db, b)], ["craft/airframe/1#1"])
        self.assertTrue(any("do not answer" in e and "#1" in e for e in self.blocking(b)))
        store.add_block(self.db, b, "open", {"items": [{"from": "craft/airframe/1#1", "status": "carried", "how": "no glue data yet"}]})
        self.assertEqual(self.blocking(b), [])
        self.assertEqual([i["id"] for i in store.items_left(self.db, self.new())], ["craft/airframe/2#1"])   # carried: open again
        boom = self.done(part="boom")
        self.assertEqual([i["text"] for i in store.show(self.db, store.address(boom))["items_left"]], ["check the bulkhead with the wire's moment"])
        store.add_block(self.db, boom, "open", {"items": [{"from": "craft/airframe/1#2", "status": "checked", "how": "B8"},
                                                          {"from": "craft/airframe/1#9", "status": "checked", "how": "?"}]})
        self.assertTrue(any("#9, which is not an item left" in e for e in self.blocking(boom)))
        self.assertEqual(store.owed_to(self.db, self.new(part="boom")), [])   # answered by the part once, for all its later iterations
        store.add_block(self.db, boom, "open", {"items": [{"kind": "owed", "text": "no part named"}]})
        self.assertTrue(any("an owed one, and only it, the part" in e for e in self.blocking(boom)))

    def test_an_answer_shows_the_item_it_answers_however_often_carried(self):
        a = self.done()
        store.add_block(self.db, a, "open", {"items": [{"kind": "not checked", "text": "the glue's grip"},
                                                      {"kind": "next", "text": "slim the legs"}]})
        b = self.done()
        store.add_block(self.db, b, "open", {"items": [{"from": "craft/airframe/1#1", "status": "carried", "how": "not touched"},
                                                      {"from": "craft/airframe/1#2", "status": "checked", "how": "10 mm, G6"}]})
        c = self.done()
        left = store.items_left(self.db, c)
        self.assertEqual([(i["kind"], i["text"], i["raised"]) for i in left], [("not checked", "the glue's grip", "craft/airframe/1")])
        store.add_block(self.db, c, "open", {"items": [{"from": "craft/airframe/2#1", "status": "carried", "how": "still no data"}]})
        self.assertEqual(store.origin(self.db, "craft/airframe/2#1")["carried"], 1)
        page = web.report_page(self.db, c)
        self.assertIn("the glue&#x27;s grip", page.replace("'", "&#x27;"))
        self.assertIn("raised in craft/airframe/1, carried 2 times", page)
        self.assertIn("Still open", page)
        self.assertNotIn("Answered here", page)                           # nothing closed in this one
        page = web.report_page(self.db, b)
        self.assertIn("Answered here", page)
        self.assertIn("slim the legs", page)

    def test_a_block_drawn_from_items_needs_them(self):
        it = self.done()
        key = store.add_block(self.db, it, "open", {"items": [{"kind": "next", "text": "x"}]})
        for btype, body in (("open", {"heading": "Next", "body": "- weigh it"}), ("open", {"items": []}), ("open", {"items": ["weigh it"]}), ("list", {"heading": "x"}), ("assumptions", {})):
            with self.assertRaisesRegex(ValueError, 'needs "items"'):
                store.add_block(self.db, it, btype, body)
        with self.assertRaisesRegex(ValueError, 'needs "items"'):
            store.edit_block(self.db, it, key, {"body": "- weigh it"})
        web.report_page(self.db, it)

    def test_figures_carry_labels_and_open_items_show(self):
        a = self.done()
        (store.workspace(a) / "results/a.png").write_bytes(b"png")
        store.sync(self.db, a)
        store.add_block(self.db, a, "figure", {"path": "results/a.png", "caption": "c",
                                               "notes": [{"at": [30, 40], "text": "mass {{results/m.json:mass_g|.0f}} g"}]})
        store.add_block(self.db, a, "open", {"items": [{"kind": "next", "text": "move the servo"}]})
        page = web.report_page(self.db, a)
        self.assertIn('style="left:30.0%;top:40.0%">mass 577 g</span>', page)
        self.assertIn("move the servo", page)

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

    def test_default_parent_skips_abandoned(self):
        a, b = self.done(), self.done()
        self.assertEqual(b["parent_id"], a["id"])
        with self.assertRaisesRegex(ValueError, "only a person"):
            self.note(b, "dead end", kind="agent", abandoned=True)
        self.note(b, "a dead end: the servo cannot reach", abandoned=True)
        self.assertEqual(self.new()["parent_id"], a["id"])
        self.assertIsNone(self.new(root=True)["parent_id"])

    def test_the_report_page_says_where_the_iteration_sits(self):
        j1 = self.done(part="joint")
        a = self.done()
        store.add_dependency(self.db, a, j1, "tilt joint")
        b, c = self.done(), self.new(parent=a["number"])
        self.done(part="joint")
        page = web.report_page(self.db, a)
        strip = page[page.index('<div class="context">'):]
        strip = strip[:strip.index("</div>")]
        self.assertIn("<b>from</b> none", strip)
        self.assertIn(f'<a href="/craft/airframe/{b["number"]}">{b["number"]}</a>, <a href="/craft/airframe/{c["number"]}">', strip)  # every child
        self.assertIn('class="chip stale" href="/craft/joint/1"', strip)    # a part used with a newer iteration
        self.assertIn("craft/joint/2 is newer", strip)
        self.assertIn(f'<b>from</b> <a href="/craft/airframe/{a["number"]}">', web.report_page(self.db, b))
        self.assertIn('<form class="go">', page)                           # every page's bar: go to an address, and jobs
        self.assertIn('class="act jobs" href="/jobs"', web.tree(self.db, "craft", "airframe"))
        self.assertIn('aside.toc', page)                                    # the contents list
        pdf = web.render(self.db, a)
        self.assertFalse(any(x in pdf for x in ('class="context"', 'form class="go"', "aside")))   # none of it is printed

    def test_the_craft_page_leads_with_the_assembly_then_each_part(self):
        joint = self.done(part="joint")
        store.add_block(self.db, joint, "text", {"heading": "Verdict", "body": "**The joint holds.** More text."})
        self.done(part="joint")                                              # its own earlier iteration is not a part used
        self.assertEqual(web.latest(self.db, "craft")[1], None)
        with self.assertRaises(KeyError):
            web.craft(self.db, "nothing")
        self.assertIn("No assembly yet", web.craft(self.db, "craft"))
        frame = self.done()
        store.add_dependency(self.db, frame, joint, "tilt joint")
        store.add_block(self.db, frame, "text", {"heading": "Verdict", "body": "**Closer to viable.** Mass is left."})
        its, top = web.latest(self.db, "craft")
        self.assertEqual((top, sorted(its)), ("airframe", ["airframe", "joint"]))
        page = web.craft(self.db, "craft")
        hero = page[page.index('class="card hero"'):page.index("<h2>Parts</h2>")]   # noqa
        self.assertIn(f'href="/{store.address(frame)}"', hero)
        self.assertIn("<p>Closer to viable.</p>", hero)                      # the verdict's lead sentence
        _, todo, mine = compose.split_notes(store.warnings(self.db, frame))
        self.assertTrue(mine or todo)
        self.assertIn("status not computed yet", hero)                       # a page never audits
        web.STATUS.clear()
        self.addCleanup(web.STATUS.clear)
        saved = store.ROOT
        web.refresh_status(self.db, [frame])                                 # the server's refresher
        hero = web.chips(frame)
        self.assertEqual(f"for you {len(mine)}</b>" in hero, bool(mine))     # counted as the report sorts them
        self.assertEqual(f"for the agent {len(todo)}</b>" in hero, bool(todo))
        self.assertIn("<b>report</b>", hero)
        self.assertIn("updating…", hero)                                     # not known to be current: greyed, never shown as current
        self.assertIn('class="chips stale"', hero)
        store.GENERATION, gen = (lambda: 7), store.GENERATION
        self.addCleanup(setattr, store, "GENERATION", gen)
        with unittest.mock.patch.object(store, "repo_stamp", lambda: 1):
            web.refresh_status(self.db, [frame])
            self.assertNotIn("updating", web.chips(frame))                    # current
            store.GENERATION = lambda: 8                                       # the store changed since
            self.assertIn("updating", web.chips(frame))
        self.assertTrue(web.status_file().is_file())                          # kept beside the store, not in it
        doc = web.status_doc(self.db, frame)
        store.record_hand_over(self.db, frame, {**doc, "decide": {}, "todo": {}})     # handed over with nothing waiting
        self.assertIn("handed over", web.chips(store.find(self.db, store.address(frame))))
        self.assertIn("since then:", web.chips(store.find(self.db, store.address(frame))))   # what has come up since
        self.assertIn('href="/craft/joint/2"', page[page.index("<h2>Parts</h2>"):])
        home = web.index(self.db)
        self.assertIn('href="/craft"', home)
        self.assertIn("2 parts · assembly airframe", home)
        self.assertIn('<a href="/craft">craft</a>', web.tree(self.db, "craft", "joint"))   # the crumb leads to the craft

    def test_the_craft_is_browsed_by_its_assembly_tree(self):
        joint, frame, pod = self.done(part="joint"), self.done(), self.done(part="pod")
        self.assertEqual(web.latest(self.db, "craft")[1], None)            # no tree, and no part uses another
        self.tree({"airframe": ["joint"], "joint": ["pod"]})
        self.assertEqual(store.assembly("craft"), {"airframe": {"joint": {"pod": {}}}})
        self.assertEqual(web.latest(self.db, "craft")[1], "airframe")      # the tree's root is the assembly
        store.add_dependency(self.db, frame, joint, "tilt joint")
        later = self.done(part="joint")                                    # newer than the one the frame was built from
        page = web.craft(self.db, "craft")
        self.assertNotIn('<div class="tree">', page)                       # the shelves carry the set; only the assembly's card is audited
        joints = web.shelf_page(self.db, "craft", "joint", None)
        self.assertIn(f'class="card part inset" href="/{store.address(joint)}"', joints)   # the iteration the assembly used, not the newest
        self.assertIn(f'class="card part" href="/{store.address(later)}"', joints)
        self.assertIn('data-src="/craft?shelf=pod', page)                      # under the joint: its own shelf
        self.assertNotIn("inset", web.shelf_page(self.db, "craft", "pod", None))   # the joint records no use of it
        self.assertNotIn("Not in the assembly", page)
        self.assertIn("no picture of this part yet", joints)               # never the craft's view in its place
        ctx = web.context(self.db, frame)
        self.assertIn(f'<b>contains</b> <a class="chip stale" href="/{store.address(joint)}"', ctx)   # down the tree
        self.assertNotIn("<b>parts used</b>", ctx)                         # the joint is shown once, under contains
        self.assertIn('class="chip unused" href="/craft/pod/', web.context(self.db, joint))
        crumbs = web.report_page(self.db, pod)
        crumbs = crumbs[crumbs.index('<span class="crumbs">'):crumbs.index("</span>", crumbs.index('<span class="crumbs">'))]
        self.assertIn('<a href="/craft/airframe">airframe</a> / <a href="/craft/joint">joint</a> / <a href="/craft/pod">pod</a>', crumbs)
        self.assertEqual(web.lineage("craft", "nowhere"), ())
        self.assertIn('<b>the craft</b> <a href="/craft/airframe/', web.context(self.db, pod))     # a part links up to the craft's pictures
        self.assertNotIn("<b>the craft</b>", web.context(self.db, frame))

    def test_an_assembly_built_from_another_design_of_a_part_than_it_records_is_caught(self):
        self.write("CAD/craft/joint/joint.json", '[{"command": "solid.box", "params": {"size": 1}}]')
        self.write("CAD/craft/joint/workflow.json", '{"steps": []}')
        joint = self.done(part="joint")
        store.snapshot(self.db, joint)
        frame = self.done()
        store.snapshot(self.db, frame)
        store.add_dependency(self.db, frame, joint, "tilt joint")
        self.assertEqual(store.built_differently(self.db, frame), {})               # built with what the joint holds
        self.write("CAD/craft/joint/workflow.json", '{"steps": ["x"]}')                 # a workflow is not the design
        other = self.done()
        store.snapshot(self.db, other)
        store.add_dependency(self.db, other, joint, "tilt joint")
        self.assertEqual(store.built_differently(self.db, other), {})
        self.write("CAD/craft/joint/joint.json", '[{"command": "solid.box", "params": {"size": 2}}]')
        self.write("CAD/craft/joint/block.json", "[]")                               # new in the assembly's: differs too
        third = self.done()
        store.snapshot(self.db, third)
        store.add_dependency(self.db, third, joint, "tilt joint")
        self.assertEqual(store.built_differently(self.db, third), {store.address(joint): ["block.json", "joint.json"]})
        self.assertTrue(any(p.startswith(f"built a different joint from the {store.address(joint)}") for p in store.check(self.db, third)))
        self.tree({"airframe": ["joint"]})
        self.assertIn('class="chip differs"', web.context(self.db, third))
        self.assertIn(f"in airframe/{third['number']}, which built it differently", web.shelf_page(self.db, "craft", "joint", None))

    def test_a_new_iteration_pins_its_children_and_below_the_root_its_siblings(self):
        joint, pod, gear = self.new(part="joint"), self.new(part="pod"), self.new(part="gear")
        self.tree({"airframe": ["joint", "gear"], "joint": ["pod"]})
        frame = self.new()
        roles = lambda it: {d["iteration"]: d["role"] for d in store.dependencies(self.db, it)}   # noqa: E731
        self.assertEqual(roles(frame), {store.address(joint): "child", store.address(gear): "child"})   # its children, at their newest
        j2 = self.new(part="joint")
        self.assertEqual(roles(j2), {store.address(pod): "child", store.address(gear): "context"})    # not the frame above it
        g2 = self.new(part="gear")
        self.assertEqual(roles(self.new())[store.address(g2)], "child")                              # a pin replaces the parent's
        self.assertNotIn(store.address(gear), roles(self.new()))
        g3 = self.new(part="gear")                                           # opened after j2: pin again to take it
        store.pin_tree(self.db, j2)
        self.assertEqual(roles(j2)[store.address(g3)], "context")
        self.assertFalse(store.frozen(self.db, g3))                          # a sibling's context pin is not a use
        store.set_criteria(self.db, j2, json.dumps(CRITERIA))
        store.lock_criteria(self.db, j2)
        self.new(part="gear")
        with self.assertRaisesRegex(sqlite3.Error, "locked"):                # fixed with the criteria
            store.pin_tree(self.db, j2)

    def roles(self, it):
        return {d["iteration"]: d["role"] for d in store.dependencies(self.db, store.find(self.db, store.address(it)))}

    def finish(self, it):
        store.set_criteria(self.db, it, json.dumps(CRITERIA))
        store.lock_criteria(self.db, it)
        self.results(it, mass_g=40.0, gap_mm=3.0)

    def test_parts_are_made_for_an_assembly_opened_first(self):
        self.tree({"airframe": ["joint", "gear"], "joint": ["pod"]})
        j1, g1, p1 = self.new(part="joint"), self.new(part="gear"), self.new(part="pod")
        frame = self.new()
        a = store.address(frame)
        j2 = self.new(part="joint", made_for=a)
        self.assertEqual(j2["made_for"], frame["id"])
        self.assertEqual(self.roles(frame)[store.address(j2)], "child-open")      # the assembly's pin follows its child
        self.assertNotIn(store.address(j1), self.roles(frame))
        self.assertFalse(store.frozen(self.db, j2))                               # an open pin is not a use
        g2 = self.new(part="gear", made_for=a)
        self.assertEqual(self.roles(g2)[store.address(j2)], "context")            # the assembly's set, not the newest
        self.assertEqual(self.roles(j2)[store.address(g2)], "context")            # an earlier sibling re-pins the new one
        self.new(part="gear")                                                      # newer, but made for no assembly
        self.assertEqual(self.roles(j2)[store.address(g2)], "context")
        p2 = self.new(part="pod", made_for=a)                                      # a grandchild: its parent part's iteration pins it
        self.assertEqual(self.roles(j2)[store.address(p2)], "child-open")
        self.assertNotIn(store.address(p2), self.roles(frame))
        with self.assertRaisesRegex(ValueError, "not finished"):                   # the assembly waits for its parts
            store.set_criteria(self.db, frame, json.dumps(CRITERIA))
            store.lock_criteria(self.db, frame)
        for it in (j2, g2, p2):
            self.finish(it)
        self.assertFalse(store.frozen(self.db, j2))                               # locked and run, still not used
        store.lock_criteria(self.db, frame)
        self.assertEqual(self.roles(frame)[store.address(j2)], "child")
        self.assertTrue(store.frozen(self.db, j2))                                # the assembly's lock fixes the set
        self.assertEqual(self.roles(j2)[store.address(p2)], "child")

    def test_a_sibling_reopened_against_a_locked_one_leaves_it_finished(self):
        self.tree({"airframe": ["joint", "gear"]})
        frame = self.new()
        a = store.address(frame)
        j1, g1 = self.new(part="joint", made_for=a), self.new(part="gear", made_for=a)
        self.finish(g1)                                                           # locked against j1
        newer = lambda it: [w for w in store.warnings(self.db, store.find(self.db, store.address(it))) if store.category(w) == "newer_part"]  # noqa: E731
        self.assertEqual(newer(g1), [])
        j2 = self.new(part="joint", made_for=a)                                   # j1 reopened, built against g1
        self.assertEqual(self.roles(j2)[store.address(g1)], "context")
        self.assertEqual(newer(g1), [])                                           # one set: g1 cannot pin j2 back (a cycle)

    def test_attaching_is_refused_where_it_cannot_apply(self):
        self.tree({"airframe": ["joint", "gear"], "joint": ["pod"]})
        frame, other = self.new(), self.new()
        joint = self.new(part="joint", made_for=store.address(frame))
        with self.assertRaisesRegex(ValueError, "already made for"):
            store.attach(self.db, store.find(self.db, store.address(joint)), store.address(other))
        j2 = self.new(part="joint")
        with self.assertRaisesRegex(ValueError, "not a part under"):              # a joint is not under a gear
            store.attach(self.db, store.find(self.db, store.address(self.new(part="pod"))), store.address(self.new(part="gear")))
        store.set_criteria(self.db, other, json.dumps(CRITERIA))
        store.lock_criteria(self.db, other)
        with self.assertRaisesRegex(ValueError, "is locked"):                     # readable, before the trigger
            store.attach(self.db, j2, store.address(other))

    def test_a_part_made_for_no_assembly_is_a_problem_only_when_new(self):
        self.tree({"airframe": ["joint"]})
        self.new()
        joint = self.new(part="joint")
        self.assertTrue(store.unattached(self.db, joint))
        with self.db:
            self.db.execute("UPDATE iteration SET created='2026-12-01T00:00:00' WHERE id=?", (joint["id"],))
        self.assertFalse(store.unattached(self.db, store.find(self.db, store.address(joint))))   # older: not judged

    def test_the_requirements_page_leads_with_the_owners_questions_and_shows_the_latest_results(self):
        with self.assertRaises(KeyError):
            web.requirements_page(self.db, "craft")                                # a craft without the document
        doc = {"requirements": [{"id": "craft-mass", "text": "Mass", "value": "results/m.json:mass_g", "op": "<=", "limit": 580, "limit_text": "≤ 580 g", "unit": "g", "basis": "R0"}],
               "ard": {"groups": ["Mass", "Use"], "entries": [
                   {"id": "R0", "group": "Mass", "title": "All-up mass", "status": "agreed", "by": "owner", "date": "2026-12-24", "checks": ["craft-mass"]},
                   {"id": "R1", "group": "Use", "title": "Rotor <span>", "status": "question", "by": "quad", "ask": "Drop it?"}]}}
        self.write("CAD/craft/requirements.json", json.dumps(doc))
        self.assertEqual(store.ard_problems(doc), [])
        self.tree({"airframe": ["joint"]})
        self.assertIn("No assembly has results yet", web.requirements_page(self.db, "craft"))
        done = self.new()
        self.results(done, mass_g=570.0)
        store.sync(self.db, done)
        self.new()                                                                 # open, with no result: the page keeps to the last that has one
        page = web.requirements_page(self.db, "craft")
        self.assertIn(f'href="/{store.address(done)}"', page)
        self.assertRegex(page, r"≤ 580 g</b>\. Latest: <b class=\"r-pass\">570(\.0)? g · pass")
        self.assertIn("Rotor &lt;span&gt;", page)
        self.assertLess(page.index("Drop it?"), page.index("<h2>Mass</h2>"))
        self.assertIn('href="/craft/requirements">Requirements</a> <span class="count decide">1 need your answer', web.craft(self.db, "craft"))
        r0, r1 = doc["ard"]["entries"]
        for bad, why in (({**r0, "by": "agent"}, "agreed, but does not name the owner"), ({**r0, "checks": []}, "belongs to no entry"),
                         ({**r0, "checks": ["craft-mass", "x"]}, "check x is not in the file"), ({**r0, "status": "ok"}, "status 'ok'"), ({**r0, "id": "R1"}, "listed twice"),
                         ({**r0, "ask": "?"}, 'only a question has one'), ({**r0, "group": "No"}, "is not one of the document's groups")):
            self.assertIn(why, " ".join(store.ard_problems({**doc, "ard": {**doc["ard"], "entries": [bad, r1]}})))
        import sources
        path, checks = "CAD/craft/requirements.json", doc["requirements"]
        self.assertEqual(sources.meaning(path, json.dumps(doc)), sources.meaning(path, json.dumps({"requirements": checks})))   # editing the document is no change to a check
        self.assertNotEqual(sources.meaning(path, json.dumps(doc)), sources.meaning(path, json.dumps({**doc, "requirements": [{**checks[0], "limit": 590}]})))
        real = Path(store.__file__).resolve().parents[1] / "CAD/bicopter/requirements.json"
        self.assertEqual(store.ard_problems(json.loads(real.read_text())), [])     # the bicopter's own

    def test_the_craft_page_shelves_every_iteration_with_the_chosen_set_outlined(self):
        import re
        import web
        self.tree({"airframe": ["joint", "gear"]})
        j1, g1 = self.new(part="joint"), self.new(part="gear")
        f1 = self.new()
        f2 = self.new()
        j2 = self.new(part="joint", made_for=store.address(f2))
        self.new(part="joint")                                              # j3: made for no assembly
        page = web.craft(self.db, "craft")
        self.assertIn('data-src="/craft?shelf=joint&amp;set=craft/airframe/2"', page)   # each shelf loads after the page
        self.assertNotIn("in airframe/2", page[page.index("<h2>Iterations</h2>"):])
        joint = web.shelf_page(self.db, "craft", "joint", None)
        self.assertEqual(re.findall(r"craft/joint/(\d+) ·", joint), ["3", "2", "1"])     # newest on the left
        self.assertIn('class="card part inset"', joint.split("craft/joint/2")[0][-300:])  # f2's set: j2, an open pin
        self.assertIn("in airframe/2", joint)
        self.assertNotIn("to decide", joint)                                            # light cards: no audit
        self.assertIn('href="/craft?set=craft/airframe/1"', web.shelf_page(self.db, "craft", "airframe", None))
        old = web.shelf_page(self.db, "craft", "joint", "craft/airframe/1")
        self.assertIn("in airframe/1", old)
        self.assertNotIn("in airframe/2", old)
        self.assertIn("inset", old.split("craft/joint/1")[0][-300:])                       # f1 pinned j1
        self.assertEqual(web.shelf_page(self.db, "craft", "joint", "craft/joint/1"), joint)   # not an assembly: ignored
        self.assertEqual(web.shelf_page(self.db, "craft", "joint", "craft/airframe/9"), joint)  # missing: ignored
        self.assertEqual(web.craft(self.db, "craft", "craft/airframe/9"), page)

    def test_report_progress_groups_what_is_missing_by_kind(self):
        it = self.new()
        store.set_criteria(self.db, it, json.dumps(CRITERIA))
        self.results(it, mass_g=40.0)
        p = store.report_progress(self.db, it)
        self.assertEqual(p["need"], len(store.completeness(self.db, it)))
        self.assertEqual(p["missing"]["summary"], 4)
        self.assertEqual(p["missing"]["result_missing"], 1)                     # gap_mm has no result
        self.assertEqual(p["missing"]["criteria_unlocked"], 1)
        self.assertEqual(sum(p["missing"].values()), p["need"] - p["have"])
        self.assertEqual(store.missing_clause("summary", 4), "4 summary fields")

    def test_the_jobs_page_counts_workflows_against_their_limit(self):
        page = web.jobs_page({"busy": {"cores": 1, "workflows": 2}, "pools": {"cores": 12, "workflows": 4}, "jobs": [], "done": [], "scopes": True})
        self.assertIn("<b>workflows</b> 2 / 4", page)
        self.assertIn("Workflows: tool commands", page)                               # what a workflow is, on hover

    def test_the_jobs_page_shows_memory_and_disk_with_their_peaks(self):
        listing = {"busy": {"cores": 0}, "pools": {"cores": 12}, "jobs": [], "done": [], "scopes": True, "busy_memory_gb": 0, "memory_gb": 30, "since": 0,
                   "used_memory_gb": None, "peak_memory_gb": 9.0, "disk_used_gb": 400.0, "disk_gb": 500.0, "peak_disk_gb": 450.0}
        page = web.jobs_page(listing)
        self.assertIn('<b>memory</b> 0.0 / 30 GB <span class="peak">peak 9.0</span>', page)     # nothing runs now, and the peak still shows
        self.assertIn('<b>disk</b> 400 / 500 GB <span class="peak">peak 450</span>', page)
        self.assertIn('<u style="left:90.0%">', page)
        self.assertIn("100 GB is free", page)

    def test_every_warning_has_a_category_with_an_audience_and_a_clause(self):
        import ast
        import inspect
        import estimates
        for fn in (store.warnings, estimates.notes):
            src = ast.parse(inspect.getsource(inspect.unwrap(fn)))
            for node in ast.walk(src):
                added = (node.args[0] if isinstance(node, ast.Call) and getattr(node.func, "attr", "") == "append" and getattr(node.func.value, "id", "") == "out"
                         else node.value if isinstance(node, ast.AugAssign) and getattr(node.target, "id", "") == "out" else None)
                if added is None or isinstance(added, (ast.BinOp, ast.Name)):
                    continue                                                    # out = notes + out, or a list returned by a helper
                items = [added.elt] if isinstance(added, ast.ListComp) else [added]
                for x in items:
                    name = getattr(x.func, "id", None) or getattr(x.func, "attr", None) if isinstance(x, ast.Call) else None
                    if name in ("_out_of_date", "notes"):
                        continue
                    self.assertEqual(name, "Note", f"{fn.__name__}: a warning without a category at line {x.lineno}")
                    a = x.args[0]
                    for c in ([a.body, a.orelse] if isinstance(a, ast.IfExp) else [a]):
                        self.assertIn(c.value, store.CATEGORIES)
        for cat, (who, one, many) in store.CATEGORIES.items():
            self.assertIn(who, ("person", "agent", "audit"))
            self.assertTrue(store.clause(cat, 1) and store.clause(cat, 3))
        n = store.Note("newer_part", "depends on x, but y is newer")
        self.assertEqual((store.category(n), store.for_agent(n), str(n)), ("newer_part", True, "depends on x, but y is newer"))
        import copy
        self.assertEqual(copy.deepcopy(n).cat, "newer_part")                    # the audit cache copies its values

    def test_a_check_that_writes_no_number_gives_no_result(self):
        it = self.new()
        store.set_criteria(self.db, it, json.dumps(CRITERIA))
        self.results(it, mass_g=None, gap_mm=3.0)
        rows = {r["id"]: r["result"] for r in store.evaluate(self.db, it)}
        self.assertEqual(rows, {"C1": "not run", "C2": "pass"})              # null is not a pass or a fail, nor a crash
        store.lock_criteria(self.db, it)
        self.results(it, mass_g=None, gap_mm=3.0)
        self.assertEqual([h["runs"] for h in store.history(self.db, it) if h["id"] == "C1"], [[]])   # nor a run in the history

    def test_a_run_is_refused_while_a_pinned_part_differs_in_the_working_copy(self):
        self.write("CAD/craft/joint/joint.json", "[1]")
        self.write("CAD/craft/joint/joint.py", "x = 1\n")
        joint = self.new(part="joint")
        store.snapshot(self.db, joint)
        self.tree({"airframe": ["joint"]})
        frame = self.new()
        self.assertEqual(store.off_pin(self.db, frame), {})
        store.require_pins(self.db, frame)                                          # nothing to refuse
        self.write("CAD/craft/joint/workflow.json", '{"steps": ["changed"], "children": []}')
        self.assertEqual(store.off_pin(self.db, frame), {})                         # its workflow is not its design
        self.write("CAD/craft/joint/plan.json", '{"steps": []}')
        self.assertEqual(store.off_pin(self.db, frame), {})                         # nor by the name it had before 2026-12-27
        self.write("CAD/craft/joint/joint.py", "x = 1   # a comment cannot change a result\n")
        self.write("CAD/craft/joint/joint.json", "[ 1 ]")
        self.assertEqual(store.off_pin(self.db, frame), {})                         # nor layout, nor drawing-only code (sources.meaning)
        self.write("CAD/craft/joint/joint.py", "x = 2\n")
        self.write("CAD/craft/joint/new.json", "[]")
        self.assertEqual(store.off_pin(self.db, frame), {store.address(joint): ["joint.py", "new.json"]})
        with self.assertRaisesRegex(ValueError, r"tool iter new CAD/PROJECT/PART.*\n?.*tool pins craft/airframe/\d+ --checkout"):
            store.require_pins(self.db, frame)
        self.assertEqual(store.off_pin(self.db, joint), {})                         # its own part is free
        self.assertEqual(sorted(store.checkout_pins(self.db, frame)), ["CAD/craft/joint/joint.py", "CAD/craft/joint/new.json"])   # not git: nothing to lose
        self.assertEqual(((self.repo / "CAD/craft/joint/joint.py").read_text(), (self.repo / "CAD/craft/joint/new.json").exists()), ("x = 1\n", False))
        self.assertEqual(store.off_pin(self.db, frame), {})

    def test_flights_apply_only_to_the_root_and_an_aerodynamic_part_needs_its_own_foam(self):
        self.write("CAD/craft/requirements.json", json.dumps({
            "check": ["python3 layout.py", {"run": "python3 sim/fly.py", "level": "assembly"}],
            "requirements": [{"id": "craft-mass", "text": "m", "value": "results/m.json:g", "op": "<=", "limit": 1, "limit_text": "≤ 1", "basis": "b"},
                             {"id": "craft-flies", "text": "f", "value": "results/f.json:n", "op": "<=", "limit": 0, "limit_text": "0", "basis": "b",
                              "level": "assembly"}],
            "faults": [{"name": "heavy", "must_fail": ["craft-mass"]}, {"name": "slow", "must_fail": ["craft-flies"], "level": "assembly"}]}))
        ids = lambda part: [r["id"] for r in store.requirements_doc("craft", part)["requirements"]]   # noqa: E731
        self.assertEqual((ids("airframe"), ids("joint")), (["craft-mass", "craft-flies"], ["craft-mass", "craft-flies"]))   # no tree: all
        self.tree({"airframe": ["joint"]})
        self.assertEqual((ids("airframe"), ids("joint")), (["craft-mass", "craft-flies"], ["craft-mass"]))
        joint = self.new(part="joint")
        self.assertEqual(store.requirements_doc("craft", "joint")["check"], ["python3 layout.py"])
        self.assertEqual(store.requirements_doc("craft", "airframe")["check"], ["python3 layout.py", "python3 sim/fly.py"])
        self.assertEqual([f["name"] for f in store.requirements_doc("craft", "joint")["faults"]], ["heavy"])
        self.assertEqual([c["text"] for c in store.criteria(self.db, joint)["criteria"]], ["m"])   # a new part iteration starts without the flights
        workflow = {"aero": True, "steps": ["python3 CAD/craft/joint/joint.py"]}
        (store.workspace(joint) / "cases").mkdir(parents=True, exist_ok=True)
        (store.workspace(joint) / "cases/workflow.json").write_text(json.dumps(workflow))
        store.sync(self.db, joint)
        self.assertIn("needs an OpenFOAM analysis", store.aero_problems(self.db, joint)[0])
        workflow["steps"].append("python3 sim/run.py configs/duct.json --out {iter}/results/duct.json")
        (store.workspace(joint) / "cases/workflow.json").write_text(json.dumps(workflow))
        store.sync(self.db, joint)
        self.assertIn("no criterion reads a result", store.aero_problems(self.db, joint)[0])
        doc = store.criteria(self.db, joint)
        doc["criteria"].append({"id": "D1", "text": "duct thrust", "value": "results/duct.json:thrust_N", "op": ">=", "limit": 1, "limit_text": "≥ 1 N", "basis": "b"})
        store.set_criteria(self.db, joint, json.dumps(doc))
        self.assertEqual(store.aero_problems(self.db, joint), [])

    def test_the_craft_views_belong_to_the_root_of_the_assembly_tree(self):
        self.write("CAD/craft/requirements.json", json.dumps({"views": [{"path": "results/craft.png", "caption": "The craft"}]}))
        frame, joint = self.done(), self.done(part="joint")
        both = lambda it: [v["path"] for v in store.named_views(self.db, it)]   # noqa: E731
        self.assertEqual((both(frame), both(joint)), (["results/craft.png"], ["results/craft.png"]))   # no tree: every part
        self.tree({"airframe": ["joint"]})
        self.assertEqual((both(frame), both(joint)), (["results/craft.png"], []))     # the root only
        self.assertFalse(any("results/craft.png" in p for p in store.view_problems(self.db, joint)))

    def test_the_audit_is_kept_until_the_store_or_the_working_copy_changes(self):
        import subprocess
        runs = []
        count = store.audited(lambda db, it: runs.append(1) or ["said"])
        a = self.done()
        self.assertEqual((count(self.db, a), count(self.db, a), len(runs)), (["said"], ["said"], 2))   # no git: never kept
        subprocess.run(["git", "init", "-q"], cwd=self.repo, check=True)
        count(self.db, a), count(self.db, a)
        self.assertEqual(len(runs), 3)                                     # kept
        count(self.db, a)[0] = "changed by a caller"
        self.assertEqual(count(self.db, a), ["said"])                      # each caller has its own copy
        store.add_block(self.db, a, "text", {"heading": "x", "body": "y"})
        count(self.db, a)
        self.assertEqual(len(runs), 4)                                     # the database changed
        self.db.execute("UPDATE iteration SET meta=meta WHERE id=?", (a["id"],))   # inside a transaction, not yet committed
        count(self.db, a)
        self.db.commit()                                                   # moved again when it ends: others see it only now
        count(self.db, a)
        self.assertEqual(len(runs), 6)
        self.write("CAD/craft/gen.py", "x = 2  # edited\n")
        count(self.db, a)
        self.assertEqual(len(runs), 7)                                     # a file of the working copy changed
        count(self.db, self.done())
        self.assertEqual(len(runs), 8)                                     # each iteration its own
        saved, store.GENERATION = store.GENERATION, None
        try:
            count(self.db, a), count(self.db, a)
            self.assertEqual(len(runs), 10)                                # outside the server: never kept
        finally:
            store.GENERATION = saved

    def test_one_audit_computes_each_part_once(self):
        runs = []
        inner = store.once(lambda db, it, n=0: runs.append(n) or [n])
        outer = store.once(lambda db, it: inner(db, it) + inner(db, it) + inner(db, it, 1))
        a = self.done()
        self.assertEqual(outer(self.db, a), [0, 0, 1])
        self.assertEqual(runs, [0, 1])                                     # shared within the audit, by arguments
        outer(self.db, a)
        self.assertEqual(runs, [0, 1, 0, 1])                               # a new audit starts afresh
        inner(self.db, a), inner(self.db, a)
        self.assertEqual(len(runs), 6)                                     # outside an audit, nothing is shared

    def test_newer_part_warns_unless_abandoned(self):
        j1 = self.done(part="joint")
        a = self.done()
        store.add_dependency(self.db, a, j1)
        j2 = self.done(part="joint")
        self.assertEqual(store.dependencies(self.db, a)[0]["newer"], "craft/joint/2")
        self.assertTrue(any("but craft/joint/2 is newer" in w for w in store.warnings(self.db, a)))
        self.note(j2, "the coupling slips", abandoned=True)
        self.assertIsNone(store.dependencies(self.db, a)[0]["newer"])
        self.assertFalse(any("is newer" in w for w in store.warnings(self.db, a)))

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
        self.assertEqual((store.refresh(self.db, joint), self.blocking(joint)), ([], []))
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
        self.assertEqual(self.blocking(a), [])
        self.write("CAD/craft/params.py", "limit = 580.0  # a comment\n\nB = {'tray': {'gps': (20.0, [0, 0, 70])}}\n")
        self.assertEqual(self.blocking(a), [])  # changes nothing that could matter
        self.write("CAD/craft/params.py", "limit = 580.0\nB = {'tray': {'gps': (40.0, [0, 0, 70])}}\n")
        s = store.show(self.db, store.address(a))
        self.assertEqual((s["verdict"], {c["result"] for c in s["criteria"]}), ("inconclusive", {"out of date"}))
        self.assertTrue(any("C1, C2: results/m.json is out of date: CAD/craft/params.py changed (B.tray.gps)" in p for p in s["problems"]))
        store.refresh(self.db, a)  # a newer snapshot does not hide it
        self.assertEqual(len(self.blocking(a)), 1)
        self.results(a, mass_g=597.0, gap_mm=3.0)
        self.assertEqual(self.blocking(a), [])

    def test_out_of_date_follows_results_made_from_results(self):
        a = self.done()
        ws = store.workspace(a)
        made = lambda inputs, **v: json.dumps({"tool": "t", "created": self.tick(), "inputs": inputs, **v})  # noqa: E731
        (ws / "results/solve.json").write_text(made({"CAD/craft/gen.py": store.sha(self.repo / "CAD/craft/gen.py")}))
        (ws / "results/m.json").write_text(made({"results/solve.json": store.sha(ws / "results/solve.json")}, mass_g=1.0, gap_mm=3.0))
        store.sync(self.db, a)
        self.assertEqual(self.blocking(a), [])
        self.write("CAD/craft/gen.py", "import json\nimport params\nx = 2\n")
        self.assertIn("CAD/craft/gen.py changed", self.blocking(a)[0])

    def test_result_must_name_its_inputs(self):
        a = self.done()
        self.results(a, mass_g=577.0, gap_mm=3.0, inputs={"tray": "0" * 64})
        self.assertIn("does not name the files", self.blocking(a)[0])
        self.history(a)  # history: told, but not blocked or rejudged
        self.assertEqual((self.blocking(a), store.show(self.db, store.address(a))["verdict"]), ([], "supported"))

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
        self.assertEqual(self.blocking(a), [])

    def test_check_script_in_the_workspace(self):
        a = self.done()
        script = store.workspace(a) / "cases/fit.py"
        script.parent.mkdir()
        for allowance, gap in ((0, 1.0), (2, 3.0), (5, 3.0)):  # the last edit changes no result
            script.write_text(f"allowance = {allowance}\n")
            self.results(a, mass_g=577.0, gap_mm=gap, inputs={"cases/fit.py": store.sha(script)})
        said = [w for w in store.warnings(self.db, a) if "the check changed" in w]
        self.assertEqual(said, ["C2: the check changed after it gave 1.0 (fail); it then gave 3.0 (pass): cases/fit.py (allowance)"])

    def test_one_change_of_the_checks_is_one_line(self):
        a = self.new()
        store.set_criteria(self.db, a, json.dumps(CRITERIA))
        store.lock_criteria(self.db, a)
        self.write("CAD/craft/gen.py", "import json\nimport params\ntolerance = 9\n")
        self.results(a, mass_g=577.0, gap_mm=3.0)
        said = [w for w in store.warnings(self.db, a) if "between locking and the first run" in w]
        self.assertEqual(len(said), 1, said)  # not one line per criterion
        self.assertIn("2 criteria may depend on it (C1, C2)", said[0])
        self.assertIn("2 pass", said[0])

    def test_unfinished_work_blocks_a_hand_over(self):
        a = self.done()
        self.assertTrue(any(e.startswith("not finished: nothing shows that") for e in store.check(self.db, a)))
        self.assertTrue(store.for_agent(next(w for w in store.warnings(self.db, a) if "can fail" in w)))
        page = web.report_page(self.db, a)
        self.assertIn("Not finished", page)
        self.assertLess(page.index("Not finished"), page.index("3. Notes"))
        self.history(a)  # history: what is left is no longer the agent's to do
        self.assertFalse(any(e.startswith("not finished: ") for e in store.check(self.db, a)))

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
        self.assertEqual((b["parent_id"], self.blocking(b)), (a["id"], []))
        key = next(x["key"] for x in store.blocks(self.db, b) if x["type"] == "assumptions")
        item = {"quantity": "Prop mass", "value": "5.5 g", "status": "measured", "source": "scale"}
        store.edit_block(self.db, b, key, {"items": [item]})
        self.assertIn("do not mention: Servo mass", self.blocking(b)[0])
        gone = {"quantity": "Servo mass", "value": "", "status": "dropped", "source": ""}
        with self.assertRaisesRegex(ValueError, "say why"):
            store.edit_block(self.db, b, key, {"items": [item, gone]})
        store.edit_block(self.db, b, key, {"items": [item, {**gone, "source": "no servo in this version"}]})
        self.assertEqual(self.blocking(b), [])
        self.assertEqual(store.carried(self.db, self.new())["open_estimates"], [])

    def test_the_record_keeping_modules_are_not_inputs(self):
        import evidence
        # a result written before the store was reached, as a trial without figures writes it, must name the same code as one after
        for n in ("store", "storedb", "evidence", "compose", "web", "jobs"):     # jobs only says when work runs
            self.assertIn(store.HERE / f"{n}.py", evidence.OWN)
        self.assertNotIn(store.HERE / "cadcheck.py", evidence.OWN)      # a check
        self.assertNotIn(store.HERE / "fem.py", evidence.OWN)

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

    def test_a_complete_report_shows_every_named_view(self):
        views = [{"path": f"results/v{i}.png", "caption": f"view {i}"} for i in (1, 2)] + \
            [{"path": "results/anim/*.gif", "caption": "flight", "min": 2}]
        self.write("CAD/craft/requirements.json", json.dumps({"views": views, "requirements": []}))
        a = self.done()
        lacks = lambda: [e for e in store.check(self.db, a) if "lacks a view" in e]  # noqa: E731
        self.assertEqual(len(lacks()), 3)
        made = json.loads((store.workspace(a) / "results/m.json").read_text())
        (store.workspace(a) / "results/anim").mkdir()
        for f in ("v1.png", "anim/a.gif"):
            png = store.workspace(a) / "results" / f
            png.write_bytes(b"\x89PNG")
            Path(f"{png}.json").write_text(json.dumps({**made, "tool": "draw"}))
        store.sync(self.db, a)
        self.assertEqual(sorted(e.split(": ")[1].split(" (")[0] for e in lacks()), ["results/anim/*.gif", "results/v2.png"])
        self.assertTrue(any("1 of 2" in e for e in lacks()))   # a pattern needs as many matches as its "min"
        for f in ("v2.png", "anim/b.gif"):
            png = store.workspace(a) / "results" / f
            png.write_bytes(b"\x89PNG")
            Path(f"{png}.json").write_text(json.dumps({**made, "tool": "draw"}))
        store.sync(self.db, a)
        self.assertEqual(lacks(), [])
        page = web.report_page(self.db, a)
        self.assertIn('<div class="views">', page)
        self.assertLess(page.index("view 2"), page.index("2. Results"))  # first, under the summary
        self.assertIn("anim/a.gif", page)
        self.assertIn("anim/b.gif", page)                                 # a pattern shows each match
        store.add_block(self.db, a, "figure", {"path": "results/v1.png", "caption": "mine"})
        self.assertNotIn("view 1", web.report_page(self.db, a))  # the author's own figure is not repeated

    def test_a_complete_report_has_the_blocks_the_project_names(self):
        need = [{"type": "text", "heading": "Verdict"}, {"type": "figure", "why": "a picture of the result"}]
        self.write("CAD/craft/requirements.json", json.dumps({"report": {"blocks": need}, "requirements": []}))
        a = self.done()
        lacks = lambda: [e for e in store.check(self.db, a) if "lacks a" in e and "block" in e]  # noqa: E731
        self.assertEqual(len(lacks()), 2)
        self.assertTrue(any("a picture of the result" in e for e in lacks()))
        store.add_block(self.db, a, "text", {"heading": "Notes", "body": "x"})
        self.assertEqual(len(lacks()), 2)                                  # the heading must match
        store.add_block(self.db, a, "text", {"heading": "verdict", "body": "x"})
        self.assertEqual(len(lacks()), 1)                                  # case ignored
        made = json.loads((store.workspace(a) / "results/m.json").read_text())
        png = store.workspace(a) / "results/f.png"
        png.write_bytes(b"\x89PNG")
        Path(f"{png}.json").write_text(json.dumps({**made, "tool": "draw"}))
        store.sync(self.db, a)
        store.add_block(self.db, a, "figure", {"path": "results/f.png", "caption": "f"})
        self.assertEqual(lacks(), [])

    def test_the_part_page_shows_how_complete_each_report_is(self):
        self.write("CAD/craft/requirements.json", json.dumps({"report": {"blocks": [{"type": "text", "heading": "Verdict"}]},
                                                             "views": [{"path": "results/v.png", "caption": "v"}], "requirements": []}))
        a = self.done()
        els = dict(store.completeness(self.db, a))
        self.assertFalse(els["text block Verdict"])
        self.assertFalse(els["view results/v.png"])
        self.assertFalse(els["ranges run"])
        before = sum(els.values())
        store.add_block(self.db, a, "text", {"heading": "Verdict", "body": "x"})
        els = dict(store.completeness(self.db, a))
        self.assertTrue(els["text block Verdict"])
        self.assertEqual(sum(els.values()), before + 1)
        page = web.tree(self.db, *store.address(a).split("/")[:2])
        self.assertIn(f">{before + 1}/{len(els)}<", page)
        self.assertIn("lacks: ", page)
        self.assertNotIn(">supported<", page)

    def test_a_part_shows_its_own_subassembly(self):
        a = self.done()
        (store.workspace(a) / "cases").mkdir(exist_ok=True)
        workflow = {"steps": [], "views": [{"path": f"results/fig/p{i}.png", "caption": f"part view {i}"} for i in (1, 2)]}
        (store.workspace(a) / "cases/workflow.json").write_text(json.dumps(workflow))
        store.sync(self.db, a)
        self.assertEqual(sum("lacks a view of the part's subassembly" in e and "run the workflow" in e for e in store.check(self.db, a)), 2)
        made = json.loads((store.workspace(a) / "results/m.json").read_text())
        (store.workspace(a) / "results/fig").mkdir()
        for i in (1, 2):
            png = store.workspace(a) / f"results/fig/p{i}.png"
            png.write_bytes(b"\x89PNG")
            Path(f"{png}.json").write_text(json.dumps({**made, "tool": "draw"}))
        store.sync(self.db, a)
        self.assertFalse(any("lacks a view" in e for e in store.check(self.db, a)))
        page = web.report_page(self.db, a)
        self.assertIn("The part&#x27;s subassembly", page.replace("'", "&#x27;"))
        self.assertLess(page.index("part view 2"), page.index("2. Results"))

    @unittest.skipUnless(compose.CHROME, "needs Google Chrome")
    def test_an_open_page_keeps_the_readers_place_and_its_pictures_when_it_changes(self):
        """In a real browser: text and a taller block arrive above the reader, a row changes, and a picture that stayed is the same element."""
        rows = lambda extra, last: "".join(f"<p style='height:300px'>{w}</p>" for w in extra + ["one", "two", "three"]) + f"<figure id=f><img src='x.png?v=1' style='height:200px'></figure><details><summary>s</summary>d</details><p id=here style='height:900px'>reading</p><p style='height:3000px'>{last}</p>"
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        page = Path(folder.name) / "place.html"
        page.write_text(f"<!doctype html><body>{rows([], 'old')}" + web.MORPH + "<script>\n"
            "const img = document.querySelector('img'), here = document.querySelector('#here'); document.querySelector('details').open = true;\n"
            "scrollTo(0, 1150); const was = here.getBoundingClientRect().top;\n"
            f"const fresh = new DOMParser().parseFromString({json.dumps(rows(['new', 'newer'], 'fresh'))}, 'text/html').body;\n"
            "document.querySelectorAll('script').forEach(s => fresh.append(document.importNode(s, true)));\n"
            "holdPlace(() => morph(document.body, fresh));\n"
            "document.title = JSON.stringify({moved: Math.round(here.getBoundingClientRect().top - was), same: img === document.querySelector('img'),"
            " open: document.querySelector('details').open, text: document.body.textContent.includes('fresh') && document.body.textContent.includes('newer')});\n"
            "</script></body>")
        out = subprocess.run([compose.CHROME, "--headless=new", "--disable-gpu", f"--user-data-dir={page.parent}/chrome", "--window-size=1000,700", "--dump-dom", page.as_uri()],
                             capture_output=True, text=True, timeout=60).stdout
        self.assertEqual(json.loads(html.unescape(re.search(r"<title>(.*?)</title>", out)[1])), {"moved": 0, "same": True, "open": True, "text": True})

    def test_pages_render(self):
        a = self.done(mass=590.0)
        self.note(a, "use <b> bolts")
        self.note(a, "fine", kind="agent")
        b = self.new()  # draft criteria, no meta, no results
        page = web.report_page(self.db, b)
        for text in ("Carried from iteration 1", "use &lt;b&gt; bolts", "they are not locked yet", "Still estimates"):
            self.assertIn(text, page)
        page = web.report_page(self.db, a)
        self.assertIn("Agent", page)
        self.assertIn("use &lt;b&gt; bolts", page)
        self.assertNotIn("Carried from", page)
        self.assertTrue(all("?v=" in x for x in re.findall(r'<img src="[^"]*/files/[^"]*"', page)))
        web.tree(self.db, "craft", "airframe")
        web.report_page(self.db, self.new(part="empty"))

    def test_the_report_leads_with_the_verdict_and_folds_the_detail(self):
        a = self.done(mass=590.0)
        page = web.report_page(self.db, a)
        order = [page.index(s) for s in ("1. Summary", "2. Results", "3. Notes", "Intent, hypothesis and criteria", "Provenance")]
        self.assertEqual(order, sorted(order))
        self.assertIn('<details class="more"><summary><h2>', page)
        self.assertNotIn("<details class=\"more\" open>", page)
        self.assertIn('<details class="more" open>', web.render(self.db, a, full=True))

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
        self.assertIn("C1, C2: results/m.json is out of date: it was made before the criteria were locked. Run it again", self.blocking(it))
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
        self.assertIn("the checks differ from those of craft/joint/1: CAD/craft/params.py (EXEMPT)", said)
        page = web.report_page(self.db, pod)
        for text in ("Checks changed since craft/joint/1", "Estimates in the parts used"):
            self.assertIn(text, page)
        store.add_block(self.db, pod, "assumptions", {"items": [
            {"quantity": "Servo mass", "value": "14 g", "status": "measured", "source": "scale"}]})
        self.assertEqual(store.inherited_estimates(self.db, pod), [])
        self.assertFalse(any("reviewed" in w for w in store.warnings(self.db, pod)))  # a part used needs no approval

    def test_a_child_uses_the_newest_iteration_of_each_part(self):
        j1 = self.done(part="joint")
        pod = self.new(part="pod")
        store.add_dependency(self.db, pod, j1)
        self.new(part="joint")
        self.assertTrue(any("but craft/joint/2 is newer" in w and store.for_agent(w) for w in store.warnings(self.db, pod)))
        store.add_dependency(self.db, pod, store.find(self.db, "craft/joint/2"))
        said = " ".join(store.warnings(self.db, pod))
        self.assertNotIn("is newer", said)
        child = store.new_iteration(self.db, "craft", "pod")
        self.assertEqual([d["iteration"] for d in store.dependencies(self.db, child)], ["craft/joint/2"])

    # ---------------------------------------------------------------- trials and faults

    def tried(self):
        """An iteration with a workflow and its results, whose design is 580 g."""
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

    def test_a_changed_check_is_run_as_locked_and_needs_a_reason(self):
        rules = "CHECK_RULES = ('limit',)\nlimit = {}\nB = {{'tray': {{'wall': 0.0}}}}\n"
        it = self.tried_with(rules.format(580.0))
        self.write("CAD/craft/params.py", rules.format(590.0).replace("0.0}", "0.0, 'x': 1}"))  # the design changes too
        self.measure(it)
        said = store.warnings(self.db, it)
        self.assertTrue(any("Which criteria that reaches is not known" in w and "`tool impact" in w for w in said), said)
        self.assertTrue(store.for_agent(next(w for w in said if "no reason given" in w and "params.py" in w)))
        r = trials.impact(self.db, it, say=lambda s: None)
        self.assertEqual([m[0] for m in r["moved"]], ["C1"])  # only the mass reads the limit
        self.assertIsNone(r["stale"])
        self.assertIn("B", (self.repo / "CAD/craft/params.py").read_text())  # the working tree is left alone
        said = store.warnings(self.db, it)
        self.assertTrue(any("Run as locked, it moves C1" in w for w in said), said)
        self.assertIsNone(store.impact(self.db, it)["failed"])
        for k in store.check_changes(self.db, it):
            store.add_note(self.db, it, {"text": "the limit was wrong", "checks": [k]}, kind="agent")
        self.assertFalse(any("no reason given" in w for w in store.warnings(self.db, it)))
        with self.assertRaisesRegex(ValueError, "no check rules changed"):
            store.add_note(self.db, it, {"text": "x", "checks": ["CAD/craft/requirements.json"]}, kind="agent")
        self.write("CAD/craft/params.py", rules.format(595.0))
        said = store.warnings(self.db, it)
        self.assertTrue(any("changed again" in w for w in said), said)
        self.assertTrue(any("no reason given" in w and "params.py" in w for w in said))

    def test_a_trial_names_its_changes_before_any_snapshot(self):
        self.craft()
        it = self.new()
        self.wrote(it, criteria=CRITERIA["criteria"])
        self.assertEqual(store.source_rows(self.db, it), [])
        self.run_trial(it, "light", {"limit": "500.0"})
        self.assertEqual(store.trial_changes(self.db, it, store.trials(self.db, it)[0]), [("limit", "500.0", "580.0")])
        # a file the design has run only since the trial: kept with the design, not with the trial
        t = store.trials(self.db, it)[0]
        file = "CAD/craft/params.py"
        self.assertIn(file, store.source_text(self.db, it))
        self.db.execute("DELETE FROM trial_source WHERE trial_id=? AND path=?", (t["id"], file))
        self.db.execute("UPDATE trial SET changes=? WHERE id=?", (json.dumps({f"{file}:limit": "500.0"}), t["id"]))
        self.assertEqual(store.trial_changes(self.db, it, store.trials(self.db, it)[0]), [("limit", "500.0", "580.0")])

    def test_measures_are_compared_across_trials_not_judged(self):
        self.craft()
        it = self.new()
        ms = [{"id": "M1", "text": "Mass", "value": "results/m.json:mass_g", "unit": "g", "fmt": ".1f", "better": "lower"},
              {"id": "M2", "text": "Gap", "value": "results/m.json:gap_mm", "fmt": ".1f"}]
        for bad, said in (([{**ms[0], "id": "C1"}], "a criterion has that id"), ([{**ms[0], "better": "less"}], "lower or higher"),
                          ([{"id": "M3", "text": "x"}], "missing"), ([{**ms[0], "value": "try/a/m.json:x"}], "not of a trial")):
            with self.assertRaisesRegex(ValueError, said):
                self.wrote(it, criteria=CRITERIA["criteria"], measures=bad)
        self.wrote(it, criteria=CRITERIA["criteria"], measures=ms)
        store.drop_criterion(self.db, it, "craft-fit", "for the test")
        self.measure(it)
        store.lock_criteria(self.db, it)
        self.measure(it)
        self.assertEqual([(m["id"], m["shown"], m["result"]) for m in store.measured(self.db, it)], [("M1", "577.0", "measure"), ("M2", "3.0", "measure")])
        self.run_trial(it, "light", {"limit": "500.0", "B.tray.wall": "0.5"})
        light = store.trials(self.db, it)[0]
        self.assertEqual([(r["id"], r["shown"]) for r in store.trial_rows(self.db, it, light) if r["result"] == "measure"], [("M1", "497.0"), ("M2", "3.0")])
        self.assertEqual(store.best([580.0, 497.0], "lower"), {1})
        self.assertEqual(store.best([3.0, 3.0], "lower"), set())
        self.assertEqual(store.best([1.0, 2.0], None), set())
        summary = web.trial_summary(self.db, it)
        self.assertEqual(summary["best"], [{1}, set()])
        self.assertIn("<b>497.0</b>", web.report_page(self.db, it))
        self.assertIn("M1 Mass, g (lower is better)", web.report_page(self.db, it))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            import importlib.machinery
            import importlib.util
            loader = importlib.machinery.SourceFileLoader("tool_cli", str(store.HERE / "tool"))
            tool = importlib.util.module_from_spec(importlib.util.spec_from_loader("tool_cli", loader))
            loader.exec_module(tool)
            tool.print_trials(self.db, it)
        self.assertRegex(out.getvalue(), r"M1\s+Mass\s+lower is better\s+577\.0\s+497\.0\+")

    def test_a_view_with_a_section_is_drawn_full_width_after_the_grid(self):
        import compose
        d = compose.Doc(".")
        compose.render(d, {"title": "t", "subject": "s", "prepared_by": "p", "summary": "", "id": "x/y/1", "blocks": []},
                       {"intent": "", "hypothesis": "", "criteria": []}, {"locked_at": None, "sha256": None}, [], [],
                       lambda used: "", "cmd", "note", views=[{"path": "a.png", "caption": "A", "part": True},
                                                              {"path": "e.png", "caption": "E", "part": True, "section": "Exploded"},
                                                              {"path": "b.png", "caption": "B", "part": True}])
        page = "".join(d.parts)
        grid, wide = page.index('<div class="views">'), page.index('<div class="view-wide">')
        self.assertLess(page.index("a.png"), page.index("b.png"))
        self.assertLess(page.index("b.png"), wide)               # the grid's views first, the sectioned one after
        self.assertLess(grid, page.index("Exploded"))
        self.assertGreater(page.index("e.png"), wide)

    def test_a_trial_has_its_own_page_linked_from_the_iteration(self):
        it = self.tried()
        self.run_trial(it, "light", {"limit": "500.0", "B.tray.wall": "0.5"}, note="thinner")
        light = store.trials(self.db, it)[0]
        png = self.repo / "fig.png"
        png.write_bytes(b"\x89PNG fake")
        self.db.execute("INSERT INTO trial_file (trial_id, path, sha256) VALUES (?, ?, ?)", (light["id"], "results/fig/joint.png", store.put_object(png)))
        self.db.commit()
        n = store.address(it).split("/")[-1]
        report = web.report_page(self.db, it)
        self.assertIn(f'href="{n}/try/light"', report)              # the trials table
        self.assertIn('<a href="#design-trials">1 design trial</a>', report)   # the context strip points to it
        page = web.trial_page(self.db, it, "light")
        self.assertIn("<code>limit</code>: 500.0, not 580.0", page)
        self.assertIn('src="light/files/results/fig/joint.png"', page)   # relative to /P/Q/N/try/light
        self.assertIn("<p class='lead'>thinner</p>", page)             # the question leads, before anything else
        self.assertLess(page.index("class='lead'"), page.index("It is not evidence"))
        self.db.execute("UPDATE trial SET note=?, changes=? WHERE id=?", ("Does it **hold**?\n\nIt held.\n\n- by far", json.dumps({"tool.py:ARM.tilt": "5"}), light["id"]))
        self.db.commit()
        (self.repo / "tool.py").write_text("ARM = {'tilt': 0}\n")
        said = web.trial_page(self.db, it, "light")
        self.assertIn("<p class='lead'>Does it <strong>hold</strong>?</p>", said)
        self.run_trial(it, "heavy", {"limit": "600.0"}, note="thicker")
        self.assertIn('<li><a href="heavy">heavy</a> thicker</li>', web.trial_page(self.db, it, "light"))
        self.assertIn("<li>by far</li>", said)                           # the reading, as Markdown
        self.assertIn("<code>ARM.tilt</code>: 5, not 0", said)           # a value set in a tool's file is told too
        store.add_block(self.db, it, "text", {"body": "See `try/light`."})
        self.assertIn(f'See <a href="{n}/try/light">light</a>.', web.report_page(self.db, it))
        self.assertNotIn("by far", web.report_page(self.db, it))         # the table keeps to the question
        self.assertIn("<h2>Changed from the design</h2>", page)          # what moved comes before the full table
        self.assertLess(page.index("Changed from the design"), page.index("All criteria and measures"))
        url = os.environ["DRONESHIP_URL"] + "/" + store.address(it)
        with urllib.request.urlopen(url + "/try/light/files/results/fig/joint.png") as r:
            self.assertEqual(r.read(), b"\x89PNG fake")
        with urllib.request.urlopen(url + "/try/light") as r:
            self.assertIn(b"Trial light", r.read())
        with self.assertRaises(KeyError):
            web.trial_page(self.db, it, "nothing")
        self.assertNotIn("/try/", web.render(self.db, it))           # the PDF's report has no links to trial pages

    def test_revert_puts_back_only_the_check(self):
        old = "X = 1\nlim = 5\ndef check():\n    return lim\n\nif __name__ == '__main__':\n    print(check())\n"
        now_ = "X = 2\nlim = 9\ndef check():\n    return lim * 2\ndef extra():\n    pass\n\nif __name__ == '__main__':\n    print(check())\n"
        got = sources.revert(now_, old, ["lim", "check", "extra"])
        self.assertEqual(got, "X = 2\nlim = 5\ndef check():\n    return lim\n\nif __name__ == '__main__':\n    print(check())\n")
        with self.assertRaises(ValueError):
            sources.revert(now_, old, ["(script)"])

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

    def test_a_caught_fault_stops_early(self):
        it = self.tried()
        self.write("CAD/craft/late.py", "raise SystemExit('a later step ran')\n")
        workflow = store.workspace(it) / "cases/workflow.json"
        workflow.parent.mkdir(exist_ok=True)
        workflow.write_text(json.dumps({"steps": ["python3 CAD/craft/measure.py {iter}", "python3 CAD/craft/late.py"],
                                    "faults": [{"name": "heavy", "set": {"limit": "700.0"}, "must_fail": ["C1"]}]}))
        said = []
        got = [f for f in trials.faults(self.db, it, say=said.append, jobs=1) if f["name"] == "heavy"]
        self.assertEqual([(f["caught"], f["stopped"]) for f in got], [(True, None)])  # late.py never ran
        self.assertTrue(any("stopped early" in s for s in said))
        workflow.write_text(json.dumps({"steps": ["python3 CAD/craft/measure.py {iter}", "python3 CAD/craft/late.py"],
                                    "faults": [{"name": "light", "set": {"limit": "581.0"}, "must_fail": ["C1"]}]}))
        got = [f for f in trials.faults(self.db, it, say=lambda s: None, jobs=1) if f["name"] == "light"]
        self.assertEqual([f["stopped"] for f in got], ["python3 CAD/craft/late.py"])  # not caught: it goes on

    def test_a_trial_can_be_restored(self):
        it = self.tried()
        self.run_trial(it, "light", {"limit": "500.0"})
        out = trials.restore(self.db, store.trials(self.db, it)[0], store.ROOT / "back")
        self.assertIn("limit = 500.0", (out / "CAD/craft/params.py").read_text())

    def test_faults_must_be_caught_and_stay_current(self):
        it = self.tried()
        workflow = store.workspace(it) / "cases/workflow.json"
        workflow.parent.mkdir(exist_ok=True)
        fault = lambda value, name="heavy": workflow.write_text(json.dumps({"faults": [  # noqa: E731
            {"name": name, "set": {"limit": value}, "must_fail": ["C1"]}]}))
        self.assertEqual(store.never_failed(self.db, it), ["C1", "C2"])
        fault("581.0")
        self.assertEqual([(f["shown"], f["caught"]) for f in trials.faults(self.db, it, say=lambda s: None)], [("578.0", False), ("30.0", True)])
        self.assertTrue(any('"heavy" was not caught' in p for p in self.blocking(it)))
        fault("700.0")
        self.assertEqual([(f["shown"], f["now"], f["caught"]) for f in trials.faults(self.db, it, say=lambda s: None)], [("697.0", "577.0", True), ("30.0", "0.0", True)])
        self.assertFalse(any("not caught" in p for p in self.blocking(it)))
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
        self.assertTrue(any('"a bit heavy" was taken out of the workflow after C1 did not catch it' in w for w in store.warnings(self.db, it)))
        workflow.write_text(json.dumps({"faults": [{"name": "x", "must_fail": ["C9"]}]}))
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

    def test_an_estimate_whose_steps_the_workflow_lacks_is_named(self):
        it = self.estimated({"id": "battery", "low": 4, "high": 8, "sets": ["M.a"], "steps": ["other.py"]})
        trials.ranges(self.db, it, say=lambda s: None)
        self.assertEqual(store.trials(self.db, it, "range"), [])  # not tried: the workflow could not show its effect
        battery = estimates.effects(self.db, it)["estimates"][0]
        self.assertTrue(battery["outside"])
        self.assertEqual(estimates.how(battery), ["not in this workflow: none of its steps (other.py) is one of the workflow's"])
        self.assertFalse(any("not tested on this design" in w for w in store.warnings(self.db, it)))  # nothing left to run here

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
        trials.ranges(self.db, it, only=["nothing", "mot"], say=lambda s: None)  # --only repeated: any of them
        self.assertEqual(runs(), 7)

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
        self.assertEqual((ran[0], sorted(ran[1:]), fx["motor"]["with"]), ("group g", ["battery high", "motor high"], []))  # ends at once
        self.assertAlmostEqual(fx["motor"]["used"], 5 / 12)
        self.assertEqual(self.ranged(it)[1], [])

        g = fx["groups"] if "groups" in fx else estimates.effects(self.db, it)["groups"]
        self.assertTrue(g["g"]["ran"])
        self.assertFalse(any("run together, each at its worse end" in w for w in store.warnings(self.db, it)))   # 0.67 of the margin, not over it
        it = self.estimated({**one, "id": "battery", "high": 12, "sets": ["M.a"]}, {**one, "id": "motor", "high": 13, "sets": ["M.b.0"]})
        self.ranged(it)
        self.assertTrue(any("run together, each at its worse end, battery, motor overturn C1" in w for w in store.warnings(self.db, it)))

    def test_a_range_is_run_again_when_its_estimate_gains_a_step(self):
        it = self.estimated({"id": "motor", "low": 2, "high": 14, "sets": ["M.b.0"], "steps": ["measure.py"]})
        self.assertEqual(len(self.ranged(it)[1]), 2)
        t = store.trials(self.db, it, "range")[0]
        workflow = trials.workflow(it)["steps"]
        self.assertEqual(estimates.short(t, workflow), [])
        self.assertEqual(estimates.short(t, workflow + ["python3 more.py"]), ["not run then: python3 more.py"])
        with self.db:
            self.db.execute("UPDATE trial SET steps='[]' WHERE id=?", (t["id"],))   # as if it had run before the step was named
        self.assertTrue(estimates.effects(self.db, it)["estimates"][0]["stale"])
        self.assertEqual(len(self.ranged(it)[1]), 1)
        self.assertEqual(self.ranged(it)[1], [])

    def test_a_step_that_sets_its_own_value_is_left_out_of_that_estimates_range(self):
        steps = ["python3 a.py --out r/m.json", "python3 a.py --out r/corner.json --set x.thrust=6"]
        thrust, lag = {"fixed_by": ["--set x.thrust="], "steps": ["a.py"]}, {"steps": ["a.py"]}
        self.assertEqual((estimates.steps_of(thrust, steps), estimates.steps_of(lag, steps)), (steps[:1], steps))
        self.assertEqual(estimates.steps_of({"fixed_by": ["--set x.thrust="]}, steps), steps[:1])   # with no "steps" too
        it = self.estimated({"id": "motor", "low": 2, "high": 14, "sets": ["M.b.0"], "fixed_by": ["measure.py"]})   # the workflow's only step
        self.assertEqual(self.ranged(it)[1], [])
        self.write("CAD/craft/estimates.json", json.dumps({"estimates": [{"id": "e", "quantity": "e", "basis": "b", "settle": "s", "low": 0, "high": 99, "sets": ["M.a"], "fixed_by": "--set"}]}))
        with self.assertRaisesRegex(ValueError, "is a list of texts"):
            estimates.listed(self.db, it)

    def test_calculated_ends_must_agree_with_the_checks(self):
        it = self.estimated({"id": "motor", "low": 2, "high": 30, "sets": ["M.b.0"], "calc": ["nothing"]})
        with self.assertRaisesRegex(ValueError, "names no command to calculate"):
            estimates.listed(self.db, it)
        doc = json.loads((self.repo / "CAD/craft/estimates.json").read_text())
        doc["estimates"][0]["calc"] = ["measure.py"]
        self.write("CAD/craft/estimates.json", json.dumps({**doc, "calc": "python3 CAD/craft/sums.py {iter}"}))
        self.write("CAD/craft/sums.py", self.CALC)
        fx, ran = self.ranged(it)
        self.assertEqual((ran[0], sorted(ran[1:])), ("calculated", ["motor high", "motor low"]))
        self.assertEqual((fx["motor"]["effects"][0]["shown"], fx["motor"]["calculated"], fx["motor"]["stale"]), ("592.0", ["C1"], []))
        self.assertEqual(self.ranged(it)[1], [])
        self.write("CAD/craft/sums.py", self.CALC.replace("- 3", "- 4"))
        store.refresh(self.db, it)
        self.assertTrue(estimates.effects(self.db, it)["estimates"][0]["stale"])
        with self.assertRaisesRegex(ValueError, "the calculation gives C1 = 567, the checks 568"):
            self.ranged(it)
        fx, ran = self.ranged(it, full=True)
        self.assertEqual((sorted(ran), fx["motor"]["calculated"], fx["motor"]["stale"]), (["motor high", "motor low"], [], []))  # ends at once

    def test_an_edit_no_trial_step_reads_leaves_its_runs_current(self):
        it = self.tried_with("CHECK_RULES = ()\nlimit = 580.0\nB, c = {'tray': {'wall': 0.0}}, 1\n")
        self.write("CAD/craft/draw.py", "def picture():\n    return 1\n")   # code only a drawing step would read
        store.snapshot(self.db, it, ["CAD/craft/draw.py"])
        trials.faults(self.db, it, say=lambda s: None)
        t = store.trials(self.db, it, "fault")[0]
        read = store.trial_reads(self.db, t)
        self.assertIn("CAD/craft/params.py", read)                        # recorded with the trial, from its own trace
        self.assertNotIn("CAD/craft/draw.py", read)
        self.assertIn("CAD/craft/draw.py", store.source_text(self.db, it))   # tracked, so only trial_read keeps it out
        held = dict(self.db.execute("SELECT path, sha256 FROM trial_read WHERE trial_id=?", (t["id"],)).fetchall())
        self.assertEqual(held["CAD/craft/measure.py"], store.sha(self.repo / "CAD/craft/measure.py"))
        self.write("CAD/craft/draw.py", "def picture():\n    return 2\n")
        store.sync(self.db, it)
        self.assertEqual(store.trial_changes(self.db, it, t, own=False), [])
        self.assertFalse(any("earlier state" in w for w in store.warnings(self.db, it)))
        self.write("CAD/craft/params.py", (self.repo / "CAD/craft/params.py").read_text().replace("580.0", "570.0"))
        store.sync(self.db, it)                             # a file its steps read still counts
        self.assertTrue(any("earlier state" in w for w in store.warnings(self.db, it)))

    def test_what_a_trial_read_is_unknown_unless_every_step_was_traced(self):
        it = self.tried_with("CHECK_RULES = ()\nlimit = 580.0\nB, c = {'tray': {'wall': 0.0}}, 1\n")
        trials.faults(self.db, it, say=lambda s: None, again=True)        # --again still goes through the cache: traced
        t = store.trials(self.db, it, "fault")[0]
        self.assertEqual(t["traced"], 1)
        self.assertIn("CAD/craft/params.py", store.trial_reads(self.db, t))
        os.environ["DRONESHIP_NOCACHE"] = "1"                              # every step anew: still traced
        try:
            trials.faults(self.db, it, say=lambda s: None, again=True)
        finally:
            del os.environ["DRONESHIP_NOCACHE"]
        t = store.trials(self.db, it, "fault")[0]
        self.assertEqual(t["traced"], 1)
        self.db.execute("UPDATE trial SET traced=0 WHERE id=?", (t["id"],))   # as a trial from before trial_read, or with an untraced step
        t = store.trials(self.db, it, "fault")[0]
        self.assertIsNone(store.trial_reads(self.db, t))                  # so every file counts, whatever older records say
        self.assertTrue(store.counted(None, "CAD/craft/draw.py"))
        self.assertTrue(store.counted({"CAD/craft/params.py"}, "CAD/craft/part.scad"))   # another program's input is never left out
        self.assertFalse(store.counted({"CAD/craft/params.py"}, "CAD/craft/draw.py"))

    def test_a_failed_step_leaves_the_reads_unknown(self):
        record = []
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "ok.py").write_text("print(1)\n")
            (root / "bad.py").write_text("raise SystemExit(3)\n")
            home = root / "cache"
            trials.run_steps(root, root, ["python3 ok.py", "python3 bad.py"], {}, lambda m: None, cache=home, jobs=1, record=record)
        self.assertIsInstance(record[0], dict)
        self.assertIsNone(record[1])

    def test_a_file_looked_for_and_absent_is_kept_as_read(self):
        it = self.tried_with("CHECK_RULES = ()\nlimit = 580.0\nB, c = {'tray': {'wall': 0.0}}, 1\n")
        self.write("CAD/craft/look.py", "import os, subprocess\nsubprocess.run(['touch', 'CAD/craft/absent.json'])\n"
                   "subprocess.run(['true', 'CAD/craft/absent.json'])\nos.remove('CAD/craft/absent.json')\n")   # a working file handed to a solver, then removed
        trials.run(self.db, it, "looks", kind="try", then=["python3 CAD/craft/look.py"], say=lambda s: None)
        t = store.trials(self.db, it, "try")[-1]
        held = dict(self.db.execute("SELECT path, sha256 FROM trial_read WHERE trial_id=?", (t["id"],)).fetchall())
        self.assertIn("CAD/craft/absent.json", held)      # read, and gone by the step's end: kept, with no hash
        self.assertIsNone(held["CAD/craft/absent.json"])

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
        self.assertEqual((fx["estimates"][0]["missing"], fx["estimates"][0]["outside"]), ([], True))  # no step of this workflow reads it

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

    def test_a_store_that_listed_trial_kinds_is_upgraded(self):
        it = self.tried()
        self.run_trial(it, "light", {"limit": "500.0"})
        old = self.db.execute("SELECT sql FROM sqlite_master WHERE name='trial'").fetchone()["sql"]
        self.db.execute("PRAGMA foreign_keys = OFF")
        self.db.execute("CREATE TABLE t " + old[old.index("("):].replace("kind TEXT NOT NULL,", "kind TEXT NOT NULL CHECK (kind IN ('try', 'fault')),"))
        for s in ("INSERT INTO t SELECT * FROM trial", "DROP TABLE trial", "ALTER TABLE t RENAME TO trial"):
            self.db.execute(s)
        self.db.commit()
        self.db.close()
        self.db = store.connect()
        self.addCleanup(self.db.close)
        self.assertEqual([r["shown"] for r in store.trial_rows(self.db, it, store.trials(self.db, it)[0])][0], "497.0")
        self.run_trial(it, "r", kind="range")
        self.run_trial(it, "i", kind="impact")
        self.assertNotIn("CHECK", self.db.execute("SELECT sql FROM sqlite_master WHERE name='trial'").fetchone()["sql"])
        with self.assertRaisesRegex(ValueError, "not 'faults'"):
            self.run_trial(it, "typo", kind="faults")
        self.assertEqual(self.db.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_workflow_carries_to_the_next_iteration(self):
        it = self.tried()
        (store.workspace(it) / "cases").mkdir()
        (store.workspace(it) / "cases/workflow.json").write_text(json.dumps({"steps": ["python3 CAD/craft/a.py", "python3 CAD/craft/a.py check"]}))
        (store.workspace(it) / "cases/load.py").write_text("x = 1\n")
        store.sync(self.db, it)
        b = self.new()
        self.assertTrue((store.workspace(b) / "cases/load.py").is_file())
        steps = trials.workflow(b)["steps"]
        self.assertEqual(steps[2:], self.REQS["check"])  # the project's check is always last
        self.assertEqual((trials.pick(steps, ["a.py$"]), trials.pick(steps, ["a.py"])), (steps[:1], steps[:2]))
        with self.assertRaisesRegex(ValueError, "no step of the workflow"):
            trials.pick(steps, ["b.py"])
        absent = []  # ranges: a step of another part's workflow is left out, not an error
        self.assertEqual((trials.pick(steps, ["b.py", "a.py$"], absent), absent), (steps[:1], ["b.py"]))
        absent = []
        self.assertEqual((trials.pick(steps, ["b.py"], absent), absent), ([], ["b.py"]))

    def test_a_workflow_by_its_older_name_is_read_and_carries_over_renamed(self):
        it = self.tried()
        old = store.workspace(it) / "cases/plan.json"
        old.parent.mkdir()
        old.write_text(json.dumps({"steps": ["python3 CAD/craft/a.py"], "views": [{"path": "results/a.png", "caption": "a"}]}))
        store.sync(self.db, it)
        self.assertEqual(trials.workflow(it)["steps"][0], "python3 CAD/craft/a.py")
        self.assertEqual(store.named_views(self.db, it)[0]["caption"], "a")
        b = self.new()
        self.assertEqual([f.name for f in sorted((store.workspace(b) / "cases").iterdir())], ["workflow.json"])
        self.assertEqual(trials.workflow(b)["steps"][0], "python3 CAD/craft/a.py")
        self.assertTrue(old.exists())                                               # the older iteration stays as it was

    # ---------------------------------------------------------------- the store's server

    def test_writers_take_turns_through_the_server(self):
        a, b = store.connect(), store.connect()
        self.addCleanup(a.close), self.addCleanup(b.close)
        a.execute("CREATE TABLE n (v INTEGER)")
        a.commit()
        a.execute("INSERT INTO n VALUES (1)")          # a is inside a transaction: b must wait for it, not fail
        done = []
        t = threading.Thread(target=lambda: (b.execute("INSERT INTO n VALUES (2)"), b.commit(), done.append(1)))
        t.start()
        time.sleep(0.5)
        self.assertEqual(done, [])
        a.commit()
        t.join(10)
        self.assertEqual((done, sorted(r[0] for r in a.execute("SELECT v FROM n"))), ([1], [1, 2]))
        with self.assertRaises(sqlite3.IntegrityError):  # errors come back as sqlite3's, and `with` rolls back
            with a:
                a.execute("INSERT INTO project (id) VALUES ('p')")
                a.execute("INSERT INTO project (id) VALUES ('p')")
        self.assertEqual(a.execute("SELECT COUNT(*) FROM project").fetchone()[0], 0)
        row = a.execute("SELECT 1 AS one, 'x' AS two").fetchone()
        self.assertEqual((row["two"], row[0], row.keys(), dict(row)), ("x", 1, ["one", "two"], {"one": 1, "two": "x"}))

    def test_an_idle_transaction_is_rolled_back(self):
        was = storedb.IDLE_S
        storedb.IDLE_S = 0.3
        self.addCleanup(setattr, storedb, "IDLE_S", was)
        self.db.close()
        web.own()                      # sessions whose reaper starts with the short limit
        a, b = store.connect(), store.connect()
        self.addCleanup(b.close)
        a.execute("INSERT INTO project (id) VALUES ('gone')")   # and never commits, as a process that died
        b.execute("INSERT INTO project (id) VALUES ('kept')")
        b.commit()
        self.assertEqual([r[0] for r in b.execute("SELECT id FROM project")], ["kept"])
        with self.assertRaisesRegex(sqlite3.OperationalError, "lost this connection"):
            a.execute("SELECT 1")

    def test_a_server_for_another_store_is_refused(self):
        with self.assertRaisesRegex(sqlite3.OperationalError, "serves"):
            storedb.connect(store.ROOT.parent / "elsewhere")

    def test_the_server_starts_when_none_answers(self):
        import socket
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        root = store.ROOT.parent / "own"
        was = os.environ["DRONESHIP_URL"]
        os.environ["DRONESHIP_URL"] = f"http://127.0.0.1:{port}"
        self.addCleanup(os.environ.__setitem__, "DRONESHIP_URL", was)
        db = storedb.connect(root)
        self.addCleanup(lambda: subprocess.run(["pkill", "-f", f"tool serve --port {port}"]))
        db.execute("INSERT INTO project (id) VALUES ('p')")
        db.commit()
        db.close()
        self.assertEqual(sqlite3.connect(root / "droneship.db").execute("SELECT id FROM project").fetchall(), [("p",)])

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
        self.assertEqual([p[:35] for p in self.blocking(a)], [f"{key}: figure results/photo.png cannot"[:35]])
        store.edit_block(self.db, a, key, {"path": "results/photo.png", "caption": "c", "source": "photo of the printed part"})
        self.assertEqual(self.blocking(a), [])
        self.write("CAD/craft/gen.py", "import json\nimport params\nx = 2\n")
        self.assertTrue(any("figure results/a.png is out of date: CAD/craft/gen.py changed" in p for p in self.blocking(a)))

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



class Figures(unittest.TestCase):
    """A change only to a function a check file declares in FIGURES does not put its results out of date, nor count as a changed check."""

    def test_figure_only_change_keeps_meaning(self):
        import sources
        base = ("FIGURES = ('draw',)\nCHECK_RULES = ('measure', 'draw')\n\ndef measure(x):\n    return x * 2\n\n"
                "def draw(folder):\n    print('picture', folder)\n\ndef main():\n    measure(1)\n    draw('f')\n")
        drawn = base.replace("print('picture', folder)", "print('a better picture', folder)")
        measured = base.replace("return x * 2", "return x * 3")
        self.assertEqual(sources.meaning("c.py", base), sources.meaning("c.py", drawn))
        self.assertNotEqual(sources.meaning("c.py", base), sources.meaning("c.py", measured))
        self.assertEqual(sources.changed_names(sources.rules("c.py", base), sources.rules("c.py", drawn)), [])

    def test_a_figure_function_a_measurement_uses_still_counts(self):
        import sources
        text = ("FIGURES = ('draw',)\n\ndef draw(folder):\n    return 4\n\ndef measure():\n    return draw('x') + 1\n")
        self.assertEqual(sources.figures(text), frozenset())
        self.assertNotEqual(sources.meaning("c.py", text), sources.meaning("c.py", text.replace("return 4", "return 5")))


class Tune(unittest.TestCase):
    """params.py's tune names only gains the controllers have, and stock ArduCopter's as it starts."""
    def test_tune_names_real_gains(self):
        root = Path(__file__).resolve().parents[1]
        for d in ("sim/bicopter", "CAD/bicopter"):
            sys.path.insert(0, str(root / d))
        import balloon_control
        import balloon_loss
        import params
        self.assertLessEqual(set(params.TUNE_HOLD), set(balloon_control.GAINS))
        self.assertLessEqual(set(params.TUNE_LAND), set(balloon_loss.GAINS))
        self.assertTrue(all(k.isupper() and isinstance(v, (int, float)) for k, v in params.TUNE_AP.items()))

    def test_flights_take_own_logs_and_tune(self):
        """Two flight runs in one workflow need their own log folders, and a sweep its own parameters."""
        out = subprocess.run([sys.executable, str(Path(__file__).resolve().parents[1] / "sim/bicopter/flights.py"), "--help"], capture_output=True, text=True).stdout
        self.assertIn("--logs", out)
        self.assertIn("--parm", out)

    def test_sitl_instances_differ_across_processes(self):
        code = ("import sys; sys.path.insert(0, %r); import flights, time; "
                "print(next(flights.free_instances()), flush=True); time.sleep(2)") % str(Path(__file__).resolve().parents[1] / "sim/bicopter")
        procs = [subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, text=True) for _ in range(4)]
        got = [p.communicate()[0].strip() for p in procs]
        self.assertEqual(len(set(got)), 4, got)


class Scheduling(unittest.TestCase):
    """One scheduler in the store's server runs the machine's heavy work (scheduler.py, client jobs.py)."""

    def setUp(self):
        import jobs
        self.jobs = jobs
        jobs._reach = None
        self.addCleanup(setattr, jobs, "_reach", None)

    def sched(self, cores=2, memory=10.0):
        import scheduler
        return scheduler.Scheduler(f"droneship-test-{os.getpid()}-{len(self.id())}-{time.monotonic_ns()}", cores=cores, memory_gb=memory)

    def serve(self, cores=2, memory=10.0):
        """A server whose /jobs is a scheduler of `cores`; the client (jobs.py) is pointed at it."""
        from http.server import ThreadingHTTPServer
        srv = ThreadingHTTPServer(("127.0.0.1", 0), web.Handler)
        srv.daemon_threads = True
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        was = web.SCHED
        web.SCHED = self.sched(cores, memory)
        self.addCleanup(lambda: (srv.shutdown(), srv.server_close(), setattr(web, "SCHED", was)))
        patch = unittest.mock.patch.dict(os.environ, {"DRONESHIP_URL": f"http://127.0.0.1:{srv.server_address[1]}", "DRONESHIP_JOBS": ""})
        patch.start()
        self.addCleanup(patch.stop)
        return web.SCHED

    def until(self, test, s=10.0):
        end = time.monotonic() + s
        while not test():
            self.assertLess(time.monotonic(), end, "timed out waiting")
            time.sleep(0.05)

    def test_many_clients_can_connect_at_once(self):
        """Every worker of several pools asks for a lease at once: a server slow to accept must keep them waiting, not reset them."""
        import socket
        srv = web.Server(("127.0.0.1", 0), web.Handler)     # listening, but accepting nothing yet
        self.addCleanup(srv.server_close)
        for _ in range(100):
            c = socket.create_connection(srv.server_address, timeout=0.5)
            self.addCleanup(c.close)

    def test_cores_hold_across_processes(self):
        self.serve(cores=2)
        with tempfile.TemporaryDirectory() as d:
            log = Path(d) / "log"
            code = ("import sys; sys.path.insert(0, %r); import jobs\n"
                    "r = jobs.run(['sh', '-c', 'echo + >> %s; sleep 0.4; echo - >> %s'])\n"
                    "sys.exit(r.returncode)\n") % (str(Path(__file__).parent), log, log)
            ps = [subprocess.Popen([sys.executable, "-c", code]) for _ in range(6)]
            self.assertEqual([p.wait() for p in ps], [0] * 6)
            now = most = 0
            for line in log.read_text().split():
                now += 1 if line == "+" else -1
                most = max(most, now)
            self.assertEqual(most, 2)

    def test_run_returns_like_subprocess(self):
        self.serve()
        r = self.jobs.run(["sh", "-c", "echo out; echo err >&2; exit 3"])
        self.assertEqual((r.returncode, r.stdout, r.stderr), (3, "out\n", "err\n"))
        with tempfile.TemporaryDirectory() as d:
            self.jobs.run(["sh", "-c", "echo a; echo b >&2"], stdout=Path(d) / "log", merge=True)
            self.assertEqual((Path(d) / "log").read_text(), "a\nb\n")

    def test_realtime_first_and_nothing_overtakes_the_head(self):
        s = self.sched(cores=2)
        add = lambda kind, sec, **kw: s.handle({"op": "submit", "argv": ["sleep", str(sec)], "kind": kind, **kw})["id"]  # noqa: E731
        add("solve", 0.3), add("solve", 0.5)
        batch, lane = add("batch", 0.1), add("realtime", 0.2, cores=1.5)    # the lane, asking for 1.5 cores, waits for both solves; the batch job waits behind it
        for n in (batch, lane):
            self.assertEqual(s.handle({"op": "wait", "id": n, "for_s": 10})["state"], "done")
        got = {d.id: d for d in s.done}
        self.assertGreaterEqual(got[batch].started, got[lane].ended - 0.05)

    def test_memory_is_shared_out(self):
        s = self.sched(cores=4, memory=5.0)
        a, b = (s.handle({"op": "submit", "argv": ["sleep", "0.3"], "mem_gb": 3})["id"] for _ in range(2))
        for n in (a, b):
            s.handle({"op": "wait", "id": n, "for_s": 10})
        got = {d.id: d for d in s.done}
        self.assertGreaterEqual(got[b].started, got[a].ended - 0.05)

    def test_leases_are_granted_and_taken_back(self):
        s = self.serve(cores=3)
        with self.jobs.lease(10) as n:
            self.assertEqual((n, s.busy()[0]), (3, 3))
        self.assertEqual(s.busy()[0], 0)
        code = "import sys, time; sys.path.insert(0, %r); import jobs\nwith jobs.lease(2):\n    print('held', flush=True); time.sleep(60)\n" % str(Path(__file__).parent)
        p = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, text=True)
        self.assertEqual(p.stdout.readline().strip(), "held")
        self.assertEqual(s.busy()[0], 2)
        p.kill(), p.wait()
        self.until(lambda: s.busy()[0] == 0)    # its owner died

    def test_a_lease_names_its_script_and_shows_its_memory(self):
        s = self.serve(cores=3)
        with tempfile.TemporaryDirectory() as d:
            script = Path(d) / "bursts.py"
            script.write_text("import sys, time; sys.path.insert(0, %r); import jobs\nheld = bytearray(200 << 20)\nwith jobs.lease(1), jobs.lease(1):\n    print('held', flush=True); time.sleep(60)\n" % str(Path(__file__).parent))
            p = subprocess.Popen([sys.executable, str(script), "--fast"], stdout=subprocess.PIPE, text=True)
            self.addCleanup(p.stdout.close)
            self.assertEqual(p.stdout.readline().strip(), "held")
            got = s.list()
            p.kill(), p.wait()
        self.assertEqual([j["what"] for j in got["jobs"]], ["bursts.py --fast · 1 core leased"] * 2)
        used = [j["mem_used_gb"] for j in got["jobs"]]
        self.assertTrue(all(0.2 < u < 0.5 for u in used), used)
        self.assertLess(got["used_memory_gb"], 0.5)                              # two leases of one process, counted once
        self.until(lambda: s.done and not s.jobs)
        self.assertEqual(s.done[-1].view()["what"], "bursts.py --fast · 1 core leased")   # still named once its owner is gone

    def test_timeout_and_cancel_kill_the_whole_tree(self):
        self.serve()
        mark = f"{time.monotonic_ns() % 997 + 2000}.25"
        gone = lambda: subprocess.run(["pgrep", "-f", f"sleep {mark}"], capture_output=True).returncode == 1  # noqa: E731
        with self.assertRaises(subprocess.TimeoutExpired):
            self.jobs.run(["sh", "-c", f"sleep {mark} & sleep {mark}; wait"], timeout=0.5)
        self.until(gone)
        code = "import sys; sys.path.insert(0, %r); import jobs\njobs.run(['sh', '-c', 'sleep %s & sleep %s; wait'])\n" % (str(Path(__file__).parent), mark, mark)
        p = subprocess.Popen([sys.executable, "-c", code])
        self.until(lambda: not gone())
        p.kill(), p.wait()          # the job's owner died: the scheduler cancels the job, and with it its children
        self.until(gone)

    def test_jobs_die_with_their_server(self):
        import socket
        with tempfile.TemporaryDirectory() as d, socket.socket() as sk:
            sk.bind(("127.0.0.1", 0))
            port = sk.getsockname()[1]
            sk.close()
            env = {**os.environ, "DRONESHIP_STORE": str(Path(d) / "store"), "DRONESHIP_URL": f"http://127.0.0.1:{port}", "DRONESHIP_JOBS": ""}
            srv = subprocess.Popen([sys.executable, str(Path(__file__).with_name("tool")), "serve", "--port", str(port)], env=env,
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
            self.addCleanup(lambda: (srv.kill(), srv.wait()))
            self.until(lambda: storedb.answers(env["DRONESHIP_URL"], env["DRONESHIP_STORE"]))
            mark = f"{time.monotonic_ns() % 997 + 3000}.75"
            code = "import sys; sys.path.insert(0, %r); import jobs\njobs.run(['sh', '-c', 'sleep %s & sleep %s; wait'])\n" % (str(Path(__file__).parent), mark, mark)
            client = subprocess.Popen([sys.executable, "-c", code], env=env, stderr=subprocess.DEVNULL)
            self.addCleanup(lambda: (client.kill(), client.wait()))
            count = lambda: len(subprocess.run(["pgrep", "-f", f"^sleep {mark}"], capture_output=True, text=True).stdout.split())  # noqa: E731
            self.until(lambda: count() == 2)
            srv.kill()      # SIGKILL: no handler runs; the death signal and the scope take both sleeps down
            self.until(lambda: count() == 0, 5)
            self.assertNotEqual(client.wait(10), 0)

    def test_workflows_follow_a_job_the_server_owns(self):
        sch = self.serve()
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = self.jobs.follow(["sh", "-c", "echo one; echo two >&2; sleep 0.3; echo three; exit 4"])
        self.assertEqual((rc, out.getvalue(), err.getvalue()), (4, "one\nthree\n", "two\n"))
        workflow = sch.done[-1]
        self.assertEqual((workflow.kind, workflow.owner, workflow.env["DRONESHIP_IN_JOB"]), ("workflow", None, "1"))   # no owner: the terminal can close

    def test_steps_wait_in_their_own_pool(self):
        s = self.sched(cores=1, memory=10.0)
        s.size["steps"] = 2.0
        add = lambda kind, sec: s.handle({"op": "submit", "argv": ["sleep", str(sec)], "kind": kind})["id"]  # noqa: E731
        a, b, c = add("step", 0.4), add("step", 0.4), add("step", 0.1)
        solve = add("solve", 0.1)          # steps hold no core: a step waiting on its solves can always get them
        for n in (a, b, c, solve):
            s.handle({"op": "wait", "id": n, "for_s": 10})
        got = {d.id: d for d in s.done}
        self.assertLess(got[solve].started, got[a].ended)
        self.assertGreaterEqual(got[c].started, min(got[a].ended, got[b].ended) - 0.05)

    def test_peaks_are_kept_when_a_reading_falls(self):
        sch, sched = self.serve(), sys.modules["scheduler"]
        with unittest.mock.patch.object(sched, "disk_used", return_value=(10 ** 6, 10 ** 7)):
            sch.measure()
        got = sch.list()
        self.assertEqual((got["used_memory_gb"], got["peak_memory_gb"]), (0, 0))     # nothing has run: zero, not unknown
        self.assertEqual(got["peak_disk_gb"], 10 ** 6)
        self.assertLess(got["disk_used_gb"], 10 ** 6)
        self.assertLessEqual(got["disk_used_gb"], got["disk_gb"])

    def test_a_workflow_outlives_its_client_and_cancelling_it_takes_its_work_down(self):
        sch = self.serve()
        mark = f"{time.monotonic_ns() % 997 + 4000}.5"
        here = str(Path(__file__).parent)
        inner = f"import sys; sys.path.insert(0, {here!r}); import jobs; jobs.run(['sh', '-c', 'sleep {mark} & sleep {mark}; wait'])"
        code = f"import sys; sys.path.insert(0, {here!r}); import jobs; jobs.follow([sys.executable, '-c', {inner!r}])"
        client = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        count = lambda: len(subprocess.run(["pgrep", "-f", f"^sleep {mark}"], capture_output=True, text=True).stdout.split())  # noqa: E731
        self.until(lambda: count() == 2)
        client.kill(), client.wait()       # the terminal closes: the workflow goes on
        time.sleep(1.2)
        self.assertEqual(count(), 2)
        workflow = next(j for j in sch.jobs.values() if j.kind == "workflow")
        sch.handle({"op": "cancel", "id": workflow.id})    # its solve's owner dies with it, so the solve is cancelled, children and all
        self.until(lambda: count() == 0)

    def test_jobs_show_as_a_tree_and_cancel_from_the_command_line(self):
        sch = self.serve()
        here = str(Path(__file__).parent)
        inner = f"import sys; sys.path.insert(0, {here!r}); import jobs; jobs.run(['sleep', '30'])"
        got = {}
        follower = threading.Thread(target=lambda: got.setdefault("rc", self.jobs.follow([sys.executable, "-c", inner])), daemon=True)
        with contextlib.redirect_stderr(io.StringIO()):
            follower.start()
            self.until(lambda: len(sch.jobs) == 2)
            workflow, solve = sorted(sch.jobs.values(), key=lambda j: j.id)
            self.assertEqual((workflow.kind, solve.kind, solve.parent), ("workflow", "solve", workflow.id))   # the solve's owner runs in the workflow's scope
            with urllib.request.urlopen(os.environ["DRONESHIP_URL"] + "/jobs") as r:
                text = r.read().decode()
            self.assertIn(f'data-cancel="{workflow.id}"', text)
            self.assertIn("padding-left:26px\"><code>sleep 30</code>", text)      # one level under its workflow
            self.assertIn(f'<td>{workflow.id}</td><td><span class="kind workflow">workflow</span></td><td>running</td><td><span class="na"', text)   # a workflow holds no cores
            self.assertNotIn("<b>steps</b>", text)
            memory = lambda: next(j for j in sch.list()["jobs"] if j["id"] == solve.id)["mem_used_gb"]  # noqa: E731
            self.until(memory)                                                     # the kernel charges a new scope nothing for its first instant
            used = memory()
            self.assertTrue(used is not None and 0 < used < 1, used)               # measured, not declared (sleep declares none)
            self.assertIn("<b>memory</b>", text)
            self.assertIn("<b>workflows</b>", text)
            self.assertIn('href="/jobs" title="the machine', text)                  # the jobs button carries no count
            env = {**os.environ, "DRONESHIP_JOBS": ""}
            listed = subprocess.run([sys.executable, str(Path(here) / "tool"), "jobs"], env=env, capture_output=True, text=True).stdout
            self.assertRegex(listed, rf"\n\s*{solve.id} solve\s+running .*  sleep 30")
            r = subprocess.run([sys.executable, str(Path(here) / "tool"), "cancel", str(workflow.id)], env=env, capture_output=True, text=True)
            self.assertEqual(r.stdout, f"{workflow.id}: cancelled\n")
            follower.join(15)
        self.assertEqual(got.get("rc"), 130)
        self.until(lambda: not sch.jobs)

    def test_local_runs_without_a_server(self):
        with unittest.mock.patch.dict(os.environ, {"DRONESHIP_JOBS": "local"}):
            self.assertEqual(self.jobs.run(["sh", "-c", "echo hi"]).stdout, "hi\n")
            with self.jobs.lease(1000) as n:
                self.assertEqual(n, self.jobs.default_cores())

    def test_default_cores_and_lane_size(self):
        with unittest.mock.patch.dict(os.environ, {"DRONESHIP_CORES": ""}):
            for logical, cores in ((16, 12), (4, 3), (1, 1)):
                with unittest.mock.patch.object(os, "cpu_count", return_value=logical):
                    self.assertEqual(self.jobs.default_cores(), cores)      # three quarters of the logical CPUs
        with unittest.mock.patch.dict(os.environ, {"DRONESHIP_CORES": "5"}):
            self.assertEqual(self.jobs.default_cores(), 5)
        s = self.sched(cores=2)
        lanes = [s.handle({"op": "submit", "argv": ["sleep", "0.3"], "kind": "realtime"})["id"] for _ in range(4)]
        self.assertEqual(s.busy()[0], 2.0)      # half a core a lane, so four run at once
        for n in lanes:
            s.handle({"op": "wait", "id": n, "for_s": 10})


class Speed(unittest.TestCase):
    """What makes faults and ranges faster: the step cache, leaving out figures, and running several at once."""

    def step(self, root, home, text="python3 s.py"):
        import stepcache
        argv = [sys.executable, "s.py"]
        return stepcache.run(home, root, text, argv, {**os.environ})[0]

    def test_a_cached_step_writes_into_this_iterations_workspace(self):
        import stepcache
        with tempfile.TemporaryDirectory() as t:
            home, a = Path(t) / "cache", Path(t) / "a"
            (a / "report/store/work/p/x/1/results").mkdir(parents=True)
            (a / "report/store/work/p/x/2/results").mkdir(parents=True)
            (a / "s.py").write_text("import sys; open(sys.argv[1], 'w').write('7')")
            run = lambda n: stepcache.run(home, a, "python3 s.py {iter}/results/o", [sys.executable, "s.py", f"report/store/work/p/x/{n}/results/o"], {**os.environ}, a / f"report/store/work/p/x/{n}")[0]  # noqa: E731
            self.assertIsNotNone(run(1))
            self.assertIsNone(run(2))                                            # the same step in another iteration: from the cache
            self.assertEqual((a / "report/store/work/p/x/2/results/o").read_text(), "7")   # and its file is in that iteration's workspace

    def test_step_cache(self):
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b, tempfile.TemporaryDirectory() as home:
            for r in (a, b):
                Path(r, "s.py").write_text("import os, pathlib\n"
                                           "n = len(os.listdir('d'))\n"
                                           "pathlib.Path('out.txt').write_text(open('in.txt').read() + str(n))\n")
                Path(r, "in.txt").write_text("one")
                Path(r, "other.txt").write_text("x")
                Path(r, "d").mkdir()
            self.assertIsNotNone(self.step(a, home))                      # first time: it runs
            self.assertIsNone(self.step(b, home))                         # another copy, the same files: kept
            self.assertEqual(Path(b, "out.txt").read_text(), "one0")
            Path(b, "other.txt").write_text("y")                          # a file it does not read
            self.assertIsNone(self.step(b, home))
            Path(b, "in.txt").write_text("two")                           # a file it reads
            self.assertIsNotNone(self.step(b, home))
            self.assertEqual(Path(b, "out.txt").read_text(), "two0")
            Path(b, "d", "new").write_text("")                            # a folder it lists
            self.assertIsNotNone(self.step(b, home))
            self.assertEqual(Path(b, "out.txt").read_text(), "two1")
            self.assertIsNotNone(self.step(b, home, "python3 s.py again"))  # another step
            Path(a, "s.py").write_text(Path(a, "s.py").read_text() + "# changed\n")  # the script itself
            self.assertIsNotNone(self.step(a, home))

    def test_a_record_keeping_input_named_by_an_old_result_is_left_out(self):
        import store
        doc = {"inputs": {"CAD/x.py": "a", "report/trace/paramvalues.py": "b", "report/store.py": "c"}}
        self.assertEqual(store.inputs_of(doc), {"CAD/x.py": "a"})

    def test_record_keeping_modules_do_not_outdate_a_step(self):
        from common import RECORD_KEEPING
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as home:
            Path(a, "report").mkdir()
            for n in ("store", "evidence", "jobs", "fem"):
                Path(a, "report", f"{n}.py").write_text("x = 1\n")
            Path(a, "s.py").write_text("import sys\nsys.path.insert(0, 'report')\nimport store, evidence, jobs, fem\n")
            self.assertIsNotNone(self.step(a, home))
            for n in ("store", "evidence", "jobs"):                # they keep records or say when work runs
                self.assertIn(n, RECORD_KEEPING)
                Path(a, f"report/{n}.py").write_text("x = 1  # an edit to how results are kept\n")
                self.assertIsNone(self.step(a, home))
            Path(a, "report/fem.py").write_text("x = 2\n")        # a file that computes
            self.assertIsNotNone(self.step(a, home))

    def test_a_step_is_held_to_the_parameter_values_it_reads(self):
        import stepcache
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as home:
            prm = Path(a, "CAD/bicopter/params.py")
            prm.parent.mkdir(parents=True)
            prm.write_text("LOADS = {'touchdown': 0.6}\nPOD = {'wall': 0.8}\nDUCT = POD['wall'] * 2\n")
            Path(a, "s.py").write_text("import sys\nsys.path.insert(0, 'CAD/bicopter')\nimport params as P\nfrom params import DUCT\n"
                                       "open('out.txt', 'w').write(str(P.POD['wall'] + DUCT))\n")
            run = lambda: stepcache.run(home, a, "python3 s.py", [sys.executable, "s.py"], {**os.environ})  # noqa: E731
            r, _, reads = run()
            self.assertIsNotNone(r)
            self.assertIn("CAD/bicopter/params.py", reads)          # still a read, for whether a trial is out of date
            prm.write_text(prm.read_text().replace("0.6", "2.7"))  # a value the step does not read
            self.assertIsNone(run()[0])
            self.assertEqual(Path(a, "out.txt").read_text(), "2.4000000000000004")
            prm.write_text(prm.read_text() + "NEW = 1\n")         # a new name
            self.assertIsNone(run()[0])
            prm.write_text(prm.read_text().replace("'wall': 0.8", "'wall': 0.9"))   # one it reads, and one derived from it
            self.assertIsNotNone(run()[0])
            self.assertEqual(Path(a, "out.txt").read_text(), "2.7")
            Path(a, "k.py").write_text("import sys\nsys.path.insert(0, 'CAD/bicopter')\nimport params as P\n"
                                       "P.POD['wall'] += 1\nassert P.POD['wall'] > 1 and 'wall' in P.POD and P.LOADS.get('side') is None\n")
            k = lambda: stepcache.run(home, a, "python3 k.py", [sys.executable, "k.py"], {**os.environ})[0]  # noqa: E731
            self.assertEqual(k().returncode, 0)                     # the dicts still change in place
            prm.write_text(prm.read_text().replace("'touchdown': 2.7", "'touchdown': 3.0"))   # another key of a dict it reads
            self.assertIsNone(k())
            prm.write_text(prm.read_text().replace("'touchdown': 3.0", "'touchdown': 3.0, 'side': 0.4"))   # a key it found absent
            self.assertIsNotNone(k())
            Path(a, "w.py").write_text("import sys\nsys.path.insert(0, 'CAD/bicopter')\nimport params as P\nx = {**P.LOADS}\n")
            w = lambda: stepcache.run(home, a, "python3 w.py", [sys.executable, "w.py"], {**os.environ})[0]  # noqa: E731
            self.assertIsNotNone(w())
            prm.write_text(prm.read_text().replace("'side': 0.4", "'side': 0.5"))   # a step that copied the whole dict
            self.assertIsNotNone(w())
            Path(a, "h.py").write_text("import hashlib, sys\nsys.path.insert(0, 'CAD/bicopter')\nimport params as P\nP.DUCT\n"
                                       "hashlib.sha256(open('CAD/bicopter/params.py', 'rb').read())\n")   # as craft.made_from()
            h = lambda: stepcache.run(home, a, "python3 h.py", [sys.executable, "h.py"], {**os.environ})[0]  # noqa: E731
            self.assertIsNotNone(h())
            prm.write_text(prm.read_text().replace("'side': 0.5", "'side': 0.6"))   # a value it never reads, but it read the text
            self.assertIsNotNone(h())
            Path(a, "t.py").write_text("import sys\nsys.path.insert(0, 'CAD/bicopter')\nimport params\ndir(params)\n")
            t = lambda: stepcache.run(home, a, "python3 t.py", [sys.executable, "t.py"], {**os.environ})[0]  # noqa: E731
            self.assertIsNotNone(t())
            prm.write_text(prm.read_text() + "MORE = 2\n")        # a step that listed the names depends on every one
            self.assertIsNotNone(t())
            self.assertIsNone(run()[0])

    def test_every_projects_params_is_held_to_values(self):
        import stepcache
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as home:
            prm = Path(a, "CAD/quad/params.py")                    # another project's, found by the same rule
            prm.parent.mkdir(parents=True)
            prm.write_text("ARM = {'len': 0.1, 'wall': 1.0}\n")
            Path(a, "s.py").write_text("import sys\nsys.path.insert(0, 'CAD/quad')\nimport params as P\nP.ARM['len']\n")
            run = lambda: stepcache.run(home, a, "python3 s.py", [sys.executable, "s.py"], {**os.environ})[0]  # noqa: E731
            self.assertIsNotNone(run())
            prm.write_text(prm.read_text().replace("1.0", "1.2"))  # a value the step does not read
            self.assertIsNone(run())

    def test_a_file_another_program_writes_and_the_step_reads_is_an_output(self):
        import stepcache
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as home:
            Path(a, "in.txt").write_text("x")
            Path(a, "log.txt").write_text("old")                      # the simulator's log from another run
            Path(a, "s.py").write_text("import subprocess, time\nopen('in.txt').read()\n"
                                       "subprocess.run(['sh', '-c', 'date +%N > log.txt'])\nopen('out.txt', 'w').write(open('log.txt').read())\n")
            run = lambda: stepcache.run(home, a, "python3 s.py", [sys.executable, "s.py"], {**os.environ})  # noqa: E731
            self.assertIsNotNone(run()[0])
            made = Path(a, "log.txt").read_text()
            Path(a, "log.txt").write_text("old")                      # as a fresh copy of the design has it
            self.assertIsNone(run()[0])                               # its own log is no input: kept
            self.assertEqual(Path(a, "log.txt").read_text(), made)    # and restored as an output
            Path(a, "in.txt").write_text("y")
            self.assertIsNotNone(run()[0])

    def test_evidence_hashing_params_is_no_text_read(self):
        import evidence
        import stepcache
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as home:
            prm = Path(a, "CAD/bicopter/params.py")
            prm.parent.mkdir(parents=True)
            prm.write_text("A = 1\nB = 2\n")
            Path(a, "s.py").write_text("import os, sys\nsys.path.insert(0, 'CAD/bicopter')\nimport params as P\n"
                                       "open('CAD/bicopter/params.py', 'rb').read()\n"                 # hashed, as evidence.write does
                                       "open(os.environ['DRONESHIP_TRACE'], 'a').write('x ' + os.path.abspath('CAD/bicopter/params.py') + '\\n')\n"
                                       "open('out.txt', 'w').write(str(P.A))\n")
            run = lambda: stepcache.run(home, a, "python3 s.py", [sys.executable, "s.py"], {**os.environ})[0]  # noqa: E731
            self.assertIsNotNone(run())
            prm.write_text("A = 1\nB = 3\n")                         # a value it never read
            self.assertIsNone(run())
            prm.write_text("A = 5\nB = 3\n")
            self.assertIsNotNone(run())
            # evidence.write marks what it hashes so
            with tempfile.NamedTemporaryFile("r", suffix=".trace") as t, unittest.mock.patch.dict(os.environ, {"DRONESHIP_TRACE": t.name}):
                evidence.write(Path(a, "r.json"), "test", [Path(__file__)])
                self.assertIn(f"x {Path(__file__).resolve()}\n", t.read())

    def test_failed_step_not_kept(self):
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as home:
            Path(a, "s.py").write_text("raise SystemExit(3)\n")
            self.assertEqual(self.step(a, home).returncode, 3)
            self.assertEqual(self.step(a, home).returncode, 3)

    def test_without_figures(self):
        steps = ["python3 a.py", "python3 a.py check {iter}/r.json", "python3 b.py {iter}/s.json --figures {iter}/fig",
                 "python3 a.py figures {iter}/fig"]
        self.assertEqual(trials.without_figures(steps), steps[:2] + ["python3 b.py {iter}/s.json"])

    def test_independent_steps_run_side_by_side_and_dependent_ones_wait(self):
        """Steps whose recorded files do not meet overlap in time; one that reads another's output starts after it; an unknown one runs alone."""
        import stepcache
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as home, tempfile.TemporaryDirectory() as ws:
            stamp = "import pathlib, sys, time\nt0 = time.time(); time.sleep(0.6)\n"
            Path(root, "gen.py").write_text("import pathlib\npathlib.Path('model.txt').write_text('m')\n")
            for n in ("a", "b"):   # two checks of the model, each writing its own result and the times it ran
                Path(root, f"{n}.py").write_text(stamp + f"m = open('model.txt').read()\npathlib.Path('{n}.out').write_text(f'{{t0}} {{time.time()}}')\n")
            Path(root, "c.py").write_text(stamp + "open('a.out').read()\npathlib.Path('c.out').write_text(f'{t0} {time.time()}')\n")
            steps = ["python3 gen.py", "python3 a.py", "python3 b.py", "python3 c.py"]
            env = {"DRONESHIP_TRIAL": "1"}
            self.assertEqual(trials.run_steps(root, ws, steps, env, lambda m: None, cache=home, jobs=1), (None, ""))  # records them
            for f in ("model.txt", "a.out", "b.out", "c.out"):
                Path(root, f).unlink()
            self.assertEqual(trials.run_steps(root, ws, steps, env, lambda m: None, deps=home, jobs=4), (None, ""))
            span = {n: tuple(map(float, Path(root, f"{n}.out").read_text().split())) for n in "abc"}
            self.assertLess(span["b"][0], span["a"][1])     # a and b overlapped
            self.assertGreaterEqual(span["c"][0], span["a"][1])  # c waited for a, whose output it reads
            feet = {s: stepcache.footprint(home, s, {**os.environ, **env}) for s in steps}
            self.assertTrue(stepcache.depends(feet["python3 gen.py"], feet["python3 a.py"]))
            self.assertFalse(stepcache.depends(feet["python3 a.py"], feet["python3 b.py"]))
            self.assertTrue(stepcache.depends(None, feet["python3 b.py"]))  # nothing known: it waits

    def test_a_listed_folder_sees_only_its_own_names(self):
        """Every Python step lists the folders on its import path; a file written deeper down must not make it wait."""
        import stepcache
        lister = ({"report/", "a.py"}, set())
        self.assertFalse(stepcache.depends(({"x.py"}, {"report/store/work/r.json"}), lister))
        self.assertTrue(stepcache.depends(({"x.py"}, {"report/new.py"}), lister))

    def test_a_step_that_reads_more_than_its_record_runs_again_in_order(self):
        """In a traced run, a step that started before a step whose output it now reads is run again, in order, from there."""
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as home, tempfile.TemporaryDirectory() as ws:
            Path(root, "a.py").write_text("import pathlib, time\ntime.sleep(0.5)\npathlib.Path('a.out').write_text('new')\n")
            Path(root, "b.py").write_text("import pathlib\npathlib.Path('b.out').write_text('b')\n")
            steps, env, said = ["python3 a.py", "python3 b.py"], {"DRONESHIP_TRIAL": "1"}, []
            trials.run_steps(root, ws, steps, env, lambda m: None, cache=home, jobs=1)
            Path(root, "b.py").write_text("import pathlib, os\nv = open('a.out').read() if os.path.exists('a.out') else 'none'\n"
                                          "pathlib.Path('b.out').write_text(v)\n")   # b now reads a's output; its old record says not
            Path(root, "a.out").unlink()
            self.assertEqual(trials.run_steps(root, ws, steps, env, said.append, cache=home, deps=home, jobs=2), (None, ""))
            self.assertEqual(Path(root, "b.out").read_text(), "new")
            self.assertTrue(any("running again in order" in m for m in said))

    def test_pool(self):
        said = []
        out = trials.pool(3, [(n, lambda tell, n=n: (tell("hi"), n * 2)[1]) for n in range(5)], said.append)
        self.assertEqual((out, sorted(said)), ([0, 2, 4, 6, 8], sorted(f"[{n}] hi" for n in range(5))))


class ServoModel(unittest.TestCase):
    """The flight model's tilt servo: free play between servo and pod, and a dead band the servo leaves alone."""

    def craft(self, **tilt):
        sys.path.append(str(store.REPO / "sim/bicopter"))
        import balloon_control
        import model
        p = balloon_control.params()[0]
        p["tilt"] = {**p["tilt"], "max_deg": 40.0, "rate_deg_s": 400.0, "backlash_deg": 0.0, "deadband_deg": 0.0, **tilt}  # not the craft's own
        c = model.Bicopter(p)
        c.reset()
        return c

    def fly(self, c, deg, seconds=0.2):
        pwm = [1000, 1000, 1500 + 500 * deg / 40.0, 1500] + [1500] * 12
        for _ in range(int(seconds / 0.0025)):
            c.step(pwm, 0.0025)
        return math.degrees(c.servo["right"]), math.degrees(c.tilt["right"])

    def test_without_play_or_band_the_pod_follows_the_command(self):
        servo, pod = self.fly(self.craft(), 10.0)
        self.assertAlmostEqual(servo, 10.0, places=6)
        self.assertAlmostEqual(pod, 10.0, places=6)

    def test_the_pod_lags_by_half_the_free_play_and_waits_on_reversal(self):
        c = self.craft(backlash_deg=2.0)
        self.assertEqual([round(x, 6) for x in self.fly(c, 10.0)], [10.0, 9.0])
        self.assertEqual([round(x, 6) for x in self.fly(c, 9.5)], [9.5, 9.0])   # back within the play: the pod stays
        self.assertEqual([round(x, 6) for x in self.fly(c, 5.0)], [5.0, 6.0])

    def test_the_servo_leaves_an_error_within_half_its_band(self):
        c = self.craft(deadband_deg=2.0)
        self.assertEqual(self.fly(c, 0.8), (0.0, 0.0))
        self.assertEqual([round(x, 6) for x in self.fly(c, 10.0)], [9.0, 9.0])


class Animation(unittest.TestCase):
    """report/flightgif.py draws any craft's flight; sim/bicopter/animate.py draws the bicopter's from the logs the workflow keeps."""

    @classmethod
    def setUpClass(cls):
        sys.path.append(str(store.REPO / "sim/bicopter"))
        import animate
        import balloon_control
        import balloon_loss
        import flightgif
        cls.A, cls.G, cls.hold, cls.loss = animate, flightgif, balloon_control, balloon_loss

    def log(self, columns, row, about=None):
        d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, d)
        with open(d / "f.csv", "w") as f:
            f.write(",".join(columns) + "\n" + "\n".join(",".join(map(str, row(t))) for t in (0, 1)) + "\n")
        if about:
            (d / "f.json").write_text(json.dumps(about))
        return self.A.read(d / "f.csv")

    def test_logs_of_both_flights_are_read(self):
        hold = self.log(self.hold.COLUMNS, lambda t: (t, "climb", 0, 0, -10, 1, 2, -3, 0, 0, 90, 0.4, 0.5, 0.5, -0.5, 30, -30))
        self.assertEqual((hold["kind"], hold["north"][1], hold["down"][1], hold["servo_r_deg"][1], hold["phase"][0]), ("hold", 1, -3, 30, "climb"))
        burst = self.log(self.loss.COLUMNS, lambda t: (t, "land", 1, 2, -3, 0, 0, 0.9, 0, 0, 90, 0.4, 0.5, 0.5, -0.5, 30, -30),
                         {"kind": "burst", "title": "a burst", "tilt_max_deg": 45, "limits": {"touchdown_m_s": 1.0}})
        self.assertEqual((burst["kind"], burst["title"], burst["tilt_max_deg"], burst["v_down"][1]), ("burst", "a burst", 45, 0.9))

    def test_thrust_points_as_the_model_says(self):
        f = self.log(self.hold.COLUMNS, lambda t: (t, "x", 0, 0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 0.5, 0.5, 30, 30))
        arrow = dict(self.A.shapes(f, 1, 1))["thrust"]       # the last thrust arrow, the left rotor's
        d = arrow[1] - arrow[0]
        self.assertAlmostEqual(math.atan2(-d[0], -d[2]), math.radians(30))   # body [-sin t, 0, -cos t]

    def test_the_workflow_names_logs_of_flights_flown(self):
        sys.path.append(str(store.REPO / "sim/bicopter"))
        import argparse
        import balloon_flights as BF
        ap = argparse.ArgumentParser()
        self.assertEqual(BF.wanted(["hold:125 g:from east", "burst:125:ahead:10.0"], ap), [("hold", "125 g", "from east"), ("burst", 125, "ahead", 10.0)])
        for bad in ("hold:200 g:from east", "burst:125:ahead:3", "land:1"):
            with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
                BF.wanted([bad], ap)

    def test_the_palette_keeps_every_drawn_colour(self):
        from PIL import Image
        G, ink = self.G, ["k", "w", "#1f5fbf", "#2a2", "#d33"]
        shot = Image.new("RGB", (40, 10), "white")
        for i, c in enumerate(ink):                              # one pixel of each colour, as rare as a nose tick
            shot.putpixel((i, 0), tuple(round(255 * v) for v in G.to_rgb(c)))
        pal = G.palette([shot], ink)
        self.assertLessEqual(len(pal.getpalette()) // 3, G.COLOURS)
        got = shot.quantize(palette=pal, dither=Image.Dither.NONE).convert("RGB")
        self.assertEqual([got.getpixel((i, 0)) for i in range(len(ink))], [shot.getpixel((i, 0)) for i in range(len(ink))])

    def test_the_box_fits_the_track_and_the_drawn_craft(self):
        G = self.G
        E, N, U = np.array([0.0, 10.0]), np.array([0.0, 2.0]), np.array([1.0, 1.5])     # long, narrow and flat
        grow, lim = G.frame(E, N, U, 0.0, span=0.266, reach=0.3)
        self.assertNotEqual(grow, round(grow))                   # a fractional scale
        pad = grow * 0.3 + G.MARGIN * 10
        self.assertAlmostEqual(lim[0][1] - lim[0][0], 10 + 2 * pad)
        self.assertAlmostEqual(lim[1][1] - lim[1][0], 2 + 2 * pad)   # not stretched to the longest axis
        self.assertAlmostEqual(lim[2][0], -G.MARGIN * 10)            # up starts just under the floor
        self.assertAlmostEqual(lim[2][1], 1.5 + pad)


if __name__ == "__main__":
    unittest.main()
