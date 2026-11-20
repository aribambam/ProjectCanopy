"""POST /api/ask (second opinion): 503 without a key; with one, Claude's answer comes back with evidence refs limited
to those in the case facts. The Claude client is replaced by a fake, so no request leaves the machine."""
import json
import sys
import types

from fastapi.testclient import TestClient

from canopy.reports import api

FACTS = {"plot": "mada_0374", "decision": "approve", "score_decision": "approve", "scored": True, "sat_rank": 29, "final_rank": 126,
         "seasons": [{"ref": "season:2025-03-22", "outcome": "normal"}],
         "drivers": [{"ref": "window:2025-04-01_2025-06-23", "label": "Radar, Apr–Jun 2025"}],
         "phone_reasons": [{"ref": "phone:digital_payment", "label": "Made a digital payment"}]}


def test_no_key_gives_503(monkeypatch, tmp_path):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setattr(api, "ASK_KEY_FILE", tmp_path / "missing")
    assert TestClient(api.app).post("/api/ask", json=FACTS).status_code == 503


def test_answers_keep_only_known_refs(monkeypatch, tmp_path):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    monkeypatch.setattr(api, "ASK_CACHE_FILE", tmp_path / "cache.json")
    reply = {"agrees": False, "say": "Approval rests on phone data.", "check": "Look at Apr-Jun 2025.",
             "cites": [{"ref": "rank", "label": "Rank"}, {"ref": "made:up", "label": "x"}, {"ref": "phone:digital_payment", "label": "Payments"}]}

    class Messages:
        def create(self, **kw):
            assert kw["model"] == api.ASK_MODEL and kw["output_config"]["format"]["type"] == "json_schema"
            return types.SimpleNamespace(stop_reason="end_turn", content=[types.SimpleNamespace(type="text", text=json.dumps(reply))])

    fake = types.SimpleNamespace(Anthropic=lambda api_key: types.SimpleNamespace(beta=types.SimpleNamespace(messages=Messages())),
                                 AuthenticationError=type("E1", (Exception,), {}), RateLimitError=type("E2", (Exception,), {}),
                                 APIStatusError=type("E3", (Exception,), {}), APIConnectionError=type("E4", (Exception,), {}))
    monkeypatch.setitem(sys.modules, "anthropic", fake)
    r = TestClient(api.app).post("/api/ask", json=FACTS)
    assert r.status_code == 200
    j = r.json()
    assert j["mode"] == "ai" and j["agrees"] is False and j["say"].startswith("Approval")
    assert [c["ref"] for c in j["cites"]] == ["rank", "phone:digital_payment"]
    assert (tmp_path / "cache.json").exists()
