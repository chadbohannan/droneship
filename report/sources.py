"""CAD sources of an iteration: which files make the design, the named parameters in them, and their differences.

Paths are relative to the repository. The store keeps each file's content with the iteration (store.snapshot).
"""
import ast
import difflib
import functools
import json
import re
from pathlib import Path

from common import REPO

KINDS = {".py", ".json", ".scad", ".md"}  # text a design is written in; meshes and renders are outputs
SCAD_REF = re.compile(r"^\s*(?:use|include)\s*<([^>]+)>", re.M)
SCAD_PARAM = re.compile(r"^([A-Za-z_]\w*)\s*=\s*([^;]+);", re.M)


def files(project, extra=()):
    """The design's source files: everything written in CAD/PROJECT, `extra` paths, and the files under CAD/
    that those import (Python, by module name) or use/include (OpenSCAD)."""
    cad = REPO / "CAD"
    folder = cad / project
    todo = [f for f in folder.rglob("*") if f.suffix in KINDS and "__pycache__" not in f.parts] if folder.is_dir() else []
    todo += [REPO / e for e in extra if e]
    found = set()
    while todo:
        f = todo.pop().resolve()
        if f in found or not f.is_file() or not f.is_relative_to(REPO):
            continue
        found.add(f)
        todo += _uses(f, cad, folder)
    return sorted(str(f.relative_to(REPO)) for f in found)


