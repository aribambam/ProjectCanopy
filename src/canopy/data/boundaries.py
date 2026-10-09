"""Field outlines drawn from the radar itself (no parcel data exists).

Pixels that flood, grow and are harvested on the same schedule are grouped
into one outline: SNIC superpixel segmentation over 24 monthly-median
Sentinel-1 VH bands (ascending track, 2024-2025), inside an 800 m window
around each sample point. The outline is the segment containing the point,
with mapped OSM roads cut out. This is a "management unit" -- land farmed as
one block -- not a legal parcel or a specific farmer's holding.

Chosen after a 7-field pilot (see the before/after note in the FYP folder)
over Fields of The World polygons (missing for 2 of 7 points) and
Sentinel-2 appearance segments (smallest, sometimes clipped).

Safeguards, each recorded per plot so nothing is silent:
- outline smaller than MIN_AREA_HA  -> too few pixels, radar too speckly
- outline less than MIN_CROPLAND_SHARE WorldCover cropland -> probably not paddy
Either failure falls back to the road-masked 250 m square.
"""

import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import ee

from canopy.data.masks import WORLDCOVER_CROPLAND, _road_lines, road_free_geometries, road_strips
from canopy.data.sentinel1 import plot_geometry

OUTLINES_PATH = Path("data/boundaries/field_outlines.json")
WINDOW_HALF_M = 400
SEED_SPACING_PX = 8        # one SNIC seed every 80 m
COMPACTNESS = 0.5
SEGMENT_START, SEGMENT_END = "2024-01-01", "2026-01-01"
MIN_AREA_HA = 0.25
MIN_CROPLAND_SHARE = 0.8


def _monthly_vh(aoi):
    col = (ee.ImageCollection("COPERNICUS/S1_GRD").filterBounds(aoi).filterDate(SEGMENT_START, SEGMENT_END)
           .filter(ee.Filter.eq("instrumentMode", "IW")).filter(ee.Filter.eq("orbitProperties_pass", "ASCENDING"))
           .select("VH"))
    start = ee.Date(SEGMENT_START)
    months = ee.List.sequence(0, 23)
    imgs = months.map(lambda m: col.filterDate(start.advance(m, "month"), start.advance(ee.Number(m).add(1), "month"))
                      .median().rename(ee.String("m").cat(ee.Number(m).format("%02d"))))
    return ee.ImageCollection.fromImages(imgs).toBands()


def radar_segment(lon: float, lat: float, seed_spacing_px: int = SEED_SPACING_PX) -> ee.Geometry:
    pt = ee.Geometry.Point([lon, lat])
    aoi = plot_geometry(lon, lat, WINDOW_HALF_M)
    snic = ee.Algorithms.Image.Segmentation.SNIC(
        image=_monthly_vh(aoi), compactness=COMPACTNESS, connectivity=8, neighborhoodSize=64,
        seeds=ee.Algorithms.Image.Segmentation.seedGrid(seed_spacing_px),
    ).select("clusters")
    cid = snic.reduceRegion(ee.Reducer.first(), pt, 10).get("clusters")
    vec = snic.eq(ee.Number(cid)).selfMask().clip(aoi).reduceToVectors(
        geometry=aoi, scale=10, geometryType="polygon", maxPixels=1e8)
    return ee.Feature(vec.filterBounds(pt).first()).geometry()


def _one(row, road_cut: ee.Geometry, seed_spacing_px: int = SEED_SPACING_PX, clip_to: ee.Geometry = None):
    """Returns {plot, method, geometry (GeoJSON), area_ha, cropland_share, reason}."""
    name, lon, lat = row
    cropland = ee.Image("ESA/WorldCover/v200/2021").select("Map").eq(WORLDCOVER_CROPLAND)
    try:
        seg = radar_segment(lon, lat, seed_spacing_px)
        if road_cut is not None:
            seg = seg.difference(road_cut, 1)
        if clip_to is not None:
            seg = seg.intersection(clip_to, 1)
        info = ee.Dictionary({
            "geometry": seg,
            "area": seg.area(1),
            "crop": cropland.reduceRegion(ee.Reducer.mean(), seg, 10).get("Map"),
        }).getInfo()
        area_ha = info["area"] / 1e4
        crop = info["crop"] if info["crop"] is not None else 0.0
        if area_ha < MIN_AREA_HA:
            reason = f"segment {area_ha:.2f} ha < {MIN_AREA_HA} ha"
        elif crop < MIN_CROPLAND_SHARE:
            reason = f"segment only {crop:.0%} cropland"
        else:
            return {"plot": name, "method": "radar_segment", "geometry": info["geometry"],
                    "area_ha": round(area_ha, 3), "cropland_share": round(crop, 3), "reason": None}
    except ee.EEException as exc:
        reason = f"segmentation failed: {exc}"
    return {"plot": name, "method": "masked_square", "geometry": None, "area_ha": None,
            "cropland_share": None, "reason": reason}


def build_outlines(plots_df, workers: int = 8, log=print, seed_spacing_px: int = SEED_SPACING_PX,
                   clip_to_square: bool = False, out_path: Path = OUTLINES_PATH) -> dict:
    """One outline per plot; failures fall back to the road-masked square.
    seed_spacing_px: larger -> bigger segments. clip_to_square: keep only the
    part of the segment inside the 250 m square (square AND same-schedule field)."""
    squares = road_free_geometries(plots_df, plot_geometry)  # fallback shapes
    roads = _road_lines()
    cuts = {r.name: road_strips(r.lon, r.lat, roads, near_deg=0.006) for r in plots_df.itertuples(index=False)}
    rows = [(r.name, r.lon, r.lat) for r in plots_df.itertuples(index=False)]
    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(lambda row: _one(row, cuts[row[0]], seed_spacing_px,
                                                 plot_geometry(row[1], row[2]) if clip_to_square else None), rows))
    fallbacks = [r["plot"] for r in results if r["method"] != "radar_segment"]
    if fallbacks:
        fb_geo = ee.List([squares[n] for n in fallbacks]).getInfo()
        for r in results:
            if r["plot"] in fallbacks:
                r["geometry"] = fb_geo[fallbacks.index(r["plot"])]
    log(f"{len(results) - len(fallbacks)} radar outlines, {len(fallbacks)} fallbacks to masked square")
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps({r["plot"]: r for r in results}))
    return {r["plot"]: r for r in results}
