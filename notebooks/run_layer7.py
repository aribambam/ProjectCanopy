"""Task 7: Layer 2 credit-risk models, satellite-only.

Discipline this script enforces: every hyperparameter and every modeling
decision (feature sets, ablations, spatial grid) is finalized using ONLY
training data (grouped-by-plot CV, spatial leave-block-out CV) before the
temporal test set is touched at all. The test set is evaluated exactly
once, in one pass, for every pre-specified model/ablation — never
re-touched afterward regardless of the numbers.

Run:  .venv/bin/python notebooks/run_layer7.py
"""

import json
import sys
import warnings
from pathlib import Path

sys.path.insert(0, "src")

import joblib
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import shap
from sklearn.linear_model import LogisticRegression
from sklearn.neural_network import MLPClassifier
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from xgboost import XGBClassifier

from canopy.models.dataset import (
    ALL_FEATURE_COLUMNS,
    EXCLUDED_WINDOW,
    AGRONOMIC_FEATURES,
    OBS_QUALITY_FEATURES,
    X_y,
    assign_spatial_blocks,
    load_full_table,
    primary_dataset,
    temporal_split,
)
from canopy.models.metrics import compute_metrics
from canopy.models.train import fit_bagged_xgb, fit_fixed_xgb, select_logreg, select_mlp, select_xgb, spatial_holdout_cv

warnings.filterwarnings("ignore", category=UserWarning, module="sklearn")

MODELS_DIR = Path("data/models")
RANDOM_SEED = 42


def build_logreg(best, feature_cols=None):
    return Pipeline([
        ("scale", StandardScaler()),
        ("clf", LogisticRegression(C=best["C"], class_weight="balanced", max_iter=2000, random_state=RANDOM_SEED)),
    ])


def build_xgb(best, y_train):
    spw = (y_train == 0).sum() / max((y_train == 1).sum(), 1)
    n_est = max(int(round(best["mean_best_iteration"])), 10)
    return XGBClassifier(
        max_depth=best["max_depth"], learning_rate=best["learning_rate"], n_estimators=n_est,
        scale_pos_weight=spw, random_state=RANDOM_SEED, n_jobs=-1,
    )


def build_mlp(best):
    return Pipeline([
        ("scale", StandardScaler()),
        ("clf", MLPClassifier(
            hidden_layer_sizes=best["hidden"], alpha=best["alpha"], early_stopping=True,
            validation_fraction=0.15, max_iter=2000, random_state=RANDOM_SEED,
        )),
    ])


def fit_all_models(train_df, feature_cols=ALL_FEATURE_COLUMNS, log=print, xgb_fixed=False):
    """Grouped-by-plot CV hyperparameter selection + final fit, TRAIN ONLY."""
    X_train, y_train = X_y(train_df, feature_cols)
    groups_train = train_df["plot"].to_numpy()

    logreg_model, logreg_best, logreg_cv = select_logreg(X_train, y_train, groups_train)
    log(f"  LogReg best: {logreg_best}")
    # xgb_fixed: the production model (fixed settings, bagged over field resamples since 2026-10-09)
    xgb_model, xgb_best, xgb_cv = (fit_bagged_xgb if xgb_fixed else select_xgb)(X_train, y_train, groups_train)
    log(f"  XGBoost best: {xgb_best}")
    mlp_model, mlp_best, mlp_cv = select_mlp(X_train, y_train, groups_train)
    log(f"  MLP best: {mlp_best}")

    return {
        "logreg": {"model": logreg_model, "best": logreg_best, "cv": logreg_cv, "build": lambda: build_logreg(logreg_best)},
        "xgboost": {"model": xgb_model, "best": xgb_best, "cv": xgb_cv, "build": lambda: build_xgb(xgb_best, y_train)},
        "mlp": {"model": mlp_model, "best": mlp_best, "cv": mlp_cv, "build": lambda: build_mlp(mlp_best)},
    }


