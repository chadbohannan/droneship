"""An iteration's plan, and design trials: the plan run on a changed design in a scratch copy of the repository.

The plan is cases/plan.json in the iteration's workspace:
  {"steps":  ["python3 CAD/P/PART/gen.py", "python3 CAD/P/PART/gen.py check {iter}/results/fit.json", ...],
   "faults": [{"name": "wall through the motor", "set": {"POD.wall": "9"}, "must_fail": ["C4"], "steps": ["gen.py$"]}]}
Steps run in order from the repository's root; {iter} is the iteration's workspace. The project's own check
(CAD/PROJECT/requirements.json, "check", a list of steps) always comes last, and its "faults" are added to the plan's. A fault is a trial that the criteria or craft
requirements it names must fail, which shows that their checks can see the problem they are there for. Its "steps" name
steps by a part of their text, or by their end with a "$" after it, and default to all.

A trial never touches the working tree or the iteration's results, so it is not evidence for a criterion. The store
keeps its result files, images and the design files it ran on.
"""
import contextlib
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import estimates
import sources
import store
from common import now, sha

KEEP = {".json", ".png", ".svg"}  # result files kept from a trial; solver fields are not


def plan(it):
    """{"steps", "faults", "project"} of the iteration. The project's check, "project", ends the steps; its faults run only that."""
    f = store.workspace(it) / "cases/plan.json"
    doc = json.loads(f.read_text()) if f.exists() else {}
    steps, craft = list(doc.get("steps", [])), store.requirements_doc(it["project_id"])
    check = craft.get("check", [])
    return {"steps": steps + [s for s in check if s not in steps], "project": check,
            "faults": doc.get("faults", []) + [{"steps": check, **f} for f in craft.get("faults", [])]}


def pick(steps, parts):
    """The steps whose text has any of `parts` ("x$": ends with x); all of them when `parts` is empty."""
    has = lambda s, p: s.endswith(p[:-1]) if p.endswith("$") else p in s  # noqa: E731
    for p in parts or ():
        if not any(has(s, p) for s in steps):
            raise ValueError(f"no step of the plan contains {p!r}; the steps are: " + "; ".join(steps or ["none"]))
    return [s for s in steps if not parts or any(has(s, p) for p in parts)]


def run_steps(root, ws, steps, env=None, say=print):
    """Run the steps in `root`. Returns (the step that failed or None, the end of its output)."""
    for s in steps:
        argv = [a.replace("{iter}", str(ws)) for a in shlex.split(s)]
        argv[0] = sys.executable if argv[0] == "python3" else argv[0]
        say(f"  {s}")
        r = subprocess.run(argv, cwd=root, env={**os.environ, **(env or {})}, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        if r.returncode:
            return s, r.stdout[-3000:]
    return None, ""


def repo_files():
    r = subprocess.run(["git", "ls-files", "-co", "--exclude-standard", "-z"], cwd=store.REPO, capture_output=True, text=True)
    names = r.stdout.split("\0") if r.returncode == 0 else [str(f.relative_to(store.REPO)) for f in store.REPO.rglob("*")]
    return [n for n in names if n and (store.REPO / n).is_file()]


@contextlib.contextmanager
def scratch(it):
    """(root, workspace): a copy of the repository's files and the iteration's workspace without its results."""
    home = store.ROOT / "scratch"
    home.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=home) as t:
        root = Path(t)
        for n in repo_files():
            (root / n).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(store.REPO / n, root / n)
        real, ws = store.workspace(it), root / "report/store/work" / store.address(it)
        (ws / "results").mkdir(parents=True)
        for f in real.rglob("*"):
            r = f.relative_to(real)
            if f.is_file() and r.parts[0] not in ("results", "deps", "work") and not store.built(r):
                (ws / r).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(f, ws / r)
        yield root, ws


