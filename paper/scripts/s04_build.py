# -*- coding: utf-8 -*-
"""Build the manuscript: resolve {{key}} placeholders from out/values_s01.json + out/values_s02.json (fail on any unknown
key), write the rendered Markdown manuscript, the number-trace table (key -> value -> stdout file:line), a LaTeX source,
and compile the PDF with pdflatex + bibtex. Authors are read from specs_learning/RESEARCH_AUTHORS.md (print order line and
the ORCID table), never typed here.
Usage: python -I scripts/s04_build.py <paper_dir> <RESEARCH_AUTHORS.md>"""
import json
import os
import re
import shutil
import subprocess
import sys

DECL = {
    "Acknowledgments": "Not applicable.",
    "Funding": "No funding was received for conducting this study.",
    "Competing interests": "The authors have no relevant financial or non-financial interests to disclose.",
    "Ethics approval and consent to participate": "Not applicable. The study uses public air-quality datasets (reference "
    "monitor, low-cost sensor and meteorological records); it involves no human participants, animals or personal data.",
    "Consent for publication": "Not applicable.",
    "Data availability": "The datasets are public: Beijing multi-site air quality (UCI Machine Learning Repository, dataset "
    "501) [@zhang2017beijing], SensEURCity [@senseurcitydata] and QUANT [@quantdata]. They are not redistributed; the "
    "release package contains the fetch script with the SHA-256 of every file used.",
    "Code availability": "The run kit, the frozen pre-registration, the cell-level per-block records, the analysis "
    "outputs and the scripts that build every table, figure and number of this paper are prepared as a release package "
    "(code under the MIT licence). REPOSITORY URL, TAG AND COMMIT TO BE INSERTED WHEN THE AUTHORS MAKE THE RELEASE PUBLIC.",
    "Author contributions": "All authors contributed equally to all stages of this work, including conceptualization, "
    "methodology, software, formal analysis, investigation, data curation, visualization, writing – original draft, and "
    "writing – review & editing. All authors read and approved the final manuscript.",
    "Use of generative AI": "During the preparation of this work the authors used a generative AI assistant (Claude, "
    "Anthropic) to assist with drafting, fact-checking, and copy-editing portions of the manuscript text and with "
    "writing analysis scripts. It produced none of the study's data: every reported number is computed by the released "
    "scripts from the stored result files. The authors reviewed and edited the content and take full responsibility for "
    "it; the AI system is not an author.",
}
AFFIL = "FPT School of Business and Technology (FSB), FPT University, Ho Chi Minh City, Vietnam"


def authors(path):
    t = open(path, encoding="utf-8").read()
    line = [l for l in t.splitlines() if "Thứ tự in trên bài" in l][0]
    names = [re.sub(r"\s*\(.*?\)\s*$", "", x).strip().rstrip(".") for x in re.findall(r"\d\.\s*([^·]+)", line.split(":**", 1)[1])]
    orcid = {}
    for r in re.findall(r"^\|\s*\d+\s*\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|\s*([0-9X-]{19})\s*\|", t, re.M):
        orcid[r[0]] = r[2]
    corr = re.search(r"\*\*Corresponding author:\*\*\s*([^(]+?)\s*\(", t).group(1).strip()
    return [(n, orcid[n]) for n in names], corr


def load_values(pdir):
    V = {}
    for s in ("s01", "s02"):
        vals = json.load(open(os.path.join(pdir, "out", f"values_{s}.json"), encoding="utf-8"))
        stdout = "out/" + (f"stdout_{s}_" + {"s01": "confirmatory", "s02": "exploratory_and_recompute"}[s] + ".txt")
        lines = open(os.path.join(pdir, stdout), encoding="utf-8").read().splitlines()
        for k, v in vals.items():
            ln = next(i + 1 for i, l in enumerate(lines) if l.startswith(f"VALUE {k} = "))
            V[k] = (v["value"], f"{stdout}:{ln}", v["source"])
    return V


def bib_keys(pdir):
    return re.findall(r"^@\w+\{([^,]+),", open(os.path.join(pdir, "refs", "refs.bib"), encoding="utf-8").read(), re.M)


def inline_tex(s):
    out, i = [], 0
    for m in re.finditer(r"(\$[^$]+\$|`[^`]+`)", s):
        out.append(esc(s[i:m.start()]))
        tok = m.group(0)
        inner = tok[1:-1]
        if tok.startswith("$"):
            out.append(tok)
        elif re.fullmatch(r"[0-9a-f]{40,}", inner):
            out.append(r"\texttt{\seqsplit{" + inner + "}}")
        else:
            out.append(r"\texttt{" + inner.replace("\\_", "_").replace("_", r"\_\allowbreak{}") + "}")
        i = m.end()
    out.append(esc(s[i:]))
    return "".join(out)


