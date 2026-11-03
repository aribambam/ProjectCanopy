"""E0: two oddities left over from C3, checked before stage E is pre-registered.

Uses labels and imagery only. No model score is read, so nothing here can bias
a later test of the model.

Oddity 1: 1,771 radar-normal rows looked "not green" in 2024, against 102 in 2025.
Oddity 2: 2025 weak-harvest rows look as green as normal rows.

Steps:
- Box NDVI per date from the local Sentinel-2 tiles: median over the 25 x 25
  pixel box, on dates when at least half the box is clear (SCL 4-7).
- Regional green period per window: read off the 2-week median NDVI curve over
  all rows (printed by this script). Weeks after window start: 16-26 for the
  off-seasons, 12-22 for the main seasons.
- Peak NDVI = the box's highest value in that period, with a count of views.
- Anomaly = peak NDVI minus the median of the box's peaks in its other seasons.
- Weak-harvest labels recounted on one radar track (LabelRule.same_track_amplitude),
  to test whether the second track's rise from mid-2025 caused the 2025 jump.

Run:  PYTHONPATH=src .venv/bin/python notebooks/e0_label_oddities.py
Out:  data/evaluation/e0_box_ndvi_daily.parquet, e0_rows.csv, e0_coverage.csv,
      e0_flags_peak.csv, e0_weak_harvest_tracks.csv
"""

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import c1_threshold_sensitivity as C1
from canopy.evaluation import robustness as R

S2 = Path("data/fieldlevel_s2")
OUT = Path("data/evaluation")
C3 = OUT / "c3_ndvi_serving90_c2.csv"
HALF_PX = 12
CLEAR_SCL = (4, 5, 6, 7)
MIN_BOX_CLEAR = 0.5
GREEN_WEEKS = {"2024-03-27": (16, 26), "2024-10-17": (12, 22), "2025-04-03": (16, 26), "2025-10-15": (12, 22)}


