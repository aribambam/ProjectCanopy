"""Task 9a: production-style scoring pass.

Since 2026-10-11 the served model is the CNN (see the second half of this
file, from SERVED_CNN_PATH). The XGBoost path below is the superseded
headline, kept for rank_stability.py and for the record.

Original note (XGBoost):

The Task 7 mastermind ruling made the 11-feature (no observation-quality
family) XGBoost the headline model. `data/models/xgboost.joblib` is the
14-feature primary run from Task 7 itself — this module refits the
11-feature configuration on ALL labeled data (train+test combined, not
just Task 7's train split) as the model actually served here: once a
model is being deployed rather than evaluated, there is no reason to
withhold the temporal-holdout rows from the final fit, since Task 7 already
reported that holdout's performance honestly. Persisted to
`data/models/xgboost_11feat.joblib`.
"""

import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import shap

from canopy.models.dataset import AGRONOMIC_FEATURES, load_full_table, primary_dataset
from canopy.models.train import fit_bagged_xgb

MODELS_DIR = Path("data/models")
SCORES_DIR = Path("data/scores")
TREE_MODEL_PATH = SERVED_MODEL_PATH = MODELS_DIR / "xgboost_11feat.joblib"   # superseded 2026-10-11
TREE_MODEL_META_PATH = MODELS_DIR / "xgboost_11feat.meta.json"

N_TOP_DRIVERS = 3
# Below this std, a feature is treated as constant across the scored batch
# and excluded from driver *selection* (not from the score itself — see
# score_plots). Found empirically: scoring "as of today" means every plot
# shares the identical archive start/end, so observed_years has EXACTLY
# zero variance across the batch, yet SHAP (which explains deviation from
# the model's training-time baseline, not from the rest of today's batch)
# still attributes it real, varying weight via interaction effects with
# other features — it was the #1 driver for 249/300 plots despite telling
# a loan officer nothing that differs between any two of them. Same failure
# class as Task 7's obs_per_year red flag, surfacing here instead because
# training-time variance (different cutoffs -> different archive spans)
# doesn't carry over to a same-day scoring batch.
DRIVER_VARIANCE_FLOOR = 1e-9


def fit_tree_model(log=print):
    """(Superseded 2026-10-11 by the CNN; kept for rank_stability.py and history.)
    Refits the old headline model (AGRONOMIC_FEATURES; fixed-settings XGBoost,
    bagged over 25 field resamples since 2026-10-09) on
    the full primary (train+test) labeled dataset and persists it."""
    full = load_full_table()
    primary = primary_dataset(full)
    X = primary[AGRONOMIC_FEATURES].to_numpy(dtype=float)
    y = primary["label"].to_numpy(dtype=int)
    groups = primary["plot"].to_numpy()

    model, best, cv_results = fit_bagged_xgb(X, y, groups)
    log(f"  served model ({len(AGRONOMIC_FEATURES)}-feature XGBoost, refit on all {len(primary)} labeled rows): {best}")

    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    joblib.dump(model, SERVED_MODEL_PATH)
    TREE_MODEL_META_PATH.write_text(json.dumps({
        "feature_columns": AGRONOMIC_FEATURES,
        "n_training_rows": len(primary),
        "training_prevalence": float(y.mean()),
        "best_hyperparams": best,
        "note": "Refit on Task 7's full primary (train+test) labeled set — a production "
                "refit, not the Task 7 temporal-holdout evaluation model.",
    }, indent=2, default=str))
    return model, best


def load_tree_model():
    if not SERVED_MODEL_PATH.exists():
        raise FileNotFoundError(f"{SERVED_MODEL_PATH} not found — run fit_served_model() first.")
    return joblib.load(SERVED_MODEL_PATH)


