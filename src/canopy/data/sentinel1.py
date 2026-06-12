"""Sentinel-1 SAR time-series extraction per plot, via Google Earth Engine.

Backscatter physics for rice (see docs/sentinel1-feature-set.md):
flooded paddy -> VH minimum (transplanting); canopy growth -> VH rise;
harvest -> VH drop. One dip-rise-peak-drop = one cropping cycle.
"""

import ee
import pandas as pd

GEE_PROJECT = "project-canopy-499215"


def init(project: str = GEE_PROJECT) -> None:
    ee.Initialize(project=project)


def plot_geometry(lon: float, lat: float, half_side_m: float = 125) -> ee.Geometry:
    """Square plot boundary around a center point (prototype stand-in for
    registry-derived parcel polygons)."""
    return ee.Geometry.Point([lon, lat]).buffer(half_side_m).bounds()


def s1_timeseries(
    geom: ee.Geometry,
    start: str,
    end: str,
    orbit_pass: str = "DESCENDING",
) -> pd.DataFrame:
    """Mean VV/VH backscatter (dB) over a plot for every Sentinel-1 pass.

    Restricted to a single orbit direction: ascending and descending passes
    view the ground at different angles, and mixing them adds level shifts
    that look like crop change but aren't.
    """
    col = (
        ee.ImageCollection("COPERNICUS/S1_GRD")
        .filterBounds(geom)
        .filterDate(start, end)
        .filter(ee.Filter.eq("instrumentMode", "IW"))
        .filter(ee.Filter.eq("orbitProperties_pass", orbit_pass))
        .filter(ee.Filter.listContains("transmitterReceiverPolarisation", "VH"))
    )

    def per_image(img):
        stats = img.select(["VV", "VH"]).reduceRegion(
            reducer=ee.Reducer.mean(), geometry=geom, scale=10
        )
        return ee.Feature(
            None,
            {
                "date": img.date().format("YYYY-MM-dd"),
                "VV": stats.get("VV"),
                "VH": stats.get("VH"),
                "orbit": img.get("relativeOrbitNumber_start"),
            },
        )

    feats = col.map(per_image).getInfo()["features"]
    rows = [f["properties"] for f in feats]
    df = pd.DataFrame(rows)
    if df.empty:
        return df
    df["date"] = pd.to_datetime(df["date"])
    return df.dropna(subset=["VH"]).sort_values("date").reset_index(drop=True)


def landcover_check(geom: ee.Geometry) -> dict:
    """Fraction of plot pixels per ESA WorldCover class — sanity check that a
    candidate plot is actually cropland (class 40) before trusting features."""
    wc = ee.Image("ESA/WorldCover/v200/2021")
    hist = wc.reduceRegion(
        reducer=ee.Reducer.frequencyHistogram(), geometry=geom, scale=10
    ).get("Map")
    counts = ee.Dictionary(hist).getInfo()
    total = sum(counts.values())
    return {k: round(v / total, 3) for k, v in counts.items()}
