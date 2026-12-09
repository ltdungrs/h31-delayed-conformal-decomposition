# -*- coding: utf-8 -*-
"""Two parts.
(A) RECOMPUTE CHECK (not a new analysis): re-derive the 27 point estimates D and cell-win fractions of analysis_O1.json
    directly from the per-block cell records (cells/*.csv) with independent code, and report the largest difference.
(B) EXPLORATORY - NOT PRE-REGISTERED (PREREG_O1 s3/s4 do not contain these): per-method mean normIS, coverage range over
    delays, coverage-valid counts, rank among coverage-valid arms, and the step size implied by the selected delay-only
    rule at each delay. Every value key starts with 'EXPL.' and every table file name contains 'EXPLORATORY'.
Usage: python -I scripts/s02_exploratory_and_recompute.py <paper_dir> <analysis_O1.json> <results_dir> <mentor_kit_dir>"""
import csv
import glob
import json
import os
import sys
from collections import defaultdict

DS = ["beijing", "quant", "senseurcity"]
DSN = {"beijing": "Beijing", "quant": "QUANT", "senseurcity": "SensEURCity"}
ARMS = ["split_cp", "aci_fixed", "aci_gdelay", "aci_grhat", "faci", "kt", "upocp", "acmcp_approx",
        "bc_aci_fixed", "bc_aci_gdelay", "bc_aci_grhat", "bc_faci"]
V = {}


def put(key, val, src):
    V[key] = {"value": str(val), "source": src}
    print(f"VALUE {key} = {val}    [{src}]")


def tt(s):
    return r"\texttt{" + s.replace("_", r"\_\allowbreak{}") + "}"


