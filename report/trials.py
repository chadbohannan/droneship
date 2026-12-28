"""An iteration's workflow, and design trials: the workflow run on a changed design in a scratch copy of the repository.

The workflow is cases/workflow.json in the iteration's workspace:
  {"steps":  ["python3 CAD/P/PART/gen.py", "python3 CAD/P/PART/gen.py check {iter}/results/fit.json", ...],
   "faults": [{"name": "wall through the motor", "set": {"POD.wall": "9"}, "must_fail": ["C4"], "steps": ["gen.py$"]}]}
Steps run in order from the repository's root; {iter} is the iteration's workspace. The project's own check
(CAD/PROJECT/requirements.json, "check", a list of steps) always comes last, and its "faults" are added to the workflow's. A fault is a trial that the criteria or craft
requirements it names must fail, which shows that their checks can see the problem they are there for. Its "steps" name
steps by a part of their text, or by their end with a "$" after it, and default to all.

A trial never touches the working tree or the iteration's results, so it is not evidence for a criterion. The store
keeps its result files, images and the design files it ran on.

Faults and ranges only need values, so they leave out what only draws: a step whose second word is "figures", and a step's
"--figures DIR". They run several at a time (`--jobs`). A fault stops after the step that makes every criterion it names fail, unless a
later step names the file that criterion reads. Every trial keeps each step's output in a cache (stepcache.py) and skips a step whose
files are as they were in an earlier trial. `again` repeats trials that are kept, still through the cache: an entry is used only when every
file its step read is as it was, so a step kept is as current as one run anew, and the trial's reads are recorded either way
(trial_read). DRONESHIP_NOCACHE=1 runs every step anew, still traced.
"""
import contextlib
import json
import threading
from concurrent.futures import ThreadPoolExecutor
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import estimates
import sources
import jobs
import stepcache
import store
from common import now, sha

KEEP = {".json", ".png", ".svg", ".gif"}  # result files kept from a trial; solver fields are not
JOBS = 4  # faults or range ends at a time, each in a scratch copy of the repository (disk and copying time); their steps, solves and lanes queue at the scheduler


def without_figures(steps):
    """The steps but for what only draws figures."""
    import re
    return [re.sub(r"\s+--figures\s+\S+", "", s) for s in steps if (shlex.split(s) + ["", ""])[1:3].count("figures") == 0]


def caught(it, ws, must_fail, later):
    """Whether every criterion of `must_fail` already fails on the results in `ws`, and no step of `later` names its file."""
    if not must_fail:
        return False
    listed = own_db(lambda db: {c["id"]: c for c in (store.criteria(db, it) or {"criteria": []})["criteria"] + store.uncovered(db, it)})
    for i in must_fail:
        c = listed.get(i)
        if not c:
            return False
        file, path = c["value"].split(":", 1)
        doc = ws / file
        if any(Path(file).name in s for s in later) or not doc.is_file():
            return False
        try:
            if store.judge(c, store.lookup(json.loads(doc.read_text()), path)):
                return False
        except (KeyError, IndexError, TypeError, ValueError):
            return False
    return True


def pool(jobs, todo, say=print):
    """Call each of `todo` (name, function) on a pool of `jobs`, each with its own say() that names it."""
    if jobs <= 1 or len(todo) <= 1:
        return [f(say) for _, f in todo]
    lock = threading.Lock()

    def tell(name):
        def said(m):
            with lock:
                say(f"[{name}] {m}")
        return said
    with ThreadPoolExecutor(jobs) as ex:
        return list(ex.map(lambda t: t[1](tell(t[0])), todo))


def workflow(it):
    """{"steps", "faults", "project"} of the iteration. The project's check, "project", ends the steps; its faults run only that."""
    f = store.workflow_file(it)
    doc = json.loads(f.read_text()) if f.exists() else {}
    steps, craft = list(doc.get("steps", [])), store.requirements_doc(it["project_id"], it["part_id"])
    check = craft.get("check", [])
    return {"steps": steps + [s for s in check if s not in steps], "project": check,
            "faults": doc.get("faults", []) + [{"steps": check, **f} for f in craft.get("faults", [])]}


