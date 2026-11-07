"""Simulated phone answers for every applicant on the dashboard (2026-11-05).

SUPERSEDED on 2026-11-07 by notebooks/mobile_farmers.py, which builds the applicants with the prepaid
history and calibrates on all 14 inputs. Kept for its helpers (fit_loadings, rank_corr) and the record.

A SIMULATION. No farmer's phone data exists. Each block stands in for one
applicant; canopy.mobile.applicants documents the five parts of the draw.
This script fits the two numbers that draw needs, checks the result, and
writes data/mobile/applicants.json for the dashboard.

  LOADINGS  how strongly each answer follows connectedness, fitted so the
            simulated answers correlate as Findex respondents' do (weighted
            rank correlations; only these aggregate numbers are written).
  r         how strongly connectedness follows the block's real season
            record, chosen so that phone answers alone sort past bad seasons
            (within-season AUC, weighted by bad rows, as in A2) at the
            assumed level's phone-only AUC (mid = 0.68, from other
            countries' studies), averaged over 20 draws.
  draw      with 584 applicants one draw's AUC wanders around the target
            (about ±0.04), so of draws 0-99 the one closest to the target is
            kept. The rule picks the draw that matches the assumed level, not
            the one that flatters phone data.

Reads data/labels/season_labels.csv (2021-2025 seasons; no 2026 season is
labelled there), MOBILE_DIR/fusion_weights.json (the served model's), and the local-only
data/mobile/findex_profiles.csv for the correlations.

Run:  PYTHONPATH=src .venv/bin/python notebooks/mobile_applicants.py
Out:  MOBILE_DIR/applicants.json (data/mobile/applicants.json for the CNN)
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, "src")

import numpy as np
import pandas as pd
from scipy.optimize import brentq, minimize

from canopy.evaluation import robustness as R
from canopy.mobile.applicants import draw, record_anchor
from canopy.mobile.phone_features import FINDEX_FEATURES as F, FINDEX_MARGINALS, SIM_NOT_OWN_SHARE, load_profiles
from canopy.reports.api import EXCLUDED_WINDOWS, LABELS_PATH, _portfolio_frame

from canopy.reports.served import MOBILE_DIR   # data/mobile, or data/mobile/dip when the dip rule is served
WEIGHTS = MOBILE_DIR / "fusion_weights.json"
OUT = MOBILE_DIR / "applicants.json"
LEVEL = "mid"
CAL_SEEDS = range(1, 21)
PICK_FROM = range(100)
IU = np.triu_indices(len(F), 1)


def wrank(x, w):
    s = pd.Series(w).groupby(np.asarray(x)).sum() / w.sum()
    return pd.Series(np.asarray(x)).map(s.cumsum() - s / 2).to_numpy()


def wcorr(a, b, w):
    a, b = a - np.average(a, weights=w), b - np.average(b, weights=w)
    return np.average(a * b, weights=w) / np.sqrt(np.average(a * a, weights=w) * np.average(b * b, weights=w))


def rank_corr(df, w):
    rk = {f: wrank(df[f], w) for f in F}
    return np.array([[wcorr(rk[a], rk[b], w) for b in F] for a in F])


def fit_loadings(target):
    z = np.zeros(20000)
    def loss(x):
        lam = dict(zip(F, np.clip(x, 0.01, 0.99)))
        sim = draw(z, 0.0, lam, seed=7, sim_share=0.0)
        return float(((rank_corr(sim, np.ones(len(sim)))[IU] - target[IU]) ** 2).mean())
    res = minimize(loss, x0=np.full(len(F), 0.6), method="Nelder-Mead", options={"xatol": 1e-3, "fatol": 1e-6, "maxiter": 600})
    return dict(zip(F, np.clip(res.x, 0.01, 0.99).round(3))), float(np.sqrt(res.fun))


def phone_auc(ans, names, labels, W, typical, score_sd):
    shift = sum(score_sd * W[f] * (ans[f].to_numpy() - typical[f]) for f in F)
    s = pd.Series(shift, index=list(names))
    lab = labels[~labels["window_id"].isin(EXCLUDED_WINDOWS) & labels["plot"].isin(s.index)]
    return R._within(R._window_aucs(lab["label"].to_numpy(), s.loc[lab["plot"]].to_numpy(), lab["window_id"].to_numpy()), weighted=True)


def main():
    prof = load_profiles()
    findex_r = rank_corr(prof, prof["wgt"].to_numpy())
    loadings, rmse = fit_loadings(findex_r)
    print("loadings", loadings, f"rank-correlation fit RMSE {rmse:.3f}")

    df = _portfolio_frame()
    names = df["plot"].tolist()
    labels = pd.read_csv(LABELS_PATH)
    z = record_anchor(labels, names, EXCLUDED_WINDOWS)
    wj = json.loads(WEIGHTS.read_text())
    lv = wj["levels"][LEVEL]
    W, typical = lv["weight_sd"], wj["typical"]
    p = df.loc[df["route"] == "auto", "p_distress"].astype(float)
    score_sd = float(np.log(p / (1 - p)).std())

    mean_auc = lambda r: np.mean([phone_auc(draw(z, r, loadings, s), names, labels, W, typical, score_sd) for s in CAL_SEEDS])
    target = lv["phone_only_auc"]
    lo, hi = mean_auc(0.0), mean_auc(0.99)
    print(f"phone-only AUC at r=0: {lo:.3f}, r=0.99: {hi:.3f}; target {target}")
    r = brentq(lambda x: mean_auc(x) - target, 0.0, 0.99, xtol=1e-3)
    tries = {s: phone_auc(draw(z, r, loadings, s), names, labels, W, typical, score_sd) for s in PICK_FROM}
    seed = min(tries, key=lambda s: abs(tries[s] - target))
    spread = np.quantile(list(tries.values()), [0.05, 0.95])
    print(f"draws 0-99: phone-only AUC 5-95% {spread[0]:.3f}-{spread[1]:.3f}; kept draw {seed}")
    ans = draw(z, r, loadings, seed)
    got = tries[seed]
    sim_r = rank_corr(ans, np.ones(len(ans)))
    shares = {f: {str(k): round(float((ans[f] == k).mean()), 4) for k in FINDEX_MARGINALS[f]} for f in F}
    gap = max(abs(shares[f][str(k)] - v) for f in F for k, v in FINDEX_MARGINALS[f].items())
    nested = bool((ans.loc[ans.smartphone == 0, ["phone_activity_breadth", "data_topup_frequency", "mobile_money_account"]] == 0).all().all()
                  and (ans.loc[ans.phone_use_frequency == 0, "smartphone"] == 0).all())
    users = ans["phone_use_frequency"] > 0
    print(f"r = {r:.3f}; this draw's phone-only AUC {got:.3f}; largest share gap {gap:.3f}; nesting holds: {nested}; "
          f"SIM in someone else's name: {int(ans.sim_other.sum())} of {int(users.sum())} phone users; "
          f"largest rank-correlation gap vs Findex {np.abs(sim_r - findex_r)[IU].max():.3f}")
    corr_rec = float(np.corrcoef(ans["connectedness"], z)[0, 1])

    OUT.write_text(json.dumps({
        "note": "SIMULATED answers, one applicant per block (notebooks/mobile_applicants.py). No farmer's phone data exists.",
        "level": LEVEL, "phone_only_auc_target": target, "phone_only_auc_this_draw": round(got, 4),
        "r_record": round(r, 4), "connectedness_vs_record": round(corr_rec, 4), "seed": seed, "auc_5_95_over_draws": [round(float(x), 4) for x in spread],
        "loadings": loadings, "loadings_fit_rmse": round(rmse, 4),
        "findex_rank_corr": [[round(x, 3) for x in row] for row in findex_r],
        "simulated_rank_corr": [[round(x, 3) for x in row] for row in sim_r],
        "features": F, "sim_not_own_share": SIM_NOT_OWN_SHARE, "shares_this_draw": shares, "largest_share_gap": round(gap, 4),
        "applicants": {n: {**{f: int(ans.at[i, f]) for f in F}, "sim_other": bool(ans.at[i, "sim_other"]),
                           "record_z": round(float(z[i]), 3)} for i, n in enumerate(names)},
    }, indent=1))
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
