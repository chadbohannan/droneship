"""Document store for design iterations: SQLite records plus a content-addressed file store.

  project -> part -> iteration (parent_id makes a tree, for branched rework)
  iteration -> criteria (locked once), files (every result, JSON parsed into `doc`), blocks, reviews,
               source (the CAD files the results were made from)

Iterations are addressed as PROJECT/PART/NUMBER, e.g. quad/ducted-motor-mount/4.
"""
import json
import os
import shutil
import sqlite3
import sys
from pathlib import Path

import sources
from common import HERE, REF, REPO, format_value, lookup, now, rel, sha
from compose import judge, margin, margin_pct, relaxed, verdict

ROOT = Path(os.environ.get("DRONESHIP_STORE", HERE / "store"))
DB = ROOT / "droneship.db"
OBJECTS = ROOT / "objects"
SKIP_DIRS = {"work", "__pycache__"}  # solver scratch: regenerable


def built(r):
    """True for a report build output (report.html, *-report.pdf): rendered from the store, not part of it."""
    return r.name == "report.html" or r.name.endswith("-report.pdf")

SCHEMA = """
CREATE TABLE IF NOT EXISTS project (
  id TEXT PRIMARY KEY,
  title TEXT
);
CREATE TABLE IF NOT EXISTS part (
  project_id TEXT NOT NULL REFERENCES project(id),
  id TEXT NOT NULL,
  title TEXT,
  PRIMARY KEY (project_id, id)
);
CREATE TABLE IF NOT EXISTS iteration (
  id INTEGER PRIMARY KEY,
  project_id TEXT NOT NULL,
  part_id TEXT NOT NULL,
  number INTEGER NOT NULL,
  parent_id INTEGER REFERENCES iteration(id),
  source_path TEXT,
  source_format TEXT CHECK (source_format IN ('scad', 'solidcraft')),
  meta TEXT NOT NULL DEFAULT '{}',          -- title, subject, prepared_by, summary, previous
  legacy_id TEXT UNIQUE,                    -- e.g. quad-0004, for imported folders
  created TEXT NOT NULL,
  UNIQUE (project_id, part_id, number),
  FOREIGN KEY (project_id, part_id) REFERENCES part(project_id, id)
);
CREATE TRIGGER IF NOT EXISTS parent_same_part BEFORE INSERT ON iteration
WHEN NEW.parent_id IS NOT NULL AND NOT EXISTS (
  SELECT 1 FROM iteration p WHERE p.id = NEW.parent_id
   AND p.project_id = NEW.project_id AND p.part_id = NEW.part_id)
BEGIN SELECT RAISE(ABORT, 'parent iteration must belong to the same part'); END;

CREATE TABLE IF NOT EXISTS criteria (
  iteration_id INTEGER PRIMARY KEY REFERENCES iteration(id),
  doc TEXT NOT NULL,                        -- exact criteria JSON text; sha256 is over these bytes
  sha256 TEXT,
  locked_at TEXT
);
CREATE TRIGGER IF NOT EXISTS criteria_locked BEFORE UPDATE ON criteria
WHEN OLD.locked_at IS NOT NULL
BEGIN SELECT RAISE(ABORT, 'criteria are locked; a changed hypothesis is a new iteration'); END;
CREATE TRIGGER IF NOT EXISTS criteria_locked_delete BEFORE DELETE ON criteria
WHEN OLD.locked_at IS NOT NULL
BEGIN SELECT RAISE(ABORT, 'criteria are locked; a changed hypothesis is a new iteration'); END;

CREATE TABLE IF NOT EXISTS dependency (    -- this iteration uses that one (a part in an assembly, an allocation)
  iteration_id INTEGER NOT NULL REFERENCES iteration(id),
  on_id INTEGER NOT NULL REFERENCES iteration(id),
  role TEXT,                                -- what it is used for, e.g. "left tilt joint"
  created TEXT NOT NULL,
  PRIMARY KEY (iteration_id, on_id),
  CHECK (iteration_id != on_id)
);
DROP TRIGGER IF EXISTS dependency_locked;  -- a locked iteration may gain dependencies (a later reference), never lose them
CREATE TRIGGER IF NOT EXISTS dependency_locked_delete BEFORE DELETE ON dependency
WHEN (SELECT locked_at FROM criteria WHERE iteration_id = OLD.iteration_id) IS NOT NULL
BEGIN SELECT RAISE(ABORT, 'criteria are locked; a dependency cannot be removed'); END;

CREATE TABLE IF NOT EXISTS file (
  iteration_id INTEGER NOT NULL REFERENCES iteration(id),
  path TEXT NOT NULL,                       -- relative to the iteration, e.g. results/fem/metrics.json
  sha256 TEXT NOT NULL,                     -- object in store/objects
  size INTEGER NOT NULL,
  doc TEXT,                                 -- parsed JSON for .json files, for queries and references
  created TEXT NOT NULL,
  PRIMARY KEY (iteration_id, path)
);
CREATE TABLE IF NOT EXISTS attempt (       -- every version of every file, kept when a later run replaces it in `file`
  id INTEGER PRIMARY KEY,
  iteration_id INTEGER NOT NULL REFERENCES iteration(id),
  path TEXT NOT NULL,
  sha256 TEXT NOT NULL,
  created TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS attempt_path ON attempt (iteration_id, path);
CREATE TRIGGER IF NOT EXISTS file_attempt AFTER INSERT ON file
BEGIN INSERT INTO attempt (iteration_id, path, sha256, created)
      VALUES (NEW.iteration_id, NEW.path, NEW.sha256, NEW.created); END;
CREATE TABLE IF NOT EXISTS locked_source ( -- the CAD and check files as they were when the criteria were locked
  iteration_id INTEGER NOT NULL REFERENCES iteration(id),
  path TEXT NOT NULL,
  sha256 TEXT NOT NULL,
  PRIMARY KEY (iteration_id, path)
);
CREATE TABLE IF NOT EXISTS dropped (       -- why a criterion of the parent iteration is no longer checked
  iteration_id INTEGER NOT NULL REFERENCES iteration(id),
  criterion TEXT NOT NULL,                  -- its id in the parent
  reason TEXT NOT NULL,
  created TEXT NOT NULL,
  PRIMARY KEY (iteration_id, criterion)
);
CREATE TABLE IF NOT EXISTS trial (         -- a run of the iteration's plan on a changed design, in a scratch copy (trials.py)
  id INTEGER PRIMARY KEY,
  iteration_id INTEGER NOT NULL REFERENCES iteration(id),
  kind TEXT NOT NULL CHECK (kind IN ('try', 'fault', 'range')),
  name TEXT NOT NULL,
  note TEXT NOT NULL DEFAULT '',
  changes TEXT NOT NULL,                    -- JSON {named value: its source text}
  steps TEXT NOT NULL,                      -- JSON list of the commands run
  must_fail TEXT,                           -- for a fault, JSON list of the criteria that have to fail
  failed_step TEXT,                         -- the command that stopped the trial, with the end of its output in log
  log TEXT NOT NULL DEFAULT '',
  created TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS trial_file (
  trial_id INTEGER NOT NULL REFERENCES trial(id),
  path TEXT NOT NULL,
  sha256 TEXT NOT NULL,
  doc TEXT,
  PRIMARY KEY (trial_id, path)
);
CREATE TABLE IF NOT EXISTS trial_source (
  trial_id INTEGER NOT NULL REFERENCES trial(id),
  path TEXT NOT NULL,
  sha256 TEXT NOT NULL,
  PRIMARY KEY (trial_id, path)
);
CREATE TABLE IF NOT EXISTS source (        -- snapshot of the CAD files, taken whenever results are recorded
  iteration_id INTEGER NOT NULL REFERENCES iteration(id),
  path TEXT NOT NULL,                       -- relative to the repository
  sha256 TEXT NOT NULL,                     -- object in store/objects
  tracked INTEGER NOT NULL DEFAULT 0,       -- named with `iter snapshot --track`; child iterations keep it
  created TEXT NOT NULL,
  PRIMARY KEY (iteration_id, path)
);
CREATE TABLE IF NOT EXISTS block (
  id INTEGER PRIMARY KEY,
  iteration_id INTEGER NOT NULL REFERENCES iteration(id),
  key TEXT NOT NULL,                        -- stable anchor, e.g. b7
  version INTEGER NOT NULL,
  position REAL NOT NULL,
  type TEXT NOT NULL,
  body TEXT NOT NULL,                       -- JSON of the block's keys
  created TEXT NOT NULL,
  UNIQUE (iteration_id, key, version)
);
CREATE TABLE IF NOT EXISTS review (
  id INTEGER PRIMARY KEY,
  iteration_id INTEGER NOT NULL REFERENCES iteration(id),
  reviewer TEXT,
  reviewer_kind TEXT NOT NULL DEFAULT 'human' CHECK (reviewer_kind IN ('human', 'agent')),
  decision TEXT CHECK (decision IN ('accept', 'revise', 'reject', 'more-data')),
  doc TEXT NOT NULL,                        -- criteria_comment, changes, date, ...
  created TEXT NOT NULL
);
"""


