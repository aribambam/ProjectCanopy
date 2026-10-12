"""Deep-learning test (2026-10-11): can a neural network reading the raw radar
curve match logistic regression?

Everything below was fixed before any result was seen. The adoption margin
and the data scale were chosen by the student before the test was built.

Data:
  test   unchanged: the 584 production boxes, folds 2024 and 2025, served
         fields, standard production labels.
  train  the 584 boxes' training seasons PLUS 4,756 training-only boxes
         (config/plots_mada_dense.csv: same recipe, denser grid, never
         touching a production box). Their labels come from the same rule and
         the SAME regional windows (detected on the 584 pool, as production).
         Their calendar-synchrony feature is computed against their own pool.

Contenders:
  lr_hist_584    logistic regression + prior_missed on the 584 only -- the
                 2026-10-11 bake-off winner (reference)
  lr_hist_all    the same, trained on 584 + dense
  cnn_seq        1D CNN on the raw 2-year radar curve (both orbits) +
                 prior_missed; pre-trained without labels, then fine-tuned;
                 ensemble of 5 (canopy.models.sequence)
  cnn_seq_feat   the same CNN, also given the 9 production measurements
Pre-training uses every series (584 + dense), with crops ending no later than
the start of the fold's first test window. No labels are used.

Harness: as model_bakeoff.py (1 un-jittered run with a 1,000-resample field
bootstrap, plus 20 runs with 0.15 dB jitter; the dense series get their own
jitter stream). Metric: auc_within_w_served, mean over valid jittered runs.
score = mean of the 2024 and 2025 fold means.

Adoption rule (chosen by the student):
  best_linear = max score of lr_hist_584, lr_hist_all
  best_deep   = max score of cnn_seq, cnn_seq_feat
  ADOPT the best deep model if best_deep >= best_linear - 0.02; otherwise keep
  the linear model. Disclose the 0.02 margin as a deliberate preference for a
  learned representation, chosen before the test.

Disclosure: the 2024 / 2025 test seasons have been examined many times.

Self-check: lr_hist_584's un-jittered run must reproduce the bake-off's
"logreg_fixed +history" un-jittered run (data/evaluation/model_bakeoff_runs.csv).

Run:  .venv/bin/python notebooks/deep_bakeoff.py [--runs 20] [--workers 6]
"""

import argparse
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from canopy.evaluation import dense
from canopy.evaluation import robustness as R
from canopy.models import sequence as S
from canopy.models.dataset import AGRONOMIC_FEATURES

OUT = Path("data/evaluation")
METRIC = "auc_within_w_served"
MARGIN = 0.02
LR_FEATS = list(AGRONOMIC_FEATURES) + ["prior_missed"]
SEQ_FEATS = ["row_id", "prior_missed"]
SEQ_FEAT_FEATS = ["row_id", "prior_missed"] + list(AGRONOMIC_FEATURES)
CONTENDERS = ["lr_hist_584", "lr_hist_all", "cnn_seq", "cnn_seq_feat"]

CACHE, ROW_WINDOW, ENCODERS = {}, {}, {}
_dense = dense.load_dense      # moved to canopy.evaluation.dense (2026-10-11), unchanged


def _fold_of(X):
    wins = {ROW_WINDOW[int(i)] for i in X[:, 0]}
    top = max(wins)
    for f in R.FOLDS:
        if f.train_through >= top:
            return f.name
    return R.FOLDS[-1].name


def _seq_fitter(X, y, groups):
    return S.fit_sequence_model(X, y, groups, CACHE, encoder_state=ENCODERS[_fold_of(np.asarray(X))])


R.SELECTORS.update({"cnn_seq": _seq_fitter, "cnn_seq_feat": _seq_fitter})


dense_table = dense.dense_table


