"""Store reports: the compose.py renderer fed from the store, a local web view that updates live, and PDF export.

  /                         projects and parts
  /PROJECT/PART             the part's iteration tree
  /PROJECT/PART/N           the report (anchors: block keys, C1.., #criteria, #review)
  /PROJECT/PART/N.json      store.show()
  /PROJECT/PART/N.pdf       the report printed by headless Chrome
  /PROJECT/PART/N/files/P   a stored file
  /PROJECT/PART/N/try/NAME  a design trial: what it changed, its criteria and measures, and every figure it made
  /PROJECT/PART/N/try/NAME/files/P   a file of that trial
  /PROJECT/PART/N/events    server-sent events: 'change' when the iteration's data changes
  /jobs                     the scheduler's jobs, live: plans, their steps and the work under each, with a cancel button
  /jobs.json                the same as data (scheduler.Scheduler.list)
  POST /db                  the database's one owner (storedb.py)
  POST /jobs                the machine's scheduler for heavy work (scheduler.py, client jobs.py)
"""
import html
import json
import mimetypes
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote

import compose
import estimates
import scheduler
import store
import storedb
from common import HERE, REF, format_value


class StoreDoc(compose.Doc):
    """Doc whose references and figures come from the store; `used` holds paths relative to the iteration."""

    def __init__(self, db, it, img=""):
        super().__init__(".")
        self.db, self.it, self.img = db, it, img

    def sub(self, s):
        def repl(m):
            self.use(m.group(1))
            return format_value(store.value(self.db, self.it, f"{m.group(1)}:{m.group(2)}")[0], m.group(3))
        return REF.sub(repl, str(s))

    def use(self, file):
        self.used.add(file)


def parts_used(db, it):
    """Rows of the "Parts used" table: one per dependency, flagged when the part has a newer iteration."""
    rows = []
    for dep in store.dependencies(db, it):
        on = store.find(db, dep["iteration"])
        new = dep["newer"]
        rows.append([html.escape(dep["role"] or "—"), f'<a href="{dep["url"]}">{html.escape(dep["iteration"])}</a>',
                     compose.badge(compose.verdict(store.evaluate(db, on))),
                     compose.badge("stale") + f" {html.escape(new)} is newer" if new else compose.badge("current")])
    return rows


def trial_summary(db, it, most=6, link=None):
    """The design trials for the report: the criteria whose value some variant changed, every measure, and each variant's.
    `best` gives, per measure, the columns (0 the design, then each trial) that do best. None without trials. With `link`, a
    prefix such as "7/try/", each variant carries the address of its own page (the web view; the PDF has no trial pages)."""
    ts = store.trials(db, it)
    if not ts:
        return None
    reqs = store.uncovered(db, it)
    now = [{**r, "shown": format_value(r["measured"], r.get("fmt")) if r["measured"] is not None else None} for r in store.evaluate(db, it) + reqs]
    rows = [store.trial_rows(db, it, t) for t in ts]
    cells = [r[:len(now)] for r in rows]
    ms = store.measured(db, it)
    mcells = [r[len(now):] for r in rows]
    differ = [i for i, r in enumerate(now) if any(c[i]["shown"] not in (None, r["shown"]) for c in cells)]
    esc, short = (lambda s: html.escape(str(s))), (lambda v: v if len(v) < 60 else v[:57] + "...")

    def differs(t):
        out = [f"<code>{esc(n)}</code>" + (f" {esc(short(a))}, not {esc(short(b))}" if a and b else " changed" if not a and not b else " added" if a else " missing")
               for n, a, b in store.trial_changes(db, it, t)]
        return out[:most] + ([f"and {len(out) - most} more"] if len(out) > most else [])
    best = [store.best([m["measured"]] + [c[i]["measured"] for c in mcells], m.get("better")) for i, m in enumerate(ms)]
    return {"now": [now[i] for i in differ], "measures": ms, "best": best,
            "rows": [{"name": t["name"], "href": link and link + t["name"], "note": t["note"], "failed": t["failed_step"], "differs": differs(t),
                      "cells": [c[i] for i in differ], "measures": m} for t, c, m in zip(ts, cells, mcells)]}


