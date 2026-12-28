"""The store's database behind one server, so that every reader and writer goes through one owner.

`tool serve` (web.py) owns the SQLite file. Every other process, `tool` commands and the workflow steps they run alike, reaches it
through `connect()`, which returns a connection that acts as sqlite3's does (execute, executemany, executescript, commit, rollback,
`with db:`, rows by name or position, lastrowid, rowcount) and sends each statement to the server's POST /db.

The server keeps one SQLite connection for each client connection (a session) and lets one session at a time own the database: from
its first statement until it is out of a transaction again (commit, rollback, or a statement that opens none). The others wait for it
(OWN_WAIT_S) rather than fail with "database is locked", so commands, trials, faults and ranges can run at once. A session that sits
inside a transaction with no request for IDLE_S is rolled back and loses the database, as a process that dies mid-transaction would.

connect() starts the server when nothing answers at DRONESHIP_URL (default http://localhost:8765) on this machine, with the same
DRONESHIP_STORE, and refuses a server that serves another store.
"""
import atexit
import http.client
import json
import os
import sqlite3
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

OWN_WAIT_S = 300.0
IDLE_S = 120.0
START_S = 15.0
ERRORS = {c.__name__: c for c in (sqlite3.IntegrityError, sqlite3.OperationalError, sqlite3.ProgrammingError, sqlite3.DatabaseError)}


# ---------------------------------------------------------------------------------------------------------- the server

class Sessions:
    """The server's side: sessions, each with its own SQLite connection, and the one that owns the database."""

    def __init__(self, opener, root):
        self.opener, self.root = opener, str(Path(root).resolve())
        self.conns, self.seen, self.next, self.busy = {}, {}, 0, set()
        self.owner, self.closed = None, False
        self.generation, self.dirty, self.changes = 0, set(), {}   # bumped by every change, and again when its transaction ends (store.audited)
        self.cv = threading.Condition()
        threading.Thread(target=self.reap, daemon=True).start()

    def close(self):
        """Roll back and forget every session, and stop the reaper: the server is done with this store."""
        with self.cv:
            for s in list(self.conns):
                self.drop(s)
            self.closed = True
            self.cv.notify_all()

    def reap(self):
        while not self.closed:
            with self.cv:
                self.cv.wait(timeout=min(IDLE_S / 4, 5.0))
                s = self.owner
                if s is not None and s not in self.busy and time.monotonic() - self.seen.get(s, 0) > IDLE_S:
                    self.drop(s)

    def drop(self, s):
        """Roll back and forget session s. The caller holds self.cv."""
        c = self.conns.pop(s, None)
        self.seen.pop(s, None)
        self.changes.pop(s, None)
        if s in self.dirty:   # its changes were rolled back
            self.dirty.discard(s)
            self.generation += 1
        if c is not None:
            try:
                c.rollback()
                c.close()
            except sqlite3.Error:
                pass
        if self.owner == s:
            self.owner = None
            self.cv.notify_all()

    def handle(self, req):
        if req.get("root") and str(Path(req["root"]).resolve()) != self.root:
            return {"error": {"type": "OperationalError", "message": f"this server serves the store {self.root}, not {req['root']}"}}
        op, s = req.get("op"), req.get("session")
        if op == "hello":
            return {"root": self.root}
        if op == "status":
            with self.cv:
                now = time.monotonic()
                return {"owner": self.owner, "sessions": len(self.conns), "busy": sorted(self.busy),
                        "owner_idle_s": now - self.seen[self.owner] if self.owner in self.seen else None}
        with self.cv:
            if op == "open":
                self.next += 1
                s = self.next
                self.conns[s], self.seen[s] = None, time.monotonic()
                return {"session": s}
            if s not in self.conns:
                return {"error": {"type": "OperationalError", "message": "the store's server lost this connection (idle in a transaction, or restarted)"}}
            if op == "close":
                self.drop(s)
                return {}
            end = time.monotonic() + OWN_WAIT_S
            while self.owner not in (None, s):
                if not self.cv.wait(timeout=end - time.monotonic()) and time.monotonic() >= end:
                    return {"error": {"type": "OperationalError", "message": f"the store stayed busy for {OWN_WAIT_S:.0f} s"}}
            self.owner = s
            self.seen[s] = time.monotonic()
            if self.conns[s] is None:
                self.conns[s] = self.opener()
            c = self.conns[s]
            self.busy.add(s)
        try:
            out = run(c, op, req)
        except sqlite3.Error as e:
            out = {"error": {"type": type(e).__name__ if type(e).__name__ in ERRORS else "DatabaseError", "message": str(e)}}
        with self.cv:
            self.busy.discard(s)
            self.seen[s] = time.monotonic()
            if c.total_changes != self.changes.get(s, 0):   # a change: visible to this session now, to the others at commit
                self.changes[s] = c.total_changes
                self.generation += 1
                self.dirty.add(s)
            if not c.in_transaction and s in self.dirty:
                self.dirty.discard(s)
                self.generation += 1
            if not c.in_transaction and self.owner == s:
                self.owner = None
                self.cv.notify_all()
        return out


