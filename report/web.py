"""Store reports: the compose.py renderer fed from the store, a local web view that updates live, and PDF export.

  /                         one card per craft (project)
  /PROJECT                  the craft: its assembly's latest iteration, then each part's
  /PROJECT/requirements     the craft's requirements document, with the latest assembly results beside its limits
  /PROJECT/PART             the part's iteration tree
  /PROJECT/PART/N           the report (anchors: block keys, C1.., #criteria, #review), with where it sits (context) and a contents list
  /PROJECT/PART/N.json      store.show()
  /PROJECT/PART/N.pdf       the report printed by headless Chrome
  /PROJECT/PART/N/files/P   a stored file
  /PROJECT/PART/N/try/NAME  a design trial: what it changed, its criteria and measures, and every figure it made
  /PROJECT/PART/N/try/NAME/files/P   a file of that trial
  /PROJECT/PART/N/events    server-sent events: 'change' when the iteration's data changes
  /jobs                     the scheduler's jobs, live: workflows, their steps and the work under each, with a cancel button
  /jobs.json                the same as data (scheduler.Scheduler.list)
  POST /db                  the database's one owner (storedb.py)
  POST /jobs                the machine's scheduler for heavy work (scheduler.py, client jobs.py)
"""
import html
import json
import re
import mimetypes
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote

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
            "rows": [{"name": t["name"], "href": link and link + t["name"], "note": t["note"].partition("\n\n")[0], "failed": t["failed_step"], "differs": differs(t),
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

# How an open report takes in a change: only what differs is replaced, so pictures that are the same stay loaded and keep their height,
# and what the reader is looking at stays where it is on the screen.
MORPH = """<script>
function morph(a, b) {
  if (a.isEqualNode(b)) return;
  if (a.nodeType !== b.nodeType || a.nodeName !== b.nodeName) return a.replaceWith(document.importNode(b, true));
  if (a.nodeType !== 1) { a.data = b.data; return; }
  for (const x of [...a.attributes]) if (!b.hasAttribute(x.name) && x.name !== "open") a.removeAttribute(x.name);   // open: the reader's own
  for (const x of b.attributes) if (a.getAttribute(x.name) !== x.value) a.setAttribute(x.name, x.value);
  const key = n => n.nodeType !== 1 ? n.nodeName + n.data : n.id ? "#" + n.id : n.nodeName === "FIGURE" ? "F" + n.querySelector("img")?.getAttribute("src")
    : n.nodeName === "DETAILS" ? "D" + n.querySelector("summary")?.textContent : n.outerHTML;
  const p = [...a.childNodes], q = [...b.childNodes], P = p.map(key), Q = q.map(key);
  const L = Array.from({length: p.length + 1}, () => new Uint16Array(q.length + 1));      // longest run of children on both sides, in order
  for (let i = p.length - 1; i >= 0; i--) for (let j = q.length - 1; j >= 0; j--) L[i][j] = P[i] === Q[j] ? L[i + 1][j + 1] + 1 : Math.max(L[i + 1][j], L[i][j + 1]);
  for (let i = 0, j = 0; i < p.length || j < q.length;) {
    if (i < p.length && j < q.length && P[i] === Q[j]) { morph(p[i++], q[j++]); continue; }
    const olds = [], news = [];
    while ((i < p.length || j < q.length) && !(i < p.length && j < q.length && P[i] === Q[j]))
      if (j >= q.length || i < p.length && L[i + 1][j] >= L[i][j + 1]) olds.push(p[i++]); else news.push(q[j++]);
    const at = p[i] || null;
    news.forEach(n => {                                                                   // changed: into the next old one of its kind
      const k = olds.findIndex(o => o.nodeName === n.nodeName && !o.id && !n.id);
      if (k < 0) return a.insertBefore(document.importNode(n, true), olds[0] || at);
      olds.splice(0, k + 1).forEach((o, m) => m < k ? o.remove() : morph(o, n));
    });
    olds.forEach(o => o.remove());
  }
}
function holdPlace(change) {
  const bar = document.querySelector("nav.bar")?.offsetHeight || 0;
  const seen = scrollY < 1 ? [] : [...document.querySelectorAll("p, li, tr, figure, h1, h2, h3, h4")]
    .map(e => [e, e.getBoundingClientRect()]).filter(([, r]) => r.height && r.bottom > bar && r.top < innerHeight).map(([e, r]) => [e, r.top]);
  const y = scrollY;
  change();
  const kept = seen.find(([e]) => e.isConnected);
  if (kept) scrollBy({top: kept[0].getBoundingClientRect().top - kept[1], behavior: "instant"});
  else scrollTo({top: y, behavior: "instant"});
}
</script>"""

LIVE = MORPH + """<script>
(() => {
  const anchors = root => root.querySelectorAll("div[id^=b], tr[id]").forEach(el => {
    const a = document.createElement("a"); a.className = "anchor"; a.href = "#" + el.id; a.textContent = "#" + el.id;
    a.title = "link to " + el.id; (el.tagName == "TR" ? el.cells[0] : el).append(a);
  });
  anchors(document);
  const es = new EventSource(location.pathname + "/events"), dot = () => document.querySelector(".live");
  es.onopen = () => { dot()?.classList.add("on"); dot() && (dot().textContent = "live"); };
  es.onerror = () => { dot()?.classList.remove("on"); dot() && (dot().textContent = "offline"); };
  let last = Promise.resolve();
  es.addEventListener("change", () => last = last.then(async () => {      // one at a time: a run can save faster than the page is fetched
    const r = await fetch(location.pathname);
    if (!r.ok) return;
    const fresh = new DOMParser().parseFromString(await r.text(), "text/html").body;
    const text = e => e.innerHTML.replace(/<a class="anchor".*?<\\/a>/g, "");
    const before = new Map([...document.querySelectorAll("[id]")].map(e => [e.id, text(e)]));
    document.querySelector("aside.toc")?.remove();                        // TOC makes it again
    anchors(fresh);
    holdPlace(() => morph(document.body, fresh));
    es.onopen();
    document.querySelectorAll("div[id^=b], tr[id]").forEach(e => { if (before.get(e.id) !== text(e)) e.classList.add("changed"); });
  }).catch(() => {}));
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


NAV_JS = """<script>
(() => {
  const go = document.querySelector("form.go");
  go?.addEventListener("submit", e => { e.preventDefault(); const v = go.q.value.trim().replace(/^\\/+/, ""); if (v) location = "/" + v; });
  const jobs = document.querySelector("a.jobs");
  const poll = async () => {
    try {
      const n = (await (await fetch("/jobs.json", {cache: "no-store"})).json()).jobs.filter(j => !j.parent).length;
      jobs.classList.toggle("busy", n > 0);
    } catch { jobs.classList.remove("busy"); }
  };
  if (jobs) { poll(); setInterval(poll, 5000); }
})();
</script>"""


def nav(crumbs, actions=""):
    """Sticky top bar on every page: breadcrumb links [(label, href or None)], action links, a box that goes to an address
    (PROJECT/PART/N), and the jobs page, highlighted while work runs."""
    c = " / ".join(f'<a href="{h}">{html.escape(t)}</a>' if h else f"<b>{html.escape(t)}</b>" for t, h in crumbs)
    return (f'<nav class="bar"><span class="crumbs">{c}</span>{actions}'
            '<form class="go"><input name="q" placeholder="go to project/part/n" aria-label="go to an address"></form>'
            f'<a class="act jobs" href="/jobs" title="the machine\'s jobs; highlighted while any run">jobs</a></nav>{NAV_JS}')


def page(title, body, cls=""):
    css = (HERE / "report.css").read_text() + (HERE / "web.css").read_text()
    return (f"<!doctype html><html><head><meta charset='utf-8'><title>{html.escape(title)}</title>"
            f"<style>{css}</style></head><body class='{cls}'>{body}</body></html>")


def error(msg, code_word, back=None):
    return page(code_word, nav([("store", "/")] + ([(back, "/" + back)] if back else [])) + f"<h1>{html.escape(code_word)}</h1>"
                f'<div class="err">{html.escape(msg)}</div>', "list")


def latest(db, project):
    """{part: its newest iteration not abandoned}, and which part is the assembly: the root of the craft's assembly tree (the workflows' children), else the
    one whose newest iteration uses the most other parts (None if none uses any; an earlier iteration of the same part does not count)."""
    tree = store.assembly(project)
    parts = [r["id"] for r in db.execute("SELECT id FROM part WHERE project_id=? ORDER BY id", (project,))]
    its = {q: store.find(db, f"{project}/{q}/{n}") for q in parts if (n := store.newest(db, project, q)) is not None}
    used = {q: sum(not d["iteration"].startswith(f"{project}/{q}/") for d in store.dependencies(db, it)) for q, it in its.items()}
    if tree and next(iter(tree)) in its:
        return its, next(iter(tree))
    top = max(used, key=used.get, default=None)
    return its, top if top and used[top] else None


def lineage(project, part):
    """The parts above `part` in the craft's assembly tree (the workflows' children), root first; () if it has no tree or the part is not in it."""
    import catalogue
    return dict(catalogue.tree_parts(store.assembly(project))).get(part, ())


def crumbs(project, part=None):
    """The breadcrumb down to a part: store, the craft, then the parts it sits in."""
    return [("store", "/"), (project, f"/{project}")] + [(a, f"/{project}/{a}") for a in lineage(project, part)] if part else \
        [("store", "/"), (project, None)]


def members(db, it):
    """The parts under `it`'s part in the craft's assembly tree (the workflows' children), each as the iteration `it` recorded using (store.dependencies),
    with the newest iteration of that part if later; a child it records no use of is its part's newest, marked unused:
    [{"part", "it", "newer", "used", "differs"}]; "differs" lists the part's design files that `it` was built with otherwise
    (store.built_differently), so the recorded iteration is not what it holds. Empty for a part with nothing under it, or a craft with no tree."""
    import catalogue
    p, q = it["project_id"], it["part_id"]
    below = dict(catalogue.tree_parts(store.assembly(p)))
    kids = [k for k, up in below.items() if up and up[-1] == q]
    deps = {d["iteration"].split("/")[1]: d for d in store.dependencies(db, it) if d["iteration"].startswith(f"{p}/")}
    other = store.built_differently(db, it)
    out = []
    for k in kids:
        if k in deps:
            out.append({"part": k, "it": store.find(db, deps[k]["iteration"]), "newer": deps[k]["newer"], "used": True,
                        "differs": other.get(deps[k]["iteration"])})
        elif (n := store.newest(db, p, k)) is not None:
            out.append({"part": k, "it": store.find(db, f"{p}/{k}/{n}"), "newer": None, "used": False, "differs": None})
    return out


def own_view(db, project, part, before):
    """The newest iteration of the part before number `before` that has a view of its own: (number, path), or None."""
    for (n,) in db.execute("SELECT number FROM iteration WHERE project_id=? AND part_id=? AND number<? ORDER BY number DESC", (project, part, before)):
        old = store.find(db, f"{project}/{part}/{n}")
        v = next((v["path"] for v in store.views(db, old) if v.get("part")), None)
        if v:
            return n, v
    return None


def glimpse(db, it, assembly=False, light=False):
    """What a card shows of an iteration: its address and title, first view's URL, the verdict's first sentence, its completion pill,
    and how many notes wait on the person and on the agent."""
    addr, meta = store.address(it), json.loads(it["meta"])
    views, figs = store.views(db, it), [json.loads(b["body"]).get("path") for b in store.blocks(db, it) if b["type"] == "figure"]
    # a part's own picture first: its workflow's view, then the author's first figure, then the craft's view every part draws;
    # the assembly's own picture is the craft's view
    img = ((views and views[0]["path"]) if assembly else None) or next((v["path"] for v in views if v.get("part")), None) \
        or next((f for f in figs if f), None)
    older = None
    if not img and not assembly:                     # a card only: the newest earlier iteration's own picture, marked as older
        p, q, n = addr.split("/")
        if (o := own_view(db, p, q, int(n))):
            older, img = o[0], f"{p}/{q}/{o[0]}/files/{o[1]}"
    if assembly:
        img = img or (views and views[0]["path"])   # a part never falls back to the craft's view: that shows a superset, not the part
    said = next((json.loads(b["body"]).get("body", "") for b in store.blocks(db, it)
                 if b["type"] == "text" and json.loads(b["body"]).get("heading") == "Verdict"), "")
    lead = said.split("**")[1] if said.startswith("**") and said.count("**") >= 2 else said.split(". ")[0]
    # light: a shelf's card, from the database alone; the audit (warnings, completion) is most of a page's time
    _, todo, mine = ([], [], []) if light else compose.split_notes(store.warnings(db, it))
    return {"addr": addr, "title": meta.get("title") or "(untitled)", "older": older,
            "img": img and (f"/{img}" if older else f"/{addr}/files/{img}"),
            "verdict": lead.strip(), "pill": "" if light else completion(db, it), "decide": len(mine), "todo": len(todo), "date": it["created"][:10]}


# The status of the iterations a craft page shows in full (its assembly's chosen iteration and the parts it pins), kept so that
# pages never audit: the server's refresher writes it when the store or the working copy changed and stayed quiet, and keeps it
# in store/status.json (not the database: writing it must not count as a change, store.GENERATION).
STATUS, STATUS_LOCK = {}, threading.Lock()
QUIET_S = 3.0


def status_file():
    return store.ROOT / "status.json"


def now_stamp():
    """What a status is current for: the database's generation and the working copy (store.audited's key); None outside the server."""
    if store.GENERATION is None:
        return None
    files = store.repo_stamp()
    return None if files is None else [store.GENERATION(), files]


def status_doc(db, it):
    """One iteration's status: its criteria results by kind, how much of a report it has by what is missing (store.report_progress),
    and its notes for the person and for the agent by category (store.CATEGORIES), with its verdict."""
    rows = store.evaluate(db, it)
    res = {}
    for r in rows:
        res[r["result"]] = res.get(r["result"], 0) + 1
    _, todo, mine = compose.split_notes(store.warnings(db, it))
    by = lambda notes: {c: sum(store.category(n) == c for n in notes) for c in dict.fromkeys(store.category(n) for n in notes)}  # noqa: E731
    return {"made": store.now(), "results": res, "verdict": compose.verdict(rows) if rows else None,
            "report": store.report_progress(db, it), "decide": by(mine), "todo": by(todo)}


def status_targets(db):
    """The iterations kept: for each craft, its assembly's newest iteration and every part iteration in its set."""
    out = []
    for (project,) in db.execute("SELECT DISTINCT project_id FROM part ORDER BY project_id"):
        chosen = chosen_assembly(db, project, None)
        if chosen:
            out += [store.find(db, a) for a in set_of(db, project, chosen)]
    return out


