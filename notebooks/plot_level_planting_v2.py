"""Plot-level planting detection, second attempt (pathway C, 2026-10-11).

v1 (plot_level_planting.py) failed: run on one field, the production season
detector flagged ~4x as many "not planted" seasons as the box, mostly false
alarms. Looking at one false alarm (mada_0004__10, 2021-10-06) the planting
flood was plain (-28 to -31.5 dB) but the season was rejected because no
clean harvest was found ("length_days=516"). The detector needs a whole
season; planting alone needs only the flood and the regrowth after it.

Everything below was fixed before any v2 result was seen.

Same 1,530 fields, radar series and labelled box-seasons as v1.

Better check -- Sentinel-2 standing water at planting (Xiao et al. 2005,
the standard paddy-flooding test): a view is "flooded" when
LSWI + 0.05 >= EVI (LSWI from B8A/B11, EVI from B2/B4/B8, surface
reflectance). Per pixel: the largest (LSWI - EVI) over clear views from
window start - 30 d to window end; then the median over the field.
  s2_flooded = that value >= -0.05     needs >= 3 clear views, else no verdict
Clear views as v1 (SCL 4/5/6/7, s2cloudless < 40). Water (SCL 6) is kept.

Radar rules (candidate menu, fixed now). Per orbit track, readings from
window start - 30 d to window end:
  planted on a track = some reading <= DIP dB, and a later reading within
                       120 d is >= that reading + RISE dB (regrowth)
  DIP    in {-19, -20, -21, -22, -23, -24}
  RISE   in {3, 4, 5, 6, 7}
  SMOOTH in {raw, rolling median of 3}       (per track, before the test)
  COMBINE in {any track, ascending only}
  = 120 rules, plus the v1 production-detector call for reference.

Split: boxes shuffled with seed 1; first half = development, second = test.
All fields of a box sit on the same side. The rule with the best balanced
accuracy against s2_flooded on the development half (all sizes pooled) is
chosen, ties to the larger RISE then the shallower DIP. It is then scored
once on the test half.

Pass (test half): the chosen rule's balanced accuracy against s2_flooded
beats the box call's, with the 95% box-bootstrap interval of the difference
above zero -- overall and per size band reported; a band "passes" only on
its own interval. Also reported: "not planted" rates (field vs box) and the
v1 NDVI agreement for the chosen rule, for comparability.

Stages:
  .venv/bin/python notebooks/plot_level_planting_v2.py water
  .venv/bin/python notebooks/plot_level_planting_v2.py analyse
"""

import json
import sys
from concurrent.futures import ThreadPoolExecutor
from itertools import product
from pathlib import Path

import ee
import numpy as np
import pandas as pd

sys.path.insert(0, "src")
sys.path.insert(0, "notebooks")

from canopy.data import sentinel1 as s1
from canopy.data.timelapse import CLEAR_SCL, CLOUD_PROB_MAX
from plot_level_planting import (BANDS, CALLS, FIELDS, NDVI, S1_DIR, _fields_df, _retry, _windows,
                                 _within_window_agree)

OUT = Path("data/plotlevel")
WATER = OUT / "water.csv"
RULES_OUT = OUT / "v2_dev_rules.csv"
RESULT = Path("data/evaluation/plot_level_planting_v2.csv")
LEAD_DAYS = 30
REGROW_DAYS = 120
FLOOD_MARGIN = 0.05
MIN_CLEAR = 3
DIPS = [-19, -20, -21, -22, -23, -24]
RISES = [3, 4, 5, 6, 7]
SMOOTHS = ["raw", "median3"]
COMBINES = ["any", "asc"]
BOOT = 1000


@_retry
def _water_window(win, fc):
    start = (win.start - pd.Timedelta(days=LEAD_DAYS)).strftime("%Y-%m-%d")
    end = (win.end + pd.Timedelta(days=1)).strftime("%Y-%m-%d")
    bounds = fc.geometry().bounds()
    sr = ee.ImageCollection("COPERNICUS/S2_SR_HARMONIZED").filterBounds(bounds).filterDate(start, end)
    probs = ee.ImageCollection("COPERNICUS/S2_CLOUD_PROBABILITY").filterBounds(bounds).filterDate(start, end)
    col = ee.ImageCollection(ee.Join.saveFirst("s2c").apply(
        sr, probs, ee.Filter.equals(leftField="system:index", rightField="system:index")))

    def one(img):
        img = ee.Image(img)
        ok = img.select("SCL").remap(CLEAR_SCL, [1] * len(CLEAR_SCL), 0).And(
            ee.Image(img.get("s2c")).select("probability").lt(CLOUD_PROB_MAX))
        r = img.select(["B2", "B4", "B8", "B8A", "B11"]).divide(10000)
        evi = r.expression("2.5 * (n - red) / (n + 6 * red - 7.5 * blue + 1)",
                           {"n": r.select("B8"), "red": r.select("B4"), "blue": r.select("B2")})
        lswi = r.normalizedDifference(["B8A", "B11"])
        return lswi.subtract(evi).rename("wet").updateMask(ok)

    w = col.map(one)
    img = w.max().addBands(w.count().rename("clear"))
    res = img.reduceRegions(fc, ee.Reducer.median(), 10).getInfo()["features"]
    return [{"field": r["properties"]["field"], "window_id": win.window_id,
             "wet": r["properties"].get("wet"), "clear_wet": r["properties"].get("clear")} for r in res]


