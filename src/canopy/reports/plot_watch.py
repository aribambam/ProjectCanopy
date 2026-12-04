"""Plot watch: the Monitor desk as an early warning on each loan's plot, from the satellite alone (1 Dec 2026).

Arielle's scope (UAT round 1): mid-season, Canopy has the plot's radar record, not the farmer's phone or repayment
records, so the Monitor shows how each plot is doing: its status, its rank among the loans and the places it gained or
lost in two weeks, its radar line this season against its own past seasons and its district, and whether its
neighbours are flagged too. Calling the farmer and holding the second tranche are the lender's own business and left out.

Until the 2026 test (E4) is read, the season under way stays sealed, so the desk shows a REPLAY of the last unsealed
main season: the radar archive is cut at the replay date before anything else runs, so the run sees exactly what the
Monitor would have seen that day. The steps are canopy.reports.monitoring's own: the in-progress season is found from
the cut archive, the mid-season model is trained on the earlier seasons at the same checkpoint (fixed XGBoost, bagged),
and each plot is scored from readings up to the replay date. The same is run two weeks earlier for the moves. No
reading on or after the E4 seal date is ever loaded, and no outcome of the replayed season is read or computed.

Output: data/scores/plot_watch.json, served by /api/monitoring (statuses) and /api/plot-watch (radar lines).
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd

from canopy.data.plots import load_mada_candidates
from canopy.evaluation.nowcast import EARLY_FEATURES, LOOKBACK_DAYS, early_season_features, nowcast_table
from canopy.features.canonical import cluster_canonical_events
from canopy.features.credit_features import canonical_event_summary
from canopy.features.seasons import detect_plot_seasons, smooth
from canopy.labels.proxy_labels import build_season_labels
from canopy.labels.training import assert_no_leakage, compute_trailing_features
from canopy.labels.windows import align_windows, detect_regional_windows
from canopy.models.dataset import AGRONOMIC_FEATURES, EXCLUDED_WINDOW, X_y
from canopy.models.train import FIXED_XGB, N_BAGS, fit_bagged_xgb
from canopy.reports.monitoring import ARCHIVE_START, BANDS, MONITORING_FEATURES, SCORES_PATH, TIMESERIES_DIR
from canopy.reports.served import E4_SEAL_FROM

OUT_PATH = Path("data/scores/plot_watch.json")
REPLAY_DATE = pd.Timestamp("2026-01-11")   # day 100 of the Oct 2025 season, the last unsealed main season
BEFORE_DAYS = 14                           # the moves are against the reading two weeks earlier
CURVE_STEP, CURVE_END = 4, 160             # radar lines on a 4-day grid from 30 days before the season opens


def _score(plots, full, archive_end, log):
    """canopy.reports.monitoring.run's steps on the archive cut at archive_end; returns (table, season window, windows, day)."""
    ts = {n: t[t["date"] <= archive_end].reset_index(drop=True) for n, t in full.items()}
    seasons = {n: detect_plot_seasons(ts[n])[0] for n in plots["name"]}
    pooled = [(n, canonical_event_summary(c)) for n in plots["name"] for c in cluster_canonical_events(seasons[n], tolerance_days=30)]
    windows, current = detect_regional_windows(pooled, ARCHIVE_START)
    if current is None:
        raise RuntimeError(f"no season in progress on {archive_end.date()}")
    windows, _ = align_windows(windows)
    days = int((archive_end - current.start).days)
    labels = build_season_labels(plots, seasons, ts, windows)
    train = nowcast_table(plots, ts, days, labels, windows)
    train = train[train["window_id"] != EXCLUDED_WINDOW].reset_index(drop=True)
    X_tr, y_tr = X_y(train, MONITORING_FEATURES)
    model, _, _ = fit_bagged_xgb(X_tr, y_tr, train["plot"].to_numpy())
    cutoff = archive_end + pd.Timedelta(days=1)
    hist, _, max_hist = compute_trailing_features(plots, seasons, ts, cutoff)
    assert_no_leakage(max_hist, cutoff, context="plot watch history")
    hist = hist.set_index("plot")
    routes = pd.read_csv(SCORES_PATH).set_index("plot")["route"] if SCORES_PATH.exists() else None
    rows = []
    for n in plots["name"]:
        e = early_season_features(ts[n], current.start, cutoff)
        rows.append({"plot": n, **{f: hist.loc[n, f] for f in AGRONOMIC_FEATURES}, **{f: e[f] for f in EARLY_FEATURES},
                     "route": routes.get(n, "auto") if routes is not None else "auto"})
    cur = pd.DataFrame(rows)
    ok = cur["route"] == "auto"
    X, _ = X_y(cur.assign(label=0), MONITORING_FEATURES)
    cur["score"] = np.where(ok, model.predict_proba(X)[:, 1], np.nan)
    cur.loc[ok, "rank"] = cur.loc[ok, "score"].rank(ascending=False, method="first")
    n_ok = int(ok.sum())

    def band(r):
        if r["route"] != "auto":
            return "Held back"
        if not r["flood_seen"] >= 0.5:
            return "No planting flood yet"
        for cut, name in BANDS:
            if r["rank"] / n_ok <= cut:
                return name
        return "On track"
    cur["status"] = cur.apply(band, axis=1)
    log(f"{archive_end.date()}: season {current.start.date()}, day {days}; trained on {len(train)} past field-seasons; "
        f"{cur.status.value_counts().to_dict()}")
    return cur.set_index("plot"), current, windows, days, len(train), int(train.label.sum())


