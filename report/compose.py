"""Criteria locking and evaluation, and the block renderer: report.json -> HTML -> PDF.

An iteration folder holds:
  criteria.json       intent, hypothesis and acceptance criteria, written before any analysis
  criteria.lock.json  hash and time of criteria.json, made by `tool criteria lock`
  report.json         the agent's blocks
  review.json         a person's note, {"text", "abandoned"?} (optional)
  results/            tool outputs
"""
import datetime
import html
import re
import shutil
from pathlib import Path

from common import (HERE, REF, format_value, git_commit, lookup, now, read_json, rel, resolve_ref, sh, sha,
                    substitute, write_json)

CHROME = shutil.which("google-chrome") or shutil.which("chromium")
BLOCKS = {"section", "text", "figure", "table", "list", "assumptions", "open"}


# ---------------------------------------------------------------- criteria

def lock(it_dir):
    it_dir = Path(it_dir)
    c = it_dir / "criteria.json"
    data = read_json(c)
    for k in ("intent", "hypothesis", "criteria"):
        if k not in data:
            raise ValueError(f"criteria.json needs '{k}'")
    for cr in data["criteria"]:
        missing = {"id", "text", "value", "op", "limit", "limit_text", "basis"} - set(cr)
        if missing:
            raise ValueError(f"criterion {cr.get('id')} is missing {sorted(missing)}")
    if (it_dir / "criteria.lock.json").exists():
        raise ValueError("criteria are already locked; a changed hypothesis is a new iteration")
    write_json(it_dir / "criteria.lock.json", {"sha256": sha(c), "locked_at": now()})


def created_of(file, path):
    """Timestamp of the value at `path` in `file`: the deepest 'created' on the way down, else the file's."""
    data = read_json(file)
    found, cur = data.get("created"), data
    for k in path.split("."):
        cur = cur[int(k)] if isinstance(cur, list) else cur[k]
        if isinstance(cur, dict) and "created" in cur:
            found = cur["created"]
    return found


def evaluate(it_dir):
    it_dir = Path(it_dir)
    rows = []
    for c in read_json(it_dir / "criteria.json")["criteria"]:
        file, path = c["value"].split(":", 1)
        try:
            v = resolve_ref(file, path, it_dir)
        except (FileNotFoundError, KeyError, IndexError):
            rows.append(dict(c, measured=None, result="not run"))
            continue
        rows.append(dict(c, measured=v, result="pass" if judge(c, v) else "fail",
                         created=created_of(it_dir / file, path)))
    return rows


def judge(c, v):
    """True when value v meets criterion c."""
    lim = c["limit"]
    return {"<=": v <= lim if not isinstance(lim, list) else None,
            ">=": v >= lim if not isinstance(lim, list) else None,
            "between": lim[0] <= v <= lim[1] if isinstance(lim, list) else None}[c["op"]]


def margin(c, v):
    """Distance from value v to criterion c's limit, positive when it passes; for `between`, to the nearer end."""
    lim = c["limit"]
    if c["op"] == "between":
        return min(v - lim[0], lim[1] - v)
    return lim - v if c["op"] == "<=" else v - lim


def margin_pct(c, v):
    """margin() as a percentage of the limit (of the range, for `between`); None when that is zero."""
    lim = c["limit"]
    size = abs(lim[1] - lim[0] if c["op"] == "between" else lim)
    return 100 * margin(c, v) / size if size else None


def relaxed(new, old):
    """True when criterion `new` admits values that `old`, on the same quantity, did not."""
    if new["op"] != old["op"]:
        return False
    a, b = new["limit"], old["limit"]
    return a[0] < b[0] or a[1] > b[1] if new["op"] == "between" else a > b if new["op"] == "<=" else a < b


def verdict(rows):
    if not rows or any(r["result"] in ("not run", "out of date") for r in rows):
        return "inconclusive"
    return "supported" if all(r["result"] == "pass" for r in rows) else "refuted"


# ---------------------------------------------------------------- checks