def connect():
    ROOT.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DB)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    db.executescript(SCHEMA)
    made = db.execute("SELECT sql FROM sqlite_master WHERE name='trial'").fetchone()["sql"]
    if "'range'" not in made:  # a store from before ranges: SQLite changes a CHECK only by copying the table
        db.execute("PRAGMA foreign_keys = OFF")
        with db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("CREATE TABLE trial_new " + made[made.index("("):].replace("('try', 'fault')", "('try', 'fault', 'range')"))
            db.execute("INSERT INTO trial_new SELECT * FROM trial")
            db.execute("DROP TABLE trial")
            db.execute("ALTER TABLE trial_new RENAME TO trial")
        db.execute("PRAGMA foreign_keys = ON")
    if db.execute("SELECT 1 FROM file WHERE NOT EXISTS (SELECT 1 FROM attempt) LIMIT 1").fetchone():
        with db:  # a store from before attempts were kept: start from what it has
            db.execute("INSERT INTO attempt (iteration_id, path, sha256, created) SELECT iteration_id, path, sha256, created FROM file")
    return db


def put_object(path):
    h = sha(path)
    dst = OBJECTS / h[:2] / h[2:]
    if not dst.exists():
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, dst)
    return h


def object_path(h):
    return OBJECTS / h[:2] / h[2:]


# ---------------------------------------------------------------- addressing

def find(db, ref):
    """Iteration row for PROJECT/PART/NUMBER or a legacy id such as quad-0004."""
    parts = ref.split("/")
    if len(parts) == 3:
        row = db.execute("SELECT * FROM iteration WHERE project_id=? AND part_id=? AND number=?",
                         (parts[0], parts[1], int(parts[2]))).fetchone()
    else:
        row = db.execute("SELECT * FROM iteration WHERE legacy_id=?", (ref,)).fetchone()
    if row is None:
        raise KeyError(f"no iteration {ref}")
    return row


def address(it):
    return f"{it['project_id']}/{it['part_id']}/{it['number']}"


def url(it, key=None):
    base = os.environ.get("DRONESHIP_URL", "http://localhost:8765")
    return f"{base}/{address(it)}" + (f"#{key}" if key else "")


def value(db, it, ref):
    """Value of a `file:dotted.path` reference relative to iteration `it`, and the file's doc.
    `../N/...` reaches iteration N of the same part; `../<legacy id>/...` an imported folder."""
    file, path = ref.split(":", 1)
    doc = file_doc(db, it, file)
    if doc is None:
        raise FileNotFoundError(f"{address(it)}: {file}")
    return lookup(doc, path), doc


def file_row(db, it, file):
    """File row of `file` relative to iteration `it`, or None. Another iteration's files are reached
    through a dependency: `@PROJECT/PART/N/...`, or `../N/...` for the same part; a trial's as `try/NAME/...`."""
    if file.startswith("try/"):
        t, path = trial_of(db, it, file)
        return t and db.execute("SELECT * FROM trial_file WHERE trial_id=? AND path=?", (t["id"], path)).fetchone()
    tgt, file = target(db, it, file)
    if tgt["id"] != it["id"] and not db.execute("SELECT 1 FROM dependency WHERE iteration_id=? AND on_id=?",
                                                (it["id"], tgt["id"])).fetchone():
        raise KeyError(f"{address(tgt)} is not a dependency of {address(it)}")
    return db.execute("SELECT * FROM file WHERE iteration_id=? AND path=?", (tgt["id"], file)).fetchone()


def target(db, it, file):
    """(iteration, path) that a file reference relative to `it` points at."""
    if file.startswith("@"):
        p, q, n, file = file[1:].split("/", 3)
        return find(db, f"{p}/{q}/{n}"), file
    if file.startswith("../"):
        other, file = file[3:].split("/", 1)
        return find(db, f"{it['project_id']}/{it['part_id']}/{other}" if other.isdigit() else other), file
    return it, file


def record_refs(db, it, files):
    """Record each iteration that the file references in `files` reach as a dependency of `it`."""
    for f in files:
        tgt = target(db, it, f)[0]
        if tgt["id"] != it["id"]:
            add_dependency(db, it, tgt)


def record_all_refs(db, it):
    """record_refs over an iteration's meta, blocks and criteria."""
    c = db.execute("SELECT doc FROM criteria WHERE iteration_id=?", (it["id"],)).fetchone()
    texts = [it["meta"]] + [b["body"] for b in blocks(db, it)]
    record_refs(db, it, [m.group(1) for t in texts for m in REF.finditer(t)]
                + [cr["value"].split(":", 1)[0] for cr in (json.loads(c["doc"])["criteria"] if c else [])])


def file_doc(db, it, file):
    """Parsed JSON of `file` relative to iteration `it`, or None."""
    row = file_row(db, it, file)
    return json.loads(row["doc"]) if row and row["doc"] is not None else None


def created_of(doc, path):
    """The deepest 'created' on the way down to `path`, as compose.created_of."""
    found, cur = doc.get("created"), doc
    for k in path.split("."):
        cur = cur[int(k)] if isinstance(cur, list) else cur[k]
        if isinstance(cur, dict) and "created" in cur:
            found = cur["created"]
    return found


def evaluate(db, it):
    """Each criterion with its value and result. Until a person reviews the iteration, a result that no longer
    matches the files it was made from counts as "out of date", not as a pass or a fail."""
    return _evaluate(db, it, (criteria(db, it) or {"criteria": []})["criteria"])


def _evaluate(db, it, listed):
    rows, decided, old, live = [], decision(db, it) is not None, {}, not frozen(db, it)
    c = db.execute("SELECT locked_at FROM criteria WHERE iteration_id=?", (it["id"],)).fetchone()
    locked = c["locked_at"] if c and live else None
    for cr in listed:
        try:
            v, doc = value(db, it, cr["value"])
        except (FileNotFoundError, KeyError, IndexError):
            rows.append(dict(cr, measured=None, result="not run"))
            continue
        file, path = cr["value"].split(":", 1)
        if file not in old:
            old[file] = [] if file.startswith(("@", "../")) else outdated(db, it, file)
        made, why = created_of(doc, path), old[file]
        if locked and made and made < locked and not file.startswith(("@", "../")):
            why = [*why, "it was made before the criteria were locked"]
        rows.append(dict(cr, measured=v, created=made, outdated=why,
                         result="out of date" if why and not decided else "pass" if judge(cr, v) else "fail"))
    return rows


UNNAMED = "it does not name the files it was made from"


# ---------------------------------------------------------------- the project's requirements

REQUIREMENTS = "requirements.json"


def requirements_doc(project):
    """CAD/PROJECT/requirements.json: {"check": [commands that measure them], "requirements": [criteria], "faults": as in a
    plan (trials.py)}, or {}."""
    f = REPO / "CAD" / project / REQUIREMENTS
    return json.loads(f.read_text()) if f.is_file() else {}


def own_id(db, it, req_id):
    """The id of the criterion that covers the requirement `req_id` in this iteration; else the requirement's own."""
    req = next((r for r in requirements(db, it) if r["id"] == req_id), None)
    return next((c["id"] for c in (criteria(db, it) or {"criteria": []})["criteria"] if req and covers(c, req)), req_id)


def requirements(db, it):
    """What every iteration of the project is held to: the file as it is now or, for history, as it was then."""
    if not frozen(db, it):
        return requirements_doc(it["project_id"]).get("requirements", [])
    text = source_text(db, it).get(f"CAD/{it['project_id']}/{REQUIREMENTS}")
    return json.loads(text).get("requirements", []) if text else []


def covers(c, req):
    """True when criterion `c` tests what requirement `req` does, at least as strictly."""
    return (c["value"], c["op"]) == (req["value"], req["op"]) and not relaxed(c, req)


def measured_row(db, it, c):
    """The criterion or requirement `c` with its measured value and result, as evaluate() gives it."""
    return _evaluate(db, it, [c])[0]


def uncovered(db, it):
    """The project's requirements that no criterion tests, each with its present value, result and the reason if one is given."""
    have = (criteria(db, it) or {"criteria": []})["criteria"]
    why = {r["criterion"]: r["reason"] for r in db.execute("SELECT * FROM dropped WHERE iteration_id=?", (it["id"],))}
    return [{**measured_row(db, it, r), "reason": why.get(r["id"])} for r in requirements(db, it) if not any(covers(c, r) for c in have)]


def with_requirements(reqs, listed):
    """Criteria `listed` with each requirement that they lack added, and any looser limit set to the requirement's."""
    out = [dict(c) for c in listed]
    for r in reqs:
        same = next((c for c in out if (c["value"], c["op"]) == (r["value"], r["op"])), None)
        if same is None:
            used = {c["id"] for c in out}
            out.append({**r, "id": next(f"C{i}" for i in range(1, 1000) if f"C{i}" not in used)})
        elif relaxed(same, r):
            same.update(limit=r["limit"], limit_text=r["limit_text"])
    return out


