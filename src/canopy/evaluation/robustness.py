"""Robustness harness: judge a pipeline variant by a distribution, not one run.

Why this exists (2026-10-02): re-running the unchanged pipeline with ~0.16 dB
of random jitter on the radar readings moved the 2025 test AUC between about
0.60 and 0.73. The pipeline is a chain of hard thresholds (dip < -21 dB,
>= 4 dB drop, peak > 3 dB below the plot's usual), the test seasons hold ~35
bad outcomes, and hyperparameters are re-selected every run -- so a single
AUC cannot tell two variants apart. Every variant is therefore run many
times under small jitter and compared on the spread.

What one run does, entirely with the project's own functions, in memory:
  radar series (+ optional Gaussian jitter on VH)
  -> season detection -> regional windows -> proxy labels
  -> temporally-firewalled training table
  -> for each rolling fold: grouped-CV XGBoost selection on the fold's
     training windows only, then one evaluation on its test windows.

Rolling folds (development evaluation; the 2025 seasons have been looked at
many times since Task 7 and are no longer an untouched holdout):
  fold 2024: train windows through 2023-10, test the two 2024 windows
  fold 2025: train windows through 2024-10, test the two 2025 windows
The contaminated 2022-10-04 window stays out of training (Task 7 ruling).

Window alignment: regional windows are detected from the data, so jitter can
move a window's start by days and silently change its id. Each detected
window is mapped to the nearest REFERENCE_WINDOWS slot (within
WINDOW_MATCH_DAYS); shifts are recorded, and a window with no slot fails
the run instead of quietly shrinking a test set.
"""

from dataclasses import dataclass

import numpy as np
import pandas as pd

from canopy.data.plots import load_mada_candidates
from canopy.features.canonical import cluster_canonical_events
from canopy.features.credit_features import canonical_event_summary
from canopy.features.seasons import (DIP_MIN_DROP_DB, DIP_VH_THRESHOLD_DB, detect_plot_seasons,
                                     detect_track_seasons, local_extrema, smooth)
from canopy.labels.proxy_labels import AMPLITUDE_MARGIN_DB_DEFAULT, build_season_labels
from canopy.labels.training import build_training_table
from canopy.labels.windows import detect_regional_windows
from canopy.models.dataset import AGRONOMIC_FEATURES, EXCLUDED_WINDOW, X_y
from canopy.models.metrics import compute_metrics
from canopy.models.train import select_xgb

ARCHIVE_START = pd.Timestamp("2021-01-01")
REFERENCE_WINDOWS = ["2021-03-19", "2021-10-06", "2022-04-07", "2022-10-04", "2023-03-21",
                     "2023-10-11", "2024-03-27", "2024-10-17", "2025-04-03", "2025-10-15"]
WINDOW_MATCH_DAYS = 45


@dataclass(frozen=True)
class Fold:
    name: str
    train_through: str
    test: tuple


FOLDS = (
    Fold("2024", "2023-10-11", ("2024-03-27", "2024-10-17")),
    Fold("2025", "2024-10-17", ("2025-04-03", "2025-10-15")),
)


class WindowAlignmentError(Exception):
    pass


def load_series(ts_dir, plots=None):
    from pathlib import Path
    plots = plots if plots is not None else load_mada_candidates()
    ts = {n: pd.read_parquet(Path(ts_dir) / f"{n}.parquet") for n in plots["name"]}
    return plots, ts


def jitter(ts_by_plot: dict, sigma_db: float, seed: int) -> dict:
    """Gaussian noise on VH, one independent draw per reading."""
    if sigma_db <= 0:
        return ts_by_plot
    rng = np.random.default_rng(seed)
    out = {}
    for name in sorted(ts_by_plot):
        t = ts_by_plot[name].copy()
        t["VH"] = t["VH"] + rng.normal(0.0, sigma_db, len(t))
        out[name] = t
    return out


