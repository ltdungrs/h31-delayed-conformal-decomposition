# -*- coding: utf-8 -*-
"""QUANT (Zenodo 10775692) part of the P0.1 lock, investor QUANT column ruling rule D (commit 1d3bf4c6).
Published hourly, used as published. Node = (instrument, sensornumber, location). M2 inputs = NO2 of ONE product k* per node
+ the node's out-of-box Temperature and RelHumidity. A row is invalid if its measurement is missing or flag == 'Error'
(Warning/Info kept). Target = site reference NO2 (QUANT_Reference_hourly.csv, Ratified or Unratified, non-missing).
Node hour grid = first..last hour of the node's NO2/T/RH rows; time axis = valid target hours inside k*'s window."""
import os
import re

import numpy as np
import pandas as pd

# Release dates R_k, source (ii): 00:00 UTC on the first day of the month after the product's start month, Diez et al. 2024,
# Sci Data 11:904, DOI 10.1038/s41597-024-03767-2, Table 11 (main QUANT) / Table 12 (WPS); PDF sha256 ed266859...a67fe.
# Source (i) date_calibration_applied is not a column of the Zenodo hourly CSVs (time, location, instrument, sensornumber,
# version, measurand, measurement, flag, flagreason), so (ii) applies; a product absent from the tables is unusable (iii).
TABLE_R = {
    "T11:AQM": {"cal1": "2020-07-01", "cal2": "2021-04-01"},
    "T11:AQY": {"cal1": "2021-04-01"},
    "T11:Zep": {"cal1": "2020-06-01"},
    "T11:Ari": {"cal1": "2020-08-01", "cal2": "2021-05-01"},
    "T11:PA": {},
    "T12:Mod": {}, "T12:Atm": {}, "T12:Prax": {},
    "T12:AQM": {"cal1": "2021-09-01", "cal2": "2022-04-01"},
    "T12:IMB": {"cal1": "2021-10-01"},
    "T12:Poll": {"cal1": "2021-08-01"},
    "T12:AP": {"cal1": "2021-09-01", "cal2": "2022-03-01"},
    "T12:SA": {"cal1": "2021-12-01"},
    "T12:NS": {"cal1": "2021-09-01", "cal2": "2022-04-01"},
}
TABLE_TEXT = {
    "T11:AQM": "OOB (Dec 2019-Jun 2020) Cal1 (Jun 2020-Mar 2021) Cal2 (Mar 2021-Oct 2022)",
    "T11:AQY": "OOB (Dec 2019-Apr 2020) Cal1 (Mar 2021-Oct 2022)",
    "T11:Zep": "OOB (Dec 2019-May 2020) Cal1 (May 2020-Oct 2022); **Zephyr only calibrated NO",
    "T11:Ari": "OOB (Dec 2019-Jul 2020) Cal1 (Jul 2020-Apr 2021) Cal2 (Apr 2021-Oct 2022)",
    "T11:PA": "OOB (Dec 2019-Oct 2022)", "T12:Mod": "OOB (Jun 2021-Oct 2022)", "T12:Atm": "OOB (Jun-Aug 2021)",
    "T12:Prax": "OOB (Jun 2021-Oct 2022)",
    "T12:AQM": "OOB (Jun-Aug 2021) Cal1 (Aug 2021-Mar 2022) Cal2 (Mar-Oct 2022)",
    "T12:IMB": "OOB (Jun-Sep 2021) Cal1 (Sep 2021-Oct 2022)",
    "T12:Poll": "OOB (Jun-Jul 2021) Cal1 (Jul 2021-Oct 2022)",
    "T12:AP": "OOB (Jun-Aug 2021) Cal1 (Aug 2021-Feb 2022) Cal2 (Feb-Oct 2022)",
    "T12:SA": "OOB (Jun-Nov 2021) Cal1 (Nov 2021-Oct 2022)",
    "T12:NS": "OOB (Jun-Aug 2021) Cal1 (Aug 2021-Mar 2022) Cal2 (Mar-Oct 2022)",
}
PRODUCTS = ("out-of-box", "cal1", "cal2")
BUFFER_H = 168


def table_key(instrument):
    m = re.match(r"([A-Za-z]+)(\d*)$", instrument)
    fam, num = m.group(1), m.group(2)
    if fam == "AQM":
        return "T12:AQM" if num and int(num) < 100 else "T11:AQM"
    return ("T11:" if fam in ("AQY", "Zep", "Ari", "PA") else "T12:") + fam