def behind(db, it):
    """What stands behind the results, for the report's section of that name."""
    try:
        fx = estimates.effects(db, it)
    except ValueError:  # store.warnings() reports it
        fx = {"estimates": [], "criteria": []}
    return {"ranges": fx, "faults": store.faults(db, it), "allowances": store.allowances(db, it), "estimates": store.inherited_estimates(db, it),
            "rules": [(store.address(b), c) for b in store.builds_on(db, it) if (c := store.rule_changes(db, it, b))]}


def render(db, it, img="", full=False, link=None):
    """Report HTML of a store iteration; figure URLs are `img` + path; `full` opens the folded sections."""
    meta = json.loads(it["meta"])
    c = db.execute("SELECT * FROM criteria WHERE iteration_id=?", (it["id"],)).fetchone()
    up = store.parent(db, it)
    # a new iteration is readable before its meta and criteria are written
    rep = dict({"title": "(untitled)", "subject": store.address(it), "prepared_by": "—", "summary": "",
                "previous": store.address(up) if up else None}, **meta, id=store.address(it),
               blocks=[dict(json.loads(b["body"]), type=b["type"], key=b["key"]) for b in store.blocks(db, it)])
    d = StoreDoc(db, it, img)
    d.expand = full
    said = behind(db, it)
    span = {e["id"]: estimates.span(e) for e in said["ranges"]["estimates"] if estimates.span(e)}
    for b in rep["blocks"]:
        for i in b["items"] if b["type"] == "open" else ():
            if "from" in i:
                i["origin"] = store.origin(db, i["from"])
        for a in b["items"] if b["type"] == "assumptions" else ():
            ids = [a["range"]] if isinstance(a.get("range"), str) else a.get("range") or ()
            a["tested"] = "; ".join(span[i] for i in ids if i in span)
    return compose.render(d, rep, json.loads(c["doc"]) if c else {"intent": "", "hypothesis": "", "criteria": []},
                          {"locked_at": c and c["locked_at"], "sha256": c and c["sha256"]},
                          store.evaluate(db, it), store.reviews(db, it),
                          lambda used: compose.provenance(used, lambda f: store.file_doc(db, it, f), str),
                          f"report/tool report build {store.address(it)}", "<code>tool note add</code>",
                          anchors=True, parts=parts_used(db, it),
                          compare=store.compare(db, it, up) if up else None, carried=store.carried(db, it), runs=store.notable(db, it),
                          notes=store.warnings(db, it), trials=trial_summary(db, it, link=link), behind=said, views=store.views(db, it))


def build(db, it, out=None, full=False):
    """PDF of a store iteration: its files are checked out into the workspace, beside report.html. The detail sections
    print closed, or open with `full`."""
    store.refresh(db, it)
    errs = store.check(db, it)
    if errs:
        raise SystemExit("cannot build:\n  " + "\n  ".join(errs))
    ws = store.checkout(db, it)
    page = ws / "report.html"
    page.write_text(render(db, it, full=full))
    pdf = Path(out).resolve() if out else ws / f"{store.address(it).replace('/', '-')}-report.pdf"
    compose.print_pdf(page, pdf)
    return pdf


# ---------------------------------------------------------------- server

LIVE = """<script>
(() => {
  const anchors = () => document.querySelectorAll("div[id^=b], tr[id]").forEach(el => {
    const a = document.createElement("a"); a.className = "anchor"; a.href = "#" + el.id; a.textContent = "#" + el.id;
    a.title = "link to " + el.id; (el.tagName == "TR" ? el.cells[0] : el).append(a);
  });
  anchors();
  const es = new EventSource(location.pathname + "/events"), dot = () => document.querySelector(".live");
  es.onopen = () => { dot()?.classList.add("on"); dot() && (dot().textContent = "live"); };
  es.onerror = () => { dot()?.classList.remove("on"); dot() && (dot().textContent = "offline"); };
  es.addEventListener("change", async () => {
    const y = scrollY, r = await fetch(location.pathname);
    const before = new Map([...document.querySelectorAll("[id]")].map(e => [e.id, e.innerHTML.replace(/<a class="anchor".*?<\\/a>/, "")]));
    document.body.innerHTML = new DOMParser().parseFromString(await r.text(), "text/html").body.innerHTML;
    anchors(); es.onopen();
    document.querySelectorAll("div[id^=b], tr[id]").forEach(e => {
      if (before.get(e.id) !== e.innerHTML.replace(/<a class="anchor".*?<\\/a>/, "")) e.classList.add("changed");
    });
    scrollTo(0, y);
  });
})();
</script>"""


