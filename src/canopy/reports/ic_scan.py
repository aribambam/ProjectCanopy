"""Scan a MyKad to fill in a new applicant's details (2026-11-22).

The officer photographs the applicant's identity card on the New applicant form. The photo is read on this Mac by
Apple's Vision text recogniser (tools/read_text.swift, compiled on first use into data/bin/read_text): it is not sent
to any outside service, the second opinion included, and it is not kept (a temporary file, deleted after reading).

From the card's text:
  - the IC number gives the date of birth (YYMMDD), hence the age. The number itself is not stored or returned;
    the page shows only its last four digits, so the officer can check the right card was read;
  - the name is the line(s) under the number, before the address, in title case ("Rosli bin Hamid");
  - the address is the lines after the name, to the postcode and state, in title case. It is where they live, not
    necessarily where they farm, so it is not used to place them on the map (until 23 Nov it was matched to a
    village; Arielle: a keyword match can pick the wrong one).
Every field stays editable; the officer checks them against the card. A card the reader can't make sense of says so.
"""

import json
import re
import subprocess
import tempfile
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SWIFT_SRC = ROOT / "tools" / "read_text.swift"
READER = ROOT / "data" / "bin" / "read_text"
MAX_IMAGE_BYTES = 8_000_000
MIN_CONF = 0.3
MIN_AGE = 18

IC_RE = re.compile(r"(?<!\d)(\d{2})(\d{2})(\d{2})\s*[-–]?\s*(\d{2})\s*[-–]?\s*(\d{4})(?!\d)")
POSTCODE_RE = re.compile(r"(?<!\d)\d{5}(?!\d)")
# Words printed on every card, and the religion / sex / citizenship lines under the address.
CARD_WORDS = {"KAD PENGENALAN", "MALAYSIA", "MYKAD", "IDENTITY CARD", "WARGANEGARA", "BUKAN WARGANEGARA", "ISLAM",
              "LELAKI", "PEREMPUAN", "BUDDHA", "HINDU", "KRISTIAN", "TIADA MAKLUMAT", "SPECIMEN", "TEST CARD"}
ADDRESS_START = re.compile(r"^(NO\.?\s|LOT\s|JALAN|JLN|KG\.?\s|KAMPUNG|KAMPONG|KPG|TAMAN|TMN|LORONG|LRG|BATU|MUKIM|POS\s|"
                           r"PEJABAT|BLOK|FELDA|PEKAN|SIMPANG|LADANG)", re.I)
COLUMN_TOLERANCE = 0.1     # share of the image width a name or address line may sit off the name's left edge
STATES = {"WILAYAH PERSEKUTUAN", "W.P. KUALA LUMPUR", "WP KUALA LUMPUR", "W.P. PUTRAJAYA", "W.P. LABUAN", "KEDAH", "PERLIS", "PULAU PINANG", "PENANG", "PERAK", "SELANGOR", "KELANTAN", "TERENGGANU", "PAHANG", "JOHOR",
          "MELAKA", "NEGERI SEMBILAN", "SABAH", "SARAWAK", "KUALA LUMPUR", "PUTRAJAYA", "LABUAN"}
LOWER_WORDS = {"bin", "binti", "bt", "bte", "a/l", "a/p", "s/o", "d/o"}


class ScanError(ValueError):
    pass


def _reader() -> Path:
    if not READER.exists() or READER.stat().st_mtime < SWIFT_SRC.stat().st_mtime:
        READER.parent.mkdir(parents=True, exist_ok=True)
        r = subprocess.run(["swiftc", "-O", str(SWIFT_SRC), "-o", str(READER)], capture_output=True, text=True, timeout=300)
        if r.returncode:
            raise ScanError(f"Couldn't build the text reader (needs macOS with Swift): {r.stderr[-300:]}")
    return READER


def read_lines(image: bytes, turn: str = "up") -> list:
    """[{text, conf, x, y, w, h}] in reading order. Raises ScanError if the image can't be read."""
    with tempfile.NamedTemporaryFile(suffix=".img") as f:
        f.write(image)
        f.flush()
        r = subprocess.run([str(_reader()), f.name, turn], capture_output=True, text=True, timeout=60)
    if r.returncode == 2:
        raise ScanError("That file isn't a photo the reader can open. Use a JPEG, PNG or HEIC photo.")
    if r.returncode:
        raise ScanError("The text reader failed on this photo.")
    lines = [x for x in json.loads(r.stdout or "[]") if x["conf"] >= MIN_CONF and x["text"].strip()]
    return sorted(lines, key=lambda x: (round(x["y"] / 0.02), x["x"]))


