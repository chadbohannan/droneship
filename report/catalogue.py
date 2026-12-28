"""A project's catalogue of items (CAD/PROJECT/components.py, CATALOGUE), checked against its CAD bodies and git, and counted.

Each item answers two questions, each with exactly one key:

  what it is     "ref": made outside the project, by name and part number or version (None while not chosen)
                 "files": made by the project, as repository paths that git tracks; each is listed with its last commit (git_refs)
  where it sits  "bodies": pieces drawn in "part", one string per piece in each placement, "a+b" for one piece split into bodies
                 "within": a body or bodies whose mass already counts it, "count" in each
                 "runs_on": the item it is loaded onto (None while not decided), "count" on each, 1 if not given

KINDS says which answers each kind may give. A printed item also names its params.PRINTS entry in "print", whose script must be
among its files, and its "material". An item taken from the shared library (CAD/common/library.py, use()) names it in "uses"
and must say what it is exactly as the library does. Kept apart from cadcheck.py, which every CAD step imports, so that a change here leaves their cached results current.
"""
import re
import subprocess

WHAT, WHERE = ("ref", "files"), ("bodies", "within", "runs_on")
BOUGHT = (("ref",), ("bodies", "within"))
KINDS = {"printed": (("files",), ("bodies",)), "stock": (("ref",), ("bodies",)), "software": (("ref", "files"), ("runs_on",)),
         "mechanical": BOUGHT, "electrical": BOUGHT, "electronic": BOUGHT, "fastener": BOUGHT}
DEFAULT_COUNT = {"within": None, "runs_on": 1}   # within must say how many; software is loaded once on each host unless it says


def pieces(entry):
    """The body names of each piece an entry draws: [[body, ...], ...]."""
    return [s.split("+") for s in entry.get("bodies", ())]


def hosts(entry):
    w = entry.get("within", ())
    return [w] if isinstance(w, str) else list(w)


def answer(entry, keys):
    """The one key of `keys` the entry gives, or None if it gives none or several."""
    given = [k for k in keys if k in entry]
    return given[0] if len(given) == 1 else None


def catalogue_problems(catalogue, bodies, prints=None, estimates=None, tracked=None, library=None):
    """What the catalogue fails to account for, as sentences. bodies: {part: [body name, ...]} of the craft's part scripts;
    prints: {name: (script, body, ...)} (params.PRINTS, scripts relative to the project's folder); estimates: the ids in
    estimates.json; tracked: the repository paths git tracks; library: the shared items {id: item} (library.LIBRARY)."""
    out, drawn, held = [], {}, set()
    part_of = {b: p for p, names in bodies.items() for b in names}
    for k, e in catalogue.items():
        if e.get("kind") not in KINDS:
            out.append(f"{k}: kind {e.get('kind')!r} is none of {', '.join(KINDS)}")
            continue
        what, where = answer(e, WHAT), answer(e, WHERE)
        allowed_what, allowed_where = KINDS[e["kind"]]
        if what not in allowed_what:
            out.append(f"{k}: {e['kind']} items say what they are by one of {' or '.join(allowed_what)}")
        if where not in allowed_where:
            out.append(f"{k}: {e['kind']} items say where they sit by one of {' or '.join(allowed_where)}")
        if where == "bodies":
            if e.get("part") not in bodies:
                out.append(f"{k}: part {e.get('part')!r} is not in the craft")
            else:
                for b in (b for piece in pieces(e) for b in piece):
                    if b not in bodies[e["part"]]:
                        out.append(f"{k}: body {b!r} is not in {e['part']}")
                    elif b in drawn:
                        out.append(f"body {b!r} of {e['part']} is drawn for both {drawn[b]} and {k}")
                    else:
                        drawn[b] = k
        elif where == "within":
            out += [f"{k}: within body {b!r}, which no part has" for b in hosts(e) if b not in part_of]
            held.update(hosts(e))
        elif where == "runs_on" and e["runs_on"] is not None and catalogue.get(e["runs_on"], {}).get("kind") in (None, "software"):
            out.append(f"{k}: runs on {e['runs_on']!r}, which is no hardware item")
        if where in DEFAULT_COUNT and not isinstance(e.get("count", DEFAULT_COUNT[where]), int):
            out.append(f"{k}: {where} needs a whole count")
        if tracked is not None:
            out += [f"{k}: file {f!r} is not tracked by git" for f in e.get("files", ()) if f not in tracked]
        if estimates is not None and e.get("estimate") and e["estimate"] not in estimates:
            out.append(f"{k}: estimate {e['estimate']!r} is not in estimates.json")
        if library is not None and "uses" in e:
            if e["uses"] not in library:
                out.append(f"{k}: uses {e['uses']!r}, which the shared library does not have")
            else:
                out += [f"{k}: {f} differs from the shared library's {e['uses']}" for f, v in library[e["uses"]].items() if e.get(f) != v]
        if e["kind"] == "printed" and not e.get("material"):
            out.append(f"{k}: printed items name their material")
        if e["kind"] == "printed" and prints is not None:
            if e.get("print") not in prints:
                out.append(f"{k}: print {e.get('print')!r} is not in PRINTS")
            elif not any(f.endswith("/" + prints[e["print"]][0]) for f in e.get("files", ())):
                out.append(f"{k}: its files leave out {prints[e['print']][0]}, the script PRINTS prints")
    for p, names in bodies.items():
        out += [f"body {b!r} of {p} is not in the catalogue" for b in names if b not in drawn and b not in held]
    made = {e.get("print") for e in catalogue.values() if e.get("kind") == "printed"}
    out += [f"PRINTS {n!r} is made by no printed item of the catalogue" for n in (prints or {}) if n not in made]
    return out


