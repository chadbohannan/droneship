"""The machine's one scheduler for CPU-heavy work, inside the store server (web.py routes POST /jobs here; jobs.py is the client).

Why: workflows, steps and scripts each ran their own pools, which multiplied to hundreds of processes; a shared set of lock files then
capped them, but only at the innermost layer, by polling, with no view of what ran (2026-12-20, wiki design-iteration-store.md).
Three pools each serve their queue in order of kind, then arrival:

  cores   realtime  SITL lanes, 0.5 core each by default, as measured (ArduCopter, the physics model and the flight script), CPUWeight 1000
          solve/cad FEM meshes and solves, SolidCraft, CPUWeight 100
          batch     Python pools that lease cores (balloon flights), CPUWeight 20
  steps   step      a workflow's steps, as many at once as there are cores (DRONESHIP_STEPS), CPUWeight 100
  workflows         `tool run`, `try`, `faults`, `ranges`, `impact`: 4 at once (DRONESHIP_WORKFLOWS), CPUWeight 50

A step mostly waits on the solves and lanes it asks for, and it could not get them if steps held the cores, so steps and workflows count
against their own pools; a step's own Python is bounded by the number of steps, not counted in cores. A workflow's copies are threads in its
one process. A job is a command the server starts; a lease is cores granted to a client's own process. In each pool the head of the
queue waits for room, and nothing behind it overtakes it, so a job that needs several cores is not starved by 1-core solves. Jobs also declare memory, and their sum
stays within half the machine's (DRONESHIP_JOB_MEMORY_GB). A job whose owner process dies is cancelled, and a lease freed.

Each job runs as jobwrap.py in its own transient systemd user scope (cgroup), started from one long-lived launcher thread with
PR_SET_PDEATHSIG = SIGTERM: when the server dies, even by SIGKILL, every job's wrapper kills its whole scope (the death signal
follows the thread that forked, so a short-lived request thread would kill its jobs early). A scope's MemoryMax is 60 % of the
machine, so no single job can freeze it. On start the server kills any scope an earlier server on the same port left. Without
systemd-run (or with DRONESHIP_SCOPES=0) a job gets its own process group instead.
"""
import ctypes
import itertools
import os
import queue
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import jobs as client

KINDS = {"realtime": ("cores", 0, 1000), "solve": ("cores", 1, 100), "cad": ("cores", 1, 100), "batch": ("cores", 2, 20),
         "step": ("steps", 0, 100), "workflow": ("workflows", 0, 50)}   # kind: (pool, queue order, CPUWeight)
WRAP = Path(__file__).resolve().with_name("jobwrap.py")
PR_SET_PDEATHSIG = 1
KEEP_DONE = 200     # finished jobs listed
SAMPLE_S = 2        # between readings of memory and disk, so that a peak is caught with no page open


def scopes_work():
    if os.environ.get("DRONESHIP_SCOPES") == "0" or not shutil.which("systemd-run") or not shutil.which("systemctl"):
        return False
    r = subprocess.run(["systemd-run", "--user", "--scope", "--quiet", "--collect", "true"], capture_output=True)
    return r.returncode == 0


def alive(owner):
    """True while the process `owner` (jobs.owner()) runs."""
    try:
        stat = Path(f"/proc/{owner['pid']}/stat").read_text()
    except OSError:
        return False
    return stat.rsplit(")", 1)[1].split()[19] == owner["start"]


def die_with_launcher():
    ctypes.CDLL(None, use_errno=True).prctl(PR_SET_PDEATHSIG, signal.SIGTERM)


def memory_used(pid, unit=None):
    """GB of memory a job uses now: its systemd scope's memory.current (the job and everything it started), else the resident
    memory of its process group; None when neither can be read."""
    try:
        cg = Path(f"/proc/{pid}/cgroup").read_text().strip().split("::", 1)[-1]
        if unit and cg.rsplit("/", 1)[-1] == unit + ".scope":    # the job's own scope, never one it merely runs inside
            return int((Path("/sys/fs/cgroup") / cg.lstrip("/") / "memory.current").read_text()) / 2 ** 30
    except (OSError, ValueError):
        pass
    total, page = 0, os.sysconf("SC_PAGE_SIZE")
    try:
        pgid = os.getpgid(pid)
    except OSError:
        return None
    for d in Path("/proc").iterdir():
        if d.name.isdigit():
            try:
                if os.getpgid(int(d.name)) == pgid:
                    total += int((d / "statm").read_text().split()[1]) * page
            except (OSError, ValueError):
                pass
    return total / 2 ** 30