def signature(db, it):
    """Changes when the iteration's blocks, files, criteria, meta or reviews change."""
    i = it["id"]
    return db.execute("""SELECT (SELECT MAX(id) FROM block WHERE iteration_id=?),
                                (SELECT COUNT(*) || MAX(created) || GROUP_CONCAT(sha256) FROM file WHERE iteration_id=?),
                                (SELECT doc || COALESCE(locked_at, '') FROM criteria WHERE iteration_id=?),
                                (SELECT meta FROM iteration WHERE id=?),
                                (SELECT MAX(id) FROM review WHERE iteration_id=?),
                                (SELECT GROUP_CONCAT(sha256) FROM source WHERE iteration_id=?),
                                (SELECT GROUP_CONCAT(reason) FROM dropped WHERE iteration_id=?),
                                (SELECT MAX(id) FROM trial WHERE iteration_id=?)""", (i,) * 8).fetchone()[:]


def nav(crumbs, actions=""):
    """Sticky top bar: breadcrumb links [(label, href or None)] and action links."""
    c = " / ".join(f'<a href="{h}">{html.escape(t)}</a>' if h else f"<b>{html.escape(t)}</b>" for t, h in crumbs)
    return f'<nav class="bar"><span class="crumbs">{c}</span>{actions}</nav>'


def page(title, body, cls=""):
    css = (HERE / "report.css").read_text() + (HERE / "web.css").read_text()
    return (f"<!doctype html><html><head><meta charset='utf-8'><title>{html.escape(title)}</title>"
            f"<style>{css}</style></head><body class='{cls}'>{body}</body></html>")


def error(msg, code_word, back=None):
    return page(code_word, nav([("store", "/")] + ([(back, "/" + back)] if back else [])) + f"<h1>{html.escape(code_word)}</h1>"
                f'<div class="err">{html.escape(msg)}</div>', "list")


def index(db):
    rows = []
    for r in db.execute("""SELECT p.project_id, p.id, COUNT(i.id) n, MAX(i.created) last FROM part p
                           LEFT JOIN iteration i ON i.project_id=p.project_id AND i.part_id=p.id
                           GROUP BY p.project_id, p.id ORDER BY p.project_id, p.id"""):
        rows.append(f'<a class="row" href="/{html.escape(r["project_id"])}/{html.escape(r["id"])}">'
                    f'<span class="t">{html.escape(r["id"])}<small>{html.escape(r["project_id"])}</small></span>'
                    f'<span class="kicker">{r["n"]} iteration{"s" * (r["n"] != 1)}'
                    f'{" · " + r["last"][:10] if r["last"] else ""}</span></a>')
    body = "".join(rows) or '<p class="empty">No parts yet. Start one with <code>tool iter new</code>.</p>'
    return page("Design iterations", nav([("store", None)], '<a class="act" href="/jobs">jobs</a>') + f"<h1>Design iterations</h1>{body}", "list")


JOBS_JS = """<script>
(() => {
  const main = () => document.querySelector("main.jobs");
  document.addEventListener("click", async e => {
    const b = e.target.closest("button[data-cancel]");
    if (!b) return;
    b.disabled = true; b.textContent = "cancelling";
    await fetch("/jobs", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({op: "cancel", id: +b.dataset.cancel})});
  });
  setInterval(async () => {
    try {
      const r = await fetch("/jobs", {cache: "no-store"});
      const fresh = new DOMParser().parseFromString(await r.text(), "text/html").querySelector("main.jobs");
      if (fresh && main()) main().innerHTML = fresh.innerHTML;
      document.querySelector(".live")?.classList.add("on");
    } catch { document.querySelector(".live")?.classList.remove("on"); }
  }, 1500);
})();
</script>"""


