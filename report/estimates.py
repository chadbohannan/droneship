"""Estimates with a range, and what the criteria give at each end of it.

CAD/PROJECT/estimates.json: {"estimates": [
  {"id": "battery", "quantity": "Battery mass", "unit": "g", "low": 174, "high": 190, "sets": ["STANDINS.battery-rail.battery.0"],
   "basis": "what the range rests on", "settle": "weigh it", "steps": ["gen_standins.py", "layout"]}]}
`sets` names the design values (NAME or FILE:NAME) that hold the estimate, so its present value is read from the design and
written only there. With "times": true, low and high are factors on each of them. "steps" names the workflow's steps that the
values matter to, as in a workflow (trials.py), and defaults to all; criteria measured by other steps are listed as not tested. Four optional keys save runs:
  "fixed_by": ["--set X="]        texts of a step that show it sets its own value in place of this estimate. Such a step would only repeat its
                                  result, so it is left out here, and from a group unless another member needs it. Name one only if the step's
                                  result cannot depend on the estimate in any other way.
  "worse": "high", "why": "..."   only this end is run. The other one follows if, on a straight line through this one, it would use NEAR or
                                  more of a criterion's margin. A kink does not show that way: an end that changes nothing says nothing of the other.
  "group": "flight"               with "worse": the group's members are run together, each at its worse end, and one by one only if that
                                  overturns a criterion or uses NEAR or more of its margin.
  "calc": ["gen_standins.py"]     its ends are calculated: these steps of the workflow, then the file's own "calc", a command that writes the
                                  results' files with the few values it can work out. It must first give what the checks give for the present design.
`tool ranges --full` runs the workflow at both ends of each, as if the last three were not there.

`trials.ranges` runs all this. effects() compares those runs with the present results: the share of a
criterion's margin that an end uses up (1 is the limit), where on the way there the limit is reached, taking the way as a
straight line, and what all estimates do together when each is at its worse end.
"""
import json
import math
from pathlib import Path

import sources
import store
from common import format_value

FILE = "estimates.json"
NEAR = 0.5  # the share of a margin from which a shortcut is not enough
PRESENT = "calculated"  # the trial that calculates the present design


def texts(db, it):
    """The design's Python files {path: text}: as they are or, for history, as they were."""
    if store.frozen(db, it):
        return {k: v for k, v in store.source_text(db, it).items() if k.endswith(".py")}
    return {f: (store.REPO / f).read_text() for f in store.source_now(db, it) if f.endswith(".py")}


def listed(db, it):
    """The project's estimates, each with its present "value" (1 for factors) and "ends": {"low"|"high": {name: text}}."""
    name = f"CAD/{it['project_id']}/{FILE}"
    if store.frozen(db, it):
        raw = store.source_text(db, it).get(name)
    else:
        raw = (store.REPO / name).read_text() if (store.REPO / name).is_file() else None
    if not raw:
        return []
    files, out, owner, doc = texts(db, it), [], {}, json.loads(raw)
    for e in doc["estimates"]:
        now = {}
        for n in e["sets"]:
            only, bare = n.split(":", 1) if ":" in n else (None, n)
            hits = [f for f, t in files.items() if only in (None, f) and sources.value(t, bare) is not None]
            x = sources.number(files[hits[0]], bare) if len(hits) == 1 else None
            if x is None:
                raise ValueError(f"{FILE}, {e['id']}: {n} " + ("is not a plain number" if len(hits) == 1 else f"is set in {len(hits)} design files; it must be one"))
            if owner.setdefault((hits[0], bare), e["id"]) != e["id"]:
                raise ValueError(f"{FILE}: {n} belongs to both {owner[hits[0], bare]} and {e['id']}")
            now[n] = x
        if not e.get("times") and len(set(now.values())) != 1:
            raise ValueError(f"{FILE}, {e['id']}: its values differ ({', '.join(map(str, now.values()))}); use factors (\"times\": true)")
        value = 1 if e.get("times") else next(iter(now.values()))
        if not e["low"] <= value <= e["high"]:
            raise ValueError(f"{FILE}, {e['id']}: the design uses {value:g}, outside the range {e['low']:g} to {e['high']:g}")
        ends = {end: {n: f"{x * e[end] if e.get('times') else e[end]:.10g}" for n, x in now.items()} for end in ("low", "high") if e[end] != value}
        worse = e.get("worse")
        if worse and (worse not in ends or not e.get("why")):
            raise ValueError(f"{FILE}, {e['id']}: " + (f"its worse end, {worse!r}, is not an end that differs from the design" if worse not in ends else 'say "why" that end is the worse one'))
        if not isinstance(e.get("fixed_by", []), list) or not all(isinstance(p, str) and p.strip() for p in e.get("fixed_by", [])):
            raise ValueError(f'{FILE}, {e["id"]}: "fixed_by" is a list of texts that a step may contain')
        if e.get("group") and not worse:
            raise ValueError(f"{FILE}, {e['id']}: a member of a group names its worse end")
        if e.get("calc") and not doc.get("calc"):
            raise ValueError(f'{FILE}, {e["id"]}: the file names no command to calculate with ("calc")')
        out.append({**e, "value": value, "ends": ends, "command": doc.get("calc") if e.get("calc") else None})
    return out


