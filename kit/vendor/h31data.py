# -*- coding: utf-8 -*-
"""H31 P0 real-data loaders (plan v1.4 features_and_scoreability). Each returns hourly node series on a contiguous int-hour
grid (hours since 1970-01-01 of the dataset's own clock); NaN = missing / invalid. Hourly aggregation of sub-hourly data =
mean of valid distinct minutes, valid iff >= 45 of 60 (same validity logic as p01_lock.py, so scoreable counts match the lock).
Used only by run_P0.py AFTER the P0.1 lock commit."""
import io
import os
import zipfile

import numpy as np
import pandas as pd

import h31models as M

MET = ["TEMP", "PRES", "DEWP", "RAIN", "WSPM"]


def hourly_mean_45(ts_min, vals, valid, hours):
    m = pd.DataFrame({"m": ts_min[valid], "v": vals[valid]}).groupby("m")["v"].mean()
    h = m.index.to_numpy() // 60
    g = pd.DataFrame({"h": h, "v": m.to_numpy()}).groupby("h")["v"].agg(["mean", "count"])
    g = g[g["count"] >= 45]
    out = np.full(len(hours), np.nan)
    idx = np.searchsorted(hours, g.index.to_numpy())
    out[idx] = g["mean"].to_numpy()
    return out


def beijing(data_dir):
    zo = zipfile.ZipFile(os.path.join(data_dir, "beijing_uci501.zip"))
    zi = zipfile.ZipFile(io.BytesIO(zo.read("PRSA2017_Data_20130301-20170228.zip")))
    for name in sorted(n for n in zi.namelist() if n.endswith(".csv")):
        d = pd.read_csv(zi.open(name), usecols=["year", "month", "day", "hour", "PM2.5", "station"] + MET)
        ts = pd.to_datetime(d[["year", "month", "day", "hour"]])
        t = (ts.astype("int64") // 3_600_000_000_000).to_numpy()
        yield {"id": str(d["station"][0]), "cluster": "Beijing", "t": t, "y": d["PM2.5"].to_numpy(float),
               "met": d[MET].to_numpy(float), "hod": ts.dt.hour.to_numpy(), "month": ts.dt.month.to_numpy()}


SEC = ["NO2_B43F_P1", "SHT31TE", "SHT31HE"]


def senseurcity(data_dir, wanted):
    z = zipfile.ZipFile(os.path.join(data_dir, "senseurcity_data_v03.zip"))
    for nid in wanted:
        city, code = nid.split("_", 1)
        d = pd.read_csv(z.open(f"dataset/{city}_{code}.csv"), usecols=["date", "Ref.NO2"] + SEC + [c + "_flag" for c in SEC],
                        dtype={c + "_flag": str for c in SEC})
        tm = (pd.to_datetime(d["date"], utc=True).astype("int64") // 60_000_000_000).to_numpy()
        hours = np.arange(tm.min() // 60, tm.max() // 60 + 1)
        y = hourly_mean_45(tm, d["Ref.NO2"].to_numpy(float), ~d["Ref.NO2"].isna().to_numpy(), hours)
        X = np.column_stack([hourly_mean_45(tm, d[c].to_numpy(float),
                                            (~d[c].isna() & (d[c + "_flag"].fillna("") == "")).to_numpy(), hours)
                             for c in SEC])
        yield {"id": nid, "cluster": city, "t": hours, "y": y, "X": X}


def m1_node(raw, grid):
    t, y = raw["t"], raw["y"]
    valid = t[~np.isnan(y)]
    cuts = M.split_hours(valid)
    fit_mask = t < cuts[0]
    nd = {"id": raw["id"], "cluster": raw["cluster"], "t": t, "y": y, "cuts": cuts, "yhat_by_delay": {}, "scoreable": {},
          "fit_hours_valid": int(np.sum(fit_mask & ~np.isnan(y)))}
    for h in grid:
        X = M.m1_design(y, raw["met"], h)
        nd["yhat_by_delay"][h], _ = M.fit_predict(X, y, fit_mask)
        nd["scoreable"][h] = M.scoreable(y, X, t >= cuts[1])
    nd["x"] = M.climatology_anomaly(t, y, raw["hod"], raw["month"], fit_mask)
    return nd


def m2_node(raw, grid):
    t, y, X = raw["t"], raw["y"], raw["X"]
    cuts = M.split_hours(t[~np.isnan(y)])
    fit_mask = t < cuts[0]
    yh, _ = M.fit_predict(X, y, fit_mask)
    sc = M.scoreable(y, X, t >= cuts[1])
    return {"id": raw["id"], "cluster": raw["cluster"], "t": t, "y": y, "cuts": cuts, "yhat_by_delay": {d: yh for d in grid},
            "scoreable": {d: sc for d in grid}, "fit_hours_valid": int(np.sum(fit_mask & ~np.isnan(y))), "x": y - yh}


def quant(data_dir, wanted, lock_nodes):
    """QUANT as published (hourly), rule D: NO2 of the locked product k* only, NaN outside k*'s window (and the target is NaN
    outside the window, so the time axis = valid target hours inside it); T/RH out-of-box; invalid = missing or flag == 'Error'."""
    import p01_quant as Q
    s, r = Q.load_rows(data_dir), Q.load_ref(data_dir)
    s = s[s.nid.isin(wanted)]
    for nid in wanted:
        g = s[s.nid == nid]
        ins, loc = g["instrument"].iloc[0], g["location"].iloc[0]
        hours = np.arange(g["h"].min(), g["h"].max() + 1)
        k = lock_nodes[nid]["quant_product"]
        inwin, _ = Q.node_masks(g, hours, k, Q.product_window(ins, k))
        cols = []
        for m, ver in (("NO2", k), ("Temperature", None), ("RelHumidity", None)):
            gm = g[(g.measurand == m) & g.ok & ((g.version == ver) if ver else True)].drop_duplicates("h")
            v = np.full(len(hours), np.nan)
            v[np.searchsorted(hours, gm["h"].to_numpy())] = gm["measurement"].to_numpy(float)
            cols.append(v)
        cols[0][~inwin] = np.nan
        rr = r[(r.location == loc) & (r.h >= hours[0]) & (r.h <= hours[-1])]
        y = np.full(len(hours), np.nan)
        y[np.searchsorted(hours, rr["h"].to_numpy())] = rr["measurement"].to_numpy(float)
        y[~inwin] = np.nan
        yield {"id": nid, "cluster": loc, "t": hours, "y": y, "X": np.column_stack(cols)}
