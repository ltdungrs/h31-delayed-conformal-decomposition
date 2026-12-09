# -*- coding: utf-8 -*-
"""Fetch bibliographic metadata for every cited work from the arXiv API, the Crossref REST API or the Zenodo REST API,
keep the raw responses under paper/refs/raw/ and write paper/refs/refs.bib from them (no hand-typed bibliographic field).
Usage: python -I scripts/s00_fetch_refs.py <paper_dir>"""
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

UA = {"User-Agent": "h31-refs-fetch/1.0 (research script)"}
ARXIV = [
    ("gibbs2021aci", "2106.00170"), ("gibbs2024dtaci", "2208.08401"), ("zaffran2022agaci", "2202.07282"),
    ("angelopoulos2023pid", "2307.16895"), ("wang2024acmcp", "2410.13115"), ("kt2024", "2412.19318"),
    ("upocp2026", "2602.03168"), ("bcaci2026", "2604.13253"), ("delaymemory2026", "2609.07251"),
    ("joulani2013delayed", "1306.0686"),
]
CROSSREF = [
    ("gdacp2026", "10.1109/access.2026.3709868"), ("zhang2017beijing", "10.1098/rspa.2017.0457"),
    ("gneiting2007scoring", "10.1198/016214506000001437"), ("kunsch1989jackknife", "10.1214/aos/1176347265"),
    ("vovk2022alrw", "10.1007/978-3-031-06649-8"), ("concas2021lcs", "10.1145/3446005"),
    ("diez2024quant", "10.5194/amt-17-3809-2024"),
]
CROSSREF_QUERY = []
# Peer-reviewed versions of arXiv-cited works (producer review round 1, F1): the published location is read from the
# OpenAlex work record (location with version == publishedVersion), or from the publisher's own BibTeX (JMLR).
OPENALEX_PUBLISHED = [("gibbs2021aci", "W3172668605"), ("zaffran2022agaci", "W4225602389"),
                      ("angelopoulos2023pid", "W7133239795"), ("joulani2013delayed", "W2160262323"),
                      ("kt2024", "W4405902775")]
PUBLISHER_BIB = [("gibbs2024dtaci", "https://www.jmlr.org/papers/v25/22-1218.bib")]
XR_NAMES = {}
SMALL = {"of", "on", "in", "and", "for", "the", "a", "an"}
OPENALEX = [("holm1979", "W2121044470")]
ZENODO = [("senseurcitydata", "17858205"), ("quantdata", "10775692")]
NS = {"a": "http://www.w3.org/2005/Atom", "arxiv": "http://arxiv.org/schemas/atom"}


def get(url):
    for k in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
                return r.read()
        except Exception as e:
            err = e
            time.sleep(3 * (k + 1))
    raise SystemExit(f"FETCH FAIL {url}: {err}")


def tex(s):
    s = re.sub(r"\s+", " ", s).strip()
    for a, b in (("&", r"\&"), ("%", r"\%"), ("_", r"\_"), ("#", r"\#")):
        s = s.replace(a, b)
    return s


