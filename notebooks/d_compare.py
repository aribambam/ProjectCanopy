"""D of docs/preregistration-2026-10-30.md: do VV (D1) or CHIRPS rainfall (D2) help the CNN?

Rules committed in 4531d6c; amendment 9692518 (2026-10-31, before any D run):
every contender is trained with 3 training seeds and compared on seed means.

Inputs (deep_holdout.py --serving --runs 0 --train-seeds 0 1 2 --variants cnn_seq_feat):
  _serving90_d0  C-stage model (no extra channels)
  _serving90_d1  --extra vv
  _serving90_d2  --extra rain

Per test year, model: within-season AUC (bad-weighted, served rows) and
weak-harvest AUC (amplitude_shortfall vs none), each the mean over the 3
seeds; seed SD reported. Paired tile bootstrap (1,000 resamples of whole
tiles, rng seed 0): in each resample every seed's AUC, mean over seeds per
model, variant minus C-stage. 97.5% interval (Bonferroni over 2 variants).

Adopted only if all hold:
  - interval of (variant - C) lies above 0 in at least one year;
  - the point estimate of (variant - C) is >= 0 in the other year;
  - its weak-harvest AUC (seed mean) is not lower than C's in either year.
If both qualify, the one with the larger mean gain (over the two years).

Run:  PYTHONPATH=src .venv/bin/python notebooks/d_compare.py
Out:  data/evaluation/d_compare_seeds.csv, d_compare_paired.csv
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from canopy.evaluation import robustness as R

OUT = Path("data/evaluation")
RUNS = {"C": "_serving90_d0", "D1": "_serving90_d1", "D2": "_serving90_d2"}
SEEDS = (0, 1, 2)
BOOT = 1000
Q = (0.0125, 0.9875)                      # 97.5% two-sided


def auc(y, s, w, fl=None, flag=None):
    return R._within(R._window_aucs(y, s, w, fl, flag) if flag else R._window_aucs(y, s, w), weighted=True)


def load() -> pd.DataFrame:
    parts = []
    for m, sfx in RUNS.items():
        p = pd.read_csv(OUT / f"deep_holdout_predictions{sfx}.csv", dtype={"fold": str})
        p = p[(p["variant"] == "cnn_seq_feat") & (p["sigma_db"] == 0) & p["served"]]
        assert sorted(p["train_seed"].unique()) == list(SEEDS), (m, p["train_seed"].unique())
        parts.append(p.assign(model=m))
    p = pd.concat(parts, ignore_index=True)
    wide = p.pivot_table(index=["fold", "plot", "window_id"], columns=["model", "train_seed"], values="prob")
    assert not wide.isna().any().any(), "contenders were scored on different rows"
    meta = p.drop_duplicates(["fold", "plot", "window_id"]).set_index(["fold", "plot", "window_id"])[["y", "tile", "flag"]]
    wide.columns = [f"{m}_{s}" for m, s in wide.columns]
    return wide.join(meta).reset_index()


def reproduces_c2() -> float:
    """Max |prob difference| between C seed 0 and the _serving90_c2 un-jittered run (should be ~0)."""
    a = pd.read_csv(OUT / "deep_holdout_predictions_serving90_c2.csv", dtype={"fold": str})
    b = pd.read_csv(OUT / "deep_holdout_predictions_serving90_d0.csv", dtype={"fold": str})
    a = a[(a["variant"] == "cnn_seq_feat") & (a["sigma_db"] == 0)]
    b = b[(b["variant"] == "cnn_seq_feat") & (b["train_seed"] == 0)]
    m = a.merge(b, on=["fold", "plot", "window_id"], suffixes=("_a", "_b"))
    return float((m["prob_a"] - m["prob_b"]).abs().max()), len(m), len(a)


def main():
    diff, n, na = reproduces_c2()
    print(f"C seed 0 vs _serving90_c2: max |prob diff| {diff:.2e} on {n} of {na} rows", flush=True)
    wide = load()
    seed_rows, paired = [], []
    for fold, g in wide.groupby("fold"):
        y, w, fl = g["y"].to_numpy(), g["window_id"].to_numpy(), g["flag"].to_numpy()
        for m in RUNS:
            for s in SEEDS:
                sc = g[f"{m}_{s}"].to_numpy()
                seed_rows.append({"fold": fold, "model": m, "train_seed": s, "auc": auc(y, sc, w),
                                  "auc_weak_harvest": auc(y, sc, w, fl, "amplitude_shortfall"),
                                  "auc_missed": auc(y, sc, w, fl, "missed_season")})
        tiles = g["tile"].to_numpy()
        idx_by = {t: np.where(tiles == t)[0] for t in np.unique(tiles)}
        keys = list(idx_by)
        rng = np.random.default_rng(0)
        cols = {m: [g[f"{m}_{s}"].to_numpy() for s in SEEDS] for m in RUNS}
        d = {v: [] for v in ("D1", "D2")}
        for _ in range(BOOT):
            idx = np.concatenate([idx_by[k] for k in rng.choice(keys, len(keys), replace=True)])
            mean = {m: np.nanmean([auc(y[idx], c[idx], w[idx]) for c in cols[m]]) for m in RUNS}
            for v in d:
                d[v].append(mean[v] - mean["C"])
        for v, dd in d.items():
            dd = np.asarray(dd, dtype=float)
            paired.append({"fold": fold, "variant": v, "lo": np.nanquantile(dd, Q[0]), "hi": np.nanquantile(dd, Q[1]),
                           "share_above_0": float(np.nanmean(dd > 0)), "tiles": len(keys), "rows": len(g)})
    seeds = pd.DataFrame(seed_rows)
    seeds.to_csv(OUT / "d_compare_seeds.csv", index=False)
    summ = seeds.groupby(["fold", "model"]).agg(auc=("auc", "mean"), auc_sd=("auc", "std"),
                                                weak=("auc_weak_harvest", "mean"), weak_sd=("auc_weak_harvest", "std"),
                                                missed=("auc_missed", "mean")).reset_index()
    pr = pd.DataFrame(paired)
    c = summ[summ["model"] == "C"].set_index("fold")
    for col, src in (("diff", "auc"), ("weak_diff", "weak")):
        pr[col] = [summ.set_index(["fold", "model"]).at[(f, v), src] - c.at[f, src] for f, v in zip(pr["fold"], pr["variant"])]
    pr.to_csv(OUT / "d_compare_paired.csv", index=False)

    verdict = {}
    for v, g in pr.groupby("variant"):
        g = g.set_index("fold")
        clear = [f for f in g.index if g.at[f, "lo"] > 0]
        ok = (len(clear) >= 1 and all(g.at[f, "diff"] >= 0 for f in g.index if f not in clear)
              and bool((g["weak_diff"] >= 0).all()))
        verdict[v] = (ok, float(g["diff"].mean()))
    with pd.option_context("display.width", 200, "display.float_format", "{:.4f}".format):
        print("\nseed means (SD over 3 training seeds):")
        print(summ.to_string(index=False))
        print("\npaired tile bootstrap, variant minus C-stage, seed means, 97.5% interval:")
        print(pr.to_string(index=False))
    qual = {v: g for v, (ok, g) in verdict.items() if ok}
    for v, (ok, g) in verdict.items():
        print(f"{v}: {'qualifies' if ok else 'does not qualify'} (mean gain {g:+.4f})")
    print(f"\nD VERDICT: {'adopt ' + max(qual, key=qual.get) if qual else 'neither variant adopted; the C-stage model stays'}")


if __name__ == "__main__":
    main()