def _align_windows(windows):
    """Rename each detected window to its nearest reference slot."""
    ref = pd.to_datetime(REFERENCE_WINDOWS)
    mapping, shifts = {}, {}
    for w in windows:
        d = np.abs((ref - w.start).days)
        k = int(np.argmin(d))
        if d[k] > WINDOW_MATCH_DAYS:
            raise WindowAlignmentError(f"window {w.window_id} is {d[k]} days from any reference slot")
        mapping[w.window_id] = REFERENCE_WINDOWS[k]
        if w.window_id != REFERENCE_WINDOWS[k]:
            shifts[REFERENCE_WINDOWS[k]] = int((w.start - ref[k]).days)
    if len(set(mapping.values())) != len(mapping):
        raise WindowAlignmentError(f"two detected windows map to one slot: {mapping}")
    return mapping, shifts


def _rename_windows(tables, mapping):
    """Rename window ids to reference slots, once per distinct table.

    The same table can appear twice (train_tab IS the test table when there
    is no grey zone); renaming it twice turns already-aligned ids into NaN
    and silently empties the test set.
    """
    for t in {id(t): t for t in tables}.values():
        t["window_id"] = t["window_id"].map(mapping)
        if t["window_id"].isna().any():
            raise WindowAlignmentError("table has window ids with no reference slot")


def build_tables(plots, ts_by_plot, margin_db: float = AMPLITUDE_MARGIN_DB_DEFAULT):
    """Seasons -> windows -> labels -> training table, as run_layer6 does."""
    seasons_by_plot = {n: detect_plot_seasons(ts_by_plot[n])[0] for n in plots["name"]}
    pooled = [(n, canonical_event_summary(c)) for n in plots["name"]
              for c in cluster_canonical_events(seasons_by_plot[n], tolerance_days=30)]
    windows, _ = detect_regional_windows(pooled, ARCHIVE_START)
    labels = build_season_labels(plots, seasons_by_plot, ts_by_plot, windows, margin_db=margin_db)
    training = build_training_table(plots, seasons_by_plot, ts_by_plot, labels, windows, log=lambda *_: None)
    mapping, shifts = _align_windows(windows)
    labels["window_id"] = labels["window_id"].map(mapping)
    training["window_id"] = training["window_id"].map(mapping)
    return labels, training, shifts


@dataclass(frozen=True)
class GreyZone:
    """Training-time label uncertainty bands (test labels are never changed).

    amplitude_band_db: a season whose shortfall below its reference lies
        within margin +/- this band is uncertain (neither clearly normal nor
        clearly weak).
    dip_band_db / drop_band_db: a "missed season" is uncertain if, inside its
        window, either track has a low point within dip_band_db of the -21 dB
        flood threshold and within drop_band_db of the 4 dB drop rule -- a
        planting flood the detector narrowly failed to see.
    """
    amplitude_band_db: float = 1.0
    dip_band_db: float = 2.0
    drop_band_db: float = 1.0


def _near_miss_dip(ts: pd.DataFrame, start, end, g: GreyZone) -> bool:
    for _, tdf in ts.groupby(["orbit_pass", "relative_orbit"]):
        tdf = tdf.sort_values("date").reset_index(drop=True)
        sm = smooth(tdf["VH"])
        minima, maxima = local_extrema(sm, tdf["VH"].to_numpy())
        for i in minima:
            if not (start <= tdf["date"].iloc[i] <= end):
                continue
            prev = [m for m in maxima if m < i]
            drop = sm[prev[-1]] - sm[i] if prev else float("inf")
            if sm[i] < DIP_VH_THRESHOLD_DB + g.dip_band_db and drop >= DIP_MIN_DROP_DB - g.drop_band_db:
                return True
    return False


def uncertain_labels(labels: pd.DataFrame, ts_by_plot: dict, g: GreyZone,
                     margin_db: float = AMPLITUDE_MARGIN_DB_DEFAULT) -> pd.Series:
    """Boolean mask over `labels`: rows too close to a labelling threshold."""
    shortfall = labels["reference_db"] - labels["peak_amplitude_db"]
    amp_grey = shortfall.notna() & ((shortfall - margin_db).abs() < g.amplitude_band_db)
    missed = labels["criteria_flags"] == "missed_season"
    miss_grey = pd.Series(False, index=labels.index)
    for idx, r in labels[missed].iterrows():
        miss_grey[idx] = _near_miss_dip(ts_by_plot[r["plot"]], pd.Timestamp(r["window_start"]),
                                        pd.Timestamp(r["window_end"]), g)
    return amp_grey | miss_grey


