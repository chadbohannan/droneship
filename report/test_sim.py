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
