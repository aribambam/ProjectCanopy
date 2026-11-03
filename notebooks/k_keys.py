"""Stage K of docs/preregistration-2026-11-03-keys.md (rules committed in 0715187).

Attenuation arithmetic, late planting in past seasons, the dated event test, negative control land, placebos and cloud checks.
Nothing here reads 2026: radar is cut at LAST_S2 and Sentinel-2 is read only inside SEEN. Changes no model, label or decision.

  PYTHONPATH=src python notebooks/k_keys.py extract [--workers 6]   planting dates, low-VH shares, plot and control NDVI by date
  PYTHONPATH=src python notebooks/k_keys.py analyse [--workers 6]   writes data/evaluation/k_*.csv
"""
import argparse
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from sklearn.metrics import roc_auc_score

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from canopy.evaluation import fields as FL
from canopy.features.canonical import cluster_canonical_events
from canopy.features.credit_features import canonical_event_summary
from canopy.features.seasons import detect_plot_seasons
import g_greenness as G
import p_plot_retest as P

OUT = P.OUT
S2 = P.S2
LAST = pd.Timestamp("2026-03-06")
SEEN = ((pd.Timestamp("2000-01-01"), pd.Timestamp("2025-12-20")), (pd.Timestamp("2025-12-26"), LAST))
STARTS = {"2024-03-27": "2024-03-15", "2024-10-17": "2024-09-23", "2025-04-03": "2025-03-22", "2025-10-15": "2025-10-03"}
STARTS = {k: pd.Timestamp(v) for k, v in STARTS.items()}
WINDOWS = tuple(STARTS)
NEXT = {w: (STARTS[WINDOWS[i + 1]] if i + 1 < len(WINDOWS) else LAST) for i, w in enumerate(WINDOWS)}
FOLD = {"2024-03-27": "2024", "2024-10-17": "2024", "2025-04-03": "2025", "2025-10-15": "2025"}
LOW_VH = -22.0
SPANS = {"2025": ("2025-11-23", "2025-12-11"), "2023": ("2023-11-23", "2023-12-11")}
TOWNS = {"I": (6.4307, 100.2719), "II": (6.2668, 100.4197), "III": (5.9721, 100.5502), "IV": (5.9752, 100.3990)}
CTRL_P05, CTRL_MIN_DATES, CTRL_MIN_PIXELS = 0.55, 15, 50
F_PLANT, F_LOWVH, F_DAILY, F_CTRL = (OUT / f for f in ("k_planting.csv", "k_lowvh.csv", "k_plot_ndvi_daily.parquet", "k_control_daily.csv"))


def in_seen(day) -> bool:
    return any(a <= day < b for a, b in SEEN)


# ------------------------------------------------------------------------------------------------ extract

def _radar_part(names: list) -> tuple:
    plant, low = [], []
    for n in names:
        ts = pd.read_parquet(FL.S1_DIR / f"{n}.parquet")
        ts = ts[ts["date"] <= LAST]
        assert ts["date"].max() <= LAST
        seasons = detect_plot_seasons(ts)[0]
        for c in cluster_canonical_events(seasons, tolerance_days=30):
            d = canonical_event_summary(c)["transplant_date"]
            if d >= pd.Timestamp("2022-06-01"):
                plant.append((n, d))
        row = {"field": n}
        for k, (a, b) in SPANS.items():
            x = ts[(ts["date"] >= a) & (ts["date"] <= b)]
            row[f"passes_{k}"] = len(x)
            row[f"low_{k}"] = int((x["VH"] <= LOW_VH).sum())
        low.append(row)
    return plant, low


def _ndvi_part(job) -> tuple:
    tile, dense, every = job
    grid = json.loads((S2 / "grid.json").read_text())
    files = [f for f in sorted((S2 / "tiles" / tile).glob("*.npy")) if in_seen(pd.Timestamp(f.stem))]
    rows, days, stack, pix_d, mask = [], [], [], None, None
    for f in files:
        a = np.load(f).astype(np.float32)
        if pix_d is None:
            pix_d = P._plot_pixels(tile, dense, grid, a.shape[1:])
            pix_all = P._plot_pixels(tile, every, grid, a.shape[1:])
            mask = np.zeros(a.shape[1:], dtype=bool)
            for r, c in pix_all.values():
                mask[r, c] = True
        red, nir, scl = a[0], a[3], a[4]
        nd = (nir - red) / np.maximum(nir + red, 1.0)
        nd[~np.isin(scl, P.CLEAR_SCL) | (red == 0) | (nir == 0)] = np.nan
        day = pd.Timestamp(f.stem)
        for n, (r, c) in pix_d.items():
            if len(r):
                v = nd[r, c]
                if np.isfinite(v).mean() >= P.MIN_CLEAR:
                    rows.append((n, day, float(np.nanmedian(v))))
        days.append(day)
        stack.append(nd)
    ctrl = []
    if stack:
        s = np.stack(stack)
        early = np.array([d < SEEN[0][1] for d in days])
        clear = np.isfinite(s[early]).sum(axis=0)
        with np.errstate(all="ignore"):
            import warnings
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                p05 = np.nanpercentile(s[early], 5, axis=0) if early.any() else np.full(s.shape[1:], np.nan)
        cm = (~mask) & (clear >= CTRL_MIN_DATES) & (p05 >= CTRL_P05)
        if cm.sum() >= CTRL_MIN_PIXELS:
            for d, nd in zip(days, s):
                v = nd[cm]
                if np.isfinite(v).mean() >= P.MIN_CLEAR:
                    ctrl.append((tile, d, float(np.nanmedian(v)), int(cm.sum())))
    return rows, ctrl


def extract(workers: int):
    cat = FL.field_catalogue()
    names = sorted(n for n, v in cat.items() if v["pool"] == "dense")
    chunks = [names[i:i + 500] for i in range(0, len(names), 500)]
    with ProcessPoolExecutor(workers) as pool:
        res = list(pool.map(_radar_part, chunks))
    pd.DataFrame([r for p, _ in res for r in p], columns=["field", "transplant"]).to_csv(F_PLANT, index=False)
    pd.DataFrame([r for _, l in res for r in l]).to_csv(F_LOWVH, index=False)
    print("radar done", flush=True)
    dense, every = {}, {}
    for n, v in cat.items():
        t = v["seg_id"].split(":")[0]
        every.setdefault(t, {})[n] = v["geometry"]
        if v["pool"] == "dense":
            dense.setdefault(t, {})[n] = v["geometry"]
    tiles = sorted(p.name for p in (S2 / "tiles").iterdir() if p.is_dir() and p.name in dense)
    with ProcessPoolExecutor(workers) as pool:
        res = list(pool.map(_ndvi_part, [(t, dense[t], every[t]) for t in tiles], chunksize=4))
    daily = pd.DataFrame([r for p, _ in res for r in p], columns=["field", "date", "ndvi"])
    assert daily["date"].max() < LAST and not ((daily["date"] >= SEEN[0][1]) & (daily["date"] < SEEN[1][0])).any()
    daily.to_parquet(F_DAILY, index=False)
    pd.DataFrame([r for _, c in res for r in c], columns=["s2_tile", "date", "ndvi", "pixels"]).to_csv(F_CTRL, index=False)
    print(f"ndvi done: {len(daily)} plot-dates, last {daily['date'].max().date()}", flush=True)