def water():
    s1.init()
    f, _ = _fields_df()
    names = list(f)
    chunks = [names[i:i + 400] for i in range(0, len(names), 400)]
    jobs = [(w, ee.FeatureCollection([ee.Feature(ee.Geometry(f[n]["geometry"]), {"field": n}) for n in c]))
            for w in _windows() for c in chunks]
    with ThreadPoolExecutor(2) as ex:
        rows = [r for part in ex.map(lambda j: _water_window(*j), jobs) for r in part]
    pd.DataFrame(rows).to_csv(WATER, index=False)
    print(f"wrote {len(rows)} rows to {WATER}")


def _track_planted(dates, vh, w0, w1, dip, rise):
    """dates/vh sorted numpy arrays for one track."""
    inwin = np.where((dates >= w0) & (dates <= w1) & (vh <= dip))[0]
    for i in inwin:
        later = (dates > dates[i]) & (dates <= dates[i] + np.timedelta64(REGROW_DAYS, "D"))
        if later.any() and vh[later].max() >= vh[i] + rise:
            return True
    return False


def rule_calls(pairs: pd.DataFrame, windows: dict) -> pd.DataFrame:
    """pairs: field, window_id. Returns one column per rule (1 = planted)."""
    out = {}
    for field, g in pairs.groupby("field"):
        ts = pd.read_parquet(S1_DIR / f"{field}.parquet").sort_values("date")
        tracks = {}
        for (op, ro), t in ts.groupby(["orbit_pass", "relative_orbit"]):
            v = t["VH"].to_numpy()
            tracks[(op, ro)] = {"raw": v, "median3": t["VH"].rolling(3, center=True, min_periods=1).median().to_numpy(),
                                "dates": t["date"].to_numpy()}
        for wid in g["window_id"]:
            w = windows[wid]
            w0 = np.datetime64(w.start - pd.Timedelta(days=LEAD_DAYS))
            w1 = np.datetime64(w.end)
            row = {}
            for dip, rise, sm, comb in product(DIPS, RISES, SMOOTHS, COMBINES):
                use = [k for k in tracks if comb == "any" or k[0] == "ASCENDING"]
                row[f"{dip}|{rise}|{sm}|{comb}"] = int(any(
                    _track_planted(tracks[k]["dates"], tracks[k][sm], w0, w1, dip, rise) for k in use))
            out[(field, wid)] = row
    df = pd.DataFrame.from_dict(out, orient="index")
    df.index = pd.MultiIndex.from_tuples(df.index, names=["field", "window_id"])
    return df.reset_index()


def _bal_acc(call, truth):
    call, truth = np.asarray(call), np.asarray(truth)
    pos, neg = truth == 1, truth == 0
    if not pos.any() or not neg.any():
        return np.nan
    return 0.5 * ((call[pos] == 1).mean() + (call[neg] == 0).mean())


def _boot_diff(g, col, reps=BOOT):
    rng = np.random.default_rng(0)
    boxes = g["box"].unique()
    by = {b: x for b, x in g.groupby("box")}
    diffs = []
    for _ in range(reps):
        s = pd.concat([by[b] for b in rng.choice(boxes, len(boxes))], ignore_index=True)
        diffs.append(_bal_acc(s[col], s["s2_flooded"]) - _bal_acc(s["box_planted"], s["s2_flooded"]))
    return np.nanquantile(diffs, [0.025, 0.975])


