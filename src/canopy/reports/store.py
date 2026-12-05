"""What officers write, kept in one SQLite database (data/notes/canopy.db, git-ignored), 5 Dec 2026.

Until 5 Dec these were six JSON files in data/notes. They move here so the records have a schema: every row names its
case and its officer through foreign keys, the allowed values are checked by the database (a decision is approve,
decline or visit; a tranche is held or released), and a save is one transaction. The radar, scores and season book stay
as files (parquet, CSV): the dashboard only reads them.

Tables (the ER diagram in the report, section 4.3):
  officers         one row per name an officer has signed with (no logins in this prototype, so the name is typed in)
  cases            one row per case written to: a block of the book ("block") or a new applicant ("new")
  applicants       a new applicant's details (1 : 0..1 with cases)
  applicant_log    what was done to an applicant and by whom
  phone_records    each phone record uploaded or simulated for an applicant; the latest is the one in use
  block_scores     each time an applicant's block was scored; the latest is the one in use
  fields           fields an officer saved to a case; an adjusted field points at the one it replaces
  case_notes       officers' notes on a case (append-only)
  decisions        approve / decline / field visit on a case, or a clearing (append-only)
  monitor_calls    the Monitor desk's calls about a loan this season (append-only)
  policy           the lending policy now in force (one row)
  policy_changes   who changed the policy, when and what

Nested results from the model and the radar (a field's outline, planting history and score; a phone record's answers
and months) are kept as JSON in a column: they are written and read whole, never queried piece by piece. The values
that are queried (a field's risk, a decision, an outcome) are columns.

Append-only tables keep their order by rowid, so "the latest" is the last row written for a case, as it was the last
entry in the file. The first time the database is opened in a folder that still has the JSON files, they are imported
in order and renamed *.json.imported, so nothing is lost and the import never runs twice.
"""
from __future__ import annotations

import json
import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path

