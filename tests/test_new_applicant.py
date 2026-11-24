"""New applicants (canopy.reports.new_applicants, canopy.reports.block_scoring), 2026-11-22.

Asserts: (a) scoring a served block's own series as a new block gives its served score, drivers and routing;
(b) an applicant's details are checked; (c) their fields are saved and scored like a case's; (d) a phone sheet is read,
and a bad one is refused with every problem named; (e) scoring builds their block and says where it would rank among
the 584, and a field changed afterwards marks the score out of date; (f) a withdrawn applicant leaves the list; (g) new
applicants stay out of the Portfolio and the full table. Earth Engine is replaced by stored series."""

import base64
import io
from pathlib import Path

import pandas as pd
import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

import canopy.data.drawn_plot as drawn_plot
from canopy.evaluation.fields import field_catalogue
from canopy.reports import api
from canopy.reports import block_scoring as B
from canopy.reports import new_applicants as NA
from canopy.reports import outline_scoring as OS

SCORES = Path("data/scores/scores.csv")
needs = pytest.mark.skipif(not (SCORES.exists() and B.BLOCK_CALENDAR_PATH.exists() and OS.CALENDAR_PATH.exists()),
                           reason="calendars not built (notebooks/outline_calendar.py)")
client = TestClient(api.app)
VILLAGE = int(pd.read_csv(api.VILLAGES, comment="#").iloc[0]["geonameid"])
WHO = {"name": "Rosli bin Hamid", "age": 47, "phone": "012-345 6789", "village_id": VILLAGE, "author": "Aina"}


def _block_ts(name):
    return pd.read_parquet(Path("data/timeseries") / f"{name}.parquet")


@needs
@pytest.mark.parametrize("name", ["mada_0002", "mada_0476"])
def test_a_new_block_scores_as_the_served_model_does(name):
    s = pd.read_csv(SCORES).set_index("plot").loc[name]
    r = B.score_block(_block_ts(name))
    assert r["route"] == s["route"] == "auto"
    assert r["p_distress"] == pytest.approx(s["p_distress"], abs=1e-5)
    assert [d for d, _ in r["drivers"]] == [s[f"driver_{k}_feature"] for k in (1, 2, 3)]


@needs
def test_a_held_back_block_is_held_back_for_the_same_reason():
    s = pd.read_csv(SCORES)
    held = s[s["route"] != "auto"].iloc[0]
    r = B.score_block(_block_ts(held["plot"]))
    assert r["p_distress"] is None and r["route_reasons"] == held["route_reasons"]


@pytest.fixture
def store(monkeypatch, tmp_path):
    monkeypatch.setattr(NA, "APPLICANTS_FILE", tmp_path / "new_applicants.json")
    monkeypatch.setattr(api, "OUTLINES_FILE", tmp_path / "case_outlines.json")
    field_ts = pd.read_parquet(Path("data/fieldlevel_s2/s1/mada_0002__s7.parquet"))
    # the applicant's block (a 250 m square) gets a served block's series, a field a served field's
    monkeypatch.setattr(drawn_plot, "radar_series",
                        lambda geom, end: (_block_ts("mada_0002") if _is_square(geom) else field_ts, True))


def _is_square(geom):
    c = geom.centroid
    return geom.equals_exact(api._box_square(c.y, c.x), 1e-9)


def _sheet(values: dict, drop=(), who=None) -> str:
    wb = load_workbook(io.BytesIO(NA.phone_template()))
    for k, v in (who or {}).items():   # the Applicant sheet: Name, Farmer ID, consent
        row = next(r for r in wb["Applicant"].iter_rows(min_row=2) if r[0].value == k)
        row[1].value = v
    ws = wb["Factors"]
    for row in ws.iter_rows(min_row=2):
        f = next(k for k, (lab, _) in api.PHONE_LABELS.items() if lab == row[0].value)
        if f not in drop:
            row[2].value = values.get(f)
    buf = io.BytesIO()
    wb.save(buf)
    return base64.b64encode(buf.getvalue()).decode()


