"""The notes database (canopy.reports.store), 5 Dec 2026: what officers write moved from six JSON files to SQLite.
The import of the old files must give back every record exactly, run once, and the schema must refuse what the
dashboard never writes (a decision that isn't approve, decline or visit; a note on no case; a field with no area)."""
import json
import sqlite3

import pytest

from canopy.reports import store

NOTE = {"id": "n1", "plot": "mada_0002", "author": "Aina", "text": "Visited, crop fine.", "saved_at": "2026-12-01T02:00:00+00:00"}
CALLS = [{"id": "c1", "plot": "mada_0002", "call": "approve", "author": "Aina", "at": "2026-12-01T02:00:00+00:00", "was": None},
         {"id": "c2", "plot": "mada_0002", "call": None, "author": "Ben", "at": "2026-12-01T03:00:00+00:00",
          "reason": "phone record changed", "was": "approve"}]
FIELD = {"id": "f1", "plot": "new_0001", "status": "replaced", "author": "Aina", "saved_at": "2026-11-22T01:00:00+00:00",
         "source": "Drawn outline", "geometry": {"type": "Polygon", "coordinates": [[[100.3, 6.1], [100.31, 6.1], [100.31, 6.11], [100.3, 6.1]]]},
         "area_ha": 1.2, "in_block": True, "planting": {"planted": 3, "decided": 4}, "history": [{"season": "2024-08"}],
         "score": {"p_distress": 0.4, "route": "auto"}, "ended_at": "2026-11-22T02:00:00+00:00", "ended_by": "Aina"}
APPLICANT = {"id": "new_0001", "farmer_id": "NEW-0001", "status": "open", "created_at": "2026-11-22T00:00:00+00:00",
             "created_by": "Aina", "name": "Rosli bin Hamid", "short": "Rosli", "age": 47, "phone": "012-345 6789",
             "address": None, "lot": None,
             "village": {"village": "Kampung X", "district": "Kota Setar", "state": "Kedah", "km": 0.4, "geonameid": 1,
                         "lat": 6.1, "lon": 100.3}, "pin": {"lat": 6.11, "lon": 100.31},
             "phone_data": {"source": "simulated", "file": None, "answers": {"smartphone": 1}, "months": [{"m": 1}],
                            "sim_other": True, "warnings": ["Simulated"], "at": "2026-11-22T00:10:00+00:00", "by": "Aina"},
             "block": None, "log": [{"at": "2026-11-22T00:00:00+00:00", "by": "Aina", "what": "Applicant added"}]}


def _legacy(folder):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "case_notes.json").write_text(json.dumps([NOTE]))
    (folder / "officer_calls.json").write_text(json.dumps(CALLS))
    (folder / "case_outlines.json").write_text(json.dumps([FIELD]))
    (folder / "new_applicants.json").write_text(json.dumps([APPLICANT]))


def test_the_old_json_files_are_imported_once_and_read_back_exactly():
    folder = store.DB_FILE.parent
    _legacy(folder)
    assert store.notes() == [NOTE]
    assert store.decisions() == CALLS and store.decisions("mada_0002")[-1]["call"] is None
    assert store.fields()[0] == {**FIELD, "status": "adjusted", "first_saved_at": FIELD["saved_at"], "replaces": None,
                                 "base": None}       # a field saved before several were allowed reads as before
    assert store.applicants() == [APPLICANT]
    assert sorted(p.name for p in folder.iterdir()) == ["canopy.db", "case_notes.json.imported",
                                                        "case_outlines.json.imported", "new_applicants.json.imported",
                                                        "officer_calls.json.imported"]
    store._READY.clear()                  # a restart: the database is there, so nothing is imported again
    assert len(store.notes()) == 1


def test_a_failed_import_leaves_no_half_made_database():
    folder = store.DB_FILE.parent
    folder.mkdir(parents=True)
    (folder / "officer_calls.json").write_text(json.dumps([{**CALLS[0], "call": "maybe"}]))
    with pytest.raises(sqlite3.IntegrityError):
        store.notes()
    assert not store.DB_FILE.exists() and (folder / "officer_calls.json").exists()


@pytest.mark.parametrize("sql", [
    "INSERT INTO decisions(id, case_id, call, author, at) VALUES ('x', 'mada_0002', 'maybe', 'Aina', 't')",
    "INSERT INTO case_notes(id, case_id, author, text, saved_at) VALUES ('x', 'no_such_case', 'Aina', 'hi', 't')",
    "INSERT INTO monitor_calls(id, case_id, author, outcome, at) VALUES ('x', 'mada_0002', 'Aina', 'maybe', 't')",
    "INSERT INTO policy(id, approval, phone, tranche) VALUES (2, 0.9, 1, 1)",
    "INSERT INTO fields(id, case_id, status, author, saved_at, first_saved_at, source, area_ha, geometry, planting, history,"
    " score) VALUES ('x', 'mada_0002', 'current', 'Aina', 't', 't', 's', 0, '{}', '{}', '[]', '{}')",
])
def test_the_schema_refuses_what_the_dashboard_never_writes(sql):
    store.add_decision(CALLS[0])              # makes the case mada_0002 and the officer Aina
    db = store.connect()
    try:
        with pytest.raises(sqlite3.IntegrityError):
            db.execute(sql)
    finally:
        db.close()


def test_an_adjusted_field_is_ended_in_the_same_save_and_a_field_ends_once():
    first = {**FIELD, "status": "current", "first_saved_at": FIELD["saved_at"], "replaces": None, "base": None}
    first.pop("ended_at"); first.pop("ended_by")
    store.save_field(first)
    second = {**first, "id": "f2", "saved_at": "2026-11-23T00:00:00+00:00", "replaces": "f1", "author": "Ben"}
    store.save_field(second, replaces="f1")
    got = {f["id"]: f for f in store.fields("new_0001")}
    assert got["f1"]["status"] == "adjusted" and got["f1"]["ended_by"] == "Ben" and got["f2"]["status"] == "current"
    assert store.end_field("f2", "removed", "2026-11-24T00:00:00+00:00", "Aina")
    assert not store.end_field("f2", "removed", "2026-11-24T00:00:00+00:00", "Aina")   # already removed


def test_an_applicants_log_phone_records_and_scores_are_added_to_not_rewritten():
    a = json.loads(json.dumps(APPLICANT))
    store.save_applicant(a)
    a["phone_data"] = {**a["phone_data"], "source": "upload", "file": "x.xlsx", "at": "2026-11-23T00:00:00+00:00"}
    a["log"].append({"at": "2026-11-23T00:00:00+00:00", "by": "Ben", "what": "Phone record uploaded"})
    store.save_applicant(a)
    store.save_applicant(a)               # saved again unchanged: nothing new is added
    assert store.applicants() == [a]
    db = store.connect()
    try:
        assert db.execute("SELECT count(*) FROM phone_records").fetchone()[0] == 2     # the first record is kept
        assert db.execute("SELECT count(*) FROM applicant_log").fetchone()[0] == 2
    finally:
        db.close()
