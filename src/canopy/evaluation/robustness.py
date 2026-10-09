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
from canopy.features.seasons import (DIP_MIN_DROP_DB, DIP_VH_THRESHOLD_DB, MAX_SEASON_DAYS,
                                     ORIGINAL_MAX_SEASON_DAYS, detect_plot_seasons, local_extrema, smooth)
from canopy.labels.proxy_labels import AMPLITUDE_MARGIN_DB_DEFAULT, build_season_labels
from canopy.labels.training import build_training_table
from canopy.labels.windows import (REFERENCE_WINDOW_IDS, WINDOW_MATCH_DAYS, WindowAlignmentError,
                                   detect_regional_windows, reference_mapping)
from canopy.models.dataset import AGRONOMIC_FEATURES, EXCLUDED_WINDOW, X_y
from canopy.models.economics import decline_top_within_season, portfolio_profit
from canopy.models.metrics import compute_metrics
from sklearn.metrics import roc_auc_score
from canopy.models.train import FIXED_XGB, fit_bagged_xgb, fit_fixed_xgb, select_logreg, select_xgb

# Fixed logistic setting: modal grouped-CV choice across 20 jittered runs on
# training windows only (2026-10-04). XGBoost's fixed settings live in
# models.train.FIXED_XGB (production uses them).
FIXED_LOGREG_C = 0.1


def _fixed_logreg(X, y, groups):
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import StandardScaler
    from sklearn.impute import SimpleImputer
    # Median-fill missing values (recency features are NaN with little
    # history); a no-op for the standard features, which are never missing.
    m = Pipeline([("impute", SimpleImputer(strategy="median")), ("scale", StandardScaler()),
                  ("clf", LogisticRegression(C=FIXED_LOGREG_C, class_weight="balanced", max_iter=2000, random_state=42))])
    m.fit(X, y)
    return m, {"C": FIXED_LOGREG_C}, []


# Model families the harness can compare. xgb / logreg are the Task 7
# grouped-CV selection routines (same folds, same PR-AUC criterion);
# *_fixed skip re-selection and use the settings above.
SELECTORS = {"xgb": select_xgb, "logreg": select_logreg, "xgb_fixed": fit_fixed_xgb, "logreg_fixed": _fixed_logreg,
             "xgb_bagged": fit_bagged_xgb}
PRODUCTION_MODEL = "xgb_bagged"   # since 2026-10-09 (was "xgb_fixed")

ARCHIVE_START = pd.Timestamp("2021-01-01")
REFERENCE_WINDOWS = REFERENCE_WINDOW_IDS
# Slots for the seasons before 2021, used only when a variant's series are
# extended backward (archive_start < 2021). Filled from the un-jittered
# detection on the extended series; see docs/execution-notes.md.
EXTENDED_REFERENCE_WINDOW_IDS = ["2017-02-20", "2017-09-15", "2018-03-23", "2018-09-19", "2019-03-06",
                                 "2019-10-02", "2020-04-17", "2020-10-02"]   # detected 2026-10-09


@dataclass(frozen=True)
class Fold:
    name: str
    train_through: str
    test: tuple


FOLDS = (
    Fold("2024", "2023-10-11", ("2024-03-27", "2024-10-17")),
    Fold("2025", "2024-10-17", ("2025-04-03", "2025-10-15")),
)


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
    return reference_mapping(windows)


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
    seasons_by_plot = {n: detect_plot_seasons(ts_by_plot[n])[0] for n in plots["name"]}  # production cap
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


DECLINE_SHARES = (0.05, 0.10, 0.20)


def _policy_outcomes(y, prob, windows) -> dict:
    """Pre-set lending policies, decided before seeing any result: decline
    the riskiest 5 / 10 / 20% of applicants within each season. Reports the
    share of bad seasons caught (assumption-free) and the profit change vs
    approving everyone under the demo economics (placeholders)."""
    out = {}
    base = portfolio_profit(y, np.ones(len(y), dtype=bool))
    for share in DECLINE_SHARES:
        appr = decline_top_within_season(prob, windows, share)
        tag = int(round(share * 100))
        out[f"caught_{tag}"] = float(y[~appr].sum() / y.sum()) if y.sum() else np.nan
        out[f"profit_lift_{tag}"] = (portfolio_profit(y, appr) - base) / abs(base) if base else np.nan
    return out


