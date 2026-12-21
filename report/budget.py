"""Machine-wide slots for heavy subprocesses: FEM meshes and solves (memory), and flight-simulator lanes (a core each, in real time).

Faults and ranges run several design copies at once, each runs plan steps side by side, and each FEM step runs its solves side by
side: nested, these multiplied to hundreds of CalculiX processes at about 2 GB each, which ran a 58 GB machine out of memory and froze
it twice (2026-12-19). The next run, within the memory, starved the real-time SITL lanes of CPU and failed every flight
(EKF failsafe, drift of 20-30 m), so a lane takes a slot too, and CalculiX runs niced. Every heavy process now takes a slot first. A slot is an exclusive lock on a file in one folder shared by every
process of the user, so the limit holds across processes, and the kernel frees a slot when its holder dies.

Every CPU-bound process shares the slots: solves, SITL lanes, and each balloon-flight worker while it flies a case. Without them
three nested layers (range copies, steps side by side, a machine-wide pool in each balloon step) ran about 190 processes on 8
cores, and a 48 s step took 500-700 s (2026-12-20).

DRONESHIP_SOLVE_SLOTS sets the number of slots; otherwise it is one less than the physical cores (hyperthreads add little to
this work, and one core is left for the desktop, the store's server and the plans' own bookkeeping), and at most half the
machine's memory over DRONESHIP_SOLVE_GB (2.5 GB, the frame FEM's largest solve with a margin). DRONESHIP_SLOTS_DIR moves the
folder (tests).
"""
import contextlib
import fcntl
import os
import time
from pathlib import Path

GB_EACH = float(os.environ.get("DRONESHIP_SOLVE_GB") or 2.5)


def folder():
    return Path(os.environ.get("DRONESHIP_SLOTS_DIR") or f"/tmp/droneship-slots-{os.getuid()}")


def memory_gb():
    try:
        for line in Path("/proc/meminfo").read_text().splitlines():
            if line.startswith("MemTotal:"):
                return int(line.split()[1]) / 2 ** 20
    except OSError:
        pass
    return 8.0


def physical_cores():
    """Cores, not hyperthreads: the distinct (package, core) pairs in /proc/cpuinfo, or the logical count if it cannot be read."""
    try:
        seen, pkg = set(), "0"
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            key, _, value = line.partition(":")
            if key.strip() == "physical id":
                pkg = value.strip()
            elif key.strip() == "core id":
                seen.add((pkg, value.strip()))
        if seen:
            return len(seen)
    except OSError:
        pass
    return os.cpu_count() or 1


def slots():
    """How many CPU-bound processes may run at once on this machine."""
    if os.environ.get("DRONESHIP_SOLVE_SLOTS"):
        return max(1, int(os.environ["DRONESHIP_SOLVE_SLOTS"]))
    return max(1, min(physical_cores() - 1, int(memory_gb() * 0.5 / GB_EACH)))


@contextlib.contextmanager
def slot(kind="solve", poll=0.2):
    """Hold one of slots() for the block, waiting until one is free."""
    d, n = folder(), slots()
    d.mkdir(parents=True, exist_ok=True)
    held = None
    while held is None:
        for i in range(n):
            f = open(d / f"{kind}-{i}.lock", "w")
            try:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                held = f
                break
            except BlockingIOError:
                f.close()
        else:
            time.sleep(poll)
    try:
        yield
    finally:
        fcntl.flock(held, fcntl.LOCK_UN)
        held.close()
