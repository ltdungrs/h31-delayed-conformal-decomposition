# -*- coding: utf-8 -*-
"""Online interval methods under delayed labels. Every method issues, at each step, an interval [yhat + lo, yhat + hi]
(offsets relative to the point forecast) and is fed the signed residual e = y - yhat of a target when its label arrives.
Shared state (arrived-residual window, BC bias, persistence) lives in Ctx; methods never read labels that have not arrived."""
import bisect
import math
from collections import deque

import numpy as np

import common as C  # noqa: F401  (puts vendor/ on sys.path)
from h31core import EWPersistence, pinball, win_quantile

ALPHA = 0.10


def beta_arr(win, s):
    n = len(win)
    if n == 0:
        return 1.0
    j = int(np.searchsorted(win, s, side="left"))
    if j >= n:
        return 0.0
    if j == 0 or n == 1:
        return 1.0
    return min(1.0, max(0.0, 1.0 - (j - 1) / (n - 1)))


def offsets(c, qlo, qhi):
    lo, hi = c - qlo, c + qhi
    if lo > hi:
        lo = hi = 0.5 * (lo + hi)
    return lo, hi


class Ctx:
    def __init__(self, delay, W, x_prior, bc_cfg):
        self.delay = delay
        self.W = W
        self.fifo = deque()
        self.abs_sorted = []
        self.persist = EWPersistence(x_prior)
        self.lam, self.n0, self.k = bc_cfg["lambda"], bc_cfg["n0"], bc_cfg["k_deadzone"]
        self.b, self.b_init = 0.0, False
        self.step = -1
        self._bc_step = None
        self.bc_win, self.bc_shift = None, 0.0
        self.n_arrived = 0

    def push(self, e):
        self.fifo.append(e)
        bisect.insort(self.abs_sorted, abs(e))
        if len(self.fifo) > self.W:
            old = self.fifo.popleft()
            del self.abs_sorted[bisect.bisect_left(self.abs_sorted, abs(old))]
        if not self.b_init and len(self.fifo) >= self.n0:
            self.b, self.b_init = float(np.mean(self.fifo)), True
        elif self.b_init:
            self.b = (1.0 - self.lam) * self.b + self.lam * e
        self.n_arrived += 1

    def bc(self):
        if self._bc_step != self.step:
            arr = np.fromiter(self.fifo, float, len(self.fifo))
            mad = float(np.median(np.abs(arr - np.median(arr)))) if len(arr) else 0.0
            self.bc_shift = self.b if (self.b_init and abs(self.b) > self.k * mad) else 0.0
            self.bc_win = np.sort(np.abs(arr - self.bc_shift))
            self._bc_step = self.step
        return self.bc_win, self.bc_shift

    def window(self, bc):
        if bc:
            return self.bc()
        return self.abs_sorted, 0.0

    def mean_e(self):
        return float(np.mean(self.fifo)) if self.fifo else 0.0

    def max_abs(self):
        return self.abs_sorted[-1] if self.abs_sorted else 0.0


class SplitCP:
    def __init__(self, q):
        self.q = q

    def issue(self, i, t, ctx):
        return -self.q, self.q

    def feed(self, i, e, ctx):
        pass

    def drop(self, i):
        pass


class ACIStep:
    """kind: 'fixed' (gamma), 'gdelay' (gamma = clip(a/(1+b*D))), 'grhat' (gamma_t = clip(a/(1+b*D/L_hat_t)), bounded change)."""

    def __init__(self, kind, bc, g_min, g_max, gamma=None, a=None, b=None, l0=None, delay=None):
        self.kind, self.bc = kind, bc
        self.g_min, self.g_max = g_min, g_max
        self.a, self.b = a, b
        self.alpha = ALPHA
        self.issued = {}
        if kind == "fixed":
            self.gamma = gamma
        elif kind == "gdelay":
            self.gamma = self._clip(a / (1.0 + b * delay))
        else:
            self.gamma = self._clip(a / (1.0 + b * delay / l0))

    def _clip(self, g):
        return min(max(g, self.g_min), self.g_max)

    def issue(self, i, t, ctx):
        if self.kind == "grhat":
            g = self._clip(self.a / (1.0 + self.b * ctx.delay / ctx.persist.l_hat()))
            self.gamma = min(max(g, 0.99 * self.gamma), 1.01 * self.gamma)
        win, c = ctx.window(self.bc)
        q = win_quantile(win, self.alpha)
        lo, hi = offsets(c, q, q)
        self.issued[i] = (lo, hi)
        return lo, hi

    def feed(self, i, e, ctx):
        lo, hi = self.issued.pop(i)
        miss = 1.0 if (e < lo or e > hi) else 0.0
        self.alpha += self.gamma * (ALPHA - miss)

    def drop(self, i):
        self.issued.pop(i, None)