def esc(s):
    s = s.replace("\\_", "\x00")
    s = s.replace("%", r"\%").replace("&", r"\&").replace("#", r"\#").replace("_", r"\_").replace("\x00", r"\_")
    s = re.sub(r"\[@([^\]]+)\]", lambda m: r"\cite{" + ",".join(k.strip().lstrip("@") for k in m.group(1).split(";")) + "}", s)
    s = re.sub(r"@ref\(([^)]+)\)", r"\\ref{\1}", s)
    s = re.sub(r"\*\*([^*]+)\*\*", r"\\textbf{\1}", s)
    s = re.sub(r"\*([^*]+)\*", r"\\emph{\1}", s)
    s = s.replace("§", r"\S{}").replace(" - ", " -- ").replace("–", "--")
    s = re.sub(r"(?<![\w$-])-(\d)", r"$-$\1", s)
    s = re.sub(r"\bNO2\b", r"NO$_2$", s).replace("PM2.5", r"PM$_{2.5}$")
    return s


def to_tex(md, auth, corr, emails):
    lines = md.splitlines()
    title = lines[0][2:].strip()
    body, i, abstract, keywords = [], 1, "", ""
    in_list = False
    while i < len(lines):
        l = lines[i]
        if l.startswith("::abstract"):
            j = lines.index("::end", i)
            abstract = " ".join(lines[i + 1:j])
            i = j + 1
            continue
        if l.startswith("::keywords"):
            keywords = l[len("::keywords"):].strip()
        elif l.startswith("- "):
            if not in_list:
                body.append(r"\begin{itemize}")
                in_list = True
            body.append(r"\item " + inline_tex(l[2:]))
            i += 1
            continue
        else:
            if in_list:
                body.append(r"\end{itemize}")
                in_list = False
            m = re.match(r"(#{2,3}) (.+?)(?: \{#([^}]+)\})?$", l)
            if m:
                cmd = "section" if len(m.group(1)) == 2 else "subsection"
                body.append(f"\\{cmd}{{{inline_tex(m.group(2))}}}" + (f"\\label{{{m.group(3)}}}" if m.group(3) else ""))
            elif l.startswith("::table "):
                body.append(r"\input{../tables/" + l.split()[1] + "}")
            elif l.startswith("::figure "):
                f, cap, lab = [x.strip() for x in l[len("::figure "):].split("|")]
                body.append(r"\begin{figure}[t]\centering\includegraphics[width=\linewidth]{../figures/" + f + "}"
                            + r"\caption{" + inline_tex(cap) + r"}\label{" + lab + r"}\end{figure}")
            elif l.startswith("::declarations"):
                body.append(r"\section*{Declarations}")
                for k, v in DECL.items():
                    body.append(r"\paragraph{" + k + ".} " + inline_tex(v))
            elif l.startswith("::references"):
                body.append(r"\bibliographystyle{unsrturl}\bibliography{refs}")
            else:
                body.append(inline_tex(l))
        i += 1
    names = r" \and ".join(f"{n}" + (r"$^{*}$" if n == corr else "") for n, _ in auth)
    orc = "; ".join(f"{n}: {o}" for n, o in auth)
    pre = (r"\documentclass[11pt]{article}" "\n" r"\usepackage[a4paper,margin=2.5cm]{geometry}" "\n"
           r"\usepackage[T1]{fontenc}\usepackage{lmodern}\usepackage{amsmath,amssymb,booktabs,graphicx,authblk,amssymb}" "\n"
           r"\usepackage[numbers,sort&compress]{natbib}\usepackage{xurl}\usepackage[hidelinks]{hyperref}\usepackage{lineno}\usepackage{seqsplit}\usepackage{array}\usepackage[skip=4pt]{caption}\usepackage{array}\usepackage[skip=4pt]{caption}" "\n"
           r"\setlength{\emergencystretch}{3em}" "\n" r"\renewcommand{\Authfont}{\normalsize}\renewcommand{\Affilfont}{\small}" "\n"
           r"\title{" + inline_tex(title) + "}\n" + "".join(r"\author[1]{" + n + (r"$^{*}$" if n == corr else "") + "}\n"
                                                        for n, _ in auth)
           + r"\affil[1]{" + esc(AFFIL) + "}\n" + r"\date{}" "\n" r"\begin{document}\maketitle" "\n"
           r"\noindent$^{*}$Corresponding author: " + corr + r", \texttt{" + emails + "}.\\\\\n"
           r"\noindent{\small ORCID: " + orc + "}\n\n"
           r"\begin{abstract}" + inline_tex(abstract) + r"\end{abstract}" "\n"
           r"\noindent\textbf{Keywords:} " + inline_tex(keywords) + "\n\n" r"\linenumbers" "\n")
    return pre + "\n".join(body) + "\n\\end{document}\n", abstract, title


