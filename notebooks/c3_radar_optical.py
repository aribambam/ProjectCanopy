"""C3 of docs/preregistration-2026-10-30.md: the model on rows where radar and optical agree.

Rules committed in 4531d6c. Descriptive only: it changes no model.

1. Box NDVI p90 for every served hold-out row (C-stage model: deep_holdout
   --serving --tag c2, cnn_seq_feat, un-jittered) from the local Sentinel-2
   tiles (notebooks/s2_outlines.py fetch: B4, B3, B2, B8, SCL on 2.8 km tiles,
   days whose tile is >= 90% clear, 2024-01 .. 2026-06). label_audit's
   definition, with SCL in place of s2cloudless:
     period = window start .. window end + 90 days
     pixels = SCL 4/5/6/7 (vegetation, bare soil, water, unclassified)
     value  = per pixel the 90th percentile of NDVI over the period; then the
              median over the 250 m box (25 x 25 pixels at the box centre)
     clear  = median clear views per pixel; < 2 -> no value (label_audit's MIN_CLEAR_VIEWS)
2. agree-bad  = radar missed_season AND NDVI p90 < 0.60
   agree-good = radar none          AND NDVI p90 >= 0.60
3. Within-season AUC (bad-weighted, as the headline) on agree-bad + agree-good.

Rule: reported only if each test year has >= 30 agree-bad rows; otherwise the
counts are reported with "too few to test".

Run:  PYTHONPATH=src .venv/bin/python notebooks/c3_radar_optical.py
Out:  data/evaluation/c3_ndvi_serving90_c2.csv (per row), c3_summary_serving90_c2.csv
"""

import json
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import c1_threshold_sensitivity as C1
from canopy.evaluation import robustness as R
from canopy.reports.scoring import HOLDOUT_SUFFIX

PRED = Path(f"data/evaluation/deep_holdout_predictions{HOLDOUT_SUFFIX}.csv")
S2 = Path("data/fieldlevel_s2")
OUT = Path("data/evaluation")
PEAK_LAG = pd.Timedelta(days=90)
HALF_PX = 12                     # 25 x 25 pixels of 10 m = the 250 m box
CLEAR_SCL = (4, 5, 6, 7)
MIN_CLEAR_VIEWS = 2
NDVI_CUT = 0.60
MIN_AGREE_BAD = 30


def tile_days(tile: str):
    """(dates, ndvi stack with non-clear pixels as NaN) for one tile."""
    files = sorted((S2 / "tiles" / tile).glob("*.npy"))
    dates = pd.to_datetime([f.stem for f in files], format="%Y%m%d")
    stack = []
    for f in files:
        a = np.load(f).astype(np.float32)
        red, nir, scl = a[0], a[3], a[4]
        nd = (nir - red) / np.maximum(nir + red, 1.0)
        nd[~np.isin(scl, CLEAR_SCL) | (red == 0) | (nir == 0)] = np.nan
        stack.append(nd)
    return dates, np.stack(stack) if stack else np.zeros((0, 1, 1), np.float32)


