# -*- coding: utf-8 -*-
"""H31 P0 core: persistence/memory estimators, online interval methods under delayed labels, and the stream engine.
Implements analysis_plan_P0.json (v1.2; v1.3 only adds the scoreable-hours lock) sections memory_and_ratio, methods,
interval_mechanics, information_timing. No real-data logic here."""
import bisect
import math
from collections import deque

import numpy as np
from scipy.signal import lfilter

ALPHA = 0.10
WINDOW = 720
FACI_GAMMAS = (0.001, 0.002, 0.004, 0.008, 0.016, 0.032, 0.064, 0.128)
FIXED_GRID = (0.001, 0.002, 0.005, 0.01, 0.02, 0.05, 0.1)
G_MIN, G_MAX = 0.001, 0.1
FAMILY_A = (0.005, 0.01, 0.02, 0.05, 0.1)
FAMILY_B = (0, 0.5, 1, 2, 4, 8)
HALF_LIFE = 720


def acf_k(x, k):
    x = np.asarray(x, float)
    z = x - np.nanmean(x)
    return float(np.nansum(z[k:] * z[:-k]) / np.nansum(z * z))


def phi_from_rho(r1, r2):
    phi = r2 / r1 if r1 > 0.05 else r1
    return min(max(phi, 0.01), 0.999)


def l_from_phi(phi):
    return -1.0 / math.log(phi)


def l_hat(x):
    return l_from_phi(phi_from_rho(acf_k(x, 1), acf_k(x, 2)))


def se_log_l_hat(x, rng, B=100, burn=2000):
    x = np.asarray(x, float)
    n = int(np.sum(~np.isnan(x)))
    r1, r2 = acf_k(x, 1), acf_k(x, 2)
    phi = phi_from_rho(r1, r2)
    f = min(max(r1 / phi, 0.01), 1.0)
    noise = math.sqrt((1 - f) / f)
    vals = np.empty(B)
    for b in range(B):
        e = rng.standard_normal(n + burn) * math.sqrt(1 - phi ** 2)
        s = lfilter([1.0], [1.0, -phi], e)[burn:] + noise * rng.standard_normal(n)
        vals[b] = math.log(l_hat(s))
    return float(np.std(vals, ddof=1))


class EWPersistence:
    """Exponentially weighted (half-life 720 h, time-based decay) mean/variance/lag-1,2 autocovariances over ARRIVED values,
    initialised from the tuning-segment estimate with the EW effective weight 1/(1-lambda)."""

    def __init__(self, x_tune, half_life=HALF_LIFE):
        self.lam = 0.5 ** (1.0 / half_life)
        z = np.asarray(x_tune, float)
        m, v = float(np.nanmean(z)), float(np.nanvar(z))
        r1, r2 = acf_k(z, 1), acf_k(z, 2)
        w0 = 1.0 / (1.0 - self.lam)
        self.w, self.sx, self.sxx = w0, w0 * m, w0 * (v + m * m)
        self.w1, self.s1 = w0, w0 * (r1 * v + m * m)
        self.w2, self.s2 = w0, w0 * (r2 * v + m * m)
        self.last = None
        self.prev = (None, None, None, None)

    def add(self, t, x):
        if self.last is not None and t > self.last:
            d = self.lam ** (t - self.last)
            self.w *= d; self.sx *= d; self.sxx *= d
            self.w1 *= d; self.s1 *= d; self.w2 *= d; self.s2 *= d
        self.w += 1.0; self.sx += x; self.sxx += x * x
        t1, x1, t2, x2 = self.prev
        for tp, xp in ((t1, x1), (t2, x2)):
            if tp == t - 1:
                self.w1 += 1.0; self.s1 += x * xp
            elif tp == t - 2:
                self.w2 += 1.0; self.s2 += x * xp
        self.prev = (t, x, t1, x1)
        self.last = t

    def phi(self):
        m = self.sx / self.w
        v = self.sxx / self.w - m * m
        if v <= 0:
            return 0.999
        return phi_from_rho((self.s1 / self.w1 - m * m) / v, (self.s2 / self.w2 - m * m) / v)

    def l_hat(self):
        return l_from_phi(self.phi())