def main(pdir, apath, rdir, kdir):
    a = json.load(open(apath, encoding="utf-8"))
    st = json.load(open(os.path.join(kdir, "config", "study_O1.json"), encoding="utf-8"))
    sel = json.load(open(os.path.join(rdir, "selections.json"), encoding="utf-8"))
    tol, tgt = st["nominal"]["coverage_tolerance_abs"], st["nominal"]["target_coverage"]

    # (A) recompute
    IS = defaultdict(lambda: defaultdict(float))
    nfiles = 0
    for fp in sorted(glob.glob(os.path.join(rdir, "cells", "*.csv"))):
        nfiles += 1
        with open(fp, encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                IS[r["cell"]][r["method"]] += float(r["sum_is"])
    put("recompute.n_cell_files", nfiles, "cells/*.csv")
    norm = {c: {m: IS[c][m] / IS[c]["split_cp"] for m in IS[c]} for c in IS}
    maxdiff, maxwin = 0.0, 0.0
    for c in a["contrasts"]:
        cells = [k for k in norm if k.startswith(c["dataset"] + "__")]
        d = sum(norm[k][c["baseline"]] - norm[k][c["challenger"]] for k in cells) / len(cells)
        w = sum(IS[k][c["baseline"]] > IS[k][c["challenger"]] for k in cells) / len(cells)
        maxdiff = max(maxdiff, abs(d - c["D"]))
        maxwin = max(maxwin, abs(w - c["cell_win_frac"]))
    put("recompute.max_abs_diff_D", f"{maxdiff:.1e}", "independent recompute vs analysis_O1.json D")
    put("recompute.max_abs_diff_win", f"{maxwin:.1e}", "independent recompute vs cell_win_frac")
    put("recompute.ok", maxdiff < 1e-9 and maxwin == 0.0, "tolerance 1e-9 on D, exact on win")

    # (B) exploratory
    rows = {}
    for d in DS:
        delays = st["datasets"][d]["delay_grid_hours"]
        pm = a["per_method"][d]
        stats = {}
        for m in ARMS:
            covs = [pm[m][str(k)]["coverage"] for k in delays]
            mn = sum(pm[m][str(k)]["norm_is"] for k in delays) / len(delays)
            roll = sum(pm[m][str(k)]["rolling_block_cov_err"] for k in delays) / len(delays)
            stats[m] = (mn, min(covs), max(covs), a["coverage_valid"][d][m], roll)
        valid = sorted([m for m in ARMS if stats[m][3]], key=lambda m: stats[m][0])
        for m in ARMS:
            put(f"EXPL.{d}.{m}.mean_normIS", f"{stats[m][0]:.4f}", "mean over delays of per_method norm_is")
            put(f"EXPL.{d}.{m}.cov_min", f"{stats[m][1]:.4f}", "min over delays of pooled coverage")
            put(f"EXPL.{d}.{m}.cov_max", f"{stats[m][2]:.4f}", "max over delays of pooled coverage")
            put(f"EXPL.{d}.{m}.roll", f"{stats[m][4]:.4f}", "mean over delays of rolling 168 h block coverage error")
        put(f"EXPL.{d}.n_valid", len(valid), "coverage_valid count")
        put(f"EXPL.{d}.best_valid", valid[0], "lowest mean normIS among coverage-valid arms")
        put(f"EXPL.{d}.best_valid_normIS", f"{stats[valid[0]][0]:.4f}", "its mean normIS")
        r = valid.index("bc_aci_grhat") + 1 if "bc_aci_grhat" in valid else None
        put(f"EXPL.{d}.delta_rank", f"{r}/{len(valid)}", "rank of bc_aci_grhat among coverage-valid arms")
        put(f"EXPL.{d}.worst_arm", max(ARMS, key=lambda m: stats[m][0]), "highest mean normIS")
        rows[d] = (stats, valid)
    valid_all = [m for m in ARMS if all(a["coverage_valid"][d][m] for d in DS)]
    put("EXPL.valid_all3", ", ".join(valid_all), "arms coverage-valid on all 3 datasets")
    put("EXPL.n_valid_all3", len(valid_all), "count")
    for m in ("kt", "upocp", "split_cp", "acmcp_approx", "bc_faci", "faci"):
        put(f"EXPL.{m}.n_valid", sum(a["coverage_valid"][d][m] for d in DS), "coverage-valid datasets")
    ga, gb = sel["g_pair"]["gdelay"]
    gmin, gmax = st["grids"]["g_min"], st["grids"]["g_max"]
    for d in sorted({k for d in DS for k in st["datasets"][d]["delay_grid_hours"]}):
        g = min(gmax, max(gmin, ga / (1 + gb * d)))
        put(f"EXPL.gdelay_gamma.d{d}", f"{g:.4g}", f"clip({ga}/(1+{gb}*d), {gmin}, {gmax})")

    T = os.path.join(pdir, "tables")
    with open(os.path.join(T, "tab_EXPLORATORY_arms.tex"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\\begin{table}[t]\n\\centering\\scriptsize\\setlength{\\tabcolsep}{3pt}\n\\caption{\\textbf{Exploratory (not pre-registered).} "
                "Mean normIS over the delay grid (lower is better; split CP $=1$ by definition) and the range of pooled "
                f"coverage over the delays. $\\checkmark$: coverage-valid ($|\\text{{coverage}}-{tgt}|\\le {tol}$ at every "
                "delay, PREREG \\S2). These rankings are descriptive and carry no test.}\n\\label{tab:arms}\n"
                "\\begin{tabular}{l" + "rrc" * 3 + "}\n\\toprule\n & " +
                " & ".join(f"\\multicolumn{{3}}{{c}}{{{DSN[d]}}}" for d in DS) + "\\\\\n" +
                "".join(f"\\cmidrule(lr){{{2 + 3 * i}-{4 + 3 * i}}}" for i in range(3)) +
                "Arm" + " & normIS & coverage range & valid" * 3 + "\\\\\n\\midrule\n")
        for m in ARMS:
            cells = []
            for d in DS:
                s = rows[d][0][m]
                cells += [f"{s[0]:.4f}", f"[{s[1]:.4f}, {s[2]:.4f}]", "$\\checkmark$" if s[3] else ""]
            f.write(tt(m) + " & " + " & ".join(cells) + "\\\\\n")
        f.write("\\bottomrule\n\\end{tabular}\n\\end{table}\n")
    json.dump(V, open(os.path.join(pdir, "out", "values_s02.json"), "w", encoding="utf-8"), indent=1, sort_keys=True)
    print(f"tables written: tab_EXPLORATORY_arms.tex; values: {len(V)}")


if __name__ == "__main__":
    main(*sys.argv[1:5])