def check(it_dir):
    """Problems that block a build, as a list of strings (empty when the report can be built)."""
    it_dir = Path(it_dir)
    errs = []
    if not (it_dir / "criteria.json").exists():
        return ["criteria.json missing"]
    lk = it_dir / "criteria.lock.json"
    if not lk.exists():
        errs.append("criteria are not locked: run `tool criteria lock` before running analyses")
    else:
        lock_data = read_json(lk)
        if sha(it_dir / "criteria.json") != lock_data["sha256"]:
            errs.append("criteria.json changed after it was locked")
        for r in evaluate(it_dir):
            if r.get("created") and r["created"] < lock_data["locked_at"]:
                errs.append(f"{r['id']}: its result was created {r['created']}, before the criteria were locked "
                            f"{lock_data['locked_at']}; re-run the analysis")
    rp = it_dir / "report.json"
    if not rp.exists():
        return errs + ["report.json missing"]
    rep = read_json(rp)
    for k in ("id", "title", "subject", "prepared_by", "summary", "blocks"):
        if k not in rep:
            errs.append(f"report.json needs '{k}'")
    blocks = rep.get("blocks", [])
    for i, b in enumerate(blocks):
        if b.get("type") not in BLOCKS:
            errs.append(f"block {i}: unknown type {b.get('type')!r}; use one of {sorted(BLOCKS)}")
        if b.get("type") == "figure" and not (it_dir / b.get("path", "")).exists():
            errs.append(f"block {i}: figure {b.get('path')} not found")
    if not any(b.get("type") == "assumptions" for b in blocks):
        errs.append("no assumptions block: list every estimated and measured input")
    # every reference must resolve
    import json
    text = json.dumps(rep)
    for m in REF.finditer(text):
        try:
            resolve_ref(m.group(1), m.group(2), it_dir)
        except Exception as e:  # noqa: BLE001
            errs.append(f"reference {m.group(0)} does not resolve: {type(e).__name__} {e}")
    rv = it_dir / "review.json"
    if rv.exists() and not str(read_json(rv).get("text", "")).strip():
        errs.append('review.json is a note: it needs "text"')
    return errs


# ---------------------------------------------------------------- HTML

