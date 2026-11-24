"""New applicants (2026-11-22): a loan officer brings in a farmer who is not among the 584.

The officer enters who they are (name, age, phone number and their village, picked from the GeoNames list or found
from a GPS pin), saves their fields on the plot check (the same tools as a case: pick one of the project's outlines,
adjust it or draw one; canopy.reports.api, /api/plots/new_XXXX/outlines), adds their phone record (a filled-in phone
sheet, or a simulated one for testing) and scores them:

  - each field with the field model, as for a case's officer's fields (canopy.reports.outline_scoring);
  - the applicant's block, the 250 m square centred on their largest field, with the served block model
    (canopy.reports.block_scoring), on radar pulled from Earth Engine up to the served archive's end (no 2026 labels,
    E4 stays sealed);
  - the phone push and the decision are worked out on the page, the same arithmetic as a case (web/phone.js), so they
    follow the lender's decline policy and the phone setting.

A new applicant is kept apart from the 584: not in the Portfolio's counts, ranks, back-tests, Insights or the full
table. The page says where their score would fall among the 584 ("would rank 37 of 584"); the 584 do not move.

Stored beside the case notes (data/notes/new_applicants.json, git-ignored): names, ages and phone numbers an officer
typed. Nothing here is sent to the second opinion. A withdrawn applicant is kept in the file with who and when.
Phone data: the uploaded sheet is the officer's; "Simulate" copies the answers and top-ups of one simulated farmer,
picked at random, and is labelled as simulated.
"""

import base64
import hashlib
import io
import json
import re
import unicodedata
import threading
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
from fastapi import APIRouter, HTTPException
from fastapi.responses import Response

router = APIRouter()

APPLICANTS_FILE = Path("data/notes/new_applicants.json")
_LOCK = threading.Lock()
ID_RE = re.compile(r"^new_\d{4}$")
PHONE_NO_RE = re.compile(r"^\+?[0-9(][0-9 \-().]*$")   # what may be typed; the digits are counted separately
AGE_MIN, AGE_MAX = 18, 100
MAX_SHEET_BYTES = 1_000_000
MAX_MONTHS = 36
SIM_SALT = "canopy-new-phone-v1"

SURVEY = ("smartphone", "phone_use_frequency", "phone_activity_breadth", "data_topup_frequency",
          "mobile_money_account", "digital_payment")
NEEDS_SMARTPHONE = ("phone_activity_breadth", "data_topup_frequency", "mobile_money_account")
RANGE = {"smartphone": (0, 1), "phone_use_frequency": (0, 4), "phone_activity_breadth": (0, 8),
         "data_topup_frequency": (0, 4), "mobile_money_account": (0, 1), "digital_payment": (0, 1),
         "sim_tenure_months": (0, 600), "topup_value_rm_month": (0, 2000), "topups_per_month": (0, 100),
         "topup_median_rm": (0, 500), "harvest_topup_ratio": (0, 50), "peak_month_topup_rm": (0, 5000),
         "low_balance_days_90d": (0, 90), "days_since_last_topup": (0, 3650)}
PATRONYMIC = re.compile(r"\s+(bin|binti|a/l|a/p|s/o|d/o)\s+", re.I)


def _A():
    from canopy.reports import api
    return api


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _read() -> list:
    return json.loads(APPLICANTS_FILE.read_text()) if APPLICANTS_FILE.exists() else []


def _write(rows: list) -> None:
    APPLICANTS_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = APPLICANTS_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(rows, indent=1, ensure_ascii=False,
                              default=lambda o: o.item() if hasattr(o, "item") else str(o)))
    tmp.replace(APPLICANTS_FILE)


def _find(rows: list, aid: str) -> dict:
    rec = next((r for r in rows if r["id"] == aid), None) if ID_RE.match(aid) else None
    if rec is None:
        raise HTTPException(404, "No such applicant.")
    return rec


def is_new(name: str) -> bool:
    return bool(ID_RE.match(name or ""))


def short_name(name: str) -> str:
    """What the page calls them in a sentence: the given name before bin / binti / a/l / a/p, else the full name."""
    parts = PATRONYMIC.split(name, maxsplit=1)
    return parts[0] if len(parts) > 1 else name


_VILLAGES = {}


def _villages() -> pd.DataFrame:
    if "df" not in _VILLAGES:
        from canopy.mobile.people import read_villages
        _VILLAGES["df"] = read_villages(_A().VILLAGES)
    return _VILLAGES["df"]