def tree_from_workflows(workflows):
    """The craft's assembly tree {root: {child: {...}}} from each part folder's workflow ("children": [part, ...]): the root is the one
    part with children that no other part names. {} if no workflow names children."""
    kids = {k: list(p.get("children", [])) for k, p in workflows.items()}
    named = {c for cs in kids.values() for c in cs}
    roots = [k for k, cs in kids.items() if cs and k not in named]

    def grow(k, seen):
        if k in seen:
            raise ValueError(f"children: {k} contains itself")
        return {c: grow(c, seen | {k}) for c in kids.get(k, [])}
    if len(roots) > 1:
        raise ValueError(f"children: more than one root ({', '.join(sorted(roots))}); one part must hold the rest")
    return {roots[0]: grow(roots[0], set())} if roots else {}


def tree_parts(tree, up=()):
    """Each part of an assembly tree ({part: {child: {...}}}) with the parts above it, root first: [(part, (ancestors...))]."""
    out = []
    for k, sub in tree.items():
        out += [(k, tuple(up))] + tree_parts(sub, (*up, k))
    return out


def assembly_problems(tree, catalogue, folders):
    """What is wrong with the craft's assembly tree (tree_from_workflows), as sentences: it needs one root, each part held once, each a
    part folder (`folders`, those with a workflow.json), and every part an item sits in."""
    if not isinstance(tree, dict) or len(tree) != 1:
        return ["children: no part's workflow names children, or more than one part is a root; one part, the whole craft, holds the rest"]
    names = [k for k, _ in tree_parts(tree)]
    out = [f"children: {k} is held by {names.count(k)} parts" for k in sorted(set(names)) if names.count(k) > 1]
    out += [f"children: {k} is not a part folder with a workflow.json" for k in dict.fromkeys(names) if k not in folders]
    out += [f"{k}: part {e['part']!r} is in no part's children" for k, e in catalogue.items() if e.get("part") and e["part"] not in names]
    return out


def view_problems(tree, catalogue, workflows):
    """Parts whose folder workflow (`workflows`: {part: its workflow.json, parsed}) does not show them: a part with a drawn item names a view of
    its own, and one with two or more drawn items, or with parts under it in the tree, names an exploded one (`*_exploded.png`)."""
    out = []
    items = {}
    for k, e in catalogue.items():
        if e.get("part") and e.get("bodies"):
            items.setdefault(e["part"], []).append(k)
    below = {k: sub for k, sub in _nodes(tree)}
    for part in dict.fromkeys(list(items) + [k for k, sub in below.items() if sub]):
        views = [v["path"] for v in workflows.get(part, {}).get("views", [])]
        if not views:
            out.append(f"{part}: its workflow.json names no view of the part itself")
        if (len(items.get(part, ())) >= 2 or below.get(part)) and not any(v.endswith("_exploded.png") for v in views):
            out.append(f"{part}: holds {len(items.get(part, ()))} items and {len(below.get(part) or {})} parts, but its workflow.json names no exploded view")
    return out


def _nodes(tree):
    for k, sub in tree.items():
        yield k, sub
        yield from _nodes(sub)


FOAM = re.compile(r"\bsim/\S*(foam|flow3d|run)\.py\b")   # the OpenFOAM tools: sim/foam.py, sim/flow3d.py, sim/run.py and scripts named so


def foam_steps(workflow):
    """The workflow's steps that run an OpenFOAM analysis and are not only drawing (a "figures" step is left out of trials)."""
    return [s for s in workflow.get("steps", []) if FOAM.search(s) and "figures" not in s.split()[1:3]]


def aero_problems(workflows):
    """Aerodynamic parts ("aero": true in their workflow) whose workflow runs no OpenFOAM analysis: each is analysed in its own
    iteration, since flights run only on the whole craft."""
    return [f"{k}: is aerodynamic (\"aero\": true) but its workflow.json runs no OpenFOAM analysis (a step running sim/foam.py, "
            "sim/flow3d.py or sim/run.py, writing a result a criterion reads)" for k, p in workflows.items() if p.get("aero") and not foam_steps(p)]


def catalogue_counts(catalogue, bodies, placements):
    """{item id: how many the craft holds}: pieces times their part's placements, or count times each body or item it sits in."""
    part_of = {b: p for p, names in bodies.items() for b in names}
    n = {}

    def count(k):
        if k not in n:
            e = catalogue[k]
            if "bodies" in e:
                n[k] = len(pieces(e)) * len(placements.get(e["part"], ()))
            elif "within" in e:
                n[k] = e.get("count", 0) * sum(len(placements.get(part_of.get(b), ())) for b in hosts(e))
            else:
                host = e.get("runs_on")
                n[k] = e.get("count", DEFAULT_COUNT["runs_on"]) * (count(host) if host in catalogue else 1)
        return n[k]
    for k in catalogue:
        count(k)
    return n


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True).stdout.strip()


def git_refs(repo, paths):
    """{path: (the commit that last changed it, whether the working copy differs from it)}; (None, True) for an untracked path."""
    out = {}
    for p in paths:
        c = git(repo, "log", "-1", "--format=%h", "--", p) or None
        out[p] = (c, c is None or bool(git(repo, "status", "--porcelain", "--", p)))
    return out


def tracked(repo):
    return set(git(repo, "ls-files").split())
