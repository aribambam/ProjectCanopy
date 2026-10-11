"""Radar for a plot outline drawn by a loan officer (dashboard "Check a plot").

One outline in, one Sentinel-1 series out: VH and VV averaged over the
outline per pass, exactly as the 250 m boxes are averaged (mean of dB, 10 m,
both orbits). The only Earth Engine call the dashboard makes for drawn plots;
results are cached under data/drawn/ by a hash of the outline, so a plot is
pulled once.

Also serves Fields of The World outlines near MADA, so the officer can pick a
field instead of drawing one (FTW: CC-BY-4.0, AI-predicted, not surveyed
parcels).
"""

import hashlib
import json
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
import shapely
from shapely.geometry import mapping, shape

DRAWN_DIR = Path("data/drawn")
FTW_ALL = Path("data/boundaries/ftw_malaysia.parquet")
FTW_MADA = Path("data/boundaries/ftw_mada.parquet")
ARCHIVE_START = "2021-01-01"
CHUNK_DAYS = 180
WORKERS = 4
M_PER_DEG = 111_320


def area_ha(geom) -> float:
    """Area of a lon/lat polygon in hectares (local equirectangular
    projection at its centroid; error well under 1% at plot size)."""
    lat0 = geom.centroid.y
    k = np.cos(np.radians(lat0))
    proj = shapely.transform(geom, lambda xy: np.column_stack([xy[:, 0] * M_PER_DEG * k, xy[:, 1] * M_PER_DEG]))
    return float(proj.area / 1e4)


def outline_key(geom) -> str:
    coords = json.dumps(mapping(shapely.set_precision(geom, 1e-7)), sort_keys=True)
    return hashlib.sha1(coords.encode()).hexdigest()[:16]


def _retry(fn, *a):
    import ee

    for attempt in range(6):
        try:
            return fn(*a)
        except ee.EEException as e:
            if "concurrent" not in str(e) and "429" not in str(e) or attempt == 5:
                raise
            time.sleep(5 * (attempt + 1))


def radar_series(geom, end: str) -> tuple:
    """(series DataFrame, from_cache). end is exclusive (YYYY-MM-DD)."""
    key = outline_key(geom)
    path = DRAWN_DIR / f"{key}_{end}.parquet"
    if path.exists():
        return pd.read_parquet(path), True

    import ee

    from canopy.data import sentinel1 as s1
    from canopy.data.bulk_extraction import _clean_chunk_df, _date_chunks, _reduce_batch, merge_duplicate_passes

    s1.init()
    ee_geom = ee.Geometry(mapping(geom))
    fc = ee.FeatureCollection([ee.Feature(ee_geom, {"plot": key})])
    chunks = list(_date_chunks(ARCHIVE_START, end, CHUNK_DAYS))
    with ThreadPoolExecutor(WORKERS) as ex:
        parts = list(ex.map(lambda c: _retry(_reduce_batch, fc, c[0], c[1], None, ee_geom.bounds()), chunks))
    df = merge_duplicate_passes(_clean_chunk_df([r for p in parts for r in p]))
    DRAWN_DIR.mkdir(parents=True, exist_ok=True)
    df.to_parquet(path)
    (DRAWN_DIR / f"{key}.json").write_text(json.dumps({"geometry": mapping(geom), "end": end}))
    return df, False


_ftw = None


def _ftw_index(extent):
    """Fields of The World polygons inside extent (lon0, lat0, lon1, lat1),
    cut once from the national file and cached."""
    global _ftw
    if _ftw is None:
        if not FTW_MADA.exists():
            ftw = pd.read_parquet(FTW_ALL, columns=["id", "metrics:area", "confidence", "geometry", "bbox"])
            bb = pd.DataFrame(ftw["bbox"].tolist())
            keep = (bb.xmin < extent[2]) & (bb.xmax > extent[0]) & (bb.ymin < extent[3]) & (bb.ymax > extent[1])
            ftw[keep].drop(columns="bbox").reset_index(drop=True).to_parquet(FTW_MADA)
        ftw = pd.read_parquet(FTW_MADA)
        geoms = shapely.from_wkb(ftw["geometry"].to_numpy())
        _ftw = (ftw.drop(columns="geometry"), geoms, shapely.STRtree(geoms))
    return _ftw


def ftw_outlines(view, extent, limit: int = 600) -> list:
    """GeoJSON features for FTW outlines intersecting view (lon0, lat0, lon1, lat1)."""
    meta, geoms, tree = _ftw_index(extent)
    idx = tree.query(shapely.box(*view), predicate="intersects")[:limit]
    return [{"type": "Feature", "geometry": mapping(geoms[i]),
             "properties": {"ftw_id": str(meta.at[i, "id"]), "area_ha": round(float(meta.at[i, "metrics:area"]) / 1e4, 3),
                            "confidence": None if pd.isna(meta.at[i, "confidence"]) else round(float(meta.at[i, "confidence"]), 1)}}
            for i in idx]


def parse_outline(geojson: dict):
    geom = shape(geojson.get("geometry", geojson))
    if geom.geom_type != "Polygon":
        raise ValueError("Outline must be a single polygon.")
    if not geom.is_valid:
        geom = shapely.make_valid(geom)
        if geom.geom_type != "Polygon":
            raise ValueError("Outline crosses itself. Redraw it without crossing lines.")
    return geom
