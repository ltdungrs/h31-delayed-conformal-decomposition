# -*- coding: utf-8 -*-
"""H31 P0 point models and per-node series: time split, ridge (5-fold blocked CV inside model_fit), climatology anomaly (M1),
M1 h-step forecasting design and M2 calibration design. Input = an hourly frame per node (index = integer hour, NaN = missing)."""
import math

import numpy as np

RIDGE_GRID = tuple(10.0 ** k for k in np.arange(-3, 4.01, 0.5))
SEGMENTS = {"model_fit": (0.0, 0.4), "tuning": (0.4, 0.6), "test": (0.6, 1.0)}


def split_hours(hours_valid):
    """Cut hours on the node's own valid-target time axis (fractions of valid hours, chronological).
    Returns (t_tune, t_test, t_end): fit = [first, t_tune), tuning = [t_tune, t_test), test = [t_test, t_end]."""
    h = np.sort(np.asarray(hours_valid, dtype=np.int64))
    n = len(h)
    return int(h[int(math.floor(0.4 * n))]), int(h[int(math.floor(0.6 * n))]), int(h[-1])


def completeness(hours_valid):
    h = np.sort(np.asarray(hours_valid, dtype=np.int64))
    t_tune, t_test, t_end = split_hours(h)
    fit = int(np.sum(h < t_tune))
    test = int(np.sum(h >= t_test))
    span = t_end - t_test + 1
    return {"fit_hours_valid": fit, "test_hours_valid": test, "test_span_hours": int(span),
            "eligible": bool(test >= 0.7 * span and test >= 2000 and fit >= 2000), "cuts": (t_tune, t_test, t_end)}


class Ridge:
    def fit(self, X, y, folds=5):
        self.mu, self.sd = X.mean(0), X.std(0)
        self.sd[self.sd == 0] = 1.0
        Z = (X - self.mu) / self.sd
        n = len(y)
        edges = np.linspace(0, n, folds + 1).astype(int)
        best = None
        for lam in RIDGE_GRID:
            err = 0.0
            for k in range(folds):
                te = np.zeros(n, bool)
                te[edges[k]:edges[k + 1]] = True
                w, b = self._solve(Z[~te], y[~te], lam)
                err += float(np.sum((Z[te] @ w + b - y[te]) ** 2))
            if best is None or err < best[0]:
                best = (err, lam)
        self.lam = best[1]
        self.w, self.b = self._solve(Z, y, self.lam)
        return self

    @staticmethod
    def _solve(Z, y, lam):
        ym = y.mean()
        zm = Z.mean(0)
        Zc = Z - zm
        w = np.linalg.solve(Zc.T @ Zc + lam * np.eye(Z.shape[1]), Zc.T @ (y - ym))
        return w, ym - zm @ w

    def predict(self, X):
        return ((X - self.mu) / self.sd) @ self.w + self.b


def climatology_anomaly(hours, y, hour_of_day, month, fit_mask, min_cell=20):
    """a_s = y_s - clim(hour_of_day, month); clim from model_fit only; cells with < min_cell values use the hour-of-day mean."""
    clim = np.full((24, 13), np.nan)
    hod = np.full(24, np.nan)
    ok = fit_mask & ~np.isnan(y)
    for hh in range(24):
        sel = ok & (hour_of_day == hh)
        hod[hh] = np.mean(y[sel]) if sel.any() else np.nan
        for mm in range(1, 13):
            s2 = sel & (month == mm)
            clim[hh, mm] = np.mean(y[s2]) if s2.sum() >= min_cell else hod[hh]
    return y - clim[hour_of_day, month]


def m1_design(y, met, h, n_lags=24):
    """Rows indexed by TARGET hour t (grid position); features observed at origin o = t - h: y_o..y_{o-n_lags+1} and met_o.
    y, met on a contiguous hourly grid (NaN = missing). Returns X (n x p) with NaN rows where any feature is missing."""
    n = len(y)
    cols = []
    for k in range(n_lags):
        c = np.full(n, np.nan)
        c[h + k:] = y[:n - h - k]
        cols.append(c)
    for j in range(met.shape[1]):
        c = np.full(n, np.nan)
        c[h:] = met[:n - h, j]
        cols.append(c)
    return np.column_stack(cols)


def fit_predict(X, y, fit_mask):
    feat_ok = ~np.isnan(X).any(1)
    tr = fit_mask & feat_ok & ~np.isnan(y)
    model = Ridge().fit(X[tr], y[tr])
    yhat = np.full(len(y), np.nan)
    yhat[feat_ok] = model.predict(X[feat_ok])
    return yhat, model


def scoreable(y, X, test_mask):
    """G4: hours of the test segment with a valid target AND every feature the point model needs (no model, no score)."""
    return int(np.sum(test_mask & ~np.isnan(y) & ~np.isnan(X).any(1)))