def starting_point(db, it):
    """The project's requirements as the design met them before the criteria were locked: rows with measured and result."""
    c = db.execute("SELECT locked_at FROM criteria WHERE iteration_id=?", (it["id"],)).fetchone()
    out = []
    for r in requirements(db, it) if c and c["locked_at"] else ():
        file, path = r["value"].split(":", 1)
        docs = [json.loads(t) for a in db.execute("SELECT sha256 FROM attempt WHERE iteration_id=? AND path=? ORDER BY id DESC",
                                                  (it["id"], file)) if (t := object_text(a["sha256"]))]
        for doc in docs:
            try:
                v, made = lookup(doc, path), created_of(doc, path)
            except (KeyError, IndexError, TypeError):
                continue
            if made and made < c["locked_at"]:
                out.append({**r, "measured": v, "shown": format_value(v, r.get("fmt")), "result": "pass" if judge(r, v) else "fail"})
                break
    return out


# ---------------------------------------------------------------- what an iteration builds on

def builds_on(db, it):
    """The parent and the iterations of the same project that this one uses."""
    up = parent(db, it)
    return ([up] if up else []) + [r for r in (find(db, d["iteration"]) for d in dependencies(db, it))
                                   if r["project_id"] == it["project_id"] and not (up and r["id"] == up["id"])]


def rule_changes(db, it, base):
    """How the checks differ from the ones `base` was judged by: [{"file", "name", "old", "new"}], the text of values and
    None for functions. Only files that made base's results count."""
    a, b = source_text(db, base), source_text(db, it)
    if not b:
        b = {f: (REPO / f).read_text(errors="replace") for f in source_now(db, it)}
    out = []
    for k in sorted(set(repo_inputs(db, base)) & set(a) & set(b)):
        if k.endswith(".py") and a[k] != b[k]:
            said = sources.declared(b[k]) if sources.declared(b[k]) is not None else sources.declared(a[k])
            old, new, values = sources.rules(k, a[k], said), sources.rules(k, b[k], said), {**sources.parameters(k, a[k]), **sources.parameters(k, b[k])}
            out += [{"file": k, "name": n, "old": old.get(n) if n in values else None, "new": new.get(n) if n in values else None}
                    for n in sources.changed_names(old, new)]
    return out


def inherited_estimates(db, it):
    """Open estimates of the parts this iteration uses, and of the parts they use, that it does not list itself."""
    here, out, seen, todo = {a["quantity"].casefold() for a in assumptions(db, it)}, [], {it["id"]}, \
        [find(db, d["iteration"]) for d in dependencies(db, it)]
    while todo:
        on = todo.pop(0)
        if on["id"] in seen:
            continue
        seen.add(on["id"])
        todo += [find(db, d["iteration"]) for d in dependencies(db, on)]
        for a in assumptions(db, on):
            if a["status"] not in CLOSED and a["quantity"].casefold() not in here:
                here.add(a["quantity"].casefold())
                out.append({"from": address(on), **{k: shown_text(db, on, a[k]) for k in ("quantity", "value", "source")}})
    return out


def allowances(db, it):
    """What the checks let pass, as their results declare it: [{"what", "limit", "found", "why"}]."""
    files = dict.fromkeys(c["value"].split(":", 1)[0] for c in (criteria(db, it) or {"criteria": []})["criteria"] + requirements(db, it))
    return [a for f in files if not f.startswith(("@", "../")) and isinstance(d := file_doc(db, it, f), dict) for a in d.get("allowances", [])]


# ---------------------------------------------------------------- trials

def trials(db, it, kind="try"):
    """The newest trial of each name, in the order the names first appeared."""
    rows = db.execute("SELECT * FROM trial WHERE iteration_id=? AND kind=? ORDER BY id", (it["id"], kind)).fetchall()
    return list({r["name"]: r for r in rows}.values())


def trial_of(db, it, file):
    """(trial, path) of `try/NAME/path`; the newest trial of that name, or None."""
    _, name, path = file.split("/", 2)
    return next((t for k in ("try", "fault") for t in trials(db, it, k) if t["name"] == name), None), path


def trial_changes(db, it, trial, own=True):
    """The design values and functions in which a trial differs from the design as it stands: [(name, theirs, ours)].
    Without its `own`, the values that it set itself are put back first, which leaves what the design has changed since."""
    ours, out = source_text(db, it), []
    theirs = {r["path"]: object_text(r["sha256"]) for r in db.execute("SELECT * FROM trial_source WHERE trial_id=? ORDER BY path", (trial["id"],))}
    for k in sorted(set(ours) & set(theirs)):
        for name in () if own or theirs[k] == ours[k] or not k.endswith(".py") else json.loads(trial["changes"]):
            name = name.split(":", 1)[-1]
            if (value := sources.value(ours[k], name)) is not None and sources.value(theirs[k], name) is not None:
                theirs[k] = sources.assign(theirs[k], name, value)
        if k.endswith((".py", ".scad")) and theirs[k] != ours[k]:
            a, b, pa, pb = sources.rules(k, theirs[k]) if k.endswith(".py") else sources.parameters(k, theirs[k]), \
                sources.rules(k, ours[k]) if k.endswith(".py") else sources.parameters(k, ours[k]), sources.parameters(k, theirs[k]), sources.parameters(k, ours[k])
            checks = sources.declared(ours[k])
            out += [(n, pa.get(n), pb.get(n)) if n in pa or n in pb else (f"{n}()", None, None) for n in sources.changed_names(a, b)
                    if checks is None or n.split(".")[0] not in checks | {"CHECK_RULES"}]
    return out


def trial_rows(db, it, trial):
    """The criteria, and requirements beyond them, as the trial measured them."""
    docs = {r["path"]: json.loads(r["doc"]) for r in db.execute("SELECT * FROM trial_file WHERE trial_id=? AND doc IS NOT NULL", (trial["id"],))}
    out = []
    for c in (criteria(db, it) or {"criteria": []})["criteria"] + [u for u in uncovered(db, it)]:
        file, path = c["value"].split(":", 1)
        try:
            v = lookup(docs[file], path)
            out.append({**c, "measured": v, "shown": format_value(v, c.get("fmt")), "result": "pass" if judge(c, v) else "fail"})
        except (KeyError, IndexError, TypeError):
            out.append({**c, "measured": None, "shown": None, "result": "not run"})
    return out


def _without(trial, text, old, new):
    """A Python file as the trial ran it, with the values the trial itself set put back to the present ones."""
    for name in json.loads(trial["changes"]) if text else ():
        name = name.split(":", 1)[-1]
        for k in old:
            here = object_text(new.get(k)) if k.endswith(".py") else None
            if here and (value := sources.value(here, name)) is not None and sources.value(text, name) is not None:
                text = sources.assign(text, name, value)
    return text


def check_moved(db, it, trial, file):
    """The parts of the check in which the trial's result `file` and the present one differ, its own changes aside."""
    doc = db.execute("SELECT doc FROM trial_file WHERE trial_id=? AND path=?", (trial["id"], file)).fetchone()
    now_doc = file_doc(db, it, file)
    if not doc or not now_doc:
        return []
    src = {x["path"]: x["sha256"] for x in source_rows(db, it)}
    old, new = ({local_name(it, k): h for k, h in inputs_of(d).items()} for d in (json.loads(doc["doc"]), now_doc))
    return _checks_changed(old, new, src, first=False, text_of=lambda h: _without(trial, object_text(h), old, new)) or []


def removed_faults(db, it):
    """Faults that were run and are no longer in the plan: their names."""
    doc = file_doc(db, it, "cases/plan.json")
    listed = {f["name"] for f in doc.get("faults", []) + requirements_doc(it["project_id"]).get("faults", [])} if doc else None
    return [] if listed is None else [t["name"] for t in trials(db, it, "fault") if t["name"] not in listed]


def faults(db, it, removed=False):
    """Each deliberate fault of the plan (or, with `removed`, each that was taken out of it) with what each criterion it should fail gave: [{"name", "criterion", "shown", "caught", "stopped", "stale", "now"}].
    `stale` names the parts of the check in which the fault's run and the present result differ, `design` what else of the design does."""
    out, rows = [], {r["id"]: r for r in evaluate(db, it) + uncovered(db, it)}
    gone, moved = set(removed_faults(db, it)), {}
    for t, r in ((t, r) for t in trials(db, it, "fault") if (t["name"] in gone) == removed for r in trial_rows(db, it, t) if r["id"] in json.loads(t["must_fail"])):
        stale = check_moved(db, it, t, r["value"].split(":", 1)[0])
        if t["id"] not in moved:
            moved[t["id"]] = [n for n, _, _ in trial_changes(db, it, t, own=False)]
        out.append({"design": moved[t["id"]], "name": t["name"], "criterion": r["id"], "text": r["text"], "shown": r["shown"], "unit": r.get("unit", ""), "limit": r["limit_text"],
                    "caught": r["result"] == "fail", "stopped": t["failed_step"], "stale": stale,
                    "now": format_value(rows[r["id"]]["measured"], r.get("fmt")) if rows[r["id"]]["measured"] is not None else None})
    return out