def refresh_status(db, targets=None):
    """Compute the status of `targets` (default status_targets) for the store and working copy as they are now, and keep it."""
    stamp = now_stamp()
    for it in targets if targets is not None else status_targets(db):
        doc = {**status_doc(db, it), "stamp": stamp}
        with STATUS_LOCK:
            STATUS[store.address(it)] = doc
    save_status()


def save_status():
    with STATUS_LOCK:
        text = json.dumps(STATUS)
    tmp = status_file().with_suffix(".tmp")
    tmp.write_text(text)
    tmp.replace(status_file())


def load_status():
    try:
        STATUS.update(json.loads(status_file().read_text()))
    except (OSError, ValueError):
        pass


def refresher(stop=None):
    """The server's background loop: when the store or the working copy has changed and stayed quiet for QUIET_S, refresh the
    statuses. A restart starts with every kept status stale (a new generation), so they are refreshed first."""
    last, seen, since = None, None, time.monotonic()
    while not (stop and stop.is_set()):
        time.sleep(0.5)
        cur = now_stamp()
        if cur != seen:
            seen, since = cur, time.monotonic()
            continue
        if cur != last and time.monotonic() - since >= QUIET_S:
            db = storedb.InProcess(SESSIONS)
            try:
                refresh_status(db)
                last = now_stamp() if now_stamp() == cur else None
            except Exception as e:   # a bad iteration must not stop the loop; the card says its status is not computed
                print(f"status refresh failed: {e}", flush=True)
                last = cur
            finally:
                db.close()


