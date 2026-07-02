"""Synthetic mobile-analytics feature generator — Task 8 sensitivity study.

This makes NO empirical claim that mobile behavioral signal exists for
these farmers. It generates features via a controlled latent-variable
construction so Task 8 can measure what ADDING such a signal, AT A GIVEN
ASSUMED STRENGTH rho, would do to the Task 7 satellite-only model. Every
consumer of this module's output must carry that caveat forward — this is
a conditional simulation statement, not an empirical one.

Construction: one shared Gaussian latent is built per feature so that,
after a monotonic Gaussian-copula transform to that feature's target
marginal, its Pearson correlation with the true label is calibrated (by
1-D bisection search on the latent's label-loading) to land near the
target rho. Each feature gets its own independent noise draw, so the 5
features are correlated with each other only through their shared
dependence on the label, not with one another directly — a deliberately
simple, auditable construction, not a claim about how real mobile features
actually correlate.
"""

import numpy as np
import pandas as pd
from scipy.stats import beta as beta_dist
from scipy.stats import lognorm, nbinom, norm

MOBILE_FEATURE_COLUMNS = [
    "ewallet_txn_per_month",
    "txn_regularity_score",
    "topup_frequency_per_month",
    "mobile_money_tenure_months",
    "night_usage_fraction",
]

# Sign convention: distress associates with LOWER transaction frequency,
# regularity, top-up frequency, and tenure (a thinner, less-established
# financial footprint) — except night_usage_fraction, where distress
# associates with HIGHER late-night usage (erratic/emergency-driven
# activity is a commonly cited alternative-data stress signal, opposite in
# direction from the other four "more is healthier" features). This
# mixed-sign design is deliberate, not an oversight — document it in any
# results discussion.
FEATURE_SIGN = {
    "ewallet_txn_per_month": -1,
    "txn_regularity_score": -1,
    "topup_frequency_per_month": -1,
    "mobile_money_tenure_months": -1,
    "night_usage_fraction": +1,
}


def _marginal_ewallet_txn_per_month(percentile):
    # TODO(user): cite e-wallet transaction frequency literature for
    # smallholder/rural populations (e.g. GSMA mobile money reports, BNM
    # e-wallet adoption statistics) to ground this lognormal's parameters.
    return lognorm.ppf(percentile, s=0.6, scale=np.exp(2.3))  # median ~10 txn/month


def _marginal_txn_regularity_score(percentile):
    # TODO(user): cite cashflow-regularity literature for gig/informal-
    # income populations to ground this beta's shape parameters.
    return beta_dist.ppf(percentile, 5, 2)  # skewed toward regular, mean ~0.71


def _marginal_topup_frequency_per_month(percentile):
    # TODO(user): cite mobile top-up/reload frequency distributions for
    # rural prepaid users to ground this negative binomial's parameters.
    return nbinom.ppf(percentile, 4, 0.45)  # mean ~ 4*(1-p)/p ~= 4.9/month


def _marginal_mobile_money_tenure_months(percentile):
    # TODO(user): cite mobile money adoption-curve/tenure literature for
    # the target region to ground this distribution (kept ~uniform here
    # pending that data).
    return 6 + percentile * 54  # ~uniform 6-60 months


def _marginal_night_usage_fraction(percentile):
    # TODO(user): cite nocturnal-transaction / financial-stress literature
    # to ground this beta's shape parameters.
    return beta_dist.ppf(percentile, 2, 8)  # skewed low, mean ~0.2


MARGINALS = {
    "ewallet_txn_per_month": _marginal_ewallet_txn_per_month,
    "txn_regularity_score": _marginal_txn_regularity_score,
    "topup_frequency_per_month": _marginal_topup_frequency_per_month,
    "mobile_money_tenure_months": _marginal_mobile_money_tenure_months,
    "night_usage_fraction": _marginal_night_usage_fraction,
}

CALIBRATION_TOL = 1e-3
CALIBRATION_MAX_ITER = 50


def _calibrate_and_generate(label: np.ndarray, target_rho: float, sign: int, marginal_fn, rng: np.random.Generator):
    """Bisection search on the latent's label-loading `a` so the realized
    feature's Pearson correlation with `label` lands near sign*target_rho.
    Returns (feature_values, achieved_correlation)."""
    label_std = (label - label.mean()) / (label.std() + 1e-12)
    noise = rng.standard_normal(len(label))

    def realize(a):
        g = sign * a * label_std + np.sqrt(max(1.0 - a**2, 0.0)) * noise
        percentile = np.clip(norm.cdf(g), 1e-6, 1 - 1e-6)
        feat = marginal_fn(percentile)
        return feat, float(np.corrcoef(feat, label)[0, 1])

    if target_rho <= 0:
        return realize(0.0)

    target = sign * target_rho
    lo, hi = 0.0, 1.0
    feat, corr = realize(hi)
    for _ in range(CALIBRATION_MAX_ITER):
        mid = (lo + hi) / 2
        feat, corr = realize(mid)
        if abs(corr - target) < CALIBRATION_TOL:
            break
        # correlation is monotonically increasing in `a` for sign=+1 and
        # decreasing for sign=-1 (i.e. monotonically increasing in a*sign)
        if (corr - target) * sign < 0:
            lo = mid
        else:
            hi = mid
    return feat, corr


def generate_mobile_features(label, target_rho: float, seed: int):
    """Returns (features_df, achieved_correlations_dict) for one (rho, seed)
    cell. `label` must be the TRUE label array in the same row order the
    caller will use — features are generated in that exact order."""
    label = np.asarray(label, dtype=float)
    rng = np.random.default_rng(seed)
    data, achieved = {}, {}
    for name in MOBILE_FEATURE_COLUMNS:
        feat, corr = _calibrate_and_generate(label, target_rho, FEATURE_SIGN[name], MARGINALS[name], rng)
        data[name] = feat
        achieved[name] = corr
    return pd.DataFrame(data), achieved