def _place(body: dict) -> tuple:
    """(village, pin) from a village picked on the list or a GPS pin. A pin gives its nearest village."""
    from canopy.mobile.people import nearest_village
    V = _villages()
    pin = body.get("pin")
    if pin:
        try:
            lat, lon = float(pin["lat"]), float(pin["lon"])
        except (TypeError, ValueError, KeyError):
            raise HTTPException(422, "Couldn't read the GPS pin. Enter it as latitude, longitude, e.g. 6.1234, 100.3456.")
        x0, y0, x1, y1 = _A()._mada_extent()
        if not (x0 <= lon <= x1 and y0 <= lat <= y1):
            raise HTTPException(422, "That pin is outside the MADA area this prototype covers.")
        v = nearest_village(lat, lon, V)
        r = V[V["geonameid"] == v["geonameid"]].iloc[0]
        return {**v, "lat": float(r["lat"]), "lon": float(r["lon"])}, {"lat": round(lat, 6), "lon": round(lon, 6)}
    try:
        gid = int(body.get("village_id"))
    except (TypeError, ValueError):
        raise HTTPException(422, "Click the map where their fields are, or pick their village from the list.")
    m = V[V["geonameid"] == gid]
    if m.empty:
        raise HTTPException(422, "That village isn't on the list.")
    r = m.iloc[0]
    return {"village": r["name"], "district": r["district"], "state": r["state"], "km": 0.0, "geonameid": gid,
            "lat": float(r["lat"]), "lon": float(r["lon"])}, None


def _details(body: dict) -> dict:
    # invisible format and control characters (bidi overrides, zero-width) are dropped (pre-UAT 25 Nov)
    raw = "".join(c for c in str(body.get("name") or "") if unicodedata.category(c) not in ("Cf", "Cc") or c in "\t\n")
    name = " ".join(raw.split())
    if not 2 <= len(name) <= 80:
        raise HTTPException(422, "Enter the applicant's full name (2 to 80 characters).")
    if not any(c.isalpha() for c in name):
        raise HTTPException(422, "The name needs letters, not only numbers or symbols.")
    try:
        age = int(body.get("age"))
    except (TypeError, ValueError):
        raise HTTPException(422, "Enter the applicant's age in years.")
    if not AGE_MIN <= age <= AGE_MAX:
        raise HTTPException(422, f"Age must be between {AGE_MIN} and {AGE_MAX}.")
    phone_no = " ".join(str(body.get("phone") or "").split())
    digits = re.sub(r"\D", "", phone_no)
    if not PHONE_NO_RE.match(phone_no) or not 9 <= len(digits) <= 12 or len(set(digits)) < 3:
        raise HTTPException(422, "Enter a Malaysian phone number, e.g. 012-345 6789 or +60 12-345 6789.")
    if not (digits.startswith("0") or digits.startswith("60")):
        raise HTTPException(422, "Start the number with 0 or +60, e.g. 012-345 6789.")
    address = " ".join(str(body.get("address") or "").split())
    if len(address) > 200:
        raise HTTPException(422, "Keep the address under 200 characters.")
    lot = " ".join(str(body.get("lot") or "").split())
    if len(lot) > 80:
        raise HTTPException(422, "Keep the land title lot number under 80 characters.")
    village, pin = _place(body)
    return {"name": name, "short": short_name(name), "age": age, "phone": phone_no, "address": address or None,
            "lot": lot or None, "village": village, "pin": pin}


def applicant_ctx(aid: str) -> dict:
    """What saving a field to a new applicant needs: no block held back, the served archive end, their square."""
    from shapely.geometry import shape
    from canopy.reports.block_scoring import _setup as block_setup
    rec = _find(_read(), aid)
    if rec["status"] != "open":
        raise HTTPException(409, "This applicant was withdrawn.")
    try:
        end = block_setup()["cal"]["cutoff"]
    except FileNotFoundError as exc:
        raise HTTPException(503, str(exc))
    b = rec.get("block")
    return {"route": "auto", "archive_end": end, "square": shape(b["geometry"]) if b else None}


