# -*- coding: utf-8 -*-
import math
import os

import numpy as np

import common as C
from h31core import l_hat
from methods import ACIStep, AcMCPApprox, FACIm, KTm, SplitCP, UPOCPm

METHODS_FULL = ["split_cp", "aci_fixed", "aci_gdelay", "aci_grhat", "faci", "kt", "upocp", "acmcp_approx",
                "bc_aci_fixed", "bc_aci_gdelay", "bc_aci_grhat", "bc_faci"]


def load_node(work, dataset, node):
    z = np.load(os.path.join(work, "prepared", dataset, node + ".npz"))
    nd = {k: z[k] for k in z.files}
    nd["cuts"] = tuple(int(v) for v in nd["cuts"])
    nd["id"], nd["dataset"] = node, dataset
    return nd


def residuals(nd, d):
    return nd["y"] - nd[f"yhat_{d}"]


def tuning_abs(nd, d):
    t = nd["t"]
    e = residuals(nd, d)
    m = (t >= nd["cuts"][0]) & (t < nd["cuts"][1]) & ~np.isnan(e)
    return np.abs(e[m])


def split_q(v):
    v = np.sort(v)
    n = len(v)
    return float(v[min(n - 1, math.ceil((n + 1) * 0.9) - 1)])


def static_params(nd, d):
    s = tuning_abs(nd, d)
    e = residuals(nd, d)
    fit = (nd["t"] < nd["cuts"][0]) & ~np.isnan(e)
    xf = nd["x"][nd["t"] < nd["cuts"][0]]
    return {"q_split": split_q(s), "scale": max(float(np.median(s)), 1e-12),
            "k_i": float(np.max(np.abs(e[fit]))), "l0": float(l_hat(xf))}


def n_steps(nd, d):
    return int(np.sum(~np.isnan(nd[f"yhat_{d}"]) & (nd["t"] >= nd["cuts"][0])))


def tuning_candidates(cfg, nd, d, sp, with_g):
    g = cfg["grids"]
    m = {"split_cp": SplitCP(sp["q_split"])}
    for gm in g["fixed_grid"]:
        m[f"fixed:{gm}"] = ACIStep("fixed", False, g["g_min"], g["g_max"], gamma=gm)
    if with_g:
        for a in g["family_a"]:
            for b in g["family_b"]:
                m[f"gdelay:{a}:{b}"] = ACIStep("gdelay", False, g["g_min"], g["g_max"], a=a, b=b, delay=d)
                m[f"grhat:{a}:{b}"] = ACIStep("grhat", False, g["g_min"], g["g_max"], a=a, b=b, l0=sp["l0"], delay=d)
    for var, c in (("stale", 1), ("inter", d)):
        m[f"faci:{var}"] = FACIm(g["faci_gammas"], g["faci_interval_len"], copies=c)
    m["kt:inter"] = KTm(sp["scale"], d)
    m["upocp:inter"] = UPOCPm(sp["scale"], d)
    return m


def full_methods(cfg, nd, d, sel, sp):
    g = cfg["grids"]
    ds = nd["dataset"]
    gam = sel[ds]["fixed_gamma"][str(d)]
    ad, bd = sel["g_pair"]["gdelay"]
    ar, br = sel["g_pair"]["grhat"]
    cop = {"faci": 1 if sel[ds]["variant"]["faci"] == "stale" else d, "kt": d, "upocp": d}
    lo, hi = g["g_min"], g["g_max"]
    return {
        "split_cp": SplitCP(sp["q_split"]),
        "aci_fixed": ACIStep("fixed", False, lo, hi, gamma=gam),
        "aci_gdelay": ACIStep("gdelay", False, lo, hi, a=ad, b=bd, delay=d),
        "aci_grhat": ACIStep("grhat", False, lo, hi, a=ar, b=br, l0=sp["l0"], delay=d),
        "faci": FACIm(g["faci_gammas"], g["faci_interval_len"], copies=cop["faci"]),
        "kt": KTm(sp["scale"], cop["kt"]),
        "upocp": UPOCPm(sp["scale"], cop["upocp"]),
        "acmcp_approx": AcMCPApprox(sp["k_i"], n_steps(nd, d), g["acmcp"]["eta_mult"], g["acmcp"]["delta"],
                                    g["acmcp"]["clip_mult"]),
        "bc_aci_fixed": ACIStep("fixed", True, lo, hi, gamma=gam),
        "bc_aci_gdelay": ACIStep("gdelay", True, lo, hi, a=ad, b=bd, delay=d),
        "bc_aci_grhat": ACIStep("grhat", True, lo, hi, a=ar, b=br, l0=sp["l0"], delay=d),
        "bc_faci": FACIm(g["faci_gammas"], g["faci_interval_len"], copies=cop["faci"], bc=True),
    }


def all_cells(cfg, work, datasets=None):
    man = C.load_json(os.path.join(work, "prepared_manifest.json"))
    out = []
    for ds in (datasets or list(cfg["datasets"])):
        for node in sorted(man[ds]["nodes"]):
            for d in cfg["datasets"][ds]["delay_grid_hours"]:
                out.append((ds, node, int(d)))
    return out