def _curve(t, start, end_day, cut=None):
    """Smoothed VH (dB) per track from 30 days before start to end_day, interpolated onto the grid, then averaged."""
    grid = np.arange(-LOOKBACK_DAYS, CURVE_END + 1, CURVE_STEP)
    out = []
    for _, d in t.groupby(["orbit_pass", "relative_orbit"]):
        d = d.sort_values("date")
        if cut is not None:
            d = d[d["date"] < cut]   # truncated before smoothing, as the mid-season features are
        d = d.reset_index(drop=True)
        if len(d) < 3:
            continue
        sm, x = smooth(d["VH"]), (d["date"] - start).dt.days.to_numpy()
        m = (x >= -LOOKBACK_DAYS - 12) & (x <= end_day + 12)
        if m.sum() < 3:
            continue
        g = grid[grid <= min(end_day, x[m].max())]
        out.append(np.interp(g, x[m], sm[m], left=np.nan, right=np.nan))
    if not out:
        return []
    arr = np.full((len(out), max(len(o) for o in out)), np.nan)
    for i, o in enumerate(out):
        arr[i, :len(o)] = o
    with np.errstate(all="ignore"):
        v = np.nanmean(arr, axis=0)
    return [None if np.isnan(x) else round(float(x), 1) for x in v]


def run(replay_date: pd.Timestamp = REPLAY_DATE, log=print) -> dict:
    seal = pd.Timestamp(E4_SEAL_FROM)
    if replay_date >= seal:
        raise ValueError(f"the replay date {replay_date.date()} is in the sealed season (from {seal.date()})")
    plots = load_mada_candidates()
    full = {}
    for n in plots["name"]:
        t = pd.read_parquet(TIMESERIES_DIR / f"{n}.parquet")
        full[n] = t[t["date"] < seal].reset_index(drop=True)   # never hold a sealed reading
    now, win, windows, days, n_train, n_bad = _score(plots, full, replay_date, log)
    before, _, _, days0, _, _ = _score(plots, full, replay_date - pd.Timedelta(days=BEFORE_DAYS), log)
    past = sorted([w for w in windows if w.start < win.start and w.start.month in (9, 10, 11)], key=lambda w: w.start)[-2:]
    _i = lambda v: None if pd.isna(v) else int(v)
    _f = lambda v, dp: None if pd.isna(v) else round(float(v), dp)
    rows, curves = [], {}
    for n in plots["name"]:
        r, r0 = now.loc[n], before.loc[n]
        rows.append({"plot": n, "route": r["route"], "status": r["status"], "status_before": r0["status"],
                     "rank": _i(r["rank"]), "rank_before": _i(r0["rank"]), "score": _f(r["score"], 4),
                     "days_to_flood": _i(r["days_to_flood"]), "rise_since_min_db": _f(r["rise_since_min_db"], 2),
                     "flood_seen": _f(r["flood_seen"], 2), "min_vh_db": _f(r["min_vh_db"], 2)})
        curves[n] = {"c": _curve(full[n], win.start, days, cut=replay_date + pd.Timedelta(days=1)),
                     "p": [_curve(full[n], w.start, CURVE_END) for w in past]}
    out = {"meta": {"replay": True, "season_start": str(win.start.date()), "archive_end": str(replay_date.date()),
                    "days": days, "days_before": days0, "past_seasons": [str(w.start.date()) for w in past],
                    "sealed_from": str(seal.date()), "trained_on_rows": n_train, "trained_on_bad": n_bad,
                    "model": {"family": "xgboost", **FIXED_XGB, "bags": N_BAGS}, "features": MONITORING_FEATURES,
                    "bands": [{"top_share": c, "label": l} for c, l in BANDS], "live": False,
                    "tested_accuracy_note": "Not re-tested for this model and checkpoint. Experimental.",
                    "curve_grid_from": -LOOKBACK_DAYS, "curve_step": CURVE_STEP},
           "plots": rows, "curves": curves}
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(out, separators=(",", ":")))
    log(f"wrote {OUT_PATH} ({len(rows)} plots)")
    return out


