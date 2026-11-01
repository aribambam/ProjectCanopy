"""Mid-season monitoring score for the season currently under way.

Credit-scoring analogy: the pre-season score is an application score (it
knows only history); this is a behavioural score -- it also sees how THIS
season is going. A 4 Oct run in canopy.evaluation.nowcast gave ~0.77 / 0.87
at 90 days, but for another model, checkpoint and population (all fields,
equal-weighted); the served configuration here has not been re-tested (audit
30 Oct, R-4). A monitoring product, deliberately kept separate from the
credit score.

How it is produced:
1. The current regional season is the trailing window the label pipeline
   drops (its outcome is unknown). DAYS = archive end - its start.
2. The model is trained on every past labelled season, scored at the same
   DAYS checkpoint (history at the checkpoint + this season's radar so far),
   with the production model family and settings (fixed XGBoost).
3. Each plot in the current season is scored from readings up to the end of
   the archive. Plots the credit score holds back (routing v2: no recent planting or too little history)
   are held back here too.

Display bands are a presentation choice (documented, not tuned): no planting
flood seen yet; riskiest 10% "falling behind"; next 20% "watch"; rest "on track".
"""

import json
from pathlib import Path

import numpy as np
import pandas as pd

from canopy.data.plots import load_mada_candidates
from canopy.evaluation.nowcast import EARLY_FEATURES, early_season_features, nowcast_table
from canopy.features.canonical import cluster_canonical_events
from canopy.features.credit_features import canonical_event_summary
from canopy.features.seasons import detect_plot_seasons
from canopy.labels.proxy_labels import build_season_labels
from canopy.labels.training import assert_no_leakage, compute_trailing_features
from canopy.labels.windows import align_windows, detect_regional_windows
from canopy.models.dataset import AGRONOMIC_FEATURES, EXCLUDED_WINDOW, X_y
from canopy.models.train import FIXED_XGB, N_BAGS, fit_bagged_xgb

TIMESERIES_DIR = Path("data/timeseries")
SCORES_PATH = Path("data/scores/scores.csv")
OUT_PATH = Path("data/scores/monitoring.csv")
META_PATH = Path("data/scores/monitoring_meta.json")
ARCHIVE_START = pd.Timestamp("2021-01-01")
BANDS = ((0.10, "Falling behind"), (0.30, "Watch"))   # cumulative rank shares
MONITORING_FEATURES = list(AGRONOMIC_FEATURES) + list(EARLY_FEATURES)


def run(log=print) -> pd.DataFrame:
    plots = load_mada_candidates()
    ts = {n: pd.read_parquet(TIMESERIES_DIR / f"{n}.parquet") for n in plots["name"]}
    seasons = {n: detect_plot_seasons(ts[n])[0] for n in plots["name"]}
    pooled = [(n, canonical_event_summary(c)) for n in plots["name"]
              for c in cluster_canonical_events(seasons[n], tolerance_days=30)]
    windows, current = detect_regional_windows(pooled, ARCHIVE_START)
    if current is None:
        raise RuntimeError("no season in progress at the end of the archive")
    windows, _ = align_windows(windows)
    archive_end = max(t["date"].max() for t in ts.values())
    days = int((archive_end - current.start).days)
    log(f"current season opened {current.start.date()}; archive ends {archive_end.date()} -> day {days}")

    # 1. train on past seasons at the same checkpoint
    labels = build_season_labels(plots, seasons, ts, windows)
    train = nowcast_table(plots, ts, days, labels, windows)
    train = train[train["window_id"] != EXCLUDED_WINDOW].reset_index(drop=True)
    X_tr, y_tr = X_y(train, MONITORING_FEATURES)
    model, best, _ = fit_bagged_xgb(X_tr, y_tr, train["plot"].to_numpy())
    log(f"trained on {len(train)} past field-seasons ({int(train.label.sum())} bad) at day {days}")

    # 2. score the current season with readings up to the archive end only
    cutoff = archive_end + pd.Timedelta(days=1)
    hist, _, max_hist = compute_trailing_features(plots, seasons, ts, cutoff)
    assert_no_leakage(max_hist, cutoff, context="monitoring history")
    hist = hist.set_index("plot")
    routes = pd.read_csv(SCORES_PATH).set_index("plot")["route"] if SCORES_PATH.exists() else None
    rows = []
    for name in plots["name"]:
        e = early_season_features(ts[name], current.start, cutoff)
        row = {"plot": name, "days_into_season": days,
               **{f: hist.loc[name, f] for f in AGRONOMIC_FEATURES}, **{f: e[f] for f in EARLY_FEATURES}}
        row["route"] = routes.get(name, "auto") if routes is not None else "auto"
        rows.append(row)
    cur = pd.DataFrame(rows)
    scored = cur["route"] == "auto"
    X, _ = X_y(cur.assign(label=0), MONITORING_FEATURES)
    cur["score"] = np.where(scored, model.predict_proba(X)[:, 1], np.nan)
    cur.loc[scored, "rank"] = cur.loc[scored, "score"].rank(ascending=False, method="first")
    n = int(scored.sum())

    def band(r):
        if r["route"] != "auto":
            return "Held back"
        if not r["flood_seen"] >= 0.5:
            return "No planting flood yet"
        share = r["rank"] / n
        for cut, name in BANDS:
            if share <= cut:
                return name
        return "On track"
    cur["status"] = cur.apply(band, axis=1)

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    keep = ["plot", "days_into_season", "route", "score", "rank", "status", *EARLY_FEATURES]
    cur[keep].to_csv(OUT_PATH, index=False)
    META_PATH.write_text(json.dumps({
        "season_start": str(current.start.date()), "archive_end": str(archive_end.date()), "days": days,
        "trained_on_rows": len(train), "trained_on_bad": int(train.label.sum()),
        "model": {"family": "xgboost", **FIXED_XGB, "bags": N_BAGS}, "features": MONITORING_FEATURES,
        "bands": [{"top_share": c, "label": l} for c, l in BANDS],
        # The ~0.77 / 0.87 once quoted here came from a 4 Oct run with another
        # model, checkpoint and population (audit 30 Oct, R-4); never re-tested.
        "tested_accuracy_note": "Not re-tested for this model and checkpoint. Experimental.",
    }, indent=2))
    log(f"scored {n} fields (held back {len(cur) - n}); status counts: {cur.status.value_counts().to_dict()}")
    return cur
