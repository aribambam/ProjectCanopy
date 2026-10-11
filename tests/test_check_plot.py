"""Guards for the "Check a plot" endpoint (/api/drawn-plot).

Runs against the real scoring artifacts (skipped if run_layer9.py hasn't been
run); Earth Engine is replaced by a stub, so no network is needed. Asserts:
(a) bad outlines are refused with a reason; (b) plots under 0.2 ha get no
plot-level history and trigger no radar pull; (c) the block score is only
given for the block the plot actually sits in, and a held-back block never
shows a score; (d) the plot's history is computed from the plot's own radar.
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

if not Path("data/scores/scores.csv").exists():
    pytest.skip("scoring artifacts not built (run notebooks/run_layer9.py)", allow_module_level=True)

from fastapi.testclient import TestClient

import canopy.data.drawn_plot as drawn_plot
from canopy.reports.api import app

client = TestClient(app)
PORTFOLIO = client.get("/api/portfolio").json()["plots"]


def square(lat, lon, half_m):
    dlat = half_m / 111_320
    dlon = half_m / (111_320 * np.cos(np.radians(lat)))
    ring = [[lon - dlon, lat - dlat], [lon + dlon, lat - dlat], [lon + dlon, lat + dlat], [lon - dlon, lat + dlat]]
    return {"type": "Polygon", "coordinates": [ring + [ring[0]]]}


@pytest.fixture
def fake_radar(monkeypatch):
    calls = []

    def fake(geom, end):
        calls.append(end)
        dates = pd.date_range("2021-01-06", end, freq="12D")
        vh = np.full(len(dates), -17.0)          # never floods: every decided season "not planted"
        return pd.DataFrame({"date": dates, "VV": -10.0, "VH": vh, "orbit_pass": "ASCENDING", "relative_orbit": 70}), False

    monkeypatch.setattr(drawn_plot, "radar_series", fake)
    return calls


def test_rejects_non_polygon():
    r = client.post("/api/drawn-plot", json={"geometry": {"type": "Point", "coordinates": [100.3, 6.0]}})
    assert r.status_code == 422


def test_rejects_huge_outline():
    p = PORTFOLIO[0]
    r = client.post("/api/drawn-plot", json={"geometry": square(p["lat"], p["lon"], 1000)})
    assert r.status_code == 422 and "ha" in r.json()["detail"]


def test_rejects_outline_outside_mada():
    r = client.post("/api/drawn-plot", json={"geometry": square(3.1, 101.7, 50)})   # Kuala Lumpur
    assert r.status_code == 422


def test_small_plot_gets_no_history_and_no_radar_pull(fake_radar):
    p = next(x for x in PORTFOLIO if x["route"] == "auto")
    r = client.post("/api/drawn-plot", json={"geometry": square(p["lat"], p["lon"], 15)}).json()   # ~0.09 ha
    assert r["too_small"] and r["history"] is None and r["series"] is None
    assert fake_radar == []
    assert r["block"]["plot"] == p["plot"] and r["block"]["inside"]


def test_plot_history_comes_from_its_own_radar(fake_radar):
    p = next(x for x in PORTFOLIO if x["route"] == "auto")
    r = client.post("/api/drawn-plot", json={"geometry": square(p["lat"], p["lon"], 40)}).json()   # ~0.64 ha
    assert not r["too_small"] and len(fake_radar) == 1
    assert r["summary"]["planted"] == 0 and r["summary"]["decided"] > 0
    b = r["block"]
    assert b["plot"] == p["plot"] and b["inside"] and b["risk_rank"] == p["risk_rank"]


def test_held_back_block_shows_no_score(fake_radar):
    p = next(x for x in PORTFOLIO if x["route"] != "auto")
    b = client.post("/api/drawn-plot", json={"geometry": square(p["lat"], p["lon"], 40)}).json()["block"]
    assert b["inside"] and b["risk_level"] is None and b["risk_rank"] is None and b["route_reasons"]


def test_plot_outside_every_block_is_flagged(fake_radar):
    p = next(x for x in PORTFOLIO if x["route"] == "auto")
    b = client.post("/api/drawn-plot", json={"geometry": square(p["lat"] + 0.004, p["lon"], 40)}).json()["block"]
    assert not b["inside"] and b["distance_m"] > 125 and b["overlap_share"] == 0.0