def status_of(it):
    """(status, current): the kept status of `it` and whether it is for the store and working copy as they are now."""
    with STATUS_LOCK:
        doc = STATUS.get(store.address(it))
    return doc, bool(doc) and doc.get("stamp") is not None and doc["stamp"] == now_stamp()


def chips(it, full=True):
    """The labelled badges of an iteration from its kept status: results, report, for you, for the agent, each with up to three
    terse clauses; greyed and marked "updating" while the status is older than the store; "status not computed yet" without one."""
    esc = html.escape
    doc, current = status_of(it)
    if not doc:
        return '<span class="chips pending" data-status="{a}"><span class="chip-note">status not computed yet</span></span>'.format(a=esc(store.address(it)))

    def lead(d, fn, cap=3):
        items = sorted(d.items(), key=lambda kv: -kv[1])
        words = [fn(k, n) for k, n in items[:cap]]
        more = sum(1 for _ in items[cap:])
        return " · ".join(words) + (f" · +{more} more" if more else "")
    r = doc["results"]
    res = " · ".join(f'<i class="r-{k.replace(" ", "-")}">{r[k]} {k}</i>' for k in ("pass", "fail", "out of date", "not run") if r.get(k))
    out = [f'<span class="chip-b results"><b>results</b> {res or "none yet"}</span>'] if r or full else []
    if full:
        p = doc["report"]
        tip = (f"How much of a complete report this iteration has: {p['have']} of {p['need']} elements"
               + (". Missing: " + lead(p["missing"], store.missing_clause, 9) if p["missing"] else ". Complete."))
        out.append(f'<span class="chip-b report" title="{esc(tip)}"><b>report</b> {p["have"]} of {p["need"]}'
                   + (f' <small>{esc(lead(p["missing"], store.missing_clause, 2))}</small>' if p["missing"] else "") + "</span>")
        for key, label, cls in (("decide", "for you", "decide"), ("todo", "for the agent", "todo")):
            d = doc[key]
            if d:
                n = sum(d.values())
                out.append(f'<span class="chip-b {cls}" title="{esc(lead(d, store.clause, 99))}">'   # a span: cards are links already
                           f'<b>{label} {n}</b> <small>{esc(lead(d, store.clause))}</small></span>')
    when = "" if current else f'<span class="chip-note">updating… (status from {esc(doc["made"][:16].replace("T", " "))})</span>'
    ho = json.loads(it["meta"]).get("handed_over") if "meta" in it.keys() else None
    if ho and full:
        grew = {**{k: n - ho["decide"].get(k, 0) for k, n in doc["decide"].items()}, **{k: n - ho["todo"].get(k, 0) for k, n in doc["todo"].items()}}
        grew = {k: n for k, n in grew.items() if n > 0}
        late = doc["report"]["missing"].get("result_out_of_date", 0) - ho["report"]["missing"].get("result_out_of_date", 0)
        since = [store.clause(k, n) for k, n in sorted(grew.items(), key=lambda kv: -kv[1])[:3]] + ([store.missing_clause("result_out_of_date", late)] if late > 0 else [])
        out.append(f'<span class="chip-note">handed over {esc(ho["made"][:10])}' + (f'; since then: {esc(" · ".join(since))}' if since else "; unchanged since") + "</span>")
    return (f'<span class="chips{"" if current else " stale"}" data-status="{esc(store.address(it))}">' + "".join(out) + when + "</span>")