def tree_memory(pid):
    """GB of resident memory of a process and everything it started, for a lease: its work runs in its owner, which the server did
    not start. None when the process is gone."""
    total, page, seen, todo = 0, os.sysconf("SC_PAGE_SIZE"), set(), [pid]
    while todo:
        p = todo.pop()
        try:
            total += int(Path(f"/proc/{p}/statm").read_text().split()[1]) * page
            seen.add(p)
            todo += [int(c) for t in Path(f"/proc/{p}/task").iterdir() for c in (t / "children").read_text().split() if int(c) not in seen]
        except (OSError, ValueError, IndexError):
            pass
    return total / 2 ** 30 if pid in seen else None


def command(owner):
    """The command line of a lease's owner; [] when it cannot be read."""
    try:
        return [a for a in Path(f"/proc/{owner['pid']}/cmdline").read_bytes().decode(errors="replace").split("\0") if a]
    except (OSError, TypeError, KeyError):
        return []


def disk_used():
    """(used, size) in GB of the disk that holds the store and the simulations' results. Size is what users can fill, as `df` reckons its percentage."""
    d = shutil.disk_usage(WRAP.parent)
    return d.used / 2 ** 30, (d.used + d.free) / 2 ** 30


class Job:
    def __init__(self, n, req, lease):
        self.id, self.lease, self.kind = n, lease, req.get("kind", "batch" if lease else "solve")
        if self.kind not in KINDS:
            raise ValueError(f"no such kind {self.kind!r}; the kinds are {', '.join(KINDS)}")
        self.owner, self.mem = req.get("owner"), float(req.get("mem_gb") or 0)
        self.most, self.least = (int(req.get("most", 1)), int(req.get("least", 1))) if lease else (0, 0)
        self.cores = 0.0 if lease else 1.0 if KINDS[self.kind][0] != "cores" else float(req.get("cores") or (0.5 if self.kind == "realtime" else 1))
        self.argv, self.cwd, self.env = req.get("argv"), req.get("cwd"), req.get("env")
        self.by = command(self.owner) if lease else []   # who holds the lease: read now, as the owner may be gone when the finished list is drawn
        self.timeout, self.stdout, self.merge = req.get("timeout"), req.get("stdout"), bool(req.get("merge"))
        self.pool, self.stream = KINDS[self.kind][0], bool(req.get("stream"))   # stream: output is read as it comes (op read), not returned
        self.state, self.result, self.proc = "queued", {}, None
        self.submitted, self.started, self.ended = time.time(), None, None
        self.parent = None     # the job whose scope the owner runs in: a step's workflow, a solve's step
        self.changed = threading.Event()

    def view(self):
        return {"id": self.id, "kind": self.kind, "lease": self.lease, "state": self.state, "cores": self.cores, "mem_gb": self.mem,
                "argv": self.argv, "what": what(self), "cwd": self.cwd, "owner": (self.owner or {}).get("pid"), "parent": self.parent,
                "submitted": self.submitted, "started": self.started, "ended": self.ended, "returncode": self.result.get("returncode"),
                "timed_out": self.result.get("timed_out", False)}