def _uses(f, cad, folder):
    if f.suffix == ".scad":
        return [f.parent / m for m in SCAD_REF.findall(f.read_text(errors="replace"))]
    if f.suffix != ".py":
        return []
    try:
        tree = ast.parse(f.read_text())
    except (SyntaxError, UnicodeDecodeError):
        return []
    names = {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module and not n.level}
    names |= {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    out = []
    for name in names:
        hits = list(cad.rglob(name.split(".")[0] + ".py"))
        out += [h for h in hits if h.is_relative_to(folder)] or hits  # a project's own module wins
    return out


def parameters(path, text):
    """{name: value as source text} of the named values a file sets: module-level assignments in Python, with
    dictionaries opened up (STANDINS.tray.gps), and top-level assignments in OpenSCAD. {} for other files."""
    return dict(_parameters(path, text))


@functools.lru_cache(maxsize=4096)
def _parameters(path, text):
    if path.endswith(".scad"):
        text = re.sub(r"/\*.*?\*/|//[^\n]*", "", text, flags=re.S)
        return {k: " ".join(v.split()) for k, v in SCAD_PARAM.findall(text)}
    if not path.endswith(".py"):
        return {}
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return {}
    out = {}

    def put(name, node):
        if isinstance(node, ast.Dict) and node.keys and all(isinstance(k, ast.Constant) for k in node.keys):
            for k, v in zip(node.keys, node.values):
                put(f"{name}.{k.value}", v)
        else:
            out[name] = ast.unparse(node)

    for n in tree.body:
        for t in n.targets if isinstance(n, ast.Assign) else ():
            if isinstance(t, ast.Name):
                put(t.id, n.value)
            elif isinstance(t, ast.Tuple) and isinstance(n.value, ast.Tuple) and len(t.elts) == len(n.value.elts):
                for e, v in zip(t.elts, n.value.elts):
                    if isinstance(e, ast.Name):
                        put(e.id, v)
    return out


@functools.lru_cache(maxsize=256)
def _parsed(text):
    """A file's syntax tree, to read only."""
    return ast.parse(text)


def _node(text, name):
    """The syntax node of the named value in Python `text`, or None. Keys open dictionaries, and numbers (from 0) tuples and
    lists: STANDINS.tilt-pod.motor_prop.0."""
    top, *keys = name.split(".")
    node = None
    for n in _parsed(text).body:
        for t in n.targets if isinstance(n, ast.Assign) else ():
            if isinstance(t, ast.Name) and t.id == top:
                node = n.value
            elif isinstance(t, ast.Tuple) and isinstance(n.value, ast.Tuple) and len(t.elts) == len(n.value.elts):
                node = next((v for e, v in zip(t.elts, n.value.elts) if isinstance(e, ast.Name) and e.id == top), node)
    for k in keys:
        if isinstance(node, (ast.Tuple, ast.List)):
            node = node.elts[int(k)] if k.isdigit() and int(k) < len(node.elts) else None
        else:
            node = next((v for q, v in zip(node.keys, node.values) if isinstance(q, ast.Constant) and str(q.value) == k), None) \
                if isinstance(node, ast.Dict) else None
    return node


def value(text, name):
    """The source text of the named value in Python `text`, or None."""
    try:
        node = _node(text, name)
    except SyntaxError:
        return None
    return None if node is None else ast.unparse(node)


def number(text, name):
    """The named value as a number, or None when it is not written as one."""
    try:
        v = ast.literal_eval(value(text, name) or "None")
    except ValueError:
        return None
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def assign(text, name, value):
    """Python `text` with the named value (as parameters() or _node() names it, e.g. POD.wall) replaced by the source text `value`."""
    new = ast.parse(value, mode="eval").body
    if isinstance(new, ast.Tuple) and not value.strip().startswith("("):
        value = f"({value})"
    node = _node(text, name)
    if node is None:
        raise KeyError(f"no value named {name}")
    lines = text.encode().splitlines(keepends=True)
    at = lambda line, col: sum(map(len, lines[:line - 1])) + col  # noqa: E731
    raw = text.encode()
    out = (raw[:at(node.lineno, node.col_offset)] + value.encode() + raw[at(node.end_lineno, node.end_col_offset):]).decode()
    ast.parse(out)
    return out


def meaning(path, text):
    """The text without what cannot change a result: comments and layout in Python, layout in JSON, a craft's requirements document, and the bodies of the functions
    a Python file declares in FIGURES (figures())."""
    try:
        if not path.endswith(".py"):
            doc = json.loads(text) if path.endswith(".json") else text
            if path.endswith("/requirements.json") and isinstance(doc, dict):
                doc = {k: v for k, v in doc.items() if k != "ard"}   # the requirements document tests nothing: its checks are "requirements"
            return doc
        tree, draw = ast.parse(text), figures(text)
        tree.body = [n for n in tree.body if not (isinstance(n, ast.FunctionDef) and n.name in draw)]
        return ast.dump(tree)
    except (SyntaxError, ValueError):
        return text


@functools.lru_cache(maxsize=4096)
def figures(text):
    """The names in a Python file's FIGURES, a tuple of its top-level functions that only draw, whose changes cannot change a result.
    A name counts only if nothing outside those functions and main() uses it: a function that a measurement calls is not a figure's."""
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return frozenset()
    named = next((n.value for n in tree.body if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "FIGURES" for t in n.targets)), None)
    try:
        names = frozenset(ast.literal_eval(named)) if named is not None else frozenset()
    except ValueError:
        return frozenset()
    rest = [n for n in tree.body if not (isinstance(n, ast.FunctionDef) and (n.name in names or n.name == "main"))]
    used = {x.id for n in rest for x in ast.walk(n) if isinstance(x, ast.Name) and isinstance(x.ctx, ast.Load)} \
        | {x.attr for n in rest for x in ast.walk(n) if isinstance(x, ast.Attribute)}
    return frozenset(names - used)


@functools.lru_cache(maxsize=4096)
def declared(text):
    """The names in a Python file's CHECK_RULES, or None."""
    try:
        return next((frozenset(ast.literal_eval(n.value)) for n in ast.parse(text).body if isinstance(n, ast.Assign)
                     and any(isinstance(t, ast.Name) and t.id == "CHECK_RULES" for t in n.targets)), None)
    except (SyntaxError, ValueError):
        return None


def rules(path, text, only=None):
    """{name: source text} of what a Python file tests and how: its top-level functions, values and, as "(script)",
    other statements. A file that holds both the design and its test lists the test's names in CHECK_RULES, a
    tuple; only those count, so changing the design is not changing the check. `only` is that set of names; None takes every name."""
    return dict(_rules(path, text, None if only is None else frozenset(only)))