# ------------------------------------------------------------------------------------------------ tables

def peaks_to_anomaly(m: pd.DataFrame) -> pd.DataFrame:
    """m: field, window_id, peak, views. Stage P's rule: at least 2 views, against the median of at least 2 other seasons."""
    wide = m[m["views"] >= P.MIN_VIEWS].pivot(index="field", columns="window_id", values="peak").reindex(columns=list(WINDOWS))
    out = []
    for w in WINDOWS:
        others = wide[[c for c in WINDOWS if c != w]]
        a = wide[w] - others.median(axis=1).where(others.notna().sum(axis=1) >= P.MIN_OTHERS)
        out.append(pd.DataFrame({"field": wide.index, "window_id": w, "anomaly": a.to_numpy()}))
    return pd.concat(out, ignore_index=True)


def reread(daily: pd.DataFrame, spans: pd.DataFrame) -> pd.DataFrame:
    """spans: field, window_id, a, b. Peak and views of each plot-window inside its own span."""
    x = daily.merge(spans, on="field")
    x = x[(x["date"] >= x["a"]) & (x["date"] < x["b"])]
    return x.groupby(["field", "window_id"])["ndvi"].agg(peak="max", views="size").reset_index()


def plant_table(fields: list) -> pd.DataFrame:
    p = pd.read_csv(F_PLANT, parse_dates=["transplant"])
    out = []
    for w in WINDOWS:
        x = p[(p["transplant"] >= STARTS[w]) & (p["transplant"] < NEXT[w])].groupby("field")["transplant"].min().rename("transplant")
        out.append(pd.DataFrame({"field": fields, "window_id": w}).join(x, on="field"))
    t = pd.concat(out, ignore_index=True)
    t["late_days"] = (t["transplant"] - t["window_id"].map(STARTS)).dt.days
    t["late_q"] = t.groupby("window_id")["late_days"].transform(lambda s: pd.qcut(s, 4, labels=False, duplicates="drop"))
    t["latest"] = t["late_q"] == t.groupby("window_id")["late_q"].transform("max")
    return t


def build() -> dict:
    rows, _, fp = P.load_rows()
    det = rows[rows["sigma_db"] == 0].copy()
    bd = pd.read_csv(P.BLOCK_DIP, dtype={"fold": str})[["fold", "plot", "window_id", "dip_depth", "persistence"]]
    bd = bd.drop_duplicates(["fold", "plot", "window_id"]).rename(columns={"plot": "box", "dip_depth": "dip_block"})
    det = det.merge(bd, on=["fold", "box", "window_id"], how="left").merge(pd.read_csv(P.DIP), on=["field", "window_id"], how="left")
    wide = fp[fp["sigma_db"] == 0].pivot_table(index=["field", "window_id"], columns="train_seed", values="prob_field")
    wide.columns = [f"plot_t{c}" for c in wide.columns]
    b3 = pd.read_csv(P.BLOCK_3, dtype={"fold": str})
    b3 = b3[(b3["variant"] == "cnn_seq_feat") & (b3["sigma_db"] == 0)].pivot_table(index=["plot", "window_id"], columns="train_seed", values="prob")
    b3.columns = [f"block_t{c}" for c in b3.columns]
    det = det.join(wide, on=["field", "window_id"]).join(b3, on=["box", "window_id"])
    has3 = det[[f"plot_t{t}" for t in (0, 1, 2)] + [f"block_t{t}" for t in (0, 1, 2)]].notna().all(axis=1)
    det = det[has3].merge(pd.read_csv(P.NDVI), on=["field", "window_id"], how="left").reset_index(drop=True)
    det = det.rename(columns={"prob_field": "plot", "prob_area": "block"})
    # Rain: minus CHIRPS mm in the 90 days before the decision date, at the box's pixel.
    rain = pd.read_parquet("data/rain/chirps_daily.parquet")
    px = pd.read_csv("data/rain/box_pixel.csv").rename(columns={"plot": "box"})
    parts = []
    for w, s in STARTS.items():
        d = s - pd.Timedelta(days=90)
        x = rain[(rain["date"] >= d - pd.Timedelta(days=90)) & (rain["date"] < d)].groupby("pixel")["mm"].sum()
        parts.append(px.assign(window_id=w, rain=-px["pixel"].map(x).to_numpy())[["box", "window_id", "rain"]])
    det = det.merge(pd.concat(parts), on=["box", "window_id"], how="left")
    assert det[["dip_block", "dip_plot", "persistence", "rain"]].notna().all().all()
    for f, a, b in (("2024", .732, .521), ("2025", .723, .516)):
        g = det[det["fold"] == f]
        h = g[g["anomaly"].notna()]
        got = P.wauc(g["y"].to_numpy(), g["plot"].to_numpy(), g["window_id"].to_numpy()), P.wauc((h["anomaly"] <= P.CUT).astype(int).to_numpy(), h["plot"].to_numpy(), h["window_id"].to_numpy())
        print(f"reproduce {f}: radar {got[0]:.3f} (recorded {a}), optical {got[1]:.3f} (recorded {b}), rows {len(g)}, {len(h)}", flush=True)
        assert abs(got[0] - a) < 0.001 and abs(got[1] - b) < 0.001
    plots = G._plot_rows()
    cat = FL.field_catalogue()
    plots["lat"] = plots["field"].map(lambda n: cat[n]["lat"])
    plots["lon"] = plots["field"].map(lambda n: cat[n]["lon"])
    plots["s2_tile"] = plots["field"].map(lambda n: cat[n]["seg_id"].split(":")[0])
    ids = fp[(fp["sigma_db"] == 0) & (fp["train_seed"] == 0)][["field", "window_id", "y", "flag", "prob_field"]]
    base = plots.merge(pd.DataFrame({"window_id": WINDOWS}), how="cross").merge(ids, on=["field", "window_id"], how="left")
    base = base.merge(pd.read_csv(P.NDVI)[["field", "window_id", "anomaly", "peak_ndvi", "peak_views"]], on=["field", "window_id"], how="left")
    planting = plant_table(plots["field"].tolist())
    base = base.merge(planting, on=["field", "window_id"], how="left")
    det = det.merge(planting[["field", "window_id", "late_days", "late_q", "latest"]], on=["field", "window_id"], how="left")
    return {"det": det, "base": base, "plots": plots, "planting": planting, "fp": fp}


