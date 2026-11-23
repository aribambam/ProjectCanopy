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
