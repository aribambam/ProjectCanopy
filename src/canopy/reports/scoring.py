"""Task 9a: production-style scoring pass.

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
SERVED_MODEL_PATH = MODELS_DIR / "xgboost_11feat.joblib"
SERVED_MODEL_META_PATH = MODELS_DIR / "xgboost_11feat.meta.json"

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


def fit_served_model(log=print):
    """Refits the headline model (AGRONOMIC_FEATURES; fixed-settings XGBoost,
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
    SERVED_MODEL_META_PATH.write_text(json.dumps({
        "feature_columns": AGRONOMIC_FEATURES,
        "n_training_rows": len(primary),
        "training_prevalence": float(y.mean()),
        "best_hyperparams": best,
        "note": "Refit on Task 7's full primary (train+test) labeled set — a production "
                "refit, not the Task 7 temporal-holdout evaluation model.",
    }, indent=2, default=str))
    return model, best


def load_served_model():
    if not SERVED_MODEL_PATH.exists():
        raise FileNotFoundError(f"{SERVED_MODEL_PATH} not found — run fit_served_model() first.")
    return joblib.load(SERVED_MODEL_PATH)


def score_plots(features_df: pd.DataFrame, model, feature_columns=AGRONOMIC_FEATURES) -> pd.DataFrame:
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
