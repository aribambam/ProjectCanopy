"""CHIRPS daily rainfall per box (pre-registered D2, docs/preregistration-2026-10-30.md).

CHIRPS v2.0 daily (UCSB-CHG/CHIRPS/DAILY on Earth Engine) is a 0.05 degree
(~5.5 km) grid, so it is regional information: the 5,340 boxes fall in about
60 CHIRPS pixels. Each box takes the pixel holding its centre. One
Earth Engine getRegion call per calendar year, at the pixel centres.

Out: data/rain/chirps_daily.parquet (pixel, date, mm) and
     data/rain/box_pixel.csv (plot, pixel)
"""

from pathlib import Path

import numpy as np
import pandas as pd

RAIN_DIR = Path("data/rain")
DAILY = RAIN_DIR / "chirps_daily.parquet"
BOX_PIXEL = RAIN_DIR / "box_pixel.csv"
BOX_LISTS = ("config/plots_mada.csv", "config/plots_mada_dense.csv")
RES = 0.05
LON0, LAT0 = -180.0, -50.0           # CHIRPS grid origin (covers 50S-50N)
START_YEAR, END = 2017, "2026-07-01"
CLIMATE_YEARS = (2017, 2023)         # a box's own normal, as pre-registered


def box_pixels() -> pd.DataFrame:
    b = pd.concat([pd.read_csv(p, comment="#")[["name", "lat", "lon"]] for p in BOX_LISTS], ignore_index=True)
    ix = np.floor((b["lon"] - LON0) / RES).astype(int)
    iy = np.floor((b["lat"] - LAT0) / RES).astype(int)
    return pd.DataFrame({"plot": b["name"], "pixel": ix.astype(str) + "_" + iy.astype(str),
                         "lon": LON0 + (ix + 0.5) * RES, "lat": LAT0 + (iy + 0.5) * RES})


def fetch(log=print) -> pd.DataFrame:
    import ee
    from canopy.data import sentinel1 as s1
    s1.init()
    bp = box_pixels()
    RAIN_DIR.mkdir(parents=True, exist_ok=True)
    bp[["plot", "pixel"]].to_csv(BOX_PIXEL, index=False)
    px = bp.drop_duplicates("pixel")[["pixel", "lon", "lat"]].reset_index(drop=True)
    pts = ee.Geometry.MultiPoint(px[["lon", "lat"]].to_numpy().tolist())
    parts = []
    for year in range(START_YEAR, int(END[:4]) + 1):
        end = min(pd.Timestamp(f"{year + 1}-01-01"), pd.Timestamp(END))
        col = ee.ImageCollection("UCSB-CHG/CHIRPS/DAILY").filterDate(f"{year}-01-01", str(end.date())).select("precipitation")
        rows = col.getRegion(pts, scale=5566).getInfo()
        d = pd.DataFrame(rows[1:], columns=rows[0])
        parts.append(d)
        log(f"  CHIRPS {year}: {len(d)} pixel-days")
    d = pd.concat(parts, ignore_index=True)
    d["date"] = pd.to_datetime(d["time"], unit="ms").dt.normalize()
    # getRegion reports each point's own coordinates: snap back to the pixel id.
    d["pixel"] = (np.floor((d["longitude"] - LON0) / RES).astype(int).astype(str) + "_"
                  + np.floor((d["latitude"] - LAT0) / RES).astype(int).astype(str))
    out = d[["pixel", "date"]].assign(mm=d["precipitation"].astype(float))
    out = out.drop_duplicates(["pixel", "date"]).sort_values(["pixel", "date"]).reset_index(drop=True)
    missing = set(px["pixel"]) - set(out["pixel"])
    if missing:
        raise RuntimeError(f"no CHIRPS values for pixels {sorted(missing)}")
    out.to_parquet(DAILY, index=False)
    log(f"wrote {DAILY}: {len(out)} rows, {out['pixel'].nunique()} pixels, {out['date'].min().date()} .. {out['date'].max().date()}")
    return out


def load() -> dict:
    """{plot: (daily mm Series indexed by date, 366-long day-of-year normal from CLIMATE_YEARS)}.
    Boxes sharing a pixel share the objects."""
    d = pd.read_parquet(DAILY)
    bp = pd.read_csv(BOX_PIXEL)
    per_pixel = {}
    for p, g in d.groupby("pixel"):
        s = g.set_index("date")["mm"].sort_index()
        clim = s[(s.index.year >= CLIMATE_YEARS[0]) & (s.index.year <= CLIMATE_YEARS[1])]
        normal = clim.groupby(clim.index.dayofyear).mean().reindex(range(1, 367)).interpolate().bfill().ffill()
        per_pixel[p] = (s, normal.to_numpy())
    return {r.plot: per_pixel[r.pixel] for r in bp.itertuples()}


if __name__ == "__main__":
    fetch()
