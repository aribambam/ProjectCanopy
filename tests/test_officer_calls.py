"""Officer decisions on the server (/api/plots/{name}/call, /api/officer-calls), 2026-11-23.

Asserts: (a) a decision is signed and every reader sees it; (b) changing or clearing it adds an entry, the history
stays; (c) a bad decision, a missing name or an unknown case is refused; (d) the full table's download carries the
officer's decision and who made it."""

import io

from fastapi.testclient import TestClient
from openpyxl import load_workbook
import pytest

from canopy.reports import api

client = TestClient(api.app)


@pytest.fixture
def store(monkeypatch, tmp_path):
    monkeypatch.setattr(api, "CALLS_FILE", tmp_path / "officer_calls.json")


def test_a_decision_is_signed_changed_and_cleared_with_its_history(store):
    url = "/api/plots/mada_0002/call"
    assert client.post(url, json={"call": "approve", "author": "Aina"}).status_code == 200
    assert client.get("/api/officer-calls").json()["mada_0002"]["k"] == "approve"
    client.post(url, json={"call": "decline", "author": "Ben"})
    cur = client.get("/api/officer-calls").json()["mada_0002"]
    assert cur["k"] == "decline" and cur["by"] == "Ben"
    client.post(url, json={"call": None, "author": "Ben"})
    assert "mada_0002" not in client.get("/api/officer-calls").json()
    hist = client.get("/api/plots/mada_0002/calls").json()["calls"]
    assert [(h["call"], h["was"]) for h in hist] == [(None, "decline"), ("decline", "approve"), ("approve", None)]


def test_bad_decisions_are_refused(store):
    assert client.post("/api/plots/mada_0002/call", json={"call": "maybe", "author": "Aina"}).status_code == 422
    assert client.post("/api/plots/mada_0002/call", json={"call": "approve", "author": ""}).status_code == 422
    assert client.post("/api/plots/mada_9999/call", json={"call": "approve", "author": "Aina"}).status_code == 404


def test_the_full_table_carries_the_officers_decision(store):
    client.post("/api/plots/mada_0002/call", json={"call": "visit", "author": "Aina"})
    ws = load_workbook(io.BytesIO(client.get("/api/book.xlsx").content))["Blocks"]
    head = [c.value for c in ws[1]]
    row = next(r for r in ws.iter_rows(min_row=2, values_only=True) if r[head.index("Block")] == "mada_0002")
    assert row[head.index("Officer's decision")] == "Field visit" and row[head.index("Decided by")] == "Aina"


def test_a_stale_page_is_refused_a_repeat_kept_once_and_the_reason_kept(store):
    """Pre-UAT 2026-11-25: a second tab silently replaced a decision; a double-click recorded it twice."""
    url = "/api/plots/mada_0003/call"
    assert client.post(url, json={"call": "decline", "author": "Aina", "expect": None, "reason": "  crop  lost "}).status_code == 200
    assert client.post(url, json={"call": "decline", "author": "Aina", "expect": None}).status_code == 200   # same again
    stale = client.post(url, json={"call": "visit", "author": "Ben", "expect": None})   # Ben's page still shows none
    assert stale.status_code == 409 and "Aina" in stale.json()["detail"]
    hist = client.get("/api/plots/mada_0003/calls").json()["calls"]
    assert len(hist) == 1 and hist[0]["reason"] == "crop lost"
    assert client.get("/api/officer-calls").json()["mada_0003"]["why"] == "crop lost"
    assert client.post(url, json={"call": "visit", "author": "Ben", "expect": "decline"}).status_code == 200


def test_notes_need_a_real_case_and_a_double_save_is_kept_once(monkeypatch, tmp_path):
    monkeypatch.setattr(api, "NOTES_FILE", tmp_path / "case_notes.json")
    assert client.post("/api/plots/mada_9999/notes", json={"author": "Aina", "text": "hi"}).status_code == 404
    assert client.post("/api/plots/mada_0002/notes", json={"author": {"x": 1}, "text": "hi"}).status_code == 422
    for _ in range(2):
        client.post("/api/plots/mada_0002/notes", json={"author": "Aina", "text": "Visited, crop fine."})
    assert len(client.get("/api/plots/mada_0002/notes").json()["notes"]) == 1