GOOD = {"smartphone": 1, "phone_use_frequency": "Daily", "phone_activity_breadth": 5, "data_topup_frequency": 2,
        "mobile_money_account": 0, "digital_payment": 1, "sim_tenure_months": 60, "topup_value_rm_month": 30,
        "topups_per_month": 3, "topup_median_rm": 10, "harvest_topup_ratio": 1.4, "peak_month_topup_rm": 55,
        "low_balance_days_90d": 6, "days_since_last_topup": 9}


def test_details_are_checked(store):
    assert client.post("/api/applicants", json={**WHO, "name": ""}).status_code == 422
    assert client.post("/api/applicants", json={**WHO, "age": 12}).status_code == 422
    assert client.post("/api/applicants", json={**WHO, "phone": "12ab"}).status_code == 422
    assert client.post("/api/applicants", json={**WHO, "author": ""}).status_code == 422
    assert client.post("/api/applicants", json={**WHO, "village_id": None, "pin": {"lat": 3.1, "lon": 101.7}}).status_code == 422
    a = client.post("/api/applicants", json={**WHO, "village_id": None, "pin": {"lat": 6.2, "lon": 100.35}}).json()
    assert a["id"] == "new_0001" and a["short"] == "Rosli" and a["village"]["village"] and a["pin"]["lat"] == 6.2
    again = {**WHO, "address": "No 12  Kg Paya Sena, 06000 Jitra", "lot": " Lot 1234,  Mukim Jitra"}
    dup = client.post("/api/applicants", json=again)   # the same name, age and phone: who it may be, before adding
    assert dup.status_code == 409 and "already applied as new_0001" in dup.json()["detail"]["duplicate"]
    b = client.post("/api/applicants", json={**again, "confirm_duplicate": True}).json()
    assert b["lot"] == "Lot 1234, Mukim Jitra" and a["lot"] is None
    assert b["id"] == "new_0002" and b["village"]["geonameid"] == VILLAGE and b["pin"] is None
    assert b["address"] == "No 12 Kg Paya Sena, 06000 Jitra" and a["address"] is None


def test_the_phone_sheet_is_read_and_a_bad_one_refused(store):
    aid = client.post("/api/applicants", json=WHO).json()["id"]
    url = f"/api/applicants/{aid}/phone"
    r = client.post(url, json={"author": "Aina", "file_name": "x.xlsx", "data": _sheet({})})
    assert r.status_code == 422 and "Missing survey answers" in r.json()["detail"]["problems"][-1]
    bad = {**GOOD, "phone_use_frequency": "Sometimes", "phone_activity_breadth": 11}
    probs = client.post(url, json={"author": "Aina", "data": _sheet(bad)}).json()["detail"]["problems"]
    assert any("Uses the phone" in p and "Sometimes" in p for p in probs) and any("11 is outside" in p for p in probs)
    assert client.post(url, json={"author": "Aina", "data": base64.b64encode(b"not excel").decode()}).status_code == 422
    got = client.post(url, json={"author": "Aina", "file_name": "rosli.xlsx", "data": _sheet(GOOD)}).json()["phone_data"]
    assert got["source"] == "upload" and got["answers"]["phone_use_frequency"] == 4 and got["answers"]["topups_per_month"] == 3
    thin = client.post(url, json={"author": "Aina", "data": _sheet(GOOD, drop=[f for f in GOOD if f not in NA.SURVEY])}).json()
    assert thin["phone_data"]["answers"]["sim_tenure_months"] is None and "No prepaid history" in thin["phone_data"]["warnings"][0]
    sim = client.post(f"{url}/simulate", json={"author": "Aina"}).json()["phone_data"]
    assert sim["source"] == "simulated" and set(sim["answers"]) == set(api.PHONE_LABELS) and "Simulated" in sim["warnings"][0]


