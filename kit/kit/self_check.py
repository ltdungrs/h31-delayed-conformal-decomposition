# -*- coding: utf-8 -*-
"""Usage: python -I kit/self_check.py <data_dir> <work_dir>
Post-run integrity checks S1-S9, run BEFORE kit/metrics.py (no test metric is computed or shown here).
Writes <work_dir>/self_check_report.json; exit 0 iff all PASS."""
import csv
import os
import sys
from collections import defaultdict

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C
import cells as K
import run_matrix as R


def main(data_dir, work):
    cfg = C.study()
    rep = []

    def chk(cid, ok, detail):
        rep.append({"check": cid, "PASS": bool(ok), "detail": detail})
        print(f"{'PASS' if ok else 'FAIL'}  {cid}: {detail}", flush=True)

    bad = C.kit_manifest_check()
    chk("S1 kit files unchanged (KIT_SHA256SUMS.txt)", not bad, bad[:10])
    ok, got, _ = C.prereg_ok()
    chk("S2 PREREG_O1.txt hash", ok, got)
    fr = C.load_json(os.path.join(data_dir, "fetch_report.json"))
    chk("S3 data files verified", fr["all_pass"], [r["path"] for r in fr["files"] if not r["PASS"]])
    man = C.load_json(os.path.join(work, "prepared_manifest.json"))
    chk("S4 node lock matched for every dataset", all(man[d]["lock_match"] for d in cfg["datasets"]),
        {d: man[d]["n_nodes"] for d in cfg["datasets"]})
    todo = K.all_cells(cfg, work)
    missing = [C.cell_id(*c) for c in todo if not R.cell_done(work, C.cell_id(*c))]
    chk("S5 every cell done, CSV hash == marker", not missing, f"{len(todo) - len(missing)}/{len(todo)} done; missing {missing[:5]}")
    lockn = {ds: C.locked_nodes(ds) for ds in cfg["datasets"]}
    wrong_hours, wrong_methods, nonfin, viol = [], [], 0, 0
    for ds, node, d in todo:
        cid = C.cell_id(ds, node, d)
        if cid in missing:
            continue
        meta = C.load_json(os.path.join(work, "cells", cid + ".done.json"))
        nonfin += meta["nonfinite_rows"]
        viol += meta["violations"]
        hours = defaultdict(int)
        with open(os.path.join(work, "cells", cid + ".csv"), encoding="utf-8") as f:
            for r in csv.DictReader(f):
                hours[r["method"]] += int(r["n_hours"])
        if sorted(hours) != sorted(K.METHODS_FULL):
            wrong_methods.append(cid)
        want = lockn[ds][node]["scoreable_test_hours"][str(d)]
        if any(v != want for v in hours.values()):
            wrong_hours.append((cid, want, dict(hours)))
    chk("S6 12 methods per cell", not wrong_methods, wrong_methods[:5])
    chk("S7 scored hours == locked scoreable test hours, every (cell, method)", not wrong_hours, wrong_hours[:3])
    chk("S8 non-finite rows 0 and information-timing violations 0", nonfin == 0 and viol == 0, {"nonfinite": nonfin, "violations": viol})
    rng = np.random.default_rng(np.random.SeedSequence(cfg["seeds"]["master_seed"]).spawn(3)[1])
    sel = C.load_json(os.path.join(work, "selections.json"))
    sample = [todo[i] for i in rng.choice(len(todo), size=min(3, len(todo)), replace=False)]
    det = []
    for ds, node, d in sample:
        text, _ = R.compute_cell(work, ds, node, d, sel, cfg)
        cid = C.cell_id(ds, node, d)
        old = open(os.path.join(work, "cells", cid + ".csv"), encoding="utf-8").read()
        det.append((cid, text == old))
    chk("S9 determinism: 3 sampled cells recomputed byte-identical", all(x for _, x in det), det)
    all_ok = all(r["PASS"] for r in rep)
    C.dump_json({"checks": rep, "all_pass": all_ok}, os.path.join(work, "self_check_report.json"))
    print("SELF-CHECK ALL PASS" if all_ok else "SELF-CHECK FAILED")
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2]))