def pick(steps, parts, absent=None):
    """The steps whose text has any of `parts` ("x$": ends with x); all of them when `parts` is empty. A part that no step has is an
    error, unless `absent` is a list: then it is added there and left out."""
    has = lambda s, p: s.endswith(p[:-1]) if p.endswith("$") else p in s  # noqa: E731
    for p in list(parts or ()):
        if not any(has(s, p) for s in steps):
            if absent is not None:
                absent.append(p)
                parts = [q for q in parts if q != p]
                continue
            raise ValueError(f"no step of the workflow contains {p!r}; the steps are: " + "; ".join(steps or ["none"]))
    return [s for s in steps if not parts or any(has(s, p) for p in parts)] if parts or absent is None or not absent else []


STEP_JOBS = int(os.environ.get("DRONESHIP_STEP_JOBS") or 8)  # steps of one run at a time; the scheduler's steps pool bounds the whole machine


def run_steps(root, ws, steps, env=None, say=print, cache=None, done=None, deps=None, jobs=None, record=None):
    """Run the steps in `root`; through the step cache in the folder `cache` if one is given. `done(later steps)` says when to stop early.
    With `deps`, a step cache's folder, steps whose recorded files do not meet run side by side, `jobs` at a time (stepcache.depends);
    a step with no record runs alone, after those before it. Returns (the step that failed or None, the end of its output).
    `record`, a list, gets each step's reads as it ran ({path: sha256}, or None when the step was not traced: no cache, or it failed)."""
    jobs = STEP_JOBS if jobs is None else jobs
    if deps and not done and jobs > 1 and len(steps) > 1:
        return run_side_by_side(root, ws, steps, env, say, cache, deps, jobs, record)
    return run_in_order(root, ws, steps, env, say, cache, done, record)


def one_step(root, ws, s, env, cache):
    """Run one step: (CompletedProcess, or None if the cache gave it, its output, seconds, what it read or None: stepcache.run)."""
    import time
    argv = [a.replace("{iter}", str(ws)) for a in shlex.split(s)]
    argv[0] = sys.executable if argv[0] == "python3" else argv[0]
    full, t = {**os.environ, **(env or {})}, time.monotonic()
    if cache:
        r, out, reads = stepcache.run(cache, root, s, argv, full, ws)
    else:
        r = jobs.run(argv, kind="step", cwd=root, env=full, merge=True)   # a step job: the scheduler bounds how many run at once
        out, reads = r.stdout, None                                         # not traced: what it read is not known
    return r, out, time.monotonic() - t, reads


def run_side_by_side(root, ws, steps, env, say, cache, deps, jobs, record=None):
    """Each step starts once every earlier step it depends on has finished; the first failure, in the workflow's order, stops new starts."""
    import concurrent.futures as cf
    full = {**os.environ, **(env or {})}
    feet = [stepcache.footprint(deps, s, full) for s in steps]
    need = [{i for i in range(k) if stepcache.depends(feet[i], feet[k])} for k in range(len(steps))]
    finished, failed, running, before = set(), {}, {}, {}
    with cf.ThreadPoolExecutor(jobs) as ex:
        while True:
            if not failed:
                for k, s in enumerate(steps):
                    if k not in finished and k not in running.values() and need[k] <= finished and len(running) < jobs:
                        running[ex.submit(one_step, root, ws, s, env, cache)] = k
                        before[k] = set(finished)
            if not running:
                break
            for f in cf.wait(running, return_when=cf.FIRST_COMPLETED).done:
                k = running.pop(f)
                r, out, t, reads = f.result()
                say(f"  {steps[k]}  ({'kept' if r is None else f'{t:.0f} s'})")
                if record is not None:
                    record.append(reads)
                finished.add(k)
                if r is not None and r.returncode:
                    failed[k] = out[-3000:]
    if failed:
        k = min(failed)
        return steps[k], failed[k]
    if cache and deps:   # traced just now: a step may read what its old record did not say, so check the order against the new records
        feet = [stepcache.footprint(deps, s, full) for s in steps]
        late = [k for k in range(len(steps)) if any(stepcache.depends(feet[i], feet[k]) and i not in before[k] for i in range(k))]
        if late:
            say(f"  {steps[min(late)]} started before a step it reads had finished: running again in order from there")
            if record is not None:
                record.append(None)   # run again untraced: what those runs read is not known
            return run_in_order(root, ws, steps[min(late):], env, say, None, None, record)
    return None, ""