def _summary(rec: dict) -> dict:
    A = _A()
    of = A.officer_fields(rec["id"])
    b = rec.get("block")
    v = rec["village"]
    if v and "district" not in v:   # saved before districts were kept (2026-11-24)
        m = _villages()[_villages()["geonameid"] == v.get("geonameid")]
        v = {**v, "district": m.iloc[0]["district"] if len(m) else ""}
    return {k: rec[k] for k in ("id", "farmer_id", "name", "short", "age", "pin", "created_at", "created_by",
                                 "status")} | {"village": v,
        "farm": of["farm"], "phone_source": (rec.get("phone_data") or {}).get("source"),
        "phone_answers": (rec.get("phone_data") or {}).get("answers"),
        "block": None if not b else {"lat": b["lat"], "lon": b["lon"], "p_distress": b["score"]["p_distress"],
                                     "route": b["score"]["route"],
                                     "route_reasons": b["score"]["route_reasons"], "scored_at": b["scored_at"]},
        "stale": _stale(rec, of)}


def _stale(rec: dict, of: dict = None) -> bool:
    """The fields changed since the block was scored."""
    b = rec.get("block")
    if not b:
        return False
    of = of or _A().officer_fields(rec["id"])
    return sorted(f["id"] for f in of["fields"]) != sorted(b.get("fields_at_score", []))


def _block_radar(b: dict) -> tuple:
    """The block's radar readings, as a case's radar chart takes them (the series pulled when it was scored, cached)."""
    from shapely.geometry import shape
    from canopy.data.drawn_plot import DRAWN_DIR, outline_key
    path = DRAWN_DIR / f"{outline_key(shape(b['geometry']))}_{b['score']['cutoff']}.parquet"
    if not path.exists():
        return [], None
    ts = pd.read_parquet(path).sort_values("date", kind="stable")   # by date, not grouped by orbit (pre-UAT 2026-11-25)
    return [{"date": d.strftime("%Y-%m-%d"), "vh": round(float(vh), 3), "orbit": f"{op}_{ro}"}
            for d, vh, op, ro in zip(ts["date"], ts["VH"], ts["orbit_pass"], ts["relative_orbit"])], ts


def _full(rec: dict) -> dict:
    A = _A()
    of = A.officer_fields(rec["id"])
    out = dict(rec)
    out.update(fields=of["fields"], past=of["past"], farm=of["farm"], stale=_stale(rec, of))
    b = rec.get("block")
    if b:
        out["radar"], ts = _block_radar(b)
        if "events" not in b["score"] and ts is not None:   # scored before plantings were kept: worked out, not written
            from canopy.reports.block_scoring import block_events
            out["block"] = b = {**b, "score": {**b["score"], "events": block_events(ts)}}
    if b and b["score"]["p_distress"] is not None:
        df = A._portfolio_frame()
        p = df.loc[df["route"] == "auto", "p_distress"].astype(float)
        out["block"] = {**b, "sat_rank_if_added": int((p > b["score"]["p_distress"]).sum()) + 1, "n_scored": int(len(p))}
    return out


def book_rows(approval: float, phone: bool) -> list:
    """One row per open applicant for the full table's New applicants sheet, decided by the same rule as the page
    (canopy.reports.decide): their satellite log-odds plus their phone push, placed among the scored blocks as they
    stand under this policy. The 584 do not move."""
    from canopy.reports import decide as D
    A = _A()
    P = A.portfolio()
    port = pd.DataFrame(P["plots"])
    M, shift = None, None
    if A.MOBILE_WEIGHTS.exists() and A.MOBILE_APPLICANTS.exists():
        M = A.mobile()
        if phone:
            shift = D.phone_shift(pd.DataFrame.from_dict(M["applicants"], orient="index"), M, M["score_sd"])
    d = D.decide(port, shift, approval)
    combined = d.loc[d["route"] == "auto", "combined"].to_numpy()
    n = len(combined)
    n_decline = n - int(round(n * approval))
    rows = []
    for rec in sorted(_read(), key=lambda r: r["id"]):
        if rec["status"] != "open":
            continue
        of, b = A.officer_fields(rec["id"]), rec.get("block")
        ans = (rec.get("phone_data") or {}).get("answers")
        row = {"rec": rec, "farm": of["farm"], "stale": _stale(rec, of), "rank": None, "band": None,
               "decision": "Not scored yet", "push": None}
        if b and b["score"]["p_distress"] is None:
            row["decision"] = "Held back"
        elif b:
            push = 0.0
            if shift is not None and ans:
                push = float(D.phone_shift(pd.DataFrame([ans], dtype=float), M, M["score_sd"]).iloc[0])
            L = float(D.logit(b["score"]["p_distress"])) + push
            rank = int((combined > L).sum()) + 1
            row.update(rank=rank, n=n, band=A._book_band(rank, n), push=round(push, 4) if shift is not None and ans else None,
                       decision="Decline" if rank <= n_decline else "Approve")
        rows.append(row)
    return rows