def never_failed(db, it):
    """Criteria that no run and no deliberate fault has made fail, so nothing shows that their check can."""
    seen = {f["criterion"] for f in faults(db, it) if f["caught"] and not f["stale"]} | \
           {h["id"] for h in history(db, it) if any(r["result"] == "fail" for r in h["runs"])}
    return [r["id"] for r in evaluate(db, it) if r["measured"] is not None and r["id"] not in seen]


def figure_problems(db, it):
    """Figures of the report that show another design than the present one, or that nothing can be said about."""
    out = []
    for b in blocks(db, it):
        body = json.loads(b["body"])
        if b["type"] != "figure" or body.get("source"):
            continue
        why = outdated(db, it, body["path"] + ".json")
        if why == [UNNAMED]:
            out.append(f"{b['key']}: figure {body['path']} cannot be traced to a design; draw it with `tool render`, `tool fem figure` or "
                       'cadcheck.figure(), or say where a photo or drawing comes from in the block\'s "source"')
        elif why:
            out.append(f"{b['key']}: figure {body['path']} is out of date: {'; '.join(why)}. Draw it again")
    return out


def local_name(it, name):
    """An input's name: relative to the iteration's workspace when it is in there, else as recorded."""
    return name.removeprefix(rel(workspace(it)) + "/")


def object_text(h):
    """Text of a stored file, or None when it was not kept."""
    p = object_path(h) if h else None
    return p.read_text(errors="replace") if p and p.exists() else None


def inputs_of(doc):
    d = doc.get("inputs") if isinstance(doc, dict) else None
    return {k: h for k, h in d.items() if isinstance(h, str)} if isinstance(d, dict) else {}


def outdated(db, it, file):
    """Why result `file` no longer matches what it was made from, as a list of phrases. Its inputs, and the
    inputs of any result among them, are compared with the files as they are now or, once the iteration is
    history, with its source snapshot. Changes that cannot matter, such as comments, are ignored."""
    live, src = not frozen(db, it), {r["path"]: r["sha256"] for r in source_rows(db, it)}
    out, seen, named = [], set(), False
    todo = [file, str(Path(file).parent / "result.json")]  # metrics.json is made from the result beside it
    while todo:
        f = todo.pop(0)
        if f in seen:
            continue
        seen.add(f)
        for k, h in inputs_of(file_doc(db, it, f)).items():
            k = local_name(it, k)
            row = db.execute("SELECT sha256 FROM file WHERE iteration_id=? AND path=?", (it["id"], k)).fetchone()
            path = REPO / k
            if row:
                cur, text = row["sha256"], lambda row=row: object_text(row["sha256"])
            elif live and path.is_file():
                cur, text = sha(path), lambda path=path: path.read_text(errors="replace")
            elif not live and k in src:
                cur, text = src[k], lambda k=k: object_text(src[k])
            else:
                if live and ("/" in k or Path(k).suffix):  # other names are hashes of data, not files
                    named = True
                    out.append(f"{k} is gone")
                continue
            named = True
            if cur != h:
                was, new = object_text(h), text()
                if was is None or new is None or sources.meaning(k, was) != sources.meaning(k, new):
                    out.append(f"{k} changed" + (_names(sources.changed_names(sources.rules(k, was), sources.rules(k, new)))
                                                 if was and new and k.endswith(".py") else ""))
            if row and k.endswith(".json"):
                todo.append(k)
    if live and not named:
        out.append(UNNAMED)
    return list(dict.fromkeys(out))


def _names(names, most=4):
    return f" ({', '.join(names[:most])}{f' and {len(names) - most} more' if len(names) > most else ''})" if names else ""


def history(db, it):
    """Every run of each criterion since the criteria were locked, oldest first: [{"id", "text", "runs": [{"value",
    "shown", "result", "created", "checks"}]}]. `checks` names the parts of the checks that differ from the run
    before (from the files at locking, for the first run); None when a run did not record them."""
    c = db.execute("SELECT * FROM criteria WHERE iteration_id=?", (it["id"],)).fetchone()
    if c is None or not c["locked_at"]:
        return []
    base = {r["path"]: r["sha256"] for r in db.execute("SELECT * FROM locked_source WHERE iteration_id=?", (it["id"],))}
    src = {r["path"]: r["sha256"] for r in source_rows(db, it)}
    docs, out = {}, []
    for cr in json.loads(c["doc"])["criteria"]:
        file, path = cr["value"].split(":", 1)
        if file.startswith(("@", "../")):
            continue
        if file not in docs:
            docs[file] = [json.loads(t) for r in db.execute("SELECT sha256 FROM attempt WHERE iteration_id=? AND path=? ORDER BY id",
                                                            (it["id"], file)).fetchall() if (t := object_text(r["sha256"]))]
        runs, prev, when = [], base, None
        for doc in docs[file]:
            try:
                v, made = lookup(doc, path), created_of(doc, path)
            except (KeyError, IndexError, TypeError):
                continue
            if not made or made < c["locked_at"] or (made, v) == when:
                continue
            when, cur = (made, v), {local_name(it, k): h for k, h in inputs_of(doc).items()}
            runs.append({"value": v, "shown": format_value(v, cr.get("fmt")), "result": "pass" if judge(cr, v) else "fail",
                         "created": made, "checks": _checks_changed(prev, cur, src, first=not runs)})
            prev = cur
        out.append({"id": cr["id"], "text": cr["text"], "runs": runs})
    return out


def _checks_changed(old, new, src, first, text_of=object_text):
    py = [k for k in new if k.endswith(".py")]
    if not py or not (first or any(k in old for k in py)):
        return [] if first else None
    out = []
    for k in py:
        if k not in old:
            if not first:
                out.append(f"{k}: not recorded by the run before")
        elif old[k] != new[k]:
            a, b = text_of(old[k]), object_text(new[k])
            if a is None or b is None:
                out.append(f"{k}: changed; its old version was not kept")
            else:  # a file from before it declared its check's names is read by the later declaration
                said = sources.declared(b), sources.declared(a), sources.declared(object_text(src.get(k)) or "")
                only = next((x for x in said if x is not None), None)
                names = sources.changed_names(sources.rules(k, a, only), sources.rules(k, b, only))
                if said[1] is not None and said[0] != said[1]:
                    names.append("CHECK_RULES")
                if names:
                    out.append(k + _names(names))
    return out


def moved_by_check(h):
    """(run before or None, run) where the check changed and the result with it, or before the first run."""
    return [(a, b) for a, b in zip([None, *h["runs"]], h["runs"]) if b["checks"] and (a is None or a["shown"] != b["shown"])]


def steps(h):
    """The runs whose value, as shown, differs from the run before."""
    return [b for a, b in zip([None, *h["runs"]], h["runs"]) if a is None or a["shown"] != b["shown"]]


def notable(db, it):
    """The entries of history() a reviewer should see, without repeated values: a run failed, or the check changed
    and the result with it."""
    return [{**h, "runs": steps(h)} for h in history(db, it) if any(r["result"] == "fail" for r in h["runs"]) or moved_by_check(h)]


def check(db, it):
    """Store-side version of compose.check's criteria rules."""
    errs = []
    c = db.execute("SELECT * FROM criteria WHERE iteration_id=?", (it["id"],)).fetchone()
    if c is None:
        return ["no criteria"]
    if not c["locked_at"]:
        errs.append("criteria are not locked")
    elif sha(c["doc"].encode()) != c["sha256"]:
        errs.append("criteria changed after they were locked")
    rows = evaluate(db, it)
    for r in rows:
        if c["locked_at"] and r.get("created") and r["created"] < c["locked_at"] and r["result"] != "out of date":
            errs.append(f"{r['id']}: result created {r['created']}, before the criteria were locked")
    errs += _out_of_date(r for r in rows if r["result"] == "out of date")
    texts = [("summary", it["meta"])] + [(b["key"], b["body"]) for b in blocks(db, it)]
    for where, text in texts:
        for m in REF.finditer(text):
            try:
                value(db, it, f"{m.group(1)}:{m.group(2)}")
            except Exception as e:  # noqa: BLE001
                errs.append(f"{where}: reference {m.group(0)} does not resolve: {type(e).__name__} {e}")
    if not any(b["type"] == "assumptions" for b in blocks(db, it)):
        errs.append("no assumptions block: list every estimated and measured input")
    elif decision(db, it) is None and (lost := unlisted_estimates(db, it)):
        errs.append(f"estimates of {address(parent(db, it))} that the assumptions do not mention: {'; '.join(lost)}. List each again, "
                    'as an "estimate", as "measured", or as "dropped" with the reason in "source"')
    if not frozen(db, it):
        errs += figure_problems(db, it)
        errs += [f"fault test \"{f['name']}\" was not caught: {f['criterion']} gave {f['shown'] or 'no result'}, limit {f['limit']}. The check cannot be "
                 "trusted until it fails" for f in faults(db, it) if not f["caught"]]
    missing = {"title", "subject", "prepared_by", "summary"} - set(json.loads(it["meta"]))
    if missing:
        errs.append(f"report needs {sorted(missing)}: run `tool iter meta`")
    return errs


