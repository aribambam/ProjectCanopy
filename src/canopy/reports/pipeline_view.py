"""Data for the dashboard's "How it's built" view.

Re-runs the real pipeline code on one plot and returns every intermediate
step, so the view shows what the implementation actually does rather than a
description of it. Nothing here re-implements a pipeline rule: smoothing,
extrema, dip test, season building, confidence, canonical clustering and
feature computation are all the production functions, called directly.
Code excerpts are read from those same functions with inspect, so they can't
drift from what runs.
"""

import inspect
import json
from pathlib import Path

import numpy as np
import pandas as pd

from canopy.features import seasons as S
from canopy.features.credit_features import compute_plot_features
from canopy.labels import training as T
from canopy.models import dataset as D

TIMESERIES_DIR = Path("data/timeseries")
TRAINING_TABLE = Path("data/training/training_table.csv")
LABELS_PATH = Path("data/labels/season_labels.csv")
METRICS_PATH = Path("data/models/metrics.json")
from canopy.reports.served import SERVED_META_FILE, SERVED_MODEL, before_seal  # noqa: E402

SERVED_META = SERVED_META_FILE      # the CNN since 2026-10-11, unless the dip rule is switched on
HOLDOUT_RUNS = "data/evaluation/deep_holdout_runs{sfx}.csv"
SEED_RUNS = Path("data/evaluation/d_compare_seeds.csv")
SEED_RUNS_SUFFIX = "_serving90_c2"     # the configuration d_compare.py's contender C trained


def _holdout_summary(lead_days: int, suffix: str = None) -> dict:
    """Fresh hold-out (notebooks/deep_holdout.py) for the served configuration:
    per year, the un-jittered score and the jittered runs' range, for the CNN
    and the logistic baseline it was compared with."""
    path = Path(HOLDOUT_RUNS.format(sfx=suffix or (f"_lead{lead_days}" if lead_days else "")))
    if not path.exists():
        return {}
    h = pd.read_csv(path, dtype={"fold": str})
    out = {}
    for v in ("cnn_seq_feat", "dip_rule", "lr_hist_584", "lr_hist_all"):
        out[v] = {}
        for f, g in h[h["variant"] == v].groupby("fold"):
            det, jit = g[g["sigma_db"] == 0], g[g["sigma_db"] > 0]["auc_within_w_served"]
            out[v][f] = {"auc": float(det["auc_within_w_served"].iloc[0]), "lo": None if jit.empty else float(jit.min()),
                         "hi": None if jit.empty else float(jit.max()),
                         "caught_5": float(det["caught_5_served"].iloc[0]), "bad": int(det["test_pos_served"].iloc[0]),
                         "rows": int(det["test_n_served"].iloc[0])}
    return out


def _seed_average(suffix: str = None):
    """The served configuration trained 3 separate times (notebooks/d_compare.py,
    contender C): per year the mean and range of the un-jittered AUC. Reported
    beside the pre-registered headline, which stays the first training (seed 0).
    None unless those runs are of the configuration being served."""
    if suffix != SEED_RUNS_SUFFIX or not SEED_RUNS.exists():
        return None
    s = pd.read_csv(SEED_RUNS, dtype={"fold": str})
    s = s[s["model"] == "C"]
    return {f: {"mean": float(g["auc"].mean()), "lo": float(g["auc"].min()), "hi": float(g["auc"].max()),
                "runs": len(g)} for f, g in s.groupby("fold")}


def _test_results(suffix: str = None):
    """The How tab's results card, read from the saved outputs of stages A and E
    (docs/preregistration-2026-11-01.md). None unless every file exists."""
    ev = Path("data/evaluation")
    need = [ev / "e1_auc.csv", ev / f"a2_baselines_paired{suffix}.csv"]
    avg = _seed_average(suffix)
    if avg is None or not all(p.exists() for p in need):
        return None
    e1 = pd.read_csv(need[0], dtype={"fold": str})
    e1 = e1[e1["set"] == "optical"]
    a2 = pd.read_csv(need[1], dtype={"fold": str})
    a2 = a2[a2["baseline"] == "dip_depth"].set_index("fold")
    pick = lambda g, m: g[g["model"] == m].iloc[0]
    ci = lambda r: {"auc": float(r["auc"]), "lo": float(r["lo"]), "hi": float(r["hi"])}
    years = sorted(avg)
    optical = {y: {"model": ci(pick(e1[e1["fold"] == y], "cnn")), "rule": ci(pick(e1[e1["fold"] == y], "dip_depth"))} for y in years}
    out = {
        "years": years,
        "radar": {y: {"model": {"auc": avg[y]["mean"]}, "rule": {"auc": float(a2.at[y, "baseline_auc"])}} for y in years},
        "optical": optical,
        # the pre-set reading of E1, and a paired interval above 0 in both years against the rule
        "signal_real": all(optical[y]["model"]["lo"] > 0.5 for y in years),
        "beats_rule_radar": bool((a2["lo"] > 0).all()),
    }
    # Stage K: how much more often the latest-planted quarter of plots reads bad on the Sentinel-2 label.
    q = ev / "k2_quartiles.csv"
    if q.exists():
        k = pd.read_csv(q)
        k = k[k["late_q"].astype(str).isin(["0.0", "1.0", "2.0", "3.0"])]
        latest = k["late_q"].astype(str) == "3.0"
        rest = k[~latest].groupby("window_id")["optical_bad"].mean()
        ratio = k[latest].set_index("window_id")["optical_bad"] / rest
        out["late_planting"] = {"low": float(ratio.min()), "high": float(ratio.max())}
    checks = ev / "e4_checks.csv"
    if checks.exists():
        c = pd.read_csv(checks).iloc[0]
        out["final_test"] = {"share": float(c["share"]), "needed": 0.80}
    return out


