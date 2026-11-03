"""Weights for the dashboard's Phone data tab: how far each phone answer moves the CNN score (2026-10-30).

A SIMULATION, like run_mobile_capacity.py. No farmer's phone data exists, so
these weights are what a fusion model WOULD learn if phone behaviour were
linked to bad seasons at an assumed strength. Three strengths, set by the
phone-only AUC band in other thin-file markets (0.60 / 0.68 / 0.76, see the
Mobile Calibration scaffold); each is mapped to the generator's r by
interpolating study D's phone-only AUC curve (capacity_lift_curve_joint.csv).

At each strength: fit the fusion logistic regression (CNN log-odds + the six
Findex features, standardised, C = 1, as in run_mobile_capacity.crossfit) on
the whole hold-out of each test year, 10 seeds, and average. The dashboard
needs one number per answer: the change in the CNN log-odds that answer is
worth, c_k / b, where b is the fused model's weight on the CNN log-odds.
It is stored in standard deviations of the CNN score (divided by the
hold-out's SD), so it carries over to the served scores, whose spread differs.

Generator: real Findex profiles (generate_joint), the one behind the Ch5
figure and the r mapping above. Its answers overlap as they do in Malaysia,
so an answer that mostly repeats another (no smartphone usually means no
data and no activities) gets little weight of its own. All six weights come
out risk-lowering. Printed for scale: how far real respondents' answers move
the score (weighted SD and 5th-95th percentile, in SDs of the CNN score).

Out:  data/mobile/fusion_weights.json
Run:  PYTHONPATH=src .venv/bin/python notebooks/mobile_weights.py
"""

import json
import sys
import warnings
from pathlib import Path

sys.path.insert(0, "src")

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score

from canopy.mobile.phone_features import FINDEX_FEATURES, FINDEX_MARGINALS, generate_joint, load_profiles

warnings.filterwarnings("ignore")

from canopy.reports.scoring import HOLDOUT_SUFFIX, MOBILE_DIR, SERVED_VARIANT
PRED = Path(f"data/evaluation/deep_holdout_predictions{HOLDOUT_SUFFIX}.csv")   # the served model's hold-out
CURVE = MOBILE_DIR / "capacity_lift_curve_joint.csv"
BAND_CMP = MOBILE_DIR / "capacity_band_comparison.csv"
OUT = MOBILE_DIR / "fusion_weights.json"
SEEDS = range(1, 11)
LEVELS = {"low": 0.60, "mid": 0.68, "high": 0.76}


def fit(y, logit, mob):
    X = np.hstack([logit[:, None], mob])
    mu, sd = X.mean(0), X.std(0) + 1e-9
    coef = LogisticRegression(C=1.0, max_iter=500).fit((X - mu) / sd, y).coef_[0] / sd
    return coef[1:] / coef[0]          # each answer's worth in CNN log-odds


def main():
    p = pd.read_csv(PRED)
    p = p[(p.variant == SERVED_VARIANT) & (p.sigma_db == 0) & (p.seed == 0) & p.served].copy()   # served rows, as the study
    p["logit"] = np.log(p.prob.clip(1e-6, 1 - 1e-6) / (1 - p.prob.clip(1e-6, 1 - 1e-6)))
    curve = pd.read_csv(CURVE)
    curve = curve[curve.sim_share == 0].groupby("r").phone_eq.mean()
    gains = pd.read_csv(BAND_CMP)
    gains = gains[(gains.generator == "real profiles (D)") & (gains.sim_share == 0)]
    profiles = load_profiles()
    typical = {f: round(sum(k * v for k, v in m.items()) / sum(m.values()), 4) for f, m in FINDEX_MARGINALS.items()}
    mean_profile = np.array([typical[f] for f in FINDEX_FEATURES])

    levels = {}
    for name, auc in LEVELS.items():
        r = float(np.interp(auc, curve.values, curve.index.values))
        ws = []
        for fold, d in p.groupby("fold"):
            y, lg, sd = d.y.to_numpy(), d.logit.to_numpy(), d.logit.std()
            for s in SEEDS:
                ws.append(fit(y, lg, generate_joint(y, r, s, profiles).to_numpy()) / sd)
        # The assumed direction is "more connected = lower risk" (weights <= 0).
        # A weight fitted against it is simulation noise around zero (smartphone
        # at the low level, 30 Oct: mean 0.000, SD 0.32 over 40 fits; its effect
        # is carried by the answers it correlates with), so it is set to 0.
        w = np.minimum(np.mean(ws, 0), 0.0)
        shift = (profiles[FINDEX_FEATURES].to_numpy() - mean_profile) @ w
        wt = profiles.wgt.to_numpy() / profiles.wgt.sum()
        spread = float(np.sqrt(np.sum(wt * (shift - np.sum(wt * shift)) ** 2)))
        lo, hi = np.interp([0.05, 0.95], np.cumsum(wt[np.argsort(shift)]), np.sort(shift))
        g = gains[np.isclose(gains.phone_only_auc, auc)].set_index("fold").gain
        levels[name] = {
            "phone_only_auc": auc, "r": round(r, 4),
            "gain": {str(f): round(float(v), 4) for f, v in g.items()},
            "weight_sd": {f: round(float(v), 4) for f, v in zip(FINDEX_FEATURES, w)},
        }
        levels[name]["shift_spread_sd"] = round(spread, 4)
        print(f"{name} (phone-only AUC {auc}, r = {r:.3f}); gain {levels[name]['gain']}; "
              f"real respondents' shift: SD {spread:.3f}, 5th-95th pct {lo:+.3f} to {hi:+.3f}")
        for f, a in zip(FINDEX_FEATURES, w):
            print(f"  {f:24s} {a:+.4f} SD of the CNN score per step")

    # The CNN alone, on the headline metric (as deep_holdout.py and the
    # dashboard's How it's built): served rows, AUC within each season,
    # weighted by its bad seasons. The gains above are measured within each
    # season x tile half (run_mobile_capacity.within), so they are added to
    # this as an approximation; on that per-half metric the baseline is higher.
    cnn_auc = {}
    for fold, d in p.groupby("fold"):
        a = [(roc_auc_score(c.y, c.prob), c.y.sum()) for _, c in d.groupby("window_id") if 0 < c.y.sum() < len(c)]
        cnn_auc[str(fold)] = round(float(np.average([x for x, _ in a], weights=[n for _, n in a])), 4)
    print("CNN alone, headline within-season AUC (served, bad-weighted):", cnn_auc)

    OUT.write_text(json.dumps({
        "note": "Simulated weights (notebooks/mobile_weights.py). Change in the CNN log-odds per step of each "
                "answer, in SDs of the CNN score; the shift is measured from the typical (Findex mean) answer.",
        "typical": typical, "cnn_auc": cnn_auc, "levels": levels}, indent=2))
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
