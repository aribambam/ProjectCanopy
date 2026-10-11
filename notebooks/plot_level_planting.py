"""Plot-level planting detection (pathway C, 2026-10-11).

Question: can the radar tell, for ONE farmer's field rather than the 250 m
box, whether that field was planted in a given season? Planting is the
strongest radar signal (the pre-planting flood drops VH by 5-10 dB), so it
may survive the extra speckle of a small field where crop-strength readings
(~3 dB differences) do not.

Credit analogy: a blurry bank statement -- you can't read whether a
payment was RM 480 or RM 530, but you may still see whether a payment was
made at all that month.

Design (decided before any result):
  fields   individual Fields of The World polygons (CC-BY-4.0) whose centroid
           lies inside one of the 584 production 250 m boxes, FTW confidence
           >= 50. Per box, one random field (seed 0) from each size band:
           <0.2 ha, 0.2-0.5 ha, 0.5-1 ha, 1-3 ha. (>3 ha is left out: in MADA
           those are mostly several fields merged by FTW.)
  radar    Sentinel-1 VH averaged over the field's own outline, exactly as
           production averages over the box (mean of dB, 10 m, both orbits,
           2021-01-01 .. 2026-06-29).
  call     the production season detector, unchanged, on that series. A
           field is "planted" in a regional window if it has a season whose
           planting date falls in the window -- the same test that makes a
           box-season a "missed season" in the labels. Box-seasons are those
           in data/labels/season_labels.csv (labelled paddy box-seasons).
  check    Sentinel-2 greenness of the same field: per pixel the 90th
           percentile of NDVI over window start .. window end + 90 days, clear
           views only, then the median over the field (as label_audit.py, but
           over the field instead of the box). Needs >= 2 clear views.

Judged by, per size band:
  1. agreement = probability that a field-season the radar calls NOT planted
     is less green than one it calls planted, same window (0.5 = no better
     than a coin; the box-level missed-season labels scored 0.77 on this
     test in the label audit).
  2. the same agreement for the BOX's call applied to each field -- the
     answer we have today. Plot-level is worth it where (1) beats (2).
  3. the share of field-seasons called NOT planted, against the box rate
     (noise shows up as a flood of false "not planted" calls).
  4. where the field and its box disagree, which one Sentinel-2 sides with.

Stages (each cached; re-run to resume):
  .venv/bin/python notebooks/plot_level_planting.py sample
  .venv/bin/python notebooks/plot_level_planting.py extract PART NPARTS
  .venv/bin/python notebooks/plot_level_planting.py ndvi
  .venv/bin/python notebooks/plot_level_planting.py analyse
"""

import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import ee
import numpy as np
import pandas as pd
import shapely
from shapely.geometry import box as shp_box, mapping

sys.path.insert(0, "src")

from canopy.data import sentinel1 as s1
from canopy.data import bulk_extraction
from canopy.data.bulk_extraction import extract_plots_bulk
from canopy.data.plots import load_mada_candidates
from canopy.data.timelapse import CLEAR_SCL, CLOUD_PROB_MAX
from canopy.features.seasons import MAX_SEASON_DAYS, detect_plot_seasons
from canopy.labels.proxy_labels import build_events_by_plot, find_matched_event
from canopy.labels.windows import Window

OUT = Path("data/plotlevel")
FIELDS = OUT / "fields.json"
S1_DIR = OUT / "s1"
NDVI = OUT / "ndvi.csv"
CALLS = OUT / "calls.csv"
RESULT = Path("data/evaluation/plot_level_planting.csv")
LABELS = "data/labels/season_labels.csv"
BOX_TS = Path("data/timeseries")
START, END = "2021-01-01", "2026-06-29"
BANDS = [(0, 0.2, "<0.2 ha"), (0.2, 0.5, "0.2-0.5 ha"), (0.5, 1.0, "0.5-1 ha"), (1.0, 3.0, "1-3 ha")]
MIN_CONFIDENCE = 50
PEAK_LAG_DAYS = 90
MIN_CLEAR_VIEWS = 2
HALF_M = 125


def _retry(fn):
    """Earth Engine refuses work past a per-project concurrency limit
    ("Too many concurrent aggregations"); wait and try again."""
    import time

    def wrapped(*a, **k):
        for attempt in range(8):
            try:
                return fn(*a, **k)
            except ee.EEException as e:
                if "concurrent" not in str(e) and "429" not in str(e) or attempt == 7:
                    raise
                time.sleep(15 * (attempt + 1))
    return wrapped


bulk_extraction._reduce_batch = _retry(bulk_extraction._reduce_batch)


def _band(ha):
    return next((lab for lo, hi, lab in BANDS if lo <= ha < hi), None)


