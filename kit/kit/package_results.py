# -*- coding: utf-8 -*-
"""Usage: python -I kit/package_results.py <data_dir> <work_dir> <smoke_dir> <out_dir>
Copies the result files (never the datasets or the prepared caches) into one folder, writes SHA256SUMS (raw bytes, LF line
endings, '<hex>  <relative path>'), and builds ONE archive results_H31_O1_<UTCdate>.tar.gz. Prints the archive sha256."""
import datetime
import hashlib
import os
import shutil
import sys
import tarfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C

TOP = ["env.json", "prepared_manifest.json", "selections.json", "pilot_report.json", "analysis_O1.json",
       "analysis_summary.txt", "self_check_report.json"]


def raw_sha(p):
    return C.sha256_file(p, False)


def main(data_dir, work, smoke_dir, out_dir):
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    name = f"results_H31_O1_{stamp}"
    k = 1
    while os.path.exists(os.path.join(out_dir, name)) or os.path.exists(os.path.join(out_dir, name + ".tar.gz")):
        k += 1
        name = f"results_H31_O1_{stamp}_{k}"
    root = os.path.join(out_dir, name)
    os.makedirs(root)
    missing = []
    for f in TOP:
        src = os.path.join(work, f)
        (shutil.copy2(src, os.path.join(root, f)) if os.path.exists(src) else missing.append(f))
    for src, dst in ((os.path.join(data_dir, "fetch_report.json"), "fetch_report.json"),
                     (os.path.join(smoke_dir, "smoke_report.json"), "smoke_report.json")):
        (shutil.copy2(src, os.path.join(root, dst)) if os.path.exists(src) else missing.append(dst))
    for sub in ("tuning", "cells", "logs"):
        s = os.path.join(work, sub)
        if os.path.isdir(s):
            shutil.copytree(s, os.path.join(root, sub), ignore=shutil.ignore_patterns("*.tmp"))
        else:
            missing.append(sub + "/")
    shutil.copy2(os.path.join(C.KIT, "KIT_SHA256SUMS.txt"), os.path.join(root, "KIT_SHA256SUMS.txt"))
    shutil.copy2(os.path.join(C.KIT, "PREREG_O1.txt"), os.path.join(root, "PREREG_O1.txt"))
    files = []
    for dp, _, fn in os.walk(root):
        for f in fn:
            files.append(os.path.relpath(os.path.join(dp, f), root).replace(os.sep, "/"))
    files.sort()
    with open(os.path.join(root, "SHA256SUMS"), "w", encoding="utf-8", newline="\n") as fh:
        for rel in files:
            fh.write(f"{raw_sha(os.path.join(root, rel))}  {rel}\n")
    arc = os.path.join(out_dir, name + ".tar.gz")
    with tarfile.open(arc, "w:gz") as tar:
        tar.add(root, arcname=name)
    h = hashlib.sha256(open(arc, "rb").read()).hexdigest()
    with open(arc + ".sha256", "w", encoding="utf-8", newline="\n") as fh:
        fh.write(f"{h}  {os.path.basename(arc)}\n")
    print(f"archive: {arc}\nsha256: {h}\nfiles: {len(files)}\nmissing: {missing}")
    return 0 if not missing else 2


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:5]))
