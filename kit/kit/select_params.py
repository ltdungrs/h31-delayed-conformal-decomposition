# -*- coding: utf-8 -*-
"""Usage: python -I kit/select_params.py <work_dir> [--workers N] [--only cell_substring]
Pass 1 (tuning segment only, test hours never touched): runs every candidate of config/study_O1.json "selection" on every
locked (node, delay), checkpoints one JSON per cell in <work_dir>/tuning/, then writes <work_dir>/selections.json with the
frozen choices (fixed gamma per dataset x delay, (a,b) for gdelay and grhat from beijing, stale/interleaved variants)."""
import math
import multiprocessing as mp
import os
import sys
import time

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C
import cells as K
from engine import run_cell, segment_summary


def tune_one(args):
    work, ds, node, d = args
    path = os.path.join(work, "tuning", C.cell_id(ds, node, d) + ".json")
    if os.path.exists(path):
        return path, 0.0
    cfg = C.study()
    nd = K.load_node(work, ds, node)
    sp = K.static_params(nd, d)
    meth = K.tuning_candidates(cfg, nd, d, sp, with_g=(ds == "beijing"))
    t0 = time.perf_counter()
    out, info = run_cell(nd["t"], nd["y"], nd[f"yhat_{d}"], nd["x"], nd["cuts"], d, meth, cfg["nominal"]["window_W"],
                         cfg["grids"]["bc"], nd["cuts"][0], nd["cuts"][1], end_t=nd["cuts"][1])
    sec = time.perf_counter() - t0
    res = {"cell": C.cell_id(ds, node, d), "static": sp, "seg": segment_summary(out, info), "violations": info["violations"],
           "n_steps": info["n_steps"], "seconds": sec, "us_per_step_per_method": 1e6 * sec / max(1, info["n_steps"] * len(meth))}
    C.dump_json(res, path)
    return path, sec


def pooled(rows, key, d=None):
    """(pooled coverage, mean normalised IS). Non-finite IS or width in any cell -> normIS = +inf (never selectable by min)."""
    sel = [r for r in rows if d is None or r["d"] == d]
    n = sum(r["seg"][key]["n"] for r in sel)
    c = sum(r["seg"][key]["n_cov"] for r in sel)
    vals = [r["seg"][key]["sum_is"] / r["seg"]["split_cp"]["sum_is"] for r in sel]
    finite = all(math.isfinite(v) for v in vals) and all(math.isfinite(r["seg"][key]["sum_w"]) for r in sel)
    return c / n, (float(np.mean(vals)) if finite else math.inf)


def choose(cfg, work):
    rows = {}
    for f in os.listdir(os.path.join(work, "tuning")):
        if f.endswith(".json"):
            r = C.load_json(os.path.join(work, "tuning", f))
            ds, node, dd = r["cell"].split("__")
            r["ds"], r["d"] = ds, int(dd[1:])
            rows.setdefault(ds, []).append(r)
    g = cfg["grids"]
    sel, log = {}, []
    for ds, rr in rows.items():
        grid = cfg["datasets"][ds]["delay_grid_hours"]
        fg = {}
        for d in grid:
            stats = {gm: pooled(rr, f"fixed:{gm}", d) for gm in g["fixed_grid"]}
            nonfin = [gm for gm, (_, nv) in stats.items() if not math.isfinite(nv)]
            if nonfin:
                log.append(f"FALLBACK non-finite fixed gamma {ds} d={d}: {nonfin} excluded")
            stats = {gm: v for gm, v in stats.items() if math.isfinite(v[1])}
            ok = [gm for gm, (cv, _) in stats.items() if abs(cv - 0.9) <= 0.02]
            if ok:
                fg[str(d)] = min(ok, key=lambda gm: stats[gm][1])
            else:
                fg[str(d)] = min(stats, key=lambda gm: abs(stats[gm][0] - 0.9))
                log.append(f"FALLBACK fixed_gamma {ds} d={d}")
        scores = {v: pooled(rr, f"faci:{v}")[1] for v in ("stale", "inter")}
        if not any(math.isfinite(x) for x in scores.values()):
            raise SystemExit(f"ABORT: both faci variants non-finite on {ds} tuning - stop and report")
        for v, x in scores.items():
            if not math.isfinite(x):
                log.append(f"FALLBACK non-finite faci:{v} on {ds} excluded")
        sel[ds] = {"fixed_gamma": fg, "variant": {"faci": min(scores, key=scores.get), "kt": "inter", "upocp": "inter"}}
        for m in ("kt", "upocp"):
            if not math.isfinite(pooled(rr, f"{m}:inter")[1]):
                log.append(f"WARNING non-finite {m}:inter on {ds} tuning (no alternative variant; reported, not selected away)")
    bj = rows["beijing"]
    grid = cfg["datasets"]["beijing"]["delay_grid_hours"]
    sel["g_pair"] = {}
    for kind in ("gdelay", "grhat"):
        pairs = [(a, b) for a in g["family_a"] for b in g["family_b"]]
        fin = [p for p in pairs if math.isfinite(pooled(bj, f"{kind}:{p[0]}:{p[1]}")[1])]
        if len(fin) < len(pairs):
            log.append(f"FALLBACK non-finite g pairs {kind}: {sorted(set(pairs) - set(fin))} excluded")
        pairs = fin
        cov = {p: [pooled(bj, f"{kind}:{p[0]}:{p[1]}", d)[0] for d in grid] for p in pairs}
        ok = [p for p in pairs if all(abs(c - 0.9) <= 0.01 for c in cov[p])]
        if ok:
            sel["g_pair"][kind] = list(min(ok, key=lambda p: pooled(bj, f"{kind}:{p[0]}:{p[1]}")[1]))
        else:
            sel["g_pair"][kind] = list(min(pairs, key=lambda p: max(abs(c - 0.9) for c in cov[p])))
            log.append(f"FALLBACK g_pair {kind}")
    sel["log"] = log
    sel["n_tuning_cells"] = {ds: len(rr) for ds, rr in rows.items()}
    sel["timing_violations"] = int(sum(r["violations"] for rr in rows.values() for r in rr))
    return sel


def main(work, workers=1, only=None):
    cfg = C.study()
    ok, got, want = C.prereg_ok()
    if not ok:
        raise SystemExit(f"ABORT: PREREG_O1.txt sha256 {got} != {want}")
    os.makedirs(os.path.join(work, "tuning"), exist_ok=True)
    todo = [(work, ds, n, d) for ds, n, d in K.all_cells(cfg, work) if not only or only in C.cell_id(ds, n, d)]
    t0 = time.time()
    if workers > 1:
        with mp.Pool(workers) as pool:
            for i, (p, s) in enumerate(pool.imap_unordered(tune_one, todo), 1):
                print(f"[{i}/{len(todo)}] {os.path.basename(p)} {s:.1f}s", flush=True)
    else:
        for i, a in enumerate(todo, 1):
            p, s = tune_one(a)
            print(f"[{i}/{len(todo)}] {os.path.basename(p)} {s:.1f}s", flush=True)
    if only:
        print("partial tuning run (--only); selections.json not written")
        return 0
    sel = choose(cfg, work)
    C.dump_json(sel, os.path.join(work, "selections.json"))
    print("selections.json written:", {k: v for k, v in sel.items() if k in ("g_pair", "log", "timing_violations")})
    print(f"total {time.time() - t0:.0f} s")
    return 0


if __name__ == "__main__":
    a = sys.argv
    w = int(a[a.index("--workers") + 1]) if "--workers" in a else 1
    o = a[a.index("--only") + 1] if "--only" in a else None
    sys.exit(main(a[1], w, o))
