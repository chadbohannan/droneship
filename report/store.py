"""Document store for design iterations: SQLite records plus a content-addressed file store.

  project -> part -> iteration (parent_id makes a tree, for branched rework)
  iteration -> criteria (locked once), files (every result, JSON parsed into `doc`), blocks, reviews,
               source (the CAD files the results were made from)

Iterations are addressed as PROJECT/PART/NUMBER, e.g. quad/ducted-motor-mount/4.
"""
import fnmatch
import json
import os
import re
import shutil
import sqlite3
import sys
from pathlib import Path

import contextvars
import copy
import functools
import subprocess

import sources
from common import HERE, RECORD_KEEPING, REF, REPO, format_value, lookup, now, rel, sha
from compose import judge, margin, margin_pct, relaxed, verdict

ROOT = Path(os.environ.get("DRONESHIP_STORE", HERE / "store"))
DB = ROOT / "droneship.db"
OBJECTS = ROOT / "objects"
SKIP_DIRS = {"work", "__pycache__"}  # solver scratch: regenerable


# ---------------------------------------------------------------- the audit's cache (web pages only)

GENERATION = None   # set by the store's server (web.own): a number that every change to the database moves


def repo_stamp():
    """The size and modification time of every file git tracks or would track: an audit that reads the working copy
    is current while this is. None outside a git repository: nothing is kept."""
    r = subprocess.run(["git", "ls-files", "-co", "--exclude-standard", "-z"], cwd=REPO, capture_output=True)
    if r.returncode:
        return None
    names, out = r.stdout.split(b"\0"), []
    for n in filter(None, names):
        try:
            st = os.stat(REPO / n.decode())
            out.append((n, st.st_mtime_ns, st.st_size))
        except OSError:
            out.append((n, None, None))
    return hash(tuple(out))


_AUDIT = {}
_SCOPE = contextvars.ContextVar("audit_scope", default=None)


def once(fn):
    """Within one audit, compute fn(db, it, ...) once: the outermost call opens a scope that every nested call with the same
    iteration and arguments shares, and that ends with it. An audit only reads, so nothing it reads changes meanwhile."""
    @functools.wraps(fn)
    def run(db, it, *a, **kw):
        scope = _SCOPE.get()
        if scope is None:
            token = _SCOPE.set({})
            try:
                return fn(db, it, *a, **kw)
            finally:
                _SCOPE.reset(token)
        key = (fn.__module__, fn.__qualname__, it["id"], a, tuple(sorted(kw.items())))
        if key not in scope:
            scope[key] = fn(db, it, *a, **kw)
        return copy.deepcopy(scope[key])
    return run


def audited(fn):
    """Keep fn(db, it)'s result while the database (GENERATION) and the working copy (repo_stamp) are as they were. Only in the
    store's server, which alone knows every change: elsewhere GENERATION is None and fn runs each time. Each caller gets its own copy."""
    @functools.wraps(fn)
    def run(db, it, *a, **kw):
        if GENERATION is None or a or kw:
            return fn(db, it, *a, **kw)
        key, files = (fn.__module__, fn.__name__, it["id"]), repo_stamp()
        if files is None:
            return fn(db, it)
        stamp = (GENERATION(), files)
        hit = _AUDIT.get(key)
        if hit is None or hit[0] != stamp:
            hit = _AUDIT[key] = (stamp, fn(db, it))
        return copy.deepcopy(hit[1])
    return once(run)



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
  made_for INTEGER REFERENCES iteration(id),   -- the assembly iteration it was opened for (attach)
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
CREATE TABLE IF NOT EXISTS trial (         -- a run of the iteration's workflow on a changed design, in a scratch copy (trials.py)
  id INTEGER PRIMARY KEY,
  iteration_id INTEGER NOT NULL REFERENCES iteration(id),
  kind TEXT NOT NULL,                       -- one of TRIAL_KINDS, checked by trials.run()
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
CREATE TABLE IF NOT EXISTS trial_read (    -- each file the trial's steps read, as the step cache traced it, with what it held
  trial_id INTEGER NOT NULL REFERENCES trial(id),
  path TEXT NOT NULL,                       -- relative to the repository
  sha256 TEXT,                              -- as the trial's copy had it (with its own changes made); NULL: gone by the step's end (a working file)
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
  decision TEXT CHECK (decision IN ('accept', 'revise', 'reject', 'more-data', 'abandoned')),  -- NULL for a note; the rest are from before notes
  doc TEXT NOT NULL,                        -- text, reviewer, date (before notes: criteria_comment, changes)
  created TEXT NOT NULL
);
"""


def connect():
    """The store's database, through its server (storedb.py), which starts if it is not running."""
    import storedb
    return storedb.connect(ROOT)


def local_connect():
    """The SQLite file itself: only the store's server (web.py) opens it, so that it has one owner."""
    ROOT.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DB, check_same_thread=False, timeout=30)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    db.executescript(SCHEMA)
    made = db.execute("SELECT sql FROM sqlite_master WHERE name='trial'").fetchone()["sql"]
    if "CHECK (kind" in made:  # a store that listed the kinds in the table: SQLite drops a CHECK only by copying the table
        db.execute("PRAGMA foreign_keys = OFF")
        with db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("CREATE TABLE trial_new " + re.sub(r" CHECK \(kind IN \([^)]*\)\)", "", made[made.index("("):]))
            db.execute("INSERT INTO trial_new SELECT * FROM trial")
            db.execute("DROP TABLE trial")
            db.execute("ALTER TABLE trial_new RENAME TO trial")
        db.execute("PRAGMA foreign_keys = ON")
    made = db.execute("SELECT sql FROM sqlite_master WHERE name='trial_read'").fetchone()["sql"]
    if "sha256 TEXT NOT NULL" in made:  # the first trial_read, which refused a file that was absent when read; nothing could be kept in it
        with db:
            db.execute("DROP TABLE trial_read")
        db.executescript(SCHEMA)
    if "made_for" not in {r["name"] for r in db.execute("PRAGMA table_info(iteration)")}:  # a store from before assemblies came first
        db.execute("ALTER TABLE iteration ADD COLUMN made_for INTEGER REFERENCES iteration(id)")
    if "traced" not in {r["name"] for r in db.execute("PRAGMA table_info(trial)")}:  # a store from before trial_read: its trials' reads are unknown
        db.execute("ALTER TABLE trial ADD COLUMN traced INTEGER NOT NULL DEFAULT 0")
    made = db.execute("SELECT sql FROM sqlite_master WHERE name='review'").fetchone()["sql"]
    if "'abandoned'" not in made:  # a store from before notes replaced decisions
        db.execute("PRAGMA foreign_keys = OFF")
        with db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("CREATE TABLE review_new " + made[made.index("("):].replace("'more-data')", "'more-data', 'abandoned')"))
            db.execute("INSERT INTO review_new SELECT * FROM review")
            db.execute("DROP TABLE review")
            db.execute("ALTER TABLE review_new RENAME TO review")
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


WORKFLOW = "workflow.json"             # what makes a part's results: its steps, faults and views (trials.py)
OLD_WORKFLOW = "plan.json"              # its name in iterations made before 2026-12-27, whose files stay as they are


def is_workflow(path):
    """Whether a file is a part's workflow, by either name: it is not part of the part's design."""
    return path.rsplit("/", 1)[-1] in (WORKFLOW, OLD_WORKFLOW)


def workflow_file(it):
    """The iteration's workflow in its workspace: cases/workflow.json, or cases/plan.json where only that older name exists."""
    new, old = (workspace(it) / "cases" / n for n in (WORKFLOW, OLD_WORKFLOW))
    return old if old.exists() and not new.exists() else new


def workflow_doc(db, it):
    """The iteration's recorded workflow, parsed, by either name; or None."""
    return file_doc(db, it, f"cases/{WORKFLOW}") or file_doc(db, it, f"cases/{OLD_WORKFLOW}")


@once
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


@once
def evaluate(db, it):
    """Each criterion with its value and result. Until a person reviews the iteration, a result that no longer
    matches the files it was made from counts as "out of date", not as a pass or a fail."""
    return _evaluate(db, it, (criteria(db, it) or {"criteria": []})["criteria"])


def _evaluate(db, it, listed):
    live = not frozen(db, it)
    rows, decided, old = [], not live, {}
    c = db.execute("SELECT locked_at FROM criteria WHERE iteration_id=?", (it["id"],)).fetchone()
    locked = c["locked_at"] if c and live else None
    for cr in listed:
        try:
            v, doc = value(db, it, cr["value"])
        except (FileNotFoundError, KeyError, IndexError):
            rows.append(dict(cr, measured=None, result="not run"))
            continue
        if v is None:   # the check ran and wrote no number: it measured nothing, so no result (counted as "not run"), never a pass or a fail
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


