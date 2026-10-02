"""What Sentinel-1 actually delivers, for one plot: two real radar images
(the plot's darkest and brightest ascending passes in 2024), every 10 m pixel
inside its 250 m box on those dates, and the box average -- which must equal
the value stored in data/timeseries/ (asserted, so the view can't drift from
what the pipeline used).

Teaching aid for the dashboard's "How it's built" page. Fetched from Earth
Engine on first request and cached under data/imagery/<plot>/s1_view.json.
"""

import base64
import json
from pathlib import Path

import ee
import numpy as np
import pandas as pd
import requests

from canopy.data.sentinel1 import init, plot_geometry

IMAGERY_DIR = Path("data/imagery")
TIMESERIES_DIR = Path("data/timeseries")
VIEW_HALF_M = 900
VIS_MIN_DB, VIS_MAX_DB = -26, -10
YEAR = 2024
MATCH_TOL_DB = 0.01


def build_s1_view(plot: str, lon: float, lat: float) -> dict:
    cache = IMAGERY_DIR / plot / "s1_view.json"
    if cache.exists():
        return json.loads(cache.read_text())

    ts = pd.read_parquet(TIMESERIES_DIR / f"{plot}.parquet")
    asc = ts[ts["orbit_pass"] == "ASCENDING"].sort_values("date")
    year = asc[asc["date"].dt.year == YEAR]
    picks = {"flood": year.loc[year["VH"].idxmin()], "peak": year.loc[year["VH"].idxmax()]}

    init()
    box = plot_geometry(lon, lat)
    view = plot_geometry(lon, lat, VIEW_HALF_M)
    outline = ee.Image().byte().paint(ee.FeatureCollection([ee.Feature(box)]), 1, 2).visualize(palette=["ff3b30"])

    frames = {}
    for kind, row in picks.items():
        d = row["date"].strftime("%Y-%m-%d")
        img = (ee.ImageCollection("COPERNICUS/S1_GRD").filterBounds(box).filterDate(d, ee.Date(d).advance(1, "day"))
               .filter(ee.Filter.eq("orbitProperties_pass", "ASCENDING"))
               .filter(ee.Filter.eq("relativeOrbitNumber_start", int(row["relative_orbit"])))
               .first().select("VH"))
        url = img.visualize(min=VIS_MIN_DB, max=VIS_MAX_DB).blend(outline).getThumbURL(
            {"region": view, "dimensions": 420, "format": "png"})
        png = requests.get(url, timeout=60).content
        grid = np.array(img.sampleRectangle(region=box, defaultValue=-99).get("VH").getInfo(), dtype=float)
        grid[grid == -99] = np.nan
        mean = img.reduceRegion(ee.Reducer.mean(), box, 10).get("VH").getInfo()
        if abs(mean - float(row["VH"])) > MATCH_TOL_DB:
            raise ValueError(f"{plot} {d}: recomputed box mean {mean:.3f} != stored {row['VH']:.3f}")
        frames[kind] = {
            "date": d, "mean_db": round(mean, 3), "n_pixels": int(np.isfinite(grid).sum()),
            "pixels": [[None if np.isnan(v) else round(float(v), 2) for v in r] for r in grid],
            "png": "data:image/png;base64," + base64.b64encode(png).decode(),
        }

    out = {"plot": plot, "view_m": VIEW_HALF_M * 2, "vis_db": [VIS_MIN_DB, VIS_MAX_DB], "frames": frames}
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps(out))
    return out
