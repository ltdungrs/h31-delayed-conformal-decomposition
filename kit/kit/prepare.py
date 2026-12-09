# -*- coding: utf-8 -*-
"""Usage: python -I kit/prepare.py <data_dir> <work_dir> [dataset ...]
Builds the hourly node series of every locked eligible node with the frozen P0 loaders (vendor/h31data.py, h31models.py,
p01_quant.py), fits the frozen ridge point models on the model_fit segment, asserts that the scoreable test hours of every
(node, delay) equal the node lock exactly, and writes <work_dir>/prepared/<dataset>/<node>.npz + prepared_manifest.json."""
import os
import sys
import time

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C
import h31data


def build(name, data_dir, grid):
    locked = C.locked_nodes(name)
    if name == "beijing":
        nodes = [h31data.m1_node(r, grid) for r in h31data.beijing(data_dir) if r["id"] in locked]
    elif name == "senseurcity":
        nodes = [h31data.m2_node(r, grid) for r in h31data.senseurcity(data_dir, sorted(locked))]
    elif name == "quant":
        nodes = [h31data.m2_node(r, grid) for r in h31data.quant(data_dir, sorted(locked), lock_nodes=locked)]
    else:
        raise SystemExit(f"unknown dataset {name}")
    got = sorted(n["id"] for n in nodes)
    if got != sorted(locked):
        raise SystemExit(f"FAIL {name}: built nodes {got} != lock {sorted(locked)}")
    mism = [(n["id"], d, n["scoreable"][d], locked[n["id"]]["scoreable_test_hours"][str(d)])
            for n in nodes for d in grid if n["scoreable"][d] != locked[n["id"]]["scoreable_test_hours"][str(d)]]
    if mism:
        raise SystemExit(f"FAIL {name}: scoreable hours != lock for {len(mism)} (node, delay): {mism[:5]}")
    return nodes


def main(data_dir, work_dir, names):
    cfg = C.study()
    names = names or list(cfg["datasets"])
    out_root = os.path.join(work_dir, "prepared")
    man_path = os.path.join(work_dir, "prepared_manifest.json")
    man = C.load_json(man_path) if os.path.exists(man_path) else {}
    for name in names:
        t0 = time.time()
        grid = cfg["datasets"][name]["delay_grid_hours"]
        nodes = build(name, data_dir, grid)
        os.makedirs(os.path.join(out_root, name), exist_ok=True)
        entry = {}
        for nd in nodes:
            arrays = {"t": nd["t"].astype(np.int64), "y": nd["y"], "x": nd["x"],
                      "cuts": np.array(nd["cuts"], dtype=np.int64), "grid": np.array(grid, dtype=np.int64)}
            for d in grid:
                arrays[f"yhat_{d}"] = nd["yhat_by_delay"][d]
            p = os.path.join(out_root, name, nd["id"] + ".npz")
            np.savez(p + ".tmp.npz", **arrays)
            os.replace(p + ".tmp.npz", p)
            entry[nd["id"]] = {"sha256": C.sha256_file(p, False), "cluster": nd["cluster"],
                               "scoreable": {str(d): int(nd["scoreable"][d]) for d in grid}}
        man[name] = {"nodes": entry, "n_nodes": len(entry), "lock_match": True, "seconds": round(time.time() - t0, 1)}
        C.dump_json(man, man_path)
        print(f"PASS {name}: {len(entry)} nodes, scoreable hours == lock for all {len(entry) * len(grid)} (node, delay), "
              f"{time.time() - t0:.0f} s", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2], sys.argv[3:]))
