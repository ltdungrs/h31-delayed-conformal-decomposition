# -*- coding: utf-8 -*-
"""Usage: python -I kit/run_matrix.py <work_dir> [--workers N] [--only cell_substring]
Pass 2 (test segment): for every locked (dataset, node, delay) runs the 12 methods of config/study_O1.json in ONE stream
pass with the frozen selections, writes <work_dir>/cells/<cell>.csv (one row per method x 168 h block) and a done marker
<cell>.done.json carrying the CSV sha256. Resumable and idempotent: a cell whose marker and CSV hash agree is skipped;
a cell interrupted mid-way has no marker and is recomputed from scratch."""
import multiprocessing as mp
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C
import cells as K
from engine import block_rows, run_cell

HEADER = "cell,method,block,n_hours,n_cov,sum_width,sum_is\n"


def cell_done(work, cid):
    mk = os.path.join(work, "cells", cid + ".done.json")
    csv = os.path.join(work, "cells", cid + ".csv")
    if not (os.path.exists(mk) and os.path.exists(csv)):
        return False
    return C.load_json(mk)["sha256"] == C.sha256_file(csv, True)


def compute_cell(work, ds, node, d, sel, cfg):
    nd = K.load_node(work, ds, node)
    sp = K.static_params(nd, d)
    meth = K.full_methods(cfg, nd, d, sel, sp)
    t0 = time.perf_counter()
    out, info = run_cell(nd["t"], nd["y"], nd[f"yhat_{d}"], nd["x"], nd["cuts"], d, meth, cfg["nominal"]["window_W"],
                         cfg["grids"]["bc"], nd["cuts"][1], 10 ** 12)
    sec = time.perf_counter() - t0
    cid = C.cell_id(ds, node, d)
    rows = block_rows(cid, out, info)
    text = HEADER + "".join(f"{a},{b},{c},{n},{v},{w!r},{s!r}\n" for a, b, c, n, v, w, s in rows)
    nonfinite = sum(1 for r in rows if not (abs(r[5]) < float("inf") and abs(r[6]) < float("inf")))
    meta = {"cell": cid, "static": sp, "n_rows": len(rows), "n_steps": info["n_steps"], "n_fed": info["n_fed"],
            "violations": info["violations"], "nonfinite_rows": nonfinite, "seconds": sec,
            "scored_hours": int(info["score_mask"].sum()), "methods": list(meth)}
    return text, meta


def run_one(args):
    work, ds, node, d = args
    cid = C.cell_id(ds, node, d)
    if cell_done(work, cid):
        return cid, "skip", 0.0
    cfg = C.study()
    sel = C.load_json(os.path.join(work, "selections.json"))
    text, meta = compute_cell(work, ds, node, d, sel, cfg)
    csv = os.path.join(work, "cells", cid + ".csv")
    with open(csv + ".tmp", "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    os.replace(csv + ".tmp", csv)
    meta["sha256"] = C.sha256_file(csv, True)
    C.dump_json(meta, os.path.join(work, "cells", cid + ".done.json"))
    return cid, "done", meta["seconds"]


def main(work, workers=1, only=None):
    ok, got, want = C.prereg_ok()
    if not ok:
        raise SystemExit(f"ABORT: PREREG_O1.txt sha256 {got} != {want}")
    if not os.path.exists(os.path.join(work, "selections.json")):
        raise SystemExit("ABORT: run kit/select_params.py first (selections.json missing)")
    cfg = C.study()
    os.makedirs(os.path.join(work, "cells"), exist_ok=True)
    todo = [(work, ds, n, d) for ds, n, d in K.all_cells(cfg, work) if not only or only in C.cell_id(ds, n, d)]
    t0 = time.time()
    pool = mp.Pool(workers) if workers > 1 else None
    try:
        it = pool.imap_unordered(run_one, todo) if pool else map(run_one, todo)
        for i, (cid, st, s) in enumerate(it, 1):
            el = time.time() - t0
            print(f"[{i}/{len(todo)}] {st} {cid} {s:.1f}s  elapsed {el / 3600:.2f} h", flush=True)
    finally:
        if pool:
            pool.close()
            pool.join()
    print("matrix complete" if all(cell_done(work, C.cell_id(ds, n, d)) for _, ds, n, d in todo) else "INCOMPLETE")
    return 0


if __name__ == "__main__":
    a = sys.argv
    w = int(a[a.index("--workers") + 1]) if "--workers" in a else 1
    o = a[a.index("--only") + 1] if "--only" in a else None
    sys.exit(main(a[1], w, o))