def win_quantile(win, a):
    """numpy method='higher' empirical (1-a) quantile of a sorted list; a<=0 -> max; a>=1 -> 0."""
    n = len(win)
    if n == 0:
        return math.inf
    if a <= 0:
        return win[-1]
    if a >= 1:
        return 0.0
    return win[min(n - 1, math.ceil((1.0 - a) * (n - 1)))]


def beta_of(win, s):
    """sup{beta: s <= Q_{1-beta}(win)} for the 'higher' quantile (DtACI beta_t)."""
    n = len(win)
    if n == 0:
        return 1.0
    j = bisect.bisect_left(win, s)
    if j >= n:
        return 0.0
    if j == 0 or n == 1:
        return 1.0
    return min(1.0, max(0.0, 1.0 - (j - 1) / (n - 1)))


def pinball(beta, theta):
    return ALPHA * (beta - theta) - min(0.0, beta - theta)


class Ctx:
    def __init__(self):
        self.win = []
        self.fifo = deque()
        self.persist = None
        self.delay = 1

    def push(self, s):
        bisect.insort(self.win, s)
        self.fifo.append(s)
        if len(self.fifo) > WINDOW:
            old = self.fifo.popleft()
            del self.win[bisect.bisect_left(self.win, old)]


class SplitCP:
    def __init__(self, q):
        self.q = q

    def issue(self, i, t, ctx):
        return self.q

    def feed(self, i, s, ctx):
        pass

    def drop(self, i):
        pass


class ACI:
    """aci_family: fixed gamma, g_rhat (online r_hat), g_rhat_static, ar1_lookup."""

    def __init__(self, gamma=None, a=None, b=None, r_mult=1.0, r0=None):
        self.alpha = ALPHA
        self.issued = {}
        self.fixed = gamma
        self.a, self.b, self.r_mult = a, b, r_mult
        self.gamma = gamma if gamma is not None else self._target(r0)

    def _target(self, r):
        return min(max(self.a / (1.0 + self.b * r * self.r_mult), G_MIN), G_MAX)

    def issue(self, i, t, ctx):
        if self.fixed is None:
            g = self._target(ctx.delay / ctx.persist.l_hat())
            self.gamma = min(max(g, 0.99 * self.gamma), 1.01 * self.gamma)
        q = win_quantile(ctx.win, self.alpha)
        self.issued[i] = q
        return q

    def feed(self, i, s, ctx):
        q = self.issued.pop(i)
        self.alpha += self.gamma * (ALPHA - (1.0 if s > q else 0.0))

    def drop(self, i):
        self.issued.pop(i, None)


class _Copies:
    """stale (copies=1) or interleaved (copies=delay; copy k handles targets with t mod delay == k)."""

    def __init__(self, copies, make):
        self.copies = copies
        self.st = [make() for _ in range(copies)]
        self.issued = {}

    def drop(self, i):
        self.issued.pop(i, None)


class FACI(_Copies):
    """arXiv 2208.08401v3 Algorithm 2 (DtACI, weighted-average output) on the shared arrived-score window."""

    def __init__(self, copies=1, interval_len=500):
        k = len(FACI_GAMMAS)
        self.g = np.array(FACI_GAMMAS)
        self.sigma = 1.0 / (2 * interval_len)
        self.eta = math.sqrt(3.0 / interval_len) * math.sqrt(
            (math.log(k * interval_len) + 2) / ((1 - ALPHA) ** 2 * ALPHA ** 3))
        super().__init__(copies, lambda: [np.full(k, ALPHA), np.ones(k) / k])

    def issue(self, i, t, ctx):
        c = t % self.copies
        al, w = self.st[c]
        a_out = float(np.dot(w / w.sum(), al))
        qe = [win_quantile(ctx.win, a) for a in al]
        q = win_quantile(ctx.win, a_out)
        self.issued[i] = (c, al.copy(), qe, list(ctx.win))
        return q

    def feed(self, i, s, ctx):
        c, al_i, qe, win_i = self.issued.pop(i)
        al, w = self.st[c]
        beta = beta_of(win_i, s)
        w = w * np.exp(-self.eta * np.array([pinball(beta, a) for a in al_i]))
        W = w.sum()
        w = (1 - self.sigma) * w + self.sigma * W / len(w)
        w = w / w.sum()
        err = np.array([1.0 if s > q else 0.0 for q in qe])
        self.st[c] = [al + self.g * (ALPHA - err), w]


