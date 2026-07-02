"""Automated candidate-plot sampling for the Kedah rice bowl (Task 5).

Grid-samples candidate plot centers across the MADA bounding box, filters
to likely cropland via a batched (server-side) WorldCover check, then
takes a fixed-seed random subsample. Unlike the 7 hand-picked/verified
plots in config/plots.csv, these are unverified candidates — role
"paddy_candidate" — and belong in a separate file, never merged with the
verified registry.
"""

import random

import ee
import pandas as pd

from canopy.data import sentinel1 as s1

# Kedah rice bowl (MADA irrigation scheme) bounding box.
LAT_MIN, LAT_MAX = 5.95, 6.45
LON_MIN, LON_MAX = 100.18, 100.52

GRID_SPACING_M = 1000
METERS_PER_DEGREE = 111_320  # near-equator approximation; fine at this scale

CROPLAND_FRACTION_MIN = 0.95
CROPLAND_WORLDCOVER_CLASS = "40"

WORLDCOVER_BATCH_SIZE = 200


def generate_grid(lat_min=LAT_MIN, lat_max=LAT_MAX, lon_min=LON_MIN, lon_max=LON_MAX, spacing_m=GRID_SPACING_M):
    """Regular lat/lon grid at ~spacing_m meters. Returns [(lon, lat), ...]."""
    step_deg = spacing_m / METERS_PER_DEGREE
    lats, lat = [], lat_min
    while lat <= lat_max:
        lats.append(round(lat, 6))
        lat += step_deg
    lons, lon = [], lon_min
    while lon <= lon_max:
        lons.append(round(lon, 6))
        lon += step_deg
    return [(lon, lat) for lat in lats for lon in lons]


def batch_cropland_fractions(candidates, batch_size=WORLDCOVER_BATCH_SIZE, log=print):
    """Cropland (WorldCover class 40) fraction per candidate, computed
    server-side via reduceRegions in chunks — NOT one getInfo per point."""
    wc = ee.Image("ESA/WorldCover/v200/2021")
    fractions = [0.0] * len(candidates)

    for start in range(0, len(candidates), batch_size):
        chunk = candidates[start : start + batch_size]
        feats = [
            ee.Feature(s1.plot_geometry(lon, lat), {"idx": start + i})
            for i, (lon, lat) in enumerate(chunk)
        ]
        fc = ee.FeatureCollection(feats)
        result = wc.reduceRegions(collection=fc, reducer=ee.Reducer.frequencyHistogram(), scale=10).getInfo()
        for f in result["features"]:
            props = f["properties"]
            hist = props.get("histogram", {})
            total = sum(hist.values())
            frac = (hist.get(CROPLAND_WORLDCOVER_CLASS, 0.0) / total) if total > 0 else 0.0
            fractions[props["idx"]] = frac
        log(f"  worldcover batch {start}-{start + len(chunk) - 1}: done ({len(fractions)} total so far)")
    return fractions


def sample_plots(n_target=300, seed=42, log=print):
    """Full pipeline: grid -> cropland filter -> fixed-seed random subsample.
    Returns a DataFrame with columns name,lat,lon,role,note."""
    candidates = generate_grid()
    log(f"grid: {len(candidates)} candidates at ~{GRID_SPACING_M}m spacing")

    fractions = batch_cropland_fractions(candidates, log=log)
    qualifying = [
        (lon, lat, frac) for (lon, lat), frac in zip(candidates, fractions) if frac >= CROPLAND_FRACTION_MIN
    ]
    log(f"qualifying (cropland >= {CROPLAND_FRACTION_MIN:.0%}): {len(qualifying)} / {len(candidates)}")

    rng = random.Random(seed)
    chosen = qualifying if len(qualifying) <= n_target else rng.sample(qualifying, n_target)
    chosen.sort(key=lambda t: (t[1], t[0]))  # lat, lon for a stable, readable order
    log(f"sampled: {len(chosen)} (seed={seed})")

    rows = [
        {
            "name": f"mada_{i:04d}",
            "lat": lat,
            "lon": lon,
            "role": "paddy_candidate",
            "note": f"auto-sampled; WorldCover cropland {frac:.1%}",
        }
        for i, (lon, lat, frac) in enumerate(chosen, start=1)
    ]
    return pd.DataFrame(rows)