def groups(every):
    """{group: {"members", "ends", "changes"}} of listed()."""
    out = {}
    for e in every:
        if e.get("group"):
            g = out.setdefault(e["group"], {"members": [], "ends": [], "changes": {}})
            g["members"].append(e["id"])
            g["ends"].append((e["id"], e["worse"]))
            g["changes"].update(e["ends"][e["worse"]])
    return out


def amount(e, x):
    """The estimate's value `x` as text."""
    return f"×{x:.3g}" if e.get("times") else f"{x:.4g}{' ' + e['unit'] if e.get('unit') else ''}"


def fixed(e, step):
    """Whether the step sets its own value in place of estimate `e`."""
    return any(p in step for p in e.get("fixed_by", ()))


def steps_of(e, steps):
    """The steps of a workflow that estimate `e` matters to."""
    steps = [s for s in steps if not fixed(e, s)]
    return [s for s in steps if any(s.endswith(p[:-1]) if p.endswith("$") else p in s for p in e["steps"])] if e.get("steps") else list(steps)


def used(c, was, then):
    """The share of criterion `c`'s margin that going from `was` to `then` uses up; 0 when it moves away from the limit."""
    low, high = c["limit"] if c["op"] == "between" else (None, c["limit"]) if c["op"] == "<=" else (c["limit"], None)
    if then == was or (then > was and high is None) or (then < was and low is None):
        return 0.0
    left = high - was if then > was else was - low
    return abs(then - was) / left if left > 0 else math.inf


def calculated(trial, command):
    return bool(command) and command in json.loads(trial["steps"])


def measured(db, it):
    """{id: row} of the criteria and craft requirements that have a number now."""
    return {r["id"]: r for r in store.evaluate(db, it) + store.uncovered(db, it) if isinstance(r["measured"], (int, float))}


def miscalculated(db, it, trial, now):
    """What the trial that calculates the present design gives otherwise than the checks, as phrases."""
    if trial is None:
        return ["the calculation was not compared with the checks"]
    if trial["failed_step"]:
        return [f"the calculation stopped with an error: {trial['log'][-300:].strip()}"]
    if store.trial_changes(db, it, trial):
        return ["the calculation was compared with the checks on another design"]
    got = {r["id"]: r["measured"] for r in store.trial_rows(db, it, trial) if r["measured"] is not None and r["id"] in now}
    return [f"the calculation gives {i} = {v:.6g}, the checks {now[i]['measured']:.6g}" for i, v in got.items()
            if not math.isclose(v, now[i]["measured"], rel_tol=1e-6, abs_tol=1e-9)] or ([] if got else ["the calculation gives no criterion's value"])


def old(db, it, trial, changes, files):
    """Why a range's run does not describe the present design and checks, as phrases. For a calculated one, see also miscalculated()."""
    if json.loads(trial["changes"]) != changes:
        return ["another range"]
    out = [n for n, _, _ in store.trial_changes(db, it, trial, own=False)]
    return out + list(dict.fromkeys(x for f in files for x in store.check_moved(db, it, trial, f)))


def short(trial, todo):
    """The steps of `todo` that a range's run did not have, as phrases: its estimate names more steps now."""
    import trials
    had = json.loads(trial["steps"])
    return [f"not run then: {s}" for s in trials.without_figures(todo) if s not in had]


