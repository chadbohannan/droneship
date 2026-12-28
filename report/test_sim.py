"""Tests of the flight simulator's own parts (sim/bicopter): what makes a flight's result independent of a busy machine, and its score."""
import json
import os
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import time
import unittest
import unittest.mock
from pathlib import Path

SIM = Path(__file__).resolve().parents[1] / "sim/bicopter"


class Shed(unittest.TestCase):
    """shed.py's sections and the reading of its force history (sim/shed.py); no solver."""

    def setUp(self):
        sys.path.insert(0, str(SIM.parent))
        self.addCleanup(sys.path.remove, str(SIM.parent))
        import shed
        self.shed = shed

    def test_a_section_is_as_wide_and_deep_as_asked(self):
        for kind, w, d, r in (("square", 7, 8, 0), ("round", 7, 8, 2.5), ("round", 7, 7, 3.5), ("teardrop", 7, 16, 0)):
            pts = self.shed.section(kind, w, d, r, n=41)
            xs, ys = zip(*pts)
            self.assertAlmostEqual(max(xs) - min(xs), d, places=2, msg=kind)
            self.assertAlmostEqual(max(ys) - min(ys), w, places=2, msg=kind)
            area = sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(pts, pts[1:] + pts[:1])) / 2
            self.assertGreater(area, 0, f"{kind} runs clockwise")
        with self.assertRaises(ValueError):
            self.shed.section("round", 7, 8, 4)

    def test_the_frequency_and_means_are_read_from_the_second_half(self):
        import numpy as np
        t = np.linspace(0, 0.05, 3001)
        cl = np.where(t < 0.02, 9.0, 0.1 + 0.8 * np.sin(2 * np.pi * 400 * t))     # a start-up that must not count
        d = self.shed.score(t, np.full_like(t, 2.1), cl, 0.007, 17)
        self.assertAlmostEqual(d["shed_Hz"], 400, delta=1)
        self.assertAlmostEqual(d["strouhal"], 400 * 0.007 / 17, places=3)
        self.assertAlmostEqual(d["cd_mean"], 2.1, places=6)
        self.assertAlmostEqual(d["cl_rms"], 0.8 / 2 ** 0.5, places=2)
        self.assertAlmostEqual(d["cl_mean"], 0.1, places=2)
        self.assertAlmostEqual(d["drag_N_per_m"], 2.1 * 0.5 * 1.225 * 17 ** 2 * 0.007, places=6)
        self.assertIsNone(self.shed.score(t, cl, np.zeros_like(t), 0.007, 17)["shed_Hz"])   # no shedding, no frequency

    def test_spin_is_twice_the_turning_rate(self):
        """A row of unit cubes in air that turns like a wheel, u = (-3y, 3x), has a vorticity of 6 where every face is known."""
        import numpy as np
        from types import SimpleNamespace as N
        at = np.array([[x, y, 0.0] for y in range(3) for x in range(3)], float)
        faces = [(i, i + 1, (1, 0, 0)) for i in range(9) if i % 3 < 2] + [(i, i + 3, (0, 1, 0)) for i in range(6)]
        M = N(owner=np.array([a for a, _, _ in faces]), neighbour=np.array([b for _, b, _ in faces]), area=np.array([c for _, _, c in faces], float),
              volume=np.ones(9), patch=lambda name: slice(0, 0))
        U = np.stack([-3 * at[:, 1], 3 * at[:, 0], 0 * at[:, 0]], axis=1)
        self.assertAlmostEqual(self.shed.spin(M, U)[4], 6)


