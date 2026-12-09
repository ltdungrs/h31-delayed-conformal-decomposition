# -*- coding: utf-8 -*-
"""Usage: python -I kit/smoke_test.py <out_dir>
Synthetic streams with closed-form or analytically bounded answers (no real data). Expected values were derived by
evidence/mentor_runbook_2026-11-29/smoke_expected.py (H31 repo). Writes <out_dir>/smoke_report.json; exit 0 iff all PASS."""
import hashlib
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C
from engine import run_cell
from h31core import l_hat
from methods import ACIStep, AcMCPApprox, FACIm, KTm, SplitCP, UPOCPm

Z95 = 1.6448536269514722
BC = {"lambda": 0.05, "n0": 50, "k_deadzone": 0.5}
W = 720


def stream(e, delay, methods, x=None, bc=BC):
    n = len(e)
    t = np.arange(n, dtype=np.int64)
    cuts = (2000, 4000, n - 1)
    return run_cell(t, e.copy(), np.zeros(n), (e if x is None else x), cuts, delay, methods, W, bc, cuts[1], 10 ** 12)


def cov_width(out, info, name):
    m = info["score_mask"]
    lo, hi = out[name]
    y = info["y"][m]
    return float(np.mean((y >= lo[m]) & (y <= hi[m]))), float(np.mean(hi[m] - lo[m]))


class TimeSpy:
    def __init__(self, t0):
        self.t0, self.seen, self.bad, self.cur = t0, [], 0, t0

    def issue(self, i, t, ctx):
        self.cur = t
        return -1.0, 1.0

    def feed(self, i, e, ctx):
        label_t = self.t0 + i
        if label_t + ctx.delay > self.cur + 1:
            self.bad += 1
        self.seen.append(label_t)

    def drop(self, i):
        pass


def paper_reference(z, d, scale):
    """Independent per-copy implementation written from the two papers' pseudocode (no delay inside a copy).
    Returns arrays indexed by hour t: KT radius max(s_t, 0) * scale and UP-OCP radius max(b_t, 0) * scale for hours >= 2000."""
    n = len(z)
    kt = np.full(n, np.nan)
    up = np.full(n, np.nan)
    a = 0.10
    for k in range(d):
        hours = [h for h in range(2000, n) if h % d == k]
        W, lam, s, tcount = 1.0, 0.0, 0.0, 0
        Wu, N = 1.0, 0
        for h in hours:
            kt[h] = max(s, 0.0) * scale
            tu = tcount + 1
            lam_u = (N + 0.5) / tu
            b = Wu * (lam_u - a) / (a * (1 - a))
            up[h] = max(b, 0.0) * scale
            S = abs(z[h]) / scale
            g = a - (1.0 if S > s else 0.0)
            W = W - g * s
            tcount += 1
            lam = (tcount / (tcount + 1.0)) * lam - g / (tcount + 1.0)
            s = lam * W
            if S > b:
                N += 1
                Wu = Wu * lam_u / a
            else:
                Wu = Wu * (1 - lam_u) / (1 - a)
    return kt, up


