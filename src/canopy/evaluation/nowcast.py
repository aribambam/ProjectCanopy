"""In-season early-warning score (experimental, 2026-10-04).

The pre-season score predicts a season's outcome from the plot's history
only, and history-based features have plateaued (within-season AUC ~0.65 /
0.72). Most bad seasons are probably driven by what happens IN the season.
This scores the same (plot, window) labels at a checkpoint DAYS after the
regional window opens, using the plot's history plus what the radar has
already seen this season:

  flood_seen            the series has gone below the planting-flood threshold
  min_vh_db             darkest smoothed reading so far this season
  days_to_flood         window start -> darkest reading (planting delay)
  rise_since_min_db     latest reading minus the darkest (crop establishment)
  rise_rate_db_per_day  that rise per day since the darkest reading
  last_vh_db            latest smoothed reading before the checkpoint

Firewall: every early feature is computed from readings strictly before the
checkpoint (the series is truncated BEFORE smoothing, so the centred median
can't peek ahead), and history features use compute_trailing_features at the
checkpoint, which keeps only seasons finished before it. assert_no_leakage
runs on both. Labels are the production labels (the season's eventual
outcome), so this is the same prediction target, earlier information.

Use case: portfolio monitoring / early warning (the "C score" use raised in
the expert interviews), alongside -- not instead of -- the pre-season score.
"""

import numpy as np
import pandas as pd

from canopy.evaluation import robustness as R
from canopy.features.seasons import DIP_VH_THRESHOLD_DB, detect_plot_seasons, smooth
from canopy.labels.training import assert_no_leakage, compute_trailing_features
from canopy.models.dataset import AGRONOMIC_FEATURES, EXCLUDED_WINDOW, X_y
from canopy.models.metrics import compute_metrics
from sklearn.metrics import roc_auc_score

EARLY_FEATURES = ("flood_seen", "min_vh_db", "days_to_flood", "rise_since_min_db",
                  "rise_rate_db_per_day", "last_vh_db")
LOOKBACK_DAYS = 30   # a planting flood can start shortly before the regional wave


def early_season_features(ts: pd.DataFrame, start: pd.Timestamp, checkpoint: pd.Timestamp) -> dict:
    """Per track on readings in [start - LOOKBACK_DAYS, checkpoint), then
    averaged across tracks (each track is an independent witness)."""
    per_track = []
    for _, tdf in ts.groupby(["orbit_pass", "relative_orbit"]):
        tdf = tdf[tdf["date"] < checkpoint].sort_values("date").reset_index(drop=True)
        if len(tdf) < 3:
            continue
        sm = pd.Series(smooth(tdf["VH"]), index=tdf.index)
        win = tdf["date"] >= start - pd.Timedelta(days=LOOKBACK_DAYS)
        if win.sum() < 2:
            continue
        sw, dw = sm[win], tdf.loc[win, "date"]
        i_min = sw.idxmin()
        mn, d_min = float(sw[i_min]), dw[i_min]
        last, d_last = float(sw.iloc[-1]), dw.iloc[-1]
        dt = (d_last - d_min).days
        per_track.append({
            "flood_seen": float(mn < DIP_VH_THRESHOLD_DB),
            "min_vh_db": mn,
            "days_to_flood": float((d_min - start).days) if mn < DIP_VH_THRESHOLD_DB else np.nan,
            "rise_since_min_db": last - mn,
            "rise_rate_db_per_day": (last - mn) / dt if dt > 0 else np.nan,
            "last_vh_db": last,
            "_max_date": tdf["date"].max(),
        })
    if not per_track:
        return {k: np.nan for k in EARLY_FEATURES} | {"_max_date": pd.NaT}
    df = pd.DataFrame(per_track)
    out = {k: float(np.nanmean(df[k])) if df[k].notna().any() else np.nan for k in EARLY_FEATURES}
    out["_max_date"] = df["_max_date"].max()
    return out


