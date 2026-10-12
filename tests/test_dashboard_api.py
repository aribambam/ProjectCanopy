"""Guards for the dashboard v2 endpoints (portfolio + case file).

Runs against the real scoring artifacts under data/ (gitignored), so it is
skipped when run_layer9.py has not been run. Asserts: (a) a manual_review
plot never receives a score, rank, band or contributions from any endpoint --
contributions.csv does hold rows for those plots, so this is a live risk, not
a formality; (b) the case file's contributions and drivers are faithful to the
scoring artifacts (since 2026-10-11 the CNN's contributions, which -- unlike
tree SHAP -- do not sum to the score, so the old base + sum check is replaced); (c) risk ranks are a complete 1..n ordering by
score; (d) the land check carries the sampling-time cropland share.
"""

import math
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

if not Path("data/scores/scores.csv").exists():
    pytest.skip("scoring artifacts not built (run notebooks/run_layer9.py)", allow_module_level=True)

from fastapi.testclient import TestClient

from canopy.reports.api import app

client = TestClient(app)
PORTFOLIO = client.get("/api/portfolio").json()
SCORED = [p for p in PORTFOLIO["plots"] if p["route"] == "auto"]
WITHHELD = [p for p in PORTFOLIO["plots"] if p["route"] != "auto"]

SCORE_KEYS = ("p_distress", "risk_level", "risk_rank", "top_driver", "top_driver_shap")


def test_portfolio_withholds_scores_for_manual_review():
    assert WITHHELD, "expected some manual_review plots in the demo batch"
    for p in WITHHELD:
        for k in SCORE_KEYS:
            assert p[k] is None, f"{p['plot']} leaks {k}"


def test_case_file_withholds_scores_for_manual_review():
    for p in WITHHELD:
        case = client.get(f"/api/plots/{p['plot']}/case").json()
        for k in ("p_distress", "risk_level", "risk_rank", "contributions"):
            assert k not in case, f"{p['plot']} case file leaks {k}"
        # "%" alone is legitimate here (the routing reason cites a rank cut,
        # e.g. "worst 9%"); what must never appear is a risk figure.
        assert "probability" not in case["narrative_text"]
        assert not any(lvl in case["narrative_text"] for lvl in ("Low risk", "Moderate risk", "Elevated risk"))


def test_case_contributions_match_scoring_artifacts():
    import pandas as pd
    contrib = pd.read_csv("data/scores/contributions.csv").set_index("plot")
    scores = pd.read_csv("data/scores/scores.csv").set_index("plot")
    for p in SCORED[::9]:
        case = client.get(f"/api/plots/{p['plot']}/case").json()
        assert math.isclose(case["p_distress"], round(float(scores.at[p["plot"], "p_distress"]), 4))
        got = {c["feature"]: c["logodds"] for c in case["contributions"]}
        assert set(got) == set(contrib.columns)
        for f, v in got.items():
            assert math.isclose(v, float(contrib.at[p["plot"], f]), rel_tol=1e-9, abs_tol=1e-12)
        # the portfolio's top driver is the case file's largest eligible contribution
        assert p["top_driver"] == scores.at[p["plot"], "driver_1_feature"]
        assert math.isclose(got[p["top_driver"]], p["top_driver_shap"], abs_tol=5e-5)


def test_risk_ranks_order_scores():
    ranked = sorted(SCORED, key=lambda p: p["risk_rank"])
    assert [p["risk_rank"] for p in ranked] == list(range(1, len(SCORED) + 1))
    scores = [p["p_distress"] for p in ranked]
    assert scores == sorted(scores, reverse=True)


def test_land_check_carries_cropland_share():
    case = client.get(f"/api/plots/{SCORED[0]['plot']}/case").json()
    assert case["cropland_pct"] is not None and case["cropland_pct"] >= 95


def test_monitoring_withholds_scores_for_held_back_fields():
    if not Path("data/scores/monitoring.csv").exists():
        pytest.skip("monitoring scores not built (run notebooks/run_monitoring.py)")
    d = client.get("/api/monitoring").json()
    held = [p for p in d["plots"] if p["route"] != "auto"]
    assert held, "expected held-back fields"
    for p in held:
        assert p["score"] is None and p["rank"] is None and p["status"] == "Held back"
    ranks = sorted(p["rank"] for p in d["plots"] if p["route"] == "auto")
    assert ranks == list(range(1, len(ranks) + 1))