def _job(j) -> tuple:
    name, fold, g, y, cols, pairs = j
    A, Q = [], []
    if int(y.sum()) < P.MIN_BAD:
        return [{"set": name, "fold": fold, "rows": len(g), "bad": int(y.sum()), "score": "too_few"}], []
    P.report(g.reset_index(drop=True), y, cols, name, fold, pairs, A, Q)
    return A, Q


def o_of(h):
    return (h["anomaly"] <= P.CUT).astype(int).to_numpy()


# ------------------------------------------------------------------------------------------------ K1

def d_prime(o, r, strata) -> float:
    d = pd.DataFrame({"o": o, "r": r, "s": strata})
    t = d.groupby(["s", "o"])["r"].agg(["size", "sum"]).unstack("o").dropna()
    n1, n0 = t[("size", 1)], t[("size", 0)]
    w = n1 * n0 / (n1 + n0)
    return float((w * (t[("sum", 1)] / n1 - t[("sum", 0)] / n0)).sum() / w.sum())


def _k1_boot(j) -> list:
    fold, h = j
    o, r = o_of(h), h["y"].to_numpy()
    win, tile = h["window_id"].to_numpy(), h["tile"].to_numpy()
    sc = {k: h[k].to_numpy() for k in ("plot", "block", "dip_block")}
    ts = pd.Series(tile + "|" + win).to_numpy()

    def stat(i):
        out = {"d_season": d_prime(o[i], r[i], win[i]), "d_tile": d_prime(o[i], r[i], ts[i])}
        for k, s in sc.items():
            ao, ar = P.wauc(o[i], s[i], win[i]), P.wauc(r[i], s[i], win[i])
            out[f"auc_o_{k}"], out[f"auc_r_{k}"] = ao, ar
            for dn in ("d_season", "d_tile"):
                out[f"cap_{k}_{dn}"] = min(1.0, 0.5 + max(ao - .5, 0) / max(out[dn], 1e-6))
                out[f"exp_{k}_{dn}"] = 0.5 + out[dn] * (ar - .5)
                out[f"gap_{k}_{dn}"] = ao - out[f"exp_{k}_{dn}"]
        return out
    idx = {t: np.where(tile == t)[0] for t in np.unique(tile)}
    keys = list(idx)
    rng = np.random.default_rng(0)
    sam = [stat(np.concatenate([idx[k] for k in rng.choice(keys, len(keys), replace=True)])) for _ in range(P.BOOT)]
    sam = pd.DataFrame(sam)
    pt = stat(np.arange(len(h)))
    return [{"fold": fold, "stat": k, "value": v, "lo": sam[k].quantile(.025), "hi": sam[k].quantile(.975), "rows": len(h)} for k, v in pt.items()]


def k1(det, workers) -> None:
    both = det[det["anomaly"].notna()]
    rows = []
    for key, g in list(both.groupby("window_id")) + [(f"year {f}", g) for f, g in both.groupby("fold")] + [("pooled", both)]:
        o, r = o_of(g), g["y"].to_numpy()
        n, bo, br, b = len(g), o.sum(), r.sum(), (o & r).sum()
        c = np.array([[b, bo - b], [br - b, n - bo - br + b]], dtype=float)
        rows.append({"set": key, "rows": n, "optical_bad": int(bo), "radar_bad": int(br), "both": int(b), "ratio_to_chance": b / (bo * br / n),
                     "odds_ratio": c[0, 0] * c[1, 1] / max(c[0, 1] * c[1, 0], 1), "radar_also_optical": b / br, "optical_also_radar": b / bo})
    pd.DataFrame(rows).to_csv(OUT / "k1_overlap.csv", index=False)
    print(pd.DataFrame(rows).round(3).to_string(index=False), flush=True)
    with ProcessPoolExecutor(2) as pool:
        res = [r for part in pool.map(_k1_boot, [(f, g.reset_index(drop=True)) for f, g in both.groupby("fold")]) for r in part]
    pd.DataFrame(res).to_csv(OUT / "k1_attenuation.csv", index=False)
    print(pd.DataFrame(res).round(3).to_string(index=False), flush=True)
    six = {k: k for k in ("plot", "block", "dip_plot", "dip_block", "persistence", "rain")}
    pairs = [("plot", k) for k in six if k != "plot"] + [("block", k) for k in six if k not in ("plot", "block")]
    jobs = []
    three = {k: k for k in ("plot", "block", "dip_block")}
    for f, g in det.groupby("fold"):
        h = g[g["anomaly"].notna()]
        jobs.append(("K1_base_optical", f, h, o_of(h), six, pairs))
        jobs.append(("K1_base_radar", f, g, g["y"].to_numpy(), six, pairs))
        a, b = h[h["y"] == 1], h[h["y"] == 0]
        jobs.append(("K1_optical_in_radar_bad", f, a, o_of(a), three, []))
        jobs.append(("K1_optical_in_radar_normal", f, b, o_of(b), three, []))
    _run(jobs, "k1", workers)


def _run(jobs, stem, workers):
    with ProcessPoolExecutor(workers) as pool:
        res = list(pool.map(_job, jobs))
    A, Q = pd.DataFrame([r for a, _ in res for r in a]), pd.DataFrame([r for _, q in res for r in q])
    A.to_csv(OUT / f"{stem}_auc.csv", index=False)
    Q.to_csv(OUT / f"{stem}_paired.csv", index=False)
    print(A.round(3).to_string(index=False), flush=True)
    if len(Q):
        print(Q.round(3).to_string(index=False), flush=True)


# ------------------------------------------------------------------------------------------------ K2

