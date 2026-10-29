"""Real Findex answer profiles for the joint phone-feature generator.

Reads the Findex microdata from a LOCAL path (World Bank terms forbid
redistributing it, so it is never in the repo), keeps rural respondents in
income quintiles 1-2, codes the six features exactly as
canopy.mobile.phone_features documents them, and writes each respondent's
six answers, survey weight and connectedness index to
data/mobile/findex_profiles.csv (data/ is gitignored; the file stays local).

Connectedness index: the mean, over the six features, of the respondent's
weighted mid-rank percentile on that feature (0 = least connected).

Also prints the pairwise polychoric correlations. They are why the Gaussian
copula route was dropped (2026-10-29): the answers are nested (no smartphone
means no activities and no data purchases; a mobile money account counts as
a digital payment), several pairs hit the 0.99 bound, and the matrix is not
positive definite (min eigenvalue -0.28). Resampling whole real profiles
keeps the overlap exactly instead.

Run:  FINDEX_DTA=/path/to/Findex_Microdata_2025_updateMalaysia.dta \
      PYTHONPATH=src .venv/bin/python notebooks/findex_joint.py
"""

import itertools
import os
import sys
from pathlib import Path

sys.path.insert(0, "src")

import numpy as np
import pandas as pd
from scipy.optimize import minimize_scalar
from scipy.stats import multivariate_normal, norm

from canopy.mobile.phone_features import FINDEX_FEATURES, FINDEX_MARGINALS


def coded(df: pd.DataFrame) -> pd.DataFrame:
    g = df[(df.urbanicity == 1) & (df.inc_q <= 2)].copy()
    out = pd.DataFrame(index=g.index)
    out["smartphone"] = (g.con9 == 1).astype(float)
    uf = pd.Series(np.nan, index=g.index)
    uf[(g.con1 != 1) | (g.con12 == 7)] = 0
    for code, v in {4: 1, 3: 2, 2: 3, 1: 4}.items():
        uf[g.con12 == code] = v
    out["phone_use_frequency"] = uf
    out["phone_activity_breadth"] = (g[[f"con30{x}" for x in "abcdefgh"]] == 1).sum(axis=1).astype(float)
    tp = pd.Series(0.0, index=g.index)
    for code, v in {4: 1, 3: 2, 2: 3, 1: 4}.items():
        tp[g.con28 == code] = v
    tp[g.con28.isin([8, 9])] = np.nan
    out["data_topup_frequency"] = tp
    out["mobile_money_account"] = g.account_mob.astype(float)
    out["digital_payment"] = g.anydigpayment.astype(float)
    out["wgt"] = g.wgt
    return out


def thresholds(marginal: dict) -> np.ndarray:
    shares = np.array(list(marginal.values()))
    c = np.cumsum(shares / shares.sum())[:-1]
    return np.concatenate([[-8.0], norm.ppf(np.clip(c, 1e-9, 1 - 1e-9)), [8.0]])


def polychoric(table: np.ndarray, ta: np.ndarray, tb: np.ndarray) -> float:
    def nll(rho):
        mvn = multivariate_normal(mean=[0, 0], cov=[[1, rho], [rho, 1]])
        F = np.array([[mvn.cdf([x, y]) for y in tb] for x in ta])
        cell = F[1:, 1:] - F[:-1, 1:] - F[1:, :-1] + F[:-1, :-1]
        return -np.sum(table * np.log(np.clip(cell, 1e-12, None)))
    return float(minimize_scalar(nll, bounds=(-0.99, 0.99), method="bounded").x)


def main():
    df = pd.read_stata(os.environ["FINDEX_DTA"], convert_categoricals=False)
    d = coded(df)
    k = len(FINDEX_FEATURES)
    R = np.eye(k)
    for i, j in itertools.combinations(range(k), 2):
        a, b = FINDEX_FEATURES[i], FINDEX_FEATURES[j]
        m = d[a].notna() & d[b].notna()
        cats_a, cats_b = list(FINDEX_MARGINALS[a]), list(FINDEX_MARGINALS[b])
        table = (d[m].groupby([a, b]).wgt.sum().unstack(fill_value=0)
                 .reindex(index=cats_a, columns=cats_b, fill_value=0).to_numpy())
        table = table / table.sum() * m.sum()          # weighted shares on the real n
        R[i, j] = R[j, i] = polychoric(table, thresholds(FINDEX_MARGINALS[a]), thresholds(FINDEX_MARGINALS[b]))
        print(f"{a:24s} {b:24s} n={int(m.sum()):3d} rho={R[i, j]:+.3f}")
    print("min eigenvalue:", round(float(np.linalg.eigvalsh(R).min()), 4))

    prof = d.dropna(subset=FINDEX_FEATURES).copy()
    pct = []
    for f in FINDEX_FEATURES:
        share = prof.groupby(f).wgt.sum() / prof.wgt.sum()
        below = share.cumsum() - share
        pct.append(prof[f].map(below + share / 2))
    prof["connectedness"] = np.mean(pct, axis=0)
    out = Path("data/mobile/findex_profiles.csv")
    out.parent.mkdir(parents=True, exist_ok=True)
    prof[FINDEX_FEATURES + ["wgt", "connectedness"]].to_csv(out, index=False)
    print(f"wrote {out} ({len(prof)} respondents; LOCAL ONLY, never commit)")


if __name__ == "__main__":
    main()
