"""Find the fields around a point automatically (2026-11-23): "Find fields here" on the plot check.

The project's field outlines (data/fieldlevel_s2/fields.json) were cut from a segmentation of every clear Sentinel-2
date (notebooks/s2_outlines.py: neighbouring 10 m pixels with the same history over the dates are one field;
Felzenszwalb segmentation, the split setting k chosen without looking at results; a field is paddy if it reaches
NDVI 0.6 and drops to 0.3). Only the fields whose centre lay in a sampled 250 m block were kept. This runs the same
method, with the same settings, on the 2 km tile under a point and returns the paddy fields near it, so an officer
can outline a new applicant's fields where no outline was kept. Nothing is downloaded: only tiles already on disk.

E4 seal: only images from before 20 Mar 2026 are read (the tiles also hold later dates, added by the E4 pull; those
files are never opened). The stored outlines were cut in Oct from dates to June 2026, so a field found here can
differ slightly from the stored one in the same place.

Like the stored outlines, these were never checked against surveyed boundaries: the officer checks each one on the
imagery and can adjust its corners.
"""

import importlib.util
import json
from functools import lru_cache
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "data" / "fieldlevel_s2"
RADIUS_M = 400            # fields whose centre lies within this distance of the point
SEAL_DAY = "20260320"     # canopy.reports.served.E4_SEAL_FROM, as tile file names (YYYYMMDD)


@lru_cache(maxsize=1)
def _method():
    spec = importlib.util.spec_from_file_location("s2_outlines", ROOT / "notebooks" / "s2_outlines.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


@lru_cache(maxsize=1)
def _grid() -> dict:
    return json.loads((OUT / "grid.json").read_text())


def tile_at(lat: float, lon: float):
    """(tile, x, y) for a point: the tile whose 2 km core holds it, or (None, x, y) if no tile is on disk there."""
    from rasterio.warp import transform
    M, G = _method(), _grid()
    (x,), (y,) = transform("EPSG:4326", M.CRS, [lon], [lat])
    tx = int((x - (G["x0"] + M.MARGIN_M)) // M.CORE_M)
    ty = int(((G["y1"] - M.MARGIN_M) - y) // M.CORE_M)
    t = f"t{tx:03d}_{ty:03d}"
    ok = t in G["tiles"] and any((OUT / "tiles" / t).glob("*.npy"))
    return (t if ok else None), x, y


@lru_cache(maxsize=4)
def segment_tile(tile: str):
    """(labels, paddy flags, pixel counts, days used) for one tile, images before the seal only."""
    M = _method()
    files = sorted(p for p in (OUT / "tiles" / tile).glob("*.npy") if p.stem < SEAL_DAY)
    if not files:
        raise FileNotFoundError(f"no images before the seal for {tile}")
    s2 = np.stack([np.load(p) for p in files]).astype(np.float32)
    f, valid, ndvi = M.features(s2)
    wr, wd = M.edge_weights(f, valid)
    k = json.loads((OUT / "k.json").read_text())["k"]
    lab = M.felzenszwalb(wr, wd, k)
    n = lab.max() + 1
    med = np.full((len(ndvi), n), np.nan)
    for t in range(len(ndvi)):
        m = valid[t]
        idx = lab[m]
        order = np.argsort(idx, kind="stable")
        vals, ids = ndvi[t][m][order], idx[order]
        starts = np.r_[0, np.nonzero(np.diff(ids))[0] + 1]
        segs = ids[starts]
        med[t, segs] = [np.median(v) for v in np.split(vals, starts[1:])]
    with np.errstate(all="ignore"):
        hi, lo = np.nanpercentile(med, 90, axis=0), np.nanpercentile(med, 10, axis=0)
    paddy = (hi >= M.PADDY_GREEN) & (lo <= M.PADDY_BARE)
    return lab, paddy, np.bincount(lab.ravel(), minlength=n), len(files)


def find_fields(lat: float, lon: float) -> dict:
    """{tile, days, features: GeoJSON paddy fields >= 0.2 ha with their centre within RADIUS_M of the point}.
    tile is None when no imagery is on disk there."""
    import shapely
    from rasterio.features import shapes
    from rasterio.transform import from_origin
    from rasterio.warp import transform_geom
    from shapely.geometry import mapping, shape

    M, G = _method(), _grid()
    tile, x, y = tile_at(lat, lon)
    if tile is None:
        return {"tile": None, "days": 0, "features": []}
    lab, paddy, npx, days = segment_tile(tile)
    c0, r0 = G["tiles"][tile]
    tf = from_origin(G["x0"] + c0 * 10, G["y1"] - r0 * 10, 10, 10)
    # candidate fields: paddy, big enough, with a pixel within reach of the point (cheap) ...
    rows, cols = np.indices(lab.shape)
    px, py = G["x0"] + (c0 + cols + .5) * 10, G["y1"] - (r0 + rows + .5) * 10
    near = np.hypot(px - x, py - y) <= RADIUS_M + 300
    cand = [s for s in np.unique(lab[near]) if paddy[s] and npx[s] * 100 / 1e4 >= M.MIN_HA]
    out = []
    if cand:
        mask = np.isin(lab, cand)
        polys = {}
        for geom, v in shapes(lab.astype(np.int32), mask=mask, transform=tf):
            polys.setdefault(int(v), []).append(shape(geom))
        for s, parts in polys.items():
            g = shapely.union_all(parts)
            c = g.centroid
            if np.hypot(c.x - x, c.y - y) > RADIUS_M or g.geom_type != "Polygon":
                continue
            ll = transform_geom(M.CRS, "EPSG:4326", mapping(g))
            out.append({"type": "Feature", "geometry": ll,
                        "properties": {"id": f"{tile}:{s}", "area_ha": round(g.area / 1e4, 2),
                                       "metres": int(round(np.hypot(c.x - x, c.y - y)))}})
    out.sort(key=lambda f: f["properties"]["metres"])
    return {"tile": tile, "days": days, "features": out}
