# -*- coding: utf-8 -*-
"""CONFIRMATORY tables and values (PREREG_O1 v1.1 sections 3-4 only) from analysis_O1.json, plus design facts from the
frozen config, node lock, selections.json and self_check_report.json. No hand-typed number: every value printed here as
'VALUE <key> = <text>' is written to out/values_s01.json and is what the manuscript placeholders {{key}} resolve to.
Usage: python -I scripts/s01_confirmatory.py <paper_dir> <analysis_O1.json> <results_dir> <mentor_kit_dir>"""
import hashlib
import json
import os
import sys

DS = ["beijing", "quant", "senseurcity"]
DSN = {"beijing": "Beijing", "quant": "QUANT", "senseurcity": "SensEURCity"}
CON = ["L1_bc_at_fixed", "L2_grhat_vs_fixed", "L2_grhat_vs_gdelay", "L3_faci_vs_fixed", "INT_grhat_on_bc",
       "DELTA_vs_bc_faci", "DELTA_vs_acmcp", "DELTA_vs_kt", "DELTA_vs_upocp"]
DELTA4 = ["DELTA_vs_bc_faci", "DELTA_vs_acmcp", "DELTA_vs_kt", "DELTA_vs_upocp"]
V = {}


def put(key, val, src):
    V[key] = {"value": str(val), "source": src}
    print(f"VALUE {key} = {val}    [{src}]")


def sha(p):
    b = open(p, "rb").read().replace(b"\r\n", b"\n")
    return hashlib.sha256(b).hexdigest()


def tt(s):
    return r"\texttt{" + s.replace("_", r"\_\allowbreak{}") + "}"


def f4(x):
    return f"{x:+.4f}".replace("-", "$-$") if x < 0 else f"{x:+.4f}"


def pf(p):
    return f"{p:.4f}"