@store.audited
def effects(db, it):
    """{"estimates": [...], "criteria": [...]}.

    estimates, the one that uses most of any margin first: listed()'s keys, "ran" (ends that were run), "missing" (ends still to run), "skipped"
    ([(end, what it would use on a straight line)]), "calculated" (the criteria, if its ends were calculated), "with" (the other members, if only
    their group was run; the effects are then the group's), "stale", "stopped", "untested" (criteria ids), "fixed" (ids measured with a value of the step's own), "used" and
    "effects": [{"criterion", "text", "limit", "end", "at_end", "now", "shown", "used", "flips", "at"}].
    criteria: {"id", "text", "limit", "now", "sum", "root", "by": [(estimate, end)], "fails", "run"} with every estimate at its worse
    end: "sum" adds the single effects up, "root" is their root sum of squares, "run" the value of the run `together ID`."""
    every = listed(db, it)
    if not every:
        return {"estimates": [], "criteria": [], "groups": {}}
    runs, now = {t["name"]: t for t in store.trials(db, it, "range")}, measured(db, it)
    files = list(dict.fromkeys(r["value"].split(":", 1)[0] for r in now.values()))
    command = next((e["command"] for e in every if e["command"]), None)
    wrong = miscalculated(db, it, runs.get(PRESENT), now) if command else []
    moves, out, grouped = {}, [], groups(every)

    import trials  # here, as trials imports this module
    steps, counted = trials.workflow(it)["steps"], set()

    def read(t, changes, members):
        """(reasons it is out of date, {id: row})."""
        why = old(db, it, t, changes, [] if calculated(t, command) else files) + (wrong if calculated(t, command) else short(t, {s: 0 for e in members for s in steps_of(e, steps)}))
        return why, {r["id"]: r for r in store.trial_rows(db, it, t) if r["measured"] is not None and r["id"] in now}

    def effect(i, r, end, at_end, e=None):
        was, then = now[i]["measured"], r["measured"]
        part, flips = used(r, was, then), store.judge(r, was) != store.judge(r, then)
        far = e["value"] + (e[end] - e["value"]) / part if e and 1 < part < 20 else None  # further off it is a jump, not a slope
        return {"criterion": i, "text": r["text"], "limit": r["limit_text"], "unit": r.get("unit", ""), "end": end, "at_end": at_end, "used": part, "flips": flips,
                "now": format_value(was, r.get("fmt")), "shown": r["shown"], "at": None if far is None else amount(e, far)}

    for name, g in grouped.items():
        members = [e for e in every if e.get("group") == name]
        own = [(runs.get(f"{e['id']} {e['worse']}"), e) for e in members]
        single = all(t and not t["failed_step"] and not read(t, e["ends"][e["worse"]], [e])[0] for t, e in own)  # then the members' own runs say more
        t = runs.get(f"group {name}")
        why, got = read(t, g["changes"], members) if t else (["not run"], {})
        g["effects"], g["got"] = [effect(i, r, "", "") for i, r in got.items()], got
        g["todo"] = bool(why) and not single
        g["ran"] = t is not None and not why and not t["failed_step"]
        g["enough"] = not single and not why and not t["failed_step"] and not any(x["flips"] or x["used"] >= NEAR for x in g["effects"])

    for e in every:
        row = {**e, "ran": [], "missing": [], "skipped": [], "calculated": [], "with": [], "stale": [], "stopped": [], "effects": [],
               "outside": not e.get("command") and not e.get("group") and not steps_of(e, steps)}
        if row["outside"]:  # the workflow has none of its steps: nothing here can show its effect, so nothing is left to run
            row.update(untested=[], fixed=[], used=0.0)
            out.append(row)
            continue
        tested, g = None, grouped.get(e.get("group"))
        if g and g["enough"]:
            row["with"], row["ran"], tested = [m for m in g["members"] if m != e["id"]], [e["worse"]], set(g["got"])
            row["skipped"] = [(end, None) for end in e["ends"] if end != e["worse"]]
            row["effects"] = [{**x, "end": e["worse"], "at_end": amount(e, e[e["worse"]])} for x in g["effects"] if x["used"]]
            if e["group"] not in counted:
                counted.add(e["group"])
                for i, r in g["got"].items():
                    moves.setdefault(i, []).append((r["measured"] - now[i]["measured"], g["changes"], g["ends"]))
        else:
            ends = sorted(e["ends"], key=lambda end: end != e.get("worse"))
            for end in ends:
                t = runs.get(f"{e['id']} {end}")
                if t and e.get("worse") not in (None, end) and read(t, e["ends"][end], [e])[0]:
                    t = None  # an old run of an end that may not be needed
                if t is None:
                    if e.get("worse") in (None, end) or e["worse"] in row["missing"]:
                        row["missing"] += [end] if e.get("worse") in (None, end) else []
                        continue
                    way = (e[end] - e["value"]) / (e[e["worse"]] - e["value"])
                    guess = {i: now[i]["measured"] + (r["measured"] - now[i]["measured"]) * way for i, r in first.items()}
                    most = max(guess, key=lambda i: used(now[i], now[i]["measured"], guess[i]), default=None)
                    share = used(now[most], now[most]["measured"], guess[most]) if most else 0.0
                    if share >= NEAR:
                        row["missing"].append(end)
                        continue
                    row["skipped"].append((end, (most, share) if share else None))
                    for i, v in guess.items():
                        if used(now[i], now[i]["measured"], v):
                            moves.setdefault(i, []).append((v - now[i]["measured"], e["ends"][end], [(e["id"], end)]))
                    continue
                why, got = read(t, e["ends"][end], [e])
                first = got if end == ends[0] else first
                row["ran"].append(end)
                row["stale"] += why
                row["stopped"] += [end] if t["failed_step"] else []
                row["calculated"] = list(got) if calculated(t, command) else row["calculated"]
                tested = set(got) if tested is None else tested & set(got)
                for i, r in got.items():
                    x = effect(i, r, end, amount(e, e[end]), e)
                    if x["used"]:
                        moves.setdefault(i, []).append((r["measured"] - now[i]["measured"], e["ends"][end], [(e["id"], end)]))
                    if x["used"] or x["flips"]:
                        row["effects"].append(x)
        row["stale"] = list(dict.fromkeys(row["stale"]))
        own = [s for s in steps if fixed(e, s)]   # what only such steps measure does not depend on the estimate
        row["fixed"] = [i for i, r in now.items() if tested is not None and i not in tested and any(Path(r["value"].split(":", 1)[0]).name in s for s in own)]
        row["untested"] = [i for i in now if tested is not None and i not in tested and i not in row["fixed"] and not row["calculated"]]
        row["effects"].sort(key=lambda x: (-x["flips"], -x["used"]))
        row["used"] = max((x["used"] for x in row["effects"]), default=0.0)
        out.append(row)
    out.sort(key=lambda r: (-sum(x["flips"] for x in r["effects"]), -r["used"]))
    both, sums = [], {e["id"] for e in out if e["calculated"]}
    for i, r in now.items():
        sides = [[m for m in moves.get(i, ()) if m[0] * s > 0] for s in (1, -1)]
        best = max(sides, key=lambda ms: used(r, r["measured"], r["measured"] + sum(m[0] for m in ms)))
        if sum(len(m[2]) for m in best) < 2:
            continue
        total = r["measured"] + sum(m[0] for m in best)
        root = r["measured"] + math.copysign(math.sqrt(sum(m[0] ** 2 for m in best)), best[0][0])
        changes = {k: v for _, c, _ in best for k, v in c.items()}
        t = runs.get(f"together {i}")
        t = t if t and not t["failed_step"] and not old(db, it, t, changes, [r["value"].split(":", 1)[0]]) else None
        ran = next((x for x in store.trial_rows(db, it, t) if x["id"] == i), None) if t else None
        show = lambda v, r=r: format_value(v, r.get("fmt"))  # noqa: E731
        by = [x for m in sorted(best, key=lambda m: -abs(m[0])) for x in m[2]]
        both.append({"id": i, "text": r["text"], "limit": r["limit_text"], "unit": r.get("unit", ""), "now": show(r["measured"]), "sum": show(total), "root": show(root), "changes": changes,
                     "by": by, "passes": store.judge(r, r["measured"]),
                     "alone": any(x["flips"] for o in out for x in o["effects"] if x["criterion"] == i), "calculated": any(x in sums for x, _ in by),
                     "sum_fails": not store.judge(r, total), "root_fails": not store.judge(r, root),
                     "run": ran and ran["shown"], "run_fails": bool(ran) and ran["result"] == "fail"})
    return {"estimates": out, "criteria": both, "groups": grouped}