def main(out_dir):
    os.makedirs(out_dir, exist_ok=True)
    cfg = C.study()
    rng = np.random.default_rng(np.random.SeedSequence(cfg["seeds"]["master_seed"]).spawn(3)[2])
    rep = []
    info_rows = []

    def check(name, value, lo, hi, note):
        ok = (lo <= value <= hi) if not isinstance(value, bool) else value
        rep.append({"test": name, "value": value, "expected": [lo, hi], "PASS": bool(ok), "note": note})
        print(f"{'PASS' if ok else 'FAIL'}  {name}: {value} expected [{lo}, {hi}]  {note}", flush=True)

    n = 104000
    z = rng.standard_normal(n)
    out, info = stream(z, 1, {"split": SplitCP(Z95)})
    c, w = cov_width(out, info, "split")
    check("T1 split CP coverage, iid N(0,1), q = z_0.95", c, 0.9 - 0.002846, 0.9 + 0.002846, "closed form 0.90, 3-sigma band")
    check("T1b split CP width", w, 2 * Z95 - 1e-9, 2 * Z95 + 1e-9, "exact 2*z_0.95")

    zmax = float(np.max(np.abs(z)))
    wmax = 10.0 * 2 * Z95
    for d in (1, 24, 168):
        m = {"aci": ACIStep("fixed", False, 0.001, 0.1, gamma=0.005),
             "faci": FACIm(cfg["grids"]["faci_gammas"], 500, copies=1),
             "kt": KTm(0.6745, d), "up": UPOCPm(0.6745, d),
             "acmcp": AcMCPApprox(float(np.max(np.abs(z[:2000]))), n - 2000)}
        out, info = stream(z, d, m)
        for k in m:
            c, w = cov_width(out, info, k)
            lo, hi = out[k]
            fin = bool(np.all(np.isfinite(lo)) and np.all(np.isfinite(hi)))
            check(f"T2w {k} widths finite and mean width <= {wmax:.2f}, delay {d}", fin and 0.0 <= w <= wmax, None, None,
                  f"mean width {w}; bound = 10 x 2 z_0.95 (sanity, not a closed form)")
            gated = k in ("aci", "faci", "acmcp") or d == 1
            if gated:
                band = 0.01 if k == "aci" else 0.02
                check(f"T2 {k} long-run coverage iid, delay {d}", c, 0.9 - band, 0.9 + band, "acceptance band (asymptotic 0.90)")
            else:
                info_rows.append({"test": f"INFO {k} coverage delay {d} (interleaved copies; not gated)", "value": c})
                print(f"INFO  {k} coverage delay {d} = {c:.4f} (D interleaved copies, ~{(n - 2000) // d} rounds each; not gated)")
        check(f"T2 timing violations delay {d}", info["violations"] == 0 and info["min_lag"] >= d, None, None,
              f"violations {info['violations']}, min feed lag {info['min_lag']} >= {d}")

    zz = z[:30000]
    out, info = stream(zz, 24, {"kt": KTm(0.6745, 24), "up": UPOCPm(0.6745, 24)})
    ref_kt, ref_up = paper_reference(zz, 24, 0.6745)
    tt = info["t"]
    ok_kt = np.allclose(out["kt"][1] - 0.0, ref_kt[tt], rtol=1e-12, atol=1e-12)
    ok_up = np.allclose(out["up"][1], ref_up[tt], rtol=1e-12, atol=1e-12)
    check("T2c KT under delay 24 == 24 independent copies of arXiv 2412.19318 Alg. 1 (re-implemented from the paper)", bool(ok_kt),
          None, None, "allclose 1e-12")
    check("T2c UP-OCP under delay 24 == 24 independent copies of arXiv 2602.03168 Alg. 1 (re-implemented from the paper)",
          bool(ok_up), None, None, "allclose 1e-12")

    e = 5.0 + z[:54000]
    m = {"aci": ACIStep("fixed", False, 0.001, 0.1, gamma=0.005), "bc": ACIStep("fixed", True, 0.001, 0.1, gamma=0.005)}
    out, info = stream(e, 24, m)
    c1, w1 = cov_width(out, info, "aci")
    c2, w2 = cov_width(out, info, "bc")
    check("T3 plain ACI width, e = 5 + Z", w1, 12.0, 13.1, "~ 2*(5 + z_0.90) = 12.563")
    check("T3 BC-ACI width, e = 5 + Z", w2, 3.1, 3.6, "~ 2*z_0.95*sqrt(1 + lambda/(2-lambda)) = 3.332")
    check("T3 BC-ACI coverage", c2, 0.89, 0.91, "0.90 +/- 0.01")

    base = {"fix": ACIStep("fixed", False, 0.001, 0.1, gamma=0.01),
            "gd": ACIStep("gdelay", False, 0.001, 0.1, a=0.01, b=0.0, delay=24),
            "gr": ACIStep("grhat", False, 0.001, 0.1, a=0.01, b=0.0, l0=5.0, delay=24),
            "bcoff": ACIStep("fixed", True, 0.001, 0.1, gamma=0.01)}
    out, info = stream(z[:30000], 24, base, bc={"lambda": 0.05, "n0": 50, "k_deadzone": 1e12})
    same = all(np.array_equal(out["fix"][j], out[k][j]) for k in ("gd", "gr", "bcoff") for j in (0, 1))
    check("T5 identities: gdelay(b=0) == grhat(b=0) == BC(dead-zone inf) == fixed", same, None, None, "bitwise equal arrays")

    spy = TimeSpy(2000)
    t = np.arange(30000, dtype=np.int64)
    out, info = run_cell(t, z[:30000].copy(), np.zeros(30000), z[:30000], (2000, 4000, 29999), 72, {"spy": spy}, W, BC,
                         4000, 10 ** 12)
    check("T6 information timing (spy, delay 72): labels fed before t >= u + delay", spy.bad == 0 and len(spy.seen) > 0,
          None, None, f"violations {spy.bad}, labels fed {len(spy.seen)}")
    _, leak = run_cell(t, z[:30000].copy(), np.zeros(30000), z[:30000], (2000, 4000, 29999), 72,
                       {"aci": ACIStep("fixed", False, 0.001, 0.1, gamma=0.005)}, W, BC, 4000, 10 ** 12, _inject_leak=1)
    check("T6b audit fires when 1 h of leakage is injected (delay 72)", leak["violations"] > 0, None, None,
          f"violations {leak['violations']} (must be > 0), min lag {leak['min_lag']}")

    phi = 0.9
    ar = np.empty(200000)
    ar[0] = 0.0
    eps = rng.standard_normal(200000) * math.sqrt(1 - phi ** 2)
    for i in range(1, 200000):
        ar[i] = phi * ar[i - 1] + eps[i]
    L = l_hat(ar + 0.3 * rng.standard_normal(200000))
    check("T7 L_hat recovery, AR(1) phi=0.9 + white noise sd 0.3", L, 9.0167, 9.9658, "L = 9.4912 +/- 5 %")

    digests = []
    for _ in range(2):
        out, _ = stream(e[:20000], 24, {"bc": ACIStep("fixed", True, 0.001, 0.1, gamma=0.005),
                                        "f": FACIm(cfg["grids"]["faci_gammas"], 500, copies=24, bc=True)})
        h = hashlib.sha256()
        for k in sorted(out):
            h.update(out[k][0].tobytes())
            h.update(out[k][1].tobytes())
        digests.append(h.hexdigest())
    check("T8 determinism (two identical runs)", digests[0] == digests[1], None, None, digests[0][:16])

    all_ok = all(r["PASS"] for r in rep)
    C.dump_json({"tests": rep, "info": info_rows, "all_pass": all_ok, "n_tests": len(rep)}, os.path.join(out_dir, "smoke_report.json"))
    print(f"{'SMOKE TEST ALL PASS' if all_ok else 'SMOKE TEST FAILED'} ({sum(r['PASS'] for r in rep)}/{len(rep)})")
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
