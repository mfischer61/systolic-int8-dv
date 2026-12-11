"""Summarize Verilator line coverage for rtl/ and enforce a minimum.

    python scripts/line_coverage.py tb/coverage.dat --min 90

Writes an annotated copy of the RTL to coverage_annotated/ (lines that
never ran are marked with %000000).
"""

import argparse
import re
import subprocess
import sys
from collections import defaultdict

ap = argparse.ArgumentParser()
ap.add_argument("dat")
ap.add_argument("--min", type=float, default=90.0)
ap.add_argument("--filter", default="/rtl/")
args = ap.parse_args()

subprocess.run(["verilator_coverage", "--annotate", "coverage_annotated", args.dat],
               check=True, capture_output=True)

# coverage.dat lines: C '<key-value pairs>' <count>; keys separated by \x01/\x02
hits = defaultdict(lambda: [0, 0])  # file -> [covered, total]
pat = re.compile(r"^C '(.*)' (\d+)$")
with open(args.dat, encoding="latin-1") as f:
    for line in f:
        m = pat.match(line.strip())
        if not m:
            continue
        fields = dict(kv.split("\x02", 1) for kv in m.group(1).split("\x01")[1:]
                      if "\x02" in kv)
        fname = fields.get("f", "")
        if args.filter not in fname or "line" not in fields.get("page", ""):
            continue
        hits[fname][1] += 1
        if int(m.group(2)) > 0:
            hits[fname][0] += 1

if not hits:
    print("no line coverage points found")
    sys.exit(1)

cov_t = tot_t = 0
print(f"{'file':40} {'covered':>8} {'total':>6} {'pct':>7}")
for fname, (c, t) in sorted(hits.items()):
    print(f"{fname.split('/')[-1]:40} {c:8d} {t:6d} {100*c/t:6.1f}%")
    cov_t += c
    tot_t += t
pct = 100 * cov_t / tot_t
print(f"{'TOTAL':40} {cov_t:8d} {tot_t:6d} {pct:6.1f}%")
if pct < args.min:
    print(f"line coverage {pct:.1f}% below {args.min}%")
    sys.exit(1)