# ---------- details ----------

@router.get("/api/villages")
def villages():
    V = _villages()
    return {"credit": "Village names: GeoNames (geonames.org), CC BY 4.0",
            "villages": [{"id": int(r.geonameid), "name": r.name, "state": r.state, "lat": float(r.lat), "lon": float(r.lon)}
                         for r in V.sort_values("name").itertuples()]}


@router.post("/api/ic-scan")
def ic_scan(body: dict):
    """body: data (a photo of the IC, base64). Read on this Mac and not kept (canopy.reports.ic_scan): returns the
    name, date of birth, age, the address (where they live), and the IC number's last four digits only."""
    from canopy.reports.ic_scan import ScanError, scan
    try:
        image = base64.b64decode(str(body.get("data") or ""), validate=True)
    except Exception:
        raise HTTPException(422, "Couldn't read the photo. Try again.")
    try:
        return scan(image)
    except ScanError as exc:
        raise HTTPException(422, str(exc))


@router.get("/api/applicants")
def list_applicants():
    rows = sorted(_read(), key=lambda r: r["created_at"], reverse=True)
    gone = [r for r in rows if r["status"] != "open"]
    # the withdrawn ones are listed too (pre-UAT 25 Nov: they vanished, so nobody could find them again)
    return {"applicants": [_summary(r) for r in rows if r["status"] == "open"], "withdrawn": len(gone),
            "withdrawn_list": [{**_summary(r), "withdrawn_at": r.get("withdrawn_at"), "withdrawn_by": r.get("withdrawn_by"),
                                "withdrawn_why": r.get("withdrawn_why")} for r in gone]}


def _norm_name(s: str) -> str:
    return " ".join(str(s or "").lower().split())


def _digits(s: str) -> str:
    return "".join(ch for ch in str(s or "") if ch.isdigit())[-9:]


def _duplicate(d: dict, rows: list) -> str | None:
    """Who this applicant may already be (pre-UAT 2026-11-25: the same person could be added twice): an open applicant
    with the same name and age or the same phone number, or one of the book's farmers with the same name and age."""
    for r in rows:
        if r["status"] != "open":
            continue
        if (_norm_name(r["name"]) == _norm_name(d["name"]) and r["age"] == d["age"]) or \
                (_digits(d["phone"]) and _digits(r["phone"]) == _digits(d["phone"])):
            return f"{r['name']} ({r['age']}) already applied as {r['id']}, added {r['created_at'][:10]} by {r['created_by']}."
    try:
        book = _A().people_api()["blocks"]
    except HTTPException:
        book = {}
    for b, p in book.items():
        if _norm_name(p["name"]) == _norm_name(d["name"]) and p["age"] == d["age"]:
            return f"A farmer named {p['name']} ({p['age']}) is already on the book (block {b})."
    return None


@router.post("/api/applicants")
def create_applicant(body: dict):
    """body: the details; confirm_duplicate: true to add someone who looks like an existing applicant or farmer."""
    author = _A()._officer(body.get("author"))
    d = _details(body)
    with _LOCK:
        rows = _read()
        dup = _duplicate(d, rows)
        if dup and not body.get("confirm_duplicate"):
            raise HTTPException(409, {"duplicate": dup})
        k = max((int(r["id"][4:]) for r in rows), default=0) + 1
        now = _now()
        rec = {"id": f"new_{k:04d}", "farmer_id": f"NEW-{k:04d}", "status": "open", "created_at": now,
               "created_by": author, **d, "phone_data": None, "block": None,
               "log": [{"at": now, "by": author, "what": "Applicant added" + (
                   " (details read from their IC; the photo and IC number were not kept)" if body.get("from_ic") else "")}]}
        rows.append(rec)
        _write(rows)
    return _full(rec)


@router.get("/api/applicants/{aid}")
def get_applicant(aid: str):
    return _full(_find(_read(), aid))