class FACIm:
    """arXiv 2208.08401v3 Algorithm 2 (DtACI, weighted-average output), on the shared window (|e| or BC-corrected).
    sigma = 1/(2|I|); eta per p.9: "η = sqrt(3/500) sqrt((log(k·500)+2) / ((1−α)^2 α^2))" with |I| = interval_len."""

    def __init__(self, gammas, interval_len, copies=1, bc=False):
        k = len(gammas)
        self.g = np.array(gammas, float)
        self.sigma = 1.0 / (2 * interval_len)
        self.eta = math.sqrt(3.0 / interval_len) * math.sqrt(
            (math.log(k * interval_len) + 2) / ((1 - ALPHA) ** 2 * ALPHA ** 2))
        self.copies, self.bc = copies, bc
        self.st = [[np.full(k, ALPHA), np.ones(k) / k] for _ in range(copies)]
        self.issued = {}

    def issue(self, i, t, ctx):
        c_id = t % self.copies
        al, w = self.st[c_id]
        win, c = ctx.window(self.bc)
        win_a = np.asarray(win, float).copy()
        a_out = float(np.dot(w / w.sum(), al))
        qe = np.array([win_quantile(win_a, a) for a in al])
        q = win_quantile(win_a, a_out)
        lo, hi = offsets(c, q, q)
        self.issued[i] = (c_id, al.copy(), qe, win_a, c)
        return lo, hi

    def feed(self, i, e, ctx):
        c_id, al_i, qe, win_i, c = self.issued.pop(i)
        al, w = self.st[c_id]
        s = abs(e - c)
        beta = beta_arr(win_i, s)
        w = w * np.exp(-self.eta * np.array([pinball(beta, a) for a in al_i]))
        Wsum = w.sum()
        w = (1 - self.sigma) * w + self.sigma * Wsum / len(w)
        w = w / w.sum()
        err = (s > qe).astype(float)
        self.st[c_id] = [al + self.g * (ALPHA - err), w]

    def drop(self, i):
        self.issued.pop(i, None)


class KTm:
    """arXiv 2412.19318v1 Algorithm 1 (KT betting). The paper has no delayed feedback; under delay D the kit always runs D
    interleaved copies (copy k = targets with t mod D == k), so each copy sees its label before its next bet and runs the
    paper's recursion exactly. The single-copy ('stale') form is NOT used for D > 1: there the bet s = λ·W_old is settled
    against a newer wealth, W can turn negative and the radius diverges (investor review 2026-11-29, B1)."""

    def __init__(self, scale, copies):
        self.scale = max(scale, 1e-12)
        self.copies = copies
        self.st = [[1.0, 0.0, 0.0, 0] for _ in range(copies)]
        self.issued = {}

    def issue(self, i, t, ctx):
        if self.copies != ctx.delay:
            raise ValueError(f"KTm needs copies == delay (got {self.copies} vs {ctx.delay}); stale form removed in v1.1")
        c_id = t % self.copies
        s_t = self.st[c_id][2]
        self.issued[i] = (c_id, s_t)
        r = s_t * self.scale
        return offsets(0.0, r, r)

    def feed(self, i, e, ctx):
        c_id, s_t = self.issued.pop(i)
        W, beta, _, n = self.st[c_id]
        g = ALPHA - (1.0 if abs(e) / self.scale > s_t else 0.0)
        n += 1
        W = W - g * s_t
        beta = (n / (n + 1.0)) * beta - g / (n + 1.0)
        self.st[c_id] = [W, beta, beta * W, n]

    def drop(self, i):
        self.issued.pop(i, None)