def card(g, cls="part"):
    esc = html.escape
    counts = " ".join(x for x in (g["decide"] and f'<span class="count decide">{g["decide"]} to decide</span>',
                                  g["todo"] and f'<span class="count todo">{g["todo"]} not finished</span>') if x)
    img = f'<img src="{esc(g["img"])}" loading="lazy" alt="">' if g["img"] else '<div class="noimg">no picture of this part yet</div>'
    if g.get("older"):
        img = f'<span class="shot">{img}<i>picture from {g["older"]}</i></span>'
    return (f'<a class="card {cls}" href="/{esc(g["addr"])}">{img}<div class="body"><span class="kicker">{esc(g["addr"])} · {g["date"]}</span>'
            f'<b>{esc(g["title"])}</b>' + (f'<p>{esc(g["verdict"])}</p>' if g["verdict"] and cls == "hero" else "")
            + (f'<span class="foot">{g["chips"]}' if g.get("chips") is not None else f'<span class="foot">{g["pill"]} {counts}')
            + (f' <span class="count newer">{esc(g["note"])}</span>' if g.get("note") else "") + '</span></div></a>')


def shelf(db, project, part, chosen, inset):
    """One part's shelf (see shelves): every iteration, newest on the left, as light cards from the database alone."""
    import catalogue
    esc, cards = html.escape, []
    tree = store.assembly(project)
    root = next(iter(tree)) if tree else None
    here = store.address(chosen).split("/", 1)[1] if chosen else ""
    for r in db.execute("SELECT * FROM iteration WHERE project_id=? AND part_id=? ORDER BY number DESC", (project, part)):
        a = store.address(r)
        g = glimpse(db, r, assembly=part == root, light=True)
        if status_of(r)[0]:
            g["chips"] = chips(r, full=False)
        users = [store.address(store.find_id(db, u["iteration_id"])).split("/", 1)[1] for u in
                 db.execute("SELECT iteration_id FROM dependency WHERE on_id=?", (r["id"],))]
        made = store.find_id(db, r["made_for"]) if r["made_for"] else None
        tip = "; ".join(x for x in (users and "pinned by " + ", ".join(users), made and "made for " + store.address(made).split("/", 1)[1]) if x)
        cls = "part"
        if a in inset:
            cls, g["note"] = ("part inset differs", f"in {here}, which built it differently") if inset[a] else ("part inset", f"in {here}")
        elif chosen and r["made_for"] == chosen["id"]:
            cls, g["note"] = "part open", f"open for {here}"
        c = card(g, cls)
        if part == root:
            c = c.replace(f'href="/{esc(a)}"', f'href="/{esc(project)}?set={esc(a)}"', 1)
        cards.append(c.replace('<a class="card', f'<a title="{esc(tip)}" class="card', 1))
    return "".join(cards)


def chosen_assembly(db, project, ref):
    """The assembly iteration `ref` names, if it is one of the project's root part; else the root's newest."""
    its, top = latest(db, project)
    if not top:
        return None
    try:
        pick = store.find(db, ref) if ref else None
    except (KeyError, ValueError):
        pick = None
    return pick if pick and pick["project_id"] == project and pick["part_id"] == top else its[top]


