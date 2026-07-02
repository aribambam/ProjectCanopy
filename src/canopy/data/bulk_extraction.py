"""Server-side bulk Sentinel-1 extraction for large plot pools (Task 5).

The per-plot `getInfo` loop in extraction.py is fine for 7 plots and
hopeless for ~300 (2 tracks x ~230 images x 300 plots of sequential
blocking calls). Here, one `reduceRegions` call reduces a whole batch of
plot geometries against ONE image at once — the loop is over images (and
date-chunks of images), not over plots. A single Sentinel-1 swath covers
this entire ~55x38km bounding box, so image count doesn't scale with plot
count, only reduceRegions payload size does — hence the plot-batching.

Resumable at the plot level: a plot already cached in `out_dir` is skipped
before any Earth Engine calls are made for it (checked once per batch, not
per date-chunk), so an interrupted run only re-does incomplete batches.
"""

from pathlib import Path

import ee
import pandas as pd

from canopy.data import sentinel1 as s1
from canopy.data.extraction import VH_PHYSICAL_FLOOR_DB, save_plot_timeseries

PLOT_BATCH_SIZE = 50
DATE_CHUNK_DAYS = 90


def _date_chunks(start: str, end: str, chunk_days: int = DATE_CHUNK_DAYS):
    start_ts, end_ts = pd.Timestamp(start), pd.Timestamp(end)
    cur = start_ts
    while cur < end_ts:
        nxt = min(cur + pd.Timedelta(days=chunk_days), end_ts)
        yield cur.strftime("%Y-%m-%d"), nxt.strftime("%Y-%m-%d")
        cur = nxt


def _reduce_batch(fc: ee.FeatureCollection, start: str, end: str) -> list:
    """One batch of plots, one date window, both orbit passes: returns a
    flat list of {plot, date, VV, VH, orbit_pass, relative_orbit} dicts."""
    col = (
        ee.ImageCollection("COPERNICUS/S1_GRD")
        .filterBounds(fc.geometry())
        .filterDate(start, end)
        .filter(ee.Filter.eq("instrumentMode", "IW"))
        .filter(ee.Filter.listContains("transmitterReceiverPolarisation", "VH"))
    )

    def reduce_image(img):
        reduced = img.select(["VV", "VH"]).reduceRegions(
            collection=fc, reducer=ee.Reducer.mean(), scale=10
        )
        return reduced.map(
            lambda f: f.set(
                {
                    "date": img.date().format("YYYY-MM-dd"),
                    "orbit_pass": img.get("orbitProperties_pass"),
                    "relative_orbit": img.get("relativeOrbitNumber_start"),
                }
            )
        )

    flat = col.map(reduce_image).flatten()
    result = flat.getInfo()
    return [f["properties"] for f in result["features"]]


def extract_plots_bulk(
    plots_df: pd.DataFrame,
    start: str,
    end: str,
    out_dir: Path = Path("data/timeseries"),
    batch_size: int = PLOT_BATCH_SIZE,
    date_chunk_days: int = DATE_CHUNK_DAYS,
    log=print,
) -> list:
    """Extracts + caches every plot in plots_df (columns: name, lat, lon)
    not already present in out_dir. Returns the list of plot names written
    this run (already-cached plots are skipped and not included)."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    already_cached = {p.stem for p in out_dir.glob("*.parquet")}

    todo = plots_df[~plots_df["name"].isin(already_cached)].reset_index(drop=True)
    log(f"{len(plots_df)} plots total, {len(already_cached & set(plots_df['name']))} already cached, {len(todo)} to extract")

    written = []
    for batch_start in range(0, len(todo), batch_size):
        batch = todo.iloc[batch_start : batch_start + batch_size]
        log(f"batch {batch_start}-{batch_start + len(batch) - 1} ({len(batch)} plots)...")

        feats = [
            ee.Feature(s1.plot_geometry(row.lon, row.lat), {"plot": row["name"]})
            for _, row in batch.iterrows()
        ]
        fc = ee.FeatureCollection(feats)

        rows_by_plot = {name: [] for name in batch["name"]}
        for chunk_start, chunk_end in _date_chunks(start, end, date_chunk_days):
            props_list = _reduce_batch(fc, chunk_start, chunk_end)
            for p in props_list:
                rows_by_plot[p["plot"]].append(p)
            log(f"  {chunk_start}..{chunk_end}: +{len(props_list)} rows")

        for name in batch["name"]:
            rows = rows_by_plot[name]
            if not rows:
                df = pd.DataFrame(columns=["date", "VV", "VH", "orbit_pass", "relative_orbit"])
            else:
                df = pd.DataFrame(rows)[["date", "VV", "VH", "orbit_pass", "relative_orbit"]]
                df["date"] = pd.to_datetime(df["date"])
                df = df.dropna(subset=["VH"])
                df = df[df["VH"] >= VH_PHYSICAL_FLOOR_DB]
                df = df.sort_values(["orbit_pass", "relative_orbit", "date"]).reset_index(drop=True)
            save_plot_timeseries(df, name, out_dir=out_dir)
            written.append(name)
        log(f"batch {batch_start}-{batch_start + len(batch) - 1}: wrote {len(batch)} plot files")

    return written