@router.patch("/api/applicants/{aid}")
def edit_applicant(aid: str, body: dict):
    author = _A()._officer(body.get("author"))
    d = _details(body)
    with _LOCK:
        rows = _read()
        rec = _find(rows, aid)
        if rec["status"] != "open":
            raise HTTPException(409, "This applicant was withdrawn, so their details can't be changed.")
        changed = [k for k in ("name", "age", "phone", "address", "lot", "village", "pin") if rec.get(k) != d[k]]
        if changed:
            rec.update(d)
            rec["log"].append({"at": _now(), "by": author, "what": "Details changed: " + ", ".join(changed)})
            _write(rows)
    return _full(rec)


@router.delete("/api/applicants/{aid}")
def withdraw_applicant(aid: str, author: str, reason: str = ""):
    author = _A()._officer(author)
    why = " ".join(str(reason or "").split())[:300]
    with _LOCK:
        rows = _read()
        rec = _find(rows, aid)
        if rec["status"] != "open":
            raise HTTPException(409, "Already withdrawn.")
        rec.update(status="withdrawn", withdrawn_at=_now(), withdrawn_by=author, withdrawn_why=why or None)
        rec["log"].append({"at": rec["withdrawn_at"], "by": author, "what": f"Withdrawn: {why}" if why else "Withdrawn"})
        _write(rows)
    return {"withdrawn": aid}


# ---------- phone record ----------

class PhoneSheetError(ValueError):
    def __init__(self, problems):
        super().__init__("; ".join(problems))
        self.problems = problems


def _labels() -> dict:
    return _A().PHONE_LABELS


CONSENT_ROW = "Written consent obtained (Yes/No)"


def phone_template(rec: dict | None = None) -> bytes:
    """The phone sheet to fill in: one row per factor, the applicant's answer in column C. The same layout as the
    phone record a case downloads, so either can be uploaded. From an applicant's page it comes with their name and
    Farmer ID filled in; the "Applicant" sheet also records the officer, the date and the applicant's consent
    (pre-UAT 25 Nov: the sheet had nowhere for who it belongs to)."""
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill

    wb = Workbook()
    who = wb.active
    who.title = "Applicant"
    for row in (["Detail", "Value"], ["Name", rec["name"] if rec else None],
                ["Farmer ID", rec["farmer_id"] if rec else None], ["Officer", None], ["Date", None],
                [CONSENT_ROW, None]):
        who.append(row)
    ws = wb.create_sheet("Factors", 0)
    ws.append(["Factor", "Source", "Applicant", "Allowed answers"])
    fill = PatternFill("solid", fgColor="FFF4CC")
    for f, (label, opts) in _labels().items():
        lo, hi = RANGE[f]
        if opts:
            allowed = ", ".join(f"{i} = {o}" for i, o in enumerate(opts)) + " (the number or the words)"
        elif f in SURVEY:
            allowed = f"a whole number, {lo} to {hi}"
        else:
            allowed = f"a number, {lo:g} to {hi:g}; leave blank if there is no prepaid history"
        ws.append([label, "Survey (Findex 2024 questions)" if f in SURVEY else "Prepaid history, last 12 months",
                   None, allowed])
        ws.cell(ws.max_row, 3).fill = fill
    tu = wb.create_sheet("Top-ups")
    tu.append(["Month", "Top-ups", "RM", "Harvest month"])
    notes = wb.create_sheet("Notes")
    for line in (["Project Canopy: phone sheet for a new applicant"],
                 ["Factors", "Fill in column C (Applicant) for every row. The six survey answers are required."],
                 ["Prepaid history", "From the applicant's prepaid records, last 12 months. Leave blank if they have none: "
                                     "a blank counts as typical (no push on the score)."],
                 ["Top-ups", "Optional: one row per month (Month as 2026-05, Top-ups, RM). Shown on the page only."],
                 ["No smartphone", "With no smartphone, phone data does not change the score (satellite score only)."],
                 ["Consent", "Collect phone data only with the applicant's written consent."]):
        notes.append(line)
    for r in range(2, 7):
        who.cell(r, 2).fill = fill
    for sheet in (ws, who, tu, notes):
        for c in sheet[1]:
            c.font = Font(bold=True)
        for col in sheet.columns:
            sheet.column_dimensions[col[0].column_letter].width = min(70, max(12, max(len(str(c.value or "")) for c in col) + 2))
    ws.freeze_panes = "A2"
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _number(v, label, opts, row, problems):
    if isinstance(v, bool):
        return int(v)
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip()
    low = [o.lower() for o in (opts or [])]
    if s.lower() in low:
        return low.index(s.lower())
    try:
        return float(s.replace(",", "").replace("RM", "").replace("rm", "").strip())
    except ValueError:
        problems.append(f"Row {row}, {label}: \"{s}\" is not a number" + (f" or one of {', '.join(opts)}." if opts else "."))
        return None