def evaluate_folds(training: pd.DataFrame, features=AGRONOMIC_FEATURES, test_training: pd.DataFrame = None) -> list:
    """Current Task 7 protocol, per rolling fold: grouped-CV XGBoost
    selection on the fold's training windows only, one test evaluation.

    test_training: optional separate table to draw TEST rows from (the
    standard labels), so a training-time label rule can't make the test easier.
    """
    primary = training[training["window_id"] != EXCLUDED_WINDOW]
    test_src = test_training if test_training is not None else training
    test_src = test_src[test_src["window_id"] != EXCLUDED_WINDOW]
    out = []
    for f in FOLDS:
        train = primary[primary["window_id"] <= f.train_through].reset_index(drop=True)
        test = test_src[test_src["window_id"].isin(f.test)].reset_index(drop=True)
        X_tr, y_tr = X_y(train, features)
        X_te, y_te = X_y(test, features)
        model, best, _ = select_xgb(X_tr, y_tr, train["plot"].to_numpy())
        m = compute_metrics(y_te, model.predict_proba(X_te)[:, 1])
        out.append({
            "fold": f.name, "train_n": len(train), "train_pos": int(y_tr.sum()),
            "test_n": m["n"], "test_pos": m["n_positive"], "auc": m["auc_roc"], "pr_auc": m["pr_auc"],
            "prevalence": m["prevalence"], "max_depth": best["max_depth"],
            "learning_rate": best["learning_rate"], "n_trees": round(best["mean_best_iteration"], 1),
        })
    return out


def run_one(variant: str, ts_dir: str, sigma_db: float, seed: int) -> list:
    """One full pipeline run; returns one row per fold. Top-level so it can
    be sent to worker processes."""
    plots, ts = load_series(ts_dir)
    labels, training, shifts = build_tables(plots, jitter(ts, sigma_db, seed))
    rows = evaluate_folds(training)
    for r in rows:
        r.update({"variant": variant, "sigma_db": sigma_db, "seed": seed,
                  "labels_n": len(labels), "labels_prevalence": float(labels["label"].mean()),
                  "window_shifts": ";".join(f"{k}:{v:+d}d" for k, v in sorted(shifts.items()))})
    return rows


@dataclass(frozen=True)
class LabelRule:
    """How seasons and labels are defined (defaults = the original pipeline).

    max_season_days: season-length sanity cap. Evidence (2026-10-03): 121 of
        281 "missed season" labels came from a flood dip whose season measured
        201-250 days and was rejected; at 12-day revisits, 192 vs 204 days is
        one pass. Those seasons are GREENER than normal ones in Sentinel-2
        (median NDVI 0.82 vs 0.61), i.e. planted -- not missed.
    unharvested_not_missed: a window where the radar shows a planting flood
        but the season ran past the cap is not a "missed season" (the field
        was flooded); mark it uncertain and drop it instead of labelling it bad.
    """
    max_season_days: int = 200
    unharvested_not_missed: bool = False


def _flooded_but_rejected(ts: pd.DataFrame, start, end, max_season_days: int) -> bool:
    """True if any track has a planting flood in [start, end] whose season was
    rejected for running past the length cap."""
    for (op, ro), tdf in ts.groupby(["orbit_pass", "relative_orbit"]):
        _, rej = detect_track_seasons(tdf.sort_values("date").reset_index(drop=True), f"{op}_{ro}", max_season_days)
        for r in rej:
            if r.transplant_date is not None and start <= r.transplant_date <= end and r.reason.startswith("length_days="):
                if int(r.reason.split("=")[1].split()[0]) > max_season_days:
                    return True
    return False


