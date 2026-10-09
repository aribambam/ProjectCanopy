"""Decision-economics layer over the Task 7 headline model.

Converts the 11-feature XGBoost's temporal-holdout predictions into lender
economics: portfolio profit as a function of the approval cutoff, under
documented loan assumptions. This is what turns "a predictor that flags
risk" into credit-scoring language — cutoffs chosen in ringgit, not F1.

METHODOLOGICAL DISCLOSURES (state these in the thesis):

1. Test-set reuse. The temporal test set (2025-04-03 + 2025-10-15) was
   evaluated exactly once by Task 7. This script re-expresses THOSE SAME
   predictions in economic terms. It refits the identical pipeline
   (same seed, same grouped CV, same feature set) and ASSERTS the
   reproduced AUC/PR-AUC match data/models/metrics.json ablation_2 before
   proceeding — if they do not match, it aborts rather than silently
   analyzing different predictions. No model or hyperparameter decision is
   conditioned on test outcomes here; only the cutoff sweep is, and the
   cutoff is presented as a post-hoc policy analysis, not a tuned claim.

2. Distress is not default. The loss parameter `lgd_distress` bundles
   P(default | distress) x loss-given-default into one demo constant. All
   monetary parameters are DEMO DEFAULTS pending the loan-officer
   interview (interview guide, Set A Q4/Q9) — the point of the analysis is
   the SHAPE of the profit curve and the sensitivity grid, not any single
   ringgit figure.

Run from repo root: .venv/bin/python notebooks/run_economics.py
Outputs: data/economics/profit_curves.csv, data/economics/summary.json,
         data/figures/economics_profit_curve.png
"""

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, "src")

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from canopy.models.dataset import (
    AGRONOMIC_FEATURES,
    X_y,
    load_full_table,
    primary_dataset,
    temporal_split,
)
from canopy.models.train import RANDOM_SEED

# ---------------------------------------------------------------------------
# Demo loan assumptions (override in one place; cite loan-officer interview
# when real values exist). Sensitivity grid spans plausible ranges.
# ---------------------------------------------------------------------------
from canopy.models.economics import LGD_DISTRESS, LGD_GRID, MARGIN, MARGIN_GRID, PRINCIPAL_RM  # noqa: E402

METRICS_PATH = Path("data/models/metrics.json")
SCORES_PATH = Path("data/scores/scores.csv")
OUT_DIR = Path("data/economics")
FIG_PATH = Path("data/figures/economics_profit_curve.png")
REPRODUCTION_TOLERANCE = 1e-6


def reproduce_holdout_predictions():
    """Refit the Task 7 ablation-2 (11-feature headline) FINAL model and
    return its holdout predictions. Rather than re-running the grouped CV
    (whose fold assignment is sklearn-version-sensitive), this reads the
    hyperparameters that CV already selected — recorded in
    data/models/metrics.json — and reproduces only select_xgb's final
    refit, which is deterministic given the seed and xgboost version.
    Aborts if the reproduced test metrics do not match metrics.json."""
    from xgboost import XGBClassifier

    df = primary_dataset(load_full_table())
    train, test = temporal_split(df)
    X_train, y_train = X_y(train, AGRONOMIC_FEATURES)
    X_test, y_test = X_y(test, AGRONOMIC_FEATURES)

    best = json.loads(METRICS_PATH.read_text())["ablation_2_exclude_obs_quality"]["xgb_best"]
    n_estimators = max(int(round(best["mean_best_iteration"])), 10)
    scale_pos_weight = (y_train == 0).sum() / max((y_train == 1).sum(), 1)
    print(f"Refitting 11-feature XGBoost final model (recorded CV winner: "
          f"depth={best['max_depth']}, lr={best['learning_rate']}, "
          f"n_estimators={n_estimators}, seed {RANDOM_SEED})...")
    if best.get("bags"):   # production model since 2026-10-09: bagged fixed-settings XGBoost
        from canopy.models.train import fit_bagged_xgb
        model = fit_bagged_xgb(X_train, y_train, train["plot"].to_numpy(), n_bags=best["bags"])[0]
    else:
        model = XGBClassifier(
            max_depth=best["max_depth"], learning_rate=best["learning_rate"],
            n_estimators=n_estimators, scale_pos_weight=scale_pos_weight,
            random_state=RANDOM_SEED, n_jobs=-1,
        )
        model.fit(X_train, y_train)
    prob = model.predict_proba(X_test)[:, 1]

    from sklearn.metrics import average_precision_score, roc_auc_score

    auc = roc_auc_score(y_test, prob)
    pr = average_precision_score(y_test, prob)

    recorded = json.loads(METRICS_PATH.read_text())["ablation_2_exclude_obs_quality"]["test_metrics"]
    d_auc, d_pr = abs(auc - recorded["auc_roc"]), abs(pr - recorded["pr_auc"])
    print(f"  reproduced AUC-ROC={auc:.6f} (recorded {recorded['auc_roc']:.6f}, diff {d_auc:.2e})")
    print(f"  reproduced PR-AUC ={pr:.6f} (recorded {recorded['pr_auc']:.6f}, diff {d_pr:.2e})")
    if d_auc > REPRODUCTION_TOLERANCE or d_pr > REPRODUCTION_TOLERANCE:
        raise SystemExit(
            "ABORT: reproduced holdout predictions do not match data/models/metrics.json "
            "(ablation_2). Economics must run on the exact Task 7 predictions."
        )
    return test.assign(p_distress=prob), y_test, prob


