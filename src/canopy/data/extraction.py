"""Per-plot dual-orbit Sentinel-1 extraction.

Ascending and descending passes are extracted and kept separate end to end —
see the physics note in `sentinel1.s1_timeseries`. Within a pass direction,
multiple `relativeOrbitNumber_start` tracks can cover one plot; each track is
also kept separate. The series key is (plot, orbit_pass, relative_orbit).
"""

from pathlib import Path

import pandas as pd

from canopy.data import sentinel1 as s1

ORBIT_PASSES = ("ASCENDING", "DESCENDING")

# Even flooded paddy (specular, radar-dark) bottoms out around -28 to -30 dB
# in practice; forest never approaches -21. A reading below this is a
# GRD scene artifact (edge/no-data pixels pulled into the plot mean), not
# real backscatter — drop it rather than let it masquerade as a flood dip.
VH_PHYSICAL_FLOOR_DB = -35.0


def extract_plot_timeseries(lon: float, lat: float, start: str, end: str) -> pd.DataFrame:
    """VH/VV series for one plot, both orbit passes, kept as independent tracks."""
    geom = s1.plot_geometry(lon, lat)
    frames = []
    for orbit_pass in ORBIT_PASSES:
        df = s1.s1_timeseries(geom, start, end, orbit_pass=orbit_pass)
        if df.empty:
            continue
        df = df.rename(columns={"orbit": "relative_orbit"})
        df["orbit_pass"] = orbit_pass
        df = df[df["VH"] >= VH_PHYSICAL_FLOOR_DB]
        frames.append(df[["date", "VV", "VH", "orbit_pass", "relative_orbit"]])
    if not frames:
        return pd.DataFrame(columns=["date", "VV", "VH", "orbit_pass", "relative_orbit"])
    return pd.concat(frames, ignore_index=True).sort_values(["orbit_pass", "relative_orbit", "date"]).reset_index(drop=True)


def save_plot_timeseries(df: pd.DataFrame, plot_name: str, out_dir: Path = Path("data/timeseries")) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{plot_name}.parquet"
    df.to_parquet(out_path, index=False)
    return out_path


# Satellite passes are ~12 days apart, so a cache's real min date is
# essentially never exactly `start` — compare with a tolerance rather than
# an exact match (same convention as bulk_extraction.extend_plots_backward).
CACHE_START_TOLERANCE_DAYS = 15


def load_or_extract_plot_timeseries(
    plot_name: str, lon: float, lat: float, start: str, end: str, out_dir: Path = Path("data/timeseries")
) -> pd.DataFrame:
    """Resumable wrapper: loads the cached parquet if it already covers
    `start`, otherwise extracts fresh (and caches the result). Without
    this, every run_layer1.py run would silently re-extract the whole
    archive from Earth Engine even when the cache already has it — fine
    for correctness (same data either way) but wasteful, and exactly what
    Task 6b's backward-extension work was designed to avoid repeating."""
    out_dir = Path(out_dir)
    path = out_dir / f"{plot_name}.parquet"
    if path.exists():
        cached = pd.read_parquet(path)
        if len(cached) and (cached["date"].min() - pd.Timestamp(start)).days <= CACHE_START_TOLERANCE_DAYS:
            return cached
    df = extract_plot_timeseries(lon, lat, start, end)
    save_plot_timeseries(df, plot_name, out_dir=out_dir)
    return df