def k2(tb, workers) -> None:
    det, base, plots = tb["det"], tb["base"], tb["plots"]
    daily = pd.read_parquet(F_DAILY)
    green = P._green_dates(P._window_starts())
    base["o"] = (base["anomaly"] <= P.CUT).where(base["anomaly"].notna()).astype(float)
    base["weak"] = (base["flag"] == "amplitude_shortfall").where(base["flag"].notna()).astype(float)
    base["missed"] = (base["flag"] == "missed_season").where(base["flag"].notna()).astype(float)
    base["unlabelled"] = base["y"].isna().astype(float)
    base["no_optical"] = base["anomaly"].isna().astype(float)
    dist = []
    for w, g in base.groupby("window_id"):
        s = g["late_days"].dropna()
        dist.append({"window_id": w, "start": STARTS[w].date(), "plots": len(g), "planted": len(s), "p10": s.quantile(.1), "median": s.median(),
                     "p75": s.quantile(.75), "p90": s.quantile(.9), "median_date": (STARTS[w] + pd.Timedelta(days=float(s.median()))).date()})
    pd.DataFrame(dist).to_csv(OUT / "k2_lateness.csv", index=False)
    print(pd.DataFrame(dist).round(3).to_string(index=False), flush=True)
    q = base[base["late_q"].notna()].groupby(["window_id", "late_q"]).agg(rows=("field", "size"), late_median=("late_days", "median"), optical_bad=("o", "mean"), weak=("weak", "mean"),
                                                                         unlabelled=("unlabelled", "mean"), no_optical=("no_optical", "mean")).reset_index()
    none = base[base["late_q"].isna()].groupby("window_id").agg(rows=("field", "size"), optical_bad=("o", "mean"), missed=("missed", "mean"), unlabelled=("unlabelled", "mean"), no_optical=("no_optical", "mean")).reset_index().assign(late_q="no planting")
    pd.concat([q, none]).to_csv(OUT / "k2_quartiles.csv", index=False)
    print(pd.concat([q, none]).round(3).to_string(index=False), flush=True)
    # The "missed" check moved to followup (k7_missed_gap.csv): e0_rows p_end is not the window end, so an end-based count was wrong.
    # Steadiness.
    wide = base.pivot(index="field", columns="window_id", values="late_days")
    st = []
    for a, b in (("2024-03-27", "2025-04-03"), ("2024-10-17", "2025-10-15")):
        x = wide[[a, b]].dropna()
        st.append({"pair": f"{a} / {b}", "plots": len(x), "spearman": spearmanr(x[a], x[b]).statistic})
    pd.DataFrame(st).to_csv(OUT / "k2_steadiness.csv", index=False)
    print(pd.DataFrame(st).round(3).to_string(index=False), flush=True)

    # Re-read keys.
    fields = plots["field"].tolist()
    fixed = pd.DataFrame([{"field": f, "window_id": w, "a": green[w][0], "b": green[w][1]} for f in fields for w in WINDOWS])
    chk = reread(daily, fixed).merge(pd.read_csv(P.NDVI), on=["field", "window_id"])
    agree = (np.isclose(chk["peak"], chk["peak_ndvi"], atol=1e-6) & (chk["views"] == chk["peak_views"])).mean()
    print(f"fixed period re-read from the daily table matches stage P on {agree:.4%} of {len(chk)} plot-windows", flush=True)
    assert agree > 0.999
    wstart = fixed["window_id"].map(STARTS)
    wide_sp = fixed.assign(a=wstart + pd.Timedelta(weeks=8), b=wstart + pd.Timedelta(weeks=30))
    a = base[["field", "window_id", "transplant"]].merge(fixed, on=["field", "window_id"])
    has = a["transplant"].notna()
    a["cut_short"] = has & (a["transplant"] + pd.Timedelta(days=105) > LAST)
    a.loc[has, "a"] = a.loc[has, "transplant"] + pd.Timedelta(days=35)
    a.loc[has, "b"] = a.loc[has, "transplant"] + pd.Timedelta(days=105)
    print(f"aligned periods cut short by the read limit: {int(a['cut_short'].sum())}; wide periods cut short: {int(((wide_sp['b'] > LAST)).sum())}", flush=True)
    al = peaks_to_anomaly(reread(daily, a[["field", "window_id", "a", "b"]])).rename(columns={"anomaly": "anom_aligned"})
    wd = peaks_to_anomaly(reread(daily, wide_sp)).rename(columns={"anomaly": "anom_wide"})
    d2 = det.merge(al, on=["field", "window_id"], how="left").merge(wd, on=["field", "window_id"], how="left")
    d2.drop(columns=[c for c in d2 if c.startswith(("plot_t", "block_t"))]).to_parquet(OUT / "k2_rows.parquet", index=False)
    three = {k: k for k in ("plot", "block", "dip_block")}
    pairs = [("plot", "dip_block"), ("block", "dip_block")]
    jobs, dp = [], []
    for f, g in d2.groupby("fold"):
        late_m = g["latest"].fillna(False).astype(bool)
        h = g[g["anomaly"].notna()]
        sets = {"fixed": (h, h["anomaly"] <= P.CUT), "fixed_no_latest": (h[~h["latest"].fillna(False).astype(bool)], None),
                "aligned": (g[g["anom_aligned"].notna()], None), "wide": (g[g["anom_wide"].notna()], None)}
        for name, (x, y) in sets.items():
            col = {"fixed": "anomaly", "fixed_no_latest": "anomaly", "aligned": "anom_aligned", "wide": "anom_wide"}[name]
            yy = (x[col] <= P.CUT).astype(int).to_numpy()
            jobs.append((f"K2_{name}", f, x, yy, three, pairs))
            dp.append({"key": name, "fold": f, "rows": len(x), "bad": int(yy.sum()), "d_season": d_prime(yy, x["y"].to_numpy(), x["window_id"].to_numpy()),
                       "d_tile": d_prime(yy, x["y"].to_numpy(), (x["tile"] + "|" + x["window_id"]).to_numpy())})
        jobs.append(("K2_radar", f, g, g["y"].to_numpy(), three, pairs))
        n = g[~late_m]
        jobs.append(("K2_radar_no_latest", f, n, n["y"].to_numpy(), three, pairs))
        pl_ = h[h["late_days"].notna()]
        jobs.append(("K2_lateness_on_optical", f, pl_, o_of(pl_), {"late_days": "late_days"}, []))
        w = g[g["late_days"].notna() & g["flag"].isin(["amplitude_shortfall", "none"])]
        jobs.append(("K2_lateness_on_weak", f, w, (w["flag"] == "amplitude_shortfall").astype(int).to_numpy(), {"late_days": "late_days"}, []))
    pd.DataFrame(dp).to_csv(OUT / "k2_dprime.csv", index=False)
    print(pd.DataFrame(dp).round(3).to_string(index=False), flush=True)
    _run(jobs, "k2", workers)


