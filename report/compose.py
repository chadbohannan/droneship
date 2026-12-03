"""Criteria locking and evaluation, and the block renderer: report.json -> HTML -> PDF.

An iteration folder holds:
  criteria.json       intent, hypothesis and acceptance criteria, written before any analysis
  criteria.lock.json  hash and time of criteria.json, made by `tool criteria lock`
  report.json         the agent's blocks
  review.json         the reviewer's decision (optional, written by a person)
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
BLOCKS = {"section", "text", "figure", "table", "list", "assumptions"}
DECISIONS = {"accept": "Accept: hypothesis and design stand; proceed",
             "revise": "Revise: run the recommended next iteration, with the changes below",
             "reject": "Reject: abandon this direction",
             "more-data": "More data: measure or test before deciding"}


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


def verdict(rows):
    if any(r["result"] == "not run" for r in rows):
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
    if rv.exists() and read_json(rv).get("decision") not in (None, *DECISIONS):
        errs.append(f"review.json decision must be one of {sorted(DECISIONS)}")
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

    def sub(self, s):
        return substitute(str(s), self.dir, self.used)

    def use(self, file):
        """Record a file the report reads, for the provenance appendix."""
        self.used.add(str((self.dir / file).resolve()))

    def inline(self, s):
        s = html.escape(self.sub(s))
        s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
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

    def figure(self, path, caption, width=None):
        self.fig_n += 1
        self.use(path)
        style = f' style="width:{width}"' if width else ""
        self.parts.append(f'<figure><img src="{html.escape(self.img + path)}"{style}><figcaption><b>Figure {self.fig_n}.</b> '
                          f"{self.inline(caption)}</figcaption></figure>")


def badge(word):
    cls = {"pass": "ok", "supported": "ok", "measured": "ok", "fail": "bad", "refuted": "bad",
           "current": "ok", "accept": "ok", "stale": "bad"}.get(word, "na")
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
    review = read_json(it_dir / "review.json") if (it_dir / "review.json").exists() else {}
    page = render(Doc(it_dir), rep, read_json(it_dir / "criteria.json"), read_json(it_dir / "criteria.lock.json"),
                  rows, review, provenance, f"report/tool report build {rel(it_dir)}",
                  "<code>review.json</code> in the iteration folder")
    return page, rows, verdict(rows)


def render(d, rep, crit, lock_data, rows, review, prov, rebuild, review_where, anchors=False, parts=()):
    """The report page. `d` is a Doc (it resolves references and figures); `prov(used)` gives the provenance
    rows; `anchors` adds ids to blocks (their `key`), criteria rows and the criteria and review sections;
    `parts` are the "Parts used" rows (role, iteration HTML, hypothesis, review, current)."""
    v = verdict(rows)
    head, dirty = git_commit()
    P = d.parts.append

    P(f"""<header><div class="kicker">Design iteration report · {d.inline(rep['subject'])}</div>