def title_name(s: str) -> str:
    words = []
    for w in s.split():
        lw = w.lower()
        words.append(lw if lw in LOWER_WORDS else "@" if w == "@" else
                     "-".join(p[:1].upper() + p[1:].lower() for p in w.split("-")))
    return " ".join(words)


def _birth(m, today: date):
    yy, mm, dd = int(m.group(1)), int(m.group(2)), int(m.group(3))
    year = 2000 + yy if 2000 + yy <= today.year else 1900 + yy   # an under-18 is flagged, not moved a century
    try:
        born = date(year, mm, dd)
    except ValueError:
        return None
    age = today.year - born.year - ((today.month, today.day) < (born.month, born.day))
    return born, age


def title_address(lines: list) -> str:
    """"NO 12 KG PAYA SENA", "06000 JITRA", "KEDAH" -> "No 12 Kg Paya Sena, 06000 Jitra, Kedah"."""
    return ", ".join(" ".join(w if w[:1].isdigit() else w[:1].upper() + w[1:].lower() for w in t.split()) for t in lines)


def parse_card(lines: list, today: date = None) -> dict:
    """The applicant's details from a card's text lines (read_lines). Raises ScanError if no IC number is found."""
    today = today or date.today()
    texts = [x["text"].strip() for x in lines]
    at = next((i for i, t in enumerate(texts) if IC_RE.search(t)), None)
    if at is None:
        raise ScanError("No IC number found on the photo. Take it again, flat and in focus, or type the details.")
    m = IC_RE.search(texts[at])
    b = _birth(m, today)
    warnings = []
    if b is None:
        warnings.append("The IC number's date of birth isn't a real date. Type the age.")
    rest = [x for x in lines[at + 1:] if x["text"].strip().upper() not in CARD_WORDS and not IC_RE.search(x["text"])]
    name, address, left = [], [], None
    for i, x in enumerate(rest):
        t = x["text"].strip()
        # name and address sit in one column on the left; text beside them (on the right) is not part of them
        if left is not None and abs(x.get("x", left) - left) > COLUMN_TOLERANCE:
            continue
        if not address and not name and not re.search(r"[A-Za-z]{2}", t):
            continue
        if not address and len(name) < 2 and not re.search(r"\d", t) and not ADDRESS_START.match(t) \
                and re.fullmatch(r"[A-Za-z@'/.\- ]+", t):
            name.append(t)
            left = x.get("x") if left is None else left
            continue
        if not name:
            continue
        address.append(t)
        if POSTCODE_RE.search(t):
            nxt = next((y["text"].strip() for y in rest[i + 1:] if abs(y.get("x", left) - left) <= COLUMN_TOLERANCE), "")
            if nxt.upper() in STATES:
                address.append(nxt)
            break
    out = {"name": title_name(" ".join(name)) if name else None,
           "born": b[0].isoformat() if b else None, "age": b[1] if b else None,
           "ic_last4": m.group(5), "address": title_address(address) if address else None, "warnings": warnings}
    if not name:
        warnings.append("Couldn't find the name. Type it.")
    if b and b[1] < MIN_AGE:
        warnings.append(f"By the IC the applicant is {b[1]}, under {MIN_AGE}.")
    if not address:
        warnings.append("Couldn't find the address. Type it.")
    return out


def _upright(lines: list) -> list:
    """An upside-down card is read as text the right way up, but its lines come out bottom first: the address above
    the IC number. Then the lines are put back in order, top of the card first."""
    ic = next((x for x in lines if IC_RE.search(x["text"])), None)
    post = next((x for x in lines if POSTCODE_RE.search(x["text"]) and not IC_RE.search(x["text"])), None)
    if ic is None or post is None or post["y"] > ic["y"]:
        return lines
    flipped = [{**x, "y": 1 - x["y"] - x["h"], "x": 1 - x["x"] - x["w"]} for x in lines]
    return sorted(flipped, key=lambda x: (round(x["y"] / 0.02), x["x"]))


def scan(image: bytes, today: date = None) -> dict:
    """Reads a card photo. The recogniser also reads a sideways card, but then its lines come out of order: the turn
    used is the one where the IC number reads as a long, flat line (width over 3x its height in pixels)."""
    if not image or len(image) > MAX_IMAGE_BYTES:
        raise ScanError("The photo is empty or larger than 8 MB.")
    best = None
    for turn in ("up", "right", "left", "down"):
        lines = _upright(read_lines(image, turn))
        ic = next((x for x in lines if IC_RE.search(x["text"])), None)
        if ic is None:
            continue
        if ic.get("ratio", 99) >= 3:
            return parse_card(lines, today)
        if best is None or ic.get("ratio", 0) > best[0]:
            best = (ic.get("ratio", 0), lines)
    if best is None:
        raise ScanError("No IC number found on the photo. Take it again, flat and in focus, or type the details.")
    return parse_card(best[1], today)