def box_ndvi_daily(rows: pd.DataFrame) -> pd.DataFrame:
    boxes = pd.read_csv(S2 / "box_tiles.csv").set_index("name")
    grid = json.loads((S2 / "grid.json").read_text())
    keep = rows.drop_duplicates("plot")[["plot"]].join(boxes[["x", "y", "tile"]], on="plot")
    out = []
    for tile, g in keep.groupby("tile"):
        c0, r0 = grid["tiles"][tile]
        cx = ((g["x"] - grid["x0"]) // 10).astype(int).to_numpy() - c0
        cy = ((grid["y1"] - g["y"]) // 10).astype(int).to_numpy() - r0
        for f in sorted((S2 / "tiles" / tile).glob("*.npy")):
            a = np.load(f).astype(np.float32)
            red, nir, scl = a[0], a[3], a[4]
            nd = (nir - red) / np.maximum(nir + red, 1.0)
            nd[~np.isin(scl, CLEAR_SCL) | (red == 0) | (nir == 0)] = np.nan
            for p, x, y in zip(g["plot"], cx, cy):
                b = nd[y - HALF_PX:y + HALF_PX + 1, x - HALF_PX:x + HALF_PX + 1]
                share = float(np.isfinite(b).mean())
                if share >= MIN_BOX_CLEAR:
                    out.append((p, f.stem, float(np.nanmedian(b)), share))
    d = pd.DataFrame(out, columns=["plot", "date", "ndvi", "clear"])
    d["date"] = pd.to_datetime(d["date"], format="%Y%m%d")
    return d


def regional_curve(rows: pd.DataFrame, daily: pd.DataFrame) -> pd.DataFrame:
    parts = []
    for w, g in rows.groupby("window_id"):
        start, end = g["p_start"].iloc[0], g["p_end"].iloc[0]
        x = daily[daily["plot"].isin(g["plot"]) & (daily["date"] >= start) & (daily["date"] <= end)].copy()
        x["week"] = ((x["date"] - start).dt.days // 14) * 2
        parts.append(x.groupby("week")["ndvi"].agg(["median", "size"]).assign(window=w).reset_index())
    return pd.concat(parts)


def add_peak(rows: pd.DataFrame, daily: pd.DataFrame) -> pd.DataFrame:
    parts = []
    for w, g in rows.groupby("window_id"):
        a, b = GREEN_WEEKS[w]
        start = g["p_start"].iloc[0]
        x = daily[daily["plot"].isin(g["plot"]) & (daily["date"] >= start + pd.Timedelta(weeks=a))
                  & (daily["date"] < start + pd.Timedelta(weeks=b))]
        m = x.groupby("plot")["ndvi"].agg(peak_ndvi="max", peak_views="size")
        parts.append(g.join(m, on="plot"))
    r = pd.concat(parts, ignore_index=True)
    r["peak_views"] = r["peak_views"].fillna(0).astype(int)
    return r


def add_anomaly(r: pd.DataFrame) -> pd.DataFrame:
    """Peak minus the box's median peak in its OTHER seasons (at least 2 others, each with >= 2 views)."""
    ok = r[r["peak_views"] >= 2]
    values = ok.groupby("plot")["peak_ndvi"].apply(list).to_dict()
    def anomaly(row):
        if row.peak_views < 2:
            return np.nan
        vs = list(values.get(row.plot, []))
        vs.remove(row.peak_ndvi)
        return row.peak_ndvi - float(np.median(vs)) if len(vs) >= 2 else np.nan
    r["anomaly"] = [anomaly(x) for x in r.itertuples()]
    return r


def main():
    pd.set_option("display.width", 200, "display.max_columns", 40, "display.max_rows", 100)
    rows = pd.read_csv(C3, dtype={"fold": str}, parse_dates=["p_start", "p_end"]).drop(columns=["prob"])
    daily = box_ndvi_daily(rows)
    daily.to_parquet(OUT / "e0_box_ndvi_daily.parquet", index=False)
    print("regional median NDVI by weeks after window start, all rows")
    print(regional_curve(rows, daily).pivot(index="week", columns="window", values="median").round(2))
    r = add_anomaly(add_peak(rows, daily))
    r["has_peak"] = r["peak_views"] > 0
    r["old_low"] = r["ndvi_p90"] < 0.60
    r["peak_low"] = r["peak_ndvi"] < 0.60
    r.to_csv(OUT / "e0_rows.csv", index=False)

    n = r[r["criteria_flags"] == "none"]
    cov = n.groupby(["window_id", "has_peak"]).agg(rows=("plot", "size"), old_not_green=("old_low", "mean"),
                                                   peak_not_green=("peak_low", "mean")).round(3)
    cov.to_csv(OUT / "e0_coverage.csv")
    print("\nOddity 1: normal rows, by whether a clear view falls in the green period\n", cov)
    print("\nviews in the green period per row, by window (median, share with >= 2)")
    print(r.groupby("window_id")["peak_views"].agg(median="median", two_plus=lambda s: (s >= 2).mean()).round(2))

    ab = r[(r["criteria_flags"] == "missed_season") & r["old_low"]]
    print("\nC3 agree-bad rows without a green-period view:",
          ab.groupby("window_id")["has_peak"].agg(rows="size", no_view=lambda s: int((~s).sum())).to_dict("index"))

    fl = r[r["has_peak"]].groupby(["window_id", "criteria_flags"]).agg(
        rows=("plot", "size"), not_green=("peak_low", "mean"), median_peak=("peak_ndvi", "median")).round(3)
    fl.to_csv(OUT / "e0_flags_peak.csv")
    print("\nOddity 2: per flag, rows with a green-period view\n", fl)

    m = r[r["criteria_flags"] == "missed_season"]
    print("\nradar-missed rows with a green-period view, share with peak NDVI >= 0.60")
    print(m[m["has_peak"]].groupby("fold")["peak_low"].agg(rows="size", green=lambda s: round(1 - s.mean(), 3)))

    print("\nanomaly (peak minus own other seasons), per flag")
    print(r.groupby("criteria_flags")["anomaly"].describe(percentiles=[.02, .05, .1, .5]).round(3))
    print("\nrows at anomaly cuts, per fold and flag")
    for cut in (-0.10, -0.15, -0.20):
        print(cut, r[r["anomaly"] <= cut].groupby(["fold", "criteria_flags"]).size().unstack(fill_value=0).to_dict("index"))
    print("rows with an anomaly:", r.groupby("fold")["anomaly"].count().to_dict())

    avg, _ = C1.labels_at(-21.0, R.LabelRule())
    one, _ = C1.labels_at(-21.0, R.LabelRule(same_track_amplitude=True))
    j = avg.merge(one, on=["plot", "window_id"], suffixes=("_averaged", "_one_track"))
    weak = lambda s: s == "amplitude_shortfall"
    t = j.groupby("window_id").apply(lambda g: pd.Series({
        "rows": len(g), "weak_averaged": int(weak(g["criteria_flags_averaged"]).sum()),
        "weak_one_track": int(weak(g["criteria_flags_one_track"]).sum()),
        "weak_both": int((weak(g["criteria_flags_averaged"]) & weak(g["criteria_flags_one_track"])).sum())}),
        include_groups=False)
    t.to_csv(OUT / "e0_weak_harvest_tracks.csv")
    print("\nweak-harvest labels, track-averaged vs one track, all boxes\n", t.astype(int))


if __name__ == "__main__":
    main()
