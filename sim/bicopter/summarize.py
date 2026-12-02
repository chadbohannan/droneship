#!/usr/bin/env python3
"""Summarize a fly.py CSV by phase: position error, altitude, attitude extremes."""
import csv
import sys
from collections import defaultdict

TARGET = {"hover": (0, 0), "north": (None, 0), "return": (0, 0)}

rows = list(csv.DictReader(open(sys.argv[1])))
dist = float(sys.argv[2]) if len(sys.argv) > 2 else 5.0
phases = defaultdict(list)
for r in rows:
    phases[r["phase"]].append(r)
print(f"{'phase':<8} {'n':>5} {'t_s':>11} {'north':>13} {'east':>13} {'alt':>12} {'|roll|max':>9} {'|pitch|max':>10} {'thr%':>9}")
for name in ["takeoff", "hover", "north", "return", "land"]:
    ph = phases.get(name)
    if not ph:
        continue
    f = lambda k: [float(r[k]) for r in ph]
    n, e, d = f("north_m"), f("east_m"), f("down_m")
    thr = [float(r["throttle_pct"]) for r in ph if r["throttle_pct"]]
    rng = lambda v: f"{min(v):+.2f}..{max(v):+.2f}"
    print(f"{name:<8} {len(ph):>5} {float(ph[0]['t_s']):5.1f}-{float(ph[-1]['t_s']):5.1f} {rng(n):>13} {rng(e):>13} {rng([-x for x in d]):>12} "
          f"{max(abs(x) for x in f('roll_deg')):9.1f} {max(abs(x) for x in f('pitch_deg')):10.1f} {(f'{min(thr)}-{max(thr)}' if thr else ''):>9}")
    # settled stats: last 3 s of the phase
    t_end = float(ph[-1]["t_s"])
    tail = [r for r in ph if float(r["t_s"]) > t_end - 3]
    if name in TARGET and tail:
        tn = dist if name == "north" else 0.0
        en = max(((float(r["north_m"]) - tn) ** 2 + float(r["east_m"]) ** 2) ** 0.5 for r in tail)
        print(f"{'':<8} settled (last 3 s): max horizontal error {en:.2f} m")