def one_run(sigma: float, seed: int, lead_days: int = 0, keep_predictions: bool = False) -> list:
    """lead_days > 0 ends every CNN sequence (and pre-training crop) that many
    days before the window start -- the early-preparation check."""
    lead = pd.Timedelta(days=lead_days)
    t = R.variant_tables(R.Variant("deep", "data/timeseries"), sigma, seed)
    dtab, dts = dense_table(t, sigma, seed)
    test_src = t.standard.copy()
    train_584 = t.train_tab.copy()
    combined = pd.concat([train_584, dtab], ignore_index=True)

    # one id per (plot, window) row; sequences end at the row's window start
    CACHE.clear(); ROW_WINDOW.clear(); ENCODERS.clear()
    series = {**t.feat_ts, **dts}
    keys = pd.concat([combined[["plot", "window_id", "window_start"]], test_src[["plot", "window_id", "window_start"]]])
    keys = keys.drop_duplicates(["plot", "window_id"]).reset_index(drop=True)
    keys["row_id"] = np.arange(len(keys))
    for r in keys.itertuples(index=False):
        CACHE[r.row_id] = S.sequence(series[r.plot], pd.Timestamp(r.window_start) - lead)
        ROW_WINDOW[r.row_id] = r.window_id
    idmap = keys.set_index(["plot", "window_id"])["row_id"]
    for tab in (combined, test_src, train_584):
        tab["row_id"] = idmap.loc[list(zip(tab["plot"], tab["window_id"]))].to_numpy()

    for f in R.FOLDS:
        first_test = pd.to_datetime(test_src.loc[test_src["window_id"].isin(f.test), "window_start"]).min()
        ENCODERS[f.name] = S.pretrain_encoder(list(series.values()), first_test - lead, seed=S.SEED + seed)

    boot = R.BOOTSTRAP_RESAMPLES if sigma == 0 else 0
    runs = {
        "lr_hist_584": (train_584, LR_FEATS, "logreg_fixed"),
        "lr_hist_all": (combined, LR_FEATS, "logreg_fixed"),
        "cnn_seq": (combined, SEQ_FEATS, "cnn_seq"),
        "cnn_seq_feat": (combined, SEQ_FEAT_FEATS, "cnn_seq_feat"),
    }
    rows = []
    for name, (train, feats, model) in runs.items():
        for r in R.evaluate_folds(train, feats, test_training=test_src, model=model, bootstrap=boot,
                                  keep_predictions=keep_predictions):
            r.update(variant=name, sigma_db=sigma, seed=seed, train_rows_dense=len(dtab),
                     train_bad_dense=int(dtab["label"].sum()))
            rows.append(r)
    return rows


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
    df["fold"] = df["fold"].astype(str)

    ref = pd.read_csv(OUT / "model_bakeoff_runs.csv")
    ref = ref[(ref["sigma_db"] == 0) & (ref["variant"] == "logreg_fixed +history")]
    ref = ref.set_index(ref["fold"].astype(str))
    mine = df[(df.sigma_db == 0) & (df.variant == "lr_hist_584")].set_index("fold")
    gaps = {f: abs(float(mine.at[f, METRIC]) - float(ref.at[f, METRIC])) for f in mine.index}
    print("self-check vs bake-off:", {f: round(g, 6) for f, g in gaps.items()})
    if max(gaps.values()) > 1e-6:
        raise SystemExit("does not reproduce the bake-off's logistic + history run; results not trusted")

    OUT.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUT / "deep_bakeoff_runs.csv", index=False)
    summary = R.summarise(df)
    summary.to_csv(OUT / "deep_bakeoff_summary.csv", index=False)
    piv = summary.pivot_table(index="variant", columns="fold", values=f"{METRIC}_mean")
    piv["score"] = piv.mean(axis=1)
    best_linear = piv.loc[["lr_hist_584", "lr_hist_all"], "score"].max()
    deep = piv.loc[["cnn_seq", "cnn_seq_feat"], "score"]
    verdict = "ADOPT " + deep.idxmax() if deep.max() >= best_linear - MARGIN else "KEEP linear model"
    jit = df[(df.sigma_db > 0) & df["valid"].fillna(True).astype(bool)]
    base = jit[jit.variant == "lr_hist_584"].set_index(["seed", "fold"])[METRIC]
    piv["wins_vs_lr_hist_584"] = [
        {f: f"{int((x > 0).sum())}/{x.notna().sum()}" for f, x in
         (jit[jit.variant == v].set_index(["seed", "fold"])[METRIC] - base).groupby(level="fold")}
        for v in piv.index]
    piv.to_csv(OUT / "deep_bakeoff_ranking.csv")
    with pd.option_context("display.width", 220, "display.max_columns", 30, "display.float_format", "{:.3f}".format):
        print(piv.sort_values("score", ascending=False))
        print(f"best linear {best_linear:.3f}, best deep {deep.max():.3f} ({deep.idxmax()}), margin {MARGIN}: {verdict}")
        cols = [c for c in summary.columns if c.endswith("_mean") and any(k in c for k in (
            "auc_within_w_served", "auc_missed_served", "auc_shortfall_served", "caught_5_served", "profit_lift_5_served"))]
        print(summary[["variant", "fold", "runs", "invalid_runs"] + cols +
                      [c for c in summary.columns if c.startswith("det_boot_auc_within_w") and "served" in c]].to_string(index=False))


if __name__ == "__main__":
    main()
