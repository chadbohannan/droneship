"""Store reports: the compose.py renderer fed from the store, a local web view that updates live, and PDF export.

  /                         projects and parts
  /PROJECT/PART             the part's iteration tree
  /PROJECT/PART/N           the report (anchors: block keys, C1.., #criteria, #review)
  /PROJECT/PART/N.json      store.show()
  /PROJECT/PART/N.pdf       the report printed by headless Chrome
  /PROJECT/PART/N/files/P   a stored file
  /PROJECT/PART/N/events    server-sent events: 'change' when the iteration's data changes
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


def trial_summary(db, it, most=6):
    """The design trials for the report: the criteria whose value some variant changed, and each variant's. None without trials."""
    ts = store.trials(db, it)
    if not ts:
        return None
    reqs = store.uncovered(db, it)
    now = [{**r, "shown": format_value(r["measured"], r.get("fmt")) if r["measured"] is not None else None} for r in store.evaluate(db, it) + reqs]
    cells = [store.trial_rows(db, it, t) for t in ts]
    differ = [i for i, r in enumerate(now) if any(c[i]["shown"] not in (None, r["shown"]) for c in cells)]
    esc, short = (lambda s: html.escape(str(s))), (lambda v: v if len(v) < 60 else v[:57] + "...")

    def differs(t):
        out = [f"<code>{esc(n)}</code>" + (f" {esc(short(a))}, not {esc(short(b))}" if a and b else " changed" if not a and not b else " added" if a else " missing")
               for n, a, b in store.trial_changes(db, it, t)]
        return out[:most] + ([f"and {len(out) - most} more"] if len(out) > most else [])
    return {"now": [now[i] for i in differ], "rows": [{"name": t["name"], "note": t["note"], "failed": t["failed_step"], "differs": differs(t),
                                                         "cells": [c[i] for i in differ]} for t, c in zip(ts, cells)]}


def behind(db, it):
    """What stands behind the results, for the report's section of that name."""
    try:
        fx = estimates.effects(db, it)
    except ValueError:  # store.warnings() reports it
        fx = {"estimates": [], "criteria": []}
    return {"ranges": fx, "faults": store.faults(db, it), "allowances": store.allowances(db, it), "estimates": store.inherited_estimates(db, it),
            "rules": [(store.address(b), c) for b in store.builds_on(db, it) if (c := store.rule_changes(db, it, b))]}


def render(db, it, img="", full=False):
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
                          notes=store.warnings(db, it), trials=trial_summary(db, it), behind=said, views=store.views(db, it))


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
    return page("Design iterations", nav([("store", None)]) + f"<h1>Design iterations</h1>{body}", "list")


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
                f'{compose.badge(compose.verdict(store.evaluate(db, it)))}'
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
    out = render(db, it, img=f"{n}/files/")
    out = out.replace("</head>", f"<style>{(HERE / 'web.css').read_text()}</style></head>", 1)
    return out.replace("<body>", "<body>" + bar, 1).replace("</body>", LIVE + "</body>")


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
        if self.path.rstrip("/") != "/db":
            return self.send(error(self.path, "Not found"), code=404)
        req = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        self.send(json.dumps(SESSIONS.handle(req)), "application/json")

    def log_message(self, fmt, *args):
        if not self.path.startswith("/db"):
            super().log_message(fmt, *args)

    def do_GET(self):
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


def own():
    """Make the server the owner of store.ROOT's database, as it is now, retiring the sessions of any store it served before."""
    global SESSIONS
    if SESSIONS is not None:
        SESSIONS.close()
    SESSIONS = storedb.Sessions(store.local_connect, store.ROOT)
    store.local_connect().close()          # make or upgrade the database before anyone asks


def server(port, host="127.0.0.1"):
    """The store's server, not yet serving: the only owner of the database (storedb.py)."""
    own()
    srv = ThreadingHTTPServer((host, port), Handler)
    srv.daemon_threads = True
    return srv


def serve(port, host="127.0.0.1"):
    srv = server(port, host)
    print(f"http://{host}:{port}/  (store {store.ROOT})", flush=True)
    srv.serve_forever()