def _d(ts):
    return None if ts is None or pd.isna(ts) else pd.Timestamp(ts).strftime("%Y-%m-%d")


def _excerpt(fn, start_marker=None, n_lines=None):
    """Source of a production function, optionally from a marker line on."""
    src = inspect.getsource(fn)
    lines = src.splitlines()
    if start_marker:
        idx = next((i for i, l in enumerate(lines) if start_marker in l), 0)
        lines = lines[idx:]
    if n_lines:
        lines = lines[:n_lines]
    return {
        "where": f"{fn.__module__.replace('.', '/')}.py :: {fn.__name__}",
        "code": "\n".join(lines),
    }


def _track_steps(track_df, track_name):
    """Every intermediate quantity detect_track_seasons computes, in order."""
    dates = track_df["date"].to_numpy()
    raw = track_df["VH"].to_numpy()
    smoothed = S.smooth(track_df["VH"])
    minima, maxima = S.local_extrema(smoothed, raw)
    dips = set(S.transplant_dip_indices(smoothed, minima, maxima))

    # Per-minimum verdict, using the same comparisons transplant_dip_indices makes.
    minima_info = []
    for i in minima:
        prev = [m for m in maxima if m < i]
        drop = smoothed[prev[-1]] - smoothed[i] if prev else ((max(smoothed[:i]) - smoothed[i]) if i > 0 else None)
        dark = smoothed[i] < S.DIP_VH_THRESHOLD_DB
        sharp = drop is None or drop >= S.DIP_MIN_DROP_DB
        minima_info.append({
            "i": int(i), "date": _d(dates[i]), "value": round(float(smoothed[i]), 2),
            "drop": None if drop is None else round(float(drop), 2),
            "dark": bool(dark), "sharp": bool(sharp), "is_dip": i in dips,
        })

    seasons, rejections = S.detect_track_seasons(track_df.reset_index(drop=True), track_name)
    return {
        "track": track_name,
        "dates": [_d(x) for x in dates],
        "raw": [round(float(x), 2) for x in raw],
        "smoothed": [round(float(x), 2) for x in smoothed],
        "maxima": [int(m) for m in maxima],
        "minima": [m for m in minima_info if before_seal(m["date"])],   # E4 seal: no 2026 planting dips
        "seasons": [{
            "transplant": _d(s.transplant_date), "peak": _d(s.peak_date), "harvest": _d(s.harvest_date),
            "amplitude": round(s.peak_amplitude_db, 2), "length_days": s.length_days, "status": s.status,
            "n_obs": s.n_obs,
        } for s in seasons if before_seal(_d(s.transplant_date))],
        "rejections": [{"date": _d(r.transplant_date), "reason": r.reason} for r in rejections if before_seal(_d(r.transplant_date))],
    }