def unranged(db, it):
    """Open estimates of the assumptions that name no entry of estimates.json."""
    return [a["quantity"] for a in store.assumptions(db, it) if a["status"] not in store.CLOSED and not a.get("range")]


def span(e):
    """What was run of an estimate's range, in words."""
    ends = [end for end in ("low", "high") if end in e["ran"]]
    if not ends or e["missing"]:
        return ""
    both = f"{amount(e, e['low'])} to {amount(e, e['high'])}"
    return both if not e["skipped"] else f"at {amount(e, e[ends[0]])}, of {both}"


def how(e):
    """What of an estimate's range was not run in full, as phrases."""
    if e.get("outside"):
        return [f"not in this workflow: none of its steps ({', '.join(e['steps'])}) is one of the workflow's"]
    out = [f"not run: {', '.join(e['missing'])}"] if e["missing"] else []
    out += [f"calculated, for {', '.join(e['calculated'])} only"] if e["calculated"] else []
    out += [f"run together with {' and '.join(e['with'])}, each at its worse end, so this is the effect of all"] if e["with"] else []
    for end, guess in e["skipped"]:
        out.append(f"{end} end not run, as the {e['worse']} one is worse: {e['why']}" + (f" (on a straight line it would use {100 * guess[1]:.0f}% of {guess[0]}'s margin)" if guess else ""))
    out += [f"out of date: {', '.join(e['stale'][:3])}"] if e["stale"] else []
    out += [f"stopped with an error: {', '.join(e['stopped'])}"] if e["stopped"] else []
    out += [f"set by the step itself for {', '.join(e['fixed'])}"] if e.get("fixed") else []
    return out


