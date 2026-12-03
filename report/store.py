"""Document store for design iterations: SQLite records plus a content-addressed file store.

  project -> part -> iteration (parent_id makes a tree, for branched rework)
  iteration -> criteria (locked once), files (every result, JSON parsed into `doc`), blocks, reviews

Iterations are addressed as PROJECT/PART/NUMBER, e.g. quad/ducted-motor-mount/4.
"""
import json
import os
import shutil
import sqlite3
from pathlib import Path

from common import HERE, REF, format_value, lookup, now, sha
from compose import judge, verdict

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
    through a dependency: `@PROJECT/PART/N/...`, or `../N/...` for the same part."""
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
    c = db.execute("SELECT doc FROM criteria WHERE iteration_id=?", (it["id"],)).fetchone()
    rows = []
    for cr in json.loads(c["doc"])["criteria"] if c else []:
        try:
            v, doc = value(db, it, cr["value"])
        except (FileNotFoundError, KeyError, IndexError):
            rows.append(dict(cr, measured=None, result="not run"))
            continue
        rows.append(dict(cr, measured=v, result="pass" if judge(cr, v) else "fail",
                         created=created_of(doc, cr["value"].split(":", 1)[1])))
    return rows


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
    for r in evaluate(db, it):
        if c["locked_at"] and r.get("created") and r["created"] < c["locked_at"]:
            errs.append(f"{r['id']}: result created {r['created']}, before the criteria were locked")
    texts = [("summary", it["meta"])] + [(b["key"], b["body"]) for b in blocks(db, it)]
    for where, text in texts:
        for m in REF.finditer(text):
            try:
                value(db, it, f"{m.group(1)}:{m.group(2)}")
            except Exception as e:  # noqa: BLE001
                errs.append(f"{where}: reference {m.group(0)} does not resolve: {type(e).__name__} {e}")
    for d in dependencies(db, it):
        if d["newer_accepted"]:
            errs.append(f"depends on {d['iteration']}, but {d['newer_accepted']} is newer and accepted")
    if not any(b["type"] == "assumptions" for b in blocks(db, it)):
        errs.append("no assumptions block: list every estimated and measured input")
    missing = {"title", "subject", "prepared_by", "summary"} - set(json.loads(it["meta"]))
    if missing:
        errs.append(f"report needs {sorted(missing)}: run `tool iter meta`")
    return errs


def blocks(db, it):
    """Latest version of each block, in order."""
    return db.execute("""SELECT * FROM block b WHERE iteration_id=? AND version =
                         (SELECT MAX(version) FROM block WHERE iteration_id=b.iteration_id AND key=b.key)
                         AND type != 'removed' ORDER BY position""", (it["id"],)).fetchall()


def show(db, ref):
    it = find(db, ref)
    rows = evaluate(db, it)
    parent = db.execute("SELECT * FROM iteration WHERE id=?", (it["parent_id"],)).fetchone() \
        if it["parent_id"] else None
    children = db.execute("SELECT * FROM iteration WHERE parent_id=? ORDER BY number", (it["id"],)).fetchall()
    meta = json.loads(it["meta"])
    return {"iteration": address(it), "url": url(it), "workspace": str(workspace(it)),
            "legacy_id": it["legacy_id"], "title": meta.get("title"),
            "parent": address(parent) if parent else None, "children": [address(c) for c in children],
            "source": {"path": it["source_path"], "format": it["source_format"]},
            "verdict": verdict(rows),
            "criteria": [{"id": r["id"], "measured": r["measured"],
                          "shown": format_value(r["measured"], r.get("fmt")) if r["measured"] is not None else None,
                          "limit": r["limit_text"], "result": r["result"]} for r in rows],
            "depends_on": dependencies(db, it), "used_by": dependents(db, it),
            "blocks": len(blocks(db, it)),
            "files": db.execute("SELECT COUNT(*) FROM file WHERE iteration_id=?", (it["id"],)).fetchone()[0],
            "problems": check(db, it)}


# ---------------------------------------------------------------- writing

def new_iteration(db, project, part, parent=None, source=None, source_format=None):
    """Next iteration of PART, optionally branched from iteration number `parent` of the same part."""
    with db:
        db.execute("INSERT OR IGNORE INTO project (id) VALUES (?)", (project,))
        db.execute("INSERT OR IGNORE INTO part (project_id, id) VALUES (?, ?)", (project, part))
        n = db.execute("SELECT COALESCE(MAX(number), 0) + 1 FROM iteration WHERE project_id=? AND part_id=?",
                       (project, part)).fetchone()[0]
        parent_id = find(db, f"{project}/{part}/{parent}")["id"] if parent else None
        db.execute("""INSERT INTO iteration (project_id, part_id, number, parent_id, source_path, source_format,
                      created) VALUES (?,?,?,?,?,?,?)""", (project, part, n, parent_id, source, source_format, now()))
    it = find(db, f"{project}/{part}/{n}")
    workspace(it).mkdir(parents=True, exist_ok=True)
    return it


def dependencies(db, it):
    """Iterations `it` depends on, each with the newest accepted iteration of its part if that is later."""
    return [{"iteration": address(r), "role": r["role"], "url": url(r),
             "newer_accepted": r["acc"] and r["acc"] > r["number"] and f"{r['project_id']}/{r['part_id']}/{r['acc']}" or None}
            for r in db.execute("""SELECT i.*, d.role, (SELECT MAX(j.number) FROM iteration j
                                     WHERE j.project_id=i.project_id AND j.part_id=i.part_id AND (SELECT decision
                                     FROM review WHERE iteration_id=j.id ORDER BY id DESC LIMIT 1)='accept') acc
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
    """Record new or changed workspace files in the store. Returns the paths recorded."""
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
            doc = json.dumps(json.loads(f.read_text())) if f.suffix == ".json" else None
            db.execute("INSERT OR REPLACE INTO file VALUES (?,?,?,?,?,?)",
                       (it["id"], str(r), h, f.stat().st_size, doc, now()))
            changed.append(str(r))
    return changed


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
    with db:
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
