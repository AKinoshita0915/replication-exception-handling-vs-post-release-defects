#!/usr/bin/env python3
"""Compare regenerated twelve-release results with the numbers in the final report.

Usage: check_final.py NEW_RESULTS_DIR [COMMITTED_RESULTS_DIR]
Exit status 0 if every check passes. multi_files.csv and multi_blocks.csv must be identical to the committed ones.
"""
import filecmp
import os
import re
import sys

import pandas as pd

new = sys.argv[1]
old = sys.argv[2] if len(sys.argv) > 2 else None
checks = []


def add(name, ok, detail=""):
    checks.append((name, bool(ok), detail))


def near(name, actual, expected, tol):
    add(name, abs(actual - expected) <= tol, f"got {actual}, expected {expected} +/- {tol}")


f = pd.read_csv(f"{new}/multi_files.csv")
f = f[f.catch_blocks > 0]
b = pd.read_csv(f"{new}/multi_blocks.csv")
d = f.defective == 1
dh = f.dummy_handler > 0
add("12 releases", f.release.nunique() == 12, f.release.nunique())
add("386 observations, 145 distinct files", len(f) == 386 and (f.library + f.file).nunique() == 145)
add("31 defective observations, 26 distinct files", int(d.sum()) == 31 and (f[d].library + f[d].file).nunique() == 26)
add("954 catch blocks", len(b) == 954, len(b))
add("Dummy Handler: 14 of 31 defective, 60 of 355 other", int((dh & d).sum()) == 14 and int((dh & ~d).sum()) == 60)
add("122 of 125 Dummy Handler blocks are empty", int(b.dummy_empty.sum()) == 122 and int(b.dummy_handler.sum()) == 125)
t = open(f"{new}/multi_models.txt").read() if os.path.exists(f"{new}/multi_models.txt") else ""
m = re.search(r"all 12 releases\s+OR\s+([\d.]+)\s+95% CI\s+([\d.]+)-\s*([\d.]+)", t)
near("cluster-robust OR, all 12 releases", float(m.group(1)) if m else -1, 3.30, 0.02)
m = re.search(r"odds ratio \(Firth\): ([\d.]+), 95% bootstrap interval ([\d.]+) to ([\d.]+)", t)
near("Firth OR", float(m.group(1)) if m else -1, 3.22, 0.05)
near("bootstrap interval lower", float(m.group(2)) if m else -1, 1.36, 0.15)
near("bootstrap interval upper", float(m.group(3)) if m else -1, 7.47, 0.8)
m = re.search(r"gain of BSAP over BASE = ([+-][\d.]+)", t)
near("corrected R2 gain", float(m.group(1)) if m else -9, 0.040, 0.012)
add("decision rule: SUPPORTED", "Decision rule (interval above 1 and gain above 0): SUPPORTED" in t)
m = re.search(r"without Compress\s+OR\s+([\d.]+).*?p ([\d.]+)", t)
near("without Compress, OR", float(m.group(1)) if m else -1, 2.60, 0.05)
if old:
    for n in ["multi_files.csv", "multi_blocks.csv"]:
        add(f"{n} identical to the committed file", filecmp.cmp(f"{new}/{n}", f"{old}/{n}", shallow=False))
bad = 0
for name, ok, detail in checks:
    print(("PASS  " if ok else "FAIL  ") + name + (f"  ({detail})" if detail != "" and not ok else ""))
    bad += not ok
print(f"\n{len(checks) - bad} of {len(checks)} final-report checks passed")
sys.exit(1 if bad else 0)
