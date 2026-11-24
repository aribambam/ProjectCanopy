"""The officer's fields for a case (/api/plots/{name}/outlines, canopy.reports.outline_scoring), 2026-11-22.

Asserts: (a) scoring one outline on its own gives exactly the served field layer's score and drivers for that
field; (b) a case holds several fields; adjusting or removing one keeps the earlier version in the case's history,
and the fields are in the full table's download; (c) a held-back block
gives its saved outline no figure; (d) the plot check offers the project's Sentinel-2 outlines, not FTW.
Earth Engine is replaced by the field's stored series, so no network is needed."""

from pathlib import Path

import pandas as pd
import pytest
from fastapi.testclient import TestClient

import canopy.data.drawn_plot as drawn_plot
from canopy.evaluation.fields import field_catalogue
from canopy.reports import api
from canopy.reports import outline_scoring as OS

FIELDS = Path("data/scores/field_scores.csv")
needs = pytest.mark.skipif(not (FIELDS.exists() and OS.CALENDAR_PATH.exists() and OS.TYPICAL_PATH.exists()),
                           reason="field layer or outline calendar not built (notebooks/outline_calendar.py)")
client = TestClient(api.app)
SERIES = Path("data/fieldlevel_s2/s1")


def _series(field):
    return pd.read_parquet(SERIES / f"{field}.parquet")


@needs
@pytest.mark.parametrize("field", ["mada_0002__s7", "mada_0100__s3"])
def test_one_outline_scores_as_the_field_layer_does(field):
    served = pd.read_csv(FIELDS).set_index("field").loc[field]
    r = OS.score_outline(_series(field), "auto")
    assert r["route"] == "auto"
    assert r["p_distress"] == pytest.approx(served["p_distress"], abs=1e-5)
    assert [d for d, _ in r["drivers"]] == [served[f"driver_{k}_feature"] for k in (1, 2, 3)]


@pytest.fixture
def saved(monkeypatch, tmp_path):
    monkeypatch.setattr(api, "OUTLINES_FILE", tmp_path / "case_outlines.json")
    monkeypatch.setattr(drawn_plot, "radar_series", lambda geom, end: (_series("mada_0002__s7"), True))


def _geom(field):
    return field_catalogue()[field]["geometry"]


@needs
def test_a_case_holds_several_fields_and_keeps_every_version(saved):
    url = "/api/plots/mada_0002/outlines"
    assert client.post(url, json={"geometry": _geom("mada_0002__s7"), "author": ""}).status_code == 422   # name needed
    one = client.post(url, json={"geometry": _geom("mada_0002__s7"), "author": "Aina", "base": "mada_0002__s7"}).json()
    assert one["score"]["p_distress"] is not None and one["score"]["field_rank"] >= 1 and one["in_block"]
    two = client.post(url, json={"geometry": _geom("mada_0002__s6"), "author": "Aina"}).json()
    # a new field on top of a saved one is refused: adjust that one instead
    r = client.post(url, json={"geometry": _geom("mada_0002__s7"), "author": "Aina"})
    # (numbered as the outline it came from, mada_0002__s7 = field 7; a drawn one after the block's outlines)
    assert r.status_code == 409 and "field 7" in r.json()["detail"]
    # adjusting field 7 replaces it in place (same number), the old version goes to the history
    adj = client.post(url, json={"geometry": _geom("mada_0002__s7"), "author": "Ben", "replaces": one["id"]}).json()
    got = client.get(url).json()
    top = api._outline_top("mada_0002")
    assert [(f["id"], f["no"]) for f in got["fields"]] == [(adj["id"], 7), (two["id"], top + 1)] and got["next_no"] == top + 2
    assert got["farm"]["n"] == 2 and got["farm"]["ha"] == pytest.approx(one["area_ha"] + two["area_ha"], abs=0.02)
    assert [(p["status"], p["ended_by"]) for p in got["past"]] == [("adjusted", "Ben")]
    assert client.post(url, json={"geometry": _geom("mada_0002__s7"), "author": "Ben", "replaces": one["id"]}).status_code == 409
    assert client.delete(f"{url}/{two['id']}", params={"author": "Ben"}).status_code == 200
    got = client.get(url).json()
    assert [f["id"] for f in got["fields"]] == [adj["id"]] and {p["status"] for p in got["past"]} == {"adjusted", "removed"}
    assert client.delete(f"{url}/{two['id']}", params={"author": "Ben"}).status_code == 404
    assert client.get("/api/officer-fields").json() == {"mada_0002": got["farm"]}


@needs
def test_the_officers_fields_are_in_the_full_table_download(saved):
    import io
    from openpyxl import load_workbook
    client.post("/api/plots/mada_0002/outlines", json={"geometry": _geom("mada_0002__s7"), "author": "Aina"})
    wb = load_workbook(io.BytesIO(client.get("/api/book.xlsx").content))
    head = [c.value for c in wb["Blocks"][1]]
    row = next(r for r in wb["Blocks"].iter_rows(min_row=2, values_only=True) if r[head.index("Block")] == "mada_0002")
    assert row[head.index("Officer's fields")] == 1
    of = list(wb["Officer's fields"].iter_rows(min_row=2, values_only=True))
    assert len(of) == 1 and of[0][1] == "mada_0002" and of[0][11] == "Aina"


@needs
def test_a_held_back_block_gives_its_fields_no_figure(saved):
    held = next(p["plot"] for p in client.get("/api/portfolio").json()["plots"] if p["route"] != "auto")
    r = client.post(f"/api/plots/{held}/outlines", json={"geometry": _geom("mada_0002__s7"), "author": "Aina"}).json()
    assert r["score"]["p_distress"] is None and "held back" in r["score"]["route_reasons"]
    assert r["planting"]["decided"] > 0                  # the planting record is still read


def test_the_plot_check_offers_our_own_outlines():
    f = field_catalogue()["mada_0002__s7"]
    d = 0.001
    r = client.get("/api/outlines", params={"w": f["lon"] - d, "s": f["lat"] - d, "e": f["lon"] + d, "n": f["lat"] + d}).json()
    assert "mada_0002__s7" in {x["properties"]["field"] for x in r["features"]}
    assert client.get("/api/ftw", params={"w": 100.3, "s": 6.0, "e": 100.31, "n": 6.01}).status_code == 404


@needs
def test_a_field_outside_the_block_is_flagged(saved):
    """The decision reads only the block's radar: a field elsewhere is marked outside, and the farm says how much."""
    url = "/api/plots/mada_0002/outlines"
    client.post(url, json={"geometry": _geom("mada_0002__s7"), "author": "Aina"})
    far = client.post(url, json={"geometry": _geom("mada_0100__s3"), "author": "Aina"}).json()
    assert far["in_block"] is False
    got = client.get(url).json()
    assert [f["in_block"] for f in got["fields"]] == [True, False]
    assert got["farm"]["outside_n"] == 1 and got["farm"]["outside_ha"] == pytest.approx(far["area_ha"], abs=0.01)


@needs
def test_the_same_land_cannot_be_saved_to_two_cases(saved):
    """Pre-UAT 2026-11-25: one field could be pledged on two applications with no warning."""
    g = _geom("mada_0002__s7")
    assert client.post("/api/plots/mada_0002/outlines", json={"geometry": g, "author": "Aina", "base": "mada_0002__s7"}).status_code == 200
    r = client.post("/api/plots/mada_0003/outlines", json={"geometry": g, "author": "Ben"})
    assert r.status_code == 409 and "already saved to" in r.json()["detail"] and "mada_0002" in r.json()["detail"]