def score_plots_tree(features_df: pd.DataFrame, model, feature_columns=AGRONOMIC_FEATURES) -> pd.DataFrame:
    """features_df must have a 'plot' column plus all feature_columns (and,
    for the confidence layer, the #8 observation-quality columns too — this
    function only reads what it needs and leaves the rest for the caller).
    Returns one row per plot: plot, p_distress, driver_1..3 (feature, shap
    value), rendered as flat columns for a simple CSV schema.
    """
    X = features_df[feature_columns].to_numpy(dtype=float)
    p_distress = model.predict_proba(X)[:, 1]

    # A bagged model (canopy.models.train.BaggedModel) is explained as the
    # average of its members' SHAP values (log-odds scale, like a single model).
    members = getattr(model, "models", [model])
    shap_values = np.mean([shap.TreeExplainer(m)(X).values for m in members], axis=0)

    # A feature with ~zero variance across THIS scored batch can't explain
    # why any one plot differs from another today, no matter what SHAP
    # (a training-baseline-relative measure) attributes to it — exclude it
    # from driver selection only; the score itself still uses every feature.
    batch_std = X.std(axis=0)
    driver_eligible = np.where(batch_std > DRIVER_VARIANCE_FLOOR)[0]
    excluded = [feature_columns[i] for i in range(len(feature_columns)) if i not in driver_eligible]
    if excluded:
        print(f"  driver selection excludes near-constant-in-this-batch feature(s): {excluded}")

    rows = []
    for i, plot in enumerate(features_df["plot"]):
        eligible_shap = shap_values[i, driver_eligible]
        ranked_eligible = driver_eligible[np.argsort(-np.abs(eligible_shap))[:N_TOP_DRIVERS]]
        row = {"plot": plot, "p_distress": float(p_distress[i])}
        for rank, idx in enumerate(ranked_eligible, start=1):
            row[f"driver_{rank}_feature"] = feature_columns[idx]
            row[f"driver_{rank}_shap"] = float(shap_values[i, idx])
        rows.append(row)
    return pd.DataFrame(rows), excluded


# ---------------------------------------------------------------------------
# Served model since 2026-10-11: the CNN (Arielle's decision after the deep
# test and the fresh hold-out; docs/execution-notes.md). One 1D CNN ensemble
# reads each box's last two years of radar plus the 9 measurements and the
# count of earlier missed seasons (canopy.models.sequence).
#
# Trained on every labelled season of the 584 production boxes AND the 4,756
# training-only boxes (canopy.evaluation.dense), the 2022-10-04 window left
# out as always. Credit analogy: the scorecard in production is refit on the
# whole development book, once the holdout has done its job.
#
# Phase: training curves end SERVING_LEAD_DAYS before each planting window,
# because today's curve (ending at the archive's last reading) sits about
# that far before the next window. Value fixed by the rule in
# notebooks/deep_holdout.py (serving-phase variant).
# ---------------------------------------------------------------------------

from canopy.evaluation import robustness as R
from canopy.evaluation import serving_consistent as SC
from canopy.models import sequence as S

SERVED_CNN_PATH = MODELS_DIR / "cnn_served.pt"
SERVED_CNN_META_PATH = MODELS_DIR / "cnn_served.meta.json"
SCALAR_COLUMNS = ["prior_missed"] + list(AGRONOMIC_FEATURES)
SERVING_LEAD_DAYS = 90
# Hold-out files of the served configuration: A1 regime, labels with C2's guard (30 Oct).
from canopy.reports.served import HOLDOUT_SUFFIX, MOBILE_DIR, SERVED_VARIANT  # noqa: F401  (used by the notebooks)
N_CURVE_STRETCHES = 8


def serving_cutoff(ts_by_plot: dict) -> pd.Timestamp:
    """Same cutoff as the served measurements: the day after the last reading."""
    return max(ts["date"].max() for ts in ts_by_plot.values()) + pd.Timedelta(days=1)


