"""Keep a plan step's output and give it back when the step would read the same files again.

Used by trials, faults and ranges (trials.run), each in a scratch copy of the repository, never by `tool run`. A step runs once with
trace/sitecustomize.py on its PYTHONPATH, which records every file its Python processes open, list or hand to a program. What it read inside
the copy, and what it wrote, become an entry under the step's text. Later, in another copy, the step is skipped if every file one of its
entries read is the same (or absent alike): its files are written back instead.

Steps run without bytecode, so that every module is read as source and seen.

What the trace cannot see: a file read by a program other than Python whose path it was not given (none of the plan's programs does
this: SolidCraft, ccx and Gmsh get their paths as arguments or from Python), and files outside the copy, which only the tools' paths in
the key stand for. Set DRONESHIP_NOCACHE=1, or give `--again`, to run every step.
"""
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

TRACE = Path(__file__).resolve().parent / "trace"
SKIP = ("__pycache__",)
ENV = ("SOLIDCRAFT_CLI", "DRONESHIP_TRIAL")  # what of the environment a step's result can depend on, beyond its files


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def listing(path, made=()):
    """The folder's names, but for those the step writes itself."""
    return hashlib.sha256("\0".join(sorted(set(os.listdir(path)) - set(made))).encode()).hexdigest()


def made_in(folder, writes):
    return [Path(w).name for w in writes if str(Path(w).parent) == folder]


def key(step, env):
    """The step's text, with {iter} still in it, and what it is run with."""
    tools = {k: env.get(k, "") for k in ENV} | {"python": os.path.realpath(shutil.which("python3") or "")}
    return hashlib.sha256(json.dumps([step, tools], sort_keys=True).encode()).hexdigest()


def state(root, rel):
    p = root / rel
    return sha(p) if p.is_file() else None


def matches(root, entry):
    return all(state(root, r) == h for r, h in entry["reads"].items()) and \
        all((root / d).is_dir() and listing(root / d, made_in(d, entry["writes"])) == h for d, h in entry["dirs"].items())


def lookup(home, root, step, env):
    """The files of an entry that fits the copy at `root`, written into it; or None."""
    for f in sorted((home / key(step, env)).glob("*.json")):
        entry = json.loads(f.read_text())
        if matches(root, entry):
            for rel, h in entry["writes"].items():
                (root / rel).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(home / "objects" / h, root / rel)
            return entry
    return None


def inside(root, path):
    try:
        rel = Path(path).resolve().relative_to(root)
    except ValueError:
        return None
    return None if not rel.parts or any(p in SKIP for p in rel.parts) or rel.suffix == ".pyc" else str(rel)


def run(home, root, step, argv, env):
    """Run argv in `root` as the step `step`, from the cache if it can be. Returns (CompletedProcess or None if it was cached, its log)."""
    root, home = Path(root).resolve(), Path(home)
    if env.get("DRONESHIP_NOCACHE") != "1" and (hit := lookup(home, root, step, env)) is not None:
        return None, hit.get("log", "")
    with tempfile.NamedTemporaryFile("r", suffix=".trace") as t:
        # No bytecode: a module loaded from a valid .pyc is never opened as source, so the trace would miss it and a later
        # change to it (params.py) would hit the old entry. The empty prefix hides any __pycache__ already in the copy.
        run_env = {**env, "DRONESHIP_TRACE": t.name, "PYTHONPATH": os.pathsep.join(filter(None, [str(TRACE), env.get("PYTHONPATH")])),
                   "PYTHONDONTWRITEBYTECODE": "1", "PYTHONPYCACHEPREFIX": tempfile.mkdtemp(prefix="nopyc-")}
        r = subprocess.run(argv, cwd=root, env=run_env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        events = [ln.rstrip("\n").split(" ", 1) for ln in t if " " in ln]
    if r.returncode:
        return r, r.stdout
    wrote = {p for kind, path in events if kind == "w" and (p := inside(root, path))}
    read = {p for kind, path in events if kind in "ra" and (p := inside(root, path))} - wrote
    read |= {p for a in argv if (p := inside(root, root / a)) and (root / p).is_file()} - wrote
    dirs = {p for kind, path in events if kind == "d" and (p := inside(root, path)) and (root / p).is_dir()}
    entry = {"step": step, "reads": {p: state(root, p) for p in sorted(read)}, "dirs": {d: listing(root / d, made_in(d, wrote)) for d in sorted(dirs)},
             "writes": {}, "log": r.stdout[-3000:]}
    (home / "objects").mkdir(parents=True, exist_ok=True)
    for p in sorted(wrote):
        if (root / p).is_file():
            h = entry["writes"][p] = sha(root / p)
            if not (home / "objects" / h).exists():
                shutil.copyfile(root / p, home / "objects" / h)
    folder = home / key(step, env)
    folder.mkdir(parents=True, exist_ok=True)
    body = json.dumps(entry, sort_keys=True)
    (folder / f"{hashlib.sha256(body.encode()).hexdigest()[:16]}.json").write_text(body)
    return r, r.stdout


def footprint(home, step, env):
    """(read, wrote) of the step, relative paths, as every entry it has under either kind of run (a trial's or `tool run`'s) recorded
    them; a folder the step listed counts as read. None if no entry has them: then nothing is known of what the step touches."""
    reads, writes, seen = set(), set(), False
    for trial in ("1", ""):
        for f in (Path(home) / key(step, {**env, "DRONESHIP_TRIAL": trial})).glob("*.json"):
            entry, seen = json.loads(f.read_text()), True
            reads |= set(entry["reads"]) | {d + "/" for d in entry["dirs"]}
            writes |= set(entry["writes"])
    return (reads, writes) if seen else None


def depends(a, b):
    """Must the later step b wait for the earlier step a? Yes if either's footprint is unknown, if a writes what b reads or a file
    directly in a folder b lists, if b overwrites what a reads, or if both write one file."""
    if a is None or b is None:
        return True
    (ra, wa), (rb, wb) = a, b

    def meets(reads, writes):   # a listed folder sees only the names directly in it
        return bool(reads & writes) or any(r.endswith("/") and any(str(Path(w).parent) + "/" == r for w in writes) for r in reads)
    return meets(rb, wa) or meets(ra, wb) or bool(wa & wb)

