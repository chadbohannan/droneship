"""Run CPU-heavy work through the store server's scheduler (scheduler.py), so that the whole machine has one limit, one queue and one
view of what runs. Scripts call this in place of subprocess.run and of their own process pools.

  jobs.run(argv, kind=..., cores=None, mem_gb=0, cwd=, env=, timeout=, stdout=PATH, merge=False) -> subprocess.CompletedProcess
      The server starts the command in its own cgroup scope when its turn comes, and returns its exit status and, unless `stdout`
      names a file to write, its output. Raises subprocess.TimeoutExpired as subprocess.run does.
  with jobs.lease(most, least=1, kind="batch") as n: ...
      n cores (least <= n <= most) for Python work in this process, such as a ProcessPoolExecutor(n). The server takes them back when
      the block ends or this process dies. Do not call run() inside a lease: the cores it would wait for may be the ones held.
      Lease per task, not per pool: `with lease(1)` round each case of a pool of cores() workers. A lease is never taken back
      early, so one held for a whole pool keeps real-time lanes waiting behind it (2026-12-20: two SITL lanes waited 70 s).
  jobs.follow(argv, kind="workflow") -> exit status
      Starts a command that belongs to the server, not to this process: closing the terminal leaves it running; Ctrl-C cancels it.
      Its output is copied here as it comes. `tool run`, `try`, `faults`, `ranges` and `impact` run themselves this way.
  jobs.cores()   the scheduler's cores: how many jobs of one core can run at once

Kinds, in the order the queue serves them: "realtime" (SITL lanes, which fail when starved), "solve" and "cad", then "batch". "step"
(a workflow's step) and "workflow" have pools of their own, so that a step waiting for its solves holds no core (scheduler.py).
Inside a job DRONESHIP_IN_JOB is set, so a workflow command started there runs in place rather than submitting itself again.
The first call starts the store server if none answers, as every `tool` command does. DRONESHIP_JOBS=local, or a server that cannot
be reached, runs everything here directly instead, with no machine-wide limit: for running a step by hand.
"""
import contextlib
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

KINDS = ("realtime", "solve", "cad", "batch", "step", "workflow")
_reach = None   # None: not tried yet; else the server's hello, or False to run locally


def memory_gb():
    try:
        for line in Path("/proc/meminfo").read_text().splitlines():
            if line.startswith("MemTotal:"):
                return int(line.split()[1]) / 2 ** 20
    except OSError:
        pass
    return 8.0


