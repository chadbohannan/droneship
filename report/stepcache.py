"""Keep a workflow step's output and give it back when the step would read the same files again.

Used by trials, faults and ranges (trials.run), each in a scratch copy of the repository, never by `tool run`. A step runs once with
trace/sitecustomize.py on its PYTHONPATH, which records every file its Python processes open, list or hand to a program. What it read inside
the copy, and what it wrote, become an entry under the step's text. Later, in another copy, the step is skipped if every file one of its
entries read is the same (or absent alike): its files are written back instead.

Steps run without bytecode, so that every module is read as source and seen.

What the trace cannot see: a file read by a program other than Python whose path it was not given (none of the workflow's programs does
this: SolidCraft, ccx and Gmsh get their paths as arguments or from Python), and files outside the copy, which only the tools' paths in
the key stand for. Set DRONESHIP_NOCACHE=1 to run every step anew; it is still traced, and its entry written.
"""
import collections
import hashlib
import json
import os
import shutil
import tempfile
import time
from pathlib import Path

import jobs
from common import RECORD_KEEPING

TRACE = Path(__file__).resolve().parent / "trace"
SKIP = ("__pycache__",)
UNCOUNTED = {f"report/{n}.py" for n in RECORD_KEEPING}   # they keep records or say when work runs (common.py): an edit leaves cached steps current
PARAMS = "CAD/*/params.py"   # each project's parameter module: a step is held to the values of the names it reads, not the whole file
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


_VALUES = {}


def values(root, rel, names):
    """{name: hash} of the named values (JSON paths) in the parameter module at root/rel (trace/paramvalues.py); None if it is
    missing or fails to load."""
    p = root / rel
    if not p.is_file():
        return None
    k = sha(p)
    want = [n for n in names if (k, n) not in _VALUES]
    if want:
        import subprocess
        import sys
        r = subprocess.run([sys.executable, "-B", str(TRACE / "paramvalues.py"), str(p)], cwd=root, capture_output=True, text=True,
                           input=json.dumps([json.loads(n) for n in want]),
                           env={e: v for e, v in os.environ.items() if not e.startswith("DRONESHIP_TRACE")})
        if r.returncode:
            return None
        _VALUES.update({(k, n): h for n, h in json.loads(r.stdout).items()})
    return {n: _VALUES[k, n] for n in names}


def same(was, now):
    return now != "-" if was == "present" else now == was


WORK = "report/store/work/"


def generic(path, ws):
    """A path in the copy, with the iteration's workspace (`ws`, relative to the copy) written as {iter}: an entry made in one
    iteration's workspace then fits another's, whose steps read and write the same files there."""
    return "{iter}" + path[len(ws):] if ws and (path == ws or path.startswith(ws + "/")) else path


def concrete(path, ws):
    """A path of an entry, with {iter} the workspace `ws` of this copy."""
    return ws + path[len("{iter}"):] if path.startswith("{iter}") else path


def placed(entry, ws):
    """The entry with its paths for the copy whose workspace is `ws` (relative to the copy)."""
    return {**entry, "reads": {concrete(k, ws): v for k, v in entry["reads"].items()},
            "writes": {concrete(k, ws): v for k, v in entry["writes"].items()},
            "dirs": {concrete(k, ws): v for k, v in entry["dirs"].items()}}


def matches(root, entry):
    for rel, names in entry.get("values", {}).items():
        now = values(root, rel, list(names)) if names else {}
        if now is None or not all(same(h, now[n]) for n, h in names.items()):
            return False
    return all(state(root, r) == h for r, h in entry["reads"].items()) and \
        all((root / d).is_dir() and listing(root / d, made_in(d, entry["writes"])) == h for d, h in entry["dirs"].items())


def lookup(home, root, step, env, ws=""):
    """The files of an entry that fits the copy at `root` (its workspace at `ws`, relative to it), written into it; or None."""
    for f in sorted((home / key(step, env)).glob("*.json")):
        entry = placed(json.loads(f.read_text()), ws)
        if any(w.startswith(WORK) and not (ws and w.startswith(ws + "/")) for w in entry["writes"]):
            continue   # an entry that wrote into another iteration's workspace (made before paths there were kept as {iter})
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