def shelf_page(db, project, part, ref):
    """The cards of one shelf, for the craft page to put in place."""
    chosen = chosen_assembly(db, project, ref)
    return shelf(db, project, part, chosen, set_of(db, project, chosen) if chosen else {})


def set_of(db, project, chosen):
    """{address: files the assembly built otherwise, or None} for the chosen assembly iteration and the parts it pins under it."""
    out = {store.address(chosen): None}

    def walk(it):
        for m in members(db, it):
            if m["used"]:
                out[store.address(m["it"])] = m["differs"]
                walk(m["it"])
    walk(chosen)
    return out


def shelves(db, project, chosen):
    """One shelf per part of the assembly tree, root first, each filled after the page loads (?shelf=PART&set=...): every iteration of
    the part, newest on the left. A card in the chosen assembly's set is outlined and tagged; one made for it but not in the set is
    marked open. An assembly's card selects its set (?set=); a part's opens its page. Each card's hover names the assemblies that pin it
    and what it was made for. Without JavaScript, each shelf is a link to its part."""
    import catalogue
    esc = html.escape
    tree = store.assembly(project)
    s = f"&amp;set={esc(store.address(chosen))}" if chosen else ""
    rows = [f'<section class="shelf"><h3><a href="/{esc(project)}/{esc(part)}">{esc(part)}</a></h3>'
            f'<div class="shelf-row" data-src="/{esc(project)}?shelf={esc(part)}{s}"><span class="loading">loading…</span></div></section>'
            for part, _ in (catalogue.tree_parts(tree) if tree else [])]
    js = """<script>document.querySelectorAll(".shelf-row[data-src]").forEach(async r => {
  r.innerHTML = await (await fetch(r.dataset.src)).text();
  const c = r.querySelector(".inset"); if (c) r.scrollLeft = c.offsetLeft - r.offsetLeft - 10; });</script>"""
    return (f'<h2>Iterations</h2><p class="kicker">Newest on the left. Choose an assembly on the top shelf to see its set.</p>{"".join(rows)}{js}') if rows else ""


LIVE_CHIPS = """<script>setInterval(async () => {
  for (const c of document.querySelectorAll(".chips.stale, .chips.pending")) {
    const r = await fetch(location.pathname + "?status=" + encodeURIComponent(c.dataset.status));
    if (r.ok) c.outerHTML = await r.text();
  }
}, 2500);</script>"""


def craft(db, project, chosen=None):
    """The craft's page: the chosen assembly iteration (`chosen`, an address of the root part; default its latest) with what waits on
    the person, then a shelf of every iteration of each part of the assembly tree, the chosen set outlined (shelves), and any part
    outside the tree as light cards. Only the assembly's card is audited."""
    import catalogue
    its, top = latest(db, project)
    if not its:
        raise KeyError(f"no project {project}")
    pick = chosen_assembly(db, project, chosen)
    hero = card({**glimpse(db, pick, assembly=True, light=True), "chips": chips(pick)}, "hero") + LIVE_CHIPS if pick else '<p class="empty">No assembly yet: no iteration of this craft uses other parts.</p>'
    tree = store.assembly(project)
    inside = {k for k, _ in catalogue.tree_parts(tree)} if tree else set()
    rest = "".join(card(glimpse(db, it, light=True)) for q, it in its.items() if q not in inside)
    links = "".join(f'<a href="/{html.escape(project)}/{html.escape(q)}">{html.escape(q)}</a>' for q in its)
    body = shelves(db, project, pick) + (f'<h2>{"Not in the assembly" if inside else "Parts"}</h2><div class="grid">{rest}</div>' if rest else "")
    return page(project, nav(crumbs(project)) + f"<h1>{html.escape(project)}</h1>{requirements_link(project)}{hero}{body}"
                f'<p class="kicker">All iterations: {links}</p>', "list wide")


def requirements_link(project):
    """The craft page's line to its requirements document, with how many entries need the owner's answer; "" without one."""
    es = (store.requirements_doc(project).get("ard") or {}).get("entries", [])
    n = sum(e["status"] == "question" for e in es)
    return (f'<p><a href="/{html.escape(project)}/requirements">Requirements</a>' + (f' <span class="count decide">{n} need your answer</span>' if n else "") + "</p>") if es else ""