def default_cores():
    """Three quarters of the logical CPUs, or DRONESHIP_CORES. Hyperthreads do speed this work up; the rest are left for the desktop,
    the server and the workflows' bookkeeping (timings: wiki design-iteration-store.md, 2026-12-20)."""
    return max(1, int(os.environ.get("DRONESHIP_CORES") or (os.cpu_count() or 1) * 3 // 4))


def url():
    return os.environ.get("DRONESHIP_URL", "http://localhost:8765").rstrip("/") + "/jobs"


class Lost(RuntimeError):
    """The server stopped while it ran this process's work; its jobs died with it, so run the step again."""


def call(op, wait_s=0, **kw):
    body = json.dumps({"op": op, **kw}).encode()
    req = urllib.request.Request(url(), body, {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=wait_s + 30) as r:
            res = json.loads(r.read())
    except (urllib.error.URLError, ConnectionError) as e:
        if op in ("hello", "submit", "lease"):
            raise
        raise Lost(f"the store server at {url()} stopped while job {kw.get('id')} was out ({e}); its jobs died with it, run again") from None
    if "error" in res:
        raise RuntimeError(f"scheduler: {res['error']}")
    return res


def server():
    """The scheduler's hello, or False when the work runs here."""
    global _reach
    if _reach is None:
        if os.environ.get("DRONESHIP_JOBS") == "local":
            _reach = False
            return _reach
        try:
            _reach = call("hello")
        except urllib.error.HTTPError as e:
            if e.code == 404:   # a server from before the scheduler: running here would quietly lose the machine-wide limit
                raise RuntimeError(f"the store server at {url()} has no scheduler: it is older than jobs.py; stop it (it restarts itself)") from None
            raise
        except (urllib.error.URLError, ConnectionError, TimeoutError, json.JSONDecodeError):
            try:
                sys.path.insert(0, str(Path(__file__).resolve().parent))
                import store
                import storedb
                storedb.connect(store.ROOT).close()
                _reach = call("hello")
            except Exception as e:  # noqa: BLE001 - any failure to reach it means running here
                print(f"jobs: no scheduler ({e}); running here without a machine-wide limit", file=sys.stderr)
                _reach = False
    return _reach


def cores():
    s = server()
    return int(s["cores"]) if s else default_cores()


def owner():
    """This process, as the scheduler recognises it: pid and start time, so that a reused pid is not taken for it."""
    return {"pid": os.getpid(), "start": Path(f"/proc/{os.getpid()}/stat").read_text().rsplit(")", 1)[1].split()[19]}


def run(argv, *, kind="solve", cores=None, mem_gb=0.0, cwd=None, env=None, timeout=None, stdout=None, merge=False):
    argv = [str(a) for a in argv]
    env = dict(os.environ if env is None else env)
    cwd = str(Path(cwd or os.getcwd()).resolve())
    if not server():
        return local_run(argv, cwd, env, timeout, stdout, merge)
    job = call("submit", argv=argv, kind=kind, cores=cores, mem_gb=mem_gb, cwd=cwd, env=env, timeout=timeout,
               stdout=str(Path(stdout).resolve()) if stdout else None, merge=merge, owner=owner())["id"]
    try:
        while True:
            res = call("wait", wait_s=30, id=job, for_s=30)
            if res["state"] in ("done", "cancelled"):
                break
    except BaseException:
        with contextlib.suppress(Exception):
            call("cancel", id=job)
        raise
    if res.get("timed_out"):
        raise subprocess.TimeoutExpired(argv, timeout)
    if res["state"] == "cancelled":
        raise RuntimeError(f"job {job} ({argv[0]}) was cancelled")
    return subprocess.CompletedProcess(argv, res["returncode"], res.get("stdout", ""), res.get("stderr", ""))


def follow(argv, *, kind="workflow", cwd=None, env=None):
    """Run argv as a job the server owns, copying its output here as it comes; returns its exit status."""
    argv = [str(a) for a in argv]
    env = {**(os.environ if env is None else env), "DRONESHIP_IN_JOB": "1"}
    cwd = str(Path(cwd or os.getcwd()).resolve())
    if not server():
        return subprocess.run(argv, cwd=cwd, env=env).returncode
    job = call("submit", argv=argv, kind=kind, cwd=cwd, env=env, stream=True)["id"]   # no owner: it outlives this process
    at = err_at = 0
    try:
        while True:
            res = call("read", wait_s=30, id=job, offset=at, err_offset=err_at, for_s=30)
            sys.stdout.write(res["out"]), sys.stderr.write(res["err"])
            sys.stdout.flush(), sys.stderr.flush()
            at, err_at = res["offset"], res["err_offset"]
            if res["state"] in ("done", "cancelled") and not res["out"] and not res["err"]:
                break
    except KeyboardInterrupt:
        with contextlib.suppress(Exception):
            call("cancel", id=job)
        print(f"\ncancelled job {job}", file=sys.stderr)
        return 130
    except Lost as e:
        print(f"\n{e}", file=sys.stderr)
        return 1
    if res["state"] == "cancelled":
        print(f"job {job} was cancelled", file=sys.stderr)
        return 130
    return res.get("returncode", 1)


def local_run(argv, cwd, env, timeout, stdout, merge):
    err = subprocess.STDOUT if merge else subprocess.PIPE
    if stdout:
        with open(stdout, "w") as f:
            r = subprocess.run(argv, cwd=cwd, env=env, stdout=f, stderr=err, text=True, timeout=timeout)
        return subprocess.CompletedProcess(argv, r.returncode, "", r.stderr or "")
    return subprocess.run(argv, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=err, text=True, timeout=timeout)


@contextlib.contextmanager
def lease(most, least=1, kind="batch"):
    most, least = max(1, int(most)), max(1, int(least))
    if kind == "batch":
        with contextlib.suppress(OSError):
            os.nice(10 - os.nice(0))   # below the real-time SITL lanes: leased work runs outside the scopes, so its CPUWeight cannot do this
    if not server():
        yield min(most, default_cores())
        return
    held = call("lease", most=most, least=min(least, most), kind=kind, owner=owner())["id"]
    try:
        while True:
            res = call("wait", wait_s=30, id=held, for_s=30)
            if res["state"] == "granted":
                break
            if res["state"] in ("done", "cancelled"):
                raise RuntimeError(f"lease {held} was cancelled")
        yield int(res["cores"])
    finally:
        with contextlib.suppress(Exception):
            call("release", id=held)