def run(c, op, req):
    if op == "execute":
        cur = c.execute(req["sql"], req.get("params", ()))
    elif op == "executemany":
        cur = c.executemany(req["sql"], req.get("params", []))
    elif op == "executescript":
        cur = c.executescript(req["sql"])
    elif op == "commit":
        c.commit()
        return {}
    elif op == "rollback":
        c.rollback()
        return {}
    else:
        raise sqlite3.ProgrammingError(f"unknown operation {op!r}")
    cols = [d[0] for d in cur.description] if cur.description else []
    return {"columns": cols, "rows": [list(r) for r in cur.fetchall()] if cols else [], "lastrowid": cur.lastrowid, "rowcount": cur.rowcount}


# ---------------------------------------------------------------------------------------------------------- the client

class Row:
    """A row as sqlite3.Row gives it: by column name or position, keys(), and its values when iterated."""
    __slots__ = ("_cols", "_vals")

    def __init__(self, cols, vals):
        self._cols, self._vals = cols, vals

    def __getitem__(self, k):
        if isinstance(k, (int, slice)):
            return self._vals[k]
        try:
            return self._vals[self._cols[k]]
        except KeyError:
            raise IndexError("No item with that key") from None

    def keys(self):
        return list(self._cols)

    def __iter__(self):
        return iter(self._vals)

    def __len__(self):
        return len(self._vals)

    def __eq__(self, other):
        return isinstance(other, Row) and self._cols == other._cols and self._vals == other._vals

    def __hash__(self):
        return hash(tuple(self._vals))

    def __repr__(self):
        return f"Row({dict(zip(self._cols, self._vals))})"


class Cursor:
    def __init__(self, res):
        cols = {c: i for i, c in enumerate(res.get("columns", []))}
        self.description = [(c, None, None, None, None, None, None) for c in res.get("columns", [])] or None
        self._rows = [Row(cols, v) for v in res.get("rows", [])]
        self._i = 0
        self.lastrowid, self.rowcount = res.get("lastrowid"), res.get("rowcount", -1)

    def fetchone(self):
        if self._i >= len(self._rows):
            return None
        self._i += 1
        return self._rows[self._i - 1]

    def fetchall(self):
        out, self._i = self._rows[self._i:], len(self._rows)
        return out

    def __iter__(self):
        while (r := self.fetchone()) is not None:
            yield r


