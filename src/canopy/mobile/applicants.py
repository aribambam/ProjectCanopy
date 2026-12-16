import numpy as np
import pandas as pd

from canopy.mobile.phone_features import FINDEX_FEATURES, FINDEX_MARGINALS, SIM_NOT_OWN_SHARE

# Needs a smartphone in Findex: with no smartphone, each of these is always 0.
NEEDS_SMARTPHONE = ("phone_activity_breadth", "data_topup_frequency", "mobile_money_account")


def conditional(feature: str, given: str) -> dict:
    """Shares of one answer within a group, from the published shares and the
    nesting alone: everyone outside the group sits in category 0."""
    m = FINDEX_MARGINALS[feature]
    if given == "smartphone":
        inside = FINDEX_MARGINALS["smartphone"][1]
    elif given == "uses_phone":
        inside = 1 - FINDEX_MARGINALS["phone_use_frequency"][0]
    else:
        raise ValueError(given)
    out = {k: v / inside for k, v in m.items()}
    out[0] = (m[0] - (1 - inside)) / inside
    assert out[0] >= -1e-9, (feature, given)
    out[0] = max(out[0], 0.0)
    return out


def _cut_by_rank(g: np.ndarray, marginal: dict) -> np.ndarray:
    """Lowest latent gets the lowest category, in the marginal's shares."""
    values = np.array(list(marginal), dtype=float)
    edges = np.cumsum(list(marginal.values()))
    edges = edges / edges[-1]
    pct = (np.argsort(np.argsort(g)) + 0.5) / len(g)
    return values[np.searchsorted(edges, pct, side="right").clip(max=len(values) - 1)]


def draw(anchor_z: np.ndarray, r: float, loadings: dict, seed: int, sim_share: float = SIM_NOT_OWN_SHARE) -> pd.DataFrame:
    """One row of answers per applicant. anchor_z: the applicant's standardised
    bad-season share (higher = worse record). Returns the six answers, the
    connectedness score and the SIM flag."""
    z = np.asarray(anchor_z, dtype=float)
    n = len(z)
    rng = np.random.default_rng(seed)
    other = rng.random(n) < sim_share
    c = -r * z + np.sqrt(max(1 - r * r, 0.0)) * rng.standard_normal(n)
    c[other] = rng.standard_normal(int(other.sum()))
    g = {f: loadings[f] * c + np.sqrt(1 - loadings[f] ** 2) * rng.standard_normal(n) for f in FINDEX_FEATURES}

    out = pd.DataFrame(index=range(n), columns=FINDEX_FEATURES, dtype=float)
    out["phone_use_frequency"] = _cut_by_rank(g["phone_use_frequency"], FINDEX_MARGINALS["phone_use_frequency"])
    out["digital_payment"] = _cut_by_rank(g["digital_payment"], FINDEX_MARGINALS["digital_payment"])
    uses = (out["phone_use_frequency"] > 0).to_numpy()
    out["smartphone"] = 0.0
    out.loc[uses, "smartphone"] = _cut_by_rank(g["smartphone"][uses], conditional("smartphone", "uses_phone"))
    owns = (out["smartphone"] == 1).to_numpy()
    for f in NEEDS_SMARTPHONE:
        out[f] = 0.0
        out.loc[owns, f] = _cut_by_rank(g[f][owns], conditional(f, "smartphone"))
    out = out.astype(int)
    out["connectedness"] = c
    out["sim_other"] = other & uses        # only phone users can have someone else's SIM
    return out


def record_anchor(labels: pd.DataFrame, names, excluded=(), k: float = 2.0) -> np.ndarray:
    """Standardised share of each block's labelled seasons that were bad,
    pulled towards the overall share for blocks with few seasons
    ((bad + k * overall) / (seasons + k))."""
    lab = labels[~labels["window_id"].isin(excluded)]
    overall = lab["label"].mean()
    g = lab.groupby("plot")["label"].agg(["sum", "count"]).reindex(list(names)).fillna(0)
    share = (g["sum"] + k * overall) / (g["count"] + k)
    return ((share - share.mean()) / (share.std() + 1e-12)).to_numpy()