def profit_at_cutoff(y, prob, cutoff, margin, lgd, principal=PRINCIPAL_RM):
    """Realized portfolio economics on labeled rows: approve p < cutoff."""
    approved = prob < cutoff
    n_appr = int(approved.sum())
    if n_appr == 0:
        return {"cutoff": cutoff, "n_approved": 0, "approval_rate": 0.0,
                "portfolio_bad_rate": None, "profit_rm": 0.0, "profit_per_loan_rm": None,
                "distress_avoided_frac": 1.0}
    y_appr = y[approved]
    profit = float(((1 - y_appr) * margin * principal - y_appr * lgd * principal).sum())
    total_bad = int(y.sum())
    return {
        "cutoff": float(cutoff),
        "n_approved": n_appr,
        "approval_rate": float(n_appr / len(y)),
        "portfolio_bad_rate": float(y_appr.mean()),
        "profit_rm": profit,
        "profit_per_loan_rm": float(profit / n_appr),
        "distress_avoided_frac": float(1 - y_appr.sum() / total_bad) if total_bad else None,
    }


def sweep(y, prob, margin, lgd):
    cutoffs = np.unique(np.concatenate([np.linspace(0.0, 1.0, 201), np.unique(prob)]))
    rows = [profit_at_cutoff(y, prob, c, margin, lgd) | {"margin": margin, "lgd_distress": lgd}
            for c in cutoffs]
    return pd.DataFrame(rows)


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    test_df, y_test, prob = reproduce_holdout_predictions()
    n, prevalence = len(y_test), float(y_test.mean())
    print(f"Holdout: n={n}, distress prevalence={prevalence:.4f}")

    # --- cutoff sweeps over the sensitivity grid -------------------------
    frames = []
    for m in MARGIN_GRID:
        for l in LGD_GRID:
            frames.append(sweep(y_test, prob, m, l))
    curves = pd.concat(frames, ignore_index=True)
    curves.to_csv(OUT_DIR / "profit_curves.csv", index=False)

    # --- summary per scenario: optimal cutoff vs approve-all -------------
    scenarios = []
    for m in MARGIN_GRID:
        for l in LGD_GRID:
            sub = curves[(curves.margin == m) & (curves.lgd_distress == l)]
            approve_all = sub.loc[sub.cutoff.idxmax()]
            best = sub.loc[sub.profit_rm.idxmax()]
            scenarios.append({
                "margin": m, "lgd_distress": l,
                "approve_all_profit_rm": float(approve_all.profit_rm),
                "optimal_cutoff": float(best.cutoff),
                "optimal_profit_rm": float(best.profit_rm),
                "profit_lift_rm": float(best.profit_rm - approve_all.profit_rm),
                "profit_lift_pct": (float((best.profit_rm - approve_all.profit_rm)
                                          / abs(approve_all.profit_rm) * 100)
                                    if approve_all.profit_rm != 0 else None),
                "optimal_approval_rate": float(best.approval_rate),
                "optimal_portfolio_bad_rate": float(best.portfolio_bad_rate),
                "distress_avoided_frac": float(best.distress_avoided_frac),
            })

    central = next(s for s in scenarios
                   if s["margin"] == MARGIN and s["lgd_distress"] == LGD_DISTRESS)
    print("\nCentral scenario (margin {:.0%}, LGD|distress {:.0%}, RM{:.0f} loans):"
          .format(MARGIN, LGD_DISTRESS, PRINCIPAL_RM))
    print(f"  approve-all profit:  RM{central['approve_all_profit_rm']:,.0f}")
    print(f"  optimal cutoff p<{central['optimal_cutoff']:.3f}: RM{central['optimal_profit_rm']:,.0f} "
          f"({central['profit_lift_pct']:+.0f}% vs approve-all)")
    print(f"  approval rate {central['optimal_approval_rate']:.0%}, "
          f"bad rate among approved {central['optimal_portfolio_bad_rate']:.1%} "
          f"(vs {prevalence:.1%} unscreened), "
          f"distress events avoided {central['distress_avoided_frac']:.0%}")

    # --- apply central optimal cutoff to the production scores -----------
    # NOTE: the production model (xgboost_11feat, refit on ALL labeled data,
    # scored as-of-today) has a different score distribution than the
    # holdout-trained model, so a raw probability cutoff does NOT transfer
    # (production max p_distress can sit below the holdout cutoff). The
    # standard practice is to transfer the POLICY, not the number: apply the
    # optimal APPROVAL RATE as a percentile cutoff. Both are reported; the
    # rate-matched one is the meaningful policy. This score-scale drift is
    # itself a finding — it is exactly what probability calibration (future
    # work) would fix.
    scores = pd.read_csv(SCORES_PATH)
    auto = scores[scores.route == "auto"].sort_values("p_distress")
    cut = central["optimal_cutoff"]
    rate = central["optimal_approval_rate"]
    n_appr_rate = int(round(rate * len(auto)))
    rate_cutoff = float(auto.p_distress.iloc[n_appr_rate - 1]) if n_appr_rate else None
    declined = auto.iloc[n_appr_rate:]
    portfolio = {
        "n_plots": int(len(scores)),
        "n_manual_review": int((scores.route == "manual_review").sum()),
        "n_auto": int(len(auto)),
        "raw_cutoff_applied": cut,
        "n_auto_approve_raw_cutoff": int((auto.p_distress < cut).sum()),
        "rate_matched_policy": {
            "approval_rate": rate,
            "implied_production_cutoff": rate_cutoff,
            "n_auto_approve": n_appr_rate,
            "n_auto_decline": int(len(auto) - n_appr_rate),
            "declined_plots": declined["plot"].tolist(),
        },
    }
    print(f"\nApplied to production scores ({portfolio['n_plots']} plots), "
          f"rate-matched policy (approve {rate:.0%} of auto):")
    print(f"  {n_appr_rate} auto-approve, {len(auto) - n_appr_rate} auto-decline "
          f"(implied production cutoff p<{rate_cutoff:.3f}), "
          f"{portfolio['n_manual_review']} manual review")
    print(f"  declined plots: {', '.join(declined['plot'].tolist())}")

    summary = {
        "disclosure": __doc__.split("Run from repo root")[0].strip(),
        "assumptions": {"principal_rm": PRINCIPAL_RM, "margin_central": MARGIN,
                        "lgd_distress_central": LGD_DISTRESS,
                        "margin_grid": MARGIN_GRID, "lgd_grid": LGD_GRID},
        "holdout": {"n": n, "prevalence": prevalence},
        "scenarios": scenarios,
        "central_scenario": central,
        "production_portfolio": portfolio,
    }
    (OUT_DIR / "summary.json").write_text(json.dumps(summary, indent=2))

    # --- figure: strategy curves (profit vs approval rate) ---------------
    fig, axes = plt.subplots(1, 2, figsize=(12, 5))
    ax = axes[0]
    for l in LGD_GRID:
        sub = curves[(curves.margin == MARGIN) & (curves.lgd_distress == l)]
        sub = sub.sort_values("approval_rate")
        ax.plot(sub.approval_rate * 100, sub.profit_rm,
                label=f"LGD|distress {l:.0%}")
    ax.axhline(0, color="grey", lw=0.8)
    ax.set_xlabel("approval rate (%)")
    ax.set_ylabel("portfolio profit (RM)")
    ax.set_title(f"Strategy curves, margin {MARGIN:.0%}, RM{PRINCIPAL_RM:.0f} loans\n"
                 f"(temporal holdout, n={n}, prevalence {prevalence:.1%})")
    ax.legend()

    ax = axes[1]
    sub = curves[(curves.margin == MARGIN) & (curves.lgd_distress == LGD_DISTRESS)]
    sub = sub.sort_values("cutoff")
    ax.plot(sub.cutoff, sub.profit_rm, color="tab:green")
    ax.axvline(central["optimal_cutoff"], color="tab:red", ls="--",
               label=f"optimal cutoff {central['optimal_cutoff']:.3f}")
    ax.axhline(central["approve_all_profit_rm"], color="grey", ls=":",
               label="approve-all")
    ax.axhline(0, color="grey", lw=0.8)
    ax.set_xlabel("approval cutoff (approve if p_distress < cutoff)")
    ax.set_ylabel("portfolio profit (RM)")
    ax.set_title("Profit vs cutoff, central scenario")
    ax.legend()
    fig.tight_layout()
    FIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(FIG_PATH, dpi=150)
    print(f"\nWrote {OUT_DIR/'profit_curves.csv'}, {OUT_DIR/'summary.json'}, {FIG_PATH}")


if __name__ == "__main__":
    main()