@functools.lru_cache(maxsize=4096)
def _rules(path, text, only):
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return {"(file)": text}
    out, script, draw = parameters(path, text), [], figures(text)
    for n in tree.body:
        if isinstance(n, ast.FunctionDef) and n.name in draw:
            continue
        if isinstance(n, (ast.FunctionDef, ast.ClassDef)):
            for f in ast.walk(n):
                if isinstance(f, (ast.FunctionDef, ast.ClassDef)) and ast.get_docstring(f) is not None:
                    f.body = f.body[1:] or [ast.Pass()]
            out[n.name] = ast.unparse(n)
        elif not (isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant)):
            if not (isinstance(n, ast.Assign) and all(isinstance(t, ast.Name) for t in n.targets)):
                script.append(ast.unparse(n))
    if script:
        out["(script)"] = "\n".join(script)
    return {k: v for k, v in out.items() if only is None or k.split(".")[0] in only}


def changed_names(old, new):
    """Names whose value differs between two {name: text}, in order."""
    return [k for k in [*old, *(k for k in new if k not in old)] if old.get(k) != new.get(k)]


def diff(old, new):
    """Differences between two snapshots, each {path: text}: (parameter changes, file changes)."""
    params, changed = [], []
    for path in sorted(set(old) | set(new)):
        a, b = old.get(path), new.get(path)
        if a == b:
            continue
        lines = [x for x in difflib.unified_diff((a or "").splitlines(), (b or "").splitlines(), lineterm="", n=0)
                 if x[:1] in "+-" and x[:3] not in ("+++", "---")]
        changed.append({"path": path, "change": "added" if a is None else "removed" if b is None else "modified",
                        "lines_added": sum(x[0] == "+" for x in lines), "lines_removed": sum(x[0] == "-" for x in lines)})
        if a is not None and b is not None:  # a whole new file's parameters are not changes
            pa, pb = parameters(path, a), parameters(path, b)
            params += [{"file": path, "name": k, "old": pa.get(k), "new": pb.get(k)}
                       for k in [*pa, *(k for k in pb if k not in pa)] if pa.get(k) != pb.get(k)]
    return params, changed


def unified(old, new):
    """Unified diff text of two snapshots."""
    out = []
    for path in sorted(set(old) | set(new)):
        out += difflib.unified_diff(old.get(path, "").splitlines(), new.get(path, "").splitlines(),
                                    f"a/{path}", f"b/{path}", lineterm="")
    return "\n".join(out)


def _tops(tree):
    """{top-level name: node} of a module's functions, classes and plain assignments."""
    out = {}
    for n in tree.body:
        if isinstance(n, (ast.FunctionDef, ast.ClassDef)):
            out[n.name] = n
        elif isinstance(n, ast.Assign):
            for t in n.targets:
                if isinstance(t, ast.Name):
                    out[t.id] = n
    return out


def revert(now, old, names):
    """Python `now` with the top-level definitions behind `names` (as rules() names them) put back as they are in `old`:
    a check run as it was locked on the design as it is. A name only `now` has is removed; one only `old` has goes before
    the first `if` block of the script, or at the end. Raises ValueError for "(script)" or "(file)", which cannot be put back
    alone."""
    tops = list(dict.fromkeys(n.split(".")[0] for n in names))
    if set(tops) & {"(script)", "(file)"}:
        raise ValueError("the file's script changed, which cannot be put back without its design")
    a, b = _tops(ast.parse(old)), _tops(ast.parse(now))
    raw = now.encode()
    lines = raw.splitlines(keepends=True)
    at = lambda line, col=0: sum(map(len, lines[:line - 1])) + col  # noqa: E731
    first = lambda n: min([n.lineno] + [d.lineno for d in getattr(n, "decorator_list", [])])  # noqa: E731
    seg = lambda text, n: "".join(text.splitlines(keepends=True)[first(n) - 1:n.end_lineno])  # noqa: E731
    edits = {}  # (start, end) in bytes -> new text
    for t in tops:
        if t in b:
            n = b[t]
            edits[(at(first(n)), at(n.end_lineno + 1))] = seg(old, a[t]) if t in a else ""
        elif t in a:
            tree = ast.parse(now)
            where = next((n.lineno for n in tree.body if isinstance(n, ast.If)), None)
            pos = at(where) if where else len(raw)
            text = seg(old, a[t])
            edits[(pos, pos)] = edits.get((pos, pos), "") + ("" if pos == len(raw) and raw.endswith(b"\n") else "\n" if pos == len(raw) else "") + text + "\n"
    out = raw
    for (s, e), text in sorted(edits.items(), reverse=True):
        out = out[:s] + text.encode() + out[e:]
    out = out.decode()
    ast.parse(out)
    return out