def to_h(date):
    return int(pd.Timestamp(date, tz="UTC").value // 3_600_000_000_000)


def product_window(instrument, k):
    """(start_h, end_h, R_text, source) for rule D.2, or None if product k is unusable (D.1 iii)."""
    key = table_key(instrument)
    rel = TABLE_R[key]
    if k == "out-of-box":
        return (None, None, "-inf", "out-of-box: R = -inf (rule D.1)")
    if k not in rel:
        return None
    nxt = "cal2" if k == "cal1" else None
    end = to_h(rel[nxt]) if (nxt and nxt in rel) else None
    tab = "Table 11" if key.startswith("T11") else "Table 12"
    return (to_h(rel[k]) + BUFFER_H, end, rel[k] + "T00:00Z",
            f"(ii) Diez et al. 2024 {tab}, {key[4:]}: {TABLE_TEXT[key]}")


def load_rows(data_dir):
    s = pd.read_csv(os.path.join(data_dir, "quant", "QUANT_SensorSystems_hourly.csv"),
                    usecols=["time", "location", "instrument", "sensornumber", "version", "measurand", "measurement", "flag"],
                    dtype={"sensornumber": str, "flag": str})
    s = s[s.measurand.isin(["NO2", "Temperature", "RelHumidity"])]
    s = s[(s.measurand != "NO2") | s.version.isin(PRODUCTS)].copy()
    s["has"] = s["measurement"].notna()
    s["ok"] = s["has"] & (s["flag"].fillna("") != "Error")
    s["h"] = pd.to_datetime(s["time"]).astype("int64") // 3_600_000_000_000
    s["nid"] = s["instrument"] + "_" + s["sensornumber"] + "_" + s["location"]
    return s


def load_ref(data_dir):
    r = pd.read_csv(os.path.join(data_dir, "quant", "QUANT_Reference_hourly.csv"),
                    usecols=["time", "location", "measurand", "measurement"])
    r = r[(r.measurand == "NO2") & r.measurement.notna()].copy()
    r["h"] = pd.to_datetime(r["time"]).astype("int64") // 3_600_000_000_000
    return r


def _in(hours, hset):
    return np.fromiter((h in hset for h in hours), bool, len(hours))


def node_masks(g, hours, k, win):
    nk = g[(g.measurand == "NO2") & (g.version == k)]
    if k == "out-of-box":
        inwin = _in(hours, set(nk.loc[nk["has"], "h"].tolist()))
    else:
        inwin = hours >= win[0]
        if win[1] is not None:
            inwin &= hours < win[1]
    ok = inwin & _in(hours, set(nk.loc[nk.ok, "h"].tolist()))
    for m in ("Temperature", "RelHumidity"):
        ok &= _in(hours, set(g.loc[(g.measurand == m) & g.ok, "h"].tolist()))
    return inwin, ok


def choose(g, ins, hours, ref):
    """Rule D.3: k* = most scoreable hours within its window; ties out-of-box < cal1 < cal2 (later wins the tie)."""
    cand = {}
    for k in PRODUCTS:
        win = product_window(ins, k)
        if win is None:
            cand[k] = None
            continue
        inwin, ok = node_masks(g, hours, k, win)
        cand[k] = (int(np.sum(ref & ok)), inwin, ok, win)
    usable = [k for k in PRODUCTS if cand[k] is not None]
    kstar = max(usable, key=lambda k: (cand[k][0], PRODUCTS.index(k)))
    return kstar, cand


def quant(data_dir, notes, rule, node_entry, grid):
    s, r = load_rows(data_dir), load_ref(data_dir)
    ref_h = {loc: set(g["h"].tolist()) for loc, g in r.groupby("location")}
    nodes = []
    for (nid, ins, loc), g in sorted(s.groupby(["nid", "instrument", "location"]), key=lambda kv: kv[0]):
        hours = np.arange(g["h"].min(), g["h"].max() + 1)
        ref = _in(hours, ref_h.get(loc, set()))
        kstar, cand = choose(g, ins, hours, ref)
        _, inwin, ok, win = cand[kstar]
        e = node_entry(nid, loc, hours, ref & inwin, {d: ok for d in grid}, grid, ok)
        e["quant_product"] = kstar
        e["quant_R"] = win[2]
        e["quant_R_source"] = win[3]
        e["quant_window_hours_since_1970"] = ([win[0], win[1]] if kstar != "out-of-box"
                                              else "hours with an out-of-box NO2 value")
        e["quant_scoreable_hours_by_product"] = {k: (cand[k][0] if cand[k] is not None else "unusable (iii)")
                                                 for k in PRODUCTS}
        nodes.append(e)
    chosen = pd.Series([n["quant_product"] for n in nodes]).value_counts().to_dict()
    notes.append(f"quant rule D: nodes {len(nodes)}, eligible {sum(n['eligible'] for n in nodes)}, chosen products {chosen}")
    return {"rule": rule + "; target site reference NO2 (QUANT_Reference_hourly.csv, Ratified or Unratified); node = (instrument, "
                    "sensornumber, location); M2 inputs: NO2 of ONE product k* per node per the investor QUANT column ruling, "
                    "rule D (commit 1d3bf4c6): R_k from Diez et al. 2024 Tables 11/12 via source (ii) (date_calibration_applied "
                    "absent from the hourly CSVs), window R_k+168h <= t < R_next (out-of-box: hours with an out-of-box value), "
                    "k* = most scoreable hours within its window, ties out-of-box < cal1 < cal2, hours outside the window = "
                    "missing features, time axis = valid target hours inside the window; Temperature and RelHumidity "
                    "out-of-box; a row is invalid if its measurement is missing or flag == 'Error' (Warning/Info kept); "
                    "hourly as published", "nodes": nodes}