def _out_of_date(rows):
    """One line per result file, naming the criteria that use it and why it is out of date."""
    by = {}
    for r in rows:
        by.setdefault((r["value"].split(":", 1)[0], tuple(r["outdated"])), []).append(r["id"])
    return [f"{', '.join(ids)}: {file} " + ("cannot be checked: " + UNNAMED + "; write it with evidence.write()" if why == (UNNAMED,)
                                            else f"is out of date: {'; '.join(why)}. Run it again")
            for (file, why), ids in by.items()]


def warnings(db, it):
    """What a reviewer should know but that does not block a report."""
    out = [f"depends on {d['iteration']}, but {d['newer_accepted']} is newer and accepted"
           for d in dependencies(db, it) if d["newer_accepted"]]
    if not frozen(db, it):
        for d in dependencies(db, it):
            said = (decision(db, find(db, d["iteration"])) or {}).get("decision")
            if said != "accept":
                out.append(f"depends on {d['iteration']}, which " + (f'was reviewed "{said}"' if said else "no person has reviewed"))
    fine = {}  # requirements that pass and whose absence is explained, by reason
    for r in uncovered(db, it):
        if r["result"] == "pass" and r["reason"]:
            fine.setdefault(r["reason"], []).append(r["id"])
            continue
        is_now = "has no result" if r["measured"] is None else f"gives {format_value(r['measured'], r.get('fmt'))} ({r['result']})"
        out.append(f"craft requirement {r['id']} is not a criterion here: {r['text']} ({r['limit_text']}); it {is_now}. "
                   + (f"Reason: {r['reason']}" if r["reason"] else f"`tool criteria drop {address(it)} {r['id']} REASON`"))
    out += [f"{', '.join(ids)}: met, but not among the criteria. Reason: {why}" for why, ids in fine.items()]
    out += [f"the design failed craft requirement {r['id']} when work on this iteration began: {r['text']} {r['shown']} ({r['limit_text']})"
            for r in starting_point(db, it) if r["result"] == "fail"]
    for base in builds_on(db, it):
        by = {}
        for r in rule_changes(db, it, base):
            by.setdefault(r["file"], []).append(r["name"])
        if by:
            out.append(f"the checks differ from those of {address(base)}: " + "; ".join(f"{f}{_names(n, 3)}" for f, n in by.items()))
    out += [f"fault test \"{f['name']}\" ran on another version of the check than the results: {'; '.join(f['stale'])}. `tool faults {address(it)}`" for f in faults(db, it) if f["stale"]]
    older = list(dict.fromkeys(f["name"] for f in faults(db, it) if f["design"] and not f["stale"]))
    if older and not frozen(db, it):
        out.append(f"{len(older)} fault test{'s' * (len(older) > 1)} ran on an earlier state of the design; before a review, run them all on this one: `tool faults {address(it)} --again`")
    missed = {}
    for f in faults(db, it, removed=True):
        if not f["caught"]:
            missed.setdefault(f["name"], []).append(f)
    out += [f"fault test \"{n}\" was taken out of the plan after {', '.join(f['criterion'] for f in fs)} did not catch it (gave "
            f"{', '.join(f['shown'] or 'no result' for f in fs)})" for n, fs in missed.items()]
    if (never := never_failed(db, it)) and not frozen(db, it):
        out.append(f"nothing shows that the checks of {', '.join(never)} can fail: no run or fault test has made them")
    import estimates
    try:
        out = estimates.notes(db, it) + out  # first: they say how far the verdict holds
    except ValueError as e:
        out.append(str(e))
    src = {r["path"]: r["sha256"] for r in source_rows(db, it)}
    if not src:
        out.append("no source snapshot: run `tool iter snapshot`")
    out += _out_of_date(r for r in evaluate(db, it) if r.get("outdated") and r["result"] != "out of date")
    for h in history(db, it):
        for before, after in moved_by_check(h):
            since = f"after it gave {before['shown']} ({before['result']})" if before else "between locking and the first run"
            out.append(f"{h['id']}: the check changed {since}; it then gave {after['shown']} ({after['result']}): {'; '.join(after['checks'])}")
        for before, after in zip(h["runs"], h["runs"][1:]):
            if before["result"] == "fail" and after["result"] == "pass" and after["checks"] is None:
                out.append(f"{h['id']} went from {before['shown']} (fail) to {after['shown']} (pass), and the runs do not record whether the check changed")
    base = parent(db, it)
    if base:
        out += [f"{m['id']}: limit relaxed from {m['base_limit']} to {m['limit']} since {address(base)}"
                for m in compare(db, it, base)["metrics"] if m["relaxed"]]
        out += [f"{c['id']} of {address(base)} is no longer checked and no reason is given: {c['text']} ({c['limit_text']}). "
                f"`tool criteria drop {address(it)} {c['id']} REASON`" for c in unchecked(db, it) if not c["reason"]]
    return out


def blocks(db, it):
    """Latest version of each block, in order."""
    return db.execute("""SELECT * FROM block b WHERE iteration_id=? AND version =
                         (SELECT MAX(version) FROM block WHERE iteration_id=b.iteration_id AND key=b.key)
                         AND type != 'removed' ORDER BY position""", (it["id"],)).fetchall()


def show(db, ref):
    it = find(db, ref)
    rows = evaluate(db, it)
    up = parent(db, it)
    children = db.execute("SELECT * FROM iteration WHERE parent_id=? ORDER BY number", (it["id"],)).fetchall()
    meta = json.loads(it["meta"])
    return {"iteration": address(it), "url": url(it), "workspace": str(workspace(it)),
            "legacy_id": it["legacy_id"], "title": meta.get("title"),
            "parent": address(up) if up else None, "children": [address(c) for c in children],
            "source": {"path": it["source_path"], "format": it["source_format"]},
            "verdict": verdict(rows),
            "criteria": [{"id": r["id"], "measured": r["measured"],
                          "shown": format_value(r["measured"], r.get("fmt")) if r["measured"] is not None else None,
                          "limit": r["limit_text"], "result": r["result"]} for r in rows],
            "reviews": reviews(db, it), "from_parent": carried(db, it),
            "depends_on": dependencies(db, it), "used_by": dependents(db, it),
            "source_files": len(source_rows(db, it)),
            "blocks": len(blocks(db, it)),
            "runs": notable(db, it), "dropped_criteria": unchecked(db, it), "requirements_not_criteria": uncovered(db, it),
            "inherited_estimates": inherited_estimates(db, it), "allowances": allowances(db, it), "faults": faults(db, it),
            "trials": [t["name"] for t in trials(db, it)],
            "files": db.execute("SELECT COUNT(*) FROM file WHERE iteration_id=?", (it["id"],)).fetchone()[0],
            "problems": check(db, it), "warnings": warnings(db, it)}


def parent(db, it):
    return db.execute("SELECT * FROM iteration WHERE id=?", (it["parent_id"],)).fetchone() if it["parent_id"] else None


def reviews(db, it, kind=None):
    """Reviews, newest first. Only a human one decides; an agent's is advice."""
    rows = db.execute("SELECT * FROM review WHERE iteration_id=? ORDER BY id DESC", (it["id"],))
    return [{"kind": r["reviewer_kind"], "decision": r["decision"], "created": r["created"],
             **{k: v for k, v in json.loads(r["doc"]).items() if k != "decision" and v}}
            for r in rows if kind in (None, r["reviewer_kind"])]


def decision(db, it):
    """The newest human review, or None."""
    return next(iter(reviews(db, it, "human")), None)


CLOSED = ("measured", "dropped")  # an assumption that the next iteration need not settle


def assumptions(db, it):
    return [a for b in blocks(db, it) if b["type"] == "assumptions" for a in json.loads(b["body"]).get("items", [])]


def shown_text(db, it, text):
    """`text` with its references replaced by their values, or as written when one does not resolve."""
    try:
        return REF.sub(lambda m: format_value(value(db, it, f"{m.group(1)}:{m.group(2)}")[0], m.group(3)), str(text))
    except Exception:  # noqa: BLE001
        return str(text)


def carried(db, it):
    """What the parent iteration leaves for this one: its newest human and agent reviews, the criteria it did
    not meet, and its estimates that this iteration has not listed as measured or dropped."""
    up = parent(db, it)
    if up is None:
        return None

    shown = lambda text: shown_text(db, up, text)  # noqa: E731
    done = {a["quantity"].casefold() for a in assumptions(db, it) if a["status"] in CLOSED}
    return {"iteration": address(up), "url": url(up),
            "reviews": [r for k in ("human", "agent") for r in reviews(db, up, k)[:1]],
            "unmet_criteria": [{"id": r["id"], "text": r["text"], "limit": r["limit_text"], "result": r["result"],
                                "shown": format_value(r["measured"], r.get("fmt")) if r["measured"] is not None else None}
                               for r in evaluate(db, up) if r["result"] != "pass"],
            "open_estimates": [{"quantity": shown(a["quantity"]), "value": shown(a["value"]), "source": shown(a["source"])}
                               for a in assumptions(db, up)
                               if a["status"] not in CLOSED and a["quantity"].casefold() not in done]}