def requirements_page(db, project):
    """The craft's Airframe Requirements Document ("ard" in its requirements.json): what needs the owner's answer first, then every
    entry by group with its status, who set it, and its checks' limits beside the newest assembly results there are."""
    doc = store.requirements_doc(project)
    ard, esc = doc.get("ard"), html.escape
    if not ard:
        raise KeyError(f"{project} has no requirements document")
    reqs = {r["id"]: r for r in doc["requirements"]}
    _, top = latest(db, project)
    it, rows = None, {}
    for r in db.execute("SELECT * FROM iteration WHERE project_id=? AND part_id=? ORDER BY number DESC", (project, top)).fetchall() if top else ():
        rows = {k: store.measured_row(db, r, q) for k, q in reqs.items()}
        if any(m["measured"] is not None for m in rows.values()):   # a new iteration with no result yet says nothing about the craft
            it = r
            break
    who = {"owner": "you", "agent": "an agent", "quad": "carried over from the quad"}

    def pill(s):
        return f'<span class="ard-s {s.replace(" ", "-")}">{esc(store.ARD_STATUS.get(s, s))}</span>'

    def checked(c):
        m = rows.get(c)
        if c not in reqs:
            return ""
        got = f'<b class="r-{m["result"].replace(" ", "-")}">{esc(store.format_value(m["measured"], reqs[c].get("fmt")))} {esc(reqs[c].get("unit", ""))} · {esc(m["result"])}</b>' \
            if m and m["measured"] is not None else '<b class="r-not-run">not run</b>'
        return f'<li>{esc(reqs[c]["text"])}: <b>{esc(reqs[c]["limit_text"])}</b>. Latest: {got}</li>'

    def entry(e):
        by = f'Set by {who.get(e["by"], e["by"])}' if e["by"] != "quad" else "Carried over from the quad"
        checks = "".join(checked(c) for c in e.get("checks", []))
        lines = [f'<p>{esc(e["value"])}</p>' if e.get("value") else "",
                 f"<ul>{checks}</ul>" if checks else "",
                 f'<p class="why"><b>Why:</b> {esc(e["why"])}</p>' if e.get("why") else "",
                 f'<p class="why">{esc(e["note"])}</p>' if e.get("note") else "",
                 f'<p class="ask"><b>For you:</b> {esc(e["ask"])}</p>' if e.get("ask") else ""]
        test = "" if e["group"] in ard.get("unchecked", []) or checks else f' · {esc(e["verified"])}' if e.get("verified") else " · no check yet"
        return (f'<section class="ard {e["status"].replace(" ", "-")}" id="{esc(e["id"])}"><h3><span class="n">{esc(e["id"])}</span> {esc(e["title"])} {pill(e["status"])}</h3>'
                + "".join(lines) + f'<p class="kicker">{esc(by)}{", " + esc(e["date"]) if e.get("date") else ""}{test}</p></section>')
    es = ard["entries"]
    count = " ".join(f'{pill(s)} {n}' for s in store.ARD_STATUS if (n := sum(e["status"] == s for e in es)))
    asks = [e for e in es if e["status"] == "question"]
    ask = "<h2>For you to answer</h2><ol>" + "".join(f'<li><a href="#{esc(e["id"])}">{esc(e["id"])}</a> <b>{esc(e["title"])}.</b> {esc(e["ask"])}</li>' for e in asks) + "</ol>" if asks else ""
    bad = store.ard_problems(doc)
    err = f'<div class="err">{esc(chr(10).join(bad))}</div>' if bad else ""
    src = f'Results are from <a href="/{esc(store.address(it))}">{esc(store.address(it))}</a>.' if it else "No assembly has results yet."
    body = "".join(f"<h2>{esc(g)}</h2>" + "".join(entry(e) for e in es if e["group"] == g) for g in ard["groups"])
    return page(f"{project} requirements", nav(crumbs(project)[:1] + [(project, f"/{project}"), ("requirements", None)])
                + f"<h1>Requirements</h1>{err}<p>What the {esc(project)} must be and do. Only your word makes an entry <i>agreed</i>; the rest are "
                f'proposals from agents. To change one, name its number in chat. {src}</p><p class="ard-count">{count}</p>{ask}{body}', "list wide")


def index(db):
    """One card per craft: its assembly's latest iteration, or its newest part's when it has none."""
    cards = []
    for (project,) in db.execute("SELECT DISTINCT project_id FROM part ORDER BY project_id"):
        its, top = latest(db, project)
        if not its:
            continue
        g = glimpse(db, its[top], assembly=True) if top else glimpse(db, max(its.values(), key=lambda i: i["created"]))
        g["addr"], g["title"] = project, f"{len(its)} part{'s' * (len(its) != 1)}" + (f" · assembly {top}" if top else "")
        cards.append(card(g, "hero" if top else "part dim"))
    body = "".join(cards) or '<p class="empty">No parts yet. Start one with <code>tool iter new</code>.</p>'
    return page("Design iterations", nav([("store", None)]) + f"<h1>Crafts</h1>{body}", "list wide")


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


