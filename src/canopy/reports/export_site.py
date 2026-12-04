"""Writes the dashboard as a static website (data/site), for Vercel or any web server.

Every read-only answer of the API is saved as a file, so no server, model or
Earth Engine login is needed. Left out, because they need live radar: Check a
plot, and the radar pictures or monthly photos of blocks not fetched yet. The
site shows the scores on disk when this runs: re-run it after any re-scoring.
data/site stays out of git like the rest of data/. No Findex respondent rows are
in it: /api/mobile holds shares and simulated weights only (checked below).

Run:  PYTHONPATH=src .venv/bin/python -m canopy.reports.export_site
Then: cd data/site && python -m http.server 8002     (or: npx vercel deploy --prod)
"""

import json
import shutil
from pathlib import Path

from fastapi.testclient import TestClient

from canopy.data.timelapse import IMAGERY_DIR
from canopy.reports.api import WEB_DIR, app

SITE = Path("data/site")
PER_BLOCK = ("case", "pipeline", "fields", "topups")
OPTIONAL = ("topups",)                           # blocks with no simulated applicant have no top-up history
WHOLE = ("portfolio", "map3d", "mobile", "people", "monitoring", "plot-watch", "refresh", "stability", "insights")
RADAR_VIEWS = ("mada_0086", "mada_0080")        # the How tab's default block and the riskiest block
NO_SEARCH = {"headers": [{"source": "/(.*)", "headers": [{"key": "X-Robots-Tag", "value": "noindex, nofollow"}]}]}
BANNED_IN_DATA = ("economy", "wpid", "wgt", "pubid")       # Findex microdata columns must never appear


def _save(client: TestClient, route: str) -> bool:
    r = client.get(f"/api/{route}")
    if r.status_code != 200:
        print(f"  skipped {route}: {r.status_code}")
        return False
    path = SITE / "data" / f"{route}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(r.content)
    return True


def _photos(client: TestClient, blocks: list) -> int:
    """Monthly photos only for blocks already fetched; asking the API for others would call Earth Engine."""
    saved = [b for b in blocks if (IMAGERY_DIR / b / "frames.json").exists()]
    for b in saved:
        _save(client, f"plots/{b}/imagery")
        shutil.copytree(IMAGERY_DIR / b, SITE / "imagery" / b, dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns("frames.json"))
    return len(saved)


def main():
    for old in ("data", "imagery"):
        shutil.rmtree(SITE / old, ignore_errors=True)
    SITE.mkdir(parents=True, exist_ok=True)
    for f in WEB_DIR.iterdir():
        if f.is_file():
            shutil.copy(f, SITE / f.name)
        elif f.name in ("vendor", "img"):   # map libraries and fonts, so the site needs no outside scripts; the
            shutil.copytree(f, SITE / f.name, dirs_exist_ok=True)   # landing pages' role pictures (4 Dec: were missing)
    page = SITE / "index.html"
    page.write_text(page.read_text().replace(
        "<head>", '<head>\n<meta name="robots" content="noindex, nofollow">\n<script>window.CANOPY_STATIC = true;</script>', 1))
    (SITE / "vercel.json").write_text(json.dumps(NO_SEARCH, indent=2))

    client = TestClient(app)
    for route in WHOLE:
        assert _save(client, route), route
    blocks = [p["plot"] for p in client.get("/api/portfolio").json()["plots"]]
    for b in blocks:
        for part in PER_BLOCK:
            assert _save(client, f"plots/{b}/{part}") or part in OPTIONAL, (b, part)
    photos = _photos(client, blocks)
    views = sum(_save(client, f"plots/{b}/s1view") for b in RADAR_VIEWS)

    mobile = (SITE / "data" / "mobile.json").read_text().lower()
    assert not any(f'"{c}"' in mobile for c in BANNED_IN_DATA), "Findex columns in the phone data"
    size = sum(f.stat().st_size for f in SITE.rglob("*") if f.is_file() and ".vercel" not in f.parts)
    print(f"{SITE}: {len(blocks)} blocks, photos for {photos}, radar views for {views}, {size / 1e6:.0f} MB")


if __name__ == "__main__":
    main()