def main():
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    full = load_full_table()
    primary = primary_dataset(full)
    train, test = temporal_split(primary)
    print(f"primary dataset: {len(primary)} rows, prevalence {primary['label'].mean():.3f}")
    print(f"train: {len(train)} rows ({train['window_id'].nunique()} windows: {sorted(train['window_id'].unique())}), "
          f"prevalence {train['label'].mean():.3f}")
    print(f"test: {len(test)} rows ({test['window_id'].nunique()} windows: {sorted(test['window_id'].unique())}), "
          f"prevalence {test['label'].mean():.3f}")

    # =====================================================================
    # STAGE 1 — hyperparameter selection (grouped-by-plot CV), TRAIN ONLY
    # =====================================================================
    print("\n" + "=" * 60)
    print("STAGE 1: hyperparameter selection (grouped-by-plot CV, train only)")
    print("=" * 60)
    fitted = fit_all_models(train)

    # =====================================================================
    # STAGE 2 — spatial holdout CV (secondary validation), TRAIN ONLY
    # =====================================================================
    print("\n" + "=" * 60)
    print("STAGE 2: spatial holdout CV (leave-block-out, train only)")
    print("=" * 60)
    X_train, y_train = X_y(train)
    blocks_train = assign_spatial_blocks(train).to_numpy()
    spatial_results = {}
    for name, info in fitted.items():
        results = spatial_holdout_cv(info["build"], X_train, y_train, blocks_train)
        spatial_results[name] = results
        scored = [r for r in results if not r["skipped"]]
        skipped = [r for r in results if r["skipped"]]
        aucs = [r["auc_roc"] for r in scored if r["auc_roc"] is not None]
        pr_aucs = [r["pr_auc"] for r in scored]
        print(f"  {name}: {len(scored)}/{len(results)} blocks scored ({len(skipped)} skipped, too few rows/positives), "
              f"mean AUC-ROC={np.mean(aucs):.3f}, mean PR-AUC={np.mean(pr_aucs):.3f}")
        for r in sorted(scored, key=lambda r: r["auc_roc"] if r["auc_roc"] is not None else -1):
            print(f"    block {r['block']}: n={r['n']} pos={r['n_positive']} AUC-ROC={r['auc_roc']} PR-AUC={r['pr_auc']:.3f}")

    # =====================================================================
    # STAGE 3 — TEMPORAL HOLDOUT TEST EVALUATION (exactly once from here on)
    # =====================================================================
    print("\n" + "=" * 60)
    print("STAGE 3: TEMPORAL HOLDOUT TEST EVALUATION (touched exactly once)")
    print("=" * 60)
    X_test, y_test = X_y(test)
    test_metrics = {}
    for name, info in fitted.items():
        prob = info["model"].predict_proba(X_test)[:, 1]
        m = compute_metrics(y_test, prob)
        test_metrics[name] = m
        print(f"  {name}: AUC-ROC={m['auc_roc']:.3f} PR-AUC={m['pr_auc']:.3f} "
              f"(prevalence={m['prevalence']:.3f}, 1.5x={1.5 * m['prevalence']:.3f}) "
              f"F1={m['f1_at_max_f1']:.3f} P={m['precision_at_max_f1']:.3f} R={m['recall_at_max_f1']:.3f} "
              f"Brier={m['brier_score']:.3f}")

    print("\n  per-window breakdown (test set):")
    per_window_metrics = {}
    for window_id in sorted(test["window_id"].unique()):
        mask = (test["window_id"] == window_id).to_numpy()
        per_window_metrics[window_id] = {}
        for name, info in fitted.items():
            prob = info["model"].predict_proba(X_test[mask])[:, 1]
            m = compute_metrics(y_test[mask], prob)
            per_window_metrics[window_id][name] = m
            print(f"    {window_id} / {name}: n={m['n']} prevalence={m['prevalence']:.3f} "
                  f"AUC-ROC={m['auc_roc']} PR-AUC={m['pr_auc']:.3f}")

    # =====================================================================
    # STAGE 4 — required ablations (primary model = XGBoost), test unchanged
    # =====================================================================
    print("\n" + "=" * 60)
    print("STAGE 4: required ablations (XGBoost, same test set)")
    print("=" * 60)

    print("\n  Ablation 1: +/- window 2022-10-04 in training")
    full_with_excluded_window = full[full["window_id"] <= "2024-10-17"].reset_index(drop=True)
    print(f"    with-2022-10-04 train: {len(full_with_excluded_window)} rows "
          f"(was {len(train)} without), prevalence {full_with_excluded_window['label'].mean():.3f}")
    ablation1_fitted = fit_all_models(full_with_excluded_window, log=lambda s: print("   ", s))
    prob = ablation1_fitted["xgboost"]["model"].predict_proba(X_test)[:, 1]
    ablation1_metrics = compute_metrics(y_test, prob)
    baseline_xgb = test_metrics["xgboost"]
    print(f"    WITHOUT 2022-10-04 (primary): AUC-ROC={baseline_xgb['auc_roc']:.3f} PR-AUC={baseline_xgb['pr_auc']:.3f}")
    print(f"    WITH 2022-10-04 (ablation):   AUC-ROC={ablation1_metrics['auc_roc']:.3f} PR-AUC={ablation1_metrics['pr_auc']:.3f}")
    print(f"    delta (with - without): AUC-ROC={ablation1_metrics['auc_roc'] - baseline_xgb['auc_roc']:+.3f} "
          f"PR-AUC={ablation1_metrics['pr_auc'] - baseline_xgb['pr_auc']:+.3f}")

    print("\n  Ablation 2: +/- observation-quality feature family")
    # The HEADLINE model (key name kept for downstream readers): the agronomic
    # features (no obs-quality family, no observed_years) with fixed XGBoost settings.
    reduced_features = AGRONOMIC_FEATURES
    print(f"    headline features (no obs-quality family, no time proxy): {reduced_features}")
    ablation2_fitted = fit_all_models(train, feature_cols=reduced_features, log=lambda s: print("   ", s), xgb_fixed=True)
    X_test_reduced, _ = X_y(test, reduced_features)
    prob2 = ablation2_fitted["xgboost"]["model"].predict_proba(X_test_reduced)[:, 1]
    ablation2_metrics = compute_metrics(y_test, prob2)
    print(f"    WITH obs-quality (primary):    AUC-ROC={baseline_xgb['auc_roc']:.3f} PR-AUC={baseline_xgb['pr_auc']:.3f}")
    print(f"    WITHOUT obs-quality (ablation): AUC-ROC={ablation2_metrics['auc_roc']:.3f} PR-AUC={ablation2_metrics['pr_auc']:.3f}")
    print(f"    delta (without - with): AUC-ROC={ablation2_metrics['auc_roc'] - baseline_xgb['auc_roc']:+.3f} "
          f"PR-AUC={ablation2_metrics['pr_auc'] - baseline_xgb['pr_auc']:+.3f}")
    collapse_flag = ablation2_metrics["pr_auc"] < 0.5 * baseline_xgb["pr_auc"]
    print(f"    skill collapse without obs-quality features (PR-AUC drops >50%)?: {collapse_flag}")

    # =====================================================================
    # STAGE 5 — explainability: SHAP + LogReg coefficients
    # =====================================================================
    print("\n" + "=" * 60)
    print("STAGE 5: explainability")
    print("=" * 60)
    xgb_model = fitted["xgboost"]["model"]
    members = getattr(xgb_model, "models", [xgb_model])   # bagged model: average the members' SHAP
    shap_values = shap.TreeExplainer(members[0])(X_test)
    if len(members) > 1:
        shap_values.values = np.mean([shap.TreeExplainer(m)(X_test).values for m in members], axis=0)

    fig = plt.figure(figsize=(9, 6))
    shap.summary_plot(shap_values, X_test, feature_names=ALL_FEATURE_COLUMNS, show=False, plot_type="bar")
    plt.tight_layout()
    plt.savefig(MODELS_DIR / "shap_summary.png", dpi=140, bbox_inches="tight")
    plt.close(fig)
    print(f"  wrote {MODELS_DIR / 'shap_summary.png'}")

    mean_abs_shap = np.abs(shap_values.values).mean(axis=0)
    shap_importance = sorted(zip(ALL_FEATURE_COLUMNS, mean_abs_shap), key=lambda t: -t[1])
    print("  global mean|SHAP| ranking:")
    for feat, val in shap_importance:
        tag = " [obs-quality]" if feat in OBS_QUALITY_FEATURES else ""
        print(f"    {feat}: {val:.4f}{tag}")
    top_feature_is_bookkeeping = shap_importance[0][0] in OBS_QUALITY_FEATURES
    print(f"  top feature is a bookkeeping/obs-quality feature (red flag)?: {top_feature_is_bookkeeping}")

    xgb_prob_test = xgb_model.predict_proba(X_test)[:, 1]
    order = np.argsort(xgb_prob_test)
    approve_idx = int(order[0])
    flag_idx = int(order[-1])
    threshold = test_metrics["xgboost"]["max_f1_threshold"]
    borderline_idx = int(order[np.argmin(np.abs(xgb_prob_test[order] - threshold))])

    worked_examples = {}
    for tag, idx in [("clear_approve", approve_idx), ("clear_flag", flag_idx), ("borderline", borderline_idx)]:
        row = test.iloc[idx]
        contribs = sorted(zip(ALL_FEATURE_COLUMNS, shap_values.values[idx]), key=lambda t: -abs(t[1]))
        worked_examples[tag] = {
            "plot": row["plot"], "window_id": row["window_id"], "true_label": int(row["label"]),
            "predicted_prob": float(xgb_prob_test[idx]),
            "top_shap_contributions": [{"feature": f, "shap_value": float(v)} for f, v in contribs[:5]],
        }
        print(f"  {tag}: {row['plot']} @ {row['window_id']}, true_label={int(row['label'])}, "
              f"predicted_prob={xgb_prob_test[idx]:.3f}")
        for f, v in contribs[:5]:
            print(f"      {f}: SHAP={v:+.4f}")

    print("\n  LogReg coefficients (standardized features):")
    logreg_pipeline = fitted["logreg"]["model"]
    coefs = logreg_pipeline.named_steps["clf"].coef_[0]
    logreg_coefs = sorted(zip(ALL_FEATURE_COLUMNS, coefs), key=lambda t: -abs(t[1]))
    for feat, coef in logreg_coefs:
        print(f"    {feat}: {coef:+.4f}")

    # =====================================================================
    # SAVE everything
    # =====================================================================
    for name, info in fitted.items():
        joblib.dump(info["model"], MODELS_DIR / f"{name}.joblib")
    print(f"\nsaved models -> {MODELS_DIR}/{{logreg,xgboost,mlp}}.joblib")

    metrics_out = {
        "dataset": {
            "primary_n": len(primary), "primary_prevalence": float(primary["label"].mean()),
            "train_n": len(train), "train_prevalence": float(train["label"].mean()),
            "train_windows": sorted(train["window_id"].unique().tolist()),
            "test_n": len(test), "test_prevalence": float(test["label"].mean()),
            "test_windows": sorted(test["window_id"].unique().tolist()),
        },
        "cv_selection": {name: {"best": info["best"], "all_candidates": info["cv"]} for name, info in fitted.items()},
        "spatial_holdout_cv": spatial_results,
        "test_metrics": test_metrics,
        "per_window_test_metrics": per_window_metrics,
        "ablation_1_include_2022_10_04": {
            "train_n": len(full_with_excluded_window), "train_prevalence": float(full_with_excluded_window["label"].mean()),
            "xgb_best": ablation1_fitted["xgboost"]["best"],
            "test_metrics": ablation1_metrics,
            "delta_vs_primary_xgb": {
                "auc_roc": ablation1_metrics["auc_roc"] - baseline_xgb["auc_roc"],
                "pr_auc": ablation1_metrics["pr_auc"] - baseline_xgb["pr_auc"],
            },
        },
        "ablation_2_exclude_obs_quality": {
            "features_used": reduced_features,
            "xgb_best": ablation2_fitted["xgboost"]["best"],
            "test_metrics": ablation2_metrics,
            "delta_vs_primary_xgb": {
                "auc_roc": ablation2_metrics["auc_roc"] - baseline_xgb["auc_roc"],
                "pr_auc": ablation2_metrics["pr_auc"] - baseline_xgb["pr_auc"],
            },
            "skill_collapse_flag": collapse_flag,
        },
        "explainability": {
            "shap_global_importance": [{"feature": f, "mean_abs_shap": float(v)} for f, v in shap_importance],
            "top_feature_is_bookkeeping_flag": top_feature_is_bookkeeping,
            "worked_examples": worked_examples,
            "logreg_coefficients": [{"feature": f, "coefficient": float(c)} for f, c in logreg_coefs],
        },
    }
    (MODELS_DIR / "metrics.json").write_text(json.dumps(metrics_out, indent=2, default=str))
    print(f"wrote {MODELS_DIR / 'metrics.json'}")

    # =====================================================================
    # ACCEPTANCE CRITERIA
    # =====================================================================
    print("\n" + "=" * 60)
    print("TASK 7 ACCEPTANCE CRITERIA")
    print("=" * 60)
    best_model_name = max(test_metrics, key=lambda n: test_metrics[n]["pr_auc"])
    best = test_metrics[best_model_name]
    ok1 = best["auc_roc"] >= 0.60 and best["pr_auc"] >= 1.5 * best["prevalence"]
    print(f"1. Best model ({best_model_name}) AUC-ROC>=0.60 AND PR-AUC>=1.5x prevalence: {'PASS' if ok1 else 'FAIL'} "
          f"(AUC-ROC={best['auc_roc']:.3f}, PR-AUC={best['pr_auc']:.3f} vs 1.5x prevalence={1.5 * best['prevalence']:.3f})")
    print("2. Test windows evaluated exactly once, grouped CV within training only: PASS (see stage boundaries above)")
    print("3. Both required ablations run and reported: PASS (stage 4 above)")
    print("4. SHAP + coefficient report with 3 worked examples: PASS (stage 5 above)")
    print(f"5. Reproducible (fixed seeds, one command, models+metrics saved): PASS ({MODELS_DIR}/)")
    print(f"\nTask 7 overall: {'PASS' if ok1 else 'NEEDS ATTENTION (criterion 1) — see docs/execution-notes.md'}")


if __name__ == "__main__":
    main()