# ------------------------------------------------------------------------------------------------ K3

def _dist(lat, lon, t):
    a, b = np.radians(lat), np.radians(lon)
    c, d = np.radians(t[0]), np.radians(t[1])
    h = np.sin((c - a) / 2) ** 2 + np.cos(a) * np.cos(c) * np.sin((d - b) / 2) ** 2
    return 2 * 6371 * np.arcsin(np.sqrt(h))


def regions(p: pd.DataFrame) -> pd.DataFrame:
    d = pd.DataFrame({k: _dist(p["lat"].to_numpy(), p["lon"].to_numpy(), v) for k, v in TOWNS.items()}, index=p.index)
    p = p.assign(wilayah=d.idxmin(axis=1))
    p["side"] = np.where(p["wilayah"].isin(["I", "II"]), "north", "south")
    p["line_km"] = (d[["I", "II"]].min(axis=1) - d[["III", "IV"]].min(axis=1)).abs()
    return p


def did(frame, value, season, baseline, side="side", a="north", seed=0, median=False) -> dict:
    """Per tile: value in the season minus in the baseline. Rows-weighted mean over side a minus the other, bootstrap by tile within each side."""
    f = frame[frame["window_id"].isin([season, baseline]) & frame[value].notna()]
    agg = f.groupby(["tile", side, "window_id"])[value].agg(["median" if median else "mean", "size"]).unstack("window_id")
    agg.columns = ["v_" + w if s != "size" else "n_" + w for s, w in agg.columns]
    agg = agg.dropna(subset=[f"v_{season}", f"v_{baseline}"]).reset_index()
    agg["diff"] = agg[f"v_{season}"] - agg[f"v_{baseline}"]
    agg["w"] = agg[f"n_{season}"]
    A, B = agg[agg[side] == a], agg[agg[side] != a]
    wm = lambda x: float(np.average(x["diff"], weights=x["w"]))
    rng = np.random.default_rng(seed)
    s = []
    for _ in range(P.BOOT):
        s.append(wm(A.iloc[rng.integers(0, len(A), len(A))]) - wm(B.iloc[rng.integers(0, len(B), len(B))]))
    return {"outcome": value, "season": season, "baseline": baseline, "tiles_a": len(A), "tiles_b": len(B), "a_change": wm(A), "b_change": wm(B),
            "did": wm(A) - wm(B), "lo": float(np.quantile(s, .025)), "hi": float(np.quantile(s, .975))}


def k3(tb, workers) -> None:
    base, plots, det = tb["base"], regions(tb["plots"]), tb["det"]
    sides = plots.set_index("field")[["wilayah", "side", "line_km"]]
    print(plots.groupby("wilayah").agg(plots=("field", "size"), tiles=("tile", "nunique"), lat=("lat", "median")).round(3).to_string(), flush=True)
    plots.groupby(["wilayah", "side"]).agg(plots=("field", "size"), tiles=("tile", "nunique")).reset_index().to_csv(OUT / "k3_regions.csv", index=False)
    b = base.join(sides, on="field")
    b["o"] = (b["anomaly"] <= P.CUT).where(b["anomaly"].notna()).astype(float)
    b["r"] = b["y"].astype(float)
    b["weak"] = (b["flag"] == "amplitude_shortfall").where(b["flag"].notna()).astype(float)
    b["missed"] = (b["flag"] == "missed_season").where(b["flag"].notna()).astype(float)
    b["unlabelled"] = b["y"].isna().astype(float)
    b["no_optical"] = b["anomaly"].isna().astype(float)
    rows = []
    for name, fr in (("all", b), ("drop_3km", b[b["line_km"] >= 3])):
        for v in ("o", "r", "weak", "missed", "unlabelled", "no_optical"):
            rows.append({"test": "nov2025", "set": name, **did(fr, v, "2025-10-15", "2024-10-17")})
        rows.append({"test": "nov2025", "set": name, **did(fr, "late_days", "2025-10-15", "2024-10-17", median=True)})
    # Radar positive control: share of passes with VH <= -22 dB, 2025 minus 2023.
    low = pd.read_csv(F_LOWVH).join(sides, on="field").merge(plots[["field", "tile"]], on="field")
    low["s25"] = low["low_2025"] / low["passes_2025"].replace(0, np.nan)
    low["s23"] = low["low_2023"] / low["passes_2023"].replace(0, np.nan)
    long = pd.concat([low.assign(window_id="s25", low_share=low["s25"]), low.assign(window_id="s23", low_share=low["s23"])])
    for name, fr in (("all", long), ("drop_3km", long[long["line_km"] >= 3])):
        rows.append({"test": "nov2025_positive_control", "set": name, **did(fr, "low_share", "s25", "s23")})
    # Pendang-nearest, Sept 2024: the optical key should not respond.
    b["pend"] = np.where(b["wilayah"] == "III", "pendang", "rest")
    for v in ("o", "r", "weak", "missed", "unlabelled"):
        rows.append({"test": "sep2024_pendang", "set": "all", **did(b, v, "2024-03-27", "2025-04-03", side="pend", a="pendang")})
    res = pd.DataFrame(rows)
    res.to_csv(OUT / "k3_did.csv", index=False)
    print(res.round(4).to_string(index=False), flush=True)
    # Season rates.
    sr = b.groupby(["window_id", "side"]).agg(rows=("field", "size"), optical_bad=("o", "mean"), radar_bad=("r", "mean"), weak=("weak", "mean"), missed=("missed", "mean"),
                                              unlabelled=("unlabelled", "mean"), no_optical=("no_optical", "mean"), late_median=("late_days", "median")).reset_index()
    sr.to_csv(OUT / "k3_rates.csv", index=False)
    print(sr.round(3).to_string(index=False), flush=True)
    # Rain.
    rain = pd.read_parquet("data/rain/chirps_daily.parquet")
    x = rain[(rain["date"] >= "2025-11-20") & (rain["date"] <= "2025-12-05")].groupby("pixel")["mm"].sum()
    px = pd.read_csv("data/rain/box_pixel.csv").rename(columns={"plot": "box"})
    m = plots.merge(px, on="box").assign(mm=lambda d: d["pixel"].map(x))
    rm = m.groupby("side")["mm"].agg(["median", "min", "max"]).reset_index()
    rm.to_csv(OUT / "k3_rain.csv", index=False)
    print(rm.round(1).to_string(index=False), flush=True)
    # Scores, north and south.
    d = det.join(sides[["side"]], on="field")
    d = d[d["window_id"] == "2025-10-15"]
    three = {k: k for k in ("plot", "block", "dip_block")}
    jobs = []
    for s, g in d.groupby("side"):
        h = g[g["anomaly"].notna()]
        jobs.append((f"K3_{s}_radar", "2025", g, g["y"].to_numpy(), three, []))
        jobs.append((f"K3_{s}_optical", "2025", h, o_of(h), three, []))
    _run(jobs, "k3", workers)


