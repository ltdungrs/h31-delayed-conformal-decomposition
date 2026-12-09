# -*- coding: utf-8 -*-
"""Assemble a LOCAL release staging folder (nothing is published): frozen pre-registration, run kit (git-tracked files
only), the unblinded run archive, the post-unblinding evidence, and the paper scripts with their outputs. Writes
README.md, LICENSE (MIT, authors from RESEARCH_AUTHORS.md), .gitattributes ('* -text') and SHA256SUMS (LF line endings,
hashes of the bytes on disk), then scans the staged text files for personal data patterns.
Usage: python -I scripts/s06_release_staging.py <h31_dir> <RESEARCH_AUTHORS.md> <out_dir>"""
import hashlib
import os
import re
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from s04_build import authors  # noqa: E402

NAME = "h31-delayed-conformal-decomposition"
PAPER_PARTS = ["scripts", "tables", "figures", "out", "refs", "manuscript"]
RESULTS = os.path.join("_selfrun_y545", "verify_unblind_20261208", "results_H31_O1_20261207T091932Z")
PII = [r"[\w.+-]+@[\w-]+\.[\w.]+", r"[A-Za-z]:\\Users\\", r"/Users/", r"\bltdun\b", r"C:/Users/"]


def copytree(src, dst, skip=("__pycache__",)):
    for root, dirs, files in os.walk(src):
        dirs[:] = [d for d in dirs if d not in skip]
        for f in files:
            if f.endswith(".pyc"):
                continue
            rel = os.path.relpath(os.path.join(root, f), src)
            os.makedirs(os.path.dirname(os.path.join(dst, rel)), exist_ok=True)
            shutil.copy2(os.path.join(root, f), os.path.join(dst, rel))


def main(h, auth_md, out):
    dst = os.path.join(out, NAME)
    if os.path.exists(dst):
        shutil.rmtree(dst)
    os.makedirs(dst)
    tracked = subprocess.run(["git", "ls-files", "mentor_kit"], cwd=h, capture_output=True, text=True).stdout.split()
    for f in tracked:
        rel = f.split("/", 1)[1]
        os.makedirs(os.path.dirname(os.path.join(dst, "kit", rel)) or ".", exist_ok=True)
        shutil.copy2(os.path.join(h, f), os.path.join(dst, "kit", rel))
    print(f"kit: {len(tracked)} git-tracked files of mentor_kit/")
    copytree(os.path.join(h, RESULTS), os.path.join(dst, "results", "run_archive"))
    copytree(os.path.join(h, "evidence", "unblind_2026-12-08"), os.path.join(dst, "results", "unblind_checks"))
    for part in PAPER_PARTS:
        copytree(os.path.join(h, "paper", part), os.path.join(dst, "paper", part))
    auth, _ = authors(auth_md)
    open(os.path.join(dst, ".gitattributes"), "w", newline="\n").write("* -text\n")
    lic = ("MIT License\n\nCopyright (c) 2026 " + ", ".join(n for n, _ in auth) + "\n\n"
           "Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated "
           "documentation files (the \"Software\"), to deal in the Software without restriction, including without "
           "limitation the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the "
           "Software, and to permit persons to whom the Software is furnished to do so, subject to the following "
           "conditions:\n\nThe above copyright notice and this permission notice shall be included in all copies or "
           "substantial portions of the Software.\n\nTHE SOFTWARE IS PROVIDED \"AS IS\", WITHOUT WARRANTY OF ANY KIND, "
           "EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR "
           "PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, "
           "DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN "
           "CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.\n")
    open(os.path.join(dst, "LICENSE"), "w", encoding="utf-8", newline="\n").write(lic)
    readme = f"""# {NAME}

Release package for the paper "What controls online conformal interval quality under delayed reference labels?
A pre-registered decomposition on low-cost air-sensor and air-quality forecasting data".
STATUS: public release accompanying the manuscript; the tag cited in its Data accessibility statement is the version the paper refers to.

Layout
- kit/ ............ frozen run kit: PREREG_O1.txt (+ .sha256), config/study_O1.json, config/data_manifest.json,
                    vendor/ (loaders, point models, node lock), kit/ (fetch, prepare, smoke, pilot, select, matrix,
                    self_check, metrics, package, verify_archive), pinned requirements.txt, run_steps.ps1/.sh.
- results/run_archive/ .... the unblinded run (cells/*.csv per-block records, selections.json, self_check_report.json,
                    analysis_O1.json, analysis_summary.txt, env.json, logs/, archive SHA256SUMS).
- results/unblind_checks/ . archive verification, byte-identical metrics re-run, PREREG s4 readings script + stdout.
- paper/ .......... scripts s00-s06 + run_all.py, generated tables/figures, stdout of every step (out/),
                    trace_numbers.tsv (every number of the paper -> stdout line), reference metadata (refs/raw = API
                    responses), manuscript source.

Data: the three public datasets are NOT redistributed. kit/kit/fetch_data.py downloads them from the URLs in
kit/config/data_manifest.json and checks the SHA-256 (and Zenodo md5) of every file.

Reproduce the paper numbers from the stored results (no dataset download needed):
    python -I paper/scripts/s02_exploratory_and_recompute.py <paper_dir> results/run_archive/analysis_O1.json results/run_archive kit
(see paper/scripts/run_all.py for the full order and arguments). Reproduce the run itself: kit/README.txt.

Licence: code MIT (LICENSE). Datasets keep their upstream licences.
Integrity: SHA256SUMS lists every file of this folder except itself; check with `sha256sum -c SHA256SUMS`.
"""
    open(os.path.join(dst, "README.md"), "w", encoding="utf-8", newline="\n").write(readme)
    files = []
    for root, _, fs in os.walk(dst):
        for f in fs:
            rel = os.path.relpath(os.path.join(root, f), dst).replace(os.sep, "/")
            if rel != "SHA256SUMS":
                files.append(rel)
    files.sort()
    hits = []
    for rel in files:
        if rel.endswith((".png", ".pdf")):
            continue
        t = open(os.path.join(dst, rel), encoding="utf-8", errors="replace").read()
        for p in PII:
            for m in re.findall(p, t):
                if rel in ("LICENSE",) or rel.startswith("paper/manuscript/") or rel.startswith("paper/refs/raw/"):
                    continue
                hits.append((rel, m))
    with open(os.path.join(dst, "SHA256SUMS"), "w", encoding="utf-8", newline="\n") as fh:
        for rel in files:
            fh.write(hashlib.sha256(open(os.path.join(dst, rel), "rb").read()).hexdigest() + "  " + rel + "\n")
    print(f"staged files: {len(files)} (+ SHA256SUMS); bytes: {sum(os.path.getsize(os.path.join(dst, r)) for r in files)}")
    print(f"SHA256SUMS sha256: {hashlib.sha256(open(os.path.join(dst, 'SHA256SUMS'), 'rb').read()).hexdigest()}")
    print(f"personal-data scan hits (outside LICENSE/manuscript/refs raw): {len(hits)}")
    for h_ in hits[:20]:
        print("  HIT", h_)


if __name__ == "__main__":
    main(*sys.argv[1:4])
