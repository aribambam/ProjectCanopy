"""Label audit (2026-10-09): do the radar-based "bad season" labels agree
with an independent sensor? Sentinel-2 greenness (NDVI) per labelled
field-season, defined before looking at results:

  period  = window start .. window end + 90 days (planting wave + time to peak)
  pixels  = clear views only (SCL vegetation/soil/water/unclassified AND
            s2cloudless < 40, as canopy.data.timelapse)
  value   = per pixel, the 90th percentile of NDVI over the period (a robust
            peak greenness); then the median over the 250 m box
  clear   = median number of clear views per pixel (too few -> no verdict)

Agreement = probability a random bad label is LESS green than a random normal
label in the same window (0.5 = no agreement), per labelling criterion.

Run from repo root:  .venv/bin/python notebooks/label_audit.py
Writes data/evaluation/label_audit_ndvi.csv and prints the agreement table.
"""

import sys
from concurrent.futures import ThreadPoolExecutor

import ee
import numpy as np
import pandas as pd

sys.path.insert(0, "src")

from canopy.data import sentinel1 as s1
from canopy.data.plots import load_mada_candidates
from canopy.data.timelapse import CLEAR_SCL, CLOUD_PROB_MAX

LABELS = "data/labels/season_labels.csv"
OUT = "data/evaluation/label_audit_ndvi.csv"
PEAK_LAG_DAYS = 90
MIN_CLEAR_VIEWS = 2


def ndvi_peak(start: str, end: str, fc: ee.FeatureCollection) -> list:
    bounds = fc.geometry().bounds()
    sr = ee.ImageCollection("COPERNICUS/S2_SR_HARMONIZED").filterBounds(bounds).filterDate(start, end)
    probs = ee.ImageCollection("COPERNICUS/S2_CLOUD_PROBABILITY").filterBounds(bounds).filterDate(start, end)
    col = ee.ImageCollection(ee.Join.saveFirst("s2c").apply(
        sr, probs, ee.Filter.equals(leftField="system:index", rightField="system:index")))

    def clean(img):
        img = ee.Image(img)
        ok = img.select("SCL").remap(CLEAR_SCL, [1] * len(CLEAR_SCL), 0).And(
            ee.Image(img.get("s2c")).select("probability").lt(CLOUD_PROB_MAX))
        return img.normalizedDifference(["B8", "B4"]).rename("ndvi").updateMask(ok)

    nd = col.map(clean)
    img = nd.reduce(ee.Reducer.percentile([90])).rename("ndvi").addBands(nd.count().rename("clear"))
    res = img.reduceRegions(fc, ee.Reducer.median(), 10).getInfo()["features"]
    return [{"plot": f["properties"]["plot"], "ndvi_p90": f["properties"].get("ndvi"),
             "clear_views": f["properties"].get("clear")} for f in res]


def agreement(bad: np.ndarray, normal: np.ndarray) -> float:
    if not len(bad) or not len(normal):
        return np.nan
    return float((bad[:, None] < normal[None, :]).mean() + 0.5 * (bad[:, None] == normal[None, :]).mean())


def main():
    s1.init()
    plots = load_mada_candidates().set_index("name")
    labels = pd.read_csv(LABELS)
    jobs = []
    for w, g in labels.groupby("window_id"):
        start = g["window_start"].iloc[0]
        end = (pd.Timestamp(g["window_end"].iloc[0]) + pd.Timedelta(days=PEAK_LAG_DAYS)).strftime("%Y-%m-%d")
        names = g["plot"].unique().tolist()
        for i in range(0, len(names), 150):
            fc = ee.FeatureCollection([ee.Feature(s1.plot_geometry(plots.at[n, "lon"], plots.at[n, "lat"]), {"plot": n})
                                       for n in names[i:i + 150]])
            jobs.append((w, start, end, fc))
    rows = []
    with ThreadPoolExecutor(4) as pool:
        for (w, *_), res in zip(jobs, pool.map(lambda j: ndvi_peak(j[1], j[2], j[3]), jobs)):
            rows += [{**r, "window_id": w} for r in res]
            print(w, len(res), flush=True)
    nd = labels.merge(pd.DataFrame(rows), on=["plot", "window_id"], how="left")
    nd.to_csv(OUT, index=False)

    ok = nd[(nd["clear_views"] >= MIN_CLEAR_VIEWS) & nd["ndvi_p90"].notna()]
    print(f"\n{len(ok)} of {len(nd)} field-seasons have >= {MIN_CLEAR_VIEWS} clear views")
    groups = {"all bad": ok["label"] == 1, "missed_season": ok["criteria_flags"] == "missed_season",
              "amplitude_shortfall": ok["criteria_flags"] == "amplitude_shortfall",
              "shortfall + flood_damage": ok["criteria_flags"] == "amplitude_shortfall,flood_damage"}
    out = []
    for name, mask in groups.items():
        ag = []
        for w, g in ok.groupby("window_id"):
            m = mask.loc[g.index]
            if m.sum() and (g["label"] == 0).sum():
                ag.append((agreement(g.loc[m, "ndvi_p90"].to_numpy(), g.loc[g["label"] == 0, "ndvi_p90"].to_numpy()), m.sum()))
        wsum = sum(n for _, n in ag)
        out.append({"labels": name, "n": int(mask.sum()), "median_ndvi": ok.loc[mask, "ndvi_p90"].median(),
                    "agreement_within_window": sum(a * n for a, n in ag) / wsum if wsum else np.nan})
    out.append({"labels": "normal", "n": int((ok["label"] == 0).sum()), "median_ndvi": ok.loc[ok["label"] == 0, "ndvi_p90"].median(),
                "agreement_within_window": np.nan})
    print(pd.DataFrame(out).round(3).to_string(index=False))


if __name__ == "__main__":
    main()