def said(x, quantity):
    """One effect in words."""
    return (f"{x['criterion']} ({x['text']}) is {x['now']}{' ' + x['unit'] if x['unit'] else ''} but {x['shown']} with {quantity} at {x['at_end']}; limit {x['limit']}"
            + (f", reached at about {x['at']}" if x["at"] else ""))


def unreached(db, it, fx):
    """The criteria whose file is written by a step that no estimate names, though some estimate has steps in the workflow."""
    import trials
    steps, inside = trials.workflow(it)["steps"], [e for e in fx["estimates"] if not e["outside"]]
    if not inside:
        return []
    of = {i: [s for s in steps if f"/{Path(r['value'].split(':', 1)[0]).name}" in s] for i, r in measured(db, it).items()}
    return [i for i, ss in of.items() if ss and not any(fixed(e, s) or s in steps_of(e, steps) for s in ss for e in inside)]


def notes(db, it):
    """Lines for "Before you decide"."""
    fx = effects(db, it)
    if not fx["estimates"]:
        return []
    out = []
    for e in fx["estimates"]:
        if not e["stale"]:
            out += [store.Note("estimate_overturns", f"an estimate could overturn a result: {said(x, e['quantity'])}. To settle it: {e['settle']}") for x in e["effects"] if x["flips"]]
    for c in fx["criteria"]:
        if c["passes"] and not c["alone"] and (c["run_fails"] or (c["run"] is None and c["sum_fails"])):
            out.append(store.Note("estimates_together", f"no single estimate overturns {c['id']} ({c['text']}), but together at their worse ends they give "
                                  + (f"{c['run']}" if c["run"] else f"about {c['sum']} (added up, not run)") + f"; limit {c['limit']}"))
    for g in fx["groups"].values():   # its members were then run alone too, which can miss what they do together
        if g["ran"] and not g["enough"]:
            out += [store.Note("estimates_together", f"run together, each at its worse end, {', '.join(g['members'])} overturn {x['criterion']} ({x['text']}): {x['shown']}; limit {x['limit']}")
                    for x in g["effects"] if x["flips"]]
    todo = [e["id"] for e in fx["estimates"] if e["missing"] or e["stale"]]
    if todo:
        out.append(store.Note("ranges_untested", f"the ranges of {len(todo)} estimates are not tested on this design ({', '.join(todo[:6])}{', ...' if len(todo) > 6 else ''}): `tool ranges {store.address(it)}`"))
    if not todo and (never := unreached(db, it, fx)):
        out.append(store.Note("estimate_unreached", f'no estimate\'s range reaches {", ".join(never)}: name the step that measures it in the "steps" of the estimates it depends on ({FILE})'))
    out += [store.Note("estimate_stops", f"with {e['quantity']} at its {' and '.join(e['stopped'])} end the workflow stops with an error, so part of the results is unknown there") for e in fx["estimates"] if e["stopped"]]
    if (left := unranged(db, it)):
        out.append(store.Note("estimate_unranged", f"estimates without a tested range: {', '.join(left)}"))
    return out