def requirements_doc(project, part=None):
    """CAD/PROJECT/requirements.json: {"check": [commands that measure them], "requirements": [criteria], "faults": as in a
    workflow (trials.py)}, or {}. With `part`, what applies to that part (at_level)."""
    f = REPO / "CAD" / project / REQUIREMENTS
    doc = json.loads(f.read_text()) if f.is_file() else {}
    return at_level(doc, project, part) if part else doc


ARD_STATUS = {"agreed": "agreed", "question": "needs your answer", "no value": "no value yet", "proposed": "proposed"}


def ard_problems(doc):
    """What is wrong with the Airframe Requirements Document in a requirements file ("ard": {"groups": [...], "entries": [...]}).
    An entry is {"id", "group", "title", "status", "by"} with "value", "why", "date", "checks" (ids of the file's requirements),
    "verified", "note" and "ask" where they apply. "agreed" stands on the owner's word, so it names the owner and the date; a
    question asks something; and every check belongs to an entry, so that no limit is enforced without a requirement."""
    ard, checks = doc.get("ard") or {}, {r["id"] for r in doc.get("requirements", [])}
    if not ard:
        return []
    out, ids, used = [], set(), set()
    for e in ard.get("entries", []):
        n = e.get("id", "?")
        out += [f"{n}: has no {k}" for k in ("id", "group", "title", "status", "by") if not e.get(k)]
        if n in ids:
            out.append(f"{n}: is listed twice")
        ids.add(n)
        if e.get("group") not in ard.get("groups", []):
            out.append(f"{n}: group {e.get('group')!r} is not one of the document's groups")
        if e.get("status") not in ARD_STATUS:
            out.append(f"{n}: status {e.get('status')!r} is not one of {', '.join(ARD_STATUS)}")
        if e.get("status") == "agreed" and not (e.get("by") == "owner" and e.get("date")):
            out.append(f"{n}: is agreed, but does not name the owner and the date")
        if (e.get("status") == "question") != bool(e.get("ask")):
            out.append(f"{n}: a question needs an \"ask\", and only a question has one")
        out += [f"{n}: check {c} is not in the file" for c in e.get("checks", []) if c not in checks]
        used |= set(e.get("checks", []))
    return out + [f"check {c} belongs to no entry" for c in sorted(checks - used)]


def at_level(doc, project, part):
    """The requirements file as it applies to `part`: an entry of "check", "requirements" or "faults" marked "level": "assembly"
    (a dict {"run": COMMAND, "level": ...} in "check") applies only to the root of the craft's assembly tree, such as the flights,
    which only the whole craft makes; every entry applies to every part of a craft with no tree. Check entries come back as
    commands."""
    top = part == root_part(project) or not root_part(project)
    keep = lambda e: top or not (isinstance(e, dict) and e.get("level") == "assembly")   # noqa: E731
    out = dict(doc)
    for k in ("requirements", "faults"):
        if k in doc:
            out[k] = [e for e in doc[k] if keep(e)]
    if "check" in doc:
        out["check"] = [e["run"] if isinstance(e, dict) else e for e in doc["check"] if keep(e)]
    return out


def part_workflows(project):
    """{part: its folder's workflow.json, parsed} for every part folder of the project in the working copy."""
    root = REPO / "CAD" / project
    return {d.name: json.loads((d / "workflow.json").read_text()) for d in sorted(root.iterdir()) if (d / "workflow.json").is_file()} \
        if root.is_dir() else {}


def assembly(project):
    """How the craft's parts nest, {root: {child: {...}}}, from the "children" each part folder's workflow.json names, read from the
    working copy (navigation and the folder's defaults, not evidence: an iteration's own children are the ones it pins), or {}."""
    import catalogue
    try:
        return catalogue.tree_from_workflows(part_workflows(project))
    except ValueError:
        return {}


def root_part(project):
    """The part that is the whole craft, the assembly tree's root; None for a craft with no tree."""
    return next(iter(assembly(project)), None)


def own_id(db, it, req_id):
    """The id of the criterion that covers the requirement `req_id` in this iteration; else the requirement's own."""
    req = next((r for r in requirements(db, it) if r["id"] == req_id), None)
    return next((c["id"] for c in (criteria(db, it) or {"criteria": []})["criteria"] if req and covers(c, req)), req_id)


def requirements(db, it, key="requirements"):
    """What every iteration of the project is held to: the file as it is now or, for history, as it was then."""
    if not frozen(db, it):
        return requirements_doc(it["project_id"], it["part_id"]).get(key, [])
    text = source_text(db, it).get(f"CAD/{it['project_id']}/{REQUIREMENTS}")
    return at_level(json.loads(text), it["project_id"], it["part_id"]).get(key, []) if text else []


def measures(db, it):
    """What is compared but not judged: the iteration's own `measures`, then the project's that it does not name again.
    They are shown beside the criteria, for trials above all, where the choice between variants rests on them."""
    own = (criteria(db, it) or {}).get("measures", [])
    return own + [m for m in requirements(db, it, "measures") if m["id"] not in {x["id"] for x in own}]


def measured(db, it):
    """Each measure with its present value (None when not run), result "measure" or "not run"."""
    out = []
    for m in measures(db, it):
        try:
            v = value(db, it, m["value"])[0]
            out.append({**m, "measured": v, "shown": format_value(v, m.get("fmt")), "result": "measure"})
        except (FileNotFoundError, KeyError, IndexError, TypeError):
            out.append({**m, "measured": None, "shown": None, "result": "not run"})
    return out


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

@once
def trials(db, it, kind="try"):
    """The newest trial of each name, in the order the names first appeared."""
    rows = db.execute("SELECT * FROM trial WHERE iteration_id=? AND kind=? ORDER BY id", (it["id"], kind)).fetchall()
    return list({r["name"]: r for r in rows}.values())


def trial_of(db, it, file):
    """(trial, path) of `try/NAME/path`; the newest trial of that name, or None."""
    _, name, path = file.split("/", 2)
    return next((t for k in ("try", "fault") for t in trials(db, it, k) if t["name"] == name), None), path


def trial_reads(db, trial):
    """The files the trial's steps read (trial_read), or None when that is not known: a trial from before trial_read, or one
    with a step that was not traced (run with --again, run again in order, or failed). A trial leaves out the steps that only
    draw, so what only they read (the airflow solve's and the animations' code) is not among them, and an edit to it does
    not make the trial out of date. The trace sees what Python opens, not what another program finds by itself, so a file
    other than Python counts as read whatever the record says (counted())."""
    if not trial["traced"]:
        return None
    return {r["path"] for r in db.execute("SELECT path FROM trial_read WHERE trial_id=?", (trial["id"],))}


def counted(read, path):
    """Whether an edit to `path` can make a trial with the reads `read` (trial_reads) out of date."""
    return read is None or path in read or not path.endswith(".py")


def trial_changes(db, it, trial, own=True):
    """The design values and functions in which a trial differs from the design as it stands: [(name, theirs, ours)].
    Without its `own`, the values that it set itself are put back first, which leaves what the design has changed since;
    then only the files its steps read count (trial_reads, counted)."""
    ours, out = source_text(db, it), []
    theirs = {r["path"]: object_text(r["sha256"]) for r in db.execute("SELECT * FROM trial_source WHERE trial_id=? ORDER BY path", (trial["id"],))}
    read = None if own else trial_reads(db, trial)
    for k in sorted(set(ours) & set(theirs)):
        if not counted(read, k):
            continue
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
    if own:   # values it set in a file not kept with both, such as a tool's that the design has run only since
        for file, name, value in ((*k.split(":", 1), v) for k, v in json.loads(trial["changes"]).items() if ":" in k):
            if (file not in ours or file not in theirs) and (file in ours or (REPO / file).is_file()):
                was = sources.value(ours[file] if file in ours else (REPO / file).read_text(), name)
                out += [(name, value, was)] if was != value else []
    return out


def trial_rows(db, it, trial):
    """The criteria, requirements beyond them, then the measures, as the trial measured them."""
    docs = {r["path"]: json.loads(r["doc"]) for r in db.execute("SELECT * FROM trial_file WHERE trial_id=? AND doc IS NOT NULL", (trial["id"],))}
    out = []
    for c in (criteria(db, it) or {"criteria": []})["criteria"] + [u for u in uncovered(db, it)]:
        file, path = c["value"].split(":", 1)
        try:
            v = lookup(docs[file], path)
            out.append({**c, "measured": v, "shown": format_value(v, c.get("fmt")), "result": "pass" if judge(c, v) else "fail"})
        except (KeyError, IndexError, TypeError):
            out.append({**c, "measured": None, "shown": None, "result": "not run"})
    for m in measures(db, it):
        file, path = m["value"].split(":", 1)
        try:
            v = lookup(docs[file], path)
            out.append({**m, "measured": v, "shown": format_value(v, m.get("fmt")), "result": "measure"})
        except (KeyError, IndexError, TypeError):
            out.append({**m, "measured": None, "shown": None, "result": "not run"})
    return out


