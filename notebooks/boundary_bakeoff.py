"""Field-boundary bake-off (2026-10-09): which shape should each field's
radar reading be averaged over? No parcel data exists, so five in-house
candidates are compared:

  square250       production: 250 m square around the sample point
  ftw             Fields of The World polygon containing the point
                  (global predictions, CC-BY-4.0); 250 m square where none
  radar_large     radar-schedule segment (SNIC on monthly VH), 160 m seed
                  spacing -> larger segments than the rejected 80 m pilot
  square_x_radar  radar_large clipped to the 250 m square (square AND same field)
  square150       150 m square

Judged by (decided before any result):
  1. the fixed-label robustness harness (same answer key for every shape,
     20 jittered runs): within-season AUC and the decline-5% policy;
  2. pixel homogeneity: mean within-shape standard deviation of VH on
     monthly median composites (2024, ascending) -- lower = more likely one
     field -- reported with the pixel count, since fewer pixels mean noisier
     readings.

Stages (each cached; re-run to resume):
  .venv/bin/python notebooks/boundary_bakeoff.py outlines
  .venv/bin/python notebooks/boundary_bakeoff.py extract [method]   (one method per process to parallelise)
  .venv/bin/python notebooks/boundary_bakeoff.py homogeneity
"""

import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import ee
import pandas as pd

sys.path.insert(0, "src")

from canopy.data import sentinel1 as s1
from canopy.data.boundaries import build_outlines
from canopy.data.bulk_extraction import extract_plots_bulk
from canopy.data.plots import load_mada_candidates

BOUND_DIR = Path("data/boundaries")
OUT_ROOT = Path("data/bakeoff")
START, END = "2021-01-01", "2026-06-29"     # same span as production (last reading 2026-06-28)
METHODS = ["square250", "ftw", "radar_large", "square_x_radar", "square150"]


def geometries(method: str, plots) -> dict:
    if method == "square250":
        return {r.name: s1.plot_geometry(r.lon, r.lat) for r in plots.itertuples(index=False)}
    if method == "square150":
        return {r.name: s1.plot_geometry(r.lon, r.lat, half_side_m=75) for r in plots.itertuples(index=False)}
    if method == "ftw":
        ftw = json.loads((BOUND_DIR / "ftw_outlines.json").read_text())
        return {r.name: ee.Geometry(ftw[r.name]["geometry"]) if r.name in ftw else s1.plot_geometry(r.lon, r.lat)
                for r in plots.itertuples(index=False)}
    path = BOUND_DIR / f"outlines_{method}.json"
    outl = json.loads(path.read_text())
    return {n: ee.Geometry(o["geometry"]) for n, o in outl.items()}


def stage_outlines(plots):
    for method, clip in (("radar_large", False), ("square_x_radar", True)):
        path = BOUND_DIR / f"outlines_{method}.json"
        if path.exists():
            print(f"{method}: cached"); continue
        build_outlines(plots, seed_spacing_px=16, clip_to_square=clip, out_path=path)


def stage_extract(plots, only=None):
    for method in ([only] if only else METHODS[1:]):   # square250 = data/timeseries (production), not re-extracted
        out = OUT_ROOT / method
        print(f"== {method}")
        extract_plots_bulk(plots, START, END, out_dir=out, geometries=geometries(method, plots))


def stage_homogeneity(plots):
    start = ee.Date("2024-01-01")
    col = (ee.ImageCollection("COPERNICUS/S1_GRD").filterDate("2024-01-01", "2025-01-01")
           .filter(ee.Filter.eq("instrumentMode", "IW")).filter(ee.Filter.eq("orbitProperties_pass", "ASCENDING"))
           .filter(ee.Filter.listContains("transmitterReceiverPolarisation", "VH")).select("VH"))
    months = ee.ImageCollection.fromImages(ee.List.sequence(0, 11).map(
        lambda m: col.filterDate(start.advance(m, "month"), start.advance(ee.Number(m).add(1), "month")).median()))
    stack = months.toBands()
    red = ee.Reducer.stdDev().combine(ee.Reducer.count(), sharedInputs=True)
    rows = []
    for method in METHODS:
        geoms = geometries(method, plots)
        names = list(geoms)
        def chunk(i):
            fc = ee.FeatureCollection([ee.Feature(geoms[n], {"plot": n}) for n in names[i:i + 100]])
            res = stack.reduceRegions(fc, red, 10).getInfo()["features"]
            out = []
            for f in res:
                p = f["properties"]
                sds = [v for k, v in p.items() if k.endswith("_stdDev") and v is not None]
                cnt = [v for k, v in p.items() if k.endswith("_count") and v is not None]
                out.append({"method": method, "plot": p["plot"], "vh_pixel_sd": sum(sds) / len(sds) if sds else None,
                            "pixels": max(cnt) if cnt else None})
            return out
        with ThreadPoolExecutor(4) as pool:
            for part in pool.map(chunk, range(0, len(names), 100)):
                rows += part
        print(method, "done", flush=True)
    df = pd.DataFrame(rows)
    df.to_csv("data/evaluation/bakeoff_homogeneity.csv", index=False)
    print(df.groupby("method")[["vh_pixel_sd", "pixels"]].median().round(2))


if __name__ == "__main__":
    s1.init()
    plots = load_mada_candidates()
    if sys.argv[1] == "extract" and len(sys.argv) > 2:   # one method, so methods can run in parallel
        stage_extract(plots, sys.argv[2])
    else:
        {"outlines": stage_outlines, "extract": stage_extract, "homogeneity": stage_homogeneity}[sys.argv[1]](plots)