def clock(sec):
    sec = int(max(0, sec))
    return f"{sec // 3600}:{sec // 60 % 60:02d}:{sec % 60:02d}" if sec >= 3600 else f"{sec // 60}:{sec % 60:02d}"


def outcome(d):
    """How a finished job ended: its exit status, or that it timed out or was cancelled."""
    if d["timed_out"]:
        return "timed out"
    return d["state"] if d["state"] != "done" or d["lease"] else f"exit {d['returncode']}"


def jobs_page(listing):
    """The scheduler's view: how full each pool is, the live jobs as a tree (plan, its steps, the work under each), the latest done."""
    esc, now = html.escape, time.time()
    used, size = listing["busy"], listing["pools"]
    meters = "".join(f'<span class="meter"><b>{esc(k)}</b> {used[k]:g} / {size[k]:g}<i style="width:{100 * min(1, used[k] / size[k]):.0f}%"></i></span>'
                     for k in ("cores", "steps", "plans"))
    meters += (f'<span class="meter"><b>memory</b> {listing["busy_memory_gb"]:.1f} / {listing["memory_gb"]:.0f} GB'
               f'<i style="width:{100 * min(1, listing["busy_memory_gb"] / listing["memory_gb"]):.0f}%"></i></span>')
    live = {j["id"]: j for j in listing["jobs"]}
    kids = {}
    for j in live.values():
        kids.setdefault(j["parent"] if j["parent"] in live else None, []).append(j)

    def row(j, depth):
        t = now - (j["started"] or j["submitted"])
        state = "granted" if j["lease"] and j["state"] == "running" else j["state"]
        return (f'<tr class="{esc(state)}"><td>{j["id"]}</td><td><span class="kind {esc(j["kind"])}">{esc(j["kind"])}</span></td>'
                f'<td>{esc(state)}</td><td>{j["cores"]:g}</td><td>{clock(t)}</td>'
                f'<td style="padding-left:{8 + 18 * depth}px"><code>{esc(j["what"])}</code></td>'
                f'<td><button data-cancel="{j["id"]}">cancel</button></td></tr>')

    def walk(parent, depth):
        return "".join(row(j, depth) + walk(j["id"], depth + 1) for j in sorted(kids.get(parent, []), key=lambda j: j["id"]))
    head = "<tr><th>id</th><th>kind</th><th>state</th><th>cores</th><th>time</th><th>what</th><th></th></tr>"
    body = walk(None, 0)
    table = f'<table class="jobs">{head}{body}</table>' if body else '<p class="empty">Nothing is running or waiting.</p>'
    done = "".join(f'<tr class="{"bad" if (d["returncode"] or d["state"] == "cancelled" or d["timed_out"]) and not d["lease"] else ""}">'
                   f'<td>{d["id"]}</td><td><span class="kind {esc(d["kind"])}">{esc(d["kind"])}</span></td>'
                   f'<td>{outcome(d)}</td>'
                   f'<td>{d["cores"]:g}</td><td>{clock((d["ended"] or now) - (d["started"] or d["submitted"]))}</td>'
                   f'<td><code>{esc(d["what"])}</code></td><td></td></tr>' for d in reversed(listing["done"][-30:]))
    scopes = "each job in its own systemd scope" if listing["scopes"] else "no systemd scopes: jobs run in process groups"
    return page("Jobs", nav([("store", "/"), ("jobs", None)], '<span class="live on">live</span>') +
                f'<main class="jobs"><h1>Jobs</h1><div class="meters">{meters}</div><p class="kicker">{scopes}</p>{table}'
                f'<h2>Finished</h2>{f"<table class=jobs>{head}{done}</table>" if done else "<p class=empty>None yet.</p>"}</main>' + JOBS_JS, "list")