def nowcast_table(plots, ts_by_plot, days: int, labels: pd.DataFrame, windows: list) -> pd.DataFrame:
    """One row per labelled (plot, window): history features at the checkpoint
    + early-season features + the label. Firewall asserted per window."""
    seasons = {n: detect_plot_seasons(ts_by_plot[n])[0] for n in plots["name"]}
    lab = labels.set_index(["plot", "window_id"])
    rows = []
    for w in windows:
        cp = w.start + pd.Timedelta(days=days)
        hist, _, max_hist = compute_trailing_features(plots, seasons, ts_by_plot, cp)
        assert_no_leakage(max_hist, cp, context=f"nowcast history {w.window_id}+{days}d")
        hist = hist.set_index("plot")
        for name in plots["name"]:
            if (name, w.window_id) not in lab.index or name not in hist.index:
                continue
            e = early_season_features(ts_by_plot[name], w.start, cp)
            if pd.notna(e["_max_date"]):
                assert_no_leakage(e["_max_date"], cp, context=f"nowcast early {name}/{w.window_id}")
            r = lab.loc[(name, w.window_id)]
            rows.append({"plot": name, "window_id": w.window_id, "label": int(r["label"]),
                         "criteria_flags": r["criteria_flags"],
                         **{f: hist.loc[name, f] for f in AGRONOMIC_FEATURES},
                         **{f: e[f] for f in EARLY_FEATURES}})
    return pd.DataFrame(rows)


def run_nowcast(days_list=(30, 60, 90), sigma_db: float = 0.0, seed: int = 0,
                models=("xgb_fixed", "logreg_fixed"), ts_dir="data/timeseries") -> list:
    """For each checkpoint and model: within-season and pooled AUC on both
    rolling folds, plus within-season AUC on the weak-crop labels alone (a
    'missed season' is partly visible early simply as no flood yet)."""
    plots, ts = R.load_series(ts_dir)
    ts = R.jitter(ts, sigma_db, seed)
    seasons = {n: detect_plot_seasons(ts[n])[0] for n in plots["name"]}
    from canopy.features.canonical import cluster_canonical_events
    from canopy.features.credit_features import canonical_event_summary
    from canopy.labels.proxy_labels import build_season_labels
    from canopy.labels.windows import align_windows, detect_regional_windows
    pooled = [(n, canonical_event_summary(c)) for n in plots["name"]
              for c in cluster_canonical_events(seasons[n], tolerance_days=30)]
    windows, _ = detect_regional_windows(pooled, R.ARCHIVE_START)
    windows, _ = align_windows(windows)
    labels = build_season_labels(plots, seasons, ts, windows)

    out = []
    for days in days_list:
        tab = nowcast_table(plots, ts, days, labels, windows)
        tab = tab[tab["window_id"] != EXCLUDED_WINDOW]
        feats = list(AGRONOMIC_FEATURES) + list(EARLY_FEATURES)
        for model in models:
            for f in R.FOLDS:
                tr = tab[tab["window_id"] <= f.train_through].reset_index(drop=True)
                te = tab[tab["window_id"].isin(f.test)].reset_index(drop=True)
                fitted, _, _ = R.SELECTORS[model](*X_y(tr, feats), tr["plot"].to_numpy())
                X, y = X_y(te, feats)
                p = fitted.predict_proba(X)[:, 1]
                within, within_weak = [], []
                for w in f.test:
                    m = (te["window_id"] == w).to_numpy()
                    if 0 < y[m].sum() < m.sum():
                        within.append(roc_auc_score(y[m], p[m]))
                    weak = m & te["criteria_flags"].isin(["none", "amplitude_shortfall",
                                                          "amplitude_shortfall,flood_damage"]).to_numpy()
                    if 0 < y[weak].sum() < weak.sum():
                        within_weak.append(roc_auc_score(y[weak], p[weak]))
                met = compute_metrics(y, p)
                out.append({"days": days, "model": model, "fold": f.name, "seed": seed, "sigma_db": sigma_db,
                            "auc_within": float(np.mean(within)) if within else np.nan,
                            "auc_within_weakcrop": float(np.mean(within_weak)) if within_weak else np.nan,
                            "auc": met["auc_roc"], "pr_auc": met["pr_auc"], "prevalence": met["prevalence"],
                            "test_pos": met["n_positive"]})
    return out
