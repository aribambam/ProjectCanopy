"""Every test writes to its own notes database, never the real data/notes (5 Dec 2026: the notes moved to SQLite)."""
import pytest


@pytest.fixture(autouse=True)
def _own_notes_db(tmp_path, monkeypatch):
    from canopy.reports import store
    monkeypatch.setattr(store, "DB_FILE", tmp_path / "notes" / "canopy.db")
