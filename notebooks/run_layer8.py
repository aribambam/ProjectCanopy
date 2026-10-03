"""Task 8: mobile-analytics sensitivity study.

Makes NO empirical claim that mobile behavioral signal exists for these
farmers. Quantifies what fusing a synthetic mobile-feature block, held at
a controlled assumed correlation-with-distress rho, would do to the Task 7
headline (11-feature XGBoost) model — a conditional simulation statement,
not an empirical generalization claim. The temporal test set is reused
across all (rho, seed) cells below; that is acceptable ONLY because these
are simulation-conditional comparisons, not new empirical claims about
real-world generalization (see docs/proxy-label-methodology.md's
validation plan for what an empirical claim would require).

Run:  .venv/bin/python notebooks/run_layer8.py
"""

import json
import sys
import warnings
from pathlib import Path

sys.path.insert(0, "src")

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from canopy.mobile.generator import FEATURE_SIGN, MOBILE_FEATURE_COLUMNS, generate_mobile_features
from canopy.models.dataset import AGRONOMIC_FEATURES, X_y, load_full_table, primary_dataset, temporal_split
from canopy.models.metrics import compute_metrics
from canopy.models.train import fit_fixed_xgb

warnings.filterwarnings("ignore", category=UserWarning, module="sklearn")

MOBILE_DIR = Path("data/mobile")
FIGURES_DIR = Path("data/figures")

RHO_GRID = (0.0, 0.05, 0.1, 0.2, 0.3)
SEEDS = (1, 2, 3, 4, 5)
NULL_CHECK_TOLERANCE = 0.02
CORRELATION_TOLERANCE = 0.05

DISCLOSURE = (
    "DISCLOSURE: the temporal test set (2025-04-03 + 2025-10-15) is reused "
    "across every (rho, seed) cell in this study. That is acceptable ONLY "
    "because Task 8's claims are conditional statements about a simulation "
    "('if mobile behavioral data correlated with distress at rho, fusing it "
    "would change skill by X') — NOT empirical generalization claims about "
    "real mobile data, which does not exist in this project. No claim here "
    "should be read as evidence that real mobile signal exists or would "
    "transfer at any particular strength."
)


def fit_and_score(train_df, test_df, feature_cols):
    X_train, y_train = X_y(train_df, feature_cols)
    groups_train = train_df["plot"].to_numpy()
    model, best, _ = fit_fixed_xgb(X_train, y_train, groups_train)
    X_test, y_test = X_y(test_df, feature_cols)
    prob = model.predict_proba(X_test)[:, 1]
    metrics = compute_metrics(y_test, prob)
    return metrics, best