def main():
    pred = pd.read_csv(PRED, dtype={"fold": str})
    pred = pred[(pred["variant"] == "cnn_seq_feat") & (pred["sigma_db"] == 0) & pred["served"]].reset_index(drop=True)
    labels, windows = C1.labels_at(-21.0, R.LabelRule())          # the C2 labels the predictions were scored on
    pred = pred.merge(labels[["plot", "window_id", "criteria_flags"]], on=["plot", "window_id"], how="left")
    assert pred["criteria_flags"].notna().all()
    win = windows.set_index("window_id")
    pred["p_start"] = pred["window_id"].map(win["start"])
    pred["p_end"] = pred["window_id"].map(win["end"]) + PEAK_LAG

    grid = json.loads((S2 / "grid.json").read_text())
    boxes = pd.read_csv(S2 / "box_tiles.csv").set_index("name")
    pred = pred.join(boxes[["x", "y", "tile"]].rename(columns={"x": "utm_x", "y": "utm_y", "tile": "s2_tile"}), on="plot")
    vals = []
    for t, g in pred.groupby("s2_tile"):
        dates, nd = tile_days(t)
        c0, r0 = grid["tiles"][t]
        for r in g.itertuples():
            cx = int((r.utm_x - grid["x0"]) // 10) - c0
            cy = int((grid["y1"] - r.utm_y) // 10) - r0
            sel = (dates >= r.p_start) & (dates <= r.p_end)
            cube = nd[sel][:, cy - HALF_PX:cy + HALF_PX + 1, cx - HALF_PX:cx + HALF_PX + 1]
            if cube.shape[0] == 0:
                vals.append((r.Index, np.nan, 0.0, 0))
                continue
            clear = np.isfinite(cube).sum(0)
            with warnings.catch_warnings():          # all-NaN pixels (never clear) give NaN, as intended
                warnings.simplefilter("ignore", RuntimeWarning)
                p90 = np.nanpercentile(cube, 90, axis=0)
            vals.append((r.Index, float(np.nanmedian(p90)) if np.isfinite(p90).any() else np.nan,
                         float(np.median(clear)), int(sel.sum())))
    v = pd.DataFrame(vals, columns=["i", "ndvi_p90", "clear_views", "s2_days"]).set_index("i")
    pred = pred.join(v)
    pred.loc[pred["clear_views"] < MIN_CLEAR_VIEWS, "ndvi_p90"] = np.nan
    pred.drop(columns=["utm_x", "utm_y"]).to_csv(OUT / f"c3_ndvi{HOLDOUT_SUFFIX}.csv", index=False)

    has = pred["ndvi_p90"].notna()
    pred["agree"] = np.select(
        [has & (pred["criteria_flags"] == "missed_season") & (pred["ndvi_p90"] < NDVI_CUT),
         has & (pred["criteria_flags"] == "none") & (pred["ndvi_p90"] >= NDVI_CUT)],
        ["agree_bad", "agree_good"], "other")
    rows = []
    for fold, g in pred.groupby("fold"):
        missed, none = g["criteria_flags"] == "missed_season", g["criteria_flags"] == "none"
        sub = g[g["agree"] != "other"]
        n_ab = int((g["agree"] == "agree_bad").sum())
        row = {"fold": fold, "rows": len(g), "with_ndvi": int(g["ndvi_p90"].notna().sum()),
               "missed": int(missed.sum()), "missed_with_ndvi": int((missed & g["ndvi_p90"].notna()).sum()),
               "agree_bad": n_ab, "missed_but_green": int((missed & (g["ndvi_p90"] >= NDVI_CUT)).sum()),
               "none_with_ndvi": int((none & g["ndvi_p90"].notna()).sum()),
               "agree_good": int((g["agree"] == "agree_good").sum()),
               "none_but_not_green": int((none & (g["ndvi_p90"] < NDVI_CUT)).sum()),
               "median_ndvi_missed": g.loc[missed, "ndvi_p90"].median(), "median_ndvi_none": g.loc[none, "ndvi_p90"].median(),
               "auc_all": R._within(R._window_aucs(g["y"].to_numpy(), g["prob"].to_numpy(), g["window_id"].to_numpy()), weighted=True)}
        y_sub = (sub["agree"] == "agree_bad").astype(int).to_numpy()
        row["auc_agreement_subset"] = R._within(R._window_aucs(y_sub, sub["prob"].to_numpy(), sub["window_id"].to_numpy()),
                                                weighted=True) if n_ab else np.nan
        rows.append(row)
    s = pd.DataFrame(rows)
    testable = bool((s["agree_bad"] >= MIN_AGREE_BAD).all())
    s["reported"] = testable
    s.to_csv(OUT / f"c3_summary{HOLDOUT_SUFFIX}.csv", index=False)
    with pd.option_context("display.width", 200, "display.float_format", "{:.3f}".format):
        print(s.T.to_string())
    print(f"\nC3 (>= {MIN_AGREE_BAD} agree-bad rows in each year): "
          f"{'REPORTED: AUC on the agreement subset above' if testable else 'TOO FEW TO TEST: counts only'}")


if __name__ == "__main__":
    main()