class UPOCPm:
    """arXiv 2602.03168v2 Algorithm 1 (UP-OCP), D interleaved copies under delay D (same reason as KTm); the paper outputs
    the empty set when b_t < 0, scored here as the point forecast (width 0, max(b, 0) * scale)."""

    def __init__(self, scale, copies):
        self.scale = max(scale, 1e-12)
        self.copies = copies
        self.st = [[1.0, 0, 0] for _ in range(copies)]
        self.issued = {}

    def issue(self, i, t, ctx):
        if self.copies != ctx.delay:
            raise ValueError(f"UPOCPm needs copies == delay (got {self.copies} vs {ctx.delay}); stale form removed in v1.1")
        c_id = t % self.copies
        W, N, n = self.st[c_id]
        beta = (N + 0.5) / (n + 1)
        b = W * (beta - ALPHA) / (ALPHA * (1 - ALPHA))
        self.issued[i] = (c_id, b)
        r = max(b, 0.0) * self.scale
        return -r, r

    def feed(self, i, e, ctx):
        c_id, b = self.issued.pop(i)
        W, N, n = self.st[c_id]
        beta = (N + 0.5) / (n + 1)
        if abs(e) / self.scale > b:
            N += 1
            W = W * beta / ALPHA
        else:
            W = W * (1 - beta) / (1 - ALPHA)
        self.st[c_id] = [W, N, n + 1]

    def drop(self, i):
        self.issued.pop(i, None)


class AcMCPApprox:
    """Approximation of AcMCP (arXiv 2410.13115v3 eqs. (2), (3), (11)); see config/study_O1.json methods.acmcp_approx."""

    def __init__(self, k_i, n_steps, eta_mult=0.1, delta=0.01, clip_mult=2.0):
        self.k_i = max(k_i, 1e-12)
        lt = math.log(max(n_steps, 3))
        self.c_sat = (2.0 / math.pi) * (math.ceil(lt * delta) - 1.0 / lt)
        self.eta_mult, self.clip_mult = eta_mult, clip_mult
        self.a_tail = ALPHA / 2
        self.qp = {"lo": 0.0, "hi": 0.0}
        self.integ = {"lo": 0.0, "hi": 0.0}
        self.n = 0
        self.issued = {}

    def _r(self, x):
        tau = self.n + 1
        if tau < 2:
            return 0.0
        arg = x * math.log(tau) / (tau * self.c_sat)
        if abs(arg) >= math.pi / 2:
            return math.copysign(math.inf, x)
        return self.k_i * math.tan(arg)

    def issue(self, i, t, ctx):
        bmax = ctx.max_abs()
        ebar = ctx.mean_e()
        lim = self.clip_mult * bmax
        q_hi = self.qp["hi"] + self._r(self.integ["hi"]) + ebar
        q_lo = self.qp["lo"] + self._r(self.integ["lo"]) - ebar
        q_hi = min(max(q_hi, -lim), lim)
        q_lo = min(max(q_lo, -lim), lim)
        lo, hi = offsets(0.0, q_lo, q_hi)
        self.issued[i] = (lo, hi, bmax)
        return lo, hi

    def feed(self, i, e, ctx):
        lo, hi, bmax = self.issued.pop(i)
        err_hi = 1.0 if e > hi else 0.0
        err_lo = 1.0 if e < lo else 0.0
        eta = self.eta_mult * bmax
        self.qp["hi"] += eta * (err_hi - self.a_tail)
        self.qp["lo"] += eta * (err_lo - self.a_tail)
        self.integ["hi"] += err_hi - self.a_tail
        self.integ["lo"] += err_lo - self.a_tail
        self.n += 1

    def drop(self, i):
        self.issued.pop(i, None)