# ------------------------------------------------------------------------------------------------ K4

def k4(tb) -> None:
    green = P._green_dates(P._window_starts())
    c = pd.read_csv(F_CTRL, parse_dates=["date"])
    print(f"control land: {c['s2_tile'].nunique()} tiles of {tb['plots']['s2_tile'].nunique()}, median pixels {c.groupby('s2_tile')['pixels'].first().median():.0f}", flush=True)
    rows = []
    for w, (a, b) in green.items():
        x = c[(c["date"] >= a) & (c["date"] < b)]
        rows.append(x.groupby("s2_tile")["ndvi"].agg(peak="max", views="size").reset_index().assign(window_id=w))
    m = pd.concat(rows).rename(columns={"s2_tile": "field"})
    an = peaks_to_anomaly(m).dropna(subset=["anomaly"]).rename(columns={"field": "s2_tile", "anomaly": "control"})
    pad = tb["base"][tb["base"]["anomaly"].notna()].assign(o=lambda d: (d["anomaly"] <= P.CUT).astype(float))
    pad = pad.groupby(["s2_tile", "window_id"]).agg(paddy_mean=("anomaly", "mean"), paddy_bad=("o", "mean"), plots=("field", "size")).reset_index()
    t = an.merge(pad, on=["s2_tile", "window_id"])
    t = t[t["plots"] >= 5]
    t.to_csv(OUT / "k4_tile_seasons.csv", index=False)

    def corr(d, col):
        v = [(spearmanr(g["control"], g[col]).statistic, len(g)) for _, g in d.groupby("window_id") if len(g) >= 10]
        return float(np.average([a for a, _ in v], weights=[n for _, n in v]))
    tiles = t["s2_tile"].unique()
    idx = {k: g.index.to_numpy() for k, g in t.groupby("s2_tile")}
    rng = np.random.default_rng(0)
    out = []
    per = []
    for w, g in t.groupby("window_id"):
        per.append({"window_id": w, "tile_seasons": len(g), "control_false_alarm": float((g["control"] <= P.CUT).mean()), "control_median": g["control"].median(),
                    "spearman_mean": spearmanr(g["control"], g["paddy_mean"]).statistic, "spearman_bad": spearmanr(g["control"], g["paddy_bad"]).statistic})
    pd.DataFrame(per).to_csv(OUT / "k4_by_season.csv", index=False)
    print(pd.DataFrame(per).round(3).to_string(index=False), flush=True)
    for col in ("paddy_mean", "paddy_bad"):
        s = []
        for _ in range(P.BOOT):
            d = t.loc[np.concatenate([idx[k] for k in rng.choice(tiles, len(tiles), replace=True)])]
            s.append(corr(d, col))
        out.append({"with": col, "spearman": corr(t, col), "lo": float(np.nanquantile(s, .025)), "hi": float(np.nanquantile(s, .975)), "tile_seasons": len(t), "tiles": len(tiles)})
    pd.DataFrame(out).to_csv(OUT / "k4_shared_image.csv", index=False)
    print(pd.DataFrame(out).round(3).to_string(index=False), flush=True)


# ------------------------------------------------------------------------------------------------ K5

def _swap_other_tile(g, col, rng):
    out = g[col].to_numpy().copy()
    for w, x in g.groupby("window_id"):
        i = x.index.to_numpy()
        vals, tiles = x[col].to_numpy(), x["tile"].to_numpy()
        pick = rng.integers(0, len(i), len(i))
        for _ in range(20):
            bad = tiles[pick] == tiles
            if not bad.any():
                break
            pick[bad] = rng.integers(0, len(i), bad.sum())
        out[i] = vals[pick]
    return out


def _swap_neighbour(g, col, rng):
    """A random other plot in the block, same season. NaN when the block has one plot."""
    out = np.full(len(g), np.nan)
    v = g[col].to_numpy()
    for _, i in g.groupby(["window_id", "box"]).indices.items():
        if len(i) > 1:
            out[i] = v[i[(np.arange(len(i)) + rng.integers(1, len(i), len(i))) % len(i)]]
    return out


def k5(tb, workers) -> None:
    det, fp = tb["det"], tb["fp"]
    rng = np.random.default_rng(0)
    rows, jobs = [], []
    later = {"2024-03-27": "2025-04-03", "2024-10-17": "2025-10-15"}
    ids = det[["field", "window_id", "plot", "box"]]
    blk = det[["box", "window_id", "block"]].drop_duplicates(["box", "window_id"])
    for f, g0 in det.groupby("fold"):
        for key, g in (("optical", g0[g0["anomaly"].notna()]), ("radar", g0)):
            g = g.reset_index(drop=True)
            y = o_of(g) if key == "optical" else g["y"].to_numpy()
            win = g["window_id"].to_numpy()
            for col in ("plot", "block"):
                vals = []
                for _ in range(200):
                    s = g[col].to_numpy().copy()
                    for _, i in g.groupby("window_id").indices.items():
                        s[i] = s[rng.permutation(i)]
                    vals.append(P.wauc(y, s, win))
                rows.append({"placebo": "shuffled", "key": key, "fold": f, "score": col, "auc": float(np.mean(vals)), "lo": float(np.quantile(vals, .025)), "hi": float(np.quantile(vals, .975)), "real": P.wauc(y, g[col].to_numpy(), win)})
                x = g.assign(other=_swap_other_tile(g, col, rng))
                jobs.append((f"K5_other_tile_{key}_{col}", f, x, y, {"other": "other", "real": col}, [("real", "other")]))
            n = g.assign(neigh=_swap_neighbour(g, "plot", rng)).dropna(subset=["neigh"]).reset_index(drop=True)
            jobs.append((f"K5_neighbour_{key}", f, n, o_of(n) if key == "optical" else n["y"].to_numpy(), {"neighbour": "neigh", "real": "plot"}, [("real", "neighbour")]))
            # Time-reversed: later season's score on this season's key.
            parts = []
            for a, b in later.items():
                if FOLD[a] != f:
                    continue
                p = ids[ids["window_id"] == b][["field", "plot"]].rename(columns={"plot": "later_plot"})
                q = blk[blk["window_id"] == b][["box", "block"]].rename(columns={"block": "later_block"})
                parts.append(g[g["window_id"] == a].merge(p, on="field").merge(q, on="box"))
            if parts:
                t = pd.concat(parts, ignore_index=True)
                jobs.append((f"K5_time_reversed_{key}", f, t, o_of(t) if key == "optical" else t["y"].to_numpy(),
                             {"later_plot": "later_plot", "later_block": "later_block", "real_plot": "plot", "real_block": "block"}, [("real_plot", "later_plot"), ("real_block", "later_block")]))
    pd.DataFrame(rows).to_csv(OUT / "k5_shuffled.csv", index=False)
    print(pd.DataFrame(rows).round(3).to_string(index=False), flush=True)
    _run(jobs, "k5", workers)


