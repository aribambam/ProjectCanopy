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
import numpy as np
import pandas as pd

from canopy.data import sentinel1 as s1
from canopy.data.extraction import VH_PHYSICAL_FLOOR_DB, save_plot_timeseries

PLOT_BATCH_SIZE = 50
DATE_CHUNK_DAYS = 90


def merge_duplicate_passes(df: pd.DataFrame) -> pd.DataFrame:
    """One reading per (date, orbit_pass, relative_orbit).

    Where two Sentinel-1 slices of the same pass overlap a plot, the archive
    returns the pass twice (seen 2026-10-03: 5 of 284 newly extracted plots,
    up to 159 duplicated dates). Duplicates would double-count dates in the
    smoothing and dip search, so they are averaged into one reading. The
    original 300 plots never had them: their two-step extraction ended in
    extend_plots_backward, which de-duplicates.
    """
    keys = ["date", "orbit_pass", "relative_orbit"]
    if not df.duplicated(keys).any():
        return df.sort_values(["orbit_pass", "relative_orbit", "date"]).reset_index(drop=True)
    merged = df.groupby(keys, as_index=False)[["VV", "VH"]].mean()
    return merged[["date", "VV", "VH", "orbit_pass", "relative_orbit"]].sort_values(
        ["orbit_pass", "relative_orbit", "date"]).reset_index(drop=True)


def _date_chunks(start: str, end: str, chunk_days: int = DATE_CHUNK_DAYS):
    start_ts, end_ts = pd.Timestamp(start), pd.Timestamp(end)
    cur = start_ts
    while cur < end_ts:
        nxt = min(cur + pd.Timedelta(days=chunk_days), end_ts)
        yield cur.strftime("%Y-%m-%d"), nxt.strftime("%Y-%m-%d")
        cur = nxt


