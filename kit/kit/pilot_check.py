# -*- coding: utf-8 -*-
"""Usage: python -I kit/pilot_check.py <data_dir> <work_dir> <smoke_dir> [--workers N]
Outcome-blind pilot (PREREG_O1.txt section P). Uses tuning hours only; no test hour is read. Gates P1-P5; writes
<work_dir>/pilot_report.json; exit 0 iff all PASS."""
import os
import sys
import tempfile

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C
import cells as K
import select_params as S

MAX_WALL_H = 48.0


def main(data_dir, work, smoke_dir, workers):
    cfg = C.study()
    gates = []

    def gate(gid, ok, detail):
        gates.append({"gate": gid, "PASS": bool(ok), "detail": detail})
        print(f"{'PASS' if ok else 'FAIL'}  {gid}: {detail}", flush=True)

    sm = os.path.join(smoke_dir, "smoke_report.json")
    gate("P1 smoke test", os.path.exists(sm) and C.load_json(sm)["all_pass"], sm)
    fr = os.path.join(data_dir, "fetch_report.json")
    gate("P2 data sha256 + md5", os.path.exists(fr) and C.load_json(fr)["all_pass"], fr)
    pm = os.path.join(work, "prepared_manifest.json")
    man = C.load_json(pm) if os.path.exists(pm) else {}
    gate("P3 node lock match", all(man.get(ds, {}).get("lock_match") for ds in cfg["datasets"]),
         {ds: man.get(ds, {}).get("n_nodes") for ds in cfg["datasets"]})
    ok, got, want = C.prereg_ok()
    gate("P0 prereg hash", ok, got)
    pilot = []
    for ds, ds_delays in (("beijing", (1, 48)), ("senseurcity", (1, 168)), ("quant", (168,))):
        if ds in man:
            node = sorted(man[ds]["nodes"])[0]
            pilot += [(work, ds, node, d) for d in ds_delays]
    os.makedirs(os.path.join(work, "tuning"), exist_ok=True)
    res = []
    for a in pilot:
        p, _ = S.tune_one(a)
        res.append(C.load_json(p))
    finite = all(np.isfinite(v["sum_is"]) and np.isfinite(v["sum_w"]) for r in res for v in r["seg"].values())
    gate("P4a pilot cells finite, timing violations 0",
         finite and all(r["violations"] == 0 for r in res) and len(res) == len(pilot), f"{len(res)} cells")
    with tempfile.TemporaryDirectory() as td:
        os.makedirs(os.path.join(td, "tuning"))
        os.makedirs(os.path.join(td, "prepared"))
        ds, node, d = pilot[0][1], pilot[0][2], pilot[0][3]
        os.makedirs(os.path.join(td, "prepared", ds))
        src = os.path.join(work, "prepared", ds, node + ".npz")
        with open(src, "rb") as f, open(os.path.join(td, "prepared", ds, node + ".npz"), "wb") as g:
            g.write(f.read())
        p2, _ = S.tune_one((td, ds, node, d))
        same = C.load_json(p2)["seg"] == res[0]["seg"]
    gate("P4b determinism (pilot cell recomputed)", same, C.cell_id(ds, node, d))
    us = float(np.median([r["us_per_step_per_method"] for r in res]))
    n_tune = n_full = 0
    for ds, n, d in K.all_cells(cfg, work):
        nd = K.load_node(work, ds, n)
        steps = K.n_steps(nd, d)
        tune_frac = float(np.mean(nd["t"][~np.isnan(nd[f"yhat_{d}"]) & (nd["t"] >= nd["cuts"][0])] < nd["cuts"][1]))
        n_cand = 1 + len(cfg["grids"]["fixed_grid"]) + 4 + (60 if ds == "beijing" else 0)
        n_tune += steps * tune_frac * n_cand
        n_full += steps * len(K.METHODS_FULL)
    wall_h = (n_tune + n_full) * us * 1e-6 / 3600 / max(1, workers) * 1.5
    gate("P5 projected wall time <= 48 h", wall_h <= MAX_WALL_H,
         f"median {us:.1f} us/method-step, {n_tune + n_full:.3e} method-steps, {workers} workers, x1.5 -> {wall_h:.1f} h")
    all_ok = all(g["PASS"] for g in gates)
    C.dump_json({"gates": gates, "all_pass": all_ok, "pilot_cells": [C.cell_id(a[1], a[2], a[3]) for a in pilot],
                 "projected_wall_h": wall_h}, os.path.join(work, "pilot_report.json"))
    print("PILOT PASS - send pilot_report.json and wait for the GO message" if all_ok else "PILOT FAIL - stop and report")
    return 0 if all_ok else 1


if __name__ == "__main__":
    a = sys.argv
    w = int(a[a.index("--workers") + 1]) if "--workers" in a else 1
    sys.exit(main(a[1], a[2], a[3], w))