def main(pdir, authors_md):
    V = load_values(pdir)
    src = open(os.path.join(pdir, "manuscript", "manuscript_src.md"), encoding="utf-8").read()
    used = []

    def sub(m):
        k = m.group(1)
        if k not in V:
            raise SystemExit(f"UNKNOWN PLACEHOLDER {k}")
        used.append(k)
        return V[k][0]
    md = re.sub(r"\{\{([^}]+)\}\}", sub, src)
    keys = set(bib_keys(pdir))
    cited = {k.strip().lstrip("@") for g in re.findall(r"\[@([^\]]+)\]", md + " ".join(DECL.values())) for k in g.split(";")}
    missing = cited - keys
    if missing:
        raise SystemExit(f"CITED BUT NOT IN refs.bib: {sorted(missing)}")
    auth, corr = authors(authors_md)
    emails = "dunglt25ms23335@fpt.edu.vn"
    print("AUTHORS " + " | ".join(n for n, _ in auth) + f" ; corresponding={corr}")
    print(f"placeholders resolved: {len(used)} uses, {len(set(used))} distinct keys; cited keys {len(cited)}/{len(keys)} in bib; "
          f"uncited bib keys: {sorted(keys - cited)}")
    with open(os.path.join(pdir, "out", "trace_numbers.tsv"), "w", encoding="utf-8", newline="\n") as f:
        f.write("key\tvalue\tstdout_line\tderivation\tuses_in_manuscript\n")
        for k in sorted(set(used)):
            f.write(f"{k}\t{V[k][0]}\t{V[k][1]}\t{V[k][2]}\t{used.count(k)}\n")
    print(f"trace table: out/trace_numbers.tsv ({len(set(used))} rows)")
    tex, abstract, title = to_tex(md, auth, corr, emails)
    aw = len(re.sub(r"\$[^$]*\$", "x", abstract).split())
    print(f"abstract words: {aw}")
    head = f"# {title}\n\n" + ", ".join(f"{n}" + ("*" if n == corr else "") for n, _ in auth) + \
           f"\n\n{AFFIL}\n\n*Corresponding author: {corr}, {emails}\n\n"
    rendered = head + md.split("\n", 1)[1].replace("::abstract", "**Abstract.**").replace("::end", "")
    rendered = rendered.replace("::declarations", "## Declarations\n\n" + "\n\n".join(f"**{k}.** {v}" for k, v in DECL.items()))
    rendered = rendered.replace("::references", "## References\n\nSee refs/refs.bib (generated from arXiv/Crossref/OpenAlex/Zenodo API responses in refs/raw/).")
    rendered = rendered.replace("\\,", ",")
    open(os.path.join(pdir, "submission_H31_round1.md"), "w", encoding="utf-8", newline="\n").write(rendered)
    b = os.path.join(pdir, "build")
    os.makedirs(b, exist_ok=True)
    open(os.path.join(b, "main.tex"), "w", encoding="utf-8", newline="\n").write(tex)
    bib = open(os.path.join(pdir, "refs", "refs.bib"), encoding="utf-8").read()
    bib = re.sub(r"^(  title = )\{(.*)\},$", lambda m: m.group(1) + "{{" + m.group(2) + "}},", bib, flags=re.M)
    open(os.path.join(b, "refs.bib"), "w", encoding="utf-8", newline="\n").write(bib)
    seq = [["pdflatex", "-interaction=nonstopmode", "-halt-on-error", "main.tex"], ["bibtex", "main"],
           ["pdflatex", "-interaction=nonstopmode", "-halt-on-error", "main.tex"],
           ["pdflatex", "-interaction=nonstopmode", "-halt-on-error", "main.tex"]]
    for c in seq:
        r = subprocess.run(c, cwd=b, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if r.returncode != 0:
            print(r.stdout[-3000:])
            raise SystemExit(f"FAILED: {' '.join(c)}")
    log = open(os.path.join(b, "main.log"), encoding="utf-8", errors="replace").read()
    pages = re.search(r"Output written on main\.pdf \((\d+) pages?", log).group(1)
    und = re.findall(r"(?:Reference|Citation) `[^']+' .*undefined", log)
    over = re.findall(r"Overfull \\hbox \((\d+\.\d+)pt too wide\)", log)
    blg = open(os.path.join(b, "main.blg"), encoding="utf-8", errors="replace").read()
    print(f"PDF pages: {pages}; undefined refs/cites: {len(und)}; overfull hboxes: {len(over)} "
          f"(max {max(map(float, over)) if over else 0} pt); bibtex warnings: {blg.count('Warning--')}")
    shutil.copy(os.path.join(b, "main.pdf"), os.path.join(pdir, "submission_H31_round1.pdf"))
    print("written submission_H31_round1.md, submission_H31_round1.pdf, build/main.tex")


if __name__ == "__main__":
    main(*sys.argv[1:3])
