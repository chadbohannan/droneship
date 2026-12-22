"""Write a check's result with everything it was made from, and record the run in the store.

    import evidence
    evidence.write(out, "cases/strength.py", [PART], stress_max_MPa=..., cases=...)

The result's `inputs` are the files given plus every Python file of the repository that this process loaded
(the script itself, params.py, ...), so a later change to any of them marks the result out of date. A result
written in an iteration's workspace is recorded at once: each run is kept, including the ones that fail.

`allowances=[{"what", "limit", "found", "why"}]` among the values lists what the check lets pass; the report shows them.
"""
import json
import os
import sys
import time
from pathlib import Path

from common import HERE, RECORD_KEEPING, REPO, now, rel, sha, write_json

START = time.time()
OWN = {HERE / f"{n}.py" for n in RECORD_KEEPING}


def loaded():
    """Python files of the repository loaded in this process, other than the record-keeping ones."""
    files = {Path(f).resolve() for m in list(sys.modules.values()) if (f := getattr(m, "__file__", None))}
    return {f for f in files if f.suffix == ".py" and f.is_relative_to(REPO) and f not in OWN}


def write(out, tool, inputs=(), **values):
    """Write `values` to the JSON file `out` with the tool's name, the time and the inputs' hashes."""
    code = loaded()
    edited = [rel(f) for f in code if f.stat().st_mtime > START]
    if edited:
        sys.exit(f"{', '.join(sorted(edited))} changed while {tool} was running, so the result may not match it; run it again")
    import store
    ws = next((str(p) + "/" for p in Path(out).resolve().parents if p.parent.parent.parent == (store.ROOT / "work").resolve()), None)
    names = {f: str(f).removeprefix(ws) if ws and str(f).startswith(ws) else rel(f)
             for f in {Path(i).resolve() for i in inputs} | code}
    if trace := os.environ.get("DRONESHIP_TRACE"):   # these opens only record what the result was made from (stepcache.held_values)
        with open(trace, "a") as t:
            t.writelines(f"x {f}\n" for f in names)
    doc = {"tool": tool, "created": now(), "inputs": {n: sha(f) for f, n in sorted(names.items(), key=lambda x: x[1])}, **values}
    write_json(out, doc)
    if ws and not os.environ.get("DRONESHIP_TRIAL"):  # a trial's results are kept by trials.py
        db = store.connect()
        try:
            store.sync(db, store.workspace_of(db, out))
        except (KeyError, json.JSONDecodeError) as e:
            print(f"warning: {rel(out)} is written but not recorded: {e}", file=sys.stderr)
        finally:
            db.close()
    return doc
