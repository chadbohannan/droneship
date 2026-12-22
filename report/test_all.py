"""Run the report tests in parallel: python3 test_all.py [-j N] [MODULE ...] (default: test_store test_cadcheck test_sim, N: the cores).

Each test has its own temporary store, so they are independent. The test methods are dealt out to N processes, each running its share
with `python -m unittest` and starting its own store server (test_store.SERVER). The fast tests are spread evenly with the slow ones,
as the methods are dealt round-robin in file order. Exit status 0 only when every process passed.
"""
import argparse
import os
import subprocess
import sys
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent


def names(modules):
    out = []
    for suite in unittest.defaultTestLoader.loadTestsFromNames(modules):
        stack = [suite]
        while stack:
            s = stack.pop(0)
            if isinstance(s, unittest.TestSuite):
                stack[:0] = list(s)
            else:
                out.append(s.id())
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("-j", type=int, default=os.cpu_count() or 1)
    ap.add_argument("modules", nargs="*", default=["test_store", "test_cadcheck", "test_sim"])
    a = ap.parse_args()
    os.chdir(HERE)
    sys.path.insert(0, str(HERE))
    tests = names(a.modules)
    shares = [tests[i::a.j] for i in range(a.j) if tests[i::a.j]]
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
    t0 = time.monotonic()
    procs = [subprocess.Popen([sys.executable, "-m", "unittest", *s], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=env)
             for s in shares]
    failed = 0
    for p, s in zip(procs, shares):
        out = p.communicate()[0]
        if p.returncode:
            failed += 1
            print(out)
    print(f"{len(tests)} tests in {len(shares)} processes, {time.monotonic() - t0:.1f} s: " + (f"{failed} processes FAILED" if failed else "OK"))
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