class Blades(unittest.TestCase):
    """blades.py's row of passing blades and the split of the side force (sim/blades.py); no solver."""

    def setUp(self):
        sys.path.insert(0, str(SIM.parent))
        self.addCleanup(sys.path.remove, str(SIM.parent))
        import blades
        self.blades = blades

    def test_every_point_is_covered_for_a_chord_in_each_spacing(self):
        spacing, v, covers, end = 0.05, 80.0, 0.0133, 0.02
        for y in (0.0, 0.001, 0.049, 0.077):
            sw = self.blades.switches(y, spacing, v, covers, end)
            self.assertAlmostEqual(sum(d for _, d in sw) / end, covers / spacing, delta=0.02)
            for on, long in sw:
                self.assertTrue(0 <= on and on + long <= end + 1e-12)
                back = (v * (on + long / 2) - y) % spacing      # how far the nearest front edge has gone past the point
                self.assertTrue(0 <= back <= covers + 1e-9, f"{y}: no blade there")

    def test_the_row_carries_the_disks_thrust(self):
        import math
        from types import SimpleNamespace as N
        R = self.blades.rotor(N(radius=40, rpm=19000, blades=5, thrust=3, disk_radius=50.5, speed=26, lift_drag=25, chord=14))
        self.assertAlmostEqual(R["blade_Hz"], 19000 / 60 * 5, places=6)
        self.assertAlmostEqual(R["axial_N_per_m"] / R["spacing_m"], 3 / (math.pi * 0.0505 ** 2), places=6)
        self.assertGreater(R["along_N_per_m"], R["axial_N_per_m"] * 26 / R["blade_m_s"])      # drag adds to the turning force

    def test_the_meshes_meet_halfway_when_the_strut_is_close(self):
        from types import SimpleNamespace as N
        R, a = {"half_deep_m": 0.0025}, N(section="foil", nose=4.0, depth=19.0, gap=24.0)
        self.assertEqual(self.blades.clear(a, R), self.blades.slide.CLEAR)          # the usual line, so finished solves keep their result
        a.gap = 9.5                                                                # 3 mm of room
        self.assertAlmostEqual(self.blades.clear(a, R), 0.0015)

    def test_the_side_force_is_split_into_blades_and_shedding(self):
        import numpy as np
        t = np.linspace(0, 0.04, 2000)
        cl = 1.0 * np.sin(2 * np.pi * 430 * t) + 0.3 * np.sin(2 * np.pi * 1583 * t + 1) + 0.2
        d = self.blades.score(t, np.full_like(t, 2.0), cl, 0.007, 26, 1583, 0.3)
        self.assertAlmostEqual(d["cl_blade_rms"], 0.3 / 2 ** 0.5, delta=0.01)
        self.assertAlmostEqual(d["cl_rest_rms"], 1 / 2 ** 0.5, delta=0.02)
        self.assertAlmostEqual(d["rest_Hz"], 430, delta=8)
        self.assertAlmostEqual(d["cl_mean"], 0.2, delta=0.02)

    def test_a_run_too_short_for_a_frequency_gives_none(self):
        import numpy as np
        t = np.linspace(0, 0.0025, 60)
        d = self.blades.score(t, np.full_like(t, 2.0), 1 + 200 * t, 0.007, 26, 1467, 0.3)
        self.assertIsNone(d["rest_Hz"])

    def test_a_drawn_blade_faces_its_travel_and_pushes_the_air_downstream(self):
        import math
        import numpy as np
        p = self.blades.slide.outline(14, 1.2, 0.4, 21, 0.15)
        nose = p[p[:, 1].argmax()]
        self.assertLess(nose[0], 0)                                              # against the flow
        self.assertAlmostEqual(math.degrees(math.atan2(-nose[0], nose[1])), 21, delta=2)
        x, y = p.T
        self.assertGreater(0.5 * np.sum(x * np.roll(y, -1) - y * np.roll(x, -1)), 0)      # anticlockwise
        b = math.radians(21)
        out = p @ [-math.cos(b), -math.sin(b)]                                   # towards the upstream side
        self.assertGreater(out.max(), -out.min())                                # it bulges that way: lift is upstream, the air goes down
        self.assertAlmostEqual(out.max() - out.min(), 1.4, delta=0.2)
        self.assertLess(np.linalg.norm(np.diff(p, axis=0), axis=1).max(), 0.151)

    def test_the_sliding_line_must_have_faces_on_both_sides(self):
        import tempfile
        from pathlib import Path
        names = ("front", "back", "body", "blade", "low", "high", "low_row", "high_row", "row_side", "still_side")
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "constant/polyMesh/boundary"
            p.parent.mkdir(parents=True)
            for faces, ok in ((5, True), (0, False)):                            # 0: Gmsh joined the two meshes
                p.write_text("".join(f"{n}\n{{\n type patch;\n physicalType patch;\n nFaces {faces if n == 'still_side' else 5};\n startFace 0;\n}}\n" for n in names))
                if ok:
                    self.blades.slide.boundary(Path(d), 0.1)
                    self.assertEqual(p.read_text().count("cyclicPeriodicAMI"), 2)
                else:
                    self.assertRaises(RuntimeError, self.blades.slide.boundary, Path(d), 0.1)