class Doc:
    img = ""  # prefix of figure URLs

    def __init__(self, it_dir):
        self.dir = Path(it_dir)
        self.used = set()
        self.fig_n = 0
        self.tab_n = 0
        self.sec_n = 0
        self.sub_n = 0
        self.parts = []
        self.expand = False  # open the folded sections, for a full print

    def fold(self, title, fill):
        """A numbered section, closed until clicked (and closed in print unless `expand`); `fill()` writes its body."""
        self.sec_n += 1
        self.sub_n = 0
        self.parts.append(f'<details class="more"{" open" if self.expand else ""}><summary><h2>{self.sec_n}. {html.escape(title)}</h2></summary>')
        fill()
        self.parts.append("</details>")

    def sub(self, s):
        return substitute(str(s), self.dir, self.used)

    def use(self, file):
        """Record a file the report reads, for the provenance appendix."""
        self.used.add(str((self.dir / file).resolve()))

    def inline(self, s):
        s = html.escape(self.sub(s))
        s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
        return re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", s)

    def plain(self, s):
        """inline() for text whose references are already replaced, or belong to another iteration."""
        s = re.sub(r"`([^`]+)`", r"<code>\1</code>", html.escape(str(s)))
        return re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", s)

    def rich(self, s):
        """Paragraphs separated by blank lines; lines starting '- ' form a list."""
        out = []
        for para in str(s).split("\n\n"):
            lines = para.strip().split("\n")
            if all(line.startswith("- ") for line in lines):
                out.append("<ul>" + "".join(f"<li>{self.inline(line[2:])}</li>" for line in lines) + "</ul>")
            else:
                out.append(f"<p>{self.inline(' '.join(lines))}</p>")
        return "".join(out)

    def section(self, title, page_break=False):
        self.sec_n += 1
        self.sub_n = 0
        cls = ' class="pb"' if page_break else ""
        self.parts.append(f"<h2{cls}>{self.sec_n}. {html.escape(title)}</h2>")

    def heading(self, title):
        self.sub_n += 1
        self.parts.append(f"<h3>{self.sec_n}.{self.sub_n} {self.inline(title)}</h3>")

    def table(self, columns, rows, caption=None, cls="", ids=None):
        h = "".join(f"<th>{self.inline(c)}</th>" for c in columns)
        tr = [f' id="{html.escape(i)}"' for i in ids] if ids else [""] * len(rows)
        b = "".join(f"<tr{t}>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for t, r in zip(tr, rows))
        cap = ""
        if caption:
            self.tab_n += 1
            cap = f"<caption><b>Table {self.tab_n}.</b> {self.inline(caption)}</caption>"
        self.parts.append(f'<table class="{cls}">{cap}<thead><tr>{h}</tr></thead><tbody>{b}</tbody></table>')

    def figure(self, path, caption, width=None, notes=()):
        """An image, with `notes` ([{"at": [x %, y %], "text": ...}], references allowed) laid over it as labels."""
        self.fig_n += 1
        self.use(path)
        style = f' style="width:{width}"' if width else ""
        labels = "".join(f'<span class="note" style="left:{float(n["at"][0])}%;top:{float(n["at"][1])}%">{self.inline(n["text"])}</span>' for n in notes)
        img = f'<img src="{html.escape(self.img + path)}">'
        self.parts.append(f'<figure><span class="annotated"{style}>{img}{labels}</span><figcaption><b>Figure {self.fig_n}.</b> '
                          f"{self.inline(caption)}</figcaption></figure>")


def badge(word):
    cls = {"pass": "ok", "supported": "ok", "measured": "ok", "fail": "bad", "refuted": "bad", "overturned": "bad",
           "current": "ok", "accept": "ok", "yes": "ok", "no": "bad", "stale": "bad", "out of date": "bad", "checked": "ok"}.get(word, "na")
    return f'<b class="badge {cls}">{html.escape(word)}</b>'


def read_doc(f):
    """Parsed JSON file at path f, or None."""
    return read_json(f) if f.endswith(".json") and Path(f).exists() else None


def provenance(used, doc=read_doc, name=rel):
    """One row per result folder behind the referenced files and figures. `doc(path)` reads a JSON file
    (None when absent); `name(path)` is how a path is shown."""
    rows, seen = [], set()
    for f in sorted(used):
        p = Path(f)
        side = doc(f + ".json")
        meta = side if side is not None else doc(str(p.parent / "result.json"))
        if meta is None:
            meta = doc(f)
        sidecar = side is not None
        key = name(p) if sidecar else name(p.parent)
        if key in seen:
            continue
        seen.add(key)
        if meta is None or "tool" not in meta:
            rows.append([f"<code>{html.escape(name(p))}</code>", "", "", ""])
            continue
        ins = "<br>".join(f"<code>{html.escape(k)}</code> {v[:12]}" for k, v in meta.get("inputs", {}).items())
        rows.append([f"<code>{html.escape(key)}</code>", html.escape(meta["tool"]), ins,
                     html.escape(meta.get("created", ""))])
    return rows


def render_html(it_dir):
    it_dir = Path(it_dir)
    rep = read_json(it_dir / "report.json")
    rows = evaluate(it_dir)
    rv = read_json(it_dir / "review.json") if (it_dir / "review.json").exists() else None
    review = [{"kind": "human", "text": rv["text"], "abandoned": bool(rv.get("abandoned"))}] if rv else []
    page = render(Doc(it_dir), rep, read_json(it_dir / "criteria.json"), read_json(it_dir / "criteria.lock.json"),
                  rows, review, provenance, f"report/tool report build {rel(it_dir)}",
                  "<code>review.json</code> in the iteration folder")  # noqa: E501
    return page, rows, verdict(rows)


def signed(v, fmt=None):
    return format(v, "+" + fmt if (fmt or "").startswith((".", "0", ",")) else "+.3g")


def compare_table(d, rows, cmp):
    """The criteria table with each value against the parent iteration's and against its limit."""
    out, n = [], cmp["base"].rsplit("/", 1)[1]
    for r, m in zip(rows, cmp["metrics"]):
        unit = f" {r['unit']}" if r.get("unit") else ""
        val = lambda v: "—" if v is None else html.escape(format_value(v, r.get("fmt")) + unit)  # noqa: E731, B023
        limit = d.inline(r["limit_text"])
        if m["base_limit"]:
            limit += f'<div class="was">was {d.inline(m["base_limit"])}{" " + badge("relaxed") if m["relaxed"] else ""}</div>'
        change = "—" if m["change"] is None else \
            f'<span class="{m["trend"]}">{signed(m["change"], r.get("fmt"))}{"" if m["trend"] == "same" else " " + m["trend"]}</span>'
        out.append([f"<b>{r['id']}</b> {d.inline(r['text'])}", limit, val(r["measured"]), val(m["base"]), change,
                    "—" if m["margin_pct"] is None else f"{m['margin_pct']:+.1f}%", badge(r["result"])])
    d.table(["Criterion", "Limit", "Measured", f"Iteration {n}", "Change", "Margin", "Result"], out, cls="criteria")


SHOWN = 25  # parameter changes listed in a report


def changes(d, cmp, carried):
    """What the parent iteration asked for, and what this one changed."""
    P, n = d.parts.append, cmp["base"].rsplit("/", 1)[1]
    esc = lambda s: html.escape(str(s))  # noqa: E731
    d.heading(f"Carried from iteration {n}")
    items = []
    for r in carried["reviews"]:
        items.append(f"{'Note' if r['kind'] == 'human' else 'Agent note'}: {esc(r['text'])}")
    items += [f"Not met: <b>{esc(c['id'])}</b> {esc(c['text'])}: {esc(c['shown'] or c['result'])}, limit {esc(c['limit'])}"
              for c in carried["unmet_criteria"]]
    if carried["open_estimates"]:
        items.append("Still estimates: " + "; ".join(esc(a["quantity"]) for a in carried["open_estimates"]))
    P("<ul>" + "".join(f"<li>{i}</li>" for i in items) + "</ul>")
    d.heading(f"Changed since iteration {n}")
    if cmp["dropped_criteria"]:
        P(f"<p>Criteria of iteration {n} no longer checked:</p><ul>" + "".join(
            f"<li><b>{esc(c['id'])}</b> {esc(c['text'])} ({esc(c['limit'])}): {esc(c['reason'] or 'no reason given')}"
            f"{' (reason given after the criteria were locked)' if c['late'] else ''}</li>" for c in cmp["dropped_criteria"]) + "</ul>")
    if cmp["no_snapshot"]:
        P(f"<p>The sources cannot be compared: no source snapshot of {esc(' or '.join(cmp['no_snapshot']))}.</p>")
        return
    if not cmp["source_files"]:
        P("<p>The source files are the same.</p>")
        return
    rank = lambda p: (p["old"] is None, p["new"] is None)  # noqa: E731  (changed, then removed, then added)
    ps = sorted(cmp["parameters"], key=rank)
    many = len({p["file"] for p in ps}) > 1
    cell = lambda v: "—" if v is None else f"<code>{esc(v)}</code>"  # noqa: E731
    if ps:
        d.table(["Parameter", "Was", "Now"],
                [[f"<code>{esc(p['name'])}</code>" + (f'<div class="src">{esc(p["file"])}</div>' if many else ""),
                  cell(p["old"]), cell(p["new"])] for p in ps[:SHOWN]], cls="params")
    if len(ps) > SHOWN:
        P(f"<p>{len(ps) - SHOWN} more: <code>tool compare {esc(cmp['iteration'])} {esc(cmp['base'])}</code>.</p>")
    P("<p>Source files: " + ", ".join(
        f"<code>{esc(f['path'])}</code> " + (f"(+{f['lines_added']} −{f['lines_removed']})" if f["change"] == "modified"
                                             else f["change"]) for f in cmp["source_files"]) + ".</p>")


def runs_table(d, runs):
    """Criteria that failed on the way, or whose result moved when the check changed: their runs since the lock."""
    esc = lambda s: html.escape(str(s))  # noqa: E731
    d.heading("Runs since the criteria were locked")
    d.parts.append("<p>Criteria that failed at least once, or whose result moved when the check was changed. Runs that repeat the value before them are left out.</p>")
    rows = []
    for h in runs:
        for i, r in enumerate(h["runs"]):
            said = "not recorded" if r["checks"] is None else "<br>".join(esc(c) for c in r["checks"]) or "—"
            rows.append([f"<b>{esc(h['id'])}</b> {d.inline(h['text'])}" if not i else "", esc(r["created"][:16].replace("T", " ")),
                         esc(r["shown"]), badge(r["result"]), said])
    d.table(["Criterion", "Run", "Value", "Result", "Check changed since the run before"], rows, cls="runs")


def trials_table(d, trials):
    """Variants tried beside the design, with the criteria that came out differently. `trials` is web.trial_summary()."""
    esc = lambda s: html.escape(str(s))  # noqa: E731
    d.heading("Design trials")
    d.parts.append("<p>Variants run on a copy of the design. They are not evidence for the criteria. “Differs by” compares each with the design as it "
                   "is now; criteria that every variant left alone are not shown. Measures are compared, not judged: the best of each is in bold.</p>")
    def cell(r, c):
        """The value, shaded by how much of the criterion's margin it uses: red past the limit, amber within 10 % of it."""
        if r is None or r["shown"] is None:
            return "—"
        p = margin_pct(c, r["measured"]) if isinstance(r.get("measured"), (int, float)) and isinstance(c.get("limit"), (int, float, list)) else None
        heat = "bad" if r["result"] == "fail" else "near" if p is not None and p < 10 else "ok" if p is not None else ""
        return f'<span class="heat {heat}">{esc(r["shown"])}</span>'
    ms, top = trials.get("measures", []), trials.get("best", [])

    def measure(r, i, col):
        """A measure's value; the best of its row in bold."""
        if not r or r.get("shown") is None:
            return "—"
        return f"<b>{esc(r['shown'])}</b>" if col in top[i] else esc(r["shown"])
    rows = [["<b>This design</b>", "—", *(cell(r, r) for r in trials["now"]), *(measure(m, i, 0) for i, m in enumerate(ms))]]
    for n, t in enumerate(trials["rows"], 1):
        said = (f'<b><a href="{esc(t["href"])}">{esc(t["name"])}</a></b>' if t.get("href") else f"<b>{esc(t['name'])}</b>") + (f'<div class="src">{esc(t["note"])}</div>' if t["note"] else "")
        cells = [cell(r, c) for r, c in zip(t["cells"], trials["now"])] + [measure(r, i, n) for i, r in enumerate(t.get("measures", []))]
        rows.append([said, "<br>".join(t["differs"]) or "nothing", *cells]
                    if not t["failed"] else [said, "<br>".join(t["differs"]) + f"<br>stopped at <code>{esc(t['failed'])}</code>", *cells])
    unit = lambda m: f", {m['unit']}" if m.get("unit") else ""  # noqa: E731
    d.table(["Variant", "Differs by", *(f"{r['id']} {r['text']} ({r['limit_text']})" for r in trials["now"]),
             *(f"{m['id']} {m['text']}{unit(m)} ({m['better']} is better)" if m.get("better") else f"{m['id']} {m['text']}{unit(m)}" for m in ms)],
            rows, cls="trials")


def ranges_tables(d, fx):
    """Estimates at the ends of their ranges, what to settle first on top. `fx` is estimates.effects()."""
    import estimates
    esc = lambda s: html.escape(str(s))  # noqa: E731
    d.heading("Estimates at the ends of their ranges")
    d.parts.append("<p>The checks were run again on copies of the design with the estimates at the ends of their ranges. Where an end was left out, calculated or run together with others, the row says so. The list is in the order to settle "
                   "them: first those that overturn a result, then by the share of a criterion's margin that they use up, where 100% reaches the limit.</p>")
    rows = []
    for e in fx["estimates"]:
        worst = e["effects"][:max(1, sum(x["flips"] for x in e["effects"]))]
        share = "—" if not worst else "over" if e["used"] > 20 else f"{100 * e['used']:.0f}%"
        state = estimates.how(e)
        state += [f"not tested against {', '.join(e['untested'])}"] if e["untested"] else []
        what = "<br>".join(f"<b>{esc(x['criterion'])}</b> {esc(x['now'])} → {esc(x['shown'])} {esc(x['unit'])} at {esc(x['at_end'])} (limit {esc(x['limit'])})"
                           + (f", reached at about {esc(x['at'])}" if x["at"] else "") + (" " + badge("overturned") if x["flips"] else "") for x in worst) or "no effect on any criterion"
        rows.append([f"<b>{esc(e['quantity'])}</b><div class=\"src\">{esc(e['basis'])}</div>", f"{esc(estimates.amount(e, e['value']))}<br>{esc(estimates.amount(e, e['low']))} to {esc(estimates.amount(e, e['high']))}",
                     share, what + (f"<div class=\"src\">{esc('; '.join(state))}</div>" if state else ""), esc(e["settle"])])
    d.table(["Estimate and what its range rests on", "Used, and range", "Margin used", "Largest effect", "To settle it"], rows, cls="ranges")
    if fx["criteria"]:
        mark = lambda v, bad: "—" if v is None else esc(v) + (" " + badge("fail") if bad else "")  # noqa: E731
        d.table(["Criterion", "Limit", "Design", "Added up", "Root sum of squares", "Run"],
                [[f"<b>{esc(c['id'])}</b> {d.plain(c['text'])}", esc(c["limit"]), esc(c["now"]), mark(c["sum"], c["sum_fails"]), mark(c["root"], c["root_fails"]), mark(c["run"], c["run_fails"])]
                 for c in fx["criteria"]], "All estimates at once, each at its worse end. Added up is the worst case; root sum of squares is closer to what independent errors give. "
                "A run is made where only several together could overturn the result, and to confirm calculated ranges.", cls="faults")


def trust(d, x):
    """What stands behind the results: fault tests, what the checks let pass, how they changed, and what is still open."""
    esc, P = (lambda s: html.escape(str(s))), d.parts.append
    if x["ranges"]["estimates"]:
        ranges_tables(d, x["ranges"])
    if x["faults"]:
        d.heading("Deliberate faults")
        P("<p>Each fault was put into a copy of the design, and the criterion named had to fail.</p>")
        d.table(["Fault", "Criterion", "Limit", "Design", "With the fault", "Caught"],
                [[esc(f["name"]), f"<b>{esc(f['criterion'])}</b> {d.inline(f['text'])}", esc(f["limit"]), esc(f["now"] or "—"), esc(f["shown"] or "no result"),
                  badge("yes" if f["caught"] else "no") + (" " + badge("other check") if f["stale"] else "")] for f in x["faults"]], cls="faults")
    if x["allowances"]:
        d.heading("What the checks let pass")
        d.table(["Allowed", "Limit", "Found", "Why"], [[esc(a["what"]), esc(a["limit"]), esc(a["found"]), esc(a["why"])] for a in x["allowances"]], cls="allow")
    for base, changes in x["rules"]:
        d.heading(f"Checks changed since {base}")
        val = lambda v: "—" if v is None else f"<code>{esc(v if len(v) < 160 else v[:157] + '...')}</code>"  # noqa: E731
        named = [c for c in changes if c["old"] is not None or c["new"] is not None]
        code = {}
        for c in changes:
            if c not in named:
                code.setdefault(c["file"], []).append(c["name"])
        if named:
            d.table(["Rule", "Was", "Now"], [[f"<code>{esc(c['name'])}</code><div class=\"src\">{esc(c['file'])}</div>", val(c["old"]), val(c["new"])] for c in named], cls="params")
        if code:
            P("<p>Functions changed: " + "; ".join(f"<code>{esc(f)}</code> ({esc(', '.join(n))})" for f, n in code.items()) + ".</p>")
    if x["estimates"]:
        d.heading("Estimates in the parts used")
        P("<p>Still estimates there, and not settled here.</p>")
        d.table(["Quantity", "Value", "Source", "From"], [[d.plain(e[k]) for k in ("quantity", "value", "source", "from")] for e in x["estimates"]], cls="params")


def block(d, b, anchors):
    """One block of the author's report."""
    P, t, start = d.parts.append, b["type"], len(d.parts)
    if t == "section":
        d.section(b["title"], b.get("page_break", False))
    elif t == "text":
        if b.get("heading"):
            d.heading(b["heading"])
        P(d.rich(b["body"]))
    elif t == "list":
        if b.get("heading"):
            d.heading(b["heading"])
        P("<ul>" + "".join(f"<li>{d.inline(i)}</li>" for i in b["items"]) + "</ul>")
    elif t == "figure":
        d.figure(b["path"], b["caption"], b.get("width"), b.get("notes", ()))
    elif t == "table":
        if b.get("heading"):
            d.heading(b["heading"])
        d.table(b["columns"], [[d.inline(c) for c in r] for r in b["rows"]], b.get("caption"))
    elif t == "open":
        d.heading(b.get("heading", "Left open, and answered"))
        open_tables(d, b["items"])
    elif t == "assumptions":
        d.heading(b.get("heading", "Assumptions and estimates"))
        d.table(["Quantity", "Value", "Status", "Source"],
                [[d.inline(a["quantity"]), d.inline(a["value"]) + (f'<div class="src">tested {html.escape(a["tested"])}</div>' if a.get("tested") else ""), badge(a["status"]), d.inline(a["source"])]
                 for a in b["items"]])
    if anchors:
        d.parts[start:] = [f'<div id="{html.escape(b["key"])}">' + "".join(d.parts[start:]) + "</div>"]


def open_tables(d, items):
    """An open block as two tables: what this iteration answered (the question, then what was done), and what it leaves open
    (items it carries and new ones). Each answer shows the item it answers, found back through carried answers ("origin"),
    with the iteration that raised it and how many have carried it, so a reader never has to follow an id."""
    def question(i):
        o = i.get("origin")
        if "from" not in i:
            return d.inline(i["text"]) + (f'<div class="src">owed by {html.escape(i["part"])}</div>' if i.get("part") else "")
        if not o:
            return f'<span class="src">item {html.escape(str(i["from"]))}, not found</span>'
        age = o["carried"] + (i.get("status") == "carried")
        since = f'raised in {html.escape(o["raised"])}' + (f", carried {age} time{'s' * (age != 1)}" if age else "")
        return d.inline(o["text"] or "") + f'<div class="src">{badge(o["kind"] or "")} {since}</div>'
    done = [i for i in items if "from" in i and i.get("status") != "carried"]
    left = [i for i in items if "from" not in i or i.get("status") == "carried"]
    if done:
        d.table(["Answered here", "Item", "What was done"], [[badge(i.get("status", "")), question(i), d.inline(i.get("how", ""))] for i in done])
    if left:
        d.table(["Still open", "Item", "Note"],
                [[badge("carried" if "from" in i else i.get("kind", "")), question(i), d.inline(i.get("how", "")) if "from" in i else "new"] for i in left])


AUDIT = ("the checks differ from",)  # warnings that go with the detail rather than the decision


def split_notes(notes):
    """store.warnings() as (audit, not finished, before you decide): the detail, the agent's work left, and what the person
    judges. The report and the craft page count them alike."""
    import store
    audit = [n for n in notes if (store.CATEGORIES.get(n.cat, ("",))[0] == "audit" if hasattr(n, "cat") else n.startswith(AUDIT))]
    todo = [n for n in notes if n not in audit and store.for_agent(n)]
    return audit, todo, [n for n in notes if n not in audit and n not in todo]
NEAR = 0.5  # share of a criterion's margin an estimate's range must use to be named in the results


def glance(d, x):
    """The trust evidence in a few lines: faults caught, and the estimates that come near a limit without overturning it
    (those that overturn one are among the warnings)."""
    esc, P = (lambda s: html.escape(str(s))), d.parts.append
    lines = []
    if x["faults"]:
        caught = sum(f["caught"] and not f["stale"] for f in x["faults"])
        missed = [f["name"] for f in x["faults"] if not f["caught"] or f["stale"]]
        lines.append(f"Deliberate faults: <b>{caught} of {len(x['faults'])}</b> caught" + (f"; not caught or out of date: {esc('; '.join(missed))}" if missed else "") + ".")
    fx = x["ranges"]["estimates"]
    if fx:
        near = [e for e in fx if e["effects"] and not any(f["flips"] for f in e["effects"]) and e["used"] >= NEAR]
        lines.append(f"Estimates run at the ends of their ranges: {len(fx)}, of which {sum(any(f['flips'] for f in e['effects']) for e in fx)} could overturn a result.")
        lines += [f"Near a limit: <b>{esc(e['quantity'])}</b> uses {100 * e['used']:.0f}% of the margin of "
                  f"{esc(e['effects'][0]['criterion'])} ({esc(e['effects'][0]['now'])} → {esc(e['effects'][0]['shown'])} {esc(e['effects'][0]['unit'])}, limit {esc(e['effects'][0]['limit'])})." for e in near]
    if lines:
        d.heading("How far to trust it")
        P("<ul>" + "".join(f"<li>{s}</li>" for s in lines) + "</ul><p>The detail is in Behind the results, below.</p>")


def render(d, rep, crit, lock_data, rows, review, prov, rebuild, review_where, anchors=False, parts=(), compare=None,
           carried=None, runs=(), notes=(), trials=None, behind=None, views=()):
    """The report page. `d` is a Doc (it resolves references and figures); `prov(used)` gives the provenance
    rows; `anchors` adds ids to blocks (their `key`), criteria rows and the criteria and review sections;
    `parts` are the "Parts used" rows (role, iteration HTML, hypothesis, current); `compare` and
    `carried` are store.compare() and store.carried() with the parent iteration; `review` is store.reviews(), the notes on it, newest first; `views` store.views(), the assembly's pictures;
    `runs` is store.notable(), `notes` store.warnings(), `trials` web.trial_summary() and `behind` web.behind()."""
    v = verdict(rows)
    head, dirty = git_commit()
    P = d.parts.append
    open_ = [e for e in (behind or {}).get("ranges", {}).get("estimates", ()) if any(x["flips"] for x in e["effects"])]
    hint = f"{len(open_)} estimate{'s' * (len(open_) > 1)} could overturn it" if open_ and v == "supported" else ""

    P(f"""<header><div class="kicker">Design iteration report · {d.inline(rep['subject'])}</div>
<h1>{html.escape(rep['id'])}: {d.inline(rep['title'])}</h1>
<table class="meta"><tr>
<td><span>Built</span>{datetime.date.today().isoformat()}</td>
<td><span>Commit</span><code>{head}</code>{' (CAD modified)' if dirty else ''}</td>
<td><span>Prepared by</span>{d.inline(rep['prepared_by'])}</td>
<td><span>Previous</span>{d.inline(rep.get('previous') or 'none')}</td>
<td><span>Hypothesis</span>{badge(v)}{f'<div class="src">{hint}</div>' if hint else ''}</td>
{"<td><span>Status</span>" + badge("abandoned") + "</td>" if any(r["abandoned"] for r in review) else ""}
</tr></table></header>""")

    def crit_value(r):
        return "—" if r["measured"] is None else html.escape(format_value(r["measured"], r.get("fmt")) +
                                                             (f" {r['unit']}" if r.get("unit") else ""))

    d.section("Summary")
    P(d.rich(rep["summary"]))
    shown = {b.get("path") for b in rep["blocks"] if b["type"] == "figure"}
    views = [v for v in views if v["path"] not in shown]
    for part, head in ((True, "The part's subassembly"), (False, "Assembly")):  # the part's own views, then the craft's
        vs = [v for v in views if bool(v.get("part")) == part]
        if grid := [v for v in vs if not v.get("section")]:
            d.heading(head)
            P('<div class="views">')
            for v in grid:
                d.figure(v["path"], v["caption"])
            P("</div>")
        for sec in dict.fromkeys(v["section"] for v in vs if v.get("section")):   # views with a section of their own, below the grid:
            these = [v for v in vs if v.get("section") == sec]                    # one full width, several two to a row
            d.heading(sec)
            P('<div class="view-wide">' if len(these) == 1 else '<div class="views">')
            for v in these:
                d.figure(v["path"], v["caption"])
            P("</div>")
    folded = []  # author blocks that hold bulk detail, shown in a folded section
    for b in rep["blocks"]:
        if b["type"] == "assumptions":
            folded.append(b)
        else:
            block(d, b, anchors)

    d.section("Results")
    if compare:
        compare_table(d, rows, compare)
    else:
        d.table(["Criterion", "Limit", "Measured", "Result"],
                [[f"<b>{r['id']}</b> {d.inline(r['text'])}", d.inline(r["limit_text"]), crit_value(r),
                  badge(r["result"])] for r in rows], cls="criteria")
    audit, todo, mine = split_notes(notes)
    if todo:
        d.heading("Not finished")
        P("<p>Work the agent has not done yet; the report check refuses a hand-over until it is.</p>")
        P("<ul>" + "".join(f"<li>{d.plain(n)}</li>" for n in todo) + "</ul>")
    if mine:
        d.heading("Before you decide")
        P("<ul>" + "".join(f"<li>{d.plain(n)}</li>" for n in mine[:5]) + "</ul>")
        if len(mine) > 5:
            P(f'<details class="more"><summary>{len(mine) - 5} more</summary><ul>' + "".join(f"<li>{d.plain(n)}</li>" for n in mine[5:]) + "</ul></details>")
    if behind:
        glance(d, behind)

    if anchors:
        P('<a id="review"></a>')
    d.section("Notes")
    P("<p>To go on, ask for the next iteration: that it follows this one is the record. A note, which the next iteration "
      f"reads, goes in {review_where}; mark a dead end abandoned so that the next iteration does not follow it.</p>")
    if review:
        P("<ul>" + "".join(f"<li>{'Agent' if r['kind'] == 'agent' else html.escape(r.get('reviewer') or 'Person')}"
                           f"{' (' + html.escape(r['created'][:10]) + ')' if r.get('created') else ''}: {html.escape(r['text'])}"
                           f"{' ' + badge('abandoned') if r['abandoned'] else ''}</li>" for r in review) + "</ul>")

    P('<h2 class="detail">Detail</h2>')
    if compare:
        d.fold(f"Changes from iteration {compare['base'].rsplit('/', 1)[1]}", lambda: changes(d, compare, carried))

    def intent():
        d.heading("Intent")
        P(d.rich(crit["intent"] or "Not written yet."))
        d.heading("Hypothesis")
        P(f"<blockquote>{d.rich(crit['hypothesis'] or 'Not written yet.')}</blockquote>")
        if anchors:
            P('<a id="criteria"></a>')
        d.heading("Acceptance criteria")
        P("<p>The hypothesis is supported only if every criterion passes. " + (
            f"The criteria were locked at {html.escape(lock_data['locked_at'])}, before the results they test were "
            f"produced (criteria.json sha256 <code>{lock_data['sha256'][:12]}</code>)." if lock_data["locked_at"]
            else "These criteria are a draft: they are not locked yet.") + "</p>")
        d.table(["ID", "Criterion", "Limit", "Basis and value source"],
                [[r["id"], d.inline(r["text"]), d.inline(r["limit_text"]),
                  d.inline(r["basis"]) + f'<div class="src"><code>{html.escape(r["value"])}</code></div>']
                 for r in crit["criteria"]], cls="critdef", ids=[r["id"] for r in crit["criteria"]] if anchors else None)
        if parts:
            d.heading("Parts used")
            d.table(["Role", "Iteration", "Hypothesis", "Current"], parts)
    d.fold("Intent, hypothesis and criteria", intent)
    if folded:
        d.fold("Assumptions", lambda: [block(d, b, anchors) for b in folded])
    if trials:
        d.fold("Design trials", lambda: trials_table(d, trials))
    if runs:
        d.fold("Runs since the criteria were locked", lambda: runs_table(d, runs))
    def behind_():
        if behind:
            trust(d, behind)
        if audit:
            d.heading("Checks that differ from those of the parts used")
            P("<ul>" + "".join(f"<li>{d.plain(n)}</li>" for n in audit) + "</ul>")
    if audit or behind and any(behind["ranges"]["estimates"] if k == "ranges" else x for k, x in behind.items()):
        d.fold("Behind the results", behind_)

    # criteria sources count as used
    for c in crit["criteria"]:
        d.use(c["value"].split(":", 1)[0])

    def prov_():
        P(f"<p>Rebuild: <code>{html.escape(rebuild)}</code>. Each analysis folder records "
          "the tool, its inputs with sha256 hashes, and when it ran.</p>")
        d.table(["Result", "Tool", "Inputs (sha256, first 12)", "Created"], prov(d.used))
        P(f"<p>Commit <code>{head}</code>. CAD working tree: "
          f"{html.escape('clean' if not dirty else 'modified: ' + dirty.replace(chr(10), '; '))}.</p>")
    d.fold("Provenance", prov_)

    css = (HERE / "report.css").read_text()
    return (f"<!doctype html><html><head><meta charset='utf-8'><title>{html.escape(rep['id'])}</title>"
            f"<style>{css}</style></head><body>{''.join(d.parts)}</body></html>")


def print_pdf(html_path, pdf):
    """Headless Chrome prints the HTML file to `pdf`."""
    pdf.unlink(missing_ok=True)
    r = sh(CHROME, "--headless=new", "--disable-gpu", "--no-pdf-header-footer", f"--print-to-pdf={pdf}",
           html_path.as_uri())
    if not pdf.exists():
        raise RuntimeError(r.stderr)


def build(it_dir):
    it_dir = Path(it_dir).resolve()
    errs = check(it_dir)
    if errs:
        raise SystemExit("cannot build:\n  " + "\n  ".join(errs))
    page, rows, v = render_html(it_dir)
    rep = read_json(it_dir / "report.json")
    html_path = it_dir / "report.html"
    html_path.write_text(page)
    pdf = it_dir / f"{rep['id']}-report.pdf"
    print_pdf(html_path, pdf)
    write_json(it_dir / "verdict.json", {"verdict": v, "criteria": rows, "built": now()})
    return pdf, rows, v