def best(values, better):
    """Indices of the best of `values` (numbers or None) by `better`, "lower" or "higher"; none when they are all equal."""
    nums = [v for v in values if isinstance(v, (int, float)) and not isinstance(v, bool)]
    if not better or len(set(nums)) < 2:
        return set()
    top = (min if better == "lower" else max)(nums)
    return {i for i, v in enumerate(values) if v == top}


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
    """Faults that were run and are no longer in the workflow: their names."""
    doc = workflow_doc(db, it)
    listed = {f["name"] for f in doc.get("faults", []) + requirements_doc(it["project_id"], it["part_id"]).get("faults", [])} if doc else None
    return [] if listed is None else [t["name"] for t in trials(db, it, "fault") if t["name"] not in listed]


@audited
def faults(db, it, removed=False):
    """Each deliberate fault of the workflow (or, with `removed`, each that was taken out of it) with what each criterion it should fail gave: [{"name", "criterion", "shown", "caught", "stopped", "stale", "now"}].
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
    doc = workflow_doc(db, it) or {}
    order = {f["name"]: i for i, f in enumerate(doc.get("faults", []) + requirements_doc(it["project_id"], it["part_id"]).get("faults", []))}
    return sorted(out, key=lambda f: order.get(f["name"], len(order)))  # in the workflow's order, which runs at once do not keep


@once
def never_failed(db, it):
    """Criteria that no run and no deliberate fault has made fail, so nothing shows that their check can."""
    seen = {f["criterion"] for f in faults(db, it) if f["caught"] and not f["stale"]} | \
           {h["id"] for h in history(db, it) if any(r["result"] == "fail" for r in h["runs"])}
    return [r["id"] for r in evaluate(db, it) if r["measured"] is not None and r["id"] not in seen]


def named_views(db, it):
    """The pictures an iteration should show of its assembly: the part's own subassembly ("views" in its cases/workflow.json),
    then the whole craft ("views" in the project's requirements file; only on the assembly tree's root, pictures_craft), each [{"path", "caption", "part"}]. A path may hold
    `*` to name every file that matches (each flight's animation), and "min" says how many must match (default 1)."""
    workflow = workflow_doc(db, it) or {}
    return [{**v, "part": True} for v in workflow.get("views", [])] + \
        ([{**v, "part": False} for v in requirements_doc(it["project_id"]).get("views", [])] if pictures_craft(it) else [])


def pictures_craft(it):
    """Whether the iteration's report shows the craft-wide views: they picture the whole craft, so they belong to the root of the
    craft's assembly tree (the workflows' children), and to every part of a craft without one. A part below the root links up to it instead."""
    tree = assembly(it["project_id"])
    return not tree or it["part_id"] == next(iter(tree))


def _matches(db, it, v):
    """The files of the iteration that the named view `v` shows: its path, or every path its `*` pattern matches."""
    if "*" not in v["path"]:
        return [v["path"]] if file_row(db, it, v["path"]) else []
    rows = db.execute("SELECT path FROM file WHERE iteration_id=? ORDER BY path", (it["id"],)).fetchall()
    return [r["path"] for r in rows if fnmatch.fnmatchcase(r["path"], v["path"])]


def views(db, it):
    """The named views (named_views) that this iteration has, in that order, a pattern's matches one by one. Every iteration
    that runs the craft checks draws the craft's; a part's workflow draws its own. The report shows them first."""
    return [{**v, "path": f, "caption": v["caption"] + (f": {Path(f).stem.replace('-', ' ')}" if "*" in v["path"] else "")}
            for v in named_views(db, it) for f in _matches(db, it, v)]


TRIAL_KINDS = ("try", "fault", "range", "impact")  # a variant, a deliberate fault, an estimate's end, the checks as locked


def view_problems(db, it):
    """Views out of date, and, once the iteration has results, every named view it lacks: a complete report shows them all."""
    named = named_views(db, it)
    if not named or not db.execute("SELECT 1 FROM file WHERE iteration_id=? AND path LIKE 'results/%' LIMIT 1", (it["id"],)).fetchone():
        return []
    out = [f"view {v['path']} is out of date: {'; '.join(why)}. Run the checks again" for v in views(db, it)
           if (why := outdated(db, it, v["path"] + ".json")) and why != [UNNAMED]]
    for v in named:
        got, least = len(_matches(db, it, v)), v.get("min", 1)
        if got < least:
            what, how = ("the part's subassembly", "run the workflow") if v["part"] else ("the assembly", "run the craft checks")
            out.append(f"the report lacks a view of {what}: {v['path']} ({v['caption']}), {got} of {least}: {how}")
    return out


@audited
def completeness(db, it):
    """The elements of a complete report and whether this iteration has each, [(name, done)]: the four fields of the summary,
    locked criteria, a current result for each criterion, deliberate faults run and all caught, estimates run at their
    ranges' ends, each author block and view the project names (block_problems, view_problems), and an answer to each item
    left for it. A rough measure of how far the iteration has got, for the part's page; `report check` is the full test."""
    meta = json.loads(it["meta"])
    out = [(f"summary's {k}", bool(meta.get(k))) for k in ("title", "subject", "prepared_by", "summary")]
    c = db.execute("SELECT locked_at FROM criteria WHERE iteration_id=?", (it["id"],)).fetchone()
    out.append(("criteria locked", bool(c and c["locked_at"])))
    out += [(f"{r['id']} result", r["result"] in ("pass", "fail")) for r in evaluate(db, it)]
    fs = faults(db, it)
    out.append(("faults caught", bool(fs) and all(f["caught"] and not f["stale"] for f in fs)))
    out.append(("ranges run", bool(trials(db, it, "range"))))
    lacking = set(block_problems(db, it))
    need = requirements_doc(it["project_id"]).get("report", {}).get("blocks", [])
    out += [(f"{b['type']} block" + (f" {b['heading']}" if b.get("heading") else ""), not any(
        f"lacks a {b['type']} block" + (f' headed "{b["heading"]}"' if b.get("heading") else "") in x for x in lacking)) for b in need]
    out += [(f"view {v['path']}", len(_matches(db, it, v)) >= v.get("min", 1)) for v in named_views(db, it)]
    said = {i["from"] for i in open_items(db, it) if "from" in i}
    out += [(f"answer to {i['id']}", i["id"] in said) for i in items_left(db, it)]
    return out


# what a report lacks, by kind: (clause for one, clause for n)
MISSING = {"summary": ("a summary field", "{n} summary fields"), "criteria_unlocked": ("criteria not locked", "criteria not locked"),
           "result_out_of_date": ("a result out of date", "{n} results out of date"), "result_missing": ("a result not run", "{n} results not run"),
           "faults": ("faults not all caught on this design", "faults not all caught on this design"), "ranges": ("ranges not run", "ranges not run"),
           "block": ("a report block", "{n} report blocks"), "view": ("a view", "{n} views"), "answer": ("an answer to an item left", "{n} answers to items left")}


def report_progress(db, it):
    """{"have", "need", "missing": {kind: n}} of a complete report (completeness), each missing element by its kind (MISSING)."""
    els = completeness(db, it)
    res = {f"{r['id']} result": r["result"] for r in evaluate(db, it)}
    kinds = {}
    for name, done in els:
        if done:
            continue
        k = ("summary" if name.startswith("summary's") else "criteria_unlocked" if name == "criteria locked"
             else ("result_out_of_date" if res.get(name) == "out of date" else "result_missing") if name in res
             else "faults" if name == "faults caught" else "ranges" if name == "ranges run" else "view" if name.startswith("view ")
             else "answer" if name.startswith("answer to") else "block")
        kinds[k] = kinds.get(k, 0) + 1
    return {"have": sum(d for _, d in els), "need": len(els), "missing": kinds}


def missing_clause(kind, n):
    one, many = MISSING[kind]
    return (one if n == 1 else many).format(n=n)


def block_problems(db, it):
    """Author blocks a complete report must have ("report": {"blocks": [{"type", "heading"?}]} in the project's requirements
    file): each is matched by a block of that type, and of that heading when one is given (case ignored)."""
    have = [(b["type"], str(json.loads(b["body"]).get("heading", "")).strip().lower()) for b in blocks(db, it)]
    out = []
    for need in requirements_doc(it["project_id"]).get("report", {}).get("blocks", []):
        h = need.get("heading", "").strip().lower()
        if not any(t == need["type"] and (not h or bh == h) for t, bh in have):
            headed = f' headed "{need["heading"]}"' if h else ""
            out.append(f"the report lacks a {need['type']} block{headed}" + (f": {need['why']}" if need.get("why") else ""))
    return out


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
    return name.removeprefix(_workspace_rel(str(ROOT), it["project_id"], it["part_id"], it["number"]) + "/")


@functools.lru_cache(maxsize=256)
def _workspace_rel(root, project, part, number):
    return rel(Path(root) / "work" / project / part / str(number))


@functools.lru_cache(maxsize=1024)
def object_text(h):
    """Text of a stored file, or None when it was not kept."""
    p = object_path(h) if h else None
    return p.read_text(errors="replace") if p and p.exists() else None


KEEPING = {f"report/{n}.py" for n in RECORD_KEEPING}


def inputs_of(doc):
    """A result's inputs, but for the record-keeping modules (common.RECORD_KEEPING), which no result is made from: a sidecar
    written before one joined that list still names it."""
    d = doc.get("inputs") if isinstance(doc, dict) else None
    return {k: h for k, h in d.items() if isinstance(h, str) and k not in KEEPING} if isinstance(d, dict) else {}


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
            if v is None or not made or made < c["locked_at"] or (made, v) == when:   # null: the check measured nothing, no run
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


def check_changes(db, it, root=None):
    """{path: [names]} of the check rules that differ, in the files of the repository (or the copy at `root`) as they are now,
    from the files as they were when the criteria were locked. A file that declares CHECK_RULES counts only those names."""
    c = db.execute("SELECT locked_at FROM criteria WHERE iteration_id=?", (it["id"],)).fetchone()
    if c is None or not c["locked_at"]:
        return {}
    root, out = Path(root or REPO), {}
    for r in db.execute("SELECT * FROM locked_source WHERE iteration_id=? ORDER BY path", (it["id"],)):
        k, f = r["path"], Path(root or REPO) / r["path"]
        if not k.endswith(".py") or not f.is_file() or sha(f) == r["sha256"] or (a := object_text(r["sha256"])) is None:
            continue
        b = f.read_text(errors="replace")
        only = next((x for x in (sources.declared(b), sources.declared(a)) if x is not None), None)
        names = sources.changed_names(sources.rules(k, a, only), sources.rules(k, b, only))
        if sources.declared(a) is not None and sources.declared(a) != sources.declared(b):
            names.append("CHECK_RULES")
        if names:
            out[k] = names
    return out


def locked_checks(db, it, root=None):
    """{path: text} of the changed check files with only their check rules put back as locked, the design as it is now."""
    root, out = Path(root or REPO), {}
    locked = {r["path"]: r["sha256"] for r in db.execute("SELECT * FROM locked_source WHERE iteration_id=?", (it["id"],))}
    for k, names in check_changes(db, it, root).items():
        old, now_ = object_text(locked[k]), (root / k).read_text(errors="replace")
        out[k] = old if sources.declared(old) is None and sources.declared(now_) is None else \
            sources.revert(now_, old, [n for n in names if n != "CHECK_RULES"] + (["CHECK_RULES"] if "CHECK_RULES" in names else []))
    return out


def check_reason(db, it, path):
    """The note that gives the reason for the check file `path` as it is now, or None."""
    h = sha(REPO / path) if (REPO / path).is_file() else None
    for r in db.execute("SELECT doc FROM review WHERE iteration_id=? ORDER BY id DESC", (it["id"],)):
        d = json.loads(r["doc"] or "{}")
        if h and (d.get("checks") or {}).get(path) == h:
            return d
    return None


@once
def impact(db, it):
    """What the changes to the checks since locking did, from the newest impact trial (`tool impact`): {"changes", "moved":
    [(id, as locked, now)], "same": [ids], "stale": reason or None}, or None when there are no changes or no such trial."""
    changes = check_changes(db, it)
    t = (trials(db, it, "impact") or [None])[-1]
    if not changes or t is None:
        return None
    ran = json.loads(t["note"] or "{}")
    stale = None
    if ran.get("changes") != changes or ran.get("sha") != {k: sha(REPO / k) for k in changes}:
        stale = "the checks changed again since it ran"
    else:
        srcs = {r["path"]: r["sha256"] for r in db.execute("SELECT * FROM trial_source WHERE trial_id=?", (t["id"],))}
        read = trial_reads(db, t)
        moved_files = [k for k, h in srcs.items() if k not in changes and (REPO / k).is_file() and not same_meaning(k, h, REPO / k) and counted(read, k)]
        if moved_files:
            stale = f"the design changed since it ran ({', '.join(moved_files[:3])})"
    now_rows = {r["id"]: r for r in evaluate(db, it)}
    moved, same = [], []
    for r in trial_rows(db, it, t):
        n = now_rows.get(r["id"])
        if n is None or r["result"] == "not run" or n.get("measured") is None:
            continue
        shown = format_value(n["measured"], n.get("fmt"))
        (moved.append((r["id"], r["shown"], shown)) if r["shown"] != shown else same.append(r["id"]))
    return {"changes": changes, "moved": moved, "same": same, "stale": stale, "failed": t["failed_step"]}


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


@audited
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
    elif not frozen(db, it) and (lost := unlisted_estimates(db, it)):
        errs.append(f"estimates of {address(parent(db, it))} that the assumptions do not mention: {'; '.join(lost)}. List each again, "
                    'as an "estimate", as "measured", or as "dropped" with the reason in "source"')
    known = {i["id"] for i in items_left(db, it)}
    for i in open_items(db, it):
        if "from" in i:
            if i["from"] not in known:
                errs.append(f"{i['id']}: answers {i['from']}, which is not an item left for this iteration")
            if i.get("status") not in ANSWERS or not str(i.get("how", "")).strip():
                errs.append(f"{i['id']}: an answer needs a status, one of {', '.join(ANSWERS)}, and \"how\"")
        elif i.get("kind") not in OPEN_KINDS or not str(i.get("text", "")).strip() or (i.get("kind") == "owed") != bool(i.get("part")):
            errs.append(f"{i['id']}: a new item needs a kind, one of {', '.join(OPEN_KINDS)}, and \"text\"; an owed one, and only it, the part (PROJECT/PART)")
    if not frozen(db, it) and (lost := unanswered(db, it)):
        errs.append("items left for this iteration that its open blocks do not answer: " + "; ".join(f"{i['id']} ({i.get('kind')}: {i.get('text')})" for i in lost)
                    + '. Answer each in an open block: {"from": ID, "status": "checked" | "carried" | "dropped", "how": ...}')
    if not frozen(db, it):
        errs += figure_problems(db, it) + view_problems(db, it) + block_problems(db, it)
        errs += aero_problems(db, it) + unattached(db, it)
        errs += [f"built a different {d.split('/')[1]} from the {d} it records using: {', '.join(fs)} differ. Record the part "
                 "iteration that holds this design (open one if none does), or build from the one recorded"
                 for d, fs in built_differently(db, it).items()]
        errs += [f"fault test \"{f['name']}\" was not caught: {f['criterion']} gave {f['shown'] or 'no result'}, limit {f['limit']}. The check cannot be "
                 "trusted until it fails" for f in faults(db, it) if not f["caught"]]
    if not frozen(db, it):
        errs += [f"not finished: {w}" for w in warnings(db, it) if for_agent(w)]
    missing = {"title", "subject", "prepared_by", "summary"} - set(json.loads(it["meta"]))
    if missing:
        errs.append(f"report needs {sorted(missing)}: run `tool iter meta`")
    return errs


class Note(str):
    """A warning: its text, and its category (`cat`, a key of CATEGORIES), which says who acts on it and how to count it."""
    def __new__(cls, cat, text):
        n = super().__new__(cls, text)
        n.cat = cat
        return n

    def __reduce__(self):
        return (Note, (self.cat, str(self)))


# category: (audience, clause for one, clause for n). audience: "person" (before you decide), "agent" (not finished, the agent's
# own work), "audit" (detail that goes with the checks, not the decision).
CATEGORIES = {
    "abandoned_dep": ("person", "uses a part a person abandoned", "uses {n} parts a person abandoned"),
    "newer_part": ("agent", "a part has a newer iteration", "{n} parts have newer iterations"),
    "requirement_unchecked": ("agent", "a craft requirement is not a criterion", "{n} craft requirements are not criteria"),
    "requirement_explained": ("person", "a craft requirement is left out, with a reason", "{n} craft requirements left out, with reasons"),
    "requirement_met": ("person", "a requirement is met outside the criteria", "{n} requirements met outside the criteria"),
    "start_failed": ("person", "the starting design failed a requirement", "the starting design failed {n} requirements"),
    "checks_differ": ("audit", "checks differ from a part used", "checks differ from {n} parts used"),
    "fault_stale_check": ("agent", "a fault ran on an older check", "{n} faults ran on older checks"),
    "faults_earlier_design": ("agent", "re-run faults on this design", "re-run faults on this design"),
    "fault_removed": ("person", "a fault was removed after it missed", "{n} faults removed after they missed"),
    "never_failed": ("agent", "checks never shown to fail", "checks never shown to fail"),
    "estimate_overturns": ("person", "an estimate could overturn a result", "{n} estimates could overturn results"),
    "estimates_together": ("person", "estimates together could overturn a result", "estimates together could overturn {n} results"),
    "ranges_untested": ("agent", "run ranges on this design", "run ranges on this design"),
    "estimate_unreached": ("person", "an estimate's range reaches no step", "{n} estimate ranges reach no step"),
    "estimate_stops": ("person", "the workflow stops at an estimate's end", "the workflow stops at {n} estimate ends"),
    "estimate_unranged": ("person", "estimates without a tested range", "estimates without a tested range"),
    "estimate_error": ("person", "the estimates could not be read", "the estimates could not be read"),
    "no_snapshot": ("agent", "no source snapshot", "no source snapshot"),
    "results_out_of_date": ("agent", "results out of date", "{n} result files out of date"),
    "result_unprovable": ("agent", "a result names no inputs", "{n} results name no inputs"),
    "checks_changed_unknown": ("agent", "checks changed since locking: run impact", "checks changed since locking: run impact"),
    "checks_changed": ("person", "checks changed since locking", "checks changed since locking"),
    "check_no_reason": ("agent", "a changed check has no reason", "{n} changed checks have no reason"),
    "check_moved": ("person", "a check changed and moved a result", "checks changed and moved {n} results"),
    "change_unrecorded": ("person", "a result went to pass with no record of why", "{n} results went to pass with no record of why"),
    "limit_relaxed": ("person", "a limit was relaxed", "{n} limits relaxed"),
    "criterion_dropped": ("agent", "a parent's criterion dropped without reason", "{n} parent's criteria dropped without reason"),
    "other": ("person", "another note", "{n} other notes"),
}


def clause(cat, n):
    """The terse clause for `n` notes of category `cat`."""
    _, one, many = CATEGORIES.get(cat, CATEGORIES["other"])
    return (one if n == 1 else many).format(n=n)


def category(note):
    return getattr(note, "cat", "other")


def _out_of_date(rows):
    """One line per result file, naming the criteria that use it and why it is out of date."""
    by = {}
    for r in rows:
        by.setdefault((r["value"].split(":", 1)[0], tuple(r["outdated"])), []).append(r["id"])
    return [Note("result_unprovable" if why == (UNNAMED,) else "results_out_of_date", f"{', '.join(ids)}: {file} " + (
                "cannot be checked: " + UNNAMED + "; write it with evidence.write()" if why == (UNNAMED,)
                else f"is out of date: {'; '.join(why)}. Run it again"))
            for (file, why), ids in by.items()]


AGENT = ("`tool ranges", "`tool faults", "`tool impact", "`tool note add", "Run it again", "`tool iter snapshot", "`tool criteria drop", "`tool dep add")


def for_agent(note):
    """True when the note names work the agent can do itself, so it is not for a person to decide: by its category, or for a
    plain string by the commands it names."""
    if hasattr(note, "cat"):
        return CATEGORIES.get(note.cat, CATEGORIES["other"])[0] == "agent"
    return any(m in note for m in AGENT)


def _pins(db, a, b):
    """True when iteration `a` records using `b`, in any role."""
    return db.execute("SELECT 1 FROM dependency WHERE iteration_id=? AND on_id=?", (a["id"], b["id"])).fetchone() is not None


@audited
def warnings(db, it):
    """What a reviewer should know but that does not block a report."""
    out = []
    if not frozen(db, it):
        out += [Note("abandoned_dep", f"depends on {d['iteration']}, which a person marked abandoned") for d in dependencies(db, it) if abandoned(db, find(db, d["iteration"]))]
        used = {d["iteration"] for d in dependencies(db, it)}
        for d in dependencies(db, it):
            p, q, n = d["iteration"].split("/")
            if d["role"] == "context" and (m := newest(db, p, q)) and _pins(db, find(db, f"{p}/{q}/{m}"), it):
                continue    # the newer sibling is built against this one: the two were made as one set, for one assembly
            if (m := newest(db, p, q)) and m > int(n) and f"{p}/{q}/{m}" not in used:
                out.append(Note("newer_part", f"depends on {d['iteration']}, but {p}/{q}/{m} is newer: `tool dep add {address(it)} {p}/{q}/{m}` if the design uses it"))
    fine = {}  # requirements that pass and whose absence is explained, by reason
    for r in uncovered(db, it):
        if r["result"] == "pass" and r["reason"]:
            fine.setdefault(r["reason"], []).append(r["id"])
            continue
        is_now = "has no result" if r["measured"] is None else f"gives {format_value(r['measured'], r.get('fmt'))} ({r['result']})"
        out.append(Note("requirement_explained" if r["reason"] else "requirement_unchecked",
                        f"craft requirement {r['id']} is not a criterion here: {r['text']} ({r['limit_text']}); it {is_now}. "
                        + (f"Reason: {r['reason']}" if r["reason"] else f"`tool criteria drop {address(it)} {r['id']} REASON`")))
    out += [Note("requirement_met", f"{', '.join(ids)}: met, but not among the criteria. Reason: {why}") for why, ids in fine.items()]
    out += [Note("start_failed", f"the design failed craft requirement {r['id']} when work on this iteration began: {r['text']} {r['shown']} ({r['limit_text']})")
            for r in starting_point(db, it) if r["result"] == "fail"]
    for base in builds_on(db, it):
        by = {}
        for r in rule_changes(db, it, base):
            by.setdefault(r["file"], []).append(r["name"])
        if by:
            out.append(Note("checks_differ", f"the checks differ from those of {address(base)}: " + "; ".join(f"{f}{_names(n, 3)}" for f, n in by.items())))
    out += [Note("fault_stale_check", f"fault test \"{f['name']}\" ran on another version of the check than the results: {'; '.join(f['stale'])}. `tool faults {address(it)}`") for f in faults(db, it) if f["stale"]]
    older = list(dict.fromkeys(f["name"] for f in faults(db, it) if f["design"] and not f["stale"]))
    if older and not frozen(db, it):
        out.append(Note("faults_earlier_design", f"{len(older)} fault test{'s' * (len(older) > 1)} ran on an earlier state of the design; before a review, run them all on this one: `tool faults {address(it)} --again`"))
    missed = {}
    for f in faults(db, it, removed=True):
        if not f["caught"]:
            missed.setdefault(f["name"], []).append(f)
    out += [Note("fault_removed", f"fault test \"{n}\" was taken out of the workflow after {', '.join(f['criterion'] for f in fs)} did not catch it (gave "
                 f"{', '.join(f['shown'] or 'no result' for f in fs)})") for n, fs in missed.items()]
    if (never := never_failed(db, it)) and not frozen(db, it):
        out.append(Note("never_failed", f"nothing shows that {len(never)} checks can fail{_names(never, 6)}: no run or fault test has made them. `tool faults {address(it)}`"))
    import estimates
    try:
        out = estimates.notes(db, it) + out  # first: they say how far the verdict holds
    except ValueError as e:
        out.append(Note("estimate_error", str(e)))
    src = {r["path"]: r["sha256"] for r in source_rows(db, it)}
    if not src:
        out.append(Note("no_snapshot", "no source snapshot: run `tool iter snapshot`"))
    out += _out_of_date(r for r in evaluate(db, it) if r.get("outdated") and r["result"] != "out of date")
    moved = {}  # one line per change of the checks, naming the criteria it reached
    for h in history(db, it):
        for before, after in moved_by_check(h):
            since = f"after it gave {before['shown']} ({before['result']})" if before else "between locking and the first run"
            key = ("; ".join(after["checks"]), since if before else "")
            moved.setdefault(key, []).append((h["id"], after, since))
    imp = None
    if not frozen(db, it) and (changed := check_changes(db, it)):
        what = "; ".join(f"{k}{_names(v)}" for k, v in changed.items())
        imp = impact(db, it)
        if imp is None or imp["stale"]:
            out.append(Note("checks_changed_unknown", f"the checks changed since locking: {what}. Which criteria that reaches is not known"
                            f"{' (' + imp['stale'] + ')' if imp else ''}: `tool impact {address(it)}`"))
            imp = None
        else:
            mv = ", ".join(f"{i} ({a} as locked, {b} now)" for i, a, b in imp["moved"][:6]) + \
                (f" and {len(imp['moved']) - 6} more" if len(imp["moved"]) > 6 else "")
            failed = f" As locked, the workflow fails at `{imp['failed']}`, so the criteria after it cannot be compared." if imp.get("failed") else ""
            out.append(Note("checks_changed", f"the checks changed since locking: {what}.{failed} Run as locked, " +
                            (f"it moves {mv}; the other {len(imp['same'])} criteria are the same" if imp["moved"] else
                             f"no criterion moves ({len(imp['same'])} the same)")))
        out += [Note("check_no_reason", f"{k} changed since locking with no reason given: `tool note add {address(it)} --agent --check {k} <<< WHY`")
                for k in changed if not check_reason(db, it, k)]
    for (checks, _), hs in moved.items():
        res = [a["result"] for _, a, _ in hs]
        if imp is not None and len(hs) > 1:
            continue  # the impact run above says which of them the change reached
        if len(hs) == 1:
            i, a, since = hs[0]
            out.append(Note("check_moved", f"{i}: the check changed {since}; it then gave {a['shown']} ({a['result']}): {checks}"))
        else:
            tally = ", ".join(f"{res.count(r)} {r}" for r in dict.fromkeys(res))
            out.append(Note("check_moved", f"the checks changed {hs[0][2]}: {checks}. {len(hs)} criteria may depend on it{_names([i for i, _, _ in hs], 6)}; "
                            f"rerun with the change, they gave {tally}"))
        for before, after in zip(h["runs"], h["runs"][1:]):
            if before["result"] == "fail" and after["result"] == "pass" and after["checks"] is None:
                out.append(Note("change_unrecorded", f"{h['id']} went from {before['shown']} (fail) to {after['shown']} (pass), and the runs do not record whether the check changed"))
    base = parent(db, it)
    if base:
        out += [Note("limit_relaxed", f"{m['id']}: limit relaxed from {m['base_limit']} to {m['limit']} since {address(base)}")
                for m in compare(db, it, base)["metrics"] if m["relaxed"]]
        out += [Note("criterion_dropped", f"{c['id']} of {address(base)} is no longer checked and no reason is given: {c['text']} ({c['limit_text']}). "
                     f"`tool criteria drop {address(it)} {c['id']} REASON`") for c in unchecked(db, it) if not c["reason"]]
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
            "items_left": [{k: i.get(k) for k in ("id", "kind", "text", "part")} for i in unanswered(db, it)],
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
    """Notes on the iteration, newest first: {"kind": "human" | "agent", "text", "abandoned", "created", "reviewer"?}. A person
    goes on by asking for the next iteration, so a note decides nothing; only "abandoned" (or a decision from before notes,
    "reject") keeps the iteration from being a default parent. Older records' decision and comments are folded into the text."""
    out = []
    for r in db.execute("SELECT * FROM review WHERE iteration_id=? ORDER BY id DESC", (it["id"],)):
        if kind not in (None, r["reviewer_kind"]):
            continue
        doc = json.loads(r["doc"])
        old = [r["decision"]] if r["decision"] not in (None, "abandoned") else []
        text = " ".join(str(x) for x in [doc.get("text"), *old, doc.get("criteria_comment"), doc.get("changes")] if x)
        out.append({"kind": r["reviewer_kind"], "text": text, "abandoned": r["decision"] in ("abandoned", "reject"),
                    "created": r["created"], **({"reviewer": doc["reviewer"]} if doc.get("reviewer") else {})})
    return out


def abandoned(db, it):
    """True when a person marked the iteration abandoned: a dead end that the next iteration should not follow by default."""
    return any(r["abandoned"] for r in reviews(db, it, "human"))


CLOSED = ("measured", "dropped")  # an assumption that the next iteration need not settle


def assumptions(db, it):
    return [a for b in blocks(db, it) if b["type"] == "assumptions" for a in json.loads(b["body"]).get("items", [])]


OPEN_KINDS = ("not checked", "next", "owed")    # what an iteration leaves open: unchecked, the next step, work for another part
ANSWERS = ("checked", "carried", "dropped")     # how a later iteration answers one; "carried" keeps it open


def open_items(db, it):
    """The items of this iteration's open blocks, each with its id "PROJECT/PART/N#k" (k counts from 1 over all its open blocks).
    An item is new ({"kind", "text"}, and "part" for kind owed) or answers one left before ({"from": id, "status": one of ANSWERS,
    "how"}); an answer marked carried is open again, for this iteration's children."""
    out = [i for b in blocks(db, it) if b["type"] == "open" for i in json.loads(b["body"]).get("items", [])]
    return [{**i, "id": f"{address(it)}#{k}"} for k, i in enumerate(out, 1)]


def still_open(item):
    return "from" not in item or item.get("status") == "carried"


def owed_to(db, it):
    """Items that iterations of other parts owe this one's part, not yet checked or dropped by any iteration of it."""
    me = f"{it['project_id']}/{it['part_id']}"
    rows = db.execute("SELECT * FROM iteration WHERE project_id=? AND part_id != ?", (it["project_id"], it["part_id"])).fetchall()
    owed = [i for r in rows for i in open_items(db, r) if i.get("kind") == "owed" and i.get("part") == me and "from" not in i]
    mine = db.execute("SELECT * FROM iteration WHERE project_id=? AND part_id=? AND id != ?", (it["project_id"], it["part_id"], it["id"])).fetchall()
    shut = {i["from"] for r in mine for i in open_items(db, r) if "from" in i and i.get("status") != "carried"}
    return [i for i in owed if i["id"] not in shut]


def origin(db, item_id, seen=None):
    """The item an answer finally answers, followed back through carried answers: {"kind", "text", "part"?, "raised" (the
    iteration that raised it), "carried" (how many iterations carried it)}; None if the chain is broken."""
    seen = seen or set()
    if item_id in seen or "#" not in item_id:
        return None
    seen.add(item_id)
    ref, k = item_id.rsplit("#", 1)
    try:
        items = open_items(db, find(db, ref))
        i = items[int(k) - 1]
    except (KeyError, ValueError, IndexError):
        return None
    if "from" not in i:
        return {"kind": i.get("kind"), "text": i.get("text"), "part": i.get("part"), "raised": ref, "carried": 0}
    up = origin(db, i["from"], seen)
    return up and {**up, "carried": up["carried"] + (i.get("status") == "carried")}


def items_left(db, it):
    """What this iteration must answer: its parent's open items (other than those owed to other parts) and items owed to its part.
    A carried answer comes with the kind and text of the item it carries (origin)."""
    up = parent(db, it)
    mine = [i for i in open_items(db, up) if still_open(i) and i.get("kind") != "owed"] if up else []
    out = []
    for i in mine + owed_to(db, it):
        o = origin(db, i["id"]) if "from" in i else None
        out.append({**i, "kind": o["kind"], "text": o["text"], "raised": o["raised"]} if o else i)
    return out


def unanswered(db, it):
    said = {i["from"] for i in open_items(db, it) if "from" in i}
    return [i for i in items_left(db, it) if i["id"] not in said]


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

@once
def source_rows(db, it):
    return db.execute("SELECT * FROM source WHERE iteration_id=? ORDER BY path", (it["id"],)).fetchall()


def source_text(db, it):
    return {r["path"]: object_path(r["sha256"]).read_text(errors="replace") for r in source_rows(db, it)}


def frozen(db, it):
    """True once the snapshot is history: another iteration follows or uses it, or a person marked it abandoned. A sibling's
    "context" pin (pin_tree) is not a use: parts opened together are pinned to each other while each is still being made; nor is an
    open assembly's "child-open" pin (attach), which becomes "child" when the assembly locks."""
    return abandoned(db, it) or db.execute("""SELECT 1 FROM iteration WHERE parent_id=?
                                              UNION SELECT 1 FROM dependency WHERE on_id=? AND COALESCE(role, '') NOT IN ('context', 'child-open')""",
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
    """Number of the part's newest iteration that no person marked abandoned, or None."""
    return next((r["number"] for r in db.execute("""SELECT * FROM iteration WHERE project_id=? AND part_id=?
                                                    ORDER BY number DESC""", (project, part)).fetchall()
                 if not abandoned(db, r)), None)


def new_iteration(db, project, part, parent=None, source=None, source_format=None, root=False, made_for=None):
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
        used = db.execute("""SELECT i.project_id, i.part_id, i.number, d.role FROM dependency d JOIN iteration i ON i.id=d.on_id
                             WHERE d.iteration_id=? AND NOT (i.project_id=? AND i.part_id=?)""", (up["id"], project, part)).fetchall()
        with db:  # each part used, at its newest iteration: the parent's may be out of date (references to this part's own are not parts used)
            for u in used:
                on = find(db, f"{u['project_id']}/{u['part_id']}/{newest(db, u['project_id'], u['part_id']) or u['number']}")
                db.execute("INSERT OR IGNORE INTO dependency (iteration_id, on_id, role, created) VALUES (?,?,?,?)", (it["id"], on["id"], u["role"], now()))
        files = {f["path"]: f["sha256"] for f in db.execute("SELECT path, sha256 FROM file WHERE iteration_id=? AND path LIKE 'cases/%'", (up["id"],))}
        if (old := files.pop(f"cases/{OLD_WORKFLOW}", None)):
            files.setdefault(f"cases/{WORKFLOW}", old)     # carried over under today's name
        for path, digest in files.items():
            if path == f"cases/{WORKFLOW}" or path.endswith(".py"):  # the workflow and its scripts carry over
                (workspace(it) / path).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(object_path(digest), workspace(it) / path)
    pin_tree(db, it)
    if made_for is not None:   # last: its pins override the parent's copied ones and pin_tree's newest
        attach(db, it, made_for)
        it = find(db, address(it))
    c, reqs = (criteria(db, up) if up else None), requirements(db, it)
    if c or reqs:
        listed = with_requirements(reqs, c["criteria"] if c else [])
        set_criteria(db, it, json.dumps({**(c or {}), "intent": "", "hypothesis": "", "criteria": listed}, indent=1, ensure_ascii=False))
    workspace(it).mkdir(parents=True, exist_ok=True)
    return it


def aero_problems(db, it):
    """An aerodynamic part ("aero": true in its workflow) is analysed with OpenFOAM in its own iteration: its workflow needs a step
    running it (catalogue.foam_steps) and a criterion reading a file that step writes."""
    import catalogue
    workflow = workflow_doc(db, it) or {}
    if not workflow.get("aero"):
        return []
    steps = catalogue.foam_steps(workflow)
    if not steps:
        return ["an aerodynamic part (\"aero\": true in its workflow) needs an OpenFOAM analysis in its workflow: a step running sim/foam.py, "
                "sim/flow3d.py or sim/run.py, and a criterion on its result (flights run only on the whole craft)"]
    read = {c["value"].split(":", 1)[0] for c in (criteria(db, it) or {"criteria": []})["criteria"] if c.get("value")}
    if not any(f in s for f in read for s in steps):
        return ["no criterion reads a result of the OpenFOAM analysis this aerodynamic part's workflow runs: " + "; ".join(steps)]
    return []


def pin_tree(db, it):
    """Pin, as dependencies at their newest iterations, the parts this iteration is built with but does not own: the parts its
    folder's workflow names as "children" (role "child"), and, below the root, every other part of the craft but those above it
    (role "context": a part's iteration runs with its siblings as they are pinned). A pin replaces any other iteration of that part
    the parent used. Fixed with the criteria, like every dependency; `tool dep add` changes one before."""
    import catalogue
    p, q = it["project_id"], it["part_id"]
    tree = assembly(p)
    if not tree:
        return
    up = dict(catalogue.tree_parts(tree)).get(q)
    kids = part_workflows(p).get(q, {}).get("children", [])
    others = [k for k, _ in catalogue.tree_parts(tree) if k != q and k not in (up or ()) and k not in kids] if up else []
    with db:
        for k, role in [(k, "child") for k in kids] + [(k, "context") for k in others]:
            n = newest(db, p, k)
            if n is None:
                continue
            on = find(db, f"{p}/{k}/{n}")
            db.execute("""DELETE FROM dependency WHERE iteration_id=? AND on_id IN
                          (SELECT id FROM iteration WHERE project_id=? AND part_id=?)""", (it["id"], p, k))
            db.execute("INSERT INTO dependency (iteration_id, on_id, role, created) VALUES (?,?,?,?)", (it["id"], on["id"], role, now()))


def locked(db, it):
    return bool((r := db.execute("SELECT locked_at FROM criteria WHERE iteration_id=?", (it["id"],)).fetchone()) and r["locked_at"])


def open_assembly(db, project):
    """The one unlocked iteration of the project's root part, or None (none, or more than one)."""
    root = root_part(project)
    if not root:
        return None
    rows = [r for r in db.execute("SELECT * FROM iteration WHERE project_id=? AND part_id=?", (project, root)) if not locked(db, r)]
    return rows[0] if len(rows) == 1 else None


def made_for(db, assembly):
    """{part: newest iteration made for `assembly`}."""
    out = {}
    for r in db.execute("SELECT * FROM iteration WHERE made_for=? ORDER BY number", (assembly["id"],)):
        out[r["part_id"]] = r
    return out


def _repin(db, holder, on, role):
    db.execute("""DELETE FROM dependency WHERE iteration_id=? AND on_id IN
                  (SELECT id FROM iteration WHERE project_id=? AND part_id=?)""", (holder["id"], on["project_id"], on["part_id"]))
    db.execute("INSERT INTO dependency (iteration_id, on_id, role, created) VALUES (?,?,?,?)", (holder["id"], on["id"], role, now()))


def attach(db, child, asm):
    """Record that `child` is made for the assembly iteration `assembly` (an iteration of a part above it), and pin it there:
    the part above the child (the assembly, or that part's iteration made for the same assembly) pins it as "child-open", which
    does not freeze it; the child pins the assembly's set (its own children and its siblings made for the assembly); and every
    unlocked sibling made for the assembly re-pins this one. Refused once the assembly or the holder is locked, for a part not
    under the assembly's, or for a child already made for another assembly."""
    import catalogue
    if isinstance(asm, str):
        asm = find(db, asm)
    p, q = child["project_id"], child["part_id"]
    if asm["project_id"] != p:
        raise ValueError(f"{address(asm)} is of another project than {address(child)}")
    tree = assembly(p)
    parts = dict(catalogue.tree_parts(tree)) if tree else {}
    up = parts.get(q)
    if up is None or asm["part_id"] not in up:
        raise ValueError(f"{q} is not a part under {asm['part_id']} in the workflows' children, so {address(asm)} cannot use it")
    if locked(db, asm):
        raise ValueError(f"{address(asm)} is locked: its parts are fixed. Open a new iteration of it first")
    if child["made_for"] not in (None, asm["id"]):
        raise ValueError(f"{address(child)} is already made for {address(find_id(db, child['made_for']))}")
    holder = asm if up[-1] == asm["part_id"] else made_for(db, asm).get(up[-1])
    if holder is not None and locked(db, holder):
        raise ValueError(f"{address(holder)} is locked: it cannot pin {address(child)}")
    with db:
        db.execute("UPDATE iteration SET made_for=? WHERE id=?", (asm["id"], child["id"]))
        if holder is not None:
            _repin(db, holder, child, "child-open")
        theirs = {k: v for k, v in made_for(db, asm).items() if k != q}
        for k, it in theirs.items():
            ups = parts.get(k, ())
            if q in ups and ups[-1] == q:                          # its own child, made for the assembly
                if not locked(db, child):
                    _repin(db, child, it, "child-open")
            elif k not in up and q not in ups:                     # a sibling (not above or below it)
                if not locked(db, child):
                    _repin(db, child, it, "context")
                if not locked(db, it) and db.execute("""SELECT 1 FROM dependency d JOIN iteration i ON i.id=d.on_id
                        WHERE d.iteration_id=? AND i.part_id=?""", (it["id"], q)).fetchone():
                    _repin(db, it, child, "context")
    return holder


ASSEMBLY_FIRST = "2026-12-22T15:22"   # iterations opened from this date name the assembly they are made for (attach)


def unattached(db, it):
    """A problem when a part iteration below the root, opened since assemblies came first, names no assembly it is made for."""
    root = root_part(it["project_id"])
    if not root or it["part_id"] == root or it["made_for"] or it["created"] < ASSEMBLY_FIRST:
        return []
    return [f"{address(it)} is made for no assembly: open it with `tool iter new ... --for PROJECT/{root}/N`, "
            f"or `tool iter link {address(it)} --for PROJECT/{root}/N`"]


def find_id(db, i):
    return db.execute("SELECT * FROM iteration WHERE id=?", (i,)).fetchone()


def unfinished_children(db, assembly):
    """The iterations made for `assembly` that are not locked or have no run: it cannot lock until they are."""
    out = []
    for it in made_for(db, assembly).values():
        ran = any(r["result"] not in ("not run",) for r in evaluate(db, it))
        if not locked(db, it) or not ran:
            out.append(address(it))
    return out


def has_table(db, name):
    return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone() is not None


DESIGN_SUFFIXES = (".py", ".json")


def folder_files(rows_or_paths, prefix):
    """The design files of one part's folder among `rows_or_paths` ({path: sha}): its scripts and JSON, not its workflow."""
    return {k: v for k, v in rows_or_paths.items() if k.startswith(prefix) and k.endswith(DESIGN_SUFFIXES)
            and not is_workflow(k) and "__pycache__" not in k}


def off_pin(db, it):
    """The pinned parts (dependencies of other parts) whose folder in the working copy is not as their pinned iteration left it:
    {pin's address: [files]}, each a script or JSON (not workflow.json) that differs, is new or is gone. A pin with no snapshot of
    its folder is not judged. The iteration's own part is free; `tool run`, `faults`, `ranges` and `impact` refuse while any differ."""
    out = {}
    for d in dependencies(db, it):
        dep = find(db, d["iteration"])
        if dep["part_id"] == it["part_id"]:
            continue
        pre = f"CAD/{dep['project_id']}/{dep['part_id']}/"
        pinned = folder_files({r["path"]: r["sha256"] for r in source_rows(db, dep)}, pre)
        if not pinned:
            continue
        here = folder_files({str(f.relative_to(REPO)): None for f in (REPO / pre).rglob("*") if f.is_file()}, pre)
        diff = sorted(k[len(pre):] for k in set(pinned) | set(here) if k not in here or k not in pinned or not same_meaning(k, pinned[k], REPO / k))
        if diff:
            out[d["iteration"]] = diff
    return out


def same_meaning(path, pinned_sha, now):
    """Whether the file `now` holds what the stored object `pinned_sha` held, up to what cannot change a result (sources.meaning:
    comments and layout, and a Python file's drawing-only FIGURES functions)."""
    if (now_sha := sha(now) if isinstance(now, Path) else now) == pinned_sha:
        return True
    a = object_text(pinned_sha)
    b = now.read_text(errors="replace") if isinstance(now, Path) else object_text(now)
    return a is not None and b is not None and sources.meaning(path, a) == sources.meaning(path, b)


def require_pins(db, it):
    """Refuse, saying what to do, when a pinned part's folder in the working copy is not its pin's (off_pin)."""
    off = off_pin(db, it)
    if off:
        lines = [f"  {a}: {', '.join(fs)}" for a, fs in off.items()]
        raise ValueError(f"{address(it)} is built with these parts as pinned, but their folders differ in the working copy:\n" + "\n".join(lines) +
                         "\nA part is changed in its own iteration: `tool iter new CAD/PROJECT/PART`, then `tool dep add` it here (before locking). "
                         f"Or put the pinned files back: `tool pins {address(it)} --checkout`.")


def checkout_pins(db, it, force=False):
    """Write each off-pin part's pinned files into the working copy (and remove those the pin lacks); refused for a file with
    uncommitted changes unless `force`. Returns the paths written or removed."""
    import subprocess
    done = []
    for a, fs in off_pin(db, it).items():
        dep = find(db, a)
        pre = f"CAD/{dep['project_id']}/{dep['part_id']}/"
        pinned = folder_files({r["path"]: r["sha256"] for r in source_rows(db, dep)}, pre)
        paths = [pre + f for f in fs]
        dirty = subprocess.run(["git", "status", "--porcelain", "--", *paths], cwd=REPO, capture_output=True, text=True).stdout.strip()
        if dirty and not force:
            raise ValueError(f"uncommitted changes in {a}'s folder would be lost:\n{dirty}\ncommit them, or move them to an iteration of "
                             f"{dep['part_id']}, or pass --force")
        for k in paths:
            if k in pinned:
                shutil.copyfile(object_path(pinned[k]), REPO / k)
            else:
                (REPO / k).unlink()
            done.append(k)
    return done


def criteria(db, it):
    """The iteration's criteria document, or None."""
    c = db.execute("SELECT doc FROM criteria WHERE iteration_id=?", (it["id"],)).fetchone()
    return json.loads(c["doc"]) if c else None


def dependencies(db, it):
    """Iterations `it` depends on, each with the newest iteration of its part, if that is later."""
    return [{"iteration": address(r), "role": r["role"], "url": url(r),
             "newer": (m := newest(db, r["project_id"], r["part_id"])) and m > r["number"] and f"{r['project_id']}/{r['part_id']}/{m}" or None}
            for r in db.execute("""SELECT i.*, d.role
                                   FROM dependency d JOIN iteration i ON i.id=d.on_id
                                   WHERE d.iteration_id=? ORDER BY i.project_id, i.part_id""", (it["id"],))]


@once
def built_differently(db, it):
    """The parts `it` records using whose design it was not built with: {dependency's address: [files]}. A part's design is the
    JSON in its folder (the generated SolidCraft scripts, print scripts and stand-ins; not its workflow.json), compared between
    `it`'s source snapshot and the part iteration's, up to what cannot change a result (same_meaning). A file in only one differs. A dependency with no snapshot, or
    whose folder files neither snapshot holds, is not judged."""
    mine = {r["path"]: r["sha256"] for r in source_rows(db, it)}
    out = {}
    for d in dependencies(db, it):
        dep = find(db, d["iteration"])
        theirs = {r["path"]: r["sha256"] for r in source_rows(db, dep)}
        pre = f"CAD/{dep['project_id']}/{dep['part_id']}/"
        design = sorted(f for f in set(mine) | set(theirs) if f.startswith(pre) and f.endswith(".json") and not is_workflow(f))
        if not mine or not theirs or not design:
            continue
        if (diff := [f[len(pre):] for f in design if f not in mine or f not in theirs or not same_meaning(f, theirs[f], mine[f])]):
            out[d["iteration"]] = diff
    return out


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
MEASURE_KEYS = {"id", "text", "value"}  # and optionally unit, fmt, better ("lower" or "higher")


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
    ids = {cr["id"] for cr in data["criteria"]}
    for m in data.get("measures", []):
        missing = MEASURE_KEYS - set(m)
        if missing:
            raise ValueError(f"measure {m.get('id')} is missing {sorted(missing)}")
        if m["id"] in ids:
            raise ValueError(f"measure {m['id']}: a criterion has that id")
        if m.get("better") not in (None, "lower", "higher"):
            raise ValueError(f"measure {m['id']}: better must be lower or higher")
        if m["value"].startswith("try/"):
            raise ValueError(f"measure {m['id']}: use a result of the iteration, not of a trial")
        ids.add(m["id"])
    record_refs(db, it, [cr["value"].split(":", 1)[0] for cr in data["criteria"] + data.get("measures", [])])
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
    waiting = unfinished_children(db, it)
    if waiting:
        raise ValueError(f"the parts made for {address(it)} are not finished: {', '.join(waiting)}. Lock and run each first")
    rows = [(it["id"], f, put_object(REPO / f)) for f in source_now(db, it)]
    with db:
        db.executemany("INSERT INTO locked_source VALUES (?,?,?)", rows)
        db.execute("UPDATE criteria SET sha256=?, locked_at=? WHERE iteration_id=?",
                   (sha(c["doc"].encode()), now(), it["id"]))
        # the assembly's set is fixed: its open pins, and those of the parts made for it, are now uses (frozen)
        db.execute("""UPDATE dependency SET role='child' WHERE role='child-open' AND (iteration_id=? OR iteration_id IN
                      (SELECT id FROM iteration WHERE made_for=?))""", (it["id"], it["id"]))
    return db.execute("SELECT sha256, locked_at FROM criteria WHERE iteration_id=?", (it["id"],)).fetchone()


META_KEYS = {"title", "subject", "prepared_by", "summary", "previous"}


def record_hand_over(db, it, doc):
    """Keep `doc` (web.status_doc) as the iteration's status when it was handed over: what a card compares the present with."""
    meta = {**json.loads(it["meta"]), "handed_over": doc}
    with db:
        db.execute("UPDATE iteration SET meta=? WHERE id=?", (json.dumps(meta), it["id"]))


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
    if btype in ("open", "assumptions", "list"):   # drawn from their items: without a list the page cannot be shown
        kind = str if btype == "list" else dict
        if not isinstance(body.get("items"), list) or not body["items"] or not all(isinstance(i, kind) for i in body["items"]):
            raise ValueError(f'a block of type {btype!r} needs "items", a list of ' + ("texts" if kind is str else "objects") + (' such as {"kind": "not checked", "text": "..."}' if btype == "open" else ""))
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


def add_note(db, it, data, kind="human"):
    """A note on the iteration, {"text", "abandoned"?, "reviewer"?}. The next iteration reads it; only a person's
    "abandoned" changes anything: the part's next iteration no longer follows this one by default."""
    if not str(data.get("text", "")).strip():
        raise ValueError('a note needs "text"')
    keys = {"text", "abandoned", "reviewer", "date", "checks"}
    if set(data) - keys:
        raise ValueError(f'a note takes {", ".join(sorted(keys))}, not {sorted(set(data) - keys)}')
    for k in data.get("checks") or ():  # why a check file was changed after locking: the note holds the file as it is now
        if k not in check_changes(db, it):
            raise ValueError(f"{k} has no check rules changed since {address(it)} was locked")
    if data.get("checks"):
        data = {**data, "checks": {k: sha(REPO / k) for k in data["checks"]}}
    if data.get("abandoned") and kind != "human":
        raise ValueError("only a person marks an iteration abandoned")
    with db:
        db.execute("""INSERT INTO review (iteration_id, reviewer, reviewer_kind, decision, doc, created)
                      VALUES (?,?,?,?,?,?)""", (it["id"], data.get("reviewer"), kind, "abandoned" if data.get("abandoned") else None,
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
