"""Solve a printed part for the strength checks (tilt-pod/strength.py, tilt-joint/strength.py) with report/fem.py."""
import json
import os
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE)]
sys.path.append(str(HERE.parents[1] / "report"))
import cadcheck as cad  # noqa: E402
import fem  # noqa: E402
import jobs  # noqa: E402
import params as P  # noqa: E402

CLEAR = 1.0                 # mm: stress this close to a clamped or loaded node is an effect of the model, and left out
TRIAL = bool(os.environ.get("DRONESHIP_TRIAL"))
MESHES = Path(os.environ.get("DRONESHIP_CACHE") or HERE.parents[1] / "report/store/cache") / "mesh"
SOLVES = MESHES.parent / "solve"   # unit-load solutions, by their input deck: see solve()


def mesh(cmds, size, t):
    """(nodes, elems) of the part, kept by its script, the size and the tools: faults that change only loads or material mesh nothing."""
    import hashlib
    key = hashlib.sha256(json.dumps([cmds, size, os.environ.get("SOLIDCRAFT_CLI", ""), Path(fem.__file__).read_text()],
                                    sort_keys=True).encode()).hexdigest()
    kept = MESHES / f"{key}.npz"
    if kept.is_file():
        with np.load(kept) as z:
            return z["nodes"], z["elems"]
    (t / "part.json").write_text(json.dumps(cmds))
    cad.solidcraft("run", t / "part.json", "--out", t / "part.step", "--quality", "fine", "--quiet")   # both through the
    nodes, elems = fem.tet_mesh(t / "part.step", size, t)                                                 # machine's scheduler
    MESHES.mkdir(parents=True, exist_ok=True)
    part = kept.with_suffix(f".{os.getpid()}.npz")
    np.savez(part, nodes=nodes, elems=elems)
    part.replace(kept)
    return nodes, elems


def couple_x(y, half, moment, r, z):
    """A moment about x (N mm) as opposite z forces on the holes at +-y; `half` lists their x."""
    f = moment / (2 * y)
    return [{"nodes": [{"cylinder": [x, s * y, r], "z": z} for x in half], "force_N": [0, 0, s * f]} for s in (1, -1)]


def ccx_threads(at_once):
    """CalculiX's threads for each solve: one, since the scheduler gives every solve one core (report/scheduler.py), and threads
    shorten one solve of these models by only about 10 % (frame FEM, 2026-12-19). DRONESHIP_CCX_THREADS overrides it, for timing.
    `at_once` is kept for the callers."""
    if os.environ.get("DRONESHIP_CCX_THREADS"):
        return max(1, int(os.environ["DRONESHIP_CCX_THREADS"]))
    return 1   # one core per solve: report/scheduler.py counts a solve as one core, and threads gained only about 10 %