def sample():
    plots = load_mada_candidates()
    ftw = pd.read_parquet("data/boundaries/ftw_malaysia.parquet")
    pad = 0.01
    bb = ftw["bbox"].apply(pd.Series)
    keep = ((bb.xmin < plots.lon.max() + pad) & (bb.xmax > plots.lon.min() - pad) &
            (bb.ymin < plots.lat.max() + pad) & (bb.ymax > plots.lat.min() - pad) &
            (ftw["confidence"].fillna(0) >= MIN_CONFIDENCE))
    ftw = ftw[keep].reset_index(drop=True)
    geoms = shapely.from_wkb(ftw["geometry"].to_numpy())
    cent = shapely.centroid(geoms)
    tree = shapely.STRtree(cent)
    rng = np.random.default_rng(0)
    fields = {}
    for p in plots.itertuples(index=False):
        dlat = HALF_M / 111_320
        dlon = HALF_M / (111_320 * np.cos(np.radians(p.lat)))
        idx = tree.query(shp_box(p.lon - dlon, p.lat - dlat, p.lon + dlon, p.lat + dlat), predicate="contains")
        cand = pd.DataFrame({"i": idx, "ha": ftw.loc[idx, "metrics:area"].to_numpy() / 1e4})
        cand["band"] = cand["ha"].map(_band)
        for band, g in cand.dropna(subset=["band"]).groupby("band"):
            i = int(g["i"].iloc[rng.integers(len(g))])
            name = f"{p.name}__{len(fields)}"
            fields[name] = {"box": p.name, "band": band, "area_ha": float(ftw.at[i, "metrics:area"] / 1e4),
                            "ftw_id": str(ftw.at[i, "id"]), "confidence": float(ftw.at[i, "confidence"]),
                            "lon": float(cent[i].x), "lat": float(cent[i].y), "geometry": mapping(geoms[i])}
    OUT.mkdir(parents=True, exist_ok=True)
    FIELDS.write_text(json.dumps(fields))
    df = pd.DataFrame(fields).T
    print(f"{len(fields)} fields in {df['box'].nunique()} of {len(plots)} boxes")
    print(df.groupby("band").size())


def _fields_df():
    f = json.loads(FIELDS.read_text())
    return f, pd.DataFrame([{"name": n, "lon": v["lon"], "lat": v["lat"]} for n, v in f.items()])


def extract(part: int, nparts: int):
    s1.init()
    f, df = _fields_df()
    df = df.iloc[part::nparts].reset_index(drop=True)
    geoms = {n: ee.Geometry(f[n]["geometry"]) for n in df["name"]}
    extract_plots_bulk(df, START, END, out_dir=S1_DIR, geometries=geoms)


def _windows():
    lab = pd.read_csv(LABELS, parse_dates=["window_start", "window_end"])
    w = lab.groupby("window_id")[["window_start", "window_end"]].first()
    return [Window(i, r.window_start, r.window_end) for i, r in w.iterrows()]


@_retry
def _ndvi_window(win: Window, fc: ee.FeatureCollection) -> list:
    start = win.start.strftime("%Y-%m-%d")
    end = (win.end + pd.Timedelta(days=PEAK_LAG_DAYS)).strftime("%Y-%m-%d")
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
    return [{"field": r["properties"]["field"], "window_id": win.window_id,
             "ndvi_p90": r["properties"].get("ndvi"), "clear_views": r["properties"].get("clear")} for r in res]


def ndvi():
    s1.init()
    f, _ = _fields_df()
    names = list(f)
    chunks = [names[i:i + 400] for i in range(0, len(names), 400)]
    jobs = [(w, ee.FeatureCollection([ee.Feature(ee.Geometry(f[n]["geometry"]), {"field": n}) for n in c]))
            for w in _windows() for c in chunks]
    with ThreadPoolExecutor(2) as ex:
        rows = [r for part in ex.map(lambda j: _ndvi_window(*j), jobs) for r in part]
    pd.DataFrame(rows).to_csv(NDVI, index=False)
    print(f"wrote {len(rows)} rows to {NDVI}")


def _planted(ts_by_unit: dict, windows: list) -> pd.DataFrame:
    names = pd.DataFrame({"name": list(ts_by_unit)})
    seasons = {n: detect_plot_seasons(ts_by_unit[n], MAX_SEASON_DAYS)[0] for n in names["name"]}
    events = build_events_by_plot(names, seasons)
    return pd.DataFrame([{"unit": n, "window_id": w.window_id, "planted": int(find_matched_event(events[n], w) is not None)}
                         for n in names["name"] for w in windows])