DB_FILE = Path("data/notes/canopy.db")
_READY: set = set()
_READY_LOCK = threading.Lock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS officers (
    name        TEXT PRIMARY KEY CHECK (length(name) BETWEEN 1 AND 60)
);
CREATE TABLE IF NOT EXISTS cases (
    id          TEXT PRIMARY KEY,
    kind        TEXT NOT NULL CHECK (kind IN ('block', 'new'))
);
CREATE TABLE IF NOT EXISTS applicants (
    id          TEXT PRIMARY KEY REFERENCES cases(id),
    farmer_id   TEXT NOT NULL UNIQUE,
    status      TEXT NOT NULL CHECK (status IN ('open', 'withdrawn')),
    created_at  TEXT NOT NULL,
    created_by  TEXT NOT NULL REFERENCES officers(name),
    name        TEXT NOT NULL,
    short       TEXT NOT NULL,
    age         INTEGER NOT NULL CHECK (age BETWEEN 18 AND 100),
    phone       TEXT NOT NULL,
    address     TEXT,
    lot         TEXT,
    village     TEXT NOT NULL,
    district    TEXT,
    state       TEXT,
    village_km  REAL,
    geonameid   INTEGER,
    village_lat REAL,
    village_lon REAL,
    pin_lat     REAL,
    pin_lon     REAL,
    withdrawn_at  TEXT,
    withdrawn_by  TEXT REFERENCES officers(name),
    withdrawn_why TEXT,
    CHECK ((status = 'withdrawn') = (withdrawn_at IS NOT NULL))
);
CREATE TABLE IF NOT EXISTS applicant_log (
    seq         INTEGER PRIMARY KEY AUTOINCREMENT,
    applicant_id TEXT NOT NULL REFERENCES applicants(id),
    at          TEXT NOT NULL,
    by          TEXT NOT NULL REFERENCES officers(name),
    what        TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS phone_records (
    seq         INTEGER PRIMARY KEY AUTOINCREMENT,
    applicant_id TEXT NOT NULL REFERENCES applicants(id),
    source      TEXT NOT NULL CHECK (source IN ('upload', 'simulated')),
    file        TEXT,
    answers     TEXT NOT NULL,          -- JSON: the six survey answers and the top-up figures
    months      TEXT NOT NULL,          -- JSON: month-by-month top-ups
    extra       TEXT NOT NULL,          -- JSON: warnings and how a simulated record was drawn
    at          TEXT NOT NULL,
    by          TEXT NOT NULL REFERENCES officers(name)
);
CREATE TABLE IF NOT EXISTS fields (
    id          TEXT PRIMARY KEY,
    case_id     TEXT NOT NULL REFERENCES cases(id),
    status      TEXT NOT NULL CHECK (status IN ('current', 'adjusted', 'removed')),
    author      TEXT NOT NULL REFERENCES officers(name),
    saved_at    TEXT NOT NULL,
    first_saved_at TEXT NOT NULL,
    replaces    TEXT REFERENCES fields(id),
    source      TEXT NOT NULL,
    base        TEXT,                   -- the project outline it started from, if any
    area_ha     REAL NOT NULL CHECK (area_ha > 0),
    in_block    INTEGER CHECK (in_block IN (0, 1)),
    geometry    TEXT NOT NULL,          -- JSON: GeoJSON polygon
    planting    TEXT NOT NULL,          -- JSON: planting summary
    history     TEXT NOT NULL,          -- JSON: season-by-season planting record
    score       TEXT NOT NULL,          -- JSON: the field model's score and its drivers
    p_distress  REAL GENERATED ALWAYS AS (json_extract(score, '$.p_distress')) VIRTUAL,
    ended_at    TEXT,
    ended_by    TEXT REFERENCES officers(name),
    CHECK ((status = 'current') = (ended_at IS NULL))
);
CREATE TABLE IF NOT EXISTS block_scores (
    seq         INTEGER PRIMARY KEY AUTOINCREMENT,
    applicant_id TEXT NOT NULL REFERENCES applicants(id),
    scored_at   TEXT NOT NULL,
    scored_by   TEXT NOT NULL REFERENCES officers(name),
    lat         REAL NOT NULL,
    lon         REAL NOT NULL,
    main_field  TEXT REFERENCES fields(id),
    fields_at_score TEXT NOT NULL,      -- JSON: ids of the fields the block was placed from
    geometry    TEXT NOT NULL,          -- JSON: the 250 m square
    score       TEXT NOT NULL,          -- JSON
    planting    TEXT NOT NULL,          -- JSON
    history     TEXT NOT NULL,          -- JSON
    p_distress  REAL GENERATED ALWAYS AS (json_extract(score, '$.p_distress')) VIRTUAL
);
CREATE TABLE IF NOT EXISTS case_notes (
    id          TEXT PRIMARY KEY,
    case_id     TEXT NOT NULL REFERENCES cases(id),
    author      TEXT NOT NULL REFERENCES officers(name),
    text        TEXT NOT NULL CHECK (length(text) BETWEEN 1 AND 5000),
    saved_at    TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS decisions (
    id          TEXT PRIMARY KEY,
    case_id     TEXT NOT NULL REFERENCES cases(id),
    call        TEXT CHECK (call IN ('approve', 'decline', 'visit')),   -- NULL: the decision was cleared
    was         TEXT CHECK (was IN ('approve', 'decline', 'visit')),
    author      TEXT NOT NULL REFERENCES officers(name),
    at          TEXT NOT NULL,
    reason      TEXT,
    browser_date TEXT
);
CREATE TABLE IF NOT EXISTS monitor_calls (
    id          TEXT PRIMARY KEY,
    case_id     TEXT NOT NULL REFERENCES cases(id),
    author      TEXT NOT NULL REFERENCES officers(name),
    outcome     TEXT NOT NULL CHECK (outcome IN ('reached', 'no_answer')),
    tranche     TEXT CHECK (tranche IN ('hold', 'release')),
    note        TEXT NOT NULL DEFAULT '',
    at          TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS policy (
    id          INTEGER PRIMARY KEY CHECK (id = 1),
    approval    REAL NOT NULL CHECK (approval > 0 AND approval <= 1),
    phone       INTEGER NOT NULL CHECK (phone IN (0, 1)),
    tranche     INTEGER NOT NULL CHECK (tranche IN (1, 2, 3)),
    at          TEXT,
    by          TEXT REFERENCES officers(name),
    book_approval REAL,
    book_phone  INTEGER CHECK (book_phone IN (0, 1)),
    book_from   TEXT
);
CREATE TABLE IF NOT EXISTS policy_changes (
    seq         INTEGER PRIMARY KEY AUTOINCREMENT,
    at          TEXT NOT NULL,
    by          TEXT NOT NULL REFERENCES officers(name),
    what        TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_fields_case ON fields(case_id);
CREATE INDEX IF NOT EXISTS ix_notes_case ON case_notes(case_id);
CREATE INDEX IF NOT EXISTS ix_decisions_case ON decisions(case_id);
CREATE INDEX IF NOT EXISTS ix_monitor_case ON monitor_calls(case_id);
CREATE INDEX IF NOT EXISTS ix_log_applicant ON applicant_log(applicant_id);
"""

LEGACY = ("case_notes.json", "officer_calls.json", "monitor_calls.json", "policy.json", "case_outlines.json",
          "new_applicants.json")


def _j(v) -> str:
    return json.dumps(v, ensure_ascii=False, default=lambda o: o.item() if hasattr(o, "item") else str(o))


def _open(path: Path) -> sqlite3.Connection:
    db = sqlite3.connect(str(path), timeout=10, isolation_level=None)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    return db


def connect() -> sqlite3.Connection:
    """A connection to the database, made (and filled from the old JSON files, if any) on first use."""
    path = Path(DB_FILE)
    key = str(path.resolve())
    if key not in _READY:
        with _READY_LOCK:
            if key not in _READY:
                path.parent.mkdir(parents=True, exist_ok=True)
                fresh = not path.exists()
                db = _open(path)
                try:
                    db.executescript(SCHEMA)
                    if fresh:
                        _import_legacy(db, path.parent)
                except BaseException:
                    db.close()
                    if fresh:          # a failed import leaves no half-made database: the next start tries again
                        path.unlink(missing_ok=True)
                    raise
                db.close()
                _READY.add(key)
    return _open(path)


@contextmanager
def tx():
    """One write transaction: everything in the block is saved together or not at all."""
    db = connect()
    try:
        db.execute("BEGIN IMMEDIATE")
        yield db
        db.execute("COMMIT")
    except BaseException:
        db.execute("ROLLBACK")
        raise
    finally:
        db.close()


def _rows(sql: str, args=()) -> list:
    db = connect()
    try:
        return db.execute(sql, args).fetchall()
    finally:
        db.close()


def _officer(db, name) -> None:
    if name:
        db.execute("INSERT OR IGNORE INTO officers(name) VALUES (?)", (name,))


def _case(db, cid: str) -> None:
    db.execute("INSERT OR IGNORE INTO cases(id, kind) VALUES (?, ?)", (cid, "new" if cid.startswith("new_") else "block"))


# ---------- case notes ----------

def notes(case: str | None = None) -> list:
    q = "SELECT id, case_id, author, text, saved_at FROM case_notes" + (" WHERE case_id = ?" if case else "")
    return [{"id": r["id"], "plot": r["case_id"], "author": r["author"], "text": r["text"], "saved_at": r["saved_at"]}
            for r in _rows(q + " ORDER BY rowid", (case,) if case else ())]


def _add_note(db, n: dict) -> None:
    _case(db, n["plot"]); _officer(db, n["author"])
    db.execute("INSERT INTO case_notes(id, case_id, author, text, saved_at) VALUES (?,?,?,?,?)",
               (n["id"], n["plot"], n["author"], n["text"], n["saved_at"]))


def add_note(n: dict) -> None:
    with tx() as db:
        _add_note(db, n)


# ---------- decisions ----------

def decisions(case: str | None = None) -> list:
    q = "SELECT * FROM decisions" + (" WHERE case_id = ?" if case else "") + " ORDER BY rowid"
    out = []
    for r in _rows(q, (case,) if case else ()):
        e = {"id": r["id"], "plot": r["case_id"], "call": r["call"], "author": r["author"], "at": r["at"]}
        if r["reason"]:
            e["reason"] = r["reason"]
        if r["browser_date"]:
            e["browser_date"] = r["browser_date"]
        e["was"] = r["was"]
        out.append(e)
    return out


def _add_decision(db, e: dict) -> None:
    _case(db, e["plot"]); _officer(db, e["author"])
    db.execute("INSERT INTO decisions(id, case_id, call, was, author, at, reason, browser_date) VALUES (?,?,?,?,?,?,?,?)",
               (e["id"], e["plot"], e["call"], e.get("was"), e["author"], e["at"], e.get("reason"), e.get("browser_date")))


def add_decision(e: dict) -> None:
    with tx() as db:
        _add_decision(db, e)


# ---------- the Monitor desk's calls ----------

def monitor_calls(case: str | None = None) -> list:
    q = "SELECT * FROM monitor_calls" + (" WHERE case_id = ?" if case else "") + " ORDER BY rowid"
    return [{"id": r["id"], "plot": r["case_id"], "author": r["author"], "outcome": r["outcome"],
             "tranche": r["tranche"], "note": r["note"], "at": r["at"]} for r in _rows(q, (case,) if case else ())]


def _add_monitor_call(db, e: dict) -> None:
    _case(db, e["plot"]); _officer(db, e["author"])
    db.execute("INSERT INTO monitor_calls(id, case_id, author, outcome, tranche, note, at) VALUES (?,?,?,?,?,?,?)",
               (e["id"], e["plot"], e["author"], e["outcome"], e["tranche"], e.get("note") or "", e["at"]))


def add_monitor_call(e: dict) -> None:
    with tx() as db:
        _add_monitor_call(db, e)


# ---------- the lending policy ----------

def policy() -> dict:
    """The stored policy ({} when none was ever set): approval, phone, tranche, at, by, season_book, log."""
    db = connect()
    try:
        r = db.execute("SELECT * FROM policy WHERE id = 1").fetchone()
        log = [{"at": x["at"], "by": x["by"], "what": x["what"]}
               for x in db.execute("SELECT at, by, what FROM policy_changes ORDER BY seq")]
    finally:
        db.close()
    if r is None:
        return {"log": log} if log else {}
    out = {"approval": r["approval"], "phone": bool(r["phone"]), "tranche": r["tranche"], "at": r["at"], "by": r["by"]}
    if r["book_approval"] is not None:
        out["season_book"] = {"approval": r["book_approval"], "phone": bool(r["book_phone"]), "from": r["book_from"]}
    return {**out, "log": log}


def _save_policy(db, P: dict, change: dict | None) -> None:
    _officer(db, P.get("by"))
    b = P.get("season_book") or {}
    db.execute("INSERT OR REPLACE INTO policy(id, approval, phone, tranche, at, by, book_approval, book_phone, book_from) "
               "VALUES (1,?,?,?,?,?,?,?,?)",
               (P["approval"], int(bool(P["phone"])), P["tranche"], P.get("at"), P.get("by"), b.get("approval"),
                None if "phone" not in b else int(bool(b["phone"])), b.get("from")))
    if change:
        _officer(db, change["by"])
        db.execute("INSERT INTO policy_changes(at, by, what) VALUES (?,?,?)", (change["at"], change["by"], change["what"]))


def save_policy(P: dict, change: dict | None) -> None:
    """Write the policy now in force and, if given, one line of its change log."""
    with tx() as db:
        _save_policy(db, P, change)


# ---------- fields saved to a case ----------

def _field(r) -> dict:
    out = {"id": r["id"], "plot": r["case_id"], "status": r["status"], "author": r["author"], "saved_at": r["saved_at"],
           "first_saved_at": r["first_saved_at"], "replaces": r["replaces"], "source": r["source"], "base": r["base"],
           "geometry": json.loads(r["geometry"]), "area_ha": r["area_ha"],
           "in_block": None if r["in_block"] is None else bool(r["in_block"]),
           "planting": json.loads(r["planting"]), "history": json.loads(r["history"]), "score": json.loads(r["score"])}
    if r["ended_at"] is not None:
        out.update(ended_at=r["ended_at"], ended_by=r["ended_by"])
    return out


def fields(case: str | None = None) -> list:
    """Fields in the order they were saved (a case's own, or every case's)."""
    q = "SELECT * FROM fields" + (" WHERE case_id = ?" if case else "") + " ORDER BY rowid"
    return [_field(r) for r in _rows(q, (case,) if case else ())]


def _add_field(db, rec: dict) -> None:
    _case(db, rec["plot"]); _officer(db, rec["author"]); _officer(db, rec.get("ended_by"))
    ib = rec.get("in_block")
    db.execute("INSERT INTO fields(id, case_id, status, author, saved_at, first_saved_at, replaces, source, base, area_ha, "
               "in_block, geometry, planting, history, score, ended_at, ended_by) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
               (rec["id"], rec["plot"], rec["status"], rec["author"], rec["saved_at"], rec["first_saved_at"],
                rec.get("replaces"), rec["source"], rec.get("base"), rec["area_ha"], None if ib is None else int(bool(ib)),
                _j(rec["geometry"]), _j(rec["planting"]), _j(rec["history"]), _j(rec["score"]), rec.get("ended_at"),
                rec.get("ended_by")))


def save_field(rec: dict, replaces: str | None = None) -> None:
    """Save a field; the field it adjusts (if any) is marked adjusted in the same transaction."""
    with tx() as db:
        if replaces:
            _end_field(db, replaces, "adjusted", rec["saved_at"], rec["author"])
        _add_field(db, rec)


def _end_field(db, fid: str, status: str, at: str, by: str) -> int:
    _officer(db, by)
    return db.execute("UPDATE fields SET status = ?, ended_at = ?, ended_by = ? WHERE id = ? AND status = 'current'",
                      (status, at, by, fid)).rowcount


def end_field(fid: str, status: str, at: str, by: str) -> bool:
    with tx() as db:
        return _end_field(db, fid, status, at, by) == 1


def fields_stamp() -> tuple:
    """Changes whenever a field is saved, adjusted or removed (for caches built from the saved fields)."""
    return tuple(_rows("SELECT count(*), max(saved_at), max(ended_at) FROM fields")[0])


# ---------- new applicants ----------

_APP_COLS = ("id", "farmer_id", "status", "created_at", "created_by", "name", "short", "age", "phone", "address", "lot")


def applicants() -> list:
    """Every new applicant as one record (details, latest phone record, latest block score, log), in id order."""
    db = connect()
    try:
        apps = db.execute("SELECT * FROM applicants ORDER BY id").fetchall()
        logs, phones, blocks = {}, {}, {}
        for x in db.execute("SELECT * FROM applicant_log ORDER BY seq"):
            logs.setdefault(x["applicant_id"], []).append({"at": x["at"], "by": x["by"], "what": x["what"]})
        for x in db.execute("SELECT * FROM phone_records ORDER BY seq"):
            phones[x["applicant_id"]] = {"source": x["source"], "file": x["file"], "answers": json.loads(x["answers"]),
                                         "months": json.loads(x["months"]), **json.loads(x["extra"]),
                                         "at": x["at"], "by": x["by"]}
        for x in db.execute("SELECT * FROM block_scores ORDER BY seq"):
            blocks[x["applicant_id"]] = {"lat": x["lat"], "lon": x["lon"], "geometry": json.loads(x["geometry"]),
                                         "main_field": x["main_field"], "scored_at": x["scored_at"],
                                         "scored_by": x["scored_by"], "score": json.loads(x["score"]),
                                         "planting": json.loads(x["planting"]), "history": json.loads(x["history"]),
                                         "fields_at_score": json.loads(x["fields_at_score"])}
    finally:
        db.close()
    out = []
    for a in apps:
        v = {"village": a["village"]}
        if a["district"] is not None:
            v["district"] = a["district"]
        v.update(state=a["state"], km=a["village_km"], geonameid=a["geonameid"], lat=a["village_lat"], lon=a["village_lon"])
        rec = {k: a[k] for k in _APP_COLS} | {
            "village": v, "pin": None if a["pin_lat"] is None else {"lat": a["pin_lat"], "lon": a["pin_lon"]},
            "phone_data": phones.get(a["id"]), "block": blocks.get(a["id"]), "log": logs.get(a["id"], [])}
        if a["status"] == "withdrawn":
            rec.update(withdrawn_at=a["withdrawn_at"], withdrawn_by=a["withdrawn_by"], withdrawn_why=a["withdrawn_why"])
        out.append(rec)
    return out


def _save_applicant(db, rec: dict) -> None:
    aid = rec["id"]
    _case(db, aid)
    for k in ("created_by", "withdrawn_by"):
        _officer(db, rec.get(k))
    v, pin = rec.get("village") or {}, rec.get("pin") or {}
    vals = [rec[k] for k in _APP_COLS] + [v.get("village"), v.get("district"), v.get("state"), v.get("km"),
                                           v.get("geonameid"), v.get("lat"), v.get("lon"), pin.get("lat"), pin.get("lon"),
                                           rec.get("withdrawn_at"), rec.get("withdrawn_by"), rec.get("withdrawn_why")]
    cols = list(_APP_COLS) + ["village", "district", "state", "village_km", "geonameid", "village_lat", "village_lon",
                              "pin_lat", "pin_lon", "withdrawn_at", "withdrawn_by", "withdrawn_why"]
    db.execute(f"INSERT INTO applicants({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))}) "
               f"ON CONFLICT(id) DO UPDATE SET {', '.join(f'{c} = excluded.{c}' for c in cols[1:])}", vals)
    # the log, phone records and block scores are added to, never rewritten: write only what is new
    n = db.execute("SELECT count(*) FROM applicant_log WHERE applicant_id = ?", (aid,)).fetchone()[0]
    for e in (rec.get("log") or [])[n:]:
        _officer(db, e["by"])
        db.execute("INSERT INTO applicant_log(applicant_id, at, by, what) VALUES (?,?,?,?)", (aid, e["at"], e["by"], e["what"]))
    p = rec.get("phone_data")
    last = db.execute("SELECT at FROM phone_records WHERE applicant_id = ? ORDER BY seq DESC LIMIT 1", (aid,)).fetchone()
    if p and (last is None or last["at"] != p["at"]):
        _officer(db, p["by"])
        extra = {k: x for k, x in p.items() if k not in ("source", "file", "answers", "months", "at", "by")}
        db.execute("INSERT INTO phone_records(applicant_id, source, file, answers, months, extra, at, by) "
                   "VALUES (?,?,?,?,?,?,?,?)", (aid, p["source"], p.get("file"), _j(p.get("answers") or {}),
                                                _j(p.get("months") or []), _j(extra), p["at"], p["by"]))
    b = rec.get("block")
    last = db.execute("SELECT scored_at FROM block_scores WHERE applicant_id = ? ORDER BY seq DESC LIMIT 1",
                      (aid,)).fetchone()
    if b and (last is None or last["scored_at"] != b["scored_at"]):
        _officer(db, b["scored_by"])
        db.execute("INSERT INTO block_scores(applicant_id, scored_at, scored_by, lat, lon, main_field, fields_at_score, "
                   "geometry, score, planting, history) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                   (aid, b["scored_at"], b["scored_by"], b["lat"], b["lon"], b.get("main_field"),
                    _j(b.get("fields_at_score") or []), _j(b["geometry"]), _j(b["score"]), _j(b["planting"]),
                    _j(b.get("history") or [])))


def save_applicant(rec: dict) -> None:
    """Write one applicant's record as it now stands (new log lines, phone record or block score are added)."""
    with tx() as db:
        _save_applicant(db, rec)


# ---------- the one-off import of the JSON files ----------

def _import_legacy(db, folder: Path) -> None:
    files = {n: folder / n for n in LEGACY if (folder / n).exists()}
    if not files:
        return
    load = lambda n: json.loads(files[n].read_text()) if n in files else None
    old_status = {"replaced": "adjusted", "deleted": "removed"}   # one outline per case, 2026-11-22 morning
    db.execute("BEGIN IMMEDIATE")
    try:
        for n in load("case_notes.json") or []:
            _add_note(db, n)
        for e in load("officer_calls.json") or []:
            _add_decision(db, e)
        for e in load("monitor_calls.json") or []:
            _add_monitor_call(db, e)
        P = load("policy.json")
        if P:
            _save_policy(db, {**P, "approval": P.get("approval", 0.9), "phone": P.get("phone", True),
                              "tranche": P.get("tranche", 1)}, None)
            for c in P.get("log") or []:
                _officer(db, c["by"])
                db.execute("INSERT INTO policy_changes(at, by, what) VALUES (?,?,?)", (c["at"], c["by"], c["what"]))
        for r in load("case_outlines.json") or []:
            r.setdefault("first_saved_at", r["saved_at"])
            r.setdefault("replaces", None)
            r.setdefault("base", None)
            r["status"] = old_status.get(r["status"], r["status"])
            _add_field(db, r)
        for a in load("new_applicants.json") or []:
            _save_applicant(db, a)
        db.execute("COMMIT")
    except BaseException:
        db.execute("ROLLBACK")
        raise
    for f in files.values():
        f.rename(f.with_name(f.name + ".imported"))