def unlisted_estimates(db, it):
    """The parent's open estimates that this iteration's assumptions do not mention at all."""
    up, here = parent(db, it), {a["quantity"].casefold() for a in assumptions(db, it)}
    return [a["quantity"] for a in (assumptions(db, up) if up else ())
            if a["status"] not in CLOSED and a["quantity"].casefold() not in here]


def matched(new, old):
    """Pairs (criterion, the one in `old` on the same value or None), and the criteria of `old` left over."""
    old, out = list(old), []
    for c in new:
        was = next((o for o in old if (o["value"], o["op"]) == (c["value"], c["op"])),
                   next((o for o in old if o["value"] == c["value"]), None))
        if was:
            old.remove(was)
        out.append((c, was))
    return out, old


def unchecked(db, it):
    """The parent's criteria that this iteration does not check, each with the recorded reason or None."""
    up = parent(db, it)
    new, old = criteria(db, it), up and criteria(db, up)
    if not new or not old:
        return []
    why = {r["criterion"]: r for r in db.execute("SELECT * FROM dropped WHERE iteration_id=?", (it["id"],))}
    c = db.execute("SELECT locked_at FROM criteria WHERE iteration_id=?", (it["id"],)).fetchone()
    return [{"id": o["id"], "text": o["text"], "limit_text": o["limit_text"], "reason": why[o["id"]]["reason"] if o["id"] in why else None,
             "late": bool(o["id"] in why and c["locked_at"] and why[o["id"]]["created"] > c["locked_at"])}
            for o in matched(new["criteria"], old["criteria"])[1]]


def drop_criterion(db, it, cid, reason):
    """Record why the parent's criterion, or the project's requirement, `cid` is not checked."""
    left = [c["id"] for c in unchecked(db, it) + uncovered(db, it)]
    if cid not in left:
        raise ValueError(f"{cid} is not a criterion of the parent or a craft requirement that {address(it)} leaves out; those are {', '.join(left) or 'none'}")
    if not reason.strip():
        raise ValueError("give a reason")
    with db:
        db.execute("INSERT OR REPLACE INTO dropped VALUES (?,?,?,?)", (it["id"], cid, reason.strip(), now()))


# ---------------------------------------------------------------- source snapshots and comparison

def source_rows(db, it):
    return db.execute("SELECT * FROM source WHERE iteration_id=? ORDER BY path", (it["id"],)).fetchall()


def source_text(db, it):
    return {r["path"]: object_path(r["sha256"]).read_text(errors="replace") for r in source_rows(db, it)}


def frozen(db, it):
    """True once the snapshot is history: a person reviewed the iteration, or another one follows or uses it."""
    return decision(db, it) is not None or \
        db.execute("SELECT 1 FROM iteration WHERE parent_id=? UNION SELECT 1 FROM dependency WHERE on_id=?",
                   (it["id"], it["id"])).fetchone() is not None


def source_now(db, it, track=()):
    """{path: tracked} of the design's source files in the repository as they are now. Tracked files come from
    the iteration's snapshot or, before its first one, from its nearest ancestor's."""
    at, rows = it, source_rows(db, it)
    while not rows and (at := parent(db, at)):
        rows = source_rows(db, at)
    extra = {r["path"] for r in rows if r["tracked"]} | set(track)
    used = {k for x in (it, parent(db, it)) if x for k in repo_inputs(db, x) if Path(k).suffix in sources.KINDS}
    return {f: f in extra for f in sources.files(it["project_id"], [*extra, *used, it["source_path"]])}


def repo_inputs(db, it):
    """{path: sha256} of the repository files that the iteration's results were made from."""
    return {k: h for r in db.execute("SELECT doc FROM file WHERE iteration_id=? AND doc IS NOT NULL", (it["id"],)).fetchall()
            for k, h in inputs_of(json.loads(r["doc"])).items()
            if not k.startswith(("/", rel(ROOT) + "/")) and (REPO / k).is_file()}


def snapshot(db, it, track=()):
    """Keep the design's source files as they are now. A frozen iteration takes one only if it has none."""
    if source_rows(db, it) and frozen(db, it):
        raise ValueError(f"{address(it)} has been reviewed, or followed or used by another iteration, so its source snapshot "
                         "is fixed; start a new iteration")
    paths = []
    for t in track:
        p = Path(t) if Path(t).exists() else REPO / t
        if not p.is_file() or not p.resolve().is_relative_to(REPO):
            raise ValueError(f"{t}: not a file in the repository")
        paths.append(str(p.resolve().relative_to(REPO)))
    files = source_now(db, it, paths)
    rows = [(it["id"], f, put_object(REPO / f), int(t), now()) for f, t in files.items()]
    with db:
        db.execute("DELETE FROM source WHERE iteration_id=?", (it["id"],))
        db.executemany("INSERT INTO source VALUES (?,?,?,?,?)", rows)
    return sorted(files)


def numbers(doc, prefix=""):
    """{dotted.path: number} in a result document, without its record-keeping or lists."""
    out = {}
    for k, v in doc.items() if isinstance(doc, dict) else ():
        if k in ("inputs", "versions", "case", "config", "args", "vars"):
            continue
        if isinstance(v, dict):
            out.update(numbers(v, f"{prefix}{k}."))
        elif isinstance(v, (int, float)) and not isinstance(v, bool):
            out[prefix + k] = v
    return out


def compare(db, it, base, everything=False):
    """What differs between iteration `it` and `base`: each criterion's value against base's and against the
    limit, criteria no longer checked, named parameters and source files; `everything` adds other numeric results."""
    local = lambda ref: not ref.startswith(("@", "../"))  # noqa: E731  (elsewhere, both would read the same value)
    (pairs, old), metrics = matched(evaluate(db, it), evaluate(db, base)), []
    reasons = {c["id"]: c for c in unchecked(db, it)} if base["id"] == it["parent_id"] else {}
    for c, was in pairs:
        v, b = c["measured"], None
        if local(c["value"]):
            try:
                b = value(db, base, c["value"])[0]
            except (FileNotFoundError, KeyError, IndexError):
                pass
        num = [isinstance(x, (int, float)) and not isinstance(x, bool) for x in (v, b)]
        m = {"id": c["id"], "text": c["text"], "value": c["value"], "unit": c.get("unit", ""), "fmt": c.get("fmt"),
             "base": b, "now": v, "change": None, "trend": None, "limit": c["limit_text"], "result": c["result"],
             "margin": margin(c, v) if num[0] else None, "margin_pct": margin_pct(c, v) if num[0] else None,
             "base_limit": was["limit_text"] if was and (was["op"], was["limit"]) != (c["op"], c["limit"]) else None,
             "relaxed": bool(was) and relaxed(c, was)}
        if all(num):
            d = margin(c, v) - margin(c, b)
            m.update(change=v - b, trend="better" if d > 0 else "worse" if d < 0 else "same")
        metrics.append(m)
    a, b = source_text(db, base), source_text(db, it)
    once = {p for p in set(a) ^ set(b) if not p.startswith("CAD/")}  # a check file first recorded here was not added here
    skip = lambda s: {p: t for p, t in s.items() if p not in once}  # noqa: E731
    params, files = sources.diff(skip(a), skip(b)) if a and b else ([], [])
    out = {"iteration": address(it), "base": address(base), "metrics": metrics,
           "dropped_criteria": [{"id": c["id"], "text": c["text"], "limit": c["limit_text"],
                                 "reason": reasons.get(c["id"], {}).get("reason"), "late": reasons.get(c["id"], {}).get("late")}
                                for c in old],
           "parameters": params, "source_files": files,
           "no_snapshot": [address(x) for x, s in ((base, a), (it, b)) if not s]}
    if everything:
        seen, out["other_results"] = {c["value"] for c in metrics}, []
        for r in db.execute("""SELECT a.path, a.doc now, b.doc base FROM file a JOIN file b ON b.path=a.path
                               WHERE a.iteration_id=? AND b.iteration_id=? AND a.doc IS NOT NULL
                               AND a.sha256 != b.sha256 ORDER BY a.path""", (it["id"], base["id"])):
            x, y = numbers(json.loads(r["base"])), numbers(json.loads(r["now"]))
            out["other_results"] += [{"value": f"{r['path']}:{k}", "base": x[k], "now": y[k]} for k in y
                                     if k in x and x[k] != y[k] and f"{r['path']}:{k}" not in seen]
    return out


# ---------------------------------------------------------------- writing

def newest(db, project, part):
    """Number of the part's newest iteration that no person rejected, or None."""
    return next((r["number"] for r in db.execute("""SELECT * FROM iteration WHERE project_id=? AND part_id=?
                                                    ORDER BY number DESC""", (project, part)).fetchall()
                 if (decision(db, r) or {}).get("decision") != "reject"), None)