class KT(_Copies):
    """arXiv 2412.19318v1 Algorithm 1 (KT betting) on the radius scaled by `scale`; state [W, beta, s, t]."""

    def __init__(self, scale, copies=1):
        self.scale = max(scale, 1e-12)
        super().__init__(copies, lambda: [1.0, 0.0, 0.0, 0])

    def issue(self, i, t, ctx):
        c = t % self.copies
        s_t = self.st[c][2]
        self.issued[i] = (c, s_t)
        return s_t * self.scale

    def feed(self, i, s, ctx):
        c, s_t = self.issued.pop(i)
        W, beta, _, n = self.st[c]
        g = ALPHA - (1.0 if s / self.scale > s_t else 0.0)
        n += 1
        W = W - g * s_t
        beta = (n / (n + 1.0)) * beta - g / (n + 1.0)
        self.st[c] = [W, beta, beta * W, n]


class UPOCP(_Copies):
    """arXiv 2602.03168v2 Algorithm 1 (universal portfolio) on the scaled radius; state [W, N, t]."""

    def __init__(self, scale, copies=1):
        self.scale = max(scale, 1e-12)
        super().__init__(copies, lambda: [1.0, 0, 0])

    def issue(self, i, t, ctx):
        c = t % self.copies
        W, N, n = self.st[c]
        beta = (N + 0.5) / (n + 1)
        b = W * (beta - ALPHA) / (ALPHA * (1 - ALPHA))
        self.issued[i] = (c, b)
        return max(b, 0.0) * self.scale

    def feed(self, i, s, ctx):
        c, b = self.issued.pop(i)
        W, N, n = self.st[c]
        beta = (N + 0.5) / (n + 1)
        if s / self.scale > b:
            N += 1
            W = W * beta / ALPHA
        else:
            W = W * (1 - beta) / (1 - ALPHA)
        self.st[c] = [W, N, n + 1]


def run_stream(t, s, delay, methods, x_t, x_v, x_tune, warm_scores_t, warm_scores, start_t, end_t=None, arrival_log=None):
    """One (node, delay, label-version) stream.
    t: int hour of each prediction step (sorted); s: score |y - yhat| (NaN if label missing).
    The label/score and the persistence-series value of target hour u become usable for decisions at targets >= u + delay
    (information_timing). x_t/x_v: persistence series (M1 anomaly / M2 calibration residual); x_tune: tuning-segment series on
    the hourly grid (NaN gaps) initialising the online r_hat. warm_scores_*: scores of hours before start_t (model_fit
    segment); they enter the shared window when they arrive, like any other score. Returns dict name -> array of q."""
    ctx = Ctx()
    ctx.delay = delay
    ctx.persist = EWPersistence(x_tune)
    out = {k: np.full(len(t), np.nan) for k in methods}
    idx = [i for i in range(len(t)) if t[i] >= start_t and (end_t is None or t[i] < end_t)]
    arr = [(int(u), float(v), -1) for u, v in zip(warm_scores_t, warm_scores) if u < start_t and not math.isnan(v)]
    arr += [(int(t[i]), float(s[i]), i) for i in idx if not math.isnan(s[i])]
    arr.sort()
    ai = 0
    while ai < len(arr) and arr[ai][0] + delay <= start_t:
        ctx.push(arr[ai][1])
        ai += 1
    xi = int(np.searchsorted(x_t, start_t - delay, side="right"))
    for i in idx:
        ti = int(t[i])
        while xi < len(x_t) and x_t[xi] + delay <= ti:
            ctx.persist.add(int(x_t[xi]), float(x_v[xi]))
            xi += 1
        while ai < len(arr) and arr[ai][0] + delay <= ti:
            u, sj, j = arr[ai]
            ai += 1
            if j >= 0:
                for name, m in methods.items():
                    m.feed(j, sj, ctx)
                    if arrival_log is not None:
                        arrival_log.append((name, ti, u))
            ctx.push(sj)
        for name, m in methods.items():
            out[name][i] = m.issue(i, ti, ctx)
            if math.isnan(s[i]):
                m.drop(i)
    return out


def interval_score(y, yhat, q, alpha=ALPHA):
    qq = np.maximum(q, 0.0)
    lo, hi = yhat - qq, yhat + qq
    return (hi - lo) + (2 / alpha) * (lo - y) * (y < lo) + (2 / alpha) * (y - hi) * (y > hi), (y >= lo) & (y <= hi)
