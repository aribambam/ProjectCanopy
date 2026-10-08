"""Guards for the dashboard v2 endpoints (portfolio + case file).

Runs against the real scoring artifacts under data/ (gitignored), so it is
skipped when run_layer9.py has not been run. Asserts: (a) a manual_review
plot never receives a score, rank, band or SHAP values from any endpoint --
shap_full.csv does hold rows for those plots, so this is a live risk, not a
formality; (b) the case-file waterfall is faithful: base + sum(SHAP) maps back
to the served score exactly; (c) risk ranks are a complete 1..n ordering by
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
        for k in ("p_distress", "risk_level", "risk_rank", "shap", "shap_base_logodds"):
            assert k not in case, f"{p['plot']} case file leaks {k}"
        # "%" alone is legitimate here (the routing reason cites a rank cut,
        # e.g. "worst 9%"); what must never appear is a risk figure.
        assert "probability" not in case["narrative_text"]
        assert not any(lvl in case["narrative_text"] for lvl in ("Low risk", "Moderate risk", "Elevated risk"))


def test_waterfall_sums_to_served_score():
    for p in SCORED[::9]:
        case = client.get(f"/api/plots/{p['plot']}/case").json()
        logodds = case["shap_base_logodds"] + sum(s["logodds"] for s in case["shap"])
        assert math.isclose(1 / (1 + math.exp(-logodds)), case["p_distress"], abs_tol=5e-5)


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
