"""E3 of docs/preregistration-2026-11-01.md (rules committed in 5f7d2f1): does averaging trainings stabilise the score?

Six trainings of the C-stage configuration: t = 0, 1, 2 (_serving90_d0) and
t = 3, 4, 5 (_serving90_e3). Per test year:
- decline-5% overlap: each window's riskiest 5% of served rows; the mean over the
  15 pairs of single trainings, against average(0, 1, 2) versus average(3, 4, 5);
- AUC of the 3-training averaged score (both averages) against the mean AUC of
  the single trainings.

Rule: serve the average of 3 trainings if, in both years, the overlap rises by at
least 0.10 and the averaged score's AUC is no more than 0.005 below the mean
single-training AUC. Otherwise serve a single training, as now.

Run:  PYTHONPATH=src .venv/bin/python notebooks/e3_averaging.py
Out:  data/evaluation/e3_averaging.csv
"""

import sys
from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from canopy.evaluation import robustness as R

OUT = Path("data/evaluation")
GROUP_A, GROUP_B = (0, 1, 2), (3, 4, 5)
DECLINE = 0.05
MIN_OVERLAP_GAIN = 0.10
MAX_AUC_LOSS = 0.005


def auc(g, col):
    return R._within(R._window_aucs(g["y"].to_numpy(), g[col].to_numpy(), g["window_id"].to_numpy()), weighted=True)


def top_share(g, col):
    """Row positions in each window's riskiest DECLINE share (ties broken by row order)."""
    keep = []
    for _, w in g.groupby("window_id"):
        k = int(round(DECLINE * len(w)))
        keep.extend(w[col].sort_values(ascending=False, kind="stable").index[:k])
    return set(keep)


def overlap(g, a, b):
    x, y = top_share(g, a), top_share(g, b)
    return len(x & y) / len(x)


def main():
    keys = ["fold", "plot", "window_id"]
    parts = []
    for sfx in ("_serving90_d0", "_serving90_e3"):
        p = pd.read_csv(OUT / f"deep_holdout_predictions{sfx}.csv", dtype={"fold": str})
        parts.append(p[(p["variant"] == "cnn_seq_feat") & (p["sigma_db"] == 0) & p["served"]])
    p = pd.concat(parts, ignore_index=True)
    assert sorted(p["train_seed"].unique()) == list(GROUP_A + GROUP_B)
    wide = p.pivot_table(index=keys, columns="train_seed", values="prob")
    assert not wide.isna().any().any(), "trainings were scored on different rows"
    wide.columns = [f"t{c}" for c in wide.columns]
    d = wide.join(p.drop_duplicates(keys).set_index(keys)[["y"]]).reset_index()
    single = [f"t{t}" for t in GROUP_A + GROUP_B]
    d["avg_a"] = d[[f"t{t}" for t in GROUP_A]].mean(axis=1)
    d["avg_b"] = d[[f"t{t}" for t in GROUP_B]].mean(axis=1)
    rows = []
    for fold, g in d.groupby("fold"):
        g = g.reset_index(drop=True)
        aucs = [auc(g, c) for c in single]
        ov_single = float(np.mean([overlap(g, a, b) for a, b in combinations(single, 2)]))
        ov_avg = overlap(g, "avg_a", "avg_b")
        rows.append({"fold": fold, "single_auc_mean": float(np.mean(aucs)), "single_auc_min": min(aucs),
                     "single_auc_max": max(aucs), "avg_a_auc": auc(g, "avg_a"), "avg_b_auc": auc(g, "avg_b"),
                     "overlap_single": ov_single, "overlap_avg": ov_avg, "overlap_gain": ov_avg - ov_single})
    t = pd.DataFrame(rows)
    t["avg_auc_minus_single"] = t[["avg_a_auc", "avg_b_auc"]].mean(axis=1) - t["single_auc_mean"]
    t.to_csv(OUT / "e3_averaging.csv", index=False)
    with pd.option_context("display.width", 200, "display.float_format", "{:.3f}".format):
        print(t.T.to_string())
    adopt = bool((t["overlap_gain"] >= MIN_OVERLAP_GAIN).all() and (t["avg_auc_minus_single"] >= -MAX_AUC_LOSS).all())
    print(f"\nE3 VERDICT: {'serve the average of 3 trainings' if adopt else 'keep a single training'}")


if __name__ == "__main__":
    main()
