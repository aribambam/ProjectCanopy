"""Phone-usage feature generator calibrated on public Malaysian statistics.

Replaces the five placeholder marginals in generator.py (2026-10-29). The
survey never returned, so each feature's distribution comes from the World
Bank Global Findex 2024 Malaysia microdata (catalog 7940, DOI
10.48529/ssqq-sj98), restricted to RURAL respondents in the bottom two
within-economy income quintiles (n = 199), weighted by `wgt`, shares taken
over ALL adults in that group (people without a phone or internet sit in the
lowest category). Only these aggregate shares live in the repo; the World
Bank terms forbid redistributing the microdata.

Two features use national figures and are flagged NATIONAL_SCOPE: they are
an assumption that the national split also holds for rural low-income
adults, which no source confirms.

Cut on purpose: months with the current number (no Malaysian source), night
usage share and call/SMS volume (no per-person source).

Like generator.py, this makes NO empirical claim. Each feature is drawn from
a latent that correlates with the label at an assumed strength r, then cut
into the feature's real categories. r is the same "underlying" link for
every feature; how much of it survives depends on the feature's real
distribution. A feature where 82% give one answer cannot carry as much as a
well-spread one. That is what the capacity study measures.
"""

import numpy as np
import pandas as pd
from scipy.stats import norm

# category value -> share, categories in increasing order of the behaviour.
# Findex 2024 Malaysia, rural x income quintiles 1-2, weighted, all adults.
FINDEX_MARGINALS = {
    # con9 == smartphone; no phone counts as 0
    "smartphone": {0: 0.1791, 1: 0.8209},
    # con12: 0 no phone/never, 1 < monthly, 2 monthly, 3 weekly, 4 daily (n=196 after don't know/refused)
    "phone_use_frequency": {0: 0.075, 1: 0.0036, 2: 0.0355, 3: 0.061, 4: 0.825},
    # count of con30a-h activities on the phone; not asked (no phone/internet) = 0
    "phone_activity_breadth": {0: 0.2137, 1: 0.0687, 2: 0.0751, 3: 0.0998, 4: 0.1493,
                               5: 0.1925, 6: 0.1262, 7: 0.0637, 8: 0.0109},
    # con28: 0 buys no data/no internet, 1 < monthly, 2 monthly, 3 weekly, 4 daily
    "data_topup_frequency": {0: 0.2822, 1: 0.015, 2: 0.5941, 3: 0.0964, 4: 0.0124},
    # account_mob (Findex "personally used a mobile money service"; Malaysian wording unpublished)
    "mobile_money_account": {0: 0.7728, 1: 0.2272},
    # anydigpayment
    "digital_payment": {0: 0.4158, 1: 0.5842},
}

NATIONAL_SCOPE = {
    # MCMC Facts & Figures 1Q2026 p.09 subscriptions: 32,251.9k prepaid / 16,870.4k postpaid
    # (65.7% is our arithmetic). National subscriptions, not people, not rural.
    "prepaid_line": {0: 0.3434, 1: 0.6566},
    # MCMC HPUS 2018 Fig. 28: active SIMs per user 1 / 2 / 3+ = 72.5 / 23.5 / 4.0%. National, 2018.
    "active_sims": {1: 0.725, 2: 0.235, 3: 0.04},
}

ALL_MARGINALS = {**FINDEX_MARGINALS, **NATIONAL_SCOPE}
FINDEX_FEATURES = list(FINDEX_MARGINALS)

# Findex con11, rural bottom-40% phone owners: SIM NOT registered in own name.
SIM_NOT_OWN_SHARE = 0.170


def _cut(percentile: np.ndarray, marginal: dict) -> np.ndarray:
    values = np.array(list(marginal), dtype=float)
    edges = np.cumsum(list(marginal.values()))
    edges = edges / edges[-1]
    return values[np.searchsorted(edges, percentile, side="right").clip(max=len(values) - 1)]


def generate(label, r: float, seed: int, features=None, sim_share: float = 0.0) -> pd.DataFrame:
    """One row per label. Higher behaviour = lower risk (the sign does not
    matter for AUC, the fusion model learns it). With sim_share > 0, that share
    of rows gets features drawn with no link to the label: the SIM belongs to
    someone else, so its data describes another person."""
    label = np.asarray(label, dtype=float)
    z = (label - label.mean()) / (label.std() + 1e-12)
    rng = np.random.default_rng(seed)
    other = rng.random(len(label)) < sim_share
    out = {}
    for name in features or FINDEX_FEATURES:
        noise = rng.standard_normal(len(label))
        g = -r * z + np.sqrt(max(1.0 - r * r, 0.0)) * noise
        g[other] = rng.standard_normal(int(other.sum()))
        out[name] = _cut(np.clip(norm.cdf(g), 1e-9, 1 - 1e-9), ALL_MARGINALS[name])
    return pd.DataFrame(out)


PROFILES_PATH = "data/mobile/findex_profiles.csv"   # local only, built by notebooks/findex_joint.py


def load_profiles(path: str = PROFILES_PATH) -> pd.DataFrame:
    return pd.read_csv(path)


def generate_joint(label, r: float, seed: int, profiles: pd.DataFrame, sim_share: float = 0.0, return_latent: bool = False):
    """Each row gets ALL SIX answers of one real Findex respondent, so the
    features overlap exactly as they do in Malaysia (no smartphone usually
    means no data and few activities). Respondents are drawn in proportion to
    their survey weight, and the label is linked to their connectedness
    index at strength r: a latent g = -r*z + noise picks the weighted
    quantile of connectedness, ties broken at random. So the less connected
    a respondent, the more likely they land on a bad season. That direction
    is an assumption, as in generate(). With sim_share > 0, that share of
    rows gets a respondent drawn with no link to the label."""
    label = np.asarray(label, dtype=float)
    z = (label - label.mean()) / (label.std() + 1e-12)
    rng = np.random.default_rng(seed)
    order = np.lexsort((rng.random(len(profiles)), profiles["connectedness"].to_numpy()))
    prof = profiles.iloc[order].reset_index(drop=True)
    cum = np.cumsum(prof["wgt"].to_numpy())
    cum = cum / cum[-1]
    g = -r * z + np.sqrt(max(1.0 - r * r, 0.0)) * rng.standard_normal(len(label))
    other = rng.random(len(label)) < sim_share
    g[other] = rng.standard_normal(int(other.sum()))
    idx = np.searchsorted(cum, norm.cdf(g), side="right").clip(max=len(prof) - 1)
    out = prof.loc[idx, FINDEX_FEATURES].reset_index(drop=True)
    # return_latent: also the connectedness deviate g (higher = more connected), so other simulated phone
    # data (canopy.mobile.telco) can follow the same person. Same draws either way.
    return (out, g) if return_latent else out