def test_a_case_downloaded_phone_record_can_be_uploaded(store):
    aid = client.post("/api/applicants", json=WHO).json()["id"]
    data = base64.b64encode(client.get("/api/plots/mada_0002/phone.xlsx").content).decode()
    got = client.post(f"/api/applicants/{aid}/phone", json={"author": "Aina", "data": data}).json()["phone_data"]
    assert got["answers"]["smartphone"] in (0, 1)


@needs
def test_fields_then_score_then_a_change_marks_it_out_of_date(store):
    aid = client.post("/api/applicants", json=WHO).json()["id"]
    assert client.post(f"/api/applicants/{aid}/score", json={"author": "Aina"}).status_code == 409   # no field yet
    geom = field_catalogue()["mada_0002__s7"]["geometry"]
    f1 = client.post(f"/api/plots/{aid}/outlines", json={"geometry": geom, "author": "Aina"}).json()
    assert f1["score"]["p_distress"] is not None and f1["in_block"] is None
    got = client.post(f"/api/applicants/{aid}/score", json={"author": "Aina"}).json()
    served = pd.read_csv(SCORES).set_index("plot").loc["mada_0002"]
    assert got["block"]["score"]["p_distress"] == pytest.approx(served["p_distress"], abs=1e-5)
    n = int((pd.read_csv(SCORES)["route"] == "auto").sum())
    assert got["block"]["n_scored"] == n and 1 <= got["block"]["sat_rank_if_added"] <= n
    assert got["stale"] is False and got["farm"]["n"] == 1
    client.post(f"/api/plots/{aid}/outlines", json={"geometry": field_catalogue()["mada_0002__s6"]["geometry"], "author": "Aina"})
    listed = client.get("/api/applicants").json()["applicants"]
    assert listed[0]["id"] == aid and listed[0]["stale"] is True and listed[0]["farm"]["n"] == 2


@needs
def test_withdrawn_applicants_leave_the_list_and_new_ones_stay_out_of_the_book(store):
    aid = client.post("/api/applicants", json=WHO).json()["id"]
    geom = field_catalogue()["mada_0002__s7"]["geometry"]
    client.post(f"/api/plots/{aid}/outlines", json={"geometry": geom, "author": "Aina"})
    P = client.get("/api/portfolio").json()
    assert all(not p["plot"].startswith("new_") for p in P["plots"])
    wb = load_workbook(io.BytesIO(client.get("/api/book.xlsx").content))
    # the 584's sheets don't hold them; their own sheet does, with where they would rank
    assert not any(str(c.value).startswith(("new_", "NEW-")) for name in ("Blocks", "Seasons")
                   for row in wb[name].iter_rows() for c in row if c.value)
    na = list(wb["New applicants"].iter_rows(values_only=True))
    assert na[1][0] == "NEW-0001" and na[1][1] == "Rosli bin Hamid" and na[1][na[0].index("Score's decision")] == "Not scored yet"
    client.post(f"/api/applicants/{aid}/score", json={"author": "Aina"})
    na = list(load_workbook(io.BytesIO(client.get("/api/book.xlsx").content))["New applicants"].iter_rows(values_only=True))
    assert na[1][na[0].index("Score's decision")] in ("Approve", "Decline") and na[1][na[0].index("Ranking")] >= 1
    assert client.delete(f"/api/applicants/{aid}", params={"author": "Aina"}).status_code == 200
    got = client.get("/api/applicants").json()
    assert got["applicants"] == [] and got["withdrawn"] == 1 and got["withdrawn_list"][0]["withdrawn_by"]
    assert client.post(f"/api/plots/{aid}/outlines", json={"geometry": geom, "author": "Aina"}).status_code == 409


