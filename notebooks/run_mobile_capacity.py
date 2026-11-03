"""Mobile layer on the CNN: feature capacity and lift curve (2026-10-29).

A SIMULATION. It makes no claim that phone data predicts missed seasons for
Malaysian farmers; nobody has measured that. It asks: if each phone
behaviour were linked to the outcome at the same assumed strength r, how
much could it add to the served CNN, given how that behaviour is really
distributed among rural low-income Malaysians (Findex 2024)? A feature that
adds nothing even under that assumption can be dropped with a clear reason.

Base score: the CNN's honest hold-out predictions (deep_holdout --serving,
cnn_seq_feat, un-jittered run): the ~4,700 fresh boxes, scored by a model
that never trained on them, restricted to served rows (blocks production
would score; since 30 Oct). Fusion: logistic regression on the CNN log-odds
plus the phone features (a champion score plus new variables, as in a
scorecard overlay), cross-fitted across the hold-out's tile halves
(fit on A, score B, and back). Metric: within-season AUC, both the
equal-window and the bad-weighted version; delta = fused minus CNN alone.

Studies:
  A  each feature alone with the CNN, r in R_SINGLE
  B  all Findex features together, r in R_GRID, with and without SIM sharing
     (17% of rows carry someone else's phone data); also phone-only AUC,
     to place the literature's 0.60-0.76 band on the r axis
  C  drop-one from the full set at R_DROP
  D  as B, but each row takes all six answers of one REAL Findex respondent
     (generate_joint), so the features overlap as they really do; B's
     independent features overstate the combined gain. Compared with B at
     equal phone-only AUC, the axis the literature band is stated on.
     Needs the local data/mobile/findex_profiles.csv (notebooks/findex_joint.py).

Run:  PYTHONPATH=src .venv/bin/python notebooks/run_mobile_capacity.py
"""

import sys
import warnings
from pathlib import Path

sys.path.insert(0, "src")

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score

from canopy.mobile.phone_features import (ALL_MARGINALS, FINDEX_FEATURES, NATIONAL_SCOPE,
                                          SIM_NOT_OWN_SHARE, generate, generate_joint, load_profiles)

warnings.filterwarnings("ignore")

from canopy.reports.scoring import HOLDOUT_SUFFIX, MOBILE_DIR, SERVED_VARIANT
PRED = Path(f"data/evaluation/deep_holdout_predictions{HOLDOUT_SUFFIX}.csv")   # the served model's hold-out
OUT = MOBILE_DIR
SEEDS = range(1, 11)
R_SINGLE = (0.0, 0.1, 0.2, 0.3)
R_GRID = (0.0, 0.05, 0.1, 0.15, 0.2, 0.25, 0.3, 0.4, 0.5)
R_DROP = 0.2
BAND = (0.60, 0.68, 0.76)   # phone-only AUCs in the literature band (low, mid, high)


def within(y, p, w, weighted):
    """Within-season AUC. Callers pass window x tile-half as `w`, so scores
    from the two cross-fitted halves (separate fits, slightly different
    scales) are never ranked against each other."""
    a, n = [], []
    for win in np.unique(w):
        m = w == win
        if 0 < y[m].sum() < m.sum():
            a.append(roc_auc_score(y[m], p[m]))
            n.append(y[m].sum())
    return float(np.average(a, weights=n) if weighted else np.mean(a))


def crossfit(X, y, half):
    """Fit on one tile half, score the other; returns out-of-half scores."""
    score = np.empty(len(y))
    for h in ("A", "B"):
        tr, te = half != h, half == h
        mu, sd = X[tr].mean(0), X[tr].std(0) + 1e-9
        lr = LogisticRegression(C=1.0, max_iter=500).fit((X[tr] - mu) / sd, y[tr])
        score[te] = lr.decision_function((X[te] - mu) / sd)
    return score