KIND_POOL = {k: v[0] for k, v in scheduler.KINDS.items()}
def jobs_page(listing):
    """The scheduler's view: how full each pool is, the live jobs as a tree (workflow, its steps, the work under each), the latest done."""
    esc, now = html.escape, time.time()
    used, size = listing["busy"], listing["pools"]
    meters = (f'<span class="meter" title="cores held by solves, CAD runs, flight lanes and leases; workflows and steps mostly wait on these and '
              f'are not counted in them"><b>cores</b> {used["cores"]:g} / {size["cores"]:g}<i style="width:{100 * min(1, used["cores"] / size["cores"]):.0f}%"></i></span>')
    a, n = used.get("workflows", 0), size.get("workflows", 0)
    if n:
        meters += (f'<span class="meter" title="Workflows: tool commands that each run an iteration\'s whole workflow (tool run, try, faults, ranges, '
                   f'impact), running now out of the {n:g} that may run at once; more wait in the queue. A workflow\'s steps, and the solves, CAD runs '
                   f'and flight lanes they start, are counted in cores, not here."><b>workflows</b> {a:g} / {n:g}'
                   f'<i style="width:{100 * min(1, a / n):.0f}%"></i></span>')
    since = time.strftime("%H:%M on %-d %b", time.localtime(listing["since"])) if "since" in listing else ""

    def level(name, tip, now_gb, peak, whole, form):
        """A gauge with its peak: the number, and a mark on the bar."""
        at = lambda v: f"{100 * min(1, v / whole):.1f}%"  # noqa: E731
        return (f'<span class="meter" title="{tip} Peak: the highest reading since the server started, {since}."><b>{name}</b> {now_gb:{form}} / {whole:.0f} GB'
                f' <span class="peak">peak {peak:{form}}</span><i style="width:{at(now_gb)}"></i><u style="left:{at(peak)}"></u></span>')
    mem, peak = listing.get("used_memory_gb"), listing.get("peak_memory_gb")
    if peak is not None:
        meters += level("memory", f'Memory the running jobs use now, with the files the system keeps in memory for them; '
                        f'{listing["busy_memory_gb"]:.1f} GB was reserved by the solves that declare their need.', mem or 0, peak, listing["memory_gb"], ".1f")
    if listing.get("disk_gb"):
        d, whole = listing["disk_used_gb"], listing["disk_gb"]
        meters += level("disk", f"Everything on the disk that holds the store and the simulations, not only this project's files; {whole - d:.0f} GB is free.",
                        d, listing["peak_disk_gb"], whole, ".0f")
    live = {j["id"]: j for j in listing["jobs"]}
    kids = {}
    for j in live.values():
        kids.setdefault(j["parent"] if j["parent"] in live else None, []).append(j)

    def held(j):
        """Cores a job holds: none for workflows and steps, which have pools of their own and mostly wait on the solves they ask for."""
        return f'{j["cores"]:g}' if KIND_POOL.get(j["kind"], "cores") == "cores" else '<span class="na" title="not counted in cores">–</span>'

    def mem(j):
        u = j.get("mem_used_gb")
        return "" if u is None else f"{u * 1024:.0f} MB" if u < 1 else f"{u:.1f} GB"

    def row(j, depth):
        t = now - (j["started"] or j["submitted"])
        state = "granted" if j["lease"] and j["state"] == "running" else j["state"]
        return (f'<tr class="{esc(state)}"><td>{j["id"]}</td><td><span class="kind {esc(j["kind"])}">{esc(j["kind"])}</span></td>'
                f'<td>{esc(state)}</td><td>{held(j)}</td><td>{mem(j)}</td><td>{clock(t)}</td>'
                f'<td style="padding-left:{8 + 18 * depth}px"><code>{esc(j["what"])}</code></td>'
                f'<td><button data-cancel="{j["id"]}">cancel</button></td></tr>')

    def walk(parent, depth):
        return "".join(row(j, depth) + walk(j["id"], depth + 1) for j in sorted(kids.get(parent, []), key=lambda j: j["id"]))
    head = "<tr><th>id</th><th>kind</th><th>state</th><th>cores</th><th>memory</th><th>time</th><th>what</th><th></th></tr>"
    body = walk(None, 0)
    table = f'<table class="jobs">{head}{body}</table>' if body else '<p class="empty">Nothing is running or waiting.</p>'
    done = "".join(f'<tr class="{"bad" if (d["returncode"] or d["state"] == "cancelled" or d["timed_out"]) and not d["lease"] else ""}">'
                   f'<td>{d["id"]}</td><td><span class="kind {esc(d["kind"])}">{esc(d["kind"])}</span></td>'
                   f'<td>{outcome(d)}</td>'
                   f'<td>{held(d)}</td><td></td><td>{clock((d["ended"] or now) - (d["started"] or d["submitted"]))}</td>'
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
    return page(f"{project}/{part}", nav(crumbs(project, part) + [(part, None)])
                + f'<h1>{html.escape(part)}</h1><ul class="tree">{roots}</ul>', "list")


def report_page(db, it):
    addr = store.address(it)
    p, q, n = addr.split("/")
    acts = (f'<a class="act" href="/{addr}.pdf">PDF</a><a class="act" href="/{addr}.json">JSON</a>'
            '<span class="live">connecting</span>')
    bar = nav(crumbs(p, q) + [(q, f"/{p}/{q}"), (n, None)], acts) + context(db, it)
    out = render(db, it, img=f"{n}/files/", link=f"{n}/try/")
    for t in store.trials(db, it):   # text that names a trial as `try/NAME` leads to its page
        out = out.replace(f"<code>try/{html.escape(t['name'])}</code>", f'<a href="{n}/try/{html.escape(t["name"])}">{html.escape(t["name"])}</a>')
    def versioned(m):      # a picture's address changes with its content, so an open page keeps the ones that did not and fetches those that did
        row = store.file_row(db, it, html.unescape(m[2]))
        return f'{m[1]}{m[2]}?v={row["sha256"][:12]}"' if row else m[0]
    out = re.sub(rf'(<img src="{n}/files/)([^"?]+)"', versioned, out)
    out = out.replace("</head>", f"<style>{(HERE / 'web.css').read_text()}</style></head>", 1)
    return out.replace("<body>", "<body>" + bar, 1).replace("</body>", TOC + LIVE + "</body>")


def context(db, it):
    """Where the iteration sits, under the top bar (web only; the PDF has none of it): the iteration it came from, those that
    came from it, the parts it uses with whether a newer iteration of each exists, a link up to the craft's pictures for a part
    below the assembly tree's root, and a link to its design trials."""
    esc, link = html.escape, (lambda i: f'<a href="/{esc(store.address(i))}">{esc(store.address(i).rsplit("/", 1)[1])}</a>')
    up = store.parent(db, it)
    kids = db.execute("SELECT * FROM iteration WHERE parent_id=? ORDER BY number", (it["id"],)).fetchall()
    rows = [("from", link(up) if up else "none"), ("next", ", ".join(map(link, kids)) or "none yet")]
    ms = members(db, it)
    if ms:   # down the assembly tree: the iterations this one was built from, or a part's newest where it records none
        rows.append(("contains", " ".join(
            f'<a class="chip {"differs" if m["differs"] else "stale" if m["newer"] else "current" if m["used"] else "unused"}" href="/{esc(store.address(m["it"]))}" '
            f'title="{esc("built from a different design: " + ", ".join(m["differs"]) + " differ" if m["differs"] else m["newer"] + " is newer" if m["newer"] else "current" if m["used"] else "no use recorded: its newest")}">'
            f'{esc(m["part"])}/{m["it"]["number"]}</a>' for m in ms)))
    inside = {store.address(m["it"]) for m in ms if m["used"]}
    deps = [d for d in store.dependencies(db, it) if d["iteration"] not in inside]
    if deps:
        rows.append(("parts used", " ".join(
            f'<a class="chip {"stale" if d["newer"] else "current"}" href="/{esc(d["iteration"])}" '
            f'title="{esc((d["role"] or "") + (" · " + d["newer"] + " is newer" if d["newer"] else " · current"))}">{esc(d["iteration"])}</a>'
            for d in deps)))
    tree = store.assembly(it["project_id"])
    if not store.pictures_craft(it) and (root := next(iter(tree))) and (n := store.newest(db, it["project_id"], root)) is not None:
        p = it["project_id"]   # the craft's own pictures (layout, flights) are the root's; a part links up to them
        rows.append(("the craft", f'<a href="/{esc(p)}/{esc(root)}/{n}">pictures and flights on {esc(root)}/{n}</a>'))
    ts = store.trials(db, it)
    if ts:   # the trials' own pages are linked from the Design trials section
        rows.append(("trials", f'<a href="#design-trials">{len(ts)} design trial{"s" * (len(ts) != 1)}</a>'))
    return '<div class="context">' + "".join(f"<span><b>{k}</b> {v}</span>" for k, v in rows) + "</div>"


TOC = """<script>
(() => {
  const toc = () => {
    document.querySelector("aside.toc")?.remove();
    const hs = [...document.querySelectorAll("h2")];
    if (hs.length < 3) return;
    const box = document.createElement("aside"); box.className = "toc";
    hs.forEach(h => {
      h.id ||= h.textContent.trim().replace(/^[0-9.]+\\s*/, "").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
      const a = document.createElement("a"); a.href = "#" + h.id; a.textContent = h.textContent.trim();
      a.addEventListener("click", () => h.closest("details")?.setAttribute("open", ""));
      box.append(a);
    });
    document.body.append(box);
    const links = new Map([...box.children].map(a => [a.hash.slice(1), a]));
    const seen = new IntersectionObserver(es => es.forEach(e => {
      if (!e.isIntersecting) return;
      box.querySelector(".on")?.classList.remove("on"); links.get(e.target.id)?.classList.add("on");
    }), {rootMargin: "0px 0px -70% 0px"});
    hs.forEach(h => seen.observe(h));
  };
  toc();
  new MutationObserver(() => document.querySelector("aside.toc") || toc()).observe(document.body, {childList: true});
})();
</script>"""


FIGURE = (".png", ".gif", ".jpg", ".jpeg", ".svg")


def trial_page(db, it, name):
    """A design trial's own page: what it changed, where it stopped, its criteria and measures, and every figure it made, grouped
    by folder. Web only: the iteration's trials table links here."""
    t = next((t for t in store.trials(db, it) if t["name"] == name), None)
    if t is None:
        raise KeyError(f"{store.address(it)}: no trial {name}")
    addr, esc = store.address(it), (lambda v: html.escape(str(v)))
    p, q, n = addr.split("/")
    d = StoreDoc(db, it)
    others = "".join(f'<li><a href="{esc(o["name"])}">{esc(o["name"])}</a> {d.inline(o["note"].partition(chr(10) * 2)[0])}</li>'
                     for o in store.trials(db, it) if o["name"] != name)
    out = [nav(crumbs(p, q) + [(q, f"/{p}/{q}"), (n, f"/{addr}"), ("try", None), (name, None)]),
           f"<h1>Trial {esc(name)} of {esc(addr)}</h1>"]
    asked, _, reading = t["note"].partition("\n\n")   # the question the trial asks leads the page; what it showed follows
    if asked:
        out.append(f"<p class='lead'>{d.inline(asked)}</p>")
    if reading:
        out.append(d.rich(reading))
    out.append("<p class='src'>A variant run on a copy of the design. It is not evidence for the criteria.</p>")
    rows = store.trial_rows(db, it, t)
    of_design = {m["id"]: m for m in store.measured(db, it)}
    if got := [r for r in rows if r["result"] == "measure"]:
        out.append("<h2>Results</h2><table class='trials'><tr><th>Measure</th><th>Design</th><th>Trial</th></tr>" + "".join(
            f'<tr><td>{esc(r["text"])}{", " + esc(r["unit"]) if r.get("unit") else ""}</td><td>{esc(of_design[r["id"]].get("shown") or "—")}</td>'
            f'<td><b>{esc(r["shown"])}</b></td></tr>' for r in got) + "</table>")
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
    elif not got and not any(r.get("measured") is not None for r in design.values()):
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
    if others:
        out.append(f"<h2>The iteration's other trials</h2><ul>{others}</ul>")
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
            if len(p) == 1:
                q = parse_qs(self.path.split("?", 1)[1]) if "?" in self.path else {}
                if q.get("status"):
                    it = store.find(db, q["status"][0])
                    return self.send(chips(it))
                if q.get("shelf"):
                    return self.send(shelf_page(db, p[0], q["shelf"][0], (q.get("set") or [None])[0]))
                return self.send(craft(db, p[0], (q.get("set") or [None])[0]))
            if len(p) == 2 and p[1] == "requirements":
                return self.send(requirements_page(db, p[0]))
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
    store.GENERATION = lambda: SESSIONS.generation   # the audit's cache follows every change (store.audited)
    store.local_connect().close()          # make or upgrade the database before anyone asks
    load_status()


class Server(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 1024     # connections waiting to be accepted; the default 5 overflows when every worker asks for a lease at once


def server(port, host="127.0.0.1"):
    """The store's server, not yet serving: the only owner of the database (storedb.py)."""
    global SCHED
    own()
    srv = Server((host, port), Handler)
    SCHED = scheduler.Scheduler(f"droneship-{srv.server_address[1]}")
    threading.Thread(target=refresher, daemon=True, name="status").start()
    return srv


def serve(port, host="127.0.0.1"):
    srv = server(port, host)
    print(f"http://{host}:{port}/  (store {store.ROOT})", flush=True)
    srv.serve_forever()