def evaluate_folds(training: pd.DataFrame, features=AGRONOMIC_FEATURES, test_training: pd.DataFrame = None,
                   model: str = PRODUCTION_MODEL) -> list:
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
        fitted, best, _ = SELECTORS[model](X_tr, y_tr, train["plot"].to_numpy())
        prob = fitted.predict_proba(X_te)[:, 1]
        m = compute_metrics(y_te, prob)
        # Within-season ranking: a lender ranks one season's applicants against
        # each other, never across seasons. Pooled AUC also rewards ranking a
        # whole high-prevalence season above a low one (2025: 2.2% vs 7.7% bad),
        # which no plot feature can know. Reported alongside, not instead.
        within = {}
        for w in f.test:
            msk = (test["window_id"] == w).to_numpy()
            yw = y_te[msk]
            within[w] = roc_auc_score(yw, prob[msk]) if 0 < yw.sum() < len(yw) else np.nan
        out.append({
            "fold": f.name, "train_n": len(train), "train_pos": int(y_tr.sum()),
            "test_n": m["n"], "test_pos": m["n_positive"], "auc": m["auc_roc"], "pr_auc": m["pr_auc"],
            "auc_within": float(np.nanmean(list(within.values()))),
            **_policy_outcomes(y_te, prob, test["window_id"].to_numpy()),
            **{f"auc_{w}": v for w, v in within.items()},
            "prevalence": m["prevalence"], "model": model,
            "max_depth": best.get("max_depth"), "learning_rate": best.get("learning_rate"),
            "n_trees": round(best["mean_best_iteration"], 1) if "mean_best_iteration" in best else None,
            "C": best.get("C"),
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
    """How seasons and labels are defined. Defaults = the production
    pipeline; ORIGINAL_RULE reproduces the pre-2026-10-03 one.

    max_season_days: season-length sanity cap (see features.seasons).
    exclude_flooded_overlong: windows where the radar shows a planting flood
        but the season ran past the cap are left unlabelled instead of being
        called "missed season" (see labels.proxy_labels.flooded_but_overlong).
    """
    max_season_days: int = MAX_SEASON_DAYS
    exclude_flooded_overlong: bool = True
    exclude_flooded_shortfall: bool = True


ORIGINAL_RULE = LabelRule(ORIGINAL_MAX_SEASON_DAYS, False, False)
PRE_AUDIT_RULE = LabelRule(exclude_flooded_shortfall=False)   # 2026-10-03 .. 2026-10-09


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
    model: str = PRODUCTION_MODEL
    archive_start: str = str(ARCHIVE_START.date())   # first day of the radar series used
    drop_features: tuple = ()   # removed from AGRONOMIC_FEATURES for this variant
    add_features: tuple = ()    # extra training-table columns to use (e.g. RECENCY_FEATURES)
    test_variant: "Variant" = None   # draw TEST rows from this variant's standard table (same jitter
                                     # seed) -- e.g. train on an extended archive, grade on today's key


@dataclass
class VariantTables:
    plots: pd.DataFrame
    feat_ts: dict
    feat_seasons: dict
    labels: pd.DataFrame
    standard: pd.DataFrame     # training table under the standard labels (test rows come from here)
    train_tab: pd.DataFrame    # training table actually trained on (differs only with a grey zone)
    features: list
    shifts: dict
    n_grey: int


def variant_tables(v: Variant, sigma_db: float, seed: int) -> VariantTables:
    """One pipeline pass for a Variant up to the window-aligned training
    tables. Features and labels get independent jitter streams from the
    same seed."""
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
    windows, _ = detect_regional_windows(pooled, pd.Timestamp(v.archive_start))
    labels = build_season_labels(plots, lab_seasons, lab_ts, windows, max_season_days=cap,
                                 exclude_flooded_overlong=v.rule.exclude_flooded_overlong,
                                 exclude_flooded_shortfall=v.rule.exclude_flooded_shortfall)
    feat_seasons = lab_seasons if feat_ts is lab_ts else {n: detect_plot_seasons(feat_ts[n], cap)[0] for n in plots["name"]}

    standard = build_training_table(plots, feat_seasons, feat_ts, labels, windows, log=lambda *_: None)
    n_grey = 0
    if v.grey is not None:
        grey = uncertain_labels(labels, lab_ts, v.grey)
        n_grey = int(grey.sum())
        train_tab = build_training_table(plots, feat_seasons, feat_ts, labels[~grey], windows, log=lambda *_: None)
    else:
        train_tab = standard
    mapping, shifts = reference_mapping(windows, reference=EXTENDED_REFERENCE_WINDOW_IDS + REFERENCE_WINDOW_IDS)
    _rename_windows([standard, train_tab], mapping)
    feats = [f for f in AGRONOMIC_FEATURES if f not in v.drop_features] + list(v.add_features)
    return VariantTables(plots, feat_ts, feat_seasons, labels, standard, train_tab, feats, shifts, n_grey)


def run_variant(v: Variant, sigma_db: float, seed: int) -> list:
    """Like run_one, for a Variant."""
    t = variant_tables(v, sigma_db, seed)
    test_tab = t.standard if v.test_variant is None else variant_tables(v.test_variant, sigma_db, seed).standard
    rows = evaluate_folds(t.train_tab, t.features, test_training=test_tab, model=v.model)
    for r in rows:
        r.update({"variant": v.name, "sigma_db": sigma_db, "seed": seed, "labels_n": len(t.labels),
                  "labels_prevalence": float(t.labels["label"].mean()), "labels_grey": t.n_grey,
                  "max_season_days": v.rule.max_season_days, "exclude_flooded_overlong": v.rule.exclude_flooded_overlong,
                  "window_shifts": ";".join(f"{k}:{d:+d}d" for k, d in sorted(t.shifts.items()))})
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
        for metric in ("auc", "pr_auc", "auc_within",
                       *[f"{k}_{int(round(s * 100))}" for s in DECLINE_SHARES for k in ("caught", "profit_lift")]):
            v = jit[metric].dropna()
            row[f"{metric}_mean"] = v.mean() if len(v) else None
            row[f"{metric}_lo"] = v.quantile(0.025) if len(v) else None
            row[f"{metric}_hi"] = v.quantile(0.975) if len(v) else None
        row["test_pos_mean"] = jit["test_pos"].mean() if len(jit) else None
        rows.append(row)
    return pd.DataFrame(rows)