def change(it, root, name, value):
    """Set the named value, NAME or FILE:NAME, in the scratch copy."""
    only, name = name.split(":", 1) if ":" in name else (None, name)
    hits = []
    for f in sources.files(it["project_id"], [only] if only else []):
        if f.endswith(".py") and only in (None, f):
            if sources.value((store.REPO / f).read_text(), name) is not None:
                hits.append(f)
    if len(hits) != 1:
        raise ValueError(f"{name} is set in {', '.join(hits)}: give it as FILE:{name}" if hits else
                         f"no value named {name} in the files of CAD/{it['project_id']}")
    f = root / hits[0]
    f.write_text(sources.assign(f.read_text(), name, value))


def run(db, it, name, changes=None, note="", steps=None, kind="try", must_fail=None, say=print, then=()):
    """Run the plan on the working tree with `changes` {name: value}, and the commands `then` after it, and keep what it gave.
    Returns the trial's row."""
    todo = ([] if then and not steps else pick(plan(it)["steps"], steps)) + list(then)
    if not todo:
        raise ValueError(f"{store.address(it)} has no plan: write its steps to {store.workspace(it) / 'cases/plan.json'} (see trials.py)")
    with scratch(it) as (root, ws):
        for k, v in (changes or {}).items():
            change(it, root, k, str(v))
        used = {f: store.put_object(root / f) for f in store.source_now(db, it) if (root / f).is_file()}
        failed, log = run_steps(root, ws, todo, {"DRONESHIP_TRIAL": "1", "DRONESHIP_STORE": str(root / "report/store")}, say)
        made = [f for f in sorted((ws / "results").rglob("*")) if f.is_file() and f.suffix in KEEP
                and not store.SKIP_DIRS & set(f.relative_to(ws).parts)]
        for f in made:  # keep the text of the files each result names, to show later what changed
            for k, h in store.inputs_of(json.loads(f.read_text()) if f.suffix == ".json" else None).items():
                if Path(k).suffix in sources.KINDS and (root / k).is_file() and sha(root / k) == h:
                    store.put_object(root / k)
        rows = [(str(f.relative_to(ws)), store.put_object(f), f.read_text() if f.suffix == ".json" else None) for f in made]
    with db:
        i = db.execute("""INSERT INTO trial (iteration_id, kind, name, note, changes, steps, must_fail, failed_step, log, created)
                          VALUES (?,?,?,?,?,?,?,?,?,?)""",
                       (it["id"], kind, name, note, json.dumps(changes or {}), json.dumps(todo), json.dumps(must_fail) if must_fail else None, failed, log, now())).lastrowid
        db.executemany("INSERT INTO trial_file VALUES (?,?,?,?)", [(i, *r) for r in rows])
        db.executemany("INSERT INTO trial_source VALUES (?,?,?)", [(i, f, h) for f, h in used.items()])
    return db.execute("SELECT * FROM trial WHERE id=?", (i,)).fetchone()


def faults(db, it, only=None, say=print, again=False):
    """Run the plan's faults. One that was caught is kept, unless `again`, until the fault or the check it tests changes: it shows what
    the check can see, which a change of the design seldom alters. Returns store.faults()."""
    store.refresh(db, it)  # store.faults() goes by the recorded plan
    listed = [{**f, "must_fail": [store.own_id(db, it, i) for i in f.get("must_fail", [])]} for f in plan(it)["faults"]]
    ids = {c["id"] for c in (store.criteria(db, it) or {"criteria": []})["criteria"]} | {r["id"] for r in store.uncovered(db, it)}
    for f in listed:
        if not f["must_fail"] or set(f["must_fail"]) - ids:
            raise ValueError(f"{f['name']}: must_fail is a list of criteria of {store.address(it)}: {', '.join(sorted(ids))}")
    steps, runs = plan(it)["steps"], {t["name"]: t for t in store.trials(db, it, "fault")}
    good = {}
    for r in store.faults(db, it):
        good[r["name"]] = good.get(r["name"], True) and r["caught"] and not r["stopped"] and not r["stale"]
    for f in listed:
        t = runs.get(f["name"])
        same = t and (json.loads(t["changes"]), json.loads(t["must_fail"]), json.loads(t["steps"])) == (f.get("set") or {}, f["must_fail"], pick(steps, f.get("steps")))
        if not only or only in f["name"]:
            if same and good.get(f["name"]) and not again:
                say(f"{f['name']}: kept, neither the fault nor its check changed")
                continue
            say(f"{f['name']} (must fail {', '.join(f['must_fail'])})")
            run(db, it, f["name"], f.get("set"), f.get("note", ""), f.get("steps"), "fault", f["must_fail"], say)
    return store.faults(db, it)