def new_iteration(db, project, part, parent=None, source=None, source_format=None, root=False):
    """Next iteration of PART, following iteration number `parent` of the same part (default: newest()), or
    none when `root`. It starts with the parent's source, tracked files, parts used, and criteria as an
    unlocked draft whose intent and hypothesis are blank."""
    parent = None if root else parent or newest(db, project, part)
    up = find(db, f"{project}/{part}/{parent}") if parent else None
    if up and not source:
        source, source_format = up["source_path"], source_format or up["source_format"]
    with db:
        db.execute("INSERT OR IGNORE INTO project (id) VALUES (?)", (project,))
        db.execute("INSERT OR IGNORE INTO part (project_id, id) VALUES (?, ?)", (project, part))
        n = db.execute("SELECT COALESCE(MAX(number), 0) + 1 FROM iteration WHERE project_id=? AND part_id=?",
                       (project, part)).fetchone()[0]
        db.execute("""INSERT INTO iteration (project_id, part_id, number, parent_id, source_path, source_format,
                      created) VALUES (?,?,?,?,?,?,?)""",
                   (project, part, n, up and up["id"], source, source_format, now()))
    it = find(db, f"{project}/{part}/{n}")
    if up:
        with db:  # references to this part's own iterations are not parts used
            db.execute("""INSERT INTO dependency SELECT ?, d.on_id, d.role, ? FROM dependency d JOIN iteration i
                          ON i.id=d.on_id WHERE d.iteration_id=? AND NOT (i.project_id=? AND i.part_id=?)""",
                       (it["id"], now(), up["id"], project, part))
        for f in db.execute("SELECT path, sha256 FROM file WHERE iteration_id=? AND path LIKE 'cases/%'", (up["id"],)).fetchall():
            if f["path"] == "cases/plan.json" or f["path"].endswith(".py"):  # the plan and its scripts carry over
                (workspace(it) / f["path"]).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(object_path(f["sha256"]), workspace(it) / f["path"])
    c, reqs = (criteria(db, up) if up else None), requirements(db, it)
    if c or reqs:
        listed = with_requirements(reqs, c["criteria"] if c else [])
        set_criteria(db, it, json.dumps({**(c or {}), "intent": "", "hypothesis": "", "criteria": listed}, indent=1, ensure_ascii=False))
    workspace(it).mkdir(parents=True, exist_ok=True)
    return it


def criteria(db, it):
    """The iteration's criteria document, or None."""
    c = db.execute("SELECT doc FROM criteria WHERE iteration_id=?", (it["id"],)).fetchone()
    return json.loads(c["doc"]) if c else None


def dependencies(db, it):
    """Iterations `it` depends on, each with the newest iteration of its part a person accepted, if that is later."""
    return [{"iteration": address(r), "role": r["role"], "url": url(r),
             "newer_accepted": r["acc"] and r["acc"] > r["number"] and f"{r['project_id']}/{r['part_id']}/{r['acc']}" or None}
            for r in db.execute("""SELECT i.*, d.role, (SELECT MAX(j.number) FROM iteration j
                                     WHERE j.project_id=i.project_id AND j.part_id=i.part_id AND (SELECT decision
                                     FROM review WHERE iteration_id=j.id AND reviewer_kind='human'
                                     ORDER BY id DESC LIMIT 1)='accept') acc
                                   FROM dependency d JOIN iteration i ON i.id=d.on_id
                                   WHERE d.iteration_id=? ORDER BY i.project_id, i.part_id""", (it["id"],))]


def dependents(db, it):
    """Iterations that depend on `it`."""
    return [address(r) for r in db.execute("""SELECT i.* FROM dependency d JOIN iteration i ON i.id=d.iteration_id
                                              WHERE d.on_id=? ORDER BY i.project_id, i.part_id, i.number""",
                                           (it["id"],))]


def add_dependency(db, it, on, role=None):
    """Record that `it` uses iteration `on`; refused when it would close a loop."""
    if on["id"] == it["id"]:
        raise ValueError(f"{address(it)} cannot depend on itself")
    seen, todo = set(), [on["id"]]
    while todo:
        i = todo.pop()
        if i == it["id"]:
            raise ValueError(f"{address(on)} already depends on {address(it)}")
        seen.add(i)
        todo += [r[0] for r in db.execute("SELECT on_id FROM dependency WHERE iteration_id=?", (i,)) if r[0] not in seen]
    with db:
        db.execute("""INSERT INTO dependency (iteration_id, on_id, role, created) VALUES (?,?,?,?)
                      ON CONFLICT DO UPDATE SET role=COALESCE(excluded.role, role)""",
                   (it["id"], on["id"], role, now()))


def remove_dependency(db, it, on):
    with db:
        if not db.execute("DELETE FROM dependency WHERE iteration_id=? AND on_id=?", (it["id"], on["id"])).rowcount:
            raise KeyError(f"{address(on)} is not a dependency of {address(it)}")


def workspace(it):
    """Folder where tools run and write for this iteration; `sync` records what they write."""
    return ROOT / "work" / it["project_id"] / it["part_id"] / str(it["number"])


def workspace_of(db, path):
    """Iteration whose workspace contains `path`, or None."""
    try:
        r = Path(path).resolve().relative_to((ROOT / "work").resolve()).parts
    except ValueError:
        return None
    return find(db, "/".join(r[:3])) if len(r) >= 3 else None


def sync(db, it):
    """Record new or changed workspace files in the store and, with them, the design's source files.
    Returns the workspace paths recorded."""
    ws, changed = workspace(it), []
    have = {r["path"]: r["sha256"] for r in
            db.execute("SELECT path, sha256 FROM file WHERE iteration_id=?", (it["id"],))}
    with db:
        for f in sorted(ws.rglob("*")):
            r = f.relative_to(ws)
            if not f.is_file() or SKIP_DIRS & set(r.parts) or r.parts[0] == "deps" or built(r):
                continue
            h = sha(f)
            if have.get(str(r)) == h:
                continue
            put_object(f)
            data = json.loads(f.read_text()) if f.suffix == ".json" else None
            for k, used in inputs_of(data).items():  # keep the inputs' text, to show later what changed
                if Path(k).suffix in sources.KINDS and (REPO / k).is_file() and sha(REPO / k) == used:
                    put_object(REPO / k)
            db.execute("INSERT OR REPLACE INTO file VALUES (?,?,?,?,?,?)",
                       (it["id"], str(r), h, f.stat().st_size, None if data is None else json.dumps(data), now()))
            changed.append(str(r))
    have = {r["path"]: r["sha256"] for r in source_rows(db, it)}
    moved = (changed or have) and have != {f: sha(REPO / f) for f in source_now(db, it)}
    if moved and not (have and frozen(db, it)):
        snapshot(db, it)
    elif changed and moved:
        print(f"warning: {address(it)} has a fixed source snapshot and the CAD files have changed since; results "
              "made now may not describe it", file=sys.stderr)
    return changed


def refresh(db, it):
    """sync(), unless the iteration is history: what `report check` and `report build` judge is what is there now."""
    return [] if frozen(db, it) else sync(db, it)


def checkout(db, it):
    """Copy an iteration's stored files into its workspace (copies, so a tool rewriting one cannot
    alter the object store). Each dependency's files go under `deps/PROJECT/PART/N/`."""
    ws = workspace(it)
    rows = [(r["path"], r["sha256"]) for r in
            db.execute("SELECT path, sha256 FROM file WHERE iteration_id=?", (it["id"],))]
    for d in db.execute("SELECT on_id FROM dependency WHERE iteration_id=?", (it["id"],)).fetchall():
        on = db.execute("SELECT * FROM iteration WHERE id=?", (d["on_id"],)).fetchone()
        rows += [(f"deps/{address(on)}/{r['path']}", r["sha256"]) for r in
                 db.execute("SELECT path, sha256 FROM file WHERE iteration_id=?", (on["id"],))]
    for path, digest in rows:
        dst = ws / path
        if not dst.exists() or sha(dst) != digest:
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(object_path(digest), dst)
    return ws


CRITERION_KEYS = {"id", "text", "value", "op", "limit", "limit_text", "basis"}


def set_criteria(db, it, text):
    data = json.loads(text)
    for k in ("intent", "hypothesis", "criteria"):
        if k not in data:
            raise ValueError(f"criteria need '{k}'")
    for cr in data["criteria"]:
        missing = CRITERION_KEYS - set(cr)
        if missing:
            raise ValueError(f"criterion {cr.get('id')} is missing {sorted(missing)}")
        if cr["op"] not in ("<=", ">=", "between"):
            raise ValueError(f"criterion {cr['id']}: op must be <=, >= or between")
        if cr["value"].startswith("try/"):
            raise ValueError(f"criterion {cr['id']}: a trial is not evidence; use a result of the iteration")
    record_refs(db, it, [cr["value"].split(":", 1)[0] for cr in data["criteria"]])
    with db:
        db.execute("""INSERT INTO criteria (iteration_id, doc) VALUES (?, ?)
                      ON CONFLICT (iteration_id) DO UPDATE SET doc=excluded.doc""", (it["id"], text))


