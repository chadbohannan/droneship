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
import store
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
    """Rows of the "Parts used" table: one per dependency, flagged when a newer iteration was accepted."""
    rows = []
    for dep in store.dependencies(db, it):
        on = store.find(db, dep["iteration"])
        rv = db.execute("SELECT decision FROM review WHERE iteration_id=? ORDER BY id DESC LIMIT 1",
                        (on["id"],)).fetchone()
        new = dep["newer_accepted"]
        rows.append([html.escape(dep["role"] or "—"), f'<a href="{dep["url"]}">{html.escape(dep["iteration"])}</a>',
                     compose.badge(compose.verdict(store.evaluate(db, on))),
                     compose.badge(rv["decision"] if rv else "pending"),
                     compose.badge("stale") + f" {html.escape(new)} accepted" if new else compose.badge("current")])
    return rows


def render(db, it, img=""):
    """Report HTML of a store iteration; figure URLs are `img` + path."""
    meta = json.loads(it["meta"])
    c = db.execute("SELECT * FROM criteria WHERE iteration_id=?", (it["id"],)).fetchone()
    rv = db.execute("SELECT doc FROM review WHERE iteration_id=? ORDER BY id DESC LIMIT 1", (it["id"],)).fetchone()
    rep = dict(meta, id=store.address(it),
               blocks=[dict(json.loads(b["body"]), type=b["type"], key=b["key"]) for b in store.blocks(db, it)])
    d = StoreDoc(db, it, img)
    return compose.render(d, rep, json.loads(c["doc"]), {"locked_at": c["locked_at"], "sha256": c["sha256"]},
                          store.evaluate(db, it), json.loads(rv["doc"]) if rv else {},
                          lambda used: compose.provenance(used, lambda f: store.file_doc(db, it, f), str),
                          f"report/tool report build {store.address(it)}", "<code>tool review add</code>",
                          anchors=True, parts=parts_used(db, it))


def build(db, it, out=None):
    """PDF of a store iteration: its files are checked out into the workspace, beside report.html."""
    errs = store.check(db, it)
    if errs:
        raise SystemExit("cannot build:\n  " + "\n  ".join(errs))
    ws = store.checkout(db, it)
    page = ws / "report.html"
    page.write_text(render(db, it))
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
                                (SELECT MAX(id) FROM review WHERE iteration_id=?)""", (i, i, i, i, i)).fetchone()[:]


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
        rv = db.execute("SELECT decision FROM review WHERE iteration_id=? ORDER BY id DESC LIMIT 1",
                        (it["id"],)).fetchone()
        kids = [c for c in its if c["parent_id"] == it["id"]]
        sub = " · ".join(x for x in (it["created"][:10], it["source_path"] and Path(it["source_path"]).name) if x)
        return (f'<li><a class="row" href="/{html.escape(store.address(it))}"><span class="n">{it["number"]}</span>'
                f'<span class="t">{html.escape(meta.get("title") or "(untitled)")}<small>{html.escape(sub)}</small></span>'
                f'{compose.badge(compose.verdict(store.evaluate(db, it)))}'
                f'{" " + compose.badge("review: " + rv["decision"]) if rv else ""}</a>'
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
    def send(self, body, ctype="text/html; charset=utf-8", code=200):
        body = body.encode() if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        db = store.connect()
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


def serve(port, host="127.0.0.1"):
    srv = ThreadingHTTPServer((host, port), Handler)
    srv.daemon_threads = True
    print(f"http://{host}:{port}/  (store {store.ROOT})", flush=True)
    srv.serve_forever()