def _sheet_identity(wb, rec: dict | None) -> tuple[list, list]:
    """(problems, warnings) from the "Applicant" sheet: consent must not be "No"; a name or Farmer ID that isn't this
    applicant's is flagged. Sheets made before the Applicant sheet existed pass with a warning."""
    sheet = next((s for s in wb.sheetnames if s.strip().lower() == "applicant"), None)
    if not sheet:
        return [], ["The sheet has no Applicant page, so who it belongs to and their consent aren't recorded on it."]
    vals = {str(r[0]).strip().lower(): r[1] for r in wb[sheet].iter_rows(min_row=2, values_only=True)
            if r and r[0] is not None and len(r) > 1}
    problems, warnings = [], []
    consent = str(vals.get(CONSENT_ROW.lower()) or "").strip().lower()
    if consent in ("no", "n", "false", "0"):
        problems.append("The sheet says the applicant did not give written consent, so it can't be used.")
    elif consent not in ("yes", "y", "true", "1"):
        warnings.append("Consent isn't marked Yes on the Applicant page. Check you have their written consent.")
    if rec:
        nm, fid = vals.get("name"), vals.get("farmer id")
        if fid and str(fid).strip().upper() != rec["farmer_id"].upper():
            warnings.append(f"The sheet is for {str(fid).strip()}, not {rec['farmer_id']}. Check it's the right applicant's.")
        elif nm and " ".join(str(nm).split()).lower() != rec["name"].lower():
            warnings.append(f"The sheet names {' '.join(str(nm).split())}, not {rec['name']}. Check it's the right applicant's.")
    return problems, warnings


def parse_phone_sheet(data: bytes, rec: dict | None = None) -> dict:
    """{answers: 14 factors (None = not given), months, warnings}. Raises PhoneSheetError with every problem found."""
    from openpyxl import load_workbook

    try:
        wb = load_workbook(io.BytesIO(data), data_only=True, read_only=True)
    except Exception:
        raise PhoneSheetError(["That file isn't an Excel workbook (.xlsx). Start from the phone sheet template."])
    sheet = next((s for s in wb.sheetnames if s.strip().lower() == "factors"), None)
    if sheet is None:
        raise PhoneSheetError(['There is no sheet called "Factors". Start from the phone sheet template.'])
    rows = list(wb[sheet].iter_rows(values_only=True))
    head = [str(c or "").strip().lower() for c in (rows[0] if rows else [])]
    if "factor" not in head or "applicant" not in head:
        raise PhoneSheetError(['The "Factors" sheet needs a "Factor" and an "Applicant" column in its first row.'])
    fi, ai = head.index("factor"), head.index("applicant")
    mi = head.index("meaning") if "meaning" in head else None
    L = _labels()
    by_label = {lab.lower(): f for f, (lab, _) in L.items()} | {f: f for f in L}
    answers, problems, bad = {}, [], set()
    for k, r in enumerate(rows[1:], start=2):
        f = by_label.get(str((r[fi] if fi < len(r) else None) or "").strip().lower())
        if f is None:
            continue
        label, opts = L[f]
        v = r[ai] if ai < len(r) else None
        if (v is None or str(v).strip() == "") and mi is not None and opts and mi < len(r) and r[mi]:
            v = r[mi]
        if v is None or str(v).strip() == "":
            answers[f] = None
            continue
        n_before = len(problems)
        x = _number(v, label, opts, k, problems)
        if x is None:
            bad.add(f)
            continue
        lo, hi = RANGE[f]
        if not lo <= x <= hi:
            problems.append(f"Row {k}, {label}: {x:g} is outside {lo:g} to {hi:g}.")
        elif f in SURVEY and x != int(x):
            problems.append(f"Row {k}, {label}: use a whole number.")
        else:
            answers[f] = int(x) if f in SURVEY else round(float(x), 4)
        if len(problems) > n_before:
            bad.add(f)
    missing = [L[f][0] for f in SURVEY if answers.get(f) is None and f not in bad]
    if missing:
        problems.append("Missing survey answers: " + ", ".join(missing) + ".")
    who_problems, who_warnings = _sheet_identity(wb, rec)
    problems = who_problems + problems
    if problems:
        raise PhoneSheetError(problems)

    warnings = []
    if answers["smartphone"] == 0 and any(answers.get(f) for f in NEEDS_SMARTPHONE):
        warnings.append("No smartphone, but some smartphone answers are not 0 (Findex asks those only of smartphone "
                        "owners). Kept as entered; with no smartphone the phone data does not change the score.")
    if answers["smartphone"] == 1 and answers["phone_use_frequency"] == 0:
        warnings.append("Has a smartphone but never uses a phone. Check the answers with the applicant.")
    telco = [f for f in L if f not in SURVEY]
    if all(answers.get(f) is None for f in telco):
        warnings.append("No prepaid history: those factors count as typical (no push on the score).")
    elif any(answers.get(f) is None for f in telco):
        warnings.append("Some prepaid factors are blank: each blank counts as typical.")
    months = []
    tu = next((s for s in wb.sheetnames if s.strip().lower() in ("top-ups", "topups", "top ups")), None)
    if tu:
        bad = 0
        for r in list(wb[tu].iter_rows(values_only=True))[1:MAX_MONTHS + 1]:
            if not r or r[0] is None:
                continue
            try:
                m = pd.Timestamp(str(r[0])[:10] if not isinstance(r[0], datetime) else r[0]).strftime("%Y-%m")
                n = int(r[1] or 0) if len(r) > 1 else 0
                rm = float(r[2] or 0) if len(r) > 2 else 0.0
                if n < 0 or rm < 0:
                    raise ValueError
            except (ValueError, TypeError):
                bad += 1
                continue
            months.append({"month": m, "n": n, "rm": round(rm, 2),
                           "harvest": str(r[3]).strip().lower() in ("yes", "y", "true", "1") if len(r) > 3 and r[3] else False})
        if bad:
            warnings.append(f"{bad} top-up row{'s' if bad > 1 else ''} couldn't be read and {'were' if bad > 1 else 'was'} left out.")
        months.sort(key=lambda m: m["month"])
    return {"answers": {f: answers.get(f) for f in L}, "months": months, "warnings": warnings + who_warnings}


