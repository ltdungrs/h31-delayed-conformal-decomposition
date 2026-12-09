# -*- coding: utf-8 -*-
"""Re-run the whole paper pipeline in order and save each step's stdout under out/.
s00 (network: reference metadata) runs only with --refs. Paths default to the H31 repository layout.
Usage: python -I scripts/run_all.py <paper_dir> [--refs]"""
import os
import subprocess
import sys

P = os.path.abspath(sys.argv[1])
H = os.path.dirname(P)
A = os.path.join(H, "evidence", "unblind_2026-12-08", "analysis_O1.json")
R = os.path.join(H, "_selfrun_y545", "verify_unblind_20261208", "results_H31_O1_20261207T091932Z")
K = os.path.join(H, "mentor_kit")
AUTH = os.path.join(os.path.dirname(H), "RESEARCH_AUTHORS.md")
STEPS = [("s01_confirmatory", [P, A, R, K]), ("s02_exploratory_and_recompute", [P, A, R, K]),
         ("s03_figures", [P, A, K]), ("s04_build", [P, AUTH]), ("s05_verify_gates", [P, AUTH])]
if "--refs" in sys.argv:
    STEPS.insert(0, ("s00_fetch_refs", [P]))
for name, args in STEPS:
    r = subprocess.run([sys.executable, "-I", os.path.join(P, "scripts", name + ".py")] + args, capture_output=True,
                       text=True, encoding="utf-8", errors="replace")
    open(os.path.join(P, "out", f"stdout_{name}.txt"), "w", encoding="utf-8", newline="\n").write(r.stdout + r.stderr)
    tail = (r.stdout + r.stderr).strip().splitlines()[-1:] or [""]
    print(f"{name}: exit {r.returncode} | {tail[0][:160]}")
    if r.returncode != 0:
        sys.exit(1)
