"""Fetch OpenStreetMap roads near the MADA plots, for canopy.data.masks.

Writes data/osm/roads_near_plots.geojson: every OSM `highway` way that comes
within ~300 m of a plot centre, as LineStrings with their highway tag. Data
(c) OpenStreetMap contributors, ODbL -- attribute it wherever it is shown.

Run:  .venv/bin/python notebooks/fetch_osm_roads.py
"""

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from canopy.data.masks import OSM_ROADS_PATH

OVERPASS_MIRRORS = ("https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter")
BBOX = (5.94, 100.17, 6.46, 100.53)  # MADA sampling box + margin (lat/lon)
NEAR_DEG = 0.003  # ~300 m


def main():
    plots = pd.read_csv("config/plots_mada.csv", comment="#")
    q = f'[out:json][timeout:170];way["highway"]({",".join(map(str, BBOX))});out geom;'
    for url in OVERPASS_MIRRORS:  # public servers are often busy; try the next one
        try:
            r = requests.post(url, data={"data": q}, headers={"User-Agent": "ProjectCanopy-FYP/1.0"}, timeout=200)
            r.raise_for_status()
            break
        except requests.RequestException as exc:
            print(f"{url}: {exc}")
    else:
        raise SystemExit("all Overpass mirrors failed; try again later")
    ways = [w for w in r.json()["elements"] if "geometry" in w]

    centres = plots[["lat", "lon"]].to_numpy()
    feats = []
    for w in ways:
        g = np.array([[p["lat"], p["lon"]] for p in w["geometry"]])
        # Bounding-box overlap, not nearest vertex: a long straight road can
        # cross a box with no vertex anywhere near it.
        lo, hi = g.min(axis=0) - NEAR_DEG, g.max(axis=0) + NEAR_DEG
        if ((centres >= lo) & (centres <= hi)).all(axis=1).any():
            feats.append({
                "type": "Feature",
                "properties": {"osm_id": w["id"], "highway": w["tags"].get("highway")},
                "geometry": {"type": "LineString", "coordinates": [[p["lon"], p["lat"]] for p in w["geometry"]]},
            })

    OSM_ROADS_PATH.parent.mkdir(parents=True, exist_ok=True)
    OSM_ROADS_PATH.write_text(json.dumps({"type": "FeatureCollection", "features": feats}))
    print(f"{len(ways)} ways in bbox -> {len(feats)} near plots -> {OSM_ROADS_PATH}")


if __name__ == "__main__":
    main()