<h1>{html.escape(rep['id'])}: {d.inline(rep['title'])}</h1>
<table class="meta"><tr>
<td><span>Built</span>{datetime.date.today().isoformat()}</td>
<td><span>Commit</span><code>{head}</code>{' (CAD modified)' if dirty else ''}</td>
<td><span>Prepared by</span>{d.inline(rep['prepared_by'])}</td>
<td><span>Previous</span>{d.inline(rep.get('previous') or 'none')}</td>
<td><span>Hypothesis</span>{badge(v)}</td>
<td><span>Review</span>{badge(review.get('decision') or 'pending')}</td>
</tr></table></header>""")

    def crit_value(r):
        return "—" if r["measured"] is None else html.escape(format_value(r["measured"], r.get("fmt")) +
                                                             (f" {r['unit']}" if r.get("unit") else ""))

    d.section("Summary")
    P(d.rich(rep["summary"]))
    d.table(["Criterion", "Limit", "Measured", "Result"],
            [[f"<b>{r['id']}</b> {d.inline(r['text'])}", d.inline(r["limit_text"]), crit_value(r), badge(r["result"])]
             for r in rows], cls="criteria")

    d.section("Intent and hypothesis")
    d.heading("Intent")
    P(d.rich(crit["intent"]))
    d.heading("Hypothesis")
    P(f"<blockquote>{d.rich(crit['hypothesis'])}</blockquote>")
    if anchors:
        P('<a id="criteria"></a>')
    d.heading("Acceptance criteria")
    P(f"<p>The hypothesis is supported only if every criterion passes. The criteria were locked at "
      f"{html.escape(lock_data['locked_at'])}, before the results they test were produced "
      f"(criteria.json sha256 <code>{lock_data['sha256'][:12]}</code>).</p>")
    d.table(["ID", "Criterion", "Limit", "Basis and value source"],
            [[r["id"], d.inline(r["text"]), d.inline(r["limit_text"]),
              d.inline(r["basis"]) + f'<div class="src"><code>{html.escape(r["value"])}</code></div>']
             for r in crit["criteria"]], cls="critdef", ids=[r["id"] for r in crit["criteria"]] if anchors else None)
    if parts:
        d.heading("Parts used")
        d.table(["Role", "Iteration", "Hypothesis", "Review", "Current"], parts)

    for b in rep["blocks"]:
        t, start = b["type"], len(d.parts)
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
            d.figure(b["path"], b["caption"], b.get("width"))
        elif t == "table":
            if b.get("heading"):
                d.heading(b["heading"])
            d.table(b["columns"], [[d.inline(c) for c in r] for r in b["rows"]], b.get("caption"))
        elif t == "assumptions":
            d.heading(b.get("heading", "Assumptions and estimates"))
            d.table(["Quantity", "Value", "Status", "Source"],
                    [[d.inline(a["quantity"]), d.inline(a["value"]), badge(a["status"]), d.inline(a["source"])]
                     for a in b["items"]])
        if anchors:
            d.parts[start:] = [f'<div id="{html.escape(b["key"])}">' + "".join(d.parts[start:]) + "</div>"]

    if anchors:
        P('<a id="review"></a>')
    d.section("Reviewer decision", page_break=True)
    P("<p>The design loop does not continue until a person records a decision, here or in "
      f"{review_where}, which the next iteration reads.</p>")
    box = lambda k: "☒" if review.get("decision") == k else "☐"  # noqa: E731
    line = '<div class="line"></div>'
    P('<table class="review">'
      f"<tr><th>Decision</th><td>{'<br>'.join(f'{box(k)} {html.escape(t)}' for k, t in DECISIONS.items())}</td></tr>"
      f"<tr><th>Comments on the criteria and limits</th><td>{html.escape(review.get('criteria_comment', '')) or line}</td></tr>"
      f"<tr><th>Changes requested</th><td>{html.escape(review.get('changes', '')) or line * 3}</td></tr>"
      f"<tr><th>Reviewer</th><td>{html.escape(review.get('reviewer', '')) or line}</td></tr>"
      f"<tr><th>Date</th><td>{html.escape(review.get('date', '')) or line}</td></tr></table>")

    # criteria sources count as used
    for c in crit["criteria"]:
        d.use(c["value"].split(":", 1)[0])
    P('<h2 class="pb">Appendix: provenance</h2>')
    P(f"<p>Rebuild: <code>{html.escape(rebuild)}</code>. Each analysis folder records "
      "the tool, its inputs with sha256 hashes, and when it ran.</p>")
    d.table(["Result", "Tool", "Inputs (sha256, first 12)", "Created"], prov(d.used))
    P(f"<p>Commit <code>{head}</code>. CAD working tree: "
      f"{html.escape('clean' if not dirty else 'modified: ' + dirty.replace(chr(10), '; '))}.</p>")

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
