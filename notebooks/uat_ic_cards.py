"""Faux identity cards for testing "Scan IC" on the New applicant form (UAT), 2026-11-22.

Writes docs/uat/ic-cards/: photos of made-up cards (clean, photographed on a table, sideways, upside down, a long
name, an under-18, an address off the village list, and a photo with no card) and a printable A4 sheet of the cards
at real card size (85.6 x 54 mm), to print and photograph with a phone.

These are NOT identity documents and are made so they can't pass for one: no crest, no official title, no chip,
hologram or the real card's colours, "SPECIMEN · NOT AN IDENTITY DOCUMENT" printed on each, and every IC number
uses place-of-birth code 00, which is not issued, so it can't be anyone's. Only the layout of the text follows a
MyKad (number top left, name and address bottom left), as that is what the scanner reads. Names are made up; the
villages are real places (GeoNames).

The script also scans each photo (canopy.reports.ic_scan, macOS) and prints what it read, for the README.

    PYTHONPATH=src ~/.venvs/canopy/bin/python notebooks/uat_ic_cards.py
"""

import io
import math
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
from PIL import Image, ImageDraw, ImageFilter, ImageFont

OUT = Path("docs/uat/ic-cards")
FONT = "/System/Library/Fonts/Supplemental/Arial.ttf"
BOLD = "/System/Library/Fonts/Supplemental/Arial Bold.ttf"
W, H = 1012, 638            # 85.6 x 54 mm at about 300 dpi

CARDS = {
    "01-clear": dict(ic="790312-00-5671", name=["ROSLI BIN HAMID"], address=["NO 12 KG PAYA SENA", "06000 JITRA", "KEDAH"]),
    "02-two-line-name": dict(ic="850921-00-6284", name=["NUR AISYAH BINTI", "MOHD FIRDAUS"],
                             address=["LOT 88 TAMAN SERI JITRA", "06000 JITRA", "KEDAH"]),
    "03-chinese-name": dict(ic="680405-00-5133", name=["TAN KOK SENG"], address=["NO 3 JALAN BESAR", "06100 KODIANG", "KEDAH"]),
    "04-under-18": dict(ic="100618-00-1238", name=["SITI HAJAR BINTI ISMAIL"], address=["NO 7 KG PAYA SENA", "06000 JITRA", "KEDAH"]),
    "05-address-off-the-list": dict(ic="720101-00-5011", name=["KAMAL BIN JUSOH"],
                                    address=["NO 21 JALAN AMPANG", "50450 KUALA LUMPUR", "WILAYAH PERSEKUTUAN"]),
}
# photos of the cards: how each is taken
PHOTOS = {
    "01-clear": [("01-clear.jpg", {})],
    "02-two-line-name": [("02-two-line-name.jpg", {"table": True, "tilt": -5})],
    "03-chinese-name": [("03-chinese-name.jpg", {"table": True, "tilt": 3, "skew": 0.06, "glare": True})],
    "04-under-18": [("04-under-18.jpg", {"table": True, "tilt": 2})],
    "05-address-off-the-list": [("05-address-off-the-list.jpg", {"table": True})],
}
EXTRA = [("06-on-a-table-glare-blur.jpg", "01-clear", {"table": True, "tilt": 7, "skew": 0.08, "glare": True, "blur": 1.4}),
         ("07-sideways.jpg", "01-clear", {"table": True, "turn": 90}),
         ("08-upside-down.jpg", "01-clear", {"table": True, "turn": 180})]


def card(ic, name, address) -> Image.Image:
    im = Image.new("RGB", (W, H), (236, 233, 222))
    d = ImageDraw.Draw(im)
    f, fb, fs, fx = (ImageFont.truetype(FONT, 30), ImageFont.truetype(BOLD, 42), ImageFont.truetype(BOLD, 22),
                     ImageFont.truetype(FONT, 18))
    # a plain border and header: nothing from the real card's design
    d.rounded_rectangle((6, 6, W - 7, H - 7), radius=36, outline=(150, 140, 120), width=4)
    d.text((40, 32), "SPECIMEN · UAT TEST CARD", font=fs, fill=(150, 60, 40))
    d.text((40, 60), "NOT AN IDENTITY DOCUMENT", font=fs, fill=(150, 60, 40))
    d.text((40, 120), ic, font=fb, fill=(15, 15, 15))
    # photo box: an outline figure, not a face
    d.rectangle((715, 110, 960, 410), fill=(205, 200, 188), outline=(150, 140, 120), width=2)
    d.ellipse((790, 160, 885, 255), fill=(175, 168, 152))
    d.pieslice((745, 260, 930, 480), 180, 360, fill=(175, 168, 152))
    y = H - 60 - 40 * (len(name) + len(address))
    for t in name + address:
        d.text((40, y), t, font=f, fill=(15, 15, 15))
        y += 40
    d.text((640, 575), "MADE-UP DETAILS · FOR TESTING ONLY", font=fx, fill=(150, 60, 40))
    return im