@dataclass(frozen=True)
class Variant:
    """What one harness run varies.

    feature_ts: radar series the MEASUREMENTS are computed from.
    label_ts:   radar series the LABELS (and their windows) come from; None =
                same as feature_ts. Pointing every variant at one label_ts
                fixes the answer key, so variants differ only in inputs.
    grey:       optional training-time grey zone (test labels unchanged).
    rule:       season/label definition. A non-default rule changes the
                answer key itself, so train AND test use the new labels; its
                AUC is not directly comparable with the original's and must be
                read alongside label stability and the Sentinel-2 check.
    """
    name: str
    feature_ts: str
    label_ts: str = None
    grey: GreyZone = None
    rule: LabelRule = LabelRule()


def run_variant(v: Variant, sigma_db: float, seed: int) -> list:
    """Like run_one, for a Variant. Features and labels get independent
    jitter streams from the same seed."""
    plots, feat_ts = load_series(v.feature_ts)
    feat_ts = jitter(feat_ts, sigma_db, seed)
    if v.label_ts is None or v.label_ts == v.feature_ts:
        lab_ts = feat_ts
    else:
        _, lab_ts = load_series(v.label_ts, plots)
        lab_ts = jitter(lab_ts, sigma_db, seed + 100_000)

    cap = v.rule.max_season_days
    lab_seasons = {n: detect_plot_seasons(lab_ts[n], cap)[0] for n in plots["name"]}
    pooled = [(n, canonical_event_summary(c)) for n in plots["name"]
              for c in cluster_canonical_events(lab_seasons[n], tolerance_days=30)]
    windows, _ = detect_regional_windows(pooled, ARCHIVE_START)
    labels = build_season_labels(plots, lab_seasons, lab_ts, windows)
    n_unharvested = 0
    if v.rule.unharvested_not_missed:
        drop = pd.Series([
            r.criteria_flags == "missed_season" and _flooded_but_rejected(
                lab_ts[r.plot], pd.Timestamp(r.window_start), pd.Timestamp(r.window_end), cap)
            for r in labels.itertuples()], index=labels.index)
        n_unharvested = int(drop.sum())
        labels = labels[~drop].reset_index(drop=True)
    feat_seasons = lab_seasons if feat_ts is lab_ts else {n: detect_plot_seasons(feat_ts[n], cap)[0] for n in plots["name"]}

    standard = build_training_table(plots, feat_seasons, feat_ts, labels, windows, log=lambda *_: None)
    n_grey = 0
    if v.grey is not None:
        grey = uncertain_labels(labels, lab_ts, v.grey)
        n_grey = int(grey.sum())
        train_tab = build_training_table(plots, feat_seasons, feat_ts, labels[~grey], windows, log=lambda *_: None)
    else:
        train_tab = standard
    mapping, shifts = _align_windows(windows)
    _rename_windows([standard, train_tab], mapping)

    rows = evaluate_folds(train_tab, test_training=standard)
    for r in rows:
        r.update({"variant": v.name, "sigma_db": sigma_db, "seed": seed, "labels_n": len(labels),
                  "labels_prevalence": float(labels["label"].mean()), "labels_grey": n_grey,
                  "labels_unharvested_dropped": n_unharvested, "max_season_days": cap,
                  "window_shifts": ";".join(f"{k}:{d:+d}d" for k, d in sorted(shifts.items()))})
    return rows


def summarise(df: pd.DataFrame) -> pd.DataFrame:
    """Per variant x fold: deterministic run, then mean and 2.5-97.5% range
    across jittered runs."""
    rows = []
    for (variant, fold), g in df.groupby(["variant", "fold"]):
        det = g[g["sigma_db"] == 0]
        jit = g[g["sigma_db"] > 0]
        row = {"variant": variant, "fold": fold, "runs": len(jit),
               "auc_unjittered": det["auc"].iloc[0] if len(det) else None,
               "pr_auc_unjittered": det["pr_auc"].iloc[0] if len(det) else None}
        for metric in ("auc", "pr_auc"):
            v = jit[metric].dropna()
            row[f"{metric}_mean"] = v.mean() if len(v) else None
            row[f"{metric}_lo"] = v.quantile(0.025) if len(v) else None
            row[f"{metric}_hi"] = v.quantile(0.975) if len(v) else None
        row["test_pos_mean"] = jit["test_pos"].mean() if len(jit) else None
        rows.append(row)
    return pd.DataFrame(rows)
