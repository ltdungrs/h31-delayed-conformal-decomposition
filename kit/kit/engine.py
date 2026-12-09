# -*- coding: utf-8 -*-
"""Delayed-label stream engine (one node, one delay, many methods sharing one information set).
Information timing (identical for every method): the label of target hour u, hence its residual e_u = y_u - yhat_u and its
persistence-series value x_u, is usable for decisions at hours t >= u + delay. Residuals of model_fit hours (in-sample) enter
the shared window when they arrive, exactly like later residuals. Only hours in [score_from, score_to) are scored."""
import math

import numpy as np

import common as C  # noqa: F401
from methods import Ctx

BLOCK_H, BLOCK_OFF = 168, 96


def block_of(t):
    return (np.asarray(t, np.int64) - BLOCK_OFF) // BLOCK_H


def run_cell(t, y, yhat, x, cuts, delay, methods, W, bc_cfg, score_from, score_to, end_t=None, x_prior=None,
             _inject_leak=0):
    """Returns (out, info): out[name] = (lo_abs, hi_abs) arrays over the issued steps; info has the step hours,
    y at those steps and the timing audit. The audit is independent of the arrival logic: every label actually fed to
    the methods is logged with its feed hour, and violations = #(label hour + declared delay > feed hour), computed after the
    loop from the log. _inject_leak = k > 0 makes the arrival logic reveal labels k hours early (used only by the smoke test
    to prove the audit fires)."""
    t_tune = cuts[0]
    e = y - yhat
    ok_pred = ~np.isnan(yhat)
    if x_prior is None:
        x_prior = x[t < t_tune]
    ctx = Ctx(delay, W, x_prior, bc_cfg)
    steps = np.where(ok_pred & (t >= t_tune) & ((t < end_t) if end_t is not None else True))[0]
    lab = np.where(~np.isnan(e))[0]
    lab_t = t[lab]
    warm = lab[lab_t < t_tune]
    arr_idx = np.concatenate([warm, np.intersect1d(lab, steps, assume_unique=True)])
    arr_idx = arr_idx[np.argsort(t[arr_idx], kind="stable")]
    xs = np.where(~np.isnan(x) & (t >= t_tune))[0]
    step_pos = {int(j): k for k, j in enumerate(steps)}
    lo_out = {k: np.full(len(steps), np.nan) for k in methods}
    hi_out = {k: np.full(len(steps), np.nan) for k in methods}
    ai = xi = 0
    rel = delay - _inject_leak
    fed_u, fed_at = [], []
    while ai < len(arr_idx) and t[arr_idx[ai]] + rel <= t_tune:
        ctx.push(float(e[arr_idx[ai]]))
        fed_u.append(int(t[arr_idx[ai]]))
        fed_at.append(int(t_tune))
        ai += 1
    for k, j in enumerate(steps):
        tj = int(t[j])
        ctx.step = k
        while xi < len(xs) and t[xs[xi]] + rel <= tj:
            ctx.persist.add(int(t[xs[xi]]), float(x[xs[xi]]))
            xi += 1
        while ai < len(arr_idx) and t[arr_idx[ai]] + rel <= tj:
            u = arr_idx[ai]
            ai += 1
            ev = float(e[u])
            kk = step_pos.get(int(u))
            if kk is not None:
                for m in methods.values():
                    m.feed(kk, ev, ctx)
            fed_u.append(int(t[u]))
            fed_at.append(tj)
            ctx.push(ev)
        for name, m in methods.items():
            lo, hi = m.issue(k, tj, ctx)
            lo_out[name][k], hi_out[name][k] = lo, hi
            if math.isnan(e[j]):
                m.drop(k)
    ts = t[steps]
    fu, fa = np.asarray(fed_u, np.int64), np.asarray(fed_at, np.int64)
    violations = int(np.sum(fu + delay > fa))
    min_lag = int(np.min(fa - fu)) if len(fu) else None
    out = {k: (yhat[steps] + lo_out[k], yhat[steps] + hi_out[k]) for k in methods}
    info = {"t": ts, "y": y[steps], "yhat": yhat[steps], "violations": violations, "n_fed": len(fu), "min_lag": min_lag,
            "n_steps": len(steps),
            "score_mask": (ts >= score_from) & (ts < score_to) & ~np.isnan(y[steps])}
    return out, info


def score(y, lo, hi, alpha=0.10):
    width = hi - lo
    is_ = width + (2 / alpha) * np.maximum(lo - y, 0) + (2 / alpha) * np.maximum(y - hi, 0)
    cov = (y >= lo) & (y <= hi)
    return width, is_, cov


def block_rows(cell, out, info):
    m = info["score_mask"]
    ts, yy = info["t"][m], info["y"][m]
    blk = block_of(ts)
    ub = np.unique(blk)
    rows = []
    for name, (lo, hi) in out.items():
        w, is_, cov = score(yy, lo[m], hi[m])
        for b in ub:
            k = blk == b
            rows.append((cell, name, int(b), int(k.sum()), int(cov[k].sum()), float(w[k].sum()), float(is_[k].sum())))
    return rows


def segment_summary(out, info):
    m = info["score_mask"]
    yy = info["y"][m]
    res = {}
    for name, (lo, hi) in out.items():
        w, is_, cov = score(yy, lo[m], hi[m])
        res[name] = {"n": int(m.sum()), "n_cov": int(cov.sum()), "sum_is": float(is_.sum()), "sum_w": float(w.sum())}
    return res
