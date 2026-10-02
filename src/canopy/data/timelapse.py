"""Monthly Sentinel-2 true-colour frames per plot, for manual visual checks.

Not a model input. The frames exist so a reviewer can look at the ground the
radar features were computed from: is the box actually paddy, does the field
look flooded / green / harvested when the radar says so, is there a road or a
house inside the box. Malaysia's cloud cover means many months have no clear
view -- that gap is itself the reason the model runs on radar.

One frame per month: the single least-cloudy real acquisition over the plot box
(a real image with a real date, never a composite, so it can be checked
against the radar series date for date). Cloudiness is measured from the
Sentinel-2 scene classification (SCL) inside the 250 m plot box only.

Fetched on demand and cached under data/imagery/<plot>/ -- this is the one
dashboard feature that needs Earth Engine and a network connection.
"""

import json
from concurrent.futures import ThreadPoolExecutor, wait
from pathlib import Path

import ee
import requests

from canopy.data.sentinel1 import init, plot_geometry

IMAGERY_DIR = Path("data/imagery")
START, END = "2021-01-01", "2026-07-01"
VIEW_HALF_SIDE_M = 375          # 750 m view so the 250 m box has context
CLEAR_MIN = 0.6                 # below this, the month counts as "no clear view"
THUMB_PX = 320
FETCH_DEADLINE_S = 240
# SCL classes treated as a clear view of the ground: vegetation, bare soil,
# water, unclassified. Everything else (cloud, shadow, cirrus, saturated,
# no-data) counts as obscured.
CLEAR_SCL = [4, 5, 6, 7]


def _scan(plot_box, view_box):
    """One server round-trip: id, date and clear fraction for every S2 image."""
    col = ee.ImageCollection("COPERNICUS/S2_SR_HARMONIZED").filterBounds(plot_box).filterDate(START, END)

    def tag(img):
        scl = img.select("SCL")
        clear = scl.remap(CLEAR_SCL, [1] * len(CLEAR_SCL), 0)
        frac = clear.reduceRegion(ee.Reducer.mean(), plot_box, 20).get("remapped")
        return img.set({"clear": frac})

    tagged = col.map(tag)
    ids = tagged.aggregate_array("system:index").getInfo()
    times = tagged.aggregate_array("system:time_start").getInfo()
    clear = tagged.aggregate_array("clear").getInfo()
    return list(zip(ids, times, clear))


def _best_per_month(scan):
    import datetime as dt
    best = {}
    for idx, t, c in scan:
        if c is None:
            continue
        d = dt.datetime.fromtimestamp(t / 1000, dt.timezone.utc)
        key = d.strftime("%Y-%m")
        if key not in best or c > best[key]["clear"]:
            best[key] = {"month": key, "date": d.strftime("%Y-%m-%d"), "id": idx, "clear": round(float(c), 3)}
    return best


def _thumb(image_id, plot_box, view_box, out_path):
    if out_path.exists() and out_path.stat().st_size > 0:   # resume a partial fetch
        return
    img = ee.Image(f"COPERNICUS/S2_SR_HARMONIZED/{image_id}")
    rgb = img.visualize(bands=["B4", "B3", "B2"], min=0, max=2500, gamma=1.15)
    outline = ee.Image().byte().paint(ee.FeatureCollection([ee.Feature(plot_box)]), 1, 2).visualize(palette=["ffffff"])
    url = rgb.blend(outline).getThumbURL({"region": view_box, "dimensions": THUMB_PX, "format": "png"})
    r = requests.get(url, timeout=60)
    r.raise_for_status()
    out_path.write_bytes(r.content)


def build_timelapse(plot: str, lon: float, lat: float, log=print) -> dict:
    """Fetch (or reuse) the monthly frames for one plot. Returns the manifest."""
    out_dir = IMAGERY_DIR / plot
    manifest_path = out_dir / "frames.json"
    if manifest_path.exists():
        return json.loads(manifest_path.read_text())

    init()
    out_dir.mkdir(parents=True, exist_ok=True)
    plot_box = plot_geometry(lon, lat)
    view_box = plot_geometry(lon, lat, VIEW_HALF_SIDE_M)
    best = _best_per_month(_scan(plot_box, view_box))

    months, y, m = [], 2021, 1
    while f"{y:04d}-{m:02d}" < END[:7]:
        months.append(f"{y:04d}-{m:02d}")
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)

    frames, jobs = [], []
    for key in months:
        b = best.get(key)
        if b and b["clear"] >= CLEAR_MIN:
            fname = f"{key}.png"
            frames.append({"month": key, "date": b["date"], "clear": b["clear"], "file": fname})
            jobs.append((b["id"], out_dir / fname))
        else:
            frames.append({"month": key, "date": None, "clear": b["clear"] if b else None, "file": None})

    log(f"{plot}: {len(jobs)} clear months of {len(months)}; downloading frames")
    # Earth Engine calls have no client-side timeout and occasionally hang, so
    # the whole batch gets a deadline; any frame not fetched by then is dropped
    # from the manifest rather than blocking the dashboard.
    pool = ThreadPoolExecutor(max_workers=8)
    futures = [pool.submit(_thumb, img_id, plot_box, view_box, path) for img_id, path in jobs]
    wait(futures, timeout=FETCH_DEADLINE_S)
    pool.shutdown(wait=False, cancel_futures=True)
    for f in frames:
        if f["file"] and not (out_dir / f["file"]).exists():
            f.update(file=None, date=None, failed=True)

    manifest = {
        "plot": plot,
        "source": "Sentinel-2 L2A (COPERNICUS/S2_SR_HARMONIZED), true colour",
        "view_m": VIEW_HALF_SIDE_M * 2,
        "clear_min": CLEAR_MIN,
        "frames": frames,
    }
    manifest_path.write_text(json.dumps(manifest, indent=1))
    return manifest