class Connection:
    """A connection to the store through its server, used as a sqlite3 connection is."""

    def __init__(self, url, root):
        self.url, self.root, self.session, self.http = url.rstrip("/") + "/db", str(root), None, None
        self.row_factory = None          # rows always come as Row; kept so that code setting it still runs
        self.session = self.call("open")["session"]
        atexit.register(self.close)

    def call(self, op, **kw):
        body = json.dumps({"op": op, "session": self.session, "root": self.root, **kw}).encode()
        for again in (False, True):      # one connection, kept open; once more on a fresh one if the server closed it
            try:
                if self.http is None:
                    u = urlparse(self.url)
                    self.http = http.client.HTTPConnection(u.hostname, u.port or 80, timeout=OWN_WAIT_S + 60)
                self.http.request("POST", "/db", body, {"Content-Type": "application/json"})
                res = json.loads(self.http.getresponse().read())
                break
            except (http.client.HTTPException, ConnectionError):
                self.http = None
                if again:
                    raise
        if "error" in res:
            raise ERRORS.get(res["error"]["type"], sqlite3.DatabaseError)(res["error"]["message"])
        return res

    def execute(self, sql, params=()):
        return Cursor(self.call("execute", sql=sql, params=list(params)))

    def executemany(self, sql, seq):
        return Cursor(self.call("executemany", sql=sql, params=[list(p) for p in seq]))

    def executescript(self, sql):
        return Cursor(self.call("executescript", sql=sql))

    def commit(self):
        self.call("commit")

    def rollback(self):
        self.call("rollback")

    def close(self):
        if self.session is not None:
            try:
                self.call("close")
            except (OSError, sqlite3.Error):
                pass
            self.session = None

    def __enter__(self):
        return self

    def __exit__(self, kind, *_):
        self.rollback() if kind else self.commit()
        return False


class InProcess(Connection):
    """A connection inside the server itself (its own web pages), through the same sessions and owner as everyone else."""

    def __init__(self, sessions):
        self.sessions, self.root, self.session, self.row_factory = sessions, sessions.root, None, None
        self.session = self.call("open")["session"]

    def call(self, op, **kw):
        res = self.sessions.handle(json.loads(json.dumps({"op": op, "session": self.session, "root": self.root, **kw})))
        if "error" in res:
            raise ERRORS.get(res["error"]["type"], sqlite3.DatabaseError)(res["error"]["message"])
        return res


def answers(url, root):
    """True when a store server answers at url and serves root; raises if it serves another store."""
    try:
        body = json.dumps({"op": "hello"}).encode()
        with urllib.request.urlopen(urllib.request.Request(url.rstrip("/") + "/db", body, {"Content-Type": "application/json"}), timeout=5) as r:
            res = json.loads(r.read())
    except (urllib.error.URLError, ConnectionError, TimeoutError, json.JSONDecodeError):
        return False
    if str(Path(res.get("root", "")).resolve()) != str(Path(root).resolve()):
        raise sqlite3.OperationalError(f"the store server at {url} serves {res.get('root')}, not {root}; stop it or set DRONESHIP_URL")
    return True


def start(url, root):
    """Start `tool serve` for root on url's port, detached, and wait until it answers."""
    u = urlparse(url)
    if u.hostname not in ("localhost", "127.0.0.1"):
        raise sqlite3.OperationalError(f"no store server answers at {url}, and it is not on this machine to start")
    Path(root).mkdir(parents=True, exist_ok=True)
    env = {**os.environ, "DRONESHIP_STORE": str(root)}
    with open(Path(root) / "server.log", "a") as log:   # the server keeps its own copy
        subprocess.Popen([sys.executable, str(Path(__file__).with_name("tool")), "serve", "--port", str(u.port or 80)],
                         stdout=log, stderr=log, stdin=subprocess.DEVNULL, env=env, start_new_session=True)
    end = time.monotonic() + START_S
    while time.monotonic() < end:
        if answers(url, root):
            return
        time.sleep(0.1)
    raise sqlite3.OperationalError(f"started the store server for {root} at {url}, but it did not answer; see {Path(root) / 'server.log'}")


def connect(root):
    url = os.environ.get("DRONESHIP_URL", "http://localhost:8765")
    if not answers(url, root):
        start(url, root)
    return Connection(url, root)