def main(pdir):
    raw = os.path.join(pdir, "refs", "raw")
    os.makedirs(raw, exist_ok=True)
    bib = []
    for key, aid in ARXIV:
        b = get(f"http://export.arxiv.org/api/query?id_list={aid}")
        open(os.path.join(raw, f"arxiv_{aid}.xml"), "wb").write(b)
        e = ET.fromstring(b).find("a:entry", NS)
        title = tex(e.find("a:title", NS).text)
        authors = [tex(x.find("a:name", NS).text) for x in e.findall("a:author", NS)]
        year = e.find("a:published", NS).text[:4]
        vid = e.find("a:id", NS).text.rsplit("/", 1)[-1]
        jref = e.find("arxiv:journal_ref", NS)
        doi = e.find("arxiv:doi", NS)
        note = f"arXiv:{vid}" + (f"; {tex(jref.text)}" if jref is not None else "")
        bib.append((key, "misc", {"author": " and ".join(authors), "title": title, "year": year,
                                   "howpublished": f"arXiv preprint {aid}", "note": note,
                                   "doi": doi.text if doi is not None else None,
                                   "url": f"https://arxiv.org/abs/{aid}"}))
        print(f"ARXIV {key} {vid} year={year} n_auth={len(authors)} first={authors[0]} | {title}"
              + (f" | jref={jref.text.strip()}" if jref is not None else ""))
        time.sleep(3.2)

    pos = {k: i for i, (k, _, _) in enumerate(bib)}
    for key, wid in OPENALEX_PUBLISHED:
        b = get(f"https://api.openalex.org/works/{wid}")
        open(os.path.join(raw, f"openalex_pub_{wid}.json"), "wb").write(b)
        w = json.loads(b)
        loc = next(l for l in w["locations"] if l.get("version") == "publishedVersion" and l.get("source"))
        name = loc["source"]["display_name"]
        venue = " ".join(x if (x in SMALL and j) else x[:1].upper() + x[1:] for j, x in enumerate(name.split()))
        bi = w["biblio"]
        old = bib[pos[key]][2]
        f = {"author": old["author"], "title": old["title"], "booktitle": tex(venue), "year": str(w["publication_year"]),
             "volume": bi.get("volume"),
             "pages": f"{bi['first_page']}--{bi['last_page']}" if bi.get("first_page") and bi.get("last_page") else None,
             "doi": (w.get("doi") or "").replace("https://doi.org/", "") if "arxiv" not in (w.get("doi") or "") else None,
             "url": loc.get("landing_page_url"), "note": old["note"]}
        bib[pos[key]] = (key, "inproceedings", f)
        print(f"PUBLISHED {key} {wid} venue={venue} year={w['publication_year']} vol={bi.get('volume')} "
              f"pages={bi.get('first_page')}-{bi.get('last_page')} url={loc.get('landing_page_url')}")
        time.sleep(1)
    for key, url in PUBLISHER_BIB:
        b = get(url)
        open(os.path.join(raw, f"publisher_{key}.bib"), "wb").write(b)
        t = b.decode("utf-8")
        fld = dict((k.lower(), v.strip()) for k, v in re.findall(r"^\s*(\w+)\s*=\s*\{(.*)\},?\s*$", t, re.M))
        old = bib[pos[key]][2]
        f = {"author": old["author"], "title": old["title"], "journal": fld["journal"], "year": fld["year"],
             "volume": fld.get("volume"), "number": fld.get("number"), "pages": fld.get("pages"), "url": fld.get("url"),
             "note": old["note"]}
        bib[pos[key]] = (key, "article", f)
        print(f"PUBLISHED {key} publisher-bib journal={fld['journal']} year={fld['year']} vol={fld.get('volume')} "
              f"no={fld.get('number')} pages={fld.get('pages')}")

    def crossref_entry(key, m):
        typ = m.get("type", "")
        authors = [tex(f"{a.get('given', '')} {a.get('family', '')}".strip()) for a in m.get("author", [])]
        if not authors and m.get("editor"):
            authors = [tex(f"{a.get('given', '')} {a.get('family', '')}".strip()) for a in m["editor"]]
        dp = (m.get("published-print") or m.get("published-online") or m.get("issued"))["date-parts"][0]
        f = {"author": " and ".join(authors), "title": tex(m["title"][0]), "year": str(dp[0]), "doi": m["DOI"]}
        cont = m.get("container-title") or []
        if typ == "journal-article":
            f.update({"journal": tex(cont[0]) if cont else None, "volume": m.get("volume"), "number": m.get("issue"),
                      "pages": (m.get("page") or "").replace("-", "--") or m.get("article-number")})
            kind = "article"
        elif typ in ("book", "monograph", "edited-book"):
            f.update({"publisher": tex(m.get("publisher", ""))})
            kind = "book"
        else:
            f.update({"howpublished": tex(cont[0]) if cont else tex(m.get("publisher", ""))})
            kind = "misc"
        print(f"CROSSREF {key} doi={m['DOI']} type={typ} year={dp[0]} first={authors[0] if authors else '-'} | "
              f"{m['title'][0]} | {cont[0] if cont else ''} vol={m.get('volume')} pages={m.get('page')}")
        return (key, kind, f)

    for key, doi in CROSSREF:
        b = get("https://api.crossref.org/works/" + urllib.parse.quote(doi))
        open(os.path.join(raw, f"crossref_{key}.json"), "wb").write(b)
        msg = json.loads(b)["message"]
        for a in msg.get("author", []):
            if a.get("given") and a.get("family"):
                XR_NAMES[(a["given"].split()[0].lower(), a["family"].lower())] = (a["family"], a["given"])
        bib.append(crossref_entry(key, msg))
    for key, q, tag in CROSSREF_QUERY:
        b = get("https://api.crossref.org/works?rows=5&query.bibliographic=" + urllib.parse.quote(q))
        open(os.path.join(raw, f"crossref_query_{key}.json"), "wb").write(b)
        items = json.loads(b)["message"]["items"]
        hit = next((m for m in items if m.get("title") and m["title"][0].lower().rstrip(".") == q.lower()), None)
        if hit is None:
            print(f"CROSSREF_QUERY {key} NO EXACT TITLE MATCH (top: {[i.get('title') for i in items[:3]]})")
            continue
        bib.append(crossref_entry(key, hit))
    for key, wid in OPENALEX:
        b = get(f"https://api.openalex.org/works/{wid}")
        open(os.path.join(raw, f"openalex_{wid}.json"), "wb").write(b)
        w = json.loads(b)
        bi = w["biblio"]
        authors = [tex(a["author"]["display_name"]) for a in w["authorships"]]
        src = w["primary_location"]["source"]["display_name"]
        bib.append((key, "article", {"author": " and ".join(authors), "title": tex(w["title"]),
                                      "year": str(w["publication_year"]), "journal": tex(src), "volume": bi["volume"],
                                      "number": bi["issue"], "pages": f"{bi['first_page']}--{bi['last_page']}"}))
        print(f"OPENALEX {key} {wid} doi={w.get('doi')} year={w['publication_year']} first={authors[0]} | {w['title']} | "
              f"{src} vol={bi['volume']} pages={bi['first_page']}-{bi['last_page']}")
    for key, rid in ZENODO:
        b = get(f"https://zenodo.org/api/records/{rid}")
        open(os.path.join(raw, f"zenodo_{rid}.json"), "wb").write(b)
        m = json.loads(b)
        md = m["metadata"]
        authors = []
        for c in md.get("creators", []):
            nm = c["name"]
            if nm.count(",") == 1:
                fam, giv = [x.strip() for x in nm.split(",")]
                hit = XR_NAMES.get((fam.split()[0].lower(), giv.lower()))
                if hit:  # 'Family, Given' stored swapped: the swapped pair is a Crossref (given, family)
                    print(f"ZENODO_NAME_FIX {key} '{nm}' -> '{giv}, {fam}' (Crossref author '{hit[1]} {hit[0]}')")
                    nm = f"{giv}, {fam}"
            authors.append(tex(nm))
        lic = (md.get("license") or {}).get("id")
        bib.append((key, "misc", {"author": " and ".join(authors), "title": tex(md["title"]),
                                   "year": md["publication_date"][:4], "howpublished": "Zenodo",
                                   "version": md.get("version"), "doi": m.get("doi"), "note": f"licence: {lic}"}))
        print(f"ZENODO {key} record={rid} doi={m.get('doi')} version={md.get('version')} date={md['publication_date']} "
              f"licence={lic} n_auth={len(authors)} | {md['title']}")
    with open(os.path.join(pdir, "refs", "refs.bib"), "w", encoding="utf-8", newline="\n") as fh:
        for key, kind, f in bib:
            fh.write(f"@{kind}{{{key},\n")
            for k, v in f.items():
                if v:
                    fh.write(f"  {k} = {{{v}}},\n")
            fh.write("}\n\n")
    print(f"refs.bib entries: {len(bib)}")


if __name__ == "__main__":
    main(sys.argv[1])