class Arm(unittest.TestCase):
    """arm.py's hand estimates (sim/arm.py)."""

    def setUp(self):
        sys.path.insert(0, str(SIM.parent))
        self.addCleanup(sys.path.remove, str(SIM.parent))
        import arm
        self.arm = arm

    def test_a_rectangles_properties(self):
        p = self.arm.properties(self.arm.outline("square", 7, 11))
        self.assertAlmostEqual(p["area"], 77)
        self.assertAlmostEqual(p["along"], 7 * 11 ** 3 / 12, places=6)
        self.assertAlmostEqual(p["across"], 11 * 7 ** 3 / 12, places=6)
        self.assertAlmostEqual(p["twist"] / (0.204 * 11 * 7 ** 3), 1, delta=0.1)      # Roark's rectangle, 11 : 7

    def test_a_foil_is_as_thick_and_as_long_as_asked(self):
        for kind in ("foil", "cut"):
            x, y = self.arm.outline(kind, 7, 26).T
            self.assertAlmostEqual(x.max() - x.min(), 26, delta=0.2)
            self.assertAlmostEqual(y.max() - y.min(), 7, delta=0.05)

    def test_swirl_grows_towards_the_hub_and_stalls_a_straight_arm(self):
        self.assertGreater(self.arm.swirl_deg(20), 1.5 * self.arm.swirl_deg(40))
        straight, twisted = (self.arm.in_swirl(26, f) for f in (lambda r: 0, self.arm.swirl_deg))
        self.assertGreater(straight[1], 0.3)
        self.assertEqual(twisted[1], 0)
        self.assertGreater(straight[0], 2 * twisted[0])


class Section(unittest.TestCase):
    """section.py's outline and what it makes of its own results (sim/section.py)."""

    def setUp(self):
        sys.path.insert(0, str(SIM.parent))
        self.addCleanup(sys.path.remove, str(SIM.parent))
        import section
        self.section = section

    def test_the_outline_has_a_blunt_tail_and_its_nose_goes_up(self):
        p = self.section.outline(7, 26, 0, 0.8, 0.2, 0)
        self.assertAlmostEqual(p[0][1] - p[-1][1], 0.8 + 0.021 * 7, delta=0.01)      # --tail is on top of the section's own
        self.assertAlmostEqual(p[:, 0].max() - p[:, 0].min(), 26, delta=0.1)
        p = self.section.outline(7, 26, 0, 0.8, 0.2, 10)
        self.assertGreater(p[p[:, 0].argmin()][1], 1.5)                            # the stream comes along +x, so the nose is at the least x
        self.assertLess(p[p[:, 0].argmax()][1], -1.5)

    def test_force_on_the_arm(self):
        import types
        a = types.SimpleNamespace(chord=26)
        rows = [{"angle": x, "cl": 0.0, "cd": 0.04} for x in (0, 5)]
        out = self.section.on_arm(a, rows)
        self.assertAlmostEqual(out["twisted"]["along_N"], 0.5 * 1.2 * 26 ** 2 * 0.026 * 0.04 * 0.032, delta=0.001)
        self.assertEqual(out["twisted"]["beyond"], 0)
        self.assertEqual(out["straight"]["beyond"], 1)                             # the swirl is over 5 degrees everywhere


