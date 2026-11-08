"""The Portfolio's credit decision in Python (2026-11-08).

Until now the decision existed only in the browser (web/app.js applyPhone + nDeclined, web/phone.js
phonePartsFor). This module is the same rule, so it can be tested and written to a file; the dashboard
stays the display. Keep the two in step: tests/test_decide.py checks this module, and the JS mirrors it.

  satellite part  the served model's probability of a bad season, as log-odds
  phone part      the block's simulated applicant (applicants.json): each of the 14 inputs, transformed
                  (telco.transform), minus the typical smartphone user's value, times its weight, times the
                  spread of satellite log-odds (score_sd). No smartphone = no push (8 Nov): the decision
                  rests on the satellite score alone. A missing prepaid feature counts as typical.
  decision        rank scored blocks by satellite + phone (ties: satellite rank), decline the riskiest
                  n - round(n x approval). Held-back blocks get no score and no decision.
"""

import json
from pathlib import Path

import numpy as np
import pandas as pd

from canopy.mobile import telco as T
from canopy.mobile.phone_features import FINDEX_FEATURES

LEVEL = "mid"
DEFAULT_APPROVAL = 0.95


def logit(p):
    p = np.clip(np.asarray(p, dtype=float), 1e-6, 1 - 1e-6)
    return np.log(p / (1 - p))


def score_sd(portfolio: pd.DataFrame) -> float:
    """Spread of the satellite log-odds over scored blocks (the unit the weights are in)."""
    return float(logit(portfolio.loc[portfolio["route"] == "auto", "p_distress"]).std())


def phone_parts(applicants: pd.DataFrame, weights: dict, sd: float, level: str = LEVEL) -> pd.DataFrame:
    """Each input's push on the log-odds, one row per applicant. applicants: the 14 inputs as raw values."""
    w, typ = weights["levels"][level]["weight_sd"], weights["typical"]
    out = pd.DataFrame(index=applicants.index)
    for f in FINDEX_FEATURES:
        out[f] = sd * w[f] * (applicants[f].astype(float) - typ[f])
    tel = T.transform(applicants[T.FEATURES].astype(float)) if set(T.FEATURES) <= set(applicants.columns) else None
    for f in T.FEATURES:
        if tel is None or f not in w:
            out[f] = 0.0
            continue
        out[f] = (sd * w[f] * (tel[f] - typ[f])).fillna(0.0)
    if weights.get("no_smartphone") == "no_push":
        out.loc[applicants["smartphone"].astype(float) != 1, :] = 0.0
    return out


def phone_shift(applicants: pd.DataFrame, weights: dict, sd: float, level: str = LEVEL) -> pd.Series:
    return phone_parts(applicants, weights, sd, level).sum(axis=1)


def decide(portfolio: pd.DataFrame, shift: pd.Series = None, approval: float = DEFAULT_APPROVAL) -> pd.DataFrame:
    """portfolio: plot, route, p_distress (and risk_rank = satellite rank). shift: phone push per plot
    (index = plot), or None for satellite only. Returns one row per block with ranks and the decision."""
    d = portfolio[["plot", "route", "p_distress"]].copy()
    auto = d["route"] == "auto"
    d["sat_logodds"] = np.where(auto, logit(d["p_distress"].fillna(0.5)), np.nan)
    d["sat_rank"] = d["sat_logodds"].rank(ascending=False, method="first")
    d["phone_push"] = np.where(auto, d["plot"].map(shift).fillna(0.0) if shift is not None else 0.0, np.nan)
    d["combined"] = d["sat_logodds"] + d["phone_push"]
    order = d[auto].sort_values(["combined", "sat_rank"], ascending=[False, True]).index
    d["rank"] = np.nan
    d.loc[order, "rank"] = np.arange(1, len(order) + 1)
    n = int(auto.sum())
    n_decline = n - int(round(n * approval))
    d["decision"] = np.where(~auto, "held back", np.where(d["rank"] <= n_decline, "decline", "approve"))
    return d


def applicants_frame(path: Path) -> pd.DataFrame:
    a = json.loads(Path(path).read_text())["applicants"]
    return pd.DataFrame.from_dict(a, orient="index")
