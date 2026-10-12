"""Model bake-off (2026-10-11): which learner should score the block?

Everything below was fixed before any result was seen.

Candidates (settings fixed in advance; canopy.models.candidates):
  xgb_bagged    production: bagged XGBoost (25 field resamples)
  logreg_fixed  logistic regression, C = 0.1, balanced classes
  enet          logistic regression with elastic-net penalty (l1_ratio 0.5, C = 0.1)
  ebm           Explainable Boosting Machine (InterpretML), no interactions
  xgb_mono      production's bagged XGBoost with monotonic constraints
                (directions written down in candidates.MONOTONE_DIRECTION)
  rf            random forest, 500 trees, min 10 seasons per leaf, balanced
Each on two feature sets: the 9 production measurements ("base"), and the
same plus prior_missed, the count of earlier missed seasons ("+history").
12 combinations.

Harness: exactly the production harness (canopy.evaluation.robustness):
production labels, rolling folds (train <= 2023-10 -> test 2024; train
<= 2024-10 -> test 2025), one un-jittered run with a 1,000-resample field
bootstrap, plus 20 runs with 0.15 dB jitter. Every combination sees the same
tables in each run (built once per run), so differences are paired.

Primary metric: within-season AUC, bad-weighted, on the fields production
actually scores (auc_within_w_served), mean over valid jittered runs.

Selection rule:
  1. score = mean of the 2024 and 2025 fold means (each year counts equally)
  2. every combination within 0.010 of the best score counts as tied
  3. among the tied, the most explainable wins, in this order:
     logreg_fixed > enet > ebm > xgb_mono > xgb_bagged > rf;
     "base" before "+history" for the same learner
  Also reported, not used to choose: per-year means and run ranges, paired
  wins vs production, bootstrap CIs, AUC on missed seasons / weak harvests,
  the decline-5% catch and profit.

Disclosure: the 2024 and 2025 test seasons have been examined many times
during development (label rule, features, boundaries, audit). This is a
second look, not a clean hold-out.

Self-check: the un-jittered production run must reproduce the 2026-10-09
headline run (data/evaluation/robustness_headline_runs.csv).

Run:  .venv/bin/python notebooks/model_bakeoff.py [--runs 20] [--workers 6]
Writes data/evaluation/model_bakeoff_runs.csv and model_bakeoff_summary.csv.
"""

import argparse
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from canopy.evaluation import robustness as R
from canopy.models import candidates as C
from canopy.models.dataset import AGRONOMIC_FEATURES

OUT = Path("data/evaluation")
FEATURE_SETS = {"base": list(AGRONOMIC_FEATURES), "+history": list(AGRONOMIC_FEATURES) + ["prior_missed"]}
LEARNERS = ["logreg_fixed", "enet", "ebm", "xgb_mono", "xgb_bagged", "rf"]   # explainability order
TIE_MARGIN = 0.010
METRIC = "auc_within_w_served"

# Registered at import so spawned worker processes have them too.
R.SELECTORS.update({
    "enet": C.fit_enet_logreg, "ebm": C.fit_ebm, "rf": C.fit_random_forest,
    "xgb_mono|base": C.make_monotone_bagged_xgb(FEATURE_SETS["base"]),
    "xgb_mono|+history": C.make_monotone_bagged_xgb(FEATURE_SETS["+history"]),
})


def one_run(sigma: float, seed: int) -> list:
    t = R.variant_tables(R.Variant("bakeoff", "data/timeseries"), sigma, seed)
    rows = []
    for fs, feats in FEATURE_SETS.items():
        for learner in LEARNERS:
            key = f"xgb_mono|{fs}" if learner == "xgb_mono" else learner
            for r in R.evaluate_folds(t.train_tab, feats, test_training=t.standard, model=key,
                                      bootstrap=R.BOOTSTRAP_RESAMPLES if sigma == 0 else 0):
                r.update(learner=learner, features=fs, variant=f"{learner} {fs}", sigma_db=sigma, seed=seed)
                rows.append(r)
    return rows


def choose(summary: pd.DataFrame) -> pd.DataFrame:
    s = summary.pivot_table(index=["learner", "features"], columns="fold", values=f"{METRIC}_mean").reset_index()
    s["score"] = (s["2024"] + s["2025"]) / 2
    best = s["score"].max()
    s["tied_with_best"] = s["score"] >= best - TIE_MARGIN
    s["order"] = s["learner"].map(LEARNERS.index) * 2 + (s["features"] == "+history")
    s = s.sort_values(["tied_with_best", "order"], ascending=[False, True])
    s["chosen"] = False
    s.iloc[0, s.columns.get_loc("chosen")] = True
    return s.drop(columns="order").sort_values("score", ascending=False)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=20)
    ap.add_argument("--workers", type=int, default=6)
    args = ap.parse_args()
    jobs = [(0.0, 0)] + [(0.15, s) for s in range(1, args.runs + 1)]
    rows = []
    with ProcessPoolExecutor(args.workers) as pool:
        for i, res in enumerate(pool.map(one_run, *zip(*jobs)), 1):
            rows += res
            print(f"  {i}/{len(jobs)} runs done", flush=True)
    df = pd.DataFrame(rows)

    # self-check against the recorded production headline (un-jittered run)
    ref = pd.read_csv(OUT / "robustness_headline_runs.csv")
    ref = ref[(ref["sigma_db"] == 0) & (ref["variant"] == "production")]
    ref = ref.set_index(ref["fold"].astype(str))
    mine = df[(df.sigma_db == 0) & (df.variant == "xgb_bagged base")]
    mine = mine.set_index(mine["fold"].astype(str))
    gaps = {f: abs(float(mine.at[f, METRIC]) - float(ref.at[f, METRIC])) for f in mine.index}
    print("self-check vs headline:", {f: round(g, 6) for f, g in gaps.items()})
    if max(gaps.values()) > 1e-6:
        raise SystemExit("bake-off does not reproduce the production headline; results not trusted")

    OUT.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUT / "model_bakeoff_runs.csv", index=False)
    summary = R.summarise(df)
    summary[["learner", "features"]] = summary["variant"].str.split(" ", n=1, expand=True)
    summary["fold"] = summary["fold"].astype(str)
    summary.to_csv(OUT / "model_bakeoff_summary.csv", index=False)

    # paired wins vs production, per fold, on the jittered runs
    jit = df[(df.sigma_db > 0) & df["valid"].fillna(True).astype(bool)]
    prod = jit[jit.variant == "xgb_bagged base"].set_index(["seed", "fold"])[METRIC]
    wins = {}
    for v, g in jit.groupby("variant"):
        d = g.set_index(["seed", "fold"])[METRIC] - prod
        wins[v] = {str(f): f"{int((x > 0).sum())}/{x.notna().sum()}" for f, x in d.groupby(level="fold")}
    ranking = choose(summary)
    ranking["wins_vs_production"] = ranking.apply(lambda r: wins.get(f"{r.learner} {r.features}"), axis=1)
    ranking.to_csv(OUT / "model_bakeoff_ranking.csv", index=False)
    with pd.option_context("display.width", 220, "display.max_columns", 20, "display.float_format", "{:.3f}".format):
        print(ranking.to_string(index=False))
        cols = [c for c in summary.columns if c.endswith("_mean") and any(k in c for k in
                ("auc_within_w_served", "auc_missed_served", "auc_shortfall_served", "caught_5_served", "profit_lift_5_served"))]
        print(summary[["variant", "fold", "runs", "invalid_runs"] + cols +
                      [c for c in summary.columns if c.startswith("det_boot") and "served" in c]].to_string(index=False))


if __name__ == "__main__":
    main()