def run(home, root, step, argv, env, ws=None):
    """Run argv in `root` as the step `step`, from the cache if it can be. Returns (CompletedProcess or None if it was cached, its log,
    {path: sha256} of what it read: the entry's record, or the trace of this run; None if it failed, so nothing was recorded)."""
    root, home = Path(root).resolve(), Path(home)
    ws = inside(root, ws) or "" if ws else ""   # the iteration's workspace in the copy: its paths are kept as {iter}
    if env.get("DRONESHIP_NOCACHE") != "1" and (hit := lookup(home, root, step, env, ws)) is not None:
        return None, hit.get("log", ""), {**hit["reads"], **{r: state(root, r) for r in hit.get("values", {})}}
    with tempfile.NamedTemporaryFile("r", suffix=".trace") as t:
        # No bytecode: a module loaded from a valid .pyc is never opened as source, so the trace would miss it and a later
        # change to it (params.py) would hit the old entry. The empty prefix hides any __pycache__ already in the copy.
        run_env = {**env, "DRONESHIP_TRACE": t.name, "PYTHONPATH": os.pathsep.join(filter(None, [str(TRACE), env.get("PYTHONPATH")])),
                   "PYTHONDONTWRITEBYTECODE": "1", "PYTHONPYCACHEPREFIX": tempfile.mkdtemp(prefix="nopyc-"),
                   "DRONESHIP_PARAMS": os.pathsep.join(str(p) for p in sorted(root.glob(PARAMS)))}
        began = time.time()   # a file time that trails the clock only counts a file as read: a miss, never a wrong hit
        r = jobs.run(argv, kind="step", cwd=root, env=run_env, merge=True)   # a step job of the machine's scheduler
        lines = [ln.rstrip("\n") for ln in t if len(ln) > 2]
    events = [ln.split(" ", 1) for ln in lines if ln[0] in "rwda" and ln[1] == " "]
    if r.returncode:
        return r, r.stdout, None
    wrote = {p for kind, path in events if kind == "w" and (p := inside(root, path))}
    # a file changed after the step began was written by it, perhaps by a program the trace cannot see (the simulator's logs)
    wrote |= {p for kind, path in events if kind in "ra" and (p := inside(root, path)) and (root / p).is_file() and (root / p).stat().st_mtime >= began}
    read = {p for kind, path in events if kind in "ra" and (p := inside(root, path))} - wrote - UNCOUNTED
    read |= {p for a in argv if (p := inside(root, root / a)) and (root / p).is_file()} - wrote
    dirs = {p for kind, path in events if kind == "d" and (p := inside(root, path)) and (root / p).is_dir()}
    held = held_values(root, lines, read)
    entry = {"step": step, "reads": {generic(p, ws): state(root, p) for p in sorted(read - set(held))}, "values": held,
             "dirs": {generic(d, ws): listing(root / d, made_in(d, wrote)) for d in sorted(dirs)}, "writes": {}, "log": r.stdout[-3000:]}
    (home / "objects").mkdir(parents=True, exist_ok=True)
    for p in sorted(wrote):
        if (root / p).is_file():
            h = entry["writes"][generic(p, ws)] = sha(root / p)
            if not (home / "objects" / h).exists():
                shutil.copyfile(root / p, home / "objects" / h)
    folder = home / key(step, env)
    folder.mkdir(parents=True, exist_ok=True)
    body = json.dumps(entry, sort_keys=True)
    (folder / f"{hashlib.sha256(body.encode()).hexdigest()[:16]}.json").write_text(body)
    return r, r.stdout, {p: state(root, p) for p in sorted(read)}


def held_values(root, lines, read):
    """{module: {name: hash}} for each parameter module the step imported and read: the values it read stand for the file.
    A module the step also read as text (opened more often than imported), whose names it listed, or with a value of no stable repr
    read, is held as a whole file instead."""
    loaded = {p for ln in lines if ln.startswith("m ") and (p := inside(root, ln[2:]))}
    imports = collections.Counter(inside(root, ln[2:]) for ln in lines if ln.startswith("m "))
    opened = collections.Counter(inside(root, ln[2:]) for ln in lines if ln.startswith("r "))
    opened.subtract(inside(root, ln[2:]) for ln in lines if ln.startswith("x "))   # evidence.write hashing its inputs
    # each import opens the source once; any other open read the file as text (craft.made_from hashes it), so the whole file counts
    whole = {p for p in loaded if opened[p] > imports[p]}
    got = {}
    for ln in lines:
        if ln.startswith("v\t"):
            _, path, name, h = ln.split("\t")
            if (p := inside(root, path)) in loaded:
                if name == "*" or h == "None":
                    whole.add(p)
                got.setdefault(p, {}).setdefault(name, h)   # the first read is the input; a later one may see the step's own change
    return {p: dict(sorted(v.items())) for p, v in got.items() if p not in whole and p in read} | \
        {p: {} for p in loaded - whole - set(got) if p in read}


def footprint(home, step, env):
    """(read, wrote) of the step, relative paths, as every entry it has under either kind of run (a trial's or `tool run`'s) recorded
    them; a folder the step listed counts as read. None if no entry has them: then nothing is known of what the step touches."""
    reads, writes, seen = set(), set(), False
    for trial in ("1", ""):
        for f in (Path(home) / key(step, {**env, "DRONESHIP_TRIAL": trial})).glob("*.json"):
            entry, seen = json.loads(f.read_text()), True
            reads |= set(entry["reads"]) | set(entry.get("values", {})) | {d + "/" for d in entry["dirs"]}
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