class ArmTrial(unittest.TestCase):
    def setUp(self):
        sys.path.insert(0, str(SIM.parent))
        self.addCleanup(sys.path.remove, str(SIM.parent))

    def test_options_name_a_solve_and_its_folder(self):
        import arm_trial
        import blades
        slim = {**arm_trial.ARM, "section": "foil", "width": 6.5, "depth": 32.0, "ms": 16.0}
        _, near, a = blades.options(["x.json", *arm_trial.behind_blades(slim)])
        _, far, b = blades.options(["y.json", "--cores", "2", *arm_trial.behind_blades(slim)])
        self.assertEqual((near, a), (far, b))              # where it is written and how many cores do not make another solve
        _, inner, c = blades.options(["x.json", *arm_trial.behind_blades({**slim, "radius": 22.0})])
        self.assertNotEqual(a, c)
        self.assertIn("_at22", str(inner))                 # two slices never share a folder

    def test_a_bowed_arm_turns_its_nose_into_the_swirl_and_not_its_tail(self):
        import arm_trial
        import blades
        import numpy as np
        slim = {**arm_trial.ARM, "section": "foil", "width": 6.5, "depth": 32.0}
        def ends(bow, tilt):
            a, _, key = blades.options(["x.json", *arm_trial.behind_blades({**slim, "bow": bow, "tilt": tilt})])
            P = np.array(blades.arm_outline(a)) * 1000
            x = P[:, 0].min() + 32 * np.array([0.05, 0.15, 0.85, 0.95])
            mid = [np.mean([P[(P[:, 0] - v).__abs__() < 0.4, 1].max(), P[(P[:, 0] - v).__abs__() < 0.4, 1].min()]) for v in x]
            return (mid[1] - mid[0]) / 3.2, (mid[3] - mid[2]) / 3.2, key
        nose, tail, key = ends(1.0, 5.95)
        self.assertGreater(nose, 0.15)                     # the swirl runs to +y: a nose lying lower meets it
        self.assertLess(abs(tail), 0.04)                   # the tail points down the jet
        self.assertNotEqual(key, ends(0.0, 5.95)[2])
        self.assertNotIn("bow", ends(0.0, 5.95)[2])        # solves made before the option stand

    def test_the_rotors_swirl_puts_in_the_torque_asked_for(self):
        import re, types
        import flow3d
        import numpy as np
        g = np.arange(-50, 51, 1.0) / 1000
        x, y = (q.ravel() for q in np.meshgrid(g, g))
        r = np.hypot(x, y)
        x, y, r = x[(r > .0135) & (r < .0505)], y[(r > .0135) & (r < .0505)], r[(r > .0135) & (r < .0505)]
        cfg = {"thrust_N": 3.0, "air_density_kg_m3": 1.225, "disk_radius_m": 0.0505,
               "swirl": {"rpm": 17300, "speed_m_s": 20.0, "lift_drag": 25.0, "hub_m": 0.0135, "tip_m": 0.005}}
        s = {"disk_share": 1.0, "disks": [[0, 0, 0]], "full": True}
        M = types.SimpleNamespace(zone=lambda c, n: np.arange(len(x)), cell_centre=np.c_[x, y, 0 * x], volume=np.full(len(x), 1e-9))
        with tempfile.TemporaryDirectory() as t:
            case = Path(t)
            (case / "constant").mkdir()
            (case / "constant/fvOptions").write_text("")
            U = np.c_[0 * x, 0 * x, -20.0 - 200 * r]                  # faster further out: 23 to 30 m/s
            torque = flow3d.write_rotor(case, cfg, s, M, U)
            text = (case / "constant/fvOptions").read_text()
            sets = list((case / "constant/polyMesh/sets").iterdir())
            case_sets = {q.name: q.read_text() for q in sets}
        ease = np.sqrt(np.clip((.0505 - r) / .005, 0, 1))
        load = 3.0 * ease / ease.sum()
        self.assertAlmostEqual(M.load.sum(), 3.0, delta=0.01)
        self.assertLess(M.load[r > .0502].max(), 0.4 * M.load.max())
        self.assertAlmostEqual(torque / np.sum(load * r * flow3d.swirl_push(cfg, r, 20 + 200 * r)), 1, delta=0.01)      # the air's own speed, not speed_m_s
        self.assertGreater(torque, 1.1 * np.sum(load * r * flow3d.swirl_push(cfg, r, 20)))
        f = np.array([[float(q) for q in m] for m in re.findall(r"U \(\((\S+) (\S+) (\S+)\) 0\)", text)]) * 1.225 * 1e-9
        size = [int(re.search(r"^(\d+)$", case_sets[n], re.M).group(1)) for n in re.findall(r"cellSet (\w+);", text)] + [len(x)]
        self.assertEqual(len(size), 19)
        net = np.dot(size, f)
        self.assertLess(np.abs(net[:2]).max(), 0.02)               # N: round the axis, so no net push sideways
        self.assertAlmostEqual(net[2], -3.0, delta=0.01)
        s["full"] = False
        with self.assertRaises(ValueError):
            flow3d.write_rotor(case, cfg, s, M)

    def test_the_wires_bores_run_the_way_they_are_drawn(self):
        import arm_solid
        import numpy as np
        for a, b, end in arm_solid.bores():
            self.assertLess(a[0], b[0])                             # from outside the wall towards the motor,
            self.assertGreater(end[1], arm_solid.pod.TOP)           # and up past the seat
            for p, q in ((a, b), (b, end)):
                sk, _, _, ex = arm_solid.tube(1.4, p, q)
                plane = sk["params"]["plane"]
                way = np.cross(plane["x_dir"], plane["y_dir"]) * ex["params"]["distance"]
                np.testing.assert_allclose(way, [0, q[0] - p[0], q[1] - p[1]], atol=1e-9)
        self.assertEqual(arm_solid.strength.__file__.split("/")[-2], "tilt-pod")
        below = max(z for z in arm_solid.SOLID["bore_z"]) + arm_solid.SOLID["bore_r"]
        self.assertLess(below, -9.0)        # clear of the tab that hung there up to tilt-pod/12

    def test_backflow_counts_length_not_cells(self):
        import backflow
        import numpy as np
        along = np.concatenate([np.linspace(0, 0.5, 5000), np.linspace(0.5001, 1, 500)])   # fine cells ahead, coarse behind
        got = backflow.share(along, along > 0.5, 0.0, 1.0)
        self.assertAlmostEqual(got["percent"], 50, delta=2)
        self.assertIsNone(backflow.share(along, along > 2, 0.0, 1.0)["span"])

    def test_the_force_splits_into_drag_and_lift(self):
        import blades
        d = blades.split(0.0, 1.0, {"arriving_side_m_s": 1.0, "arriving_along_m_s": 1.0}, 2.0)
        self.assertAlmostEqual(d["own_drag_N_per_m"] + d["lift_along_N_per_m"], 0.0)   # the parts add up to the force along the jet
        self.assertAlmostEqual(d["arriving_deg"], 45.0)
        self.assertAlmostEqual(d["lift_along_N_per_m"], -1.0)                          # lift of air from the side pulls the arm forward


