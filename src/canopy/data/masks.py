"""Keep non-crop surfaces out of a plot's radar average.

Plots are 250 m squares around grid points, not parcels, so a square can take
in roads, verges and buildings. Those surfaces barely change through a season,
so averaging them in flattens the crop curve (smaller rise, slower growth) --
plausibly reading as a weaker crop. Two tools:

- cropland_mask(): per-pixel ESA WorldCover (2021) cropland (class 40) mask,
  cheap enough to apply to every image;
- road_free_geometries() / road_strips(): plot shapes with buffered
  OpenStreetMap road centrelines (notebooks/fetch_osm_roads.py) cut out,
  computed once up front -- painting the roads per image was far too slow.

ROAD_BUFFER_M is an assumption, not a measurement: OSM stores centrelines
only, so 10 m each side is meant to cover a typical rural road plus the
radar pixels that straddle its edge. OSM coverage is incomplete, so unmapped
roads and farm tracks still get through. This is a mitigation for the
missing parcel boundaries, not a substitute for them.
"""

import json
from pathlib import Path

import ee

OSM_ROADS_PATH = Path("data/osm/roads_near_plots.geojson")
ROAD_BUFFER_M = 10
WORLDCOVER_CROPLAND = 40
# OSM highway values that are not vehicle surfaces in practice.
IGNORED_HIGHWAYS = {"footway", "path", "steps", "pedestrian", "bridleway", "cycleway"}


def cropland_mask() -> ee.Image:
    """1 where ESA WorldCover (2021) says cropland. Cheap to apply per image."""
    return ee.Image("ESA/WorldCover/v200/2021").select("Map").eq(WORLDCOVER_CROPLAND).rename("keep")


def _road_lines(roads_path: Path = OSM_ROADS_PATH) -> list:
    """(xmin, xmax, ymin, ymax, coords) per mapped vehicle road."""
    gj = json.loads(Path(roads_path).read_text())
    out = []
    for f in gj["features"]:
        if f["properties"]["highway"] in IGNORED_HIGHWAYS:
            continue
        xs = [c[0] for c in f["geometry"]["coordinates"]]
        ys = [c[1] for c in f["geometry"]["coordinates"]]
        out.append((min(xs), max(xs), min(ys), max(ys), f["geometry"]["coordinates"]))
    return out


def road_strips(lon: float, lat: float, roads: list, buffer_m: float = ROAD_BUFFER_M,
                near_deg: float = 0.004):
    """Buffered strips of the mapped roads whose bounding box comes near the
    point, as one ee.Geometry -- or None if no road is near."""
    near = [c for x0, x1, y0, y1, c in roads
            if x0 - near_deg <= lon <= x1 + near_deg and y0 - near_deg <= lat <= y1 + near_deg]
    return ee.Geometry.MultiLineString(near).buffer(buffer_m, 1) if near else None


def road_free_geometries(plots_df, plot_geometry, roads_path: Path = OSM_ROADS_PATH,
                         buffer_m: float = ROAD_BUFFER_M) -> dict:
    """Each plot's square minus buffered OSM road strips, computed once.

    Painting thousands of buffered roads inside every per-image reduction is
    far too slow; cutting the roads out of the plot geometry up front gives
    the same pixels for a fraction of the cost.
    """
    roads = _road_lines(roads_path)
    out = {}
    for r in plots_df.itertuples(index=False):
        box = plot_geometry(r.lon, r.lat)
        cut = road_strips(r.lon, r.lat, roads, buffer_m)
        out[r.name] = box.difference(cut, 1) if cut is not None else box
    return out


def retained_fraction(plots_df, mask: ee.Image, plot_geometry) -> dict:
    """Share of each plot's 10 m pixels the mask keeps (one server call)."""
    fc = ee.FeatureCollection([
        ee.Feature(plot_geometry(r.lon, r.lat), {"plot": r.name}) for r in plots_df.itertuples(index=False)
    ])
    out = mask.reduceRegions(collection=fc, reducer=ee.Reducer.mean(), scale=10).getInfo()
    return {f["properties"]["plot"]: f["properties"].get("mean") for f in out["features"]}
