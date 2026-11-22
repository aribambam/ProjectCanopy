"""Scanning an IC to fill in a new applicant's details (canopy.reports.ic_scan), 2026-11-22.

Asserts: (a) the card's text is read into name, age (from the IC number's date of birth) and village (from the
address), and the IC number is not returned; (b) a tilted, soft or sideways photo still reads; (c) a photo with no IC
number is refused; (d) the endpoint keeps nothing. The cards are made-up specimens drawn here (marked SPECIMEN); no
real card is used. Reading needs macOS (Apple's Vision framework); the parsing tests run anywhere."""

import base64
import io
import json
import platform
import shutil
from datetime import date

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from canopy.reports import api
from canopy.reports import ic_scan as IC
from canopy.reports import new_applicants as NA

mac = pytest.mark.skipif(platform.system() != "Darwin" or not shutil.which("swiftc"), reason="needs macOS + Swift")
VILLAGES = pd.read_csv(api.VILLAGES, comment="#").fillna({"state": ""})
TODAY = date(2026, 11, 22)
FONT = "/System/Library/Fonts/Supplemental/Arial.ttf"
BOLD = "/System/Library/Fonts/Supplemental/Arial Bold.ttf"


def specimen(lines=("ROSLI BIN HAMID",), address=("NO 12 KG PAYA SENA", "06000 JITRA", "KEDAH"), ic="790312-02-5671",
             tilt=0.0, blur=0.0, turn=0) -> bytes:
    """A made-up card: the layout of a MyKad's text, stamped SPECIMEN."""
    from PIL import Image, ImageDraw, ImageFilter, ImageFont
    W, H = 1012, 638
    im = Image.new("RGB", (W, H), (226, 236, 244))
    d = ImageDraw.Draw(im)
    f, fb, fs = ImageFont.truetype(FONT, 30), ImageFont.truetype(BOLD, 40), ImageFont.truetype(BOLD, 26)
    d.text((40, 30), "KAD PENGENALAN", font=fs, fill=(40, 60, 120))
    d.text((40, 62), "MALAYSIA", font=fs, fill=(40, 60, 120))
    d.text((40, 130), ic, font=fb, fill=(10, 10, 10))
    d.rectangle((700, 120, 960, 420), fill=(170, 180, 190))
    d.text((735, 260), "SPECIMEN", font=fs, fill=(90, 90, 90))
    y = 330
    for t in lines + address:
        d.text((40, y), t, font=f, fill=(10, 10, 10))
        y += 40
    d.text((700, 560), "WARGANEGARA", font=fs, fill=(10, 10, 10))
    d.text((700, 590), "LELAKI", font=fs, fill=(10, 10, 10))
    if blur:
        im = im.filter(ImageFilter.GaussianBlur(blur))
    if tilt:
        im = im.rotate(tilt, expand=True, fillcolor=(60, 60, 60))
    if turn:
        im = im.rotate(turn, expand=True)
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=85)
    return buf.getvalue()


def lines(*texts):
    return [{"text": t, "conf": 1.0, "x": 0.05, "y": i * 0.05, "w": 0.5, "h": 0.04} for i, t in enumerate(texts)]


def test_card_text_becomes_the_details():
    r = IC.parse_card(lines("KAD PENGENALAN", "MALAYSIA", "790312-02-5671", "ROSLI BIN HAMID", "NO 12 KG PAYA SENA",
                            "06000 JITRA", "KEDAH", "WARGANEGARA", "LELAKI"), VILLAGES, TODAY)
    assert r["name"] == "Rosli bin Hamid" and r["born"] == "1979-03-12" and r["age"] == 47
    assert r["village"]["name"] == "Kampung Paya Sena" and r["address"][-1] == "KEDAH"
    assert r["ic_last4"] == "5671" and "790312" not in json.dumps(r)


def test_a_long_name_on_two_lines_and_a_young_applicant():
    r = IC.parse_card(lines("040101021234", "NUR AISYAH BINTI", "MOHD FIRDAUS", "LOT 5 JALAN BESAR", "06000 JITRA",
                            "KEDAH"), VILLAGES, TODAY)
    assert r["name"] == "Nur Aisyah binti Mohd Firdaus" and r["age"] == 22 and r["village"]["name"] == "Jitra"
    r = IC.parse_card(lines("100101-02-1234", "SITI HAJAR"), VILLAGES, TODAY)
    assert r["age"] == 16 and any("under 18" in w for w in r["warnings"])


def test_no_ic_number_is_refused():
    with pytest.raises(IC.ScanError, match="No IC number"):
        IC.parse_card(lines("KAD PENGENALAN", "ROSLI BIN HAMID"), VILLAGES, TODAY)


@mac
@pytest.mark.parametrize("kw", [{}, {"tilt": 4, "blur": 1.2}, {"turn": 90}, {"turn": 180}])
def test_a_photo_of_a_card_is_read(kw):
    r = IC.scan(specimen(**kw), VILLAGES, TODAY)
    assert r["name"] == "Rosli bin Hamid" and r["age"] == 47 and r["village"]["name"] == "Kampung Paya Sena"


@mac
def test_the_endpoint_reads_and_keeps_nothing(monkeypatch, tmp_path):
    monkeypatch.setattr(NA, "APPLICANTS_FILE", tmp_path / "new_applicants.json")
    client = TestClient(api.app)
    before = set(p.name for p in tmp_path.iterdir())
    r = client.post("/api/ic-scan", json={"data": base64.b64encode(specimen()).decode()})
    assert r.status_code == 200 and r.json()["name"] == "Rosli bin Hamid" and "790312" not in r.text
    assert set(p.name for p in tmp_path.iterdir()) == before
    bad = client.post("/api/ic-scan", json={"data": base64.b64encode(b"not a photo").decode()})
    assert bad.status_code == 422