def completion(db, it):
    """A pill with the share of a complete report's elements the iteration has (store.completeness); what it lacks on hover."""
    els = store.completeness(db, it)
    done = sum(d for _, d in els)
    lack = [n for n, d in els if not d]
    cls = "ok" if not lack else "na"
    tip = "complete" if not lack else "lacks: " + "; ".join(lack[:12]) + (f"; and {len(lack) - 12} more" if len(lack) > 12 else "")
    return f'<b class="badge {cls}" title="{html.escape(tip)}">{done}/{len(els)}</b>'


def tree(db, project, part):
    its = db.execute("SELECT * FROM iteration WHERE project_id=? AND part_id=? ORDER BY number",
                     (project, part)).fetchall()
    if not its:
        raise KeyError(f"no part {project}/{part}")

    def node(it):
        meta = json.loads(it["meta"])
        gone = store.abandoned(db, it)
        kids = [c for c in its if c["parent_id"] == it["id"]]
        sub = " · ".join(x for x in (it["created"][:10], it["source_path"] and Path(it["source_path"]).name) if x)
        return (f'<li><a class="row" href="/{html.escape(store.address(it))}"><span class="n">{it["number"]}</span>'
                f'<span class="t">{html.escape(meta.get("title") or "(untitled)")}<small>{html.escape(sub)}</small></span>'
                f'{completion(db, it)}'
                f'{" " + compose.badge("abandoned") if gone else ""}</a>'
                + (f'<ul>{"".join(node(c) for c in kids)}</ul></li>' if len(kids) > 1  # branch: indent
                   else "</li>" + "".join(node(c) for c in kids)))                      # chain: stay level
    roots = "".join(node(it) for it in its if it["parent_id"] is None)
    return page(f"{project}/{part}", nav([("store", "/"), (project, None), (part, None)])
                + f'<h1>{html.escape(part)}</h1><ul class="tree">{roots}</ul>', "list")


def report_page(db, it):
    addr = store.address(it)
    p, q, n = addr.split("/")
    parent = db.execute("SELECT number FROM iteration WHERE id=?", (it["parent_id"],)).fetchone() if it["parent_id"] else None
    acts = ((f'<a class="act" href="/{p}/{q}/{parent["number"]}">&larr; {parent["number"]}</a>' if parent else "")
            + f'<a class="act" href="/{addr}.pdf">PDF</a><a class="act" href="/{addr}.json">JSON</a>'
            '<span class="live">connecting</span>')
    bar = nav([("store", "/"), (p, None), (q, f"/{p}/{q}"), (n, None)], acts)
    out = render(db, it, img=f"{n}/files/", link=f"{n}/try/")
    ts = store.trials(db, it)
    if ts:   # a short list near the top, so the trials' own pages are one click away
        items = "".join(f'<li><a href="{n}/try/{html.escape(t["name"])}">{html.escape(t["name"])}</a>'
                        f'{" — stopped" if t["failed_step"] else ""}</li>' for t in ts)
        bar += f'<div class="trial-list"><b>Trials</b><ul>{items}</ul></div>'
    out = out.replace("</head>", f"<style>{(HERE / 'web.css').read_text()}</style></head>", 1)
    return out.replace("<body>", "<body>" + bar, 1).replace("</body>", LIVE + "</body>")


FIGURE = (".png", ".gif", ".jpg", ".jpeg", ".svg")


