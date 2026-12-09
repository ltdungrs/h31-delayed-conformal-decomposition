# -*- coding: utf-8 -*-
"""Mechanical gates on the built manuscript. Prints PASS/FAIL per gate and exits 1 on any FAIL.
Usage: python -I scripts/s05_verify_gates.py <paper_dir> <RESEARCH_AUTHORS.md>"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from s04_build import authors  # noqa: E402

# Literal numbers allowed in the manuscript source outside {{placeholders}}: each with its source.
ALLOW = {
    "90": "target coverage 0.90 as a percentage (PREREG s2)", "0.90": "target coverage (PREREG s2)",
    "1": "PREREG v1.1 / delay grid minimum / unit", "168": "delay grid max SensEURCity/QUANT; 168 h block (PREREG s1, s3)",
    "48": "Beijing delay grid max (PREREG s1)", "12": "Beijing sites (UCI dataset 501; node lock 12 nodes)",
    "24": "M1 lags o..o-23 = 24 values; d=24 h", "200": "BC-ACI paper default window n = 200 (PREREG s7)",
    "13": "BC-ACI abstract '13--17%' (investor_r8 R8-3 verbatim quote)",
    "17": "BC-ACI abstract '13--17%' (investor_r8 R8-3 verbatim quote)",
    "2000": "node-lock rule (exclusions_P0_1.json A4 rule)", "40": "model-fit fraction 0.4 (study_O1.json segments)",
    "20": "tuning fraction 0.2 (study_O1.json segments)", "720": "persistence half-life 720 h (study_O1.json aci_grhat)",
    "0.05": "familywise alpha (PREREG s3) / BC lambda (study_O1.json grids.bc)", "50": "BC n0 (study_O1.json grids.bc)",
    "0.5": "BC dead zone k (study_O1.json grids.bc)", "0.02": "fixed-gamma tuning window (study_O1.json selection)",
    "95": "95 % interval (PREREG s3)", "3": "'of 3 datasets'", "2": "Algorithm 2 (DtACI) / R-L2 '2 of 3'",
    "0": "alpha_t <= 0 (PREREG s7)", "2.5": "page margin (build only)", "1.1": "PREREG version",
    "0.01": "coverage tolerance (PREREG s2), grey band in figure caption", "27": "family size (figure caption)",
    "2026": "arXiv identifiers / years", "11": "font size (build only)", "2609.07251": "arXiv id",
    "2604.13253": "arXiv id", "501": "UCI dataset number", "4": "PREREG section 4", "7": "PREREG section 7",
}
FORBIDDEN = [r"\boutperform", r"\bis competitive\b", r"\bis preferred\b", r"\bstate[- ]of[- ]the[- ]art\b",
             r"\bnovel\b", r"\bwe propose\b", r"\bsignificantly better\b.*bc_aci_grhat"]
RESTRICTED = [r"\bMCU\b", r"microcontroller", r"\benergy\b", r"on-device", r"embedded"]


def main(pdir, auth_md):
    res = []
    src = open(os.path.join(pdir, "manuscript", "manuscript_src.md"), encoding="utf-8").read()
    md = open(os.path.join(pdir, "submission_H31_round1.md"), encoding="utf-8").read()
    tex = open(os.path.join(pdir, "build", "main.tex"), encoding="utf-8").read()
    log = open(os.path.join(pdir, "build", "main.log"), encoding="utf-8", errors="replace").read()
    b4 = open(os.path.join(pdir, "out", "stdout_s04_build.txt"), encoding="utf-8").read()

    auth, corr = authors(auth_md)
    want = [n for n, _ in auth]
    got = re.findall(r"\\author\[1\]\{([^}$]+)", tex)
    res.append(("G1 six authors in RESEARCH_AUTHORS print order, corresponding = first", len(want) == 6 and got == want
                and corr == want[0], f"{got}"))
    ab = re.search(r"::abstract\n(.*?)\n::end", src, re.S).group(1)
    aw = int(re.search(r"abstract words: (\d+)", b4).group(1))
    res.append(("G2 abstract <= 300 words and states the negative result for the method delta",
                aw <= 300 and "is not supported" in ab and "bias-corrected FACI" in ab, f"words={aw}"))
    left = re.findall(r"\{\{[^}]+\}\}", md + tex)
    trace = open(os.path.join(pdir, "out", "trace_numbers.tsv"), encoding="utf-8").read().splitlines()[1:]
    keys = set(re.findall(r"\{\{([^}]+)\}\}", src))
    res.append(("G3 every placeholder resolved and traced to a stdout line", not left and len(trace) == len(keys)
                and all(re.search(r"out/stdout_s0[12]_[a-z_]+\.txt:\d+", t) for t in trace), f"keys={len(keys)}"))
    body = re.sub(r"\{\{[^}]+\}\}", " ", src)
    body = re.sub(r"`[^`]*`|\[@[^\]]+\]|\{#[^}]+\}|@ref\([^)]+\)|^::(table|figure) [^|\n]+", " ", body, flags=re.M)
    body = re.sub(r"\b(NO2|PM2\.5|L[123]|M[12]|S\d|R8-\d|SHA-256|R-L[12]|PREREG_O1|PREREG\\_O1)\b", " ", body)
    lits = sorted(set(re.findall(r"(?<![\w.])\d+(?:\.\d+)?(?![\w])", body)))
    bad = [x for x in lits if x not in ALLOW]
    res.append(("G4 no unexplained numeric literal outside placeholders", not bad, f"literals={lits} unexplained={bad}"))
    hits = [p for p in FORBIDDEN if re.search(p, md, re.I)]
    res.append(("G5a no forbidden superiority/novelty wording", not hits, f"{hits}"))
    sents = [s for s in re.split(r"(?<=[.!?])\s+", md) if any(re.search(p, s, re.I) for p in RESTRICTED)]
    okr = all(re.search(r"\bNo\b|\bno\b|not", s) for s in sents)
    res.append(("G5b MCU/energy/embedded mentioned only in negated sentences", okr, f"{len(sents)} sentence(s)"))
    ex_start, ex_end = src.index("### Exploratory analyses"), src.index("## Discussion")
    expl_pos = [m.start() for m in re.finditer(r"\{\{EXPL\.", src)]
    res.append(("G6 every EXPLORATORY value appears only inside the exploratory subsection",
                all(ex_start < p < ex_end for p in expl_pos), f"{len(expl_pos)} uses"))
    figs = re.findall(r"::figure (\S+)", src)
    tabs = re.findall(r"::table (\S+)", src)
    labeled = all(("EXPLORATORY" in f) == ("EXPLORATORY" in f) for f in figs + tabs)
    in_ex = [f for f in figs + tabs if ex_start < src.index(f) < ex_end]
    res.append(("G6b exploratory tables/figures carry EXPLORATORY in file name and sit in the exploratory subsection",
                labeled and all("EXPLORATORY" in f for f in in_ex) and all(
                    ex_start < src.index(f) < ex_end for f in figs + tabs if "EXPLORATORY" in f), f"{in_ex}"))
    decl = ["Acknowledgments.} Not applicable.", "No funding was received for conducting this study.",
            "The authors have no relevant financial or non-financial interests to disclose.", "Claude, Anthropic",
            "All authors contributed equally to all stages of this work"]
    res.append(("G7 standing declarations present (SUBMISSION_DEFAULTS s2)", all(d in tex for d in decl), ""))
    pages = int(re.search(r"PDF pages: (\d+)", b4).group(1))
    und = int(re.search(r"undefined refs/cites: (\d+)", b4).group(1))
    over = [float(x) for x in re.findall(r"Overfull \\hbox \((\d+\.\d+)pt too wide\)", log)]
    res.append(("G8 PDF built, 0 undefined references, no overfull box > 10 pt", pages > 0 and und == 0
                and all(o <= 10 for o in over), f"pages={pages} overfull={over}"))
    labels = set(re.findall(r"\\label\{((?:tab|fig):[^}]+)\}", tex + "".join(
        open(os.path.join(pdir, "tables", t), encoding="utf-8").read() for t in tabs)))
    refs = set(re.findall(r"@ref\(((?:tab|fig):[^)]+)\)", src))
    res.append(("G9 every table/figure label is referenced in the text", labels <= refs, f"unreferenced={labels - refs}"))
    need = {"R8-2 delay-to-memory credited": "[@delaymemory2026]" in src and "claim no novelty" in src,
            "R8-3 BC framed as replication + boundary": "boundary condition" in src and "[@bcaci2026]" in src,
            "R8-4 G-DACP cited and difference stated": "[@gdacp2026]" in src and "pre-registered factorial" in src,
            "R8-5 approx/interleaved baselines named, wins not headlined": "AcMCP-approx" in src and "interleaved" in src
            and "do not report them as wins" in src,
            "R8-6 simulated delays in threats": "*Simulated delays.*" in src,
            "R8-7 fallback reported": "{{selection.fallback}}" in src,
            "R8-8 BC-FACI coverage-invalid on Beijing stated": "not coverage-valid on Beijing" in src}
    res.append(("G10 investor round-8 objections R8-2..R8-8 handled in text", all(need.values()),
                f"{[k for k, v in need.items() if not v]}"))
    for name, ok, det in res:
        print(f"{'PASS' if ok else 'FAIL'}  {name}  {det}")
    n = sum(ok for _, ok, _ in res)
    print(f"verify_gates: {n}/{len(res)} PASS")
    return 0 if n == len(res) else 1


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:3]))