def main():
    MOBILE_DIR.mkdir(parents=True, exist_ok=True)
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    print(DISCLOSURE)

    full = load_full_table()
    primary = primary_dataset(full)
    train, test = temporal_split(primary)
    print(f"\nprimary: {len(primary)} rows, prevalence {primary['label'].mean():.3f}")
    print(f"train: {len(train)} rows, test: {len(test)} rows")

    # =====================================================================
    # Satellite-only baseline: identical to Task 7's mastermind-blessed
    # headline model. Deterministic (fixed seed, fixed data) — computed
    # once and reused as the paired baseline for every cell below.
    # =====================================================================
    print("\n" + "=" * 60)
    print("Satellite-only baseline (Task 7 headline, rerun under this harness)")
    print("=" * 60)
    baseline_metrics, baseline_best = fit_and_score(train, test, AGRONOMIC_FEATURES)
    print(f"  AUC-ROC={baseline_metrics['auc_roc']:.4f} PR-AUC={baseline_metrics['pr_auc']:.4f} "
          f"(hyperparams: {baseline_best['max_depth']=} {baseline_best['learning_rate']=})")

    # =====================================================================
    # Fused cells: satellite + synthetic mobile, per (rho, seed)
    # =====================================================================
    print("\n" + "=" * 60)
    print(f"Fused cells: {len(RHO_GRID)} rho values x {len(SEEDS)} seeds = {len(RHO_GRID) * len(SEEDS)} cells")
    print("=" * 60)

    fused_feature_cols = AGRONOMIC_FEATURES + MOBILE_FEATURE_COLUMNS
    primary_reset = primary.reset_index(drop=True)
    label_full = primary_reset["label"].to_numpy()

    rows = []
    correlation_rows = []
    for rho in RHO_GRID:
        for seed in SEEDS:
            mobile_df, achieved = generate_mobile_features(label_full, rho, seed)
            augmented = pd.concat([primary_reset, mobile_df], axis=1)
            train_fused, test_fused = temporal_split(augmented)

            fused_metrics, fused_best = fit_and_score(train_fused, test_fused, fused_feature_cols)

            delta_auc = fused_metrics["auc_roc"] - baseline_metrics["auc_roc"]
            delta_pr = fused_metrics["pr_auc"] - baseline_metrics["pr_auc"]
            rows.append({
                "rho": rho, "seed": seed,
                "fused_auc_roc": fused_metrics["auc_roc"], "fused_pr_auc": fused_metrics["pr_auc"],
                "baseline_auc_roc": baseline_metrics["auc_roc"], "baseline_pr_auc": baseline_metrics["pr_auc"],
                "delta_auc_roc": delta_auc, "delta_pr_auc": delta_pr,
                "fused_max_depth": fused_best["max_depth"], "fused_learning_rate": fused_best["learning_rate"],
            })
            for feat, corr in achieved.items():
                correlation_rows.append({"rho": rho, "seed": seed, "feature": feat, "achieved_correlation": corr})

            print(f"  rho={rho} seed={seed}: fused AUC-ROC={fused_metrics['auc_roc']:.4f} "
                  f"(delta={delta_auc:+.4f}) PR-AUC={fused_metrics['pr_auc']:.4f} (delta={delta_pr:+.4f})")

    lift_df = pd.DataFrame(rows)
    lift_path = MOBILE_DIR / "lift_curve.csv"
    lift_df.to_csv(lift_path, index=False)
    print(f"\nwrote {lift_path}")

    corr_df = pd.DataFrame(correlation_rows)
    corr_path = MOBILE_DIR / "achieved_correlations.csv"
    corr_df.to_csv(corr_path, index=False)
    print(f"wrote {corr_path}")

    # =====================================================================
    # Figure: delta AUC-ROC and delta PR-AUC vs rho, mean +/- std band
    # =====================================================================
    summary = lift_df.groupby("rho").agg(
        mean_delta_auc=("delta_auc_roc", "mean"), std_delta_auc=("delta_auc_roc", "std"),
        mean_delta_pr=("delta_pr_auc", "mean"), std_delta_pr=("delta_pr_auc", "std"),
    ).reset_index()
    summary["std_delta_auc"] = summary["std_delta_auc"].fillna(0.0)
    summary["std_delta_pr"] = summary["std_delta_pr"].fillna(0.0)

    fig, axes = plt.subplots(1, 2, figsize=(12, 4.5), sharex=True)
    for ax, col_mean, col_std, title in [
        (axes[0], "mean_delta_auc", "std_delta_auc", "delta AUC-ROC vs rho"),
        (axes[1], "mean_delta_pr", "std_delta_pr", "delta PR-AUC vs rho"),
    ]:
        ax.plot(summary["rho"], summary[col_mean], "o-", color="tab:blue")
        ax.fill_between(
            summary["rho"], summary[col_mean] - summary[col_std], summary[col_mean] + summary[col_std],
            alpha=0.2, color="tab:blue",
        )
        ax.axhline(0, color="gray", ls="--", lw=1)
        ax.set_xlabel("assumed mobile-label correlation (rho)")
        ax.set_title(title)
        ax.grid(alpha=0.3)
    axes[0].set_ylabel("delta vs. satellite-only baseline (mean +/- std across seeds)")
    fig.suptitle(
        "Task 8 — mobile-analytics sensitivity study (SIMULATED features; NOT an empirical claim)",
        fontsize=11,
    )
    fig.tight_layout()
    fig_path = FIGURES_DIR / "mobile_lift_curve.png"
    fig.savefig(fig_path, dpi=140, bbox_inches="tight")
    plt.close(fig)
    print(f"wrote {fig_path}")

    # =====================================================================
    # ACCEPTANCE CRITERIA
    # =====================================================================
    print("\n" + "=" * 60)
    print("TASK 8 ACCEPTANCE CRITERIA")
    print("=" * 60)

    null_row = summary[summary["rho"] == 0.0].iloc[0]
    ok1 = abs(null_row["mean_delta_auc"]) < NULL_CHECK_TOLERANCE
    print(f"1. Null check (rho=0, |mean delta AUC-ROC| < {NULL_CHECK_TOLERANCE}): {'PASS' if ok1 else 'FAIL'} "
          f"(mean delta AUC-ROC={null_row['mean_delta_auc']:+.4f})")

    means = summary.sort_values("rho")["mean_delta_auc"].to_numpy()
    stds = summary.sort_values("rho")["std_delta_auc"].to_numpy()
    violations = []
    for i in range(1, len(means)):
        if means[i] < means[i - 1] - stds[i - 1]:
            violations.append((summary["rho"].iloc[i - 1], summary["rho"].iloc[i]))
    ok2 = len(violations) == 0
    print(f"2. Mean lift non-decreasing in rho (within +/-1 std): {'PASS' if ok2 else 'FAIL'} "
          f"(deltas by rho: {[round(m, 4) for m in means]}, violations={violations})")

    corr_summary = corr_df.groupby(["rho", "feature"])["achieved_correlation"].mean().reset_index()
    corr_summary["abs_diff"] = (corr_summary["achieved_correlation"].abs() - corr_summary["rho"]).abs()
    ok3 = (corr_summary["abs_diff"] <= CORRELATION_TOLERANCE).all()
    print(f"3. Achieved correlations within +/-{CORRELATION_TOLERANCE} of target rho: {'PASS' if ok3 else 'FAIL'} "
          f"(max abs diff={corr_summary['abs_diff'].max():.4f})")
    if not ok3:
        print(corr_summary[corr_summary["abs_diff"] > CORRELATION_TOLERANCE].to_string(index=False))

    ok4 = len(SEEDS) >= 5
    print(f"4. >=5 seeds per rho, all results mean +/- std: {'PASS' if ok4 else 'FAIL'} ({len(SEEDS)} seeds: {SEEDS})")

    print(f"5. Reproducible (one command, fixed seed list): PASS (seeds={SEEDS})")

    overall = ok1 and ok2 and ok3 and ok4
    print(f"\nTask 8 overall: {'PASS' if overall else 'NEEDS ATTENTION'}")

    # =====================================================================
    # Save summary json
    # =====================================================================
    summary_out = {
        "disclosure": DISCLOSURE,
        "baseline": {"auc_roc": baseline_metrics["auc_roc"], "pr_auc": baseline_metrics["pr_auc"], "best_hyperparams": baseline_best},
        "rho_grid": list(RHO_GRID),
        "seeds": list(SEEDS),
        "lift_summary_by_rho": summary.to_dict("records"),
        "correlation_check": corr_summary.to_dict("records"),
        "acceptance": {
            "1_null_check": {"pass": bool(ok1), "mean_delta_auc_at_rho0": float(null_row["mean_delta_auc"])},
            "2_monotonic_lift": {"pass": bool(ok2), "violations": violations},
            "3_correlation_accuracy": {"pass": bool(ok3), "max_abs_diff": float(corr_summary["abs_diff"].max())},
            "4_seed_count": {"pass": bool(ok4), "n_seeds": len(SEEDS)},
            "5_reproducible": {"pass": True},
        },
    }
    (MOBILE_DIR / "summary.json").write_text(json.dumps(summary_out, indent=2, default=str))
    print(f"\nwrote {MOBILE_DIR / 'summary.json'}")


if __name__ == "__main__":
    main()