def pipeline_for(plot: str) -> dict:
    ts = pd.read_parquet(TIMESERIES_DIR / f"{plot}.parquet")
    ts["date"] = pd.to_datetime(ts["date"])

    tracks = []
    for (op, ro), tdf in ts.groupby(["orbit_pass", "relative_orbit"]):
        tracks.append(_track_steps(tdf.sort_values("date"), f"{op}_{ro}"))

    all_seasons, _ = S.detect_plot_seasons(ts)  # includes cross-track confidence
    feats = compute_plot_features(plot, ts, all_seasons)
    events = [{
        "transplant": _d(e["transplant_date"]), "length_days": e["length_days"],
        "amplitude": round(e["peak_amplitude_db"], 2),
        "growth_rate": None if e["growth_rate_db_per_day"] is None else round(e["growth_rate_db_per_day"], 4),
        "confidence": e["confidence"], "tracks": e.get("tracks", []), "status": e["status"],
    } for e in feats["events"] if before_seal(_d(e["transplant_date"]))]   # E4 seal
    season_conf = [{"track": s.track, "transplant": _d(s.transplant_date), "confidence": s.confidence} for s in all_seasons
                   if before_seal(_d(s.transplant_date))]

    lengths = [e["length_days"] for e in events if e["length_days"] is not None]
    amps = [e["amplitude"] for e in events]
    grs = [e["growth_rate"] for e in events if e["growth_rate"] is not None]
    worked = {
        "n_events": len(events), "observed_years": feats["observed_years"],
        "first_obs": _d(ts["date"].min()), "last_obs": _d(ts["date"].max()),
        "lengths": lengths, "amplitudes": amps, "growth_rates": grs,
        "features": {k: feats[k] for k in (
            "cycles_per_year", "season_length_mean_days", "season_length_std_days",
            "peak_amplitude_mean_db", "peak_amplitude_std_db", "growth_rate_mean_db_per_day",
            "consistency_score", "flood_anomaly_count", "n_canonical_events", "observed_years",
            "obs_per_year", "longest_gap_days", "frac_low_confidence_seasons")},
    }

    # Labels + firewall: this plot's rows, and the pool-wide picture per window.
    labels = pd.read_csv(LABELS_PATH)
    labels = labels[labels["plot"] == plot]
    tt = pd.read_csv(TRAINING_TABLE)
    mine = tt[tt["plot"] == plot]
    feature_cols = json.loads(SERVED_META.read_text())["feature_columns"]
    windows = []
    for r in labels.itertuples():
        row = mine[mine["window_id"] == r.window_id]
        split = ("excluded" if r.window_id == D.EXCLUDED_WINDOW
                 else "test" if r.window_id in D.TEST_WINDOWS
                 else "train")
        windows.append({
            "window_id": r.window_id, "start": r.window_start, "end": r.window_end,
            "label": int(r.label), "reasons": [] if r.criteria_flags == "none" else r.criteria_flags.split(","),
            "n_prior_seasons": int(r.n_prior_seasons),
            "in_training_table": not row.empty,
            "split": split,
            "features": None if row.empty else {c: float(row.iloc[0][c]) for c in feature_cols + D.TIME_PROXY_FEATURES},
        })
    pool = (tt.groupby("window_id")
              .agg(rows=("label", "size"), distress_rate=("label", "mean"), observed_years=("observed_years", "mean"),
                   n_events=("n_canonical_events", "mean"),
                   observed_years_spread=("observed_years", "std"))
              .reset_index())
    pool["split"] = pool["window_id"].map(
        lambda w: "excluded" if w == D.EXCLUDED_WINDOW else "test" if w in D.TEST_WINDOWS else "train")

    metrics = json.loads(METRICS_PATH.read_text())
    served = json.loads(SERVED_META.read_text())
    ds = metrics["dataset"]
    train_rows = tt[(tt["window_id"].isin(ds["train_windows"]))]
    spw = float((train_rows["label"] == 0).sum() / max((train_rows["label"] == 1).sum(), 1))

    return {
        "plot": plot,
        "constants": {
            "dip_threshold_db": S.DIP_VH_THRESHOLD_DB, "dip_min_drop_db": S.DIP_MIN_DROP_DB,
            "min_season_days": S.MIN_SEASON_DAYS, "max_season_days": S.MAX_SEASON_DAYS,
            "min_prior_complete_seasons": T.MIN_PRIOR_COMPLETE_SEASONS,
        },
        "tracks": tracks,
        "season_confidence": season_conf,
        "events": events,
        "worked": worked,
        "windows": windows,
        "pool_windows": json.loads(pool.to_json(orient="records")),
        "model": {
            "train_windows": ds["train_windows"], "test_windows": ds["test_windows"],
            "excluded_window": D.EXCLUDED_WINDOW,
            "train_n": ds["train_n"], "test_n": ds["test_n"],
            "train_prevalence": ds["train_prevalence"], "test_prevalence": ds["test_prevalence"],
            "scale_pos_weight": round(spw, 2),
            "holdout_hyperparams": metrics["ablation_2_exclude_obs_quality"]["xgb_best"],
            "holdout_auc": metrics["ablation_2_exclude_obs_quality"]["test_metrics"]["auc_roc"],
            "holdout_pr_auc": metrics["ablation_2_exclude_obs_quality"]["test_metrics"]["pr_auc"],
            "served_rows": served.get("n_training_rows"), "served": served,
            "holdout": _holdout_summary(served.get("lead_days", 0), served.get("holdout_suffix")),
            "served_model": SERVED_MODEL,
            "holdout_seed_average": _seed_average(served.get("holdout_suffix")),
            "tests": _test_results(SEED_RUNS_SUFFIX),      # the same tests, whichever model is served
            "feature_columns": feature_cols,
            "dropped_obs_quality": list(D.OBS_QUALITY_FEATURES),
            "dropped_time_proxy": list(D.TIME_PROXY_FEATURES),
        },
        "code": {
            "smooth": _excerpt(S.smooth),
            "dip": _excerpt(S.transplant_dip_indices),
            "season": _excerpt(S.detect_track_seasons, "midpoint =", 14),
            "features": _excerpt(compute_plot_features, "span_days =", 9),
            "firewall": _excerpt(T.truncate_for_cutoff),
            "leak": _excerpt(T.assert_no_leakage),
        },
    }