def lock_criteria(db, it):
    c = db.execute("SELECT * FROM criteria WHERE iteration_id=?", (it["id"],)).fetchone()
    if c is None:
        raise ValueError("no criteria to lock: run `tool criteria set` first")
    if c["locked_at"]:
        raise ValueError("criteria are already locked; a changed hypothesis is a new iteration")
    doc = json.loads(c["doc"])
    blank = [k for k in ("intent", "hypothesis") if not str(doc[k]).strip()]
    if blank or not doc["criteria"]:
        raise ValueError(f"write the {' and '.join(blank or ['criteria'])} before locking (`tool criteria get`, then `criteria set`)")
    unexplained = [f"{x['id']} ({x['text']})" for x in unchecked(db, it) if not x["reason"]]
    if unexplained:
        raise ValueError(f"the parent's criteria {', '.join(unexplained)} are no longer checked: put them back, or give each a "
                         f"reason with `tool criteria drop {address(it)} ID REASON`")
    left = [f"{r['id']} ({r['text']}, {r['limit_text']})" for r in uncovered(db, it) if not r["reason"]]
    if left:
        raise ValueError(f"craft requirements {', '.join(left)} are not tested as strictly by any criterion: add them, or give each a reason with "
                         f"`tool criteria drop {address(it)} ID REASON`")
    unknown = [r["id"] for r in _evaluate(db, it, requirements(db, it)) if r["result"] in ("not run", "out of date")]
    if unknown:
        raise ValueError(f"measure the starting design against the craft requirements first ({', '.join(unknown)}): `tool run {address(it)} --project`")
    rows = [(it["id"], f, put_object(REPO / f)) for f in source_now(db, it)]
    with db:
        db.executemany("INSERT INTO locked_source VALUES (?,?,?)", rows)
        db.execute("UPDATE criteria SET sha256=?, locked_at=? WHERE iteration_id=?",
                   (sha(c["doc"].encode()), now(), it["id"]))
    return db.execute("SELECT sha256, locked_at FROM criteria WHERE iteration_id=?", (it["id"],)).fetchone()


META_KEYS = {"title", "subject", "prepared_by", "summary", "previous"}


def set_meta(db, it, data):
    extra = set(data) - META_KEYS
    if extra:
        raise ValueError(f"unknown keys {sorted(extra)}; use {sorted(META_KEYS)}")
    _check_text(db, it, json.dumps(data))
    meta = {**json.loads(it["meta"]), **data}
    with db:
        db.execute("UPDATE iteration SET meta=? WHERE id=?", (json.dumps(meta), it["id"]))
    return meta


def _check_text(db, it, text):
    """Record the iterations `text` references as dependencies, then raise when a reference does not
    resolve, so problems surface when the agent writes."""
    record_refs(db, it, [m.group(1) for m in REF.finditer(text)])
    for m in REF.finditer(text):
        try:
            value(db, it, f"{m.group(1)}:{m.group(2)}")
        except Exception as e:  # noqa: BLE001
            raise ValueError(f"reference {m.group(0)} does not resolve: {type(e).__name__} {e}") from None


def _check_block(db, it, btype, body):
    from compose import BLOCKS
    if btype not in BLOCKS:
        raise ValueError(f"unknown block type {btype!r}; use one of {sorted(BLOCKS)}")
    if btype == "figure":
        path = body.get("path", "")
        if not db.execute("SELECT 1 FROM file WHERE iteration_id=? AND path=?", (it["id"], path)).fetchone():
            raise ValueError(f"figure {path!r} is not a file of {address(it)}")
    for a in body.get("items", []) if btype == "assumptions" else ():
        if a.get("status") not in ("estimate", *CLOSED):
            raise ValueError(f'{a.get("quantity")}: status must be "estimate", "measured" or "dropped"')
        if a.get("range"):
            import estimates
            known = {e["id"] for e in estimates.listed(db, it)}
            if wrong := {*([a["range"]] if isinstance(a["range"], str) else a["range"])} - known:
                raise ValueError(f'{a["quantity"]}: no estimate {", ".join(sorted(wrong))} in CAD/{it["project_id"]}/estimates.json, which has {", ".join(sorted(known))}')
        if a["status"] == "dropped" and not a.get("source", "").strip():
            raise ValueError(f'{a["quantity"]}: say why it is dropped in "source"')
    _check_text(db, it, json.dumps(body))


def add_block(db, it, btype, body, after=None):
    """Insert a block after block `after` (a key), or at the end. Returns its key."""
    _check_block(db, it, btype, body)
    cur = blocks(db, it)
    if after is None:
        pos = (cur[-1]["position"] + 1) if cur else 1
    else:
        i = next((i for i, b in enumerate(cur) if b["key"] == after), None)
        if i is None:
            raise KeyError(f"no block {after}")
        pos = (cur[i]["position"] + cur[i + 1]["position"]) / 2 if i + 1 < len(cur) else cur[i]["position"] + 1
    n = db.execute("SELECT COUNT(DISTINCT key) FROM block WHERE iteration_id=?", (it["id"],)).fetchone()[0]
    key = f"b{n + 1}"
    with db:
        db.execute("""INSERT INTO block (iteration_id, key, version, position, type, body, created)
                      VALUES (?,?,1,?,?,?,?)""", (it["id"], key, pos, btype, json.dumps(body), now()))
    return key


def edit_block(db, it, key, body, btype=None):
    """New version of block `key`; earlier versions are kept."""
    old = next((b for b in blocks(db, it) if b["key"] == key), None)
    if old is None:
        raise KeyError(f"no block {key}")
    btype = btype or old["type"]
    _check_block(db, it, btype, body)
    with db:
        db.execute("""INSERT INTO block (iteration_id, key, version, position, type, body, created)
                      VALUES (?,?,?,?,?,?,?)""",
                   (it["id"], key, _version(db, it, key) + 1, old["position"], btype, json.dumps(body), now()))


def remove_block(db, it, key):
    """Removal is a version with type 'removed', so history keeps the old text."""
    old = next((b for b in blocks(db, it) if b["key"] == key), None)
    if old is None:
        raise KeyError(f"no block {key}")
    with db:
        db.execute("""INSERT INTO block (iteration_id, key, version, position, type, body, created)
                      VALUES (?,?,?,?,'removed','{}',?)""",
                   (it["id"], key, _version(db, it, key) + 1, old["position"], now()))


def _version(db, it, key):
    return db.execute("SELECT MAX(version) FROM block WHERE iteration_id=? AND key=?", (it["id"], key)).fetchone()[0]


def add_review(db, it, data, kind="human"):
    from compose import DECISIONS
    if data.get("decision") not in DECISIONS:
        raise ValueError(f"decision must be one of {sorted(DECISIONS)}")
    with db:
        db.execute("""INSERT INTO review (iteration_id, reviewer, reviewer_kind, decision, doc, created)
                      VALUES (?,?,?,?,?,?)""", (it["id"], data.get("reviewer"), kind, data["decision"],
                                                json.dumps(data), now()))


# ---------------------------------------------------------------- import

def import_folder(db, folder, project, part, number, parent=None, source=None, source_format=None):
    """Import an iteration folder written by the file-based tools. Returns the new iteration row."""
    folder = Path(folder)
    rep = json.loads((folder / "report.json").read_text())
    meta = {k: rep[k] for k in ("title", "subject", "prepared_by", "summary", "previous") if k in rep}
    lock = json.loads((folder / "criteria.lock.json").read_text())
    with db:
        db.execute("INSERT OR IGNORE INTO project (id) VALUES (?)", (project,))
        db.execute("INSERT OR IGNORE INTO part (project_id, id) VALUES (?, ?)", (project, part))
        parent_id = find(db, parent)["id"] if parent else None
        cur = db.execute("""INSERT INTO iteration (project_id, part_id, number, parent_id, source_path,
                            source_format, meta, legacy_id, created) VALUES (?,?,?,?,?,?,?,?,?)""",
                         (project, part, number, parent_id, source, source_format, json.dumps(meta),
                          rep.get("id", folder.name), lock["locked_at"]))
        iid = cur.lastrowid
        db.execute("INSERT INTO criteria (iteration_id, doc, sha256, locked_at) VALUES (?,?,?,?)",
                   (iid, (folder / "criteria.json").read_text(), lock["sha256"], lock["locked_at"]))
        for f in sorted(folder.rglob("*")):
            r = f.relative_to(folder)
            if not f.is_file() or SKIP_DIRS & set(r.parts):
                continue
            doc = None
            if f.suffix == ".json":
                doc = json.dumps(json.loads(f.read_text()))
            db.execute("INSERT INTO file VALUES (?,?,?,?,?,?)",
                       (iid, str(r), put_object(f), f.stat().st_size, doc, now()))
        for i, b in enumerate(rep.get("blocks", [])):
            body = {k: v for k, v in b.items() if k != "type"}
            db.execute("""INSERT INTO block (iteration_id, key, version, position, type, body, created)
                          VALUES (?,?,1,?,?,?,?)""", (iid, f"b{i + 1}", i + 1, b["type"], json.dumps(body), now()))
        if (folder / "review.json").exists():
            rv = json.loads((folder / "review.json").read_text())
            db.execute("INSERT INTO review (iteration_id, reviewer, decision, doc, created) VALUES (?,?,?,?,?)",
                       (iid, rv.get("reviewer"), rv.get("decision"), json.dumps(rv), rv.get("date") or now()))
    it = find(db, f"{project}/{part}/{number}")
    record_all_refs(db, it)
    return it