@needs
def test_a_place_never_planted_is_held_back_not_a_crash():
    """Pre-UAT 2026-11-25: a block or field with no season at all (town, trees) gave a 500 on scoring and saving."""
    flat = _block_ts("mada_0002").assign(VV=-8.0, VH=-14.0)   # no flood dip, no crop rise: nothing to label
    r = B.score_block(flat)
    assert r["p_distress"] is None and r["route"] != "auto" and r["history"] == []
    o = OS.score_outline(flat, "auto")
    assert o["p_distress"] is None and o["route"] != "auto"


def test_a_withdrawn_applicant_is_read_only_and_a_new_phone_record_reopens_the_decision(store, monkeypatch, tmp_path):
    """Pre-UAT 2026-11-25: withdrawn applicants could still be edited and decided; a phone record replaced after the
    decision left "Approved" beside a score that now said Decline."""
    monkeypatch.setattr(api, "CALLS_FILE", tmp_path / "officer_calls.json")
    a = client.post("/api/applicants", json=WHO).json()
    aid = a["id"]
    assert client.post(f"/api/plots/{aid}/call", json={"call": "approve", "author": "Aina"}).status_code == 200
    client.post(f"/api/applicants/{aid}/phone/simulate", json={"author": "Aina"})
    assert aid not in client.get("/api/officer-calls").json()   # back on the To do list
    last = client.get(f"/api/plots/{aid}/calls").json()["calls"][0]
    assert last["call"] is None and last["was"] == "approve" and "phone record" in last["reason"]
    client.delete(f"/api/applicants/{aid}?author=Aina")
    assert client.post(f"/api/plots/{aid}/call", json={"call": "approve", "author": "Aina"}).status_code == 409
    assert client.patch(f"/api/applicants/{aid}", json={**WHO, "name": "Someone Else"}).status_code == 409
    assert client.post(f"/api/plots/{aid}/notes", json={"author": "Aina", "text": "x"}).status_code == 409


def test_the_phone_sheet_says_whose_it_is_and_needs_consent(store):
    """Pre-UAT 2026-11-25: the sheet had nowhere for the applicant's identity or consent."""
    a = client.post("/api/applicants", json=WHO).json()
    url = f"/api/applicants/{a['id']}/phone"
    tpl = load_workbook(io.BytesIO(client.get(f"/api/applicants/{a['id']}/phone-template.xlsx").content))
    vals = {r[0].value: r[1].value for r in tpl["Applicant"].iter_rows(min_row=2)}
    assert vals["Name"] == a["name"] and vals["Farmer ID"] == a["farmer_id"]
    no = client.post(url, json={"author": "Aina", "data": _sheet(GOOD, who={NA.CONSENT_ROW: "No"})})
    assert no.status_code == 422 and "consent" in no.json()["detail"]["problems"][0]
    other = client.post(url, json={"author": "Aina", "data": _sheet(GOOD, who={NA.CONSENT_ROW: "Yes", "Farmer ID": "NEW-0999"})}).json()
    assert any("NEW-0999" in w for w in other["phone_data"]["warnings"])
    ok = client.post(url, json={"author": "Aina", "data": _sheet(GOOD, who={NA.CONSENT_ROW: "Yes", "Farmer ID": a["farmer_id"]})}).json()
    assert not any("onsent" in w or "Check it's" in w for w in ok["phone_data"]["warnings"])


def test_phone_numbers_and_names_are_checked_by_their_digits_and_letters(store):
    """Pre-UAT 2026-11-25: the phone check counted characters, and a name could be digits or hidden characters."""
    for bad in ("0-------", "0000000000", "12345678", "0123456789012345", "1-800-555-0100"):
        assert client.post("/api/applicants", json={**WHO, "phone": bad}).status_code == 422, bad
    assert client.post("/api/applicants", json={**WHO, "name": "12345"}).status_code == 422
    r = client.post("/api/applicants", json={**WHO, "name": "Ros\u202eli bin\u200b Hamid", "phone": "(012) 345.6789"})
    a = r.json()
    assert r.status_code == 200, a
    assert a["name"] == "Rosli bin Hamid" and a["phone"] == "(012) 345.6789"
