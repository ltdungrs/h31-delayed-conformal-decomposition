# -*- coding: utf-8 -*-
"""Figures, redrawn 100 % from analysis_O1.json on every run (never edited by hand).
fig_contrasts.pdf/.png          CONFIRMATORY: the 27 pre-registered contrasts, D with basic 95 % bootstrap interval.
fig_EXPLORATORY_delay.pdf/.png  EXPLORATORY (not pre-registered): normIS and pooled coverage against delay for 7 arms.
Usage: python -I scripts/s03_figures.py <paper_dir> <analysis_O1.json> <mentor_kit_dir>"""
import json
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

DS = ["beijing", "quant", "senseurcity"]
DSN = {"beijing": "Beijing (h-step forecast, d = horizon)", "quant": "QUANT (calibration, simulated lag)",
       "senseurcity": "SensEURCity (calibration, simulated lag)"}
CON = ["L1_bc_at_fixed", "L2_grhat_vs_fixed", "L2_grhat_vs_gdelay", "L3_faci_vs_fixed", "INT_grhat_on_bc",
       "DELTA_vs_bc_faci", "DELTA_vs_acmcp", "DELTA_vs_kt", "DELTA_vs_upocp"]
ARMS = [("aci_fixed", "#257de0", "o", "-"), ("aci_gdelay", "#f47230", "s", "-"), ("aci_grhat", "#00b894", "^", "-"),
        ("faci", "#f2a600", "D", "-"), ("bc_aci_gdelay", "#ee7fac", "v", "--"), ("bc_aci_grhat", "#008a17", "P", "--"),
        ("bc_faci", "#6a4ce2", "X", "--")]
INK, GRID = "#222222", "#d9d9d9"
plt.rcParams.update({"font.size": 8, "axes.edgecolor": "#888888", "axes.labelcolor": INK, "xtick.color": INK,
                     "ytick.color": INK, "axes.spines.top": False, "axes.spines.right": False, "pdf.fonttype": 42})


def main(pdir, apath, kdir):
    a = json.load(open(apath, encoding="utf-8"))
    st = json.load(open(os.path.join(kdir, "config", "study_O1.json"), encoding="utf-8"))
    F = os.path.join(pdir, "figures")
    os.makedirs(F, exist_ok=True)
    C = {(c["dataset"], c["name"]): c for c in a["contrasts"]}

    fig, axs = plt.subplots(1, 3, figsize=(7.0, 3.1), sharey=True)
    for ax, d in zip(axs, DS):
        for i, n in enumerate(CON):
            c = C[(d, n)]
            y = len(CON) - 1 - i
            sig = c["p_holm"] < 0.05
            ax.plot([c["ci95"][0], c["ci95"][1]], [y, y], color="#257de0" if sig else "#9c9c9c", lw=2,
                    solid_capstyle="round")
            ax.plot(c["D"], y, "o", ms=4.5, color="#257de0" if sig else "white",
                    markeredgecolor="#257de0" if sig else "#6f6f6f", markeredgewidth=1.0)
        ax.axvline(0, color="#555555", lw=0.8)
        ax.set_title({"beijing": "Beijing", "quant": "QUANT", "senseurcity": "SensEURCity"}[d], fontsize=8.5)
        ax.grid(axis="x", color=GRID, lw=0.5)
    axs[0].set_yticks(range(len(CON)))
    axs[0].set_yticklabels(list(reversed(CON)), fontsize=7)
    fig.supxlabel("D = normIS(baseline) - normIS(challenger); D > 0: challenger better.   "
                  "Filled: p_Holm < 0.05; open: not significant", fontsize=7)
    fig.tight_layout()
    for ext in ("pdf", "png"):
        fig.savefig(os.path.join(F, f"fig_contrasts.{ext}"), dpi=150)
    plt.close(fig)
    print("written fig_contrasts.pdf/.png (27 contrasts)")

    fig, axs = plt.subplots(2, 3, figsize=(7.0, 4.6))
    tgt, tol = st["nominal"]["target_coverage"], st["nominal"]["coverage_tolerance_abs"]
    for j, d in enumerate(DS):
        delays = st["datasets"][d]["delay_grid_hours"]
        pm = a["per_method"][d]
        for m, col, mk, ls in ARMS:
            axs[0, j].plot(delays, [pm[m][str(k)]["norm_is"] for k in delays], ls, color=col, marker=mk, ms=3.5, lw=1.4,
                           label=m)
            axs[1, j].plot(delays, [pm[m][str(k)]["coverage"] for k in delays], ls, color=col, marker=mk, ms=3.5,
                           lw=1.4)
        axs[1, j].axhspan(tgt - tol, tgt + tol, color="#e8e8e8", zorder=0)
        axs[1, j].axhline(tgt, color="#888888", lw=0.6, zorder=0)
        for i in range(2):
            axs[i, j].set_xscale("log")
            axs[i, j].set_xticks(delays)
            axs[i, j].set_xticklabels([str(k) for k in delays], fontsize=6.5)
            axs[i, j].minorticks_off()
            axs[i, j].grid(color=GRID, lw=0.5)
        axs[0, j].set_title({"beijing": "Beijing", "quant": "QUANT", "senseurcity": "SensEURCity"}[d], fontsize=8.5)
        axs[1, j].set_xlabel("delay d (h)")
    axs[0, 0].set_ylabel("normIS (mean over nodes)")
    axs[1, 0].set_ylabel("pooled coverage")
    h, l = axs[0, 0].get_legend_handles_labels()
    fig.legend(h, l, loc="lower center", ncol=4, fontsize=7, frameon=False)
    fig.suptitle("EXPLORATORY (not pre-registered): per-delay profiles; grey band = 0.90 +/- 0.01", fontsize=8)
    fig.tight_layout(rect=(0, 0.08, 1, 0.97))
    for ext in ("pdf", "png"):
        fig.savefig(os.path.join(F, f"fig_EXPLORATORY_delay.{ext}"), dpi=150)
    plt.close(fig)
    print("written fig_EXPLORATORY_delay.pdf/.png (7 arms x 3 datasets)")


if __name__ == "__main__":
    main(*sys.argv[1:4])