def run(fold_df, feats, r, seed, sim_share=0.0, phone_only=False, profiles=None):
    y = fold_df["y"].to_numpy()
    mob = (generate(y, r, seed, feats, sim_share) if profiles is None
           else generate_joint(y, r, seed, profiles, sim_share)).to_numpy()
    w, half = fold_df["cell"].to_numpy(), fold_df["half"].to_numpy()
    base = fold_df["logit"].to_numpy()[:, None]
    fused = crossfit(np.hstack([base, mob]), y, half)
    res = {"fused_eq": within(y, fused, w, False), "fused_w": within(y, fused, w, True)}
    if phone_only:
        po = crossfit(mob, y, half)
        res.update(phone_eq=within(y, po, w, False), phone_w=within(y, po, w, True))
    return res


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    p = pd.read_csv(PRED)
    # Served rows only: the blocks production scores (routing holds the rest
    # back for a person), the population of the headline 0.72 / 0.75. The
    # 29 Oct run kept all rows, which inflated the CNN baseline (audit 30 Oct).
    p = p[(p.variant == SERVED_VARIANT) & (p.sigma_db == 0) & (p.seed == 0) & p.served].copy()
    p["logit"] = np.log(p.prob.clip(1e-6, 1 - 1e-6) / (1 - p.prob.clip(1e-6, 1 - 1e-6)))
    folds = {f: d.reset_index(drop=True) for f, d in p.groupby("fold")}
    base = {}
    for f, d in folds.items():
        y = d.y.to_numpy()
        # AUC within season x tile half: the halves' fusion fits sit on
        # different scales, and pooling them cost ~0.02 at r = 0 in the first
        # run. Per half, the CNN baseline is the CNN's own ranking.
        d["cell"] = d.window_id + "|" + d.half
        cells = d.cell.to_numpy()
        base[f] = {"eq": within(y, d.prob.to_numpy(), cells, False), "w": within(y, d.prob.to_numpy(), cells, True)}
        pooled = within(y, d.prob.to_numpy(), d.window_id.to_numpy(), False)
        print(f"fold {f}: {len(d)} rows, {int(d.y.sum())} bad, {d['plot'].nunique()} boxes; CNN within-season AUC "
              f"{base[f]['eq']:.3f} per half (bad-weighted {base[f]['w']:.3f}; pooled over halves {pooled:.3f})")

    def tidy(rows):
        df = pd.DataFrame(rows)
        df["d_eq"] = df.fused_eq - df.fold.map(lambda f: base[f]["eq"])
        df["d_w"] = df.fused_w - df.fold.map(lambda f: base[f]["w"])
        return df

    # A: each feature alone
    rows = []
    for feat in ALL_MARGINALS:
        for r in R_SINGLE:
            for s in SEEDS:
                for f, d in folds.items():
                    rows.append({"study": "A", "feature": feat, "r": r, "seed": s, "fold": f,
                                 "national_scope": feat in NATIONAL_SCOPE, **run(d, [feat], r, s)})
    a = tidy(rows)
    a.to_csv(OUT / "capacity_single.csv", index=False)
    print("\nA. Each feature alone + CNN: mean gain in within-season AUC (equal-window), 10 seeds, both folds")
    print(a.groupby(["feature", "r"]).d_eq.mean().unstack().round(4).to_string())

    # B: all Findex features together, lift curve, with/without SIM sharing
    rows = []
    for share in (0.0, SIM_NOT_OWN_SHARE):
        for r in R_GRID:
            for s in SEEDS:
                for f, d in folds.items():
                    rows.append({"study": "B", "sim_share": share, "r": r, "seed": s, "fold": f,
                                 **run(d, FINDEX_FEATURES, r, s, share, phone_only=True)})
    b = tidy(rows)
    b.to_csv(OUT / "capacity_lift_curve.csv", index=False)
    print("\nB. All six Findex features + CNN (mean over seeds; [min, max])")
    g = b.groupby(["sim_share", "fold", "r"])
    summ = pd.DataFrame({"gain_eq": g.d_eq.mean(), "gain_min": g.d_eq.min(), "gain_max": g.d_eq.max(),
                         "gain_w": g.d_w.mean(), "phone_only_auc": g.phone_eq.mean()}).round(4)
    print(summ.to_string())

    # C: drop one at R_DROP
    rows = []
    for drop in [None] + FINDEX_FEATURES:
        feats = [x for x in FINDEX_FEATURES if x != drop]
        for s in SEEDS:
            for f, d in folds.items():
                rows.append({"study": "C", "dropped": drop or "(none)", "seed": s, "fold": f,
                             **run(d, feats, R_DROP, s)})
    c = tidy(rows)
    c.to_csv(OUT / "capacity_drop_one.csv", index=False)
    print(f"\nC. Drop one feature at r = {R_DROP}: mean gain (equal-window) by fold")
    print(c.groupby(["dropped", "fold"]).d_eq.mean().unstack().round(4).to_string())

    # D: real Findex profiles (joint), compared with B at equal phone-only AUC
    profiles = load_profiles()
    rows = []
    for share in (0.0, SIM_NOT_OWN_SHARE):
        for r in R_GRID:
            for s in SEEDS:
                for f, d in folds.items():
                    rows.append({"study": "D", "sim_share": share, "r": r, "seed": s, "fold": f,
                                 **run(d, FINDEX_FEATURES, r, s, share, phone_only=True, profiles=profiles)})
    dj = tidy(rows)
    dj.to_csv(OUT / "capacity_lift_curve_joint.csv", index=False)
    g = dj.groupby(["sim_share", "fold", "r"])
    print("\nD. Six features from real Findex profiles + CNN (mean over seeds; [min, max])")
    print(pd.DataFrame({"gain_eq": g.d_eq.mean(), "gain_min": g.d_eq.min(), "gain_max": g.d_eq.max(),
                        "gain_w": g.d_w.mean(), "phone_only_auc": g.phone_eq.mean()}).round(4).to_string())

    print("\nB vs D at equal phone-only AUC (gain in within-season AUC, interpolated on the r grid)")
    out = []
    for name, df in (("independent (B)", b), ("real profiles (D)", dj)):
        m = df.groupby(["sim_share", "fold", "r"])[["phone_eq", "d_eq"]].mean().reset_index()
        for (share, f), x in m.groupby(["sim_share", "fold"]):
            x = x.sort_values("phone_eq")
            for t in BAND:
                ok = x.phone_eq.max() >= t
                out.append({"generator": name, "sim_share": share, "fold": f, "phone_only_auc": t,
                            "gain": float(np.interp(t, x.phone_eq, x.d_eq)) if ok else np.nan})
    cmp = pd.DataFrame(out)
    cmp.to_csv(OUT / "capacity_band_comparison.csv", index=False)
    print(cmp.pivot_table(index=["sim_share", "fold", "phone_only_auc"], columns="generator",
                          values="gain").round(4).to_string())


if __name__ == "__main__":
    main()