def simulated_phone(aid: str, attempt: int) -> dict:
    """The answers and last 12 months of top-ups of one simulated farmer, picked at random for this applicant."""
    A = _A()
    if not A.MOBILE_APPLICANTS.exists():
        raise HTTPException(503, "No simulated phone data -- run notebooks/mobile_farmers.py first.")
    apps = json.loads(A.MOBILE_APPLICANTS.read_text())["applicants"]
    keys = sorted(apps)
    h = int(hashlib.sha256(f"{SIM_SALT}:{aid}:{attempt}".encode()).hexdigest()[:12], 16)
    block = keys[h % len(keys)]
    a = apps[block]
    months = []
    if A.MOBILE_MONTHLY.exists():
        df = pd.read_csv(A.MOBILE_MONTHLY)
        rows = df[(df.block_id == block) & (df.farmer_id == a["farmer_id"])].sort_values("month").tail(12)
        months = [{"month": r.month[:7], "n": int(r.topups), "rm": round(float(r.topup_value_rm), 2),
                   "harvest": bool(r.harvest_month)} for r in rows.itertuples()]
    return {"answers": {f: a.get(f) for f in _labels()}, "months": months, "sim_other": bool(a.get("sim_other")),
            "drawn_from": a["farmer_id"],
            "warnings": ["Simulated: the answers and top-ups of one simulated farmer, picked at random. They are not "
                         "linked to this applicant's land or record."]}


def _set_phone(aid: str, pd_: dict, author: str) -> dict:
    with _LOCK:
        rows = _read()
        rec = _find(rows, aid)
        if rec["status"] != "open":
            raise HTTPException(409, "This applicant was withdrawn.")
        rec["phone_data"] = {**pd_, "at": _now(), "by": author}
        what = "Phone record uploaded" if pd_["source"] == "upload" else "Phone record simulated"
        rec["log"].append({"at": rec["phone_data"]["at"], "by": author, "what": what})
        _write(rows)
    _reopen_decision(aid, author, "phone record changed after the decision")
    return _full(rec)