def fit_served_cnn(lead_days: int = SERVING_LEAD_DAYS, log=print):
    """Fits and saves the served CNN. Returns (ensemble, meta)."""
    t = R.variant_tables(R.Variant("served", "data/timeseries"), 0.0, 0)
    lead = pd.Timedelta(days=lead_days)
    # Measurements and prior_missed at each row's decision date as well, not
    # only the curve: what serving sees (pre-registered A1, 2026-10-30; the
    # hold-out of this configuration is deep_holdout.py --serving).
    dtab, dts = SC.lag_tables(t, lead)
    table = pd.concat([t.train_tab, dtab], ignore_index=True)
    table = table[table["window_id"] != R.EXCLUDED_WINDOW].reset_index(drop=True)
    series = {**t.feat_ts, **dts}
    cache = {i: S.sequence(series[p], pd.Timestamp(ws) - lead)
             for i, (p, ws) in enumerate(zip(table["plot"], table["window_start"]))}
    X = np.column_stack([np.arange(len(table)), table[SCALAR_COLUMNS].to_numpy(dtype=float)])
    y = table["label"].to_numpy(dtype=int)
    cutoff = serving_cutoff(t.feat_ts)
    log(f"  pre-training the curve reader on {len(series)} boxes (readings before {cutoff.date()}, no labels)")
    encoder = S.pretrain_encoder(list(series.values()), cutoff, seed=S.SEED)
    log(f"  fine-tuning {S.N_ENSEMBLE} networks on {len(table)} labelled seasons ({int(y.sum())} bad), "
        f"{table['plot'].nunique()} boxes, curves ending {lead_days} days before each window")
    ens, _, _ = S.fit_sequence_model(X, y, table["plot"].to_numpy(), cache, encoder_state=encoder)
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    S.save_ensemble(ens, SERVED_CNN_PATH)
    meta = {
        "model": "cnn_seq_feat",
        "scalar_columns": SCALAR_COLUMNS,
        "feature_columns": list(AGRONOMIC_FEATURES),
        "n_training_rows": int(len(table)), "n_bad": int(y.sum()),
        "n_boxes": int(table["plot"].nunique()), "n_production_boxes": int(t.train_tab["plot"].nunique()),
        "training_windows": sorted(table["window_id"].astype(str).unique().tolist()),
        "lead_days": int(lead_days), "serving_cutoff": str(cutoff.date()),
        "serving_consistent": True, "holdout_suffix": HOLDOUT_SUFFIX,
        "ensemble": S.N_ENSEMBLE, "seq_days": S.SEQ_DAYS, "step_days": S.STEP_DAYS,
        "note": "Production refit on every labelled season (584 + 4,756 training-only boxes). "
                "Curve, measurements and prior_missed all end lead_days before each window. "
                "Evaluation: notebooks/deep_holdout.py --serving --tag c2 (data/evaluation/*_serving90_c2*).",
    }
    SERVED_CNN_META_PATH.write_text(json.dumps(meta, indent=2))
    return ens, meta


def load_served_cnn():
    if not SERVED_CNN_PATH.exists():
        raise FileNotFoundError(f"{SERVED_CNN_PATH} not found -- run fit_served_cnn() first.")
    return S.load_ensemble(SERVED_CNN_PATH), json.loads(SERVED_CNN_META_PATH.read_text())


def serving_inputs(features_df: pd.DataFrame, ts_by_plot: dict, labels: pd.DataFrame, cutoff) -> tuple:
    """(curves, scalars) for today's scoring, defined as every training row:
    the curve is the two years before the cutoff; prior_missed counts the
    field's missed seasons whose windows ended before it."""
    hist = features_df[["plot"]].assign(window_start=pd.Timestamp(cutoff))
    R.add_label_history(hist, labels)
    scal = features_df[list(AGRONOMIC_FEATURES)].assign(prior_missed=hist["prior_missed"].to_numpy())
    seqs = np.stack([S.sequence(ts_by_plot[p], cutoff) for p in features_df["plot"]])
    return seqs, scal[SCALAR_COLUMNS].to_numpy(dtype=float)


def score_plots(features_df: pd.DataFrame, ens, seqs, scalars, cutoff) -> tuple:
    """Scores and explains today's fields. Returns (scored, contributions,
    excluded): scored has plot, p_distress and driver_1..3 (name, log-odds
    contribution); contributions has every part's contribution per plot.

    Drivers are the parts whose replacement by a typical field's moves the
    score most (S.explain). A measurement that is the same for every field
    today cannot explain a difference between fields and is left out of
    driver selection (as before), though the score still uses it."""
    contrib = S.explain(ens, seqs, scalars, SCALAR_COLUMNS, cutoff, n_stretches=N_CURVE_STRETCHES)
    p = 1.0 / (1.0 + np.exp(-contrib.pop("margin").to_numpy()))
    batch_std = np.nanstd(scalars, axis=0)
    excluded = [c for c, sd in zip(SCALAR_COLUMNS, batch_std) if sd <= DRIVER_VARIANCE_FLOOR]
    eligible = [c for c in contrib.columns if c not in excluded]
    rows = []
    for i, plot in enumerate(features_df["plot"]):
        r = contrib.loc[i, eligible]
        top = r.abs().sort_values(ascending=False).index[:N_TOP_DRIVERS]
        row = {"plot": plot, "p_distress": float(p[i])}
        for k, f in enumerate(top, start=1):
            row[f"driver_{k}_feature"] = f
            row[f"driver_{k}_shap"] = float(r[f])
        rows.append(row)
    contrib.insert(0, "plot", features_df["plot"].to_numpy())
    return pd.DataFrame(rows), contrib, excluded