def drawn_watch(meta: dict, fields: list) -> dict | None:
    """A new applicant's own fields, as saved on the case by an officer, read the way the replay reads a loan (5 Dec,
    edge case 3: an approved new applicant had nothing to watch). fields = [(geometry, area_ha), ...].

    Only the radar cached when the field was saved is read (data/drawn); this never calls Earth Engine, so a field
    with no cached radar is skipped. Readings on or after the seal are dropped, and the season line stops at the
    replay date, as for every loan. No rank or status: the season model was trained on the 250 m blocks, not on drawn
    fields, so the line is shown to judge by eye. Several fields make one line, the area-weighted mean of each field's
    line; the planting-flood timing and growth are the largest field's."""
    from shapely.geometry import shape
    from canopy.data.drawn_plot import DRAWN_DIR, outline_key

    seal, start = pd.Timestamp(meta["sealed_from"]), pd.Timestamp(meta["season_start"])
    cut = pd.Timestamp(meta["archive_end"]) + pd.Timedelta(days=1)
    got = []
    for g, ha in fields:
        geom = shape(g)
        cached = sorted(DRAWN_DIR.glob(f"{outline_key(geom)}_*.parquet"))
        if not cached:
            continue
        t = pd.read_parquet(cached[-1])
        t = t[t["date"] < seal].reset_index(drop=True)   # never hold a sealed reading
        got.append({"geom": geom, "ha": float(ha or 0), "t": t,
                    "c": _curve(t, start, meta["days"], cut=cut),
                    "p": [_curve(t, pd.Timestamp(d), CURVE_END) for d in meta["past_seasons"]]})
    if not got:
        return None

    def wmean(lines, w):
        n = max((len(x) for x in lines), default=0)
        out = []
        for i in range(n):
            v = [(x[i], k) for x, k in zip(lines, w) if i < len(x) and x[i] is not None]
            out.append(round(sum(a * k for a, k in v) / sum(k for _, k in v), 1) if v and sum(k for _, k in v) > 0 else None)
        return out

    w = [g["ha"] or 1.0 for g in got]
    big = max(got, key=lambda g: g["ha"])
    e = early_season_features(big["t"], start, cut)
    _f = lambda v, dp: None if v is None or pd.isna(v) else round(float(v), dp)
    from shapely.ops import unary_union
    c = unary_union([g["geom"] for g in got]).centroid
    return {"c": wmean([g["c"] for g in got], w), "p": [wmean([g["p"][k] for g in got], w) for k in range(len(meta["past_seasons"]))],
            "drawn": {"fields": len(got), "area_ha": round(sum(g["ha"] for g in got), 2), "lat": round(c.y, 6), "lon": round(c.x, 6),
                      "days_to_flood": None if pd.isna(e.get("days_to_flood", np.nan)) else int(e["days_to_flood"]),
                      "rise_since_min_db": _f(e.get("rise_since_min_db"), 2), "flood_seen": _f(e.get("flood_seen"), 2)}}