def solve(cmds, cases, size, fixed, other=None):
    """{case: fields} of the one-body part under each case's loads, meshed once with tetrahedra of `size` mm at most. `fixed` is a list of
    selectors, or {case: list} where the cases are held differently; a selector's "dof" names the directions it holds, 1 to 3, all by
    default. `other`: (selector, E, Poisson's ratio) of a region in another material.
    Every case is solved twice and must agree: one run in 2026-12 gave 380 MPa at a single point where 64 others gave 9.5,
    with the same mesh, and the cause was not found. Trials (DRONESHIP_TRIAL) solve once: the real run keeps the check.
    Each case is solved with its loads scaled to a largest nodal force of 1 N, and the fields scaled back: the model is linear
    (linear elastic, small strain), so this is exact. Every solve keeps its unit-load fields in SOLVES, keyed by the input deck
    and report/fem.py; a trial whose deck is the same takes them from there, so a fault that only changes how large the loads
    are (a touchdown speed) solves nothing. The real run always solves, twice, and so checks the kept fields too."""
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        nodes, elems = mesh(cmds, size, t)
        rules = {n: [(fem.select(nodes, s), s.get("dof", (1, 2, 3))) for s in (fixed[n] if isinstance(fixed, dict) else fixed)] for n in cases}
        # only what is held every way is clamped; a plane of symmetry is no source of false stress
        holds = {n: np.unique(np.concatenate([i for i, _ in v])) for n, v in rules.items()}
        second = fem.select(nodes[elems[:, :4]].mean(1), other[0]) if other else []

        def one(job):
            name, again = job
            held = holds[name]
            w = t / f"{name}_{again}"
            w.mkdir()
            at, f = fem.nodal_loads(nodes, cases[name])
            if not len(held) or not len(at):
                raise ValueError(f"{name}: {len(held)} held and {len(at)} loaded nodes; both must be > 0")
            scale = float(np.abs(f).max()) or 1.0   # solved at unit load: the solve is linear, so the fields scale with it
            fem.write_inp(w / "model.inp", nodes, elems, held, at, f / scale, P.PRINT, "C3D10")
            text = (w / "model.inp").read_text()
            held_so = "".join(f"{k + 1},{d},{d}\n" for i, dofs in rules[name] for k in i for d in dofs)
            text = text.replace("*BOUNDARY\nFIXED,1,3\n", "*BOUNDARY\n" + held_so)
            if other:
                sets = "*ELSET, ELSET=OTHER\n" + "".join(f"{k + 1},\n" for k in second) + "*ELSET, ELSET=MAIN\n" + "".join(f"{k + 1},\n" for k in np.setdiff1d(np.arange(len(elems)), second))
                text = text.replace("*SOLID SECTION, ELSET=EALL, MATERIAL=M\n", f"*MATERIAL, NAME=N\n*ELASTIC\n{other[1]},{other[2]}\n{sets}*SOLID SECTION, ELSET=MAIN, MATERIAL=M\n*SOLID SECTION, ELSET=OTHER, MATERIAL=N\n")
            (w / "model.inp").write_text(text)
            import hashlib
            kept = SOLVES / f"{hashlib.sha256((text + Path(fem.__file__).read_text()).encode()).hexdigest()}.npz"
            if TRIAL and kept.is_file():   # the same deck at unit load was solved before: scale its fields
                with np.load(kept) as z:
                    disp, s = z["disp"] * scale, z["s"] * scale
                return {"nodes": nodes, "elems": elems, "disp": disp, "s": s, "vm": fem.von_mises(s), "fixed": held, "load_idx": at, "load_f": f,
                        "skip": np.unique(elems[second]) if other else []}
            r = jobs.run(["ccx", "-i", "model"], cwd=w, kind="solve", mem_gb=fem.SOLVE_GB, env={**os.environ, "OMP_NUM_THREADS": str(threads)})   # the scheduler queues it within the machine's cores and memory, below the flight lanes
            if r.returncode or not (w / "model.frd").exists():
                raise RuntimeError(f"ccx failed on {name}:\n{r.stdout[-2000:]}")
            disp, s = fem.read_frd(w / "model.frd", len(nodes))
            SOLVES.mkdir(parents=True, exist_ok=True)
            part = kept.with_suffix(f".{os.getpid()}.{name}.{again}.npz")
            np.savez(part, disp=disp, s=s)
            part.replace(kept)
            disp, s = disp * scale, s * scale
            return {"nodes": nodes, "elems": elems, "disp": disp, "s": s, "vm": fem.von_mises(s), "fixed": held, "load_idx": at, "load_f": f, "skip": np.unique(elems[second]) if other else []}

        todo = [(n, k) for n in cases for k in ((1,) if os.environ.get("DRONESHIP_TRIAL") else (1, 2))]
        workers = max(1, min(len(todo), jobs.cores()))   # each solve is nearly serial: side by side gains most; the scheduler holds the machine's limit
        threads = ccx_threads(workers)
        with ThreadPoolExecutor(workers) as pool:
            got = dict(zip(todo, pool.map(one, todo)))
    for n in (() if os.environ.get("DRONESHIP_TRIAL") else cases):
        a, b = got[n, 1], got[n, 2]
        if abs(a["s"] - b["s"]).max() > 0.01 * a["vm"].max():
            sys.exit(f"{n}: two solves of the same case disagree; run it again")
    return {n: got[n, 1] for n in cases}


def stress(r, layers):
    """Peaks of the stress averaged over 1 mm spheres: von Mises, and the pull across the print's layers, which lie square
    to the axis `layers`. A sharp inside corner still rises slowly as the mesh gets finer."""
    x, n = r["nodes"], len(r["nodes"])
    near = cKDTree(x[np.r_[r["fixed"], r["load_idx"]]]).query(x)[0] < CLEAR
    near[np.asarray(r.get("skip", []), int)] = True      # the other material
    i, j = cKDTree(x).query_pairs(1.0, output_type="ndarray").T
    count = 1 + np.bincount(i, minlength=n) + np.bincount(j, minlength=n)
    out = {"nodes": n, "applied_N": r["load_f"].sum(0).round(4).tolist()}
    for name, v in (("stress_MPa", r["vm"]), ("layer_pull_MPa", r["s"][:, "xyz".index(layers)])):
        avg = np.where(near, -np.inf, (v + np.bincount(i, v[j], n) + np.bincount(j, v[i], n)) / count)
        k = int(np.argmax(avg))
        out |= {name: float(avg[k]), name.replace("MPa", "at_mm"): x[k].round(1).tolist()}
    return out
