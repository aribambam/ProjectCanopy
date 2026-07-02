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