def analyse():
    c = pd.read_csv(CALLS)
    wat = pd.read_csv(WATER)
    ndvi = pd.read_csv(NDVI)
    d = c.merge(wat, on=["field", "window_id"], how="left").merge(ndvi, on=["field", "window_id"], how="left")
    ok = d["wet"].notna() & (d["clear_wet"] >= MIN_CLEAR)
    print(f"{ok.sum()} of {len(d)} field-seasons have a Sentinel-2 water verdict")
    d = d[ok].copy()
    d["s2_flooded"] = (d["wet"] >= -FLOOD_MARGIN).astype(int)

    # sanity of the check itself, before any rule is chosen
    grp = np.select([(d.field_planted == 1) & (d.box_planted == 1), (d.field_planted == 0) & (d.box_planted == 0)],
                    ["v1 field+box planted", "v1 field+box not planted"], "v1 disagree")
    print("s2_flooded rate by v1 agreement group:\n", d.groupby(grp)["s2_flooded"].agg(["mean", "size"]).round(3))

    boxes = np.array(sorted(d["box"].unique()))
    rng = np.random.default_rng(1)
    dev_boxes = set(rng.permutation(boxes)[: len(boxes) // 2])
    d["half"] = np.where(d["box"].isin(dev_boxes), "dev", "test")

    windows = {w.window_id: w for w in _windows()}
    calls = rule_calls(d[["field", "window_id"]], windows)
    d = d.merge(calls, on=["field", "window_id"])
    rules = [c for c in calls.columns if c not in ("field", "window_id")]

    dev = d[d["half"] == "dev"]
    scores = pd.DataFrame([{"rule": r, "bal_acc": _bal_acc(dev[r], dev["s2_flooded"]),
                            "not_planted_rate": 1 - dev[r].mean()} for r in rules])
    scores[["dip", "rise", "smooth", "combine"]] = scores["rule"].str.split("|", expand=True)
    scores["dip"] = scores["dip"].astype(int)
    scores["rise"] = scores["rise"].astype(int)
    scores = scores.sort_values(["bal_acc", "rise", "dip"], ascending=[False, False, False])
    scores.to_csv(RULES_OUT, index=False)
    chosen = scores["rule"].iloc[0]
    print(f"dev: box call bal_acc {_bal_acc(dev['box_planted'], dev['s2_flooded']):.3f}, "
          f"v1 field call {_bal_acc(dev['field_planted'], dev['s2_flooded']):.3f}")
    print("top dev rules:\n", scores.head(8).round(3).to_string(index=False))
    print(f"CHOSEN: {chosen}")

    test = d[d["half"] == "test"]
    rows = []
    for band in [b[2] for b in BANDS] + ["all"]:
        g = test if band == "all" else test[test["band"] == band]
        lo, hi = _boot_diff(g, chosen)
        pos, neg = g["s2_flooded"] == 1, g["s2_flooded"] == 0
        rows.append({
            "band": band, "rule": chosen, "fields": g["field"].nunique(), "field_seasons": len(g),
            "s2_flooded_rate": pos.mean(),
            "bal_acc_rule": _bal_acc(g[chosen], g["s2_flooded"]),
            "bal_acc_box": _bal_acc(g["box_planted"], g["s2_flooded"]),
            "bal_acc_v1_field": _bal_acc(g["field_planted"], g["s2_flooded"]),
            "diff_ci_lo": lo, "diff_ci_hi": hi, "passes": bool(lo > 0),
            "rule_finds_flooded": (g.loc[pos, chosen] == 1).mean(), "box_finds_flooded": (g.loc[pos, "box_planted"] == 1).mean(),
            "rule_not_planted_when_dry": (g.loc[neg, chosen] == 0).mean(),
            "box_not_planted_when_dry": (g.loc[neg, "box_planted"] == 0).mean(),
            "rule_not_planted_rate": 1 - g[chosen].mean(), "box_not_planted_rate": 1 - g["box_planted"].mean(),
            "v1_field_not_planted_rate": 1 - g["field_planted"].mean(),
            "ndvi_agreement_rule": _within_window_agree(g.assign(x=g[chosen]), "x")[0],
            "ndvi_agreement_box": _within_window_agree(g, "box_planted")[0],
        })
    res = pd.DataFrame(rows)
    RESULT.parent.mkdir(parents=True, exist_ok=True)
    res.to_csv(RESULT, index=False)
    d[["field", "box", "band", "window_id", "half", "s2_flooded", "wet", "box_planted", "field_planted", chosen]].to_csv(
        OUT / "v2_calls.csv", index=False)
    with pd.option_context("display.width", 250, "display.float_format", "{:.3f}".format):
        print(res.T)


if __name__ == "__main__":
    {"water": water, "analyse": analyse}[sys.argv[1]]()
