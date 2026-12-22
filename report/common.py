"""Shared helpers: hashing, result folders with provenance, value references."""
import datetime
import hashlib
import json
import re
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
# Modules of report/ that only keep records or say when work runs, never what a check computes: an edit to one leaves every result,
# cached step and trial current. evidence.py leaves them out of a result's inputs, the step cache out of what a step read.
RECORD_KEEPING = ("common", "evidence", "store", "sources", "compose", "web", "estimates", "storedb", "jobs", "scheduler", "jobwrap",
                  "trace/paramvalues")  # the step cache's own reading of params.py


def now():
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def sha(path_or_bytes):
    data = path_or_bytes if isinstance(path_or_bytes, bytes) else Path(path_or_bytes).read_bytes()
    return hashlib.sha256(data).hexdigest()


def rel(path):
    """Path relative to the repository when inside it."""
    p = Path(path).resolve()
    try:
        return str(p.relative_to(REPO))
    except ValueError:
        return str(p)


def sh(*cmd, **kw):
    return subprocess.run([str(c) for c in cmd], capture_output=True, text=True, **kw)


def git_commit():
    head = sh("git", "rev-parse", "--short", "HEAD", cwd=REPO).stdout.strip()
    dirty = sh("git", "status", "--porcelain", "--", "CAD", cwd=REPO).stdout.strip()
    return head, dirty


def write_json(path, data):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(data, indent=1, default=float) + "\n")


def read_json(path):
    return json.loads(Path(path).read_text())


def cached(out, key):
    """True when out/result.json exists and was made from the same inputs."""
    f = Path(out) / "result.json"
    return f.exists() and read_json(f).get("cache_key") == key


def lookup(data, path):
    cur = data
    for k in path.split("."):
        cur = cur[int(k)] if isinstance(cur, list) else cur[k]
    return cur


REF = re.compile(r"\{\{([^:}]+):([^|}]+)(?:\|([^}]+))?\}\}")


def resolve_ref(file, path, base):
    """Value at `path` inside JSON `file` (relative to `base`)."""
    return lookup(read_json(Path(base) / file), path)


def format_value(v, fmt=None):
    if fmt:
        if isinstance(v, (list, tuple)):
            return "[" + ", ".join(format(x, fmt) for x in v) + "]"
        return format(v, fmt)
    if isinstance(v, float):
        return f"{v:.3g}"
    return str(v)


def substitute(text, base, used):
    """Replace {{file:path|fmt}} references; record each file read in `used`."""
    def repl(m):
        used.add(str((Path(base) / m.group(1)).resolve()))
        return format_value(resolve_ref(m.group(1), m.group(2), base), m.group(3))
    return REF.sub(repl, text)
