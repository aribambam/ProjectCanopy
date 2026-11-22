"""Simulated farmers' names, ages and villages (canopy.mobile.people, /api/people), 2026-11-21.

Names and ages are made up and must never feed the score, the decision or the second opinion."""

import io
import re
from pathlib import Path

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from canopy.mobile import people as PE
from canopy.reports.api import app

client = TestClient(app)
HOLDINGS, VILLAGES, REG = Path("data/mobile/holdings.csv"), Path("config/villages_mada.csv"), Path("config/plots_mada.csv")
needs = pytest.mark.skipif(not (HOLDINGS.exists() and VILLAGES.exists()), reason="farmer register not built")


def _people():
    return PE.people(pd.read_csv(HOLDINGS), pd.read_csv(REG, comment="#"), PE.read_villages(VILLAGES))


def test_a_persona_comes_from_the_farmer_id_alone():
    assert PE.persona("FMR-0042") == PE.persona("FMR-0042")
    for kind, (_, _, lo, hi) in PE.AGE.items():
        ages = [PE.persona(f"FMR-{i:04d}", kind)["age"] for i in range(1, 300)]
        assert lo <= min(ages) and max(ages) <= hi


@needs
def test_every_block_has_one_named_farmer_near_a_real_village_and_no_two_share_a_name():
    P = _people()
    reg = pd.read_csv(REG, comment="#")
    assert set(P) == set(reg["name"])
    names = [p["name"] for p in P.values()] + [p["prev"]["name"] for p in P.values() if p["prev"]]
    assert len(names) == len(set(names))
    assert all(p["village"] and p["km"] < 5 for p in P.values())
    took = [p for p in P.values() if p["since"]]
    assert took and all(p["prev"] and p["prev"]["to"] < p["since"] for p in took)
    assert P == _people()   # same every run


def test_nothing_that_scores_or_decides_reads_names_or_ages():
    src = Path("src/canopy")
    scoring = list((src / "models").glob("*.py")) + [src / "reports/decide.py"] + \
        [src / "mobile" / f for f in ("applicants.py", "farmers.py", "generator.py", "phone_features.py", "telco.py")]
    for f in scoring:
        assert not re.search(r"(import|from)\s+[\w.]*\bpeople\b|mobile import[^\n]*\bpeople\b|villages_mada", f.read_text()), f
    # the second opinion's facts carry the farmer ID only (web/ask.js askFacts)
    ask = Path("src/canopy/reports/web/ask.js").read_text()
    facts = ask[ask.index("function askFacts"):ask.index("/* ---------- Sample")]
    assert not re.search(r"whoName|whoShort|person\(|\.name\b|\.age\b", facts)


@needs
def test_api_people_credits_geonames():
    r = client.get("/api/people")
    assert r.status_code == 200
    j = r.json()
    assert "GeoNames" in j["credit"] and "CC BY" in j["credit"] and len(j["blocks"]) > 500


@needs
@pytest.mark.parametrize("names", [1, 0])
def test_downloads_leave_out_name_and_age_when_names_are_hidden(names):
    from openpyxl import load_workbook
    wb = load_workbook(io.BytesIO(client.get(f"/api/book.xlsx?names={names}").content))
    head = [c.value for c in wb["Blocks"][1]]
    assert head[0] == "Farmer ID" and "Village" in head
    assert ("Name" in head and "Age" in head) == bool(names)
    block = next(r for r in wb["Blocks"].iter_rows(min_row=2, values_only=True))[head.index("Block")]
    p = client.get("/api/people").json()["blocks"][block]
    r = client.get(f"/api/plots/{block}/phone.xlsx?names={names}")
    if r.status_code == 200:
        text = " ".join(str(c) for row in load_workbook(io.BytesIO(r.content))["Notes"].iter_rows(values_only=True) for c in row if c)
        assert (p["name"] in text) == bool(names)