def ranges(db, it, only=None, again=False, say=print, full=False):
    """Run the estimates of estimates.json at the ends of their ranges, by the shortcuts described in estimates.py or, with `full`, the plan
    at both ends of each. Then, for a criterion that only several of them together could overturn, or that calculated ones could, run the plan
    with all of those at their worse ends. A run that still holds is kept, unless `again`. Returns estimates.effects()."""
    store.refresh(db, it)
    steps, runs, done = plan(it)["steps"], {t["name"]: t for t in store.trials(db, it, "range")}, set()
    now = estimates.measured(db, it)
    files = list(dict.fromkeys(r["value"].split(":", 1)[0] for r in now.values()))
    every = [e for e in estimates.listed(db, it) if not only or only in e["id"]]
    command = next((e["command"] for e in every if e["command"]), None)

    def holds(name, changes):
        t = runs.get(name)
        sums = t is not None and estimates.calculated(t, command)
        return t is not None and not (full and sums) and not (again and name not in done) and not estimates.old(db, it, t, changes, [] if sums else files)

    def at(name, changes, todo, then=()):
        if todo or then:
            say(f"{name}: " + ", ".join(f"{k} = {v}" for k, v in changes.items()))
            runs[name] = run(db, it, name, changes, steps=[s + "$" for s in todo], kind="range", say=say, then=then)
            done.add(name)

    def one(e, end):
        name, changes = f"{e['id']} {end}", e["ends"][end]
        if not holds(name, changes):
            if e["command"] and not full:
                at(name, changes, pick(steps, e["calc"]), [e["command"]])
            else:
                at(name, changes, estimates.steps_of(e, steps))

    if not full:
        sums = [(f"{e['id']} {end}", c) for e in every if e["command"] for end, c in e["ends"].items()]
        if any(not holds(n, c) or estimates.calculated(runs[n], command) for n, c in sums):
            if again or estimates.miscalculated(db, it, runs.get(estimates.PRESENT), now):
                at(estimates.PRESENT, {}, [], [command])
            if (wrong := estimates.miscalculated(db, it, runs[estimates.PRESENT], now)):
                raise ValueError(f"{'; '.join(wrong)}. Mend the command, or run `tool ranges` with --full: {command}")
        for name, g in estimates.effects(db, it)["groups"].items():
            members = [e for e in every if e["id"] in g["members"]]
            if len(members) == len(g["members"]) and (g["todo"] or again):  # with --only, its members alone
                need = {s for e in members for s in estimates.steps_of(e, steps)}
                at(f"group {name}", g["changes"], [s for s in steps if s in need])
    for _ in range(1 if full else 2):  # the second time for the other end, where the first one says that it matters
        rows = {r["id"]: r for r in estimates.effects(db, it)["estimates"]}
        for e in every:
            r = rows[e["id"]]
            for end in e["ends"]:
                if full or (not r["with"] and end in r["ran"] + r["missing"]):
                    one(e, end)
    if not only:
        for c in estimates.effects(db, it)["criteria"]:
            if c["passes"] and c["sum_fails"] and (not c["alone"] or c["calculated"]) and not holds(f"together {c['id']}", c["changes"]):
                need = {s for e in every if e["id"] in dict(c["by"]) for s in estimates.steps_of(e, steps)}
                at(f"together {c['id']}", c["changes"], [s for s in steps if s in need])
    return estimates.effects(db, it)


def restore(db, trial, folder):
    """Write the design files a trial ran on into `folder`."""
    out = Path(folder)
    if out.exists() and any(out.iterdir()):
        raise ValueError(f"{folder} is not empty")
    for r in db.execute("SELECT path, sha256 FROM trial_source WHERE trial_id=?", (trial["id"],)):
        (out / r["path"]).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(store.object_path(r["sha256"]), out / r["path"])
    return out