class SlimArmBehindBlades(unittest.TestCase):
    """blades.py --section foil."""

    def setUp(self):
        sys.path.insert(0, str(SIM.parent))
        self.addCleanup(sys.path.remove, str(SIM.parent))
        import blades
        import types
        self.blades = blades
        self.arm = blades.arm_outline(types.SimpleNamespace(width=6, depth=30, tail=0.67, tilt=14, bow=0, nose=4))

    def test_the_arm_leans_with_the_swirl(self):
        nose, tail = min(self.arm), max(self.arm)
        self.assertAlmostEqual(nose[0], -0.004, places=6)
        self.assertGreater(tail[1] - nose[1], 0.005)                               # the blades move to +y and drag the air that way

    def test_saves_are_thinned_but_for_the_newest(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            for t in ("0", "0.001", "2e-05", "0.002", "constant"):
                (Path(d) / "processor0" / t / "polyMesh").mkdir(parents=True)
                for f in ("U", "p", "nut", "phi"):
                    (Path(d) / "processor0" / t / f).write_text("x")
            for t in ("0", "2e-05", "0.001", "0.002", "0.003"):                    # this one is a save ahead of the other
                (Path(d) / "processor1" / t / "polyMesh").mkdir(parents=True)
            self.blades.slide.thin_out(Path(d), spare=1)
            meshes = [{t.name for t in (Path(d) / p).iterdir() if (t / "polyMesh").exists() and t.name not in ("constant", "0.003")}
                      for p in ("processor0", "processor1")]
            self.assertEqual(meshes[0], meshes[1])                                 # or reconstructPar refuses the save
            left = {t.name: len(list(t.iterdir())) for t in (Path(d) / "processor0").iterdir()}
        self.assertEqual(left, {"0": 5, "2e-05": 3, "0.001": 3, "0.002": 5, "constant": 5})

    def test_the_layers_stand_before_the_extrusion(self):                          # after it, Gmsh leaves them out and says nothing
        import tempfile
        import numpy as np
        blade = np.array([(-0.026, -0.001), (-0.022, -0.001), (-0.022, 0.001), (-0.026, 0.001)])
        with tempfile.TemporaryDirectory() as d:
            geo = Path(d) / "m.geo"
            self.blades.slide.write_geo(geo, self.arm, [blade], -0.018, 0.05, 0.006, 3e-4, 1.5e-4, 4.5e-4, (1e-5, 8e-4))
            text = geo.read_text()
            self.assertLess(text.index("BoundaryLayer Field = 30"), text.index("e2[] = Extrude"))
            self.blades.slide.write_geo(geo, self.arm, [blade], -0.018, 0.05, 0.006, 3e-4, 1.5e-4, 4.5e-4)
            self.assertNotIn("BoundaryLayer", geo.read_text())


class Backend(unittest.TestCase):
    """backend.py answers each of SITL's frames once: a second answer would leave SITL reading every later message a step late."""

    def setUp(self):
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        self.to = ("127.0.0.1", port)
        import tempfile
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.p = subprocess.Popen([sys.executable, SIM / "backend.py", SIM / "bicopter.json", "--port", str(port)], cwd=d.name, stdout=subprocess.DEVNULL)
        self.addCleanup(lambda: (self.p.send_signal(signal.SIGCONT), self.p.kill(), self.p.wait()))
        self.s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.addCleanup(self.s.close)
        self.s.bind(("127.0.0.1", 0))
        end = time.monotonic() + 30
        while not self.answers(0.2, 1):     # until it is up; frame 1 is then answered
            self.assertLess(time.monotonic(), end, "backend.py did not start")

    def answers(self, wait_s, *frames):
        for n in frames:
            self.s.sendto(struct.pack("HHI16H", 18458, 400, n, *[1000] * 16), self.to)
        got, end = [], time.monotonic() + wait_s
        while (left := end - time.monotonic()) > 0:
            self.s.settimeout(left)
            try:
                got.append(json.loads(self.s.recv(4096))["timestamp"])
            except TimeoutError:
                break
        return got

    def test_a_pause_does_not_answer_a_frame_twice(self):
        self.answers(0.7)
        self.p.send_signal(signal.SIGSTOP)
        self.assertEqual(self.answers(0.1, 2, 2), [])       # SITL asks, waits, asks again
        self.p.send_signal(signal.SIGCONT)
        first = self.answers(0.4)
        self.assertEqual(len(first), 1)
        self.assertEqual(len(self.answers(0.3, 3)), 1)      # and the next frame gets its own answer, not a late one

    def test_a_lost_answer_is_given_again(self):
        first = self.answers(0.7, 2)
        self.assertEqual(self.answers(0.3, 2), first)       # asked again a while after the answer: it did not arrive; no step is taken


class Wobble(unittest.TestCase):
    def test_wobble_is_the_swing_about_the_trend(self):
        import numpy as np
        sys.path.insert(0, str(SIM))
        import flights
        t = np.arange(0, 10, 0.05)
        rows = lambda a, slope: [{"t_s": x, "roll_deg": slope * x + a * np.sin(9 * x)} for x in t]  # noqa: E731
        self.assertAlmostEqual(flights.wobble(rows(2.0, 0.0), "roll_deg"), 2 ** 0.5, delta=0.05)
        self.assertLess(flights.wobble(rows(0.0, 3.0), "roll_deg"), 1e-6)      # leaning steadily over is not a wobble
        self.assertEqual(flights.wobble(rows(1.0, 0.0)[:5], "roll_deg"), flights.NO_WOBBLE)


class Turn(unittest.TestCase):
    def test_the_turn_is_scored_against_the_heading_before_it(self):
        import tempfile
        sys.path.insert(0, str(SIM))
        import corners
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            self.assertEqual(corners.turned(t)["turn_off_deg"], 180.0)     # no log: the worst there is
            def log(yaws):
                rows = [f"{0.1 * i:.1f},return,0,0,0,0,170" for i in range(10)]
                rows += [f"{1 + 0.1 * i:.1f},turn,{0.2 if i == 5 else 0.03},0,0,0,{yaws(i)}" for i in range(100)]
                (t / "flight.csv").write_text("t_s,phase,north_m,east_m,roll_deg,pitch_deg,yaw_deg\n" + "\n".join(rows) + "\n")
                return corners.turned(t)
            d = log(lambda i: -100 if i > 20 else 170)                       # 170 + 90 wraps to -100
            self.assertAlmostEqual(d["turn_off_deg"], 0.0, places=6)
            self.assertEqual((d["turn_drift_m"], d["turn_settled_m"]), (0.2, 0.03))
            self.assertAlmostEqual(log(lambda i: 170)["turn_off_deg"], 90.0, places=6)   # never turned


if __name__ == "__main__":
    unittest.main()


class Flow(unittest.TestCase):
    """flow.py solves the craft again only when its shape changes, and draws a plane from the cells it cuts."""

    def setUp(self):
        sys.path[:0] = [str(SIM), str(SIM.parent)]
        import flow
        self.flow = flow

    def test_the_solve_is_kept_until_a_surface_or_the_solver_changes(self):
        import tempfile
        import flow3d
        with tempfile.TemporaryDirectory() as d:
            surf = Path(d)
            (surf / "a.stl").write_bytes(b"solid a")
            (surf / "surfaces.json").write_text("{}")
            first = self.flow.key(surf)
            self.assertEqual(self.flow.key(surf), first)
            (surf / "a.stl").write_bytes(b"solid b")
            second = self.flow.key(surf)
            self.assertNotEqual(second, first)
            old = flow3d.SOLVE_VERSION
            try:
                flow3d.SOLVE_VERSION = old + 1                # a change to how a case is solved: solve again
                self.assertNotEqual(self.flow.key(surf), second)
            finally:
                flow3d.SOLVE_VERSION = old

    def test_a_full_domain_has_no_symmetry_plane(self):
        import tempfile
        import flow3d
        for full in (False, True):
            with tempfile.TemporaryDirectory() as d:
                case = Path(d)
                (case / "system").mkdir()
                (case / "0").mkdir()
                s = {**flow3d.DEFAULTS, "quarter": False, "disks": [[0.0, 0.0, 0.0]], "surfaces": {}, "body_box": None}
                if full:
                    s["full"] = True
                cfg = json.loads((Path(flow3d.__file__).parent / "configs/duct_v3.json").read_text())
                flow3d.write_mesh_dicts(case, cfg, s, [])
                flow3d.write_fields(case, cfg, s, [])
                mesh, u = (case / "system/blockMeshDict").read_text(), (case / "0/U").read_text()
                self.assertEqual("symY" in mesh, not full)
                self.assertEqual("symY" in u, not full)
                self.assertEqual(flow3d._box(s)[0][1], -s["box_m"]["side"] if full else 0.0)
                self.assertIn("(0 1 5 4)", mesh)                       # the y = y0 face: a symmetry plane or far field

    def test_the_walls_are_cut_where_the_plane_crosses_their_faces(self):
        import numpy as np
        M = type("M", (), {})()
        M.points = np.array([[-1.0, 0, 0], [1, 0, 0], [1, 0, 1], [-1, 0, 1], [2, 0, 0], [3, 0, 0], [3, 0, 1]])
        M.face_sizes = np.array([4, 3])                    # a square across x = 0, a triangle beside it
        M.face_points = np.array([0, 1, 2, 3, 4, 5, 6])
        M.face_start = np.array([0, 4])
        M.patch = lambda name: slice(0, 2)
        cut = self.flow.walls(M, 0, 0.0, ["w"])["w"]
        self.assertEqual(cut.shape, (1, 2, 2))             # only the square crosses
        self.assertEqual(sorted(cut[0].tolist()), [[0.0, 0.0], [0.0, 1.0]])

    def test_a_plane_takes_the_cells_it_cuts(self):
        import numpy as np
        M = type("M", (), {})()
        M.cell_centre = np.array([[0.0, 0.1, -0.1], [0.004, 0.2, -0.2], [0.03, 0.3, -0.3]])
        M.volume = np.full(3, 0.01 ** 3)                     # 10 mm cells: a plane at x = 0 cuts those within 5 mm
        U = np.array([[3.0, 4.0, 0.0], [0.0, 0.0, -2.0], [1.0, 1.0, 1.0]])
        across, z, speed, _ = self.flow.plane(M, U, 0, 0.0)
        self.assertEqual(list(across), [0.1, 0.2])
        self.assertEqual(list(z), [-0.1, -0.2])
        self.assertEqual(list(speed), [5.0, 2.0])
        M.cell_centre[2, 0] = 0.005                          # half a cell off: the plane lies on its face, and takes it
        self.assertEqual(len(self.flow.plane(M, U, 0, 0.0)[0]), 3)


class CraftMadeFrom(unittest.TestCase):
    """craft.json is stale when a value it is made from changes, and only then (CAD/bicopter/craft.py, PARAMS_USED)."""

    def setUp(self):
        sys.path[:0] = [str(SIM.parents[1] / "CAD/bicopter")]
        import craft
        import params
        self.craft, self.P = craft, params

    def test_only_the_values_it_uses_make_it_stale(self):
        c, P = self.craft, self.P
        before = c.made_from()
        with unittest.mock.patch.dict(P.LOADS, {"touchdown_m_s": 9.9}):     # the craft is not made from it
            self.assertEqual(c.made_from(), before)
        with unittest.mock.patch.dict(P.LOADS, {"gyro_Nmm": 999.0}):         # it is made from this one
            self.assertNotEqual(c.made_from(), before)
        with unittest.mock.patch.object(P, "tilt_max", P.tilt_max + 1):
            self.assertNotEqual(c.made_from(), before)

    def test_a_value_read_but_not_listed_stops_it(self):
        c, P = self.craft, self.P
        f = str(Path(P.__file__).resolve())
        with tempfile.NamedTemporaryFile("w", suffix=".trace", delete=False) as t:
            t.write(f'v\t{f}\t["LOADS","gyro_Nmm"]\tx\nv\t{f}\t["STANDINS","tray"]\tpresent\nv\t{f}\t["JOINT","pivot"]\tx\n'
                    f'v\t{f}\t["LOADS","touchdown_m_s"]\tx\n')
        try:
            with unittest.mock.patch.dict(os.environ, {"DRONESHIP_TRACE": t.name}):
                self.assertEqual(c.unlisted_reads(), [("LOADS", "touchdown_m_s")])
        finally:
            os.unlink(t.name)