def run_in_order(root, ws, steps, env=None, say=print, cache=None, done=None, record=None):
    for k, s in enumerate(steps):
        r, out, t, reads = one_step(root, ws, s, env, cache)
        if record is not None:
            record.append(reads)
        say(f"  {s}  ({'kept' if r is None else f'{t:.0f} s'})")
        if r is not None and r.returncode:
            return s, out[-3000:]
        if done and done(steps[k + 1:]):
            if steps[k + 1:]:
                say(f"  stopped early: the fault is caught, and no later step can change that ({len(steps) - k - 1} left out)")
            break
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


def run(db, it, name, changes=None, note="", steps=None, kind="try", must_fail=None, say=print, then=(), again=False, files=None):
    """Run the workflow on the working tree with `changes` {name: value}, and the commands `then` after it, and keep what it gave.
    Returns the trial's row."""
    if kind not in store.TRIAL_KINDS:
        raise ValueError(f"a trial is one of {', '.join(store.TRIAL_KINDS)}, not {kind!r}")
    todo = ([] if then and not steps else pick(workflow(it)["steps"], steps)) + list(then)
    if kind in ("fault", "range", "impact"):
        todo = without_figures(todo)
    if not todo:
        raise ValueError(f"{store.address(it)} has no workflow: write its steps to {store.workspace(it) / 'cases/workflow.json'} (see trials.py)")
    if not store.source_rows(db, it) and not store.frozen(db, it):
        store.snapshot(db, it)  # what the trial's changes are told against; without it, a trial could not say what it changed
    with scratch(it) as (root, ws):
        for k, v in (changes or {}).items():
            change(it, root, k, str(v))
        for k, text in (files(root) if files else {}).items():  # whole files, such as checks put back as they were locked
            (root / k).write_text(text)
        used = {f: store.put_object(root / f) for f in store.source_now(db, it) if (root / f).is_file()}
        env = {"DRONESHIP_TRIAL": "1", "DRONESHIP_STORE": str(root / "report/store"), "DRONESHIP_CACHE": str(store.ROOT / "cache")}
        record = []   # what each step read, for trial_read: whether a later edit makes this trial out of date
        failed, log = run_steps(root, ws, todo, env, say, store.ROOT / "cache/steps",
                                (lambda later: caught(it, ws, must_fail, later)) if kind == "fault" else None, deps=store.ROOT / "cache/steps",
                                record=record)
        traced = bool(record) and all(r is not None for r in record)
        read = {p: h for r in record if r for p, h in r.items()}
        if failed:  # say why, not only where: a stop is either the design breaking a step or a fault in the tools
            say(f"  stopped at {failed}:\n" + "\n".join("    " + x for x in log.strip().splitlines()[-12:]))
        made = [f for f in sorted((ws / "results").rglob("*")) if f.is_file() and f.suffix in KEEP
                and not store.SKIP_DIRS & set(f.relative_to(ws).parts)]
        for f in made:  # keep the text of the files each result names, to show later what changed
            for k, h in store.inputs_of(json.loads(f.read_text()) if f.suffix == ".json" else None).items():
                if Path(k).suffix in sources.KINDS and (root / k).is_file() and sha(root / k) == h:
                    store.put_object(root / k)
        rows = [(str(f.relative_to(ws)), store.put_object(f), f.read_text() if f.suffix == ".json" else None) for f in made]
    with db:
        i = db.execute("""INSERT INTO trial (iteration_id, kind, name, note, changes, steps, must_fail, failed_step, log, created, traced)
                          VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                       (it["id"], kind, name, note, json.dumps(changes or {}), json.dumps(todo), json.dumps(must_fail) if must_fail else None, failed, log, now(),
                        int(traced))).lastrowid
        db.executemany("INSERT INTO trial_file VALUES (?,?,?,?)", [(i, *r) for r in rows])
        db.executemany("INSERT INTO trial_source VALUES (?,?,?)", [(i, f, h) for f, h in used.items()])
        db.executemany("INSERT INTO trial_read VALUES (?,?,?)", [(i, f, h) for f, h in sorted(read.items())])
    return db.execute("SELECT * FROM trial WHERE id=?", (i,)).fetchone()


def faults(db, it, only=None, say=print, again=False, jobs=JOBS):
    """Run the workflow's faults. One that was caught is kept, unless `again`, until the fault or the check it tests changes: it shows what
    the check can see, which a change of the design seldom alters. Returns store.faults()."""
    store.refresh(db, it)  # store.faults() goes by the recorded workflow
    listed = [{**f, "must_fail": [store.own_id(db, it, i) for i in f.get("must_fail", [])]} for f in workflow(it)["faults"]]
    ids = {c["id"] for c in (store.criteria(db, it) or {"criteria": []})["criteria"]} | {r["id"] for r in store.uncovered(db, it)}
    for f in listed:
        if not f["must_fail"] or set(f["must_fail"]) - ids:
            raise ValueError(f"{f['name']}: must_fail is a list of criteria of {store.address(it)}: {', '.join(sorted(ids))}")
    steps, runs = workflow(it)["steps"], {t["name"]: t for t in store.trials(db, it, "fault")}
    good = {}
    for r in store.faults(db, it):
        good[r["name"]] = good.get(r["name"], True) and r["caught"] and not r["stopped"] and not r["stale"]
    todo = []
    for f in listed:
        t = runs.get(f["name"])
        same = t and (json.loads(t["changes"]), json.loads(t["must_fail"]), json.loads(t["steps"])) == (f.get("set") or {}, f["must_fail"], pick(steps, f.get("steps")))
        if not only or only in f["name"]:
            if same and good.get(f["name"]) and not again:
                say(f"{f['name']}: kept, neither the fault nor its check changed")
                continue
            todo.append((f["name"], lambda tell, f=f: own_db(lambda d: (tell(f"must fail {', '.join(f['must_fail'])}"), run(
                d, it, f["name"], f.get("set"), f.get("note", ""), f.get("steps"), "fault", f["must_fail"], tell, again=again)))))
    pool(jobs, todo, say)
    return store.faults(db, it)


def impact(db, it, say=print, again=False):
    """Run the workflow with the checks as they were when the criteria were locked, on the design as it is now. Every criterion
    whose value then differs from its present result is one that the changes to the checks reached. Returns store.impact()."""
    changes = store.check_changes(db, it)
    if not changes:
        raise ValueError(f"the checks of {store.address(it)} have not changed since its criteria were locked")
    say("put back as locked: " + "; ".join(f"{k} ({', '.join(v)})" for k, v in changes.items()))
    run(db, it, "checks as locked", note=json.dumps({"changes": changes, "sha": {k: store.sha(store.REPO / k) for k in changes}}), kind="impact", say=say, again=again,
        files=lambda root: store.locked_checks(db, it, root))
    return store.impact(db, it)


def own_db(f):
    """f(a connection of its own): a thread's statements must not join another's transaction."""
    db = store.connect()
    try:
        return f(db)
    finally:
        db.close()


def ranges(db, it, only=None, again=False, say=print, full=False, jobs=JOBS):
    """Run the estimates of estimates.json at the ends of their ranges, by the shortcuts described in estimates.py or, with `full`, the workflow
    at both ends of each. Then, for a criterion that only several of them together could overturn, or that calculated ones could, run the workflow
    with all of those at their worse ends. A run that still holds is kept, unless `again`. Returns estimates.effects()."""
    store.refresh(db, it)
    steps, runs, done = workflow(it)["steps"], {t["name"]: t for t in store.trials(db, it, "range")}, set()
    now = estimates.measured(db, it)
    files = list(dict.fromkeys(r["value"].split(":", 1)[0] for r in now.values()))
    only = [only] if isinstance(only, str) else only
    every = [e for e in estimates.listed(db, it) if not only or any(o in e["id"] for o in only)]
    command = next((e["command"] for e in every if e["command"]), None)

    def holds(name, changes, need=()):
        t = runs.get(name)
        sums = t is not None and estimates.calculated(t, command)
        return t is not None and not (full and sums) and not (again and name not in done) and not estimates.old(db, it, t, changes, [] if sums else files) and (sums or not estimates.short(t, need))

    queue = []

    def at(name, changes, todo, then=()):
        if todo or then:
            queue.append((name, lambda tell: (tell(", ".join(f"{k} = {v}" for k, v in changes.items())), own_db(lambda d: run(
                d, it, name, changes, steps=[s + "$" for s in todo], kind="range", say=tell, then=then, again=again)))[1]))
            done.add(name)

    def settle():
        """Run what is queued, several at a time: what is decided next depends on it."""
        names = [n for n, _ in queue]
        runs.update(zip(names, pool(jobs, queue, say)))
        queue.clear()

    def one(e, end):
        name, changes = f"{e['id']} {end}", e["ends"][end]
        if not holds(name, changes, estimates.steps_of(e, steps)):
            if e["command"] and not full:
                absent = []
                todo = pick(steps, e["calc"], absent)
                if absent:
                    say(f"{name}: this workflow has no step for {', '.join(absent)}; that part of the estimate is left out")
                at(name, changes, todo, [e["command"]])
            elif (todo := estimates.steps_of(e, steps)):
                at(name, changes, todo)
            else:
                say(f"{name}: this workflow has none of its steps ({', '.join(e['steps'])}), so it is not run here")

    if not full:
        sums = [(f"{e['id']} {end}", c) for e in every if e["command"] for end, c in e["ends"].items()]
        if any(not holds(n, c) or estimates.calculated(runs[n], command) for n, c in sums):
            if again or estimates.miscalculated(db, it, runs.get(estimates.PRESENT), now):
                at(estimates.PRESENT, {}, [], [command])
                settle()
            if (wrong := estimates.miscalculated(db, it, runs[estimates.PRESENT], now)):
                raise ValueError(f"{'; '.join(wrong)}. Mend the command, or run `tool ranges` with --full: {command}")
        for name, g in estimates.effects(db, it)["groups"].items():
            members = [e for e in every if e["id"] in g["members"]]
            if len(members) == len(g["members"]) and (g["todo"] or again):  # with --only, its members alone
                need = {s for e in members for s in estimates.steps_of(e, steps)}
                at(f"group {name}", g["changes"], [s for s in steps if s in need])
    settle()
    for _ in range(1 if full else 2):  # the second time for the other end, where the first one says that it matters
        rows = {r["id"]: r for r in estimates.effects(db, it)["estimates"]}
        for e in every:
            r = rows[e["id"]]
            for end in e["ends"]:
                if full or (not r["with"] and end in r["ran"] + r["missing"]):
                    one(e, end)
        settle()
    if not only:
        for c in estimates.effects(db, it)["criteria"]:
            if c["passes"] and c["sum_fails"] and (not c["alone"] or c["calculated"]) and not holds(f"together {c['id']}", c["changes"]):
                need = {s for e in every if e["id"] in dict(c["by"]) for s in estimates.steps_of(e, steps)}
                at(f"together {c['id']}", c["changes"], [s for s in steps if s in need])
        settle()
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