# ------------------------------------------------------------------------------------------------ K6

def weighted_auc(y, s, w) -> float:
    d = pd.DataFrame({"y": y, "s": s, "w": w}).groupby("s", sort=True).apply(lambda g: pd.Series({"p": g.loc[g["y"] == 1, "w"].sum(), "n": g.loc[g["y"] == 0, "w"].sum()}), include_groups=False)
    below = d["n"].cumsum() - d["n"]
    return float(((below + d["n"] / 2) * d["p"]).sum() / (d["p"].sum() * d["n"].sum()))


def fast_weighted_auc(y, s, w) -> float:
    o = np.argsort(s, kind="mergesort")
    y, s, w = y[o], s[o], w[o]
    p, n = w * (y == 1), w * (y == 0)
    edges = np.r_[True, s[1:] != s[:-1]]
    gid = np.cumsum(edges) - 1
    gp, gn = np.bincount(gid, p), np.bincount(gid, n)
    below = np.cumsum(gn) - gn
    return float(((below + gn / 2) * gp).sum() / (gp.sum() * gn.sum()))


def wwauc(y, s, w, win) -> float:
    out = []
    for k in np.unique(win):
        m = win == k
        if 0 < y[m].sum() < m.sum():
            out.append((fast_weighted_auc(y[m], s[m], w[m]), y[m].sum()))
    return float(np.average([a for a, _ in out], weights=[n for _, n in out]))


def k6(det, workers) -> None:
    rng0 = np.random.default_rng(0)
    three = {k: k for k in ("plot", "block", "dip_block")}
    share = det.assign(readable=det["anomaly"].notna()).groupby("window_id")["readable"].agg(rows="size", readable="mean").reset_index()
    jobs, ipw, tip = [], [], []
    for f, g in det.groupby("fold"):
        g = g.reset_index(drop=True)
        miss = g["anomaly"].isna()
        jobs.append(("K6_score_on_no_value", f, g, miss.astype(int).to_numpy(), three, []))
        jobs.append(("K6_radar_with_value", f, g[~miss], g[~miss]["y"].to_numpy(), three, []))
        jobs.append(("K6_radar_without_value", f, g[miss], g[miss]["y"].to_numpy(), three, []))
        q = g.groupby("window_id")["plot"].transform(lambda s: pd.qcut(s.rank(method="first"), 5, labels=False))
        rate = g.assign(q=q, r=~miss).groupby(["tile", "window_id", "q"])["r"].transform("mean")
        h = g.assign(w=1 / rate)[~miss].reset_index(drop=True)
        y, win, tile, wt = o_of(h), h["window_id"].to_numpy(), h["tile"].to_numpy(), h["w"].to_numpy()
        idx = {t: np.where(tile == t)[0] for t in np.unique(tile)}
        keys = list(idx)
        for col in ("plot", "block", "dip_block"):
            s = h[col].to_numpy()
            bs = []
            for _ in range(P.BOOT):
                i = np.concatenate([idx[k] for k in rng0.choice(keys, len(keys), replace=True)])
                bs.append(wwauc(y[i], s[i], wt[i], win[i]))
            ipw.append({"fold": f, "score": col, "weighted_auc": wwauc(y, s, wt, win), "lo": float(np.nanquantile(bs, .025)), "hi": float(np.nanquantile(bs, .975)), "plain_auc": P.wauc(y, s, win)})
        # Tipping point.
        win_all = g["window_id"].to_numpy()
        for delta in (1, 2, 3, 5):
            for col in ("plot", "dip_block"):
                vals = []
                for _ in range(50):
                    yy = np.where(miss, 0, (g["anomaly"] <= P.CUT).astype(int))
                    for w in np.unique(win_all):
                        m = (win_all == w)
                        p = yy[m & ~miss.to_numpy()].mean()
                        ms = m & miss.to_numpy()
                        if ms.sum() == 0:
                            continue
                        top = g["plot"].to_numpy()[ms] >= np.median(g["plot"].to_numpy()[m])
                        lo, hi = 0.0, 1.0
                        for _ in range(40):
                            mid = (lo + hi) / 2
                            pt = mid * delta / (1 - mid + mid * delta)
                            if (top.mean() * pt + (1 - top.mean()) * mid) < p:
                                lo = mid
                            else:
                                hi = mid
                        pt = mid * delta / (1 - mid + mid * delta)
                        yy[ms] = rng0.random(ms.sum()) < np.where(top, pt, mid)
                    vals.append(P.wauc(yy, g[col].to_numpy(), win_all))
                tip.append({"fold": f, "score": col, "delta": delta, "auc_on_optical": float(np.mean(vals)), "low": float(np.min(vals)), "high": float(np.max(vals))})
    share.to_csv(OUT / "k6_readable.csv", index=False)
    print(share.round(3).to_string(index=False), flush=True)
    pd.DataFrame(ipw).to_csv(OUT / "k6_ipw.csv", index=False)
    print(pd.DataFrame(ipw).round(3).to_string(index=False), flush=True)
    pd.DataFrame(tip).to_csv(OUT / "k6_tipping.csv", index=False)
    print(pd.DataFrame(tip).round(3).to_string(index=False), flush=True)
    _run(jobs, "k6", workers)


def analyse(workers: int):
    tb = build()
    det = tb["det"]
    for name, fn in (("K1", lambda: k1(det, workers)), ("K2", lambda: k2(tb, workers)), ("K3", lambda: k3(tb, workers)),
                     ("K4", lambda: k4(tb)), ("K5", lambda: k5(tb, workers)), ("K6", lambda: k6(det, workers))):
        print(f"\n================ {name}", flush=True)
        fn()




# ------------------------------------------------------------------------------------------------ follow-ups, exploratory (written after K1-K6 were read)

