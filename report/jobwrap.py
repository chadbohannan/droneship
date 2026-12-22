"""The first process of every scheduled job (scheduler.py): runs the job's command and takes its whole process tree down with it.

The server starts this with PR_SET_PDEATHSIG = SIGTERM, so it hears when the server dies, even by SIGKILL. A job's own children are
not told (sitl.sh backgrounds the physics model and ArduCopter), so on SIGTERM this kills everything in its cgroup scope at once
through cgroup.kill, itself included; without a scope (DRONESHIP_JOB_SCOPE unset) it kills its process group instead.
Its exit status is the command's, or 128 + the signal that killed it.

  python3 jobwrap.py COMMAND [ARG ...]
"""
import os
import signal
import subprocess
import sys
from pathlib import Path


def kill_all(*_):
    if os.environ.get("DRONESHIP_JOB_SCOPE"):
        try:
            cg = Path("/proc/self/cgroup").read_text().strip().split(":", 2)[2]
            (Path("/sys/fs/cgroup" + cg) / "cgroup.kill").write_text("1")
        except OSError:
            pass
    os.killpg(os.getpgrp(), signal.SIGKILL)


def main(argv):
    signal.signal(signal.SIGTERM, kill_all)
    signal.signal(signal.SIGINT, kill_all)
    try:
        child = subprocess.Popen(argv)
    except OSError as e:
        print(f"jobwrap: cannot run {argv[0]}: {e}", file=sys.stderr)
        return 127
    rc = child.wait()
    return rc if rc >= 0 else 128 - rc


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