def calls():
    f, _ = _fields_df()
    windows = _windows()
    have = {p.stem for p in S1_DIR.glob("*.parquet")}
    fts = {n: pd.read_parquet(S1_DIR / f"{n}.parquet") for n in f if n in have}
    boxes = sorted({v["box"] for v in f.values()})
    bts = {b: pd.read_parquet(BOX_TS / f"{b}.parquet") for b in boxes}
    fc = _planted(fts, windows).rename(columns={"unit": "field", "planted": "field_planted"})
    bc = _planted(bts, windows).rename(columns={"unit": "box", "planted": "box_planted"})
    meta = pd.DataFrame([{"field": n, "box": v["box"], "band": v["band"], "area_ha": v["area_ha"],
                          "readings": len(fts[n])} for n, v in f.items() if n in fts])
    out = fc.merge(meta, on="field").merge(bc, on=["box", "window_id"])
    lab = pd.read_csv(LABELS)[["plot", "window_id", "label", "criteria_flags"]].rename(columns={"plot": "box"})
    out = out.merge(lab, on=["box", "window_id"])        # labelled paddy box-seasons only
    out.to_csv(CALLS, index=False)
    print(f"{len(out)} field-seasons from {out['field'].nunique()} fields")


def _agree(notp: np.ndarray, plant: np.ndarray) -> float:
    if not len(notp) or not len(plant):
        return np.nan
    d = notp[:, None] - plant[None, :]
    return float(((d < 0).sum() + 0.5 * (d == 0).sum()) / d.size)


def _within_window_agree(g: pd.DataFrame, col: str) -> tuple:
    """Pooled pairwise agreement, pairs formed within a window only."""
    num = den = 0.0
    for _, w in g.groupby("window_id"):
        n, p = w.loc[w[col] == 0, "ndvi_p90"].to_numpy(), w.loc[w[col] == 1, "ndvi_p90"].to_numpy()
        if len(n) and len(p):
            num += _agree(n, p) * len(n) * len(p)
            den += len(n) * len(p)
    return (num / den if den else np.nan), int((g[col] == 0).sum())


def _boot(g: pd.DataFrame, col: str, reps: int = 500) -> tuple:
    rng = np.random.default_rng(0)
    fields = g["field"].unique()
    by = {k: v for k, v in g.groupby("field")}
    vals = []
    for _ in range(reps):
        s = pd.concat([by[k] for k in rng.choice(fields, len(fields))], ignore_index=True)
        vals.append(_within_window_agree(s, col)[0])
    return tuple(np.nanquantile(vals, [0.025, 0.975]))


def analyse():
    c = pd.read_csv(CALLS)
    n = pd.read_csv(NDVI)
    d = c.merge(n, on=["field", "window_id"], how="left")
    ok = d["ndvi_p90"].notna() & (d["clear_views"] >= MIN_CLEAR_VIEWS)
    print(f"{ok.sum()} of {len(d)} field-seasons have a Sentinel-2 verdict")
    d = d[ok]
    rows = []
    order = [b[2] for b in BANDS] + ["all"]
    for band in order:
        g = d if band == "all" else d[d["band"] == band]
        fa, fn = _within_window_agree(g, "field_planted")
        ba, bn = _within_window_agree(g, "box_planted")
        dis_f = g[(g.field_planted == 0) & (g.box_planted == 1)]
        dis_b = g[(g.field_planted == 1) & (g.box_planted == 0)]
        both = g[(g.field_planted == 1) & (g.box_planted == 1)]
        rows.append({
            "band": band, "fields": g["field"].nunique(), "field_seasons": len(g),
            "median_area_ha": g["area_ha"].median(), "median_readings": g["readings"].median(),
            "field_not_planted_share": (g.field_planted == 0).mean(), "box_not_planted_share": (g.box_planted == 0).mean(),
            "field_agreement": fa, "field_agreement_lo": _boot(g, "field_planted")[0] if fn else np.nan,
            "field_agreement_hi": _boot(g, "field_planted")[1] if fn else np.nan, "field_not_planted_n": fn,
            "box_agreement": ba, "box_not_planted_n": bn,
            # disagreements: median NDVI vs fields both call planted
            "field_says_not_box_says_yes_n": len(dis_f), "field_says_not_box_says_yes_ndvi": dis_f["ndvi_p90"].median(),
            "field_says_yes_box_says_not_n": len(dis_b), "field_says_yes_box_says_not_ndvi": dis_b["ndvi_p90"].median(),
            "both_planted_ndvi": both["ndvi_p90"].median(),
        })
    res = pd.DataFrame(rows)
    RESULT.parent.mkdir(parents=True, exist_ok=True)
    res.to_csv(RESULT, index=False)
    with pd.option_context("display.width", 250, "display.max_columns", 50, "display.float_format", "{:.3f}".format):
        print(res.T)


if __name__ == "__main__":
    stage = sys.argv[1]
    if stage == "sample":
        sample()
    elif stage == "extract":
        extract(int(sys.argv[2]), int(sys.argv[3]))
    elif stage == "ndvi":
        ndvi()
    elif stage == "calls":
        calls()
    elif stage == "analyse":
        analyse()