def _reopen_decision(aid: str, author: str, why: str) -> None:
    """A decision rests on the score and phone record of the moment. When either changes afterwards, the decision is
    cleared (a new entry, so the history keeps it) and the applicant goes back on the To do list (pre-UAT 2026-11-25:
    the page went on showing "Approved" next to a score that now said Decline)."""
    A = _A()
    cur = A.officer_calls_current().get(aid)
    if cur and cur["k"] in ("approve", "decline"):
        A.set_officer_call(aid, {"call": None, "author": author, "reason": why, "expect": cur["k"]})


@router.get("/api/phone-template.xlsx")
def phone_template_xlsx():
    return Response(phone_template(), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": 'attachment; filename="canopy-phone-sheet.xlsx"'})


@router.get("/api/applicants/{aid}/phone-template.xlsx")
def applicant_phone_template(aid: str):
    rec = _find(_read(), aid)
    return Response(phone_template(rec), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="canopy-phone-sheet-{rec["farmer_id"]}.xlsx"'})


@router.post("/api/applicants/{aid}/phone")
def upload_phone(aid: str, body: dict):
    """body: author, file_name, data (the .xlsx, base64)."""
    author = _A()._officer(body.get("author"))
    rec = _find(_read(), aid)
    try:
        data = base64.b64decode(str(body.get("data") or ""), validate=True)
    except Exception:
        raise HTTPException(422, {"problems": ["Couldn't read the file. Try again."]})
    if not data or len(data) > MAX_SHEET_BYTES:
        raise HTTPException(422, {"problems": ["The file is empty or larger than 1 MB."]})
    try:
        parsed = parse_phone_sheet(data, rec)
    except PhoneSheetError as exc:
        raise HTTPException(422, {"problems": exc.problems})
    name = Path(str(body.get("file_name") or "phone.xlsx")).name[:80]
    return _set_phone(aid, {"source": "upload", "file": name, "sim_other": None, **parsed}, author)


@router.post("/api/applicants/{aid}/phone/simulate")
def simulate_phone(aid: str, body: dict):
    author = _A()._officer(body.get("author"))
    rec = _find(_read(), aid)
    attempt = sum(e["what"] == "Phone record simulated" for e in rec["log"])
    return _set_phone(aid, {"source": "simulated", "file": None, **simulated_phone(aid, attempt)}, author)


# ---------- the applicant's block ----------

@router.post("/api/applicants/{aid}/score")
def score_applicant(aid: str, body: dict):
    """The 250 m square centred on the applicant's largest field, scored by the served block model."""
    from shapely.geometry import mapping, shape

    from canopy.data.drawn_plot import radar_series
    from canopy.features import planting
    from canopy.reports.block_scoring import score_block

    A = _A()
    author = A._officer(body.get("author"))
    ctx = applicant_ctx(aid)
    fields = A.officer_fields(aid)["fields"]
    if not fields:
        raise HTTPException(409, "Save at least one field first.")
    main = max(fields, key=lambda f: f["area_ha"])
    c = shape(main["geometry"]).centroid
    square = A._box_square(c.y, c.x)
    try:
        ts, _ = radar_series(square, ctx["archive_end"])
    except Exception as exc:
        raise HTTPException(502, f"Couldn't fetch radar from Earth Engine: {exc}")
    if ts.empty:
        raise HTTPException(502, "Earth Engine returned no radar readings for this block.")
    try:
        sc = score_block(ts)
    except FileNotFoundError as exc:
        raise HTTPException(503, str(exc))
    except Exception:   # a plain message, never a raw 500 (pre-UAT 2026-11-25); the traceback stays in the server log
        import logging
        logging.getLogger("canopy").exception("scoring the block of %s", aid)
        raise HTTPException(422, "Their block couldn't be scored from its radar record. Check the largest field is a paddy field.")
    hist = planting.planting_history(ts, A._label_windows())
    now = _now()
    block = {"lat": round(c.y, 6), "lon": round(c.x, 6), "geometry": mapping(square), "main_field": main["id"],
             "scored_at": now, "scored_by": author, "score": sc, "planting": planting.summarise(hist), "history": hist,
             "fields_at_score": sorted(f["id"] for f in fields)}
    with _LOCK:
        rows = _read()
        rec = _find(rows, aid)
        if rec["status"] != "open":
            raise HTTPException(409, "This applicant was withdrawn.")
        rec["block"] = block
        rec["log"].append({"at": now, "by": author, "what": "Scored"})
        _write(rows)
    _reopen_decision(aid, author, "scored again after the decision")
    return _full(rec)
