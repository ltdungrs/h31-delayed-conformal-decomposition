# -*- coding: utf-8 -*-
"""Usage: python -I kit/metrics.py <work_dir>
Reads every cells/<cell>.csv and computes, per (dataset, delay, method): pooled coverage, |coverage - 0.90|, mean width,
mean interval score, normalised interval score (vs split_cp, ratio of sums per node, mean over nodes), rolling (168 h block)
coverage error. Then the pre-registered contrasts of PREREG_O1.txt with a calendar-block bootstrap and Holm adjustment.
Writes <work_dir>/analysis_O1.json and analysis_summary.txt. Deterministic (seed child [0]).
Refuses to run unless <work_dir>/self_check_report.json exists with all_pass = true (PREREG_O1 v1.1 section 6), and prints
no metric or contrast value to the console or logs - only the file names, counts and sha256."""
import csv
import os
import sys
from collections import defaultdict

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C

CONTRASTS = [
    ("L1_bc_at_fixed", "aci_fixed", "bc_aci_fixed"),
    ("L2_grhat_vs_fixed", "aci_fixed", "aci_grhat"),
    ("L2_grhat_vs_gdelay", "aci_gdelay", "aci_grhat"),
    ("L3_faci_vs_fixed", "aci_fixed", "faci"),
    ("INT_grhat_on_bc", "bc_aci_fixed", "bc_aci_grhat"),
    ("DELTA_vs_bc_faci", "bc_faci", "bc_aci_grhat"),
    ("DELTA_vs_acmcp", "acmcp_approx", "bc_aci_grhat"),
    ("DELTA_vs_kt", "kt", "bc_aci_grhat"),
    ("DELTA_vs_upocp", "upocp", "bc_aci_grhat"),
]
B = 10000


def load(work):
    data = defaultdict(lambda: defaultdict(dict))
    for f in sorted(os.listdir(os.path.join(work, "cells"))):
        if not f.endswith(".csv"):
            continue
        with open(os.path.join(work, "cells", f), encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                ds, node, dd = r["cell"].split("__")
                data[ds][(node, int(dd[1:]))].setdefault(r["method"], {})[int(r["block"])] = (
                    int(r["n_hours"]), int(r["n_cov"]), float(r["sum_width"]), float(r["sum_is"]))
    return data


def holm(p):
    order = np.argsort(p)
    m = len(p)
    adj = np.empty(m)
    run = 0.0
    for rank, i in enumerate(order):
        run = max(run, min(1.0, (m - rank) * p[i]))
        adj[i] = run
    return adj


def main(work):
    sc = os.path.join(work, "self_check_report.json")
    if not (os.path.exists(sc) and C.load_json(sc).get("all_pass")):
        raise SystemExit("ABORT: run kit/self_check.py first; metrics.py runs only after SELF-CHECK ALL PASS")
    cfg = C.study()
    alpha_t = cfg["nominal"]["target_coverage"]
    tol = cfg["nominal"]["coverage_tolerance_abs"]
    rng = np.random.default_rng(np.random.SeedSequence(cfg["seeds"]["master_seed"]).spawn(3)[0])
    data = load(work)
    res = {"per_method": {}, "contrasts": [], "coverage_valid": {}}
    for ds in sorted(data):
        cells = sorted(data[ds])
        methods = sorted({m for c in cells for m in data[ds][c]})
        blocks = sorted({b for c in cells for m in data[ds][c] for b in data[ds][c][m]})
        bi = {b: k for k, b in enumerate(blocks)}
        arr = {m: np.zeros((len(cells), len(blocks), 4)) for m in methods}
        for ci, c in enumerate(cells):
            for m in methods:
                for b, v in data[ds][c].get(m, {}).items():
                    arr[m][ci, bi[b]] = v
        delays = sorted({c[1] for c in cells})
        res["per_method"][ds] = {}
        res["coverage_valid"][ds] = {}
        for m in methods:
            a = arr[m]
            row = {}
            for d in delays:
                ix = [k for k, c in enumerate(cells) if c[1] == d]
                s = a[ix].sum(axis=(0, 1))
                nb = a[ix][:, :, 0]
                cb = a[ix][:, :, 1]
                keep = nb >= 84
                roll = float(np.mean(np.abs(cb[keep] / nb[keep] - alpha_t))) if keep.any() else None
                norm = float(np.mean(a[ix][:, :, 3].sum(1) / arr["split_cp"][ix][:, :, 3].sum(1)))
                row[str(d)] = {"coverage": s[1] / s[0], "abs_cov_err": abs(s[1] / s[0] - alpha_t),
                               "mean_width": s[2] / s[0], "mean_is": s[3] / s[0], "norm_is": norm,
                               "rolling_block_cov_err": roll, "n_hours": int(s[0])}
            res["per_method"][ds][m] = row
            res["coverage_valid"][ds][m] = all(abs(row[str(d)]["coverage"] - alpha_t) <= tol for d in delays)
        counts = rng.multinomial(len(blocks), np.full(len(blocks), 1.0 / len(blocks)), size=B).astype(float)
        sp = arr["split_cp"][:, :, 3]
        for name, x, y in CONTRASTS:
            if x not in arr or y not in arr:
                continue
            ax, ay = arr[x][:, :, 3], arr[y][:, :, 3]
            d_obs = float(np.mean(ax.sum(1) / sp.sum(1) - ay.sum(1) / sp.sum(1)))
            sx, sy, ss = counts @ ax.T, counts @ ay.T, counts @ sp.T
            with np.errstate(invalid="ignore", divide="ignore"):
                dstar = np.nanmean((sx - sy) / ss, axis=1)
            node_win = float(np.mean(ax.sum(1) > ay.sum(1)))
            p = (1 + np.sum(np.abs(dstar - d_obs) >= abs(d_obs))) / (1 + B)
            lo, hi = np.nanpercentile(dstar - d_obs, [97.5, 2.5])
            res["contrasts"].append({"dataset": ds, "name": name, "baseline": x, "challenger": y, "D": d_obs,
                                     "ci95": [d_obs - lo, d_obs - hi], "p_two_sided": float(p), "cell_win_frac": node_win})
    p = np.array([c["p_two_sided"] for c in res["contrasts"]])
    for c, h in zip(res["contrasts"], holm(p) if len(p) else []):
        c["p_holm"] = float(h)
    C.dump_json(res, os.path.join(work, "analysis_O1.json"))
    with open(os.path.join(work, "analysis_summary.txt"), "w", encoding="utf-8", newline="\n") as f:
        for c in res["contrasts"]:
            f.write(f"{c['dataset']:12s} {c['name']:22s} D={c['D']:+.4f} CI95=[{c['ci95'][0]:+.4f},{c['ci95'][1]:+.4f}] "
                    f"p={c['p_two_sided']:.4f} p_holm={c['p_holm']:.4f} win={c['cell_win_frac']:.2f}\n")
        for ds, mm in res["coverage_valid"].items():
            f.write(f"coverage_valid {ds}: " + ", ".join(f"{m}={v}" for m, v in sorted(mm.items())) + "\n")
    for f in ("analysis_O1.json", "analysis_summary.txt"):
        print(f"written {f} sha256 {C.sha256_file(os.path.join(work, f), True)}")
    print(f"{len(res['contrasts'])} contrasts computed (values not printed; do not open before packaging)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
