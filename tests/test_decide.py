"""The Portfolio's decision in Python (canopy.reports.decide, 2026-11-08): the same rule as the dashboard."""

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from canopy.mobile.phone_features import FINDEX_FEATURES
from canopy.mobile.telco import FEATURES as TELCO
from canopy.reports import decide as D


def _portfolio(n=100, held=5, seed=0):
    rng = np.random.default_rng(seed)
    p = pd.DataFrame({"plot": [f"b{i:03d}" for i in range(n)], "route": "auto", "p_distress": rng.uniform(0.01, 0.6, n)})
    p.loc[: held - 1, "route"] = "manual_review"
    p.loc[: held - 1, "p_distress"] = np.nan
    return p


def test_declines_the_riskiest_share_of_scored_blocks_only():
    p = _portfolio()
    d = D.decide(p, approval=0.95)
    n = (p["route"] == "auto").sum()
    assert (d["decision"] == "decline").sum() == n - round(n * 0.95)
    assert (d.loc[p["route"] != "auto", "decision"] == "held back").all()
    worst = d.loc[d["decision"] == "decline", "sat_logodds"].min()
    assert (d.loc[d["decision"] == "approve", "sat_logodds"] <= worst).all()


def test_phone_push_moves_the_rank_in_its_direction():
    p = _portfolio()
    base = D.decide(p)
    edge = base.loc[base["decision"] == "approve"].sort_values("rank").iloc[0]["plot"]   # first block above the cut
    pushed = D.decide(p, pd.Series({edge: 5.0}))
    assert pushed.set_index("plot").loc[edge, "decision"] == "decline"
    calmed = D.decide(p, pd.Series({edge: -5.0}))
    assert calmed.set_index("plot").loc[edge, "rank"] > base.set_index("plot").loc[edge, "rank"]


def test_no_smartphone_gets_no_push_and_typical_gets_none():
    from canopy.mobile.telco import transform
    raw_typ = dict.fromkeys(TELCO, 2.0)
    typ_tel = transform(pd.DataFrame([raw_typ])).iloc[0].to_dict()           # typical values are kept transformed
    W = {"no_smartphone": "no_push", "typical": {**dict.fromkeys(FINDEX_FEATURES, 1.0), **typ_tel},
         "levels": {"mid": {"weight_sd": {**dict.fromkeys(FINDEX_FEATURES, -0.5), **dict.fromkeys(TELCO, -0.1)}}}}
    a = pd.DataFrame([{**dict.fromkeys(FINDEX_FEATURES, 0), **dict.fromkeys(TELCO, 0.0)},     # no smartphone
                      {**dict.fromkeys(FINDEX_FEATURES, 1), "smartphone": 1, **raw_typ}])   # exactly typical
    s = D.phone_shift(a, W, sd=1.0)
    assert s.iloc[0] == 0 and abs(s.iloc[1]) < 1e-9


def test_served_files_reproduce_the_dashboard_rule():
    """With the served files: every scored block gets a decision, the cut is 5%, and no smartphone means no push."""
    W, A = Path("data/mobile/fusion_weights.json"), Path("data/mobile/applicants.json")
    if not (W.exists() and A.exists()):
        pytest.skip("phone files not built")
    from canopy.reports.api import _portfolio_frame
    port = _portfolio_frame()
    weights = json.loads(W.read_text())
    apps = D.applicants_frame(A)
    sd = D.score_sd(port)
    shift = D.phone_shift(apps, weights, sd)
    assert (shift[apps["smartphone"] != 1] == 0).all()
    d = D.decide(port, shift)
    n = (port["route"] == "auto").sum()
    assert (d["decision"] == "decline").sum() == n - round(n * 0.95)
