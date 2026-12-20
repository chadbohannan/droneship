"""Whether each printed part of the craft can be printed as params.py lays it on the bed (PRINTS).

  prints.py OUT [--figures DIR]   OUT: each part's measures (report/printable.py) and the worst of them;
                                     DIR: print_PART.png, the part in its print pose with its overhang shaded

Run after the parts' own scripts, which write the SolidCraft scripts it reads.
"""
import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.append(str(HERE.parents[1] / "report"))
import evidence  # noqa: E402
import params as P  # noqa: E402
import printable  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("out")
    ap.add_argument("--figures")
    a = ap.parse_args()
    parts, scripts = {}, set()
    for name, (script, body, down, count) in P.PRINTS.items():
        tri = printable.mesh(json.loads((HERE / script).read_text()), body)
        parts[name] = {"script": script, "body": body, "down": list(down), "count": count, **printable.measure(tri, down)}
        scripts.add(HERE / script)
        if a.figures:
            Path(a.figures).mkdir(parents=True, exist_ok=True)
            printable.figure(f"{a.figures}/print_{name.replace(' ', '_')}.png", tri, down, f"{name}, print pose, seen from below")
        print(f"{name:12s}", {k: v for k, v in parts[name].items() if k not in ("script", "body", "down", "bed_mm")})
    worst = lambda k, f=max: f(p[k] for p in parts.values())  # noqa: E731
    evidence.write(a.out, "CAD/bicopter/prints.py", sorted(scripts), parts=parts, bed_mm=list(printable.BED),
                   all_fit=all(p["fits"] for p in parts.values()), pieces_max=worst("pieces"), wall_min_mm=worst("wall_min_mm", min),
                   thin_mm2_max=worst("thin_mm2"), overhang_patch_max_mm2=worst("overhang_patch_mm2"),
                   overhang_mm2_total=round(sum(p["overhang_mm2"] * p["count"] for p in parts.values()), 1),
                   bed_use_max=round(max(max(p["footprint_mm"][0] / printable.BED[0], p["height_mm"] / printable.BED[2]) for p in parts.values()), 3))


if __name__ == "__main__":
    main()