def photo(im: Image.Image, table=False, tilt=0.0, skew=0.0, glare=False, blur=0.0, turn=0, seed=0) -> bytes:
    rng = np.random.default_rng(seed)
    im = im.convert("RGBA")
    if skew:       # a little perspective: the far edge narrower
        w, h = im.size
        k = skew * w
        coeffs = _persp([(0, 0), (w, 0), (w, h), (0, h)], [(k, 0), (w - k, 0), (w, h), (0, h)])
        im = im.transform(im.size, Image.PERSPECTIVE, coeffs, Image.BICUBIC)
    if tilt:
        im = im.rotate(tilt, expand=True, resample=Image.BICUBIC)
    if table:      # on a wooden table, with a soft shadow
        bg = np.zeros((im.height + 260, im.width + 320, 3), dtype=np.float32)
        yy, xx = np.mgrid[0:bg.shape[0], 0:bg.shape[1]]
        grain = 0.5 + 0.5 * np.sin(xx / 7.0 + 3 * np.sin(yy / 90.0))
        for c, base in enumerate((120, 84, 52)):
            bg[..., c] = base + 22 * grain + rng.normal(0, 4, grain.shape)
        canvas = Image.fromarray(bg.clip(0, 255).astype(np.uint8)).convert("RGBA")
        shadow = Image.new("RGBA", im.size, (0, 0, 0, 0))
        shadow.paste((0, 0, 0, 120), mask=im.split()[3])
        canvas.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(14)), (172, 142))
        canvas.alpha_composite(im, (160, 130))
        im = canvas
    else:
        flat = Image.new("RGBA", im.size, (60, 60, 60, 255))
        flat.alpha_composite(im)
        im = flat
    if glare:      # a bright patch, as from a ceiling light
        g = Image.new("L", im.size, 0)
        ImageDraw.Draw(g).ellipse((im.width * .55, im.height * .15, im.width * .8, im.height * .45), fill=150)
        im = Image.composite(Image.new("RGBA", im.size, (255, 255, 255, 255)), im, g.filter(ImageFilter.GaussianBlur(40)))
    im = im.convert("RGB")
    if blur:
        im = im.filter(ImageFilter.GaussianBlur(blur))
    if turn:
        im = im.rotate(turn, expand=True)
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=78)
    return buf.getvalue()


def _persp(src, dst):
    m = []
    for (x, y), (u, v) in zip(dst, src):
        m.append([x, y, 1, 0, 0, 0, -u * x, -u * y])
        m.append([0, 0, 0, x, y, 1, -v * x, -v * y])
    A, b = np.array(m, dtype=float), np.array(src, dtype=float).reshape(8)
    return np.linalg.solve(A, b).tolist()


def not_a_card() -> bytes:
    im = Image.new("RGB", (1200, 800), (245, 245, 240))
    d = ImageDraw.Draw(im)
    f = ImageFont.truetype(FONT, 34)
    for i, t in enumerate(["Shopping list", "Beras 10 kg", "Minyak masak", "Gula 2 kg", "Teh"]):
        d.text((80, 80 + 70 * i), t, font=f, fill=(30, 30, 30))
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=80)
    return buf.getvalue()


def print_sheet(cards: dict) -> None:
    """A4 at 300 dpi, the cards at real size, to print and photograph."""
    A4 = (2480, 3508)
    page = Image.new("RGB", A4, "white")
    d = ImageDraw.Draw(page)
    d.text((150, 120), "Project Canopy · faux cards for testing Scan IC · NOT IDENTITY DOCUMENTS",
           font=ImageFont.truetype(BOLD, 40), fill=(150, 60, 40))
    for i, im in enumerate(cards.values()):
        x, y = 150 + (i % 2) * (W + 120), 260 + (i // 2) * (H + 120)
        page.paste(im, (x, y))
        d.rectangle((x - 2, y - 2, x + W + 1, y + H + 1), outline=(200, 200, 200), width=2)
    page.save(OUT / "print-sheet-A4.pdf", resolution=300)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    cards = {k: card(**v) for k, v in CARDS.items()}
    files = {}
    for k, shots in PHOTOS.items():
        for fname, how in shots:
            files[fname] = photo(cards[k], seed=len(files), **how)
    for fname, k, how in EXTRA:
        files[fname] = photo(cards[k], seed=len(files), **how)
    files["09-not-a-card.jpg"] = not_a_card()
    for fname, data in files.items():
        (OUT / fname).write_bytes(data)
    print_sheet(cards)

    from canopy.mobile.people import read_villages
    from canopy.reports.ic_scan import ScanError, scan
    V = read_villages("config/villages_mada.csv").fillna({"state": ""})
    for fname, data in sorted(files.items()):
        try:
            r = scan(data, V, date(2026, 11, 22))
            print(f"{fname}: {r['name']} | age {r['age']} | {r['village']['name'] if r['village'] else '-'} | "
                  f"…{r['ic_last4']} | {'; '.join(r['warnings']) or 'no warnings'}")
        except ScanError as exc:
            print(f"{fname}: refused: {exc}")