def _within_tile_auc(y, s, win, tile) -> tuple:
    d = pd.DataFrame({"y": y, "s": s, "k": pd.Series(tile).astype(str).to_numpy() + "|" + win})
    v = [(roc_auc_score(g["y"], g["s"]), g["y"].sum()) for _, g in d.groupby("k") if 0 < g["y"].sum() < len(g) and g["s"].nunique() > 1]
    return float(np.average([a for a, _ in v], weights=[n for _, n in v])), len(v)


def followup(workers: int):
    from sklearn.linear_model import LogisticRegression
    tb = build()
    base, plots = tb["base"], regions(tb["plots"])
    rows = pd.read_parquet(OUT / "k2_rows.parquet")
    sides = plots.set_index("field")[["wilayah", "side", "line_km"]]
    rows = rows.join(sides, on="field")
    # F1: "missed" with a transplant before the next window opens, so possibly late rather than missed.
    m = base[base["flag"] == "missed_season"]
    f1 = m.groupby("window_id").agg(missed_rows=("field", "size"), gap_transplant=("late_days", "count"), median_days=("late_days", "median")).reset_index()
    f1["share"] = f1["gap_transplant"] / f1["missed_rows"]
    f1.to_csv(OUT / "k7_missed_gap.csv", index=False)
    print("F1 missed rows with a transplant before the next window\n", f1.round(3).to_string(index=False), flush=True)
    # F2: lateness on each key, within season and within tile-season; rate by quartile.
    out, qt = [], []
    for key, col in (("fixed", "anomaly"), ("aligned", "anom_aligned"), ("wide", "anom_wide")):
        x = rows[rows[col].notna() & rows["late_days"].notna()]
        for f, g in x.groupby("fold"):
            y = (g[col] <= P.CUT).astype(int).to_numpy()
            win, tl = g["window_id"].to_numpy(), g["tile"].to_numpy()
            ws, n = _within_tile_auc(y, g["late_days"].to_numpy(), win, tl)
            out.append({"key": key, "fold": f, "rows": len(g), "bad": int(y.sum()), "lateness_auc_season": P.wauc(y, g["late_days"].to_numpy(), win), "lateness_auc_tile": ws, "tile_seasons": n})
        qt.append(x.assign(bad=(x[col] <= P.CUT).astype(float)).groupby(["window_id", "late_q"])["bad"].mean().unstack("late_q").assign(key=key))
    pd.DataFrame(out).to_csv(OUT / "k7_lateness_by_key.csv", index=False)
    print("F2\n", pd.DataFrame(out).round(3).to_string(index=False), flush=True)
    pd.concat(qt).reset_index().to_csv(OUT / "k7_quartiles_by_key.csv", index=False)
    print(pd.concat(qt).round(3).to_string(), flush=True)
    # F3: the score and lateness.
    x = rows[rows["late_days"].notna()]
    f3 = pd.DataFrame([{"window_id": w, **{c: spearmanr(g["late_days"], g[c]).statistic for c in ("plot", "block", "dip_block", "dip_plot")}} for w, g in x.groupby("window_id")])
    f3.to_csv(OUT / "k7_score_lateness.csv", index=False)
    print("F3 Spearman with lateness\n", f3.round(3).to_string(index=False), flush=True)
    # F4: event tests on the re-read keys.
    r = rows.assign(pend=np.where(rows["wilayah"] == "III", "pendang", "rest"))
    ev = []
    for key, col in (("fixed", "anomaly"), ("aligned", "anom_aligned"), ("wide", "anom_wide")):
        r[f"o_{key}"] = (r[col] <= P.CUT).where(r[col].notna()).astype(float)
        ev.append({"test": "sep2024_pendang", "key": key, **did(r, f"o_{key}", "2024-03-27", "2025-04-03", side="pend", a="pendang")})
        ev.append({"test": "nov2025", "key": key, **did(r, f"o_{key}", "2025-10-15", "2024-10-17")})
    ev.append({"test": "sep2024_pendang", "key": "lateness", **did(r, "late_days", "2024-03-27", "2025-04-03", side="pend", a="pendang", median=True)})
    pd.DataFrame(ev).to_csv(OUT / "k7_events.csv", index=False)
    print("F4\n", pd.DataFrame(ev).round(4).to_string(index=False), flush=True)
    # F5: a plot's lateness in the same-type season a year earlier is known at the decision date. Does it add anything?
    wide = base.pivot(index="field", columns="window_id", values="late_days")
    prev = {"2025-04-03": "2024-03-27", "2025-10-15": "2024-10-17"}
    g = rows[rows["window_id"].isin(prev)].copy()
    g["hist_late"] = [wide.at[fl, prev[w]] for fl, w in zip(g["field"], g["window_id"])]
    g["logit"] = np.log(np.clip(g["plot"], 1e-4, 1 - 1e-4) / (1 - np.clip(g["plot"], 1e-4, 1 - 1e-4)))
    jobs = []
    for name, col in (("radar", None), ("fixed", "anomaly"), ("aligned", "anom_aligned")):
        h = g if col is None else g[g[col].notna()]
        h = h.reset_index(drop=True)
        y = h["y"].to_numpy() if col is None else (h[col] <= P.CUT).astype(int).to_numpy()
        hl = h["hist_late"].to_numpy(dtype=float)
        combo = np.zeros(len(h))
        for half in ("A", "B"):
            tr, te = h["half"].to_numpy() != half, h["half"].to_numpy() == half
            med = np.nanmedian(hl[tr])
            X = np.c_[h["logit"].to_numpy(), np.nan_to_num(hl, nan=med) / 30.0]
            lr = LogisticRegression().fit(X[tr], y[tr])
            combo[te] = lr.predict_proba(X[te])[:, 1]
            print(f"  {name} half {half}: coef score {lr.coef_[0][0]:.3f}, lateness per 30 days {lr.coef_[0][1]:.3f}", flush=True)
        h = h.assign(hist_filled=np.nan_to_num(hl, nan=np.nanmedian(hl)), combo=combo)
        jobs.append((f"K7_hist_late_{name}", "2025", h, y, {"plot": "plot", "hist_late": "hist_filled", "plot_plus_late": "combo", "dip_block": "dip_block"},
                     [("plot_plus_late", "plot"), ("hist_late", "dip_block"), ("plot_plus_late", "dip_block")]))
    _run(jobs, "k7", workers)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("stage", choices=["extract", "analyse", "followup"])
    ap.add_argument("--workers", type=int, default=6)
    a = ap.parse_args()
    {"extract": extract, "analyse": analyse, "followup": followup}[a.stage](a.workers)