class Scheduler:
    def __init__(self, tag, cores=None, memory_gb=None, scopes=None, steps=None, workflows=None):
        self.tag = tag    # unit names start with it, e.g. droneship-8765
        self.cores = float(cores or client.default_cores())
        self.size = {"cores": self.cores, "steps": float(steps or os.environ.get("DRONESHIP_STEPS") or max(1, int(self.cores))),
                     "workflows": float(workflows or os.environ.get("DRONESHIP_WORKFLOWS") or 4)}
        self.memory = float(memory_gb or os.environ.get("DRONESHIP_JOB_MEMORY_GB") or client.memory_gb() * 0.5)
        self.scopes = scopes_work() if scopes is None else scopes
        self.cv = threading.Condition()
        self.jobs, self.seq, self.done = {}, itertools.count(1), []
        self.out = Path(tempfile.mkdtemp(prefix=f"{tag}-jobs-"))
        self.since, self.peak = time.time(), {"memory": None, "disk": None}     # the highest readings since the server started, GB
        self.reap()
        self.launches = queue.Queue()
        threading.Thread(target=self.launcher, daemon=True, name="launcher").start()
        threading.Thread(target=self.watch, daemon=True, name="owners").start()
        threading.Thread(target=self.sample, daemon=True, name="gauges").start()

    # ------------------------------------------------------------------ requests

    def handle(self, req):
        try:
            op = req.get("op")
            if op == "hello":
                return {"cores": self.cores, "memory_gb": self.memory, "scopes": self.scopes, "pools": self.size}
            if op == "read":
                return self.read(int(req["id"]), int(req.get("offset", 0)), int(req.get("err_offset", 0)), float(req.get("for_s", 0)))
            if op in ("submit", "lease"):
                return {"id": self.add(req, op == "lease")}
            if op == "wait":
                return self.wait(int(req["id"]), float(req.get("for_s", 30)))
            if op in ("release", "cancel"):
                self.cancel(int(req["id"]))
                return {}
            if op == "list":
                return self.list()
            return {"error": f"no such op {op!r}"}
        except (KeyError, ValueError, TypeError) as e:
            return {"error": f"{type(e).__name__}: {e}"}

    def add(self, req, lease):
        with self.cv:
            j = Job(next(self.seq), req, lease)
            j.parent = self.scope_of(j.owner)
            if not lease and not j.argv:
                raise ValueError("a job needs argv")
            self.jobs[j.id] = j
            self.schedule()
            return j.id

    def wait(self, n, for_s):
        j = self.jobs.get(n) or next((d for d in self.done if d.id == n), None)
        if j is None:
            raise KeyError(f"no job {n}")
        end = time.monotonic() + for_s
        while j.state in ("queued", "running") and not (j.lease and j.state == "running") and time.monotonic() < end:
            j.changed.wait(max(0.0, min(1.0, end - time.monotonic())))
            j.changed.clear()
        res = {"id": n, "state": "granted" if j.lease and j.state == "running" else j.state, "cores": j.cores}
        if j.state in ("done", "cancelled") and not j.lease:
            res.update(j.result)
        return res

    def cancel(self, n):
        with self.cv:
            j = self.jobs.get(n)
            if j is None:
                return
            if j.state == "queued" or j.lease:
                self.finish(j, "cancelled" if j.state == "queued" else "done")
            elif j.proc is not None:
                j.result["cancelled"] = True
                self.stop(j)
            else:
                j.result["cancelled"] = True   # the launcher will see it and not start it

    def scope_of(self, owner):
        """The id of this server's job whose scope the process `owner` runs in, or None."""
        try:
            cg = Path(f"/proc/{owner['pid']}/cgroup").read_text()
        except (OSError, TypeError, KeyError):
            return None
        m = re.search(re.escape(self.tag) + r"-(\d+)\.scope", cg)
        return int(m.group(1)) if m else None

    def measure(self):
        """What the running jobs' memory and the disk stand at now, raising the peaks: ({job id: GB}, their sum or None, disk GB, disk size GB)."""
        with self.cv:
            leases = {j.id: (j.owner["pid"], j.parent in self.jobs) for j in self.jobs.values() if j.state == "running" and j.lease and j.owner}
            pids = {j.id: (j.proc.pid, self.unit(j) if self.scopes else None) for j in self.jobs.values() if j.state == "running" and j.proc}
        used = {n: memory_used(pid, unit) for n, (pid, unit) in pids.items()}   # read outside the lock: it touches /proc and /sys
        total = None if used and all(u is None for u in used.values()) else sum(u for u in used.values() if u)     # nothing running: 0
        held = {pid: tree_memory(pid) for pid, _ in leases.values()}
        used.update({n: held[pid] for n, (pid, _) in leases.items()})
        extra = {pid: held[pid] for pid, inside in leases.values() if not inside and held[pid]}     # inside a job, its scope has counted it; one owner may hold several
        total = total if not extra else (total or 0) + sum(extra.values())
        disk, size = disk_used()
        with self.cv:
            for name, now in (("memory", total), ("disk", disk)):
                if now is not None:
                    self.peak[name] = max(now, self.peak[name] or 0)
        return used, total, disk, size

    def sample(self):
        while True:
            try:
                self.measure()
            except OSError:
                pass            # a reading missed; the next one stands in
            time.sleep(SAMPLE_S)

    def list(self):
        with self.cv:
            live = [j.view() for j in sorted(self.jobs.values(), key=lambda j: j.id)]
        used, total, disk, size = self.measure()
        for v in live:
            v["mem_used_gb"] = used.get(v["id"])
        with self.cv:
            return {"cores": self.cores, "memory_gb": self.memory, "scopes": self.scopes, "pools": self.size,
                    "busy": {k: self.busy(k)[0] for k in self.size}, "busy_cores": self.busy()[0], "busy_memory_gb": self.busy()[1],
                    "used_memory_gb": total, "peak_memory_gb": self.peak["memory"], "disk_used_gb": disk, "disk_gb": size,
                    "peak_disk_gb": self.peak["disk"], "since": self.since,
                    "jobs": live, "done": [d.view() for d in self.done[-50:]]}

    # ------------------------------------------------------------------ scheduling (hold self.cv)

    def busy(self, pool="cores"):
        run = [j for j in self.jobs.values() if j.state == "running"]
        return sum(j.cores for j in run if j.pool == pool), sum(j.mem for j in run)

    def schedule(self):
        for pool in self.size:
            self.schedule_pool(pool)

    def schedule_pool(self, pool):
        cores, mem = self.busy(pool)
        for j in sorted((j for j in self.jobs.values() if j.state == "queued" and j.pool == pool), key=lambda j: (KINDS[j.kind][1], j.id)):
            free = self.size[pool] - cores
            idle = cores == 0 and (mem == 0 or pool != "cores")
            if j.lease:
                n = min(j.most, int(free + 1e-9))
                if n < j.least and not idle:
                    return
                j.cores = float(max(n, min(j.least, int(self.size[pool])) if idle else n))
            elif not idle and (j.cores > free + 1e-9 or (pool == "cores" and j.mem > self.memory - mem + 1e-9)):
                return     # the head waits for room; nothing overtakes it
            j.state, j.started = "running", time.time()
            cores, mem = cores + j.cores, mem + j.mem
            if j.lease:
                j.changed.set()
            else:
                self.launches.put(j)

    def finish(self, j, state):
        j.state, j.ended = state, time.time()
        self.jobs.pop(j.id, None)
        self.done = (self.done + [j])[-KEEP_DONE:]
        j.changed.set()
        self.schedule()

    # ------------------------------------------------------------------ processes

    def unit(self, j):
        return f"{self.tag}-{j.id}"

    def launcher(self):
        """Starts every job from this one thread, which lives as long as the server: the jobs' death signal is tied to it."""
        while True:
            j = self.launches.get()
            try:
                self.launch(j)
            except Exception as e:  # noqa: BLE001 - a job that cannot start fails alone
                with self.cv:
                    j.result.update(returncode=127, stdout="", stderr=f"scheduler could not start the job: {e}")
                    self.finish(j, "done")

    def launch(self, j):
        if j.result.get("cancelled"):
            with self.cv:
                self.finish(j, "cancelled")
            return
        out = open(j.stdout, "w") if j.stdout else open(self.out / f"{j.id}.out", "w+")
        err = subprocess.STDOUT if j.merge else open(self.out / f"{j.id}.err", "w+")
        argv, env = [sys.executable, "-I", str(WRAP), *j.argv], dict(j.env or os.environ)   # -I: the step trace (PYTHONPATH) must not record the wrapper
        if self.scopes:
            mem_max = int(client.memory_gb() * 0.6 * 2 ** 30)
            argv = ["systemd-run", "--user", "--scope", "--quiet", "--collect", f"--unit={self.unit(j)}",
                    "-p", f"CPUWeight={KINDS[j.kind][2]}", "-p", f"MemoryMax={mem_max}", *argv]
            env["DRONESHIP_JOB_SCOPE"] = self.unit(j)
        j.outs = (out.name, None if err is subprocess.STDOUT else err.name)
        j.proc = subprocess.Popen(argv, cwd=j.cwd, env=env, stdin=subprocess.DEVNULL, stdout=out, stderr=err,
                                  preexec_fn=die_with_launcher, start_new_session=True)
        threading.Thread(target=self.reap_one, args=(j, out, err), daemon=True, name=f"job-{j.id}").start()

    def reap_one(self, j, out, err):
        timed_out = False
        try:
            rc = j.proc.wait(timeout=j.timeout)
        except subprocess.TimeoutExpired:
            timed_out = True
            self.stop(j)
            rc = j.proc.wait()
        res = {"returncode": rc, "timed_out": timed_out}
        for f, key in ((out, "stdout"), (err, "stderr")):
            if f is subprocess.STDOUT:
                continue
            if (j.stdout and key == "stdout") or j.stream:
                f.close()
                continue
            f.seek(0)
            res[key] = f.read()
            f.close()
            Path(f.name).unlink(missing_ok=True)
        with self.cv:
            j.result.update(res)
            self.finish(j, "cancelled" if j.result.get("cancelled") else "done")

    def read(self, n, offset, err_offset, for_s):
        """New output of a streamed job since the offsets (bytes), waiting up to for_s for some; the files go once it is done and read."""
        j = self.jobs.get(n) or next((d for d in self.done if d.id == n), None)
        if j is None:
            raise KeyError(f"no job {n}")
        end = time.monotonic() + for_s
        while True:
            outs = getattr(j, "outs", (None, None))
            got = []
            for name, at in zip(outs, (offset, err_offset)):
                try:
                    with open(name, "rb") as f:
                        f.seek(at)
                        got.append(f.read(1 << 16))
                except (OSError, TypeError):
                    got.append(b"")
            finished = j.state in ("done", "cancelled")
            if any(got) or finished or time.monotonic() >= end:
                break
            time.sleep(0.2)
        res = {"id": n, "state": j.state, "out": got[0].decode(errors="replace"), "err": got[1].decode(errors="replace"),
               "offset": offset + len(got[0]), "err_offset": err_offset + len(got[1])}
        if finished:
            res.update({k: v for k, v in j.result.items() if k not in ("stdout", "stderr")})
            if not any(got):
                for name in outs:
                    if name and name.startswith(str(self.out)):
                        Path(name).unlink(missing_ok=True)
        return res

    def stop(self, j):
        """SIGTERM to the wrapper, which kills the scope; then the process group, in case the wrapper is gone."""
        with_suppress(os.kill, j.proc.pid, signal.SIGTERM)
        threading.Timer(3, with_suppress, (os.killpg, j.proc.pid, signal.SIGKILL)).start()

    def watch(self):
        """Cancels the jobs, and frees the leases, of owners that have died."""
        while True:
            time.sleep(0.5)
            with self.cv:
                gone = [j for j in self.jobs.values() if j.owner and not alive(j.owner)]
            for j in gone:
                self.cancel(j.id)

    def reap(self):
        """Kills the scopes an earlier server on this port left behind (a backstop: their wrappers kill them when it dies)."""
        if not self.scopes:
            return
        r = subprocess.run(["systemctl", "--user", "list-units", "--plain", "--no-legend", f"{self.tag}-*.scope"], capture_output=True, text=True)
        for line in r.stdout.splitlines():
            if line.split():
                subprocess.run(["systemctl", "--user", "kill", "--signal=SIGKILL", line.split()[0]], capture_output=True)


def what(j):
    """A job's command, short: the interpreter left out, paths inside its folder relative, `tool` named."""
    if j.lease:
        n = int(j.cores) or j.most
        return f"{shorten([Path(a).name if a.startswith('/') else a for a in j.by[1:]], None) or 'a script'} · {n} core{'s' * (n != 1)} leased"
    return shorten(j.argv, j.cwd)


def shorten(argv, cwd):
    out = []
    for a in argv or []:
        if a == sys.executable or re.fullmatch(r".*/python3?(\.\d+)?", a) or a in ("python3", "-I"):
            continue
        if cwd and a.startswith(cwd + "/"):
            a = a[len(cwd) + 1:]
        a = re.sub(r"^.*/report/tool$", "tool", a)
        out.append(a if " " not in a else repr(a))
    text = " ".join(out)
    return text if len(text) <= 160 else text[:157] + "..."


def with_suppress(f, *args):
    try:
        f(*args)
    except OSError:
        pass