def _reduce_batch(fc: ee.FeatureCollection, start: str, end: str, pixel_mask: ee.Image = None,
                  bounds: ee.Geometry = None, linear_power: bool = False) -> list:
    """One batch of plots, one date window, both orbit passes: returns a
    flat list of {plot, date, VV, VH, orbit_pass, relative_orbit} dicts.

    pixel_mask: optional 0/1 image; only pixels where it is 1 enter the plot
    mean (e.g. canopy.data.masks.cropland_mask). None
    keeps the original whole-box behaviour exactly.

    linear_power: average backscatter in linear power units and convert the
    mean back to dB, instead of averaging dB values. The archive is in dB;
    a mean of logs is pulled down by dark speckle pixels, which matters most
    for small shapes. False keeps the original (mean of dB) exactly."""
    col = (
        ee.ImageCollection("COPERNICUS/S1_GRD")
        # Irregular plot shapes can't be unioned without an error margin;
        # callers passing custom geometries give a simple bounding box instead.
        .filterBounds(bounds if bounds is not None else fc.geometry())
        .filterDate(start, end)
        .filter(ee.Filter.eq("instrumentMode", "IW"))
        .filter(ee.Filter.listContains("transmitterReceiverPolarisation", "VH"))
    )

    def reduce_image(img):
        bands = img.select(["VV", "VH"])
        if linear_power:
            bands = ee.Image(10).pow(bands.divide(10))
        if pixel_mask is not None:
            bands = bands.updateMask(pixel_mask)
        reduced = bands.reduceRegions(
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
    pixel_mask: ee.Image = None,
    geometries: dict = None,
    linear_power: bool = False,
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

        # geometries: optional {plot name: ee.Geometry} to average over instead
        # of the default 250 m square (e.g. canopy.data.masks.road_free_geometries).
        feats = [
            ee.Feature(
                geometries[row["name"]] if geometries else s1.plot_geometry(row.lon, row.lat),
                {"plot": row["name"]},
            )
            for _, row in batch.iterrows()
        ]
        fc = ee.FeatureCollection(feats)
        bounds = None
        if geometries:
            bounds = ee.Geometry.Rectangle([batch["lon"].min() - 0.01, batch["lat"].min() - 0.01,
                                            batch["lon"].max() + 0.01, batch["lat"].max() + 0.01])

        rows_by_plot = {name: [] for name in batch["name"]}
        for chunk_start, chunk_end in _date_chunks(start, end, date_chunk_days):
            props_list = _reduce_batch(fc, chunk_start, chunk_end, pixel_mask=pixel_mask, bounds=bounds,
                                       linear_power=linear_power)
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
                if linear_power:
                    df = df[(df["VH"] > 0) & (df["VV"] > 0)]
                    df["VH"] = 10 * np.log10(df["VH"].astype(float))
                    df["VV"] = 10 * np.log10(df["VV"].astype(float))
                df = df[df["VH"] >= VH_PHYSICAL_FLOOR_DB]
                df = merge_duplicate_passes(df)
            save_plot_timeseries(df, name, out_dir=out_dir)
            written.append(name)
        log(f"batch {batch_start}-{batch_start + len(batch) - 1}: wrote {len(batch)} plot files")

    return written


def _clean_chunk_df(rows: list) -> pd.DataFrame:
    if not rows:
        return pd.DataFrame(columns=["date", "VV", "VH", "orbit_pass", "relative_orbit"])
    df = pd.DataFrame(rows)[["date", "VV", "VH", "orbit_pass", "relative_orbit"]]
    df["date"] = pd.to_datetime(df["date"])
    df = df.dropna(subset=["VH"])
    df = df[df["VH"] >= VH_PHYSICAL_FLOOR_DB]
    return df


def extend_plots_backward(
    plots_df: pd.DataFrame,
    new_start: str,
    out_dir: Path = Path("data/timeseries"),
    batch_size: int = PLOT_BATCH_SIZE,
    date_chunk_days: int = DATE_CHUNK_DAYS,
    log=print,
) -> list:
    """Extends each plot's cached parquet backward to `new_start` (Task 6b).

    Extracts ONLY the [new_start, existing_cache_min) gap and concatenates
    it with what's already cached — never re-extracts or discards the
    existing range. A plot whose cache already starts at/before new_start
    is skipped entirely (resumable, same convention as extract_plots_bulk).

    All plots in this project share one cached start date in practice (one
    bulk extraction run wrote them all with the same `start`), so this
    fetches the gap once per batch using that shared boundary rather than
    per-plot date ranges — cheaper and simpler. Asserts that assumption
    holds (fails loudly, doesn't silently mis-extend) rather than quietly
    assuming it.
    """
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    new_start_ts = pd.Timestamp(new_start)
    # Satellite passes are ~12 days apart, so the cache's actual min date is
    # essentially never exactly new_start — comparing with a tolerance
    # avoids re-querying a harmless near-empty residual gap on every re-run.
    already_extended_tolerance_days = 15

    existing_by_plot = {}
    existing_mins = set()
    todo_names = []
    for name in plots_df["name"]:
        path = out_dir / f"{name}.parquet"
        existing_df = pd.read_parquet(path) if path.exists() else pd.DataFrame(
            columns=["date", "VV", "VH", "orbit_pass", "relative_orbit"]
        )
        existing_by_plot[name] = existing_df
        existing_min = existing_df["date"].min() if len(existing_df) else None
        if existing_min is None or (existing_min - new_start_ts).days > already_extended_tolerance_days:
            todo_names.append(name)
            existing_mins.add(existing_min)

    log(f"{len(plots_df)} plots total, {len(plots_df) - len(todo_names)} already extend to "
        f"{new_start} or earlier, {len(todo_names)} to extend")
    if not todo_names:
        return []

    non_null_mins = {m for m in existing_mins if m is not None}
    if len(non_null_mins) > 1:
        raise ValueError(
            f"Plots to extend have inconsistent cache start dates {sorted(non_null_mins)} — "
            "the shared-boundary assumption this function relies on doesn't hold; "
            "extend per-plot date ranges instead of using this fast path."
        )
    gap_end = non_null_mins.pop().strftime("%Y-%m-%d") if non_null_mins else pd.Timestamp.today().strftime("%Y-%m-%d")

    todo = plots_df[plots_df["name"].isin(todo_names)].reset_index(drop=True)
    written = []
    for batch_start in range(0, len(todo), batch_size):
        batch = todo.iloc[batch_start : batch_start + batch_size]
        log(f"batch {batch_start}-{batch_start + len(batch) - 1} ({len(batch)} plots), "
            f"gap {new_start}..{gap_end}...")

        feats = [
            ee.Feature(s1.plot_geometry(row.lon, row.lat), {"plot": row["name"]})
            for _, row in batch.iterrows()
        ]
        fc = ee.FeatureCollection(feats)

        rows_by_plot = {name: [] for name in batch["name"]}
        for chunk_start, chunk_end in _date_chunks(new_start, gap_end, date_chunk_days):
            props_list = _reduce_batch(fc, chunk_start, chunk_end)
            for p in props_list:
                rows_by_plot[p["plot"]].append(p)
            log(f"  {chunk_start}..{chunk_end}: +{len(props_list)} rows")

        for name in batch["name"]:
            new_df = merge_duplicate_passes(_clean_chunk_df(rows_by_plot[name]))
            combined = pd.concat([new_df, existing_by_plot[name]], ignore_index=True)
            combined = combined.drop_duplicates(subset=["date", "orbit_pass", "relative_orbit"])
            combined = combined.sort_values(["orbit_pass", "relative_orbit", "date"]).reset_index(drop=True)
            save_plot_timeseries(combined, name, out_dir=out_dir)
            written.append(name)
        log(f"batch {batch_start}-{batch_start + len(batch) - 1}: extended {len(batch)} plot files")

    return written