def trial_page(db, it, name):
    """A design trial's own page: what it changed, where it stopped, its criteria and measures, and every figure it made, grouped
    by folder. Web only: the iteration's trials table links here."""
    t = next((t for t in store.trials(db, it) if t["name"] == name), None)
    if t is None:
        raise KeyError(f"{store.address(it)}: no trial {name}")
    addr, esc = store.address(it), (lambda v: html.escape(str(v)))
    p, q, n = addr.split("/")
    others = "".join(f'<a class="act" href="{esc(o["name"])}">{esc(o["name"])}</a>' for o in store.trials(db, it) if o["name"] != name)
    out = [nav([("store", "/"), (p, None), (q, f"/{p}/{q}"), (n, f"/{addr}"), ("try", None), (name, None)], others),
           f"<h1>Trial {esc(name)} of {esc(addr)}</h1>"]
    if t["note"]:   # the question the trial asks leads the page
        out.append(f"<p class='lead'>{esc(t['note'])}</p>")
    out.append("<p>A variant run on a copy of the design. It is not evidence for the criteria.</p>")
    rows = store.trial_rows(db, it, t)
    design = {r["id"]: r for r in store.evaluate(db, it) + list(store.uncovered(db, it))}
    moved = [r for r in rows if r["result"] != "not run" and r["id"] in design and design[r["id"]].get("measured") is not None
             and (r["measured"] != design[r["id"]]["measured"] or r["result"] != design[r["id"]]["result"])]
    if moved:
        def shown(d):
            return d.get("shown") if d.get("shown") is not None else store.format_value(d["measured"], d.get("fmt"))
        out.append("<h2>Changed from the design</h2><table class='trials'><tr><th>Id</th><th>Criterion</th><th>Limit</th>"
                   "<th>Design</th><th>Trial</th></tr>" + "".join(
                       f'<tr><td>{esc(r["id"])}</td><td>{esc(r["text"])}</td><td>{esc(r.get("limit_text") or "")}</td>'
                       f'<td class="{"bad" if design[r["id"]]["result"] == "fail" else ""}">{esc(shown(design[r["id"]]))}</td>'
                       f'<td class="{"bad" if r["result"] == "fail" else ""}">{esc(r["shown"])}</td></tr>' for r in moved) + "</table>")
    elif not any(d.get("measured") is not None for d in design.values()):
        out.append("<p>The design has no results yet to compare with.</p>")
    ch = store.trial_changes(db, it, t)
    out.append("<h2>Differs from the design by</h2>" + ("<ul>" + "".join(
        f"<li><code>{esc(k)}</code>" + (f": {esc(a)}, not {esc(b)}" if a is not None and b is not None else " changed") + "</li>"
        for k, a, b in ch) + "</ul>" if ch else "<p>nothing</p>"))
    if t["failed_step"]:
        out.append(f"<h2>Stopped</h2><p>at <code>{esc(t['failed_step'])}</code></p><pre>{esc(t['log'][-4000:])}</pre>")
    body = "".join(f'<tr><td>{esc(r["id"])}</td><td>{esc(r["text"])}</td><td>{esc(r.get("limit_text") or r.get("better", "") + " is better")}</td>'
                   f'<td class="{"bad" if r["result"] == "fail" else ""}">{esc(r["shown"]) if r["shown"] is not None else "—"}</td>'
                   f'<td>{esc(r["result"])}</td></tr>' for r in rows)
    out.append(f"<details><summary><h2>All criteria and measures</h2></summary><table class='trials'><tr><th>Id</th>"
               f"<th>Criterion</th><th>Limit</th><th>Value</th><th>Result</th></tr>{body}</table></details>")
    files = [r["path"] for r in db.execute("SELECT path FROM trial_file WHERE trial_id=? ORDER BY path", (t["id"],))
             if r["path"].lower().endswith(FIGURE)]
    out.append("<h2>Figures</h2>" if files else "<h2>Figures</h2><p>The trial made none.</p>")
    for folder in sorted({f.rsplit("/", 1)[0] if "/" in f else "" for f in files}):
        out.append(f"<h3>{esc(folder or '(top)')}</h3><div class='trial-figs'>")
        for f in (f for f in files if (f.rsplit("/", 1)[0] if "/" in f else "") == folder):
            src = f"{esc(name)}/files/{esc(f)}"
            out.append(f'<figure><a href="{src}"><img src="{src}" loading="lazy"></a><figcaption>{esc(f.rsplit("/", 1)[-1])}</figcaption></figure>')
        out.append("</div>")
    return page(f"{addr} trial {name}", "".join(out))


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"     # keeps a client's connection open between its statements (storedb.Connection)
    disable_nagle_algorithm = True    # else each reply's body waits ~40 ms behind its headers for the client's delayed ACK
    def send(self, body, ctype="text/html; charset=utf-8", code=200):
        body = body.encode() if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        path = self.path.rstrip("/")
        if path not in ("/db", "/jobs"):
            return self.send(error(self.path, "Not found"), code=404)
        req = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        self.send(json.dumps(SESSIONS.handle(req) if path == "/db" else SCHED.handle(req)), "application/json")

    def log_message(self, fmt, *args):
        if not self.path.startswith(("/db", "/jobs")):
            super().log_message(fmt, *args)

    def do_GET(self):
        path = self.path.split("?")[0].rstrip("/")
        if path == "/jobs":       # the scheduler's pages need no database
            return self.send(jobs_page(SCHED.list()))
        if path == "/jobs.json":
            return self.send(json.dumps(SCHED.list(), indent=1), "application/json")
        db = storedb.InProcess(SESSIONS)
        try:
            self.get(db)
        finally:
            db.close()

    def get(self, db):
        p = [unquote(s) for s in self.path.split("?")[0].strip("/").split("/")]
        try:
            if p == [""]:
                return self.send(index(db))
            if len(p) == 2:
                return self.send(tree(db, *p))
            ref = "/".join(p[:3])
            if ref.endswith(".json"):
                return self.send(json.dumps(store.show(db, ref[:-5]), indent=1, ensure_ascii=False, default=str),
                                 "application/json")
            if ref.endswith(".pdf"):
                return self.send(build(db, store.find(db, ref[:-4])).read_bytes(), "application/pdf")
            it = store.find(db, ref)
            if len(p) == 3:
                return self.send(report_page(db, it))
            if p[3:4] == ["try"] and len(p) == 5:
                return self.send(trial_page(db, it, p[4]))
            if p[3:4] == ["try"] and p[5:6] == ["files"]:
                row = store.file_row(db, it, "/".join(["try", p[4]] + p[6:]))
                if row:
                    return self.send(store.object_path(row["sha256"]).read_bytes(),
                                     mimetypes.guess_type(row["path"])[0] or "application/octet-stream")
            if p[3:4] == ["events"]:
                return self.events(db, it)
            if p[3:4] == ["files"]:
                row = store.file_row(db, it, "/".join(p[4:]))
                if row:
                    return self.send(store.object_path(row["sha256"]).read_bytes(),
                                     mimetypes.guess_type(row["path"])[0] or "application/octet-stream")
            raise KeyError(self.path)
        except (KeyError, ValueError) as e:
            self.send(error(str(e).strip("'\""), "Not found"), code=404)
        except SystemExit as e:  # build refused
            self.send(error(str(e), "PDF not built", ref[:-4]), code=409)

    def events(self, db, it):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "close")
        self.end_headers()
        last = signature(db, it)
        try:
            while True:
                time.sleep(1)
                cur = signature(db, it)
                if cur != last:
                    last = cur
                    self.wfile.write(b"event: change\ndata: {}\n\n")
                else:
                    self.wfile.write(b": keep-alive\n\n")
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError):
            pass


SESSIONS = None
SCHED = None    # the machine's scheduler for heavy work (scheduler.py)


def own():
    """Make the server the owner of store.ROOT's database, as it is now, retiring the sessions of any store it served before."""
    global SESSIONS
    if SESSIONS is not None:
        SESSIONS.close()
    SESSIONS = storedb.Sessions(store.local_connect, store.ROOT)
    store.local_connect().close()          # make or upgrade the database before anyone asks


class Server(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 1024     # connections waiting to be accepted; the default 5 overflows when every worker asks for a lease at once


def server(port, host="127.0.0.1"):
    """The store's server, not yet serving: the only owner of the database (storedb.py)."""
    global SCHED
    own()
    srv = Server((host, port), Handler)
    SCHED = scheduler.Scheduler(f"droneship-{srv.server_address[1]}")
    return srv


def serve(port, host="127.0.0.1"):
    srv = server(port, host)
    print(f"http://{host}:{port}/  (store {store.ROOT})", flush=True)
    srv.serve_forever()