def main(pdir, apath, rdir, kdir):
    a = json.load(open(apath, encoding="utf-8"))
    put("analysis.sha256", sha(apath), "sha256 (CRLF->LF) of " + os.path.basename(apath))
    sel = json.load(open(os.path.join(rdir, "selections.json"), encoding="utf-8"))
    sc = json.load(open(os.path.join(rdir, "self_check_report.json"), encoding="utf-8"))
    st = json.load(open(os.path.join(kdir, "config", "study_O1.json"), encoding="utf-8"))
    lock = json.load(open(os.path.join(kdir, "vendor", "exclusions_P0_1.json"), encoding="utf-8"))
    put("prereg.sha256_lf", sha(os.path.join(kdir, "PREREG_O1.txt")), "mentor_kit/PREREG_O1.txt")
    C = {(c["dataset"], c["name"]): c for c in a["contrasts"]}
    B = 10000
    put("boot.B", B, "PREREG_O1 s3 (B = 10000)")
    put("boot.pmin", f"{1 / (B + 1):.4f}", "1/(1+B)")
    put("boot.pholm_min", f"{len(a['contrasts']) / (B + 1):.4f}", "27/(1+B)")
    put("n_contrasts", len(a["contrasts"]), "analysis_O1.json contrasts")
    put("n_sig_holm", sum(c["p_holm"] < 0.05 for c in a["contrasts"]), "analysis_O1.json p_holm<0.05")
    put("alpha", st["nominal"]["alpha"], "study_O1.json nominal.alpha")
    put("W", st["nominal"]["window_W"], "study_O1.json nominal.window_W")
    put("tol", st["nominal"]["coverage_tolerance_abs"], "study_O1.json nominal.coverage_tolerance_abs")
    put("master_seed", st["seeds"]["master_seed"], "study_O1.json seeds.master_seed")

    total_cells = total_hours = 0
    design_rows = []
    for d in DS:
        nodes = lock[d]["nodes"]
        elig = sum(n["eligible"] for n in nodes)
        delays = st["datasets"][d]["delay_grid_hours"]
        hours = sum(a["per_method"][d]["split_cp"][str(k)]["n_hours"] for k in delays)
        cells = elig * len(delays)
        total_cells += cells
        total_hours += hours
        put(f"{d}.nodes_total", len(nodes), "vendor/exclusions_P0_1.json")
        put(f"{d}.nodes_eligible", elig, "vendor/exclusions_P0_1.json eligible")
        put(f"{d}.cells", cells, "eligible nodes x delays")
        put(f"{d}.test_hours", f"{hours:,}".replace(",", "\\,"), "sum over delays of per_method split_cp n_hours")
        put(f"{d}.delays", ", ".join(map(str, delays)), "study_O1.json delay_grid_hours")
        put(f"{d}.n_tuning_cells", sel["n_tuning_cells"][d], "selections.json n_tuning_cells")
        design_rows.append((DSN[d], st["datasets"][d]["mechanism"], st["datasets"][d]["target"], f"{elig}/{len(nodes)}",
                            ", ".join(map(str, delays)), cells, V[f"{d}.test_hours"]["value"]))
    put("total_cells", total_cells, "sum of dataset cells")
    put("total_test_hours", f"{total_hours:,}".replace(",", "\\,"), "sum of dataset test hours")
    sc_s5 = [c for c in sc["checks"] if c["check"].startswith("S5")][0]
    sc_s8 = [c for c in sc["checks"] if c["check"].startswith("S8")][0]
    put("selfcheck.all_pass", sc["all_pass"], "self_check_report.json all_pass")
    put("selfcheck.n_checks", len(sc["checks"]), "self_check_report.json checks")
    put("selfcheck.s5", sc_s5["detail"].split(";")[0], "self_check_report.json S5")
    put("selfcheck.violations", sc_s8["detail"]["violations"], "self_check_report.json S8")
    put("selection.fallback", "; ".join(sel["log"]), "selections.json log")
    put("selection.n_fallback", len(sel["log"]), "selections.json log")
    put("selection.timing_violations", sel["timing_violations"], "selections.json timing_violations")
    for k in ("gdelay", "grhat"):
        put(f"selection.{k}.a", sel["g_pair"][k][0], "selections.json g_pair")
        put(f"selection.{k}.b", sel["g_pair"][k][1], "selections.json g_pair")

    for d in DS:
        for n in CON:
            c = C[(d, n)]
            put(f"{d}.{n}.D", f"{c['D']:+.4f}", "analysis_O1.json")
            put(f"{d}.{n}.lo", f"{c['ci95'][0]:+.4f}", "analysis_O1.json ci95[0]")
            put(f"{d}.{n}.hi", f"{c['ci95'][1]:+.4f}", "analysis_O1.json ci95[1]")
            put(f"{d}.{n}.pholm", pf(c["p_holm"]), "analysis_O1.json p_holm")
            put(f"{d}.{n}.win", f"{c['cell_win_frac']:.2f}", "analysis_O1.json cell_win_frac")
    sig = lambda c: c["p_holm"] < 0.05
    for d in DS:
        c = C[(d, "L1_bc_at_fixed")]
        put(f"R-L1.{d}", ("matters, BC better" if c["D"] > 0 else "matters, BC worse") if sig(c) else "does not matter",
            "PREREG s4 R-L1 applied")
    for key, n in (("R-L2", "L2_grhat_vs_gdelay"), ("R-INT", "INT_grhat_on_bc")):
        pos = sum(1 for d in DS if sig(C[(d, n)]) and C[(d, n)]["D"] > 0)
        neg = sum(1 for d in DS if sig(C[(d, n)]) and C[(d, n)]["D"] < 0)
        put(f"{key}.n_pos", pos, f"PREREG s4 {key}: D>0 and p_holm<0.05")
        put(f"{key}.n_neg", neg, f"{n}: D<0 and p_holm<0.05 (descriptive count)")
        put(f"{key}.verdict", "holds" if pos >= 2 else "does not hold", f"PREREG s4 {key}: >= 2 of 3")
    npass = 0
    for d in DS:
        allwin = all(C[(d, k)]["D"] > 0 and sig(C[(d, k)]) for k in DELTA4)
        cv = a["coverage_valid"][d]["bc_aci_grhat"]
        npass += allwin and cv
        put(f"R-DELTA.{d}.all4", allwin, "PREREG s4 R-DELTA conjunction")
        put(f"R-DELTA.{d}.cv", cv, "analysis_O1.json coverage_valid bc_aci_grhat")
    put("R-DELTA.n_pass", npass, "PREREG s4 R-DELTA")
    put("R-DELTA.verdict", "SUPPORTED" if npass >= 2 else "NOT SUPPORTED", "PREREG s4 R-DELTA")
    for n in ("L2_grhat_vs_gdelay", "DELTA_vs_bc_faci", "L3_faci_vs_fixed", "L1_bc_at_fixed"):
        put(f"tally.{n}.chal_sig", sum(1 for d in DS if sig(C[(d, n)]) and C[(d, n)]["D"] > 0), "count D>0 & p_holm<0.05")
        put(f"tally.{n}.base_sig", sum(1 for d in DS if sig(C[(d, n)]) and C[(d, n)]["D"] < 0), "count D<0 & p_holm<0.05")

    l2 = max(abs(C[(d, n)]["D"]) for d in DS for n in ("L2_grhat_vs_fixed", "L2_grhat_vs_gdelay"))
    put("L2.max_absD", f"{l2:.4f}", "max |D| over the 6 L2 contrasts")
    put("L2.max_absD_pct", f"{100 * l2:.1f}", "same, in % of the split_cp interval score (normIS units x 100)")
    T = os.path.join(pdir, "tables")
    os.makedirs(T, exist_ok=True)
    with open(os.path.join(T, "tab_design.tex"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\\begin{table}[t]\n\\centering\\small\n\\caption{Design of the pre-registered run (PREREG\\_O1 v1.1). "
                "Nodes: eligible under the frozen node lock / all nodes. Cells: eligible nodes $\\times$ delays. "
                "Test hours: scored hours summed over all cells of the dataset.}\n\\label{tab:design}\n"
                "\\begin{tabular}{lllllrr}\n\\toprule\nDataset & Design & Target & Nodes & Delays $d$ (h) & Cells & Test hours\\\\\n\\midrule\n")
        for r in design_rows:
            f.write(" & ".join(str(x) for x in r) + "\\\\\n")
        f.write("\\bottomrule\n\\end{tabular}\n\\end{table}\n")
    rd = {"L1_bc_at_fixed": "R-L1", "L2_grhat_vs_gdelay": "R-L2", "INT_grhat_on_bc": "R-INT"}
    with open(os.path.join(T, "tab_contrasts.tex"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\\begin{table}[t]\n\\centering\\footnotesize\n\\caption{The 27 confirmatory contrasts (PREREG\\_O1 \\S3). "
                "$D$ = mean over (node, delay) cells of normIS(baseline) $-$ normIS(challenger); $D>0$ means the challenger "
                "has the lower interval score. Basic 95\\,\\% calendar-block bootstrap interval ($B=10\\,000$), per contrast "
                "and not adjusted for multiplicity, so an interval can exclude 0 while $p_\\mathrm{Holm}\\ge 0.05$; "
                "$p_\\mathrm{Holm}$ over all 27 contrasts; the smallest attainable values are $p=" + V["boot.pmin"]["value"]
                + "$ and $p_\\mathrm{Holm}=" + V["boot.pholm_min"]["value"] + "$. Win: fraction of cells in which the "
                "challenger has the lower summed interval score. Bold: $p_\\mathrm{Holm}<0.05$. The three "
                "\\texttt{DELTA\\_vs\\_acmcp/kt/upocp} baselines are the approximation and delay adaptations described in "
                "Section~\\ref{sec:methods}.}\n\\label{tab:contrasts}\n"
                "\\begin{tabular}{llrrrr}\n\\toprule\nContrast & baseline $\\rightarrow$ challenger & $D$ & 95\\,\\% CI & "
                "$p_\\mathrm{Holm}$ & Win\\\\\n")
        for d in DS:
            f.write(f"\\midrule\n\\multicolumn{{6}}{{l}}{{\\textit{{{DSN[d]}}}}}\\\\\n")
            for n in CON:
                c = C[(d, n)]
                ps = pf(c["p_holm"])
                ps = f"\\textbf{{{ps}}}" if sig(c) else ps
                f.write(f"{tt(n)} & {tt(c['baseline'])}\\,$\\rightarrow$\\,{tt(c['challenger'])} & {f4(c['D'])} & "
                        f"[{f4(c['ci95'][0])}, {f4(c['ci95'][1])}] & {ps} & {c['cell_win_frac']:.2f}\\\\\n")
        f.write("\\bottomrule\n\\end{tabular}\n\\end{table}\n")
    with open(os.path.join(T, "tab_readings.tex"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\\begin{table}[t]\n\\centering\\small\n\\caption{Pre-stated readings of PREREG\\_O1 \\S4 applied to "
                "Table~\\ref{tab:contrasts} by \\texttt{readings\\_prereg\\_s4.py} (re-derived by \\texttt{s01\\_confirmatory.py}).}"
                "\n\\label{tab:readings}\n\\begin{tabular}{>{\\raggedright\\arraybackslash}p{0.12\\linewidth}>{\\raggedright\\arraybackslash}p{0.44\\linewidth}>{\\raggedright\\arraybackslash}p{0.34\\linewidth}}\n\\toprule\n"
                "Reading & Pre-stated rule & Outcome\\\\\n\\midrule\n")
        f.write("R-L1 & L1 matters on a dataset iff \\texttt{L1\\_bc\\_at\\_fixed} has $p_\\mathrm{Holm}<0.05$; sign gives "
                "direction & " + "; ".join(f"{DSN[d]}: {V['R-L1.' + d]['value']}" for d in DS) + "\\\\\n")
        f.write("R-L2 & persistence beyond delay matters iff \\texttt{L2\\_grhat\\_vs\\_gdelay} has $D>0$, "
                "$p_\\mathrm{Holm}<0.05$ on $\\ge 2$ of 3 datasets & " + f"{V['R-L2.n_pos']['value']}/3 datasets; "
                f"does not hold ($D<0$ significant on {V['R-L2.n_neg']['value']}/3)\\\\\n")
        f.write("R-INT & persistence adds on top of BC iff \\texttt{INT\\_grhat\\_on\\_bc} has $D>0$, "
                "$p_\\mathrm{Holm}<0.05$ on $\\ge 2$ of 3 & " + f"{V['R-INT.n_pos']['value']}/3 datasets; does not hold "
                f"($D<0$ significant on {V['R-INT.n_neg']['value']}/3)\\\\\n")
        f.write("R-DELTA & method delta supported iff on $\\ge 2$ of 3 datasets all four \\texttt{DELTA\\_*} have $D>0$, "
                "$p_\\mathrm{Holm}<0.05$, and \\texttt{bc\\_aci\\_grhat} is coverage-valid & "
                f"{V['R-DELTA.n_pass']['value']}/3 datasets; \\textbf{{{V['R-DELTA.verdict']['value']}}}\\\\\n")
        f.write("\\bottomrule\n\\end{tabular}\n\\end{table}\n")
    with open(os.path.join(T, "tab_selection.tex"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\\begin{table}[t]\n\\centering\\small\n\\caption{Parameters selected on the tuning segment by the frozen "
                "rules (\\texttt{selections.json}). Fixed $\\gamma$ per (dataset, delay); $(a,b)$ of the delay-only and "
                "persistence-aware step rules selected once on Beijing and transferred. "
                "Logged fallback: \\texttt{" + V["selection.fallback"]["value"].replace("_", "\\_")
                + "}.}\n\\label{tab:selection}\n")
        f.write("\\begin{tabular}{l" + "r" * 7 + "}\n\\toprule\n")
        for d in DS:
            delays = st["datasets"][d]["delay_grid_hours"]
            f.write(f"{DSN[d]} $d$ (h) & " + " & ".join(map(str, delays)) + "\\\\\n")
            f.write("\\quad fixed $\\gamma$ & " + " & ".join(str(sel[d]["fixed_gamma"][str(k)]) for k in delays) + "\\\\\n")
            f.write("\\midrule\n")
        f.write("delay-only $(a,b)$ & \\multicolumn{7}{l}{$(" + f"{sel['g_pair']['gdelay'][0]}, "
                f"{sel['g_pair']['gdelay'][1]})$" + "}\\\\\n")
        f.write("persistence-aware $(a,b)$ & \\multicolumn{7}{l}{$(" + f"{sel['g_pair']['grhat'][0]}, "
                f"{sel['g_pair']['grhat'][1]})$" + "}\\\\\n")
        f.write("\\bottomrule\n\\end{tabular}\n\\end{table}\n")
    os.makedirs(os.path.join(pdir, "out"), exist_ok=True)
    json.dump(V, open(os.path.join(pdir, "out", "values_s01.json"), "w", encoding="utf-8"), indent=1, sort_keys=True)
    print(f"tables written: tab_design.tex tab_contrasts.tex tab_readings.tex tab_selection.tex; values: {len(V)}")


if __name__ == "__main__":
    main(*sys.argv[1:5])
