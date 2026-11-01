"""B1 fairness and B2 calibration of docs/preregistration-2026-10-30.md.

Rules committed in 4531d6c before this script was written. Input: the
A-stage served model's hold-out predictions (deep_holdout.py --serving,
un-jittered run, served rows). Pass --variant if A1's rule switched the
served model.

B1 groups: region quadrant (median lat / lon of the hold-out boxes), ~5 km
tile (listed if >= 10 bad rows), farm size (median Sentinel-2 field area per
box: 0.2-0.5 / 0.5-1 / 1-3 / >3 ha, or no outlines). Per group: rows, bad
rate, within-season AUC (bad-weighted), share declined at the top 5% per
window (decided over all served rows), declined share / bad rate, false-
positive rate (declined goods / goods); 1,000 whole-tile resamples, seed 0.
Flagged if FPR > 2x overall with its interval above the overall FPR, or if
(declined / bad rate) is outside 0.5-2x the overall ratio.

B2: isotonic calibration cross-fitted over tile halves within each fold;
Brier raw vs calibrated; 10-bin reliability table; observed bad rate per risk
band (Elevated top 10% / Moderate next 20% / Low 70%, per window) with tile
bootstrap intervals. Dashboard shows band bad rates only if calibrated Brier
< raw Brier AND Elevated > Moderate > Low, in both years.

Run:  PYTHONPATH=src .venv/bin/python notebooks/b_fairness_calibration.py [--variant cnn_seq_feat]
Out:  data/evaluation/b1_fairness_serving90.csv, b2_calibration_serving90.csv,
      b2_reliability_serving90.csv
"""

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.isotonic import IsotonicRegression
from sklearn.metrics import brier_score_loss

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from canopy.evaluation import robustness as R
from canopy.models.economics import decline_top_within_season

PRED_FMT = "data/evaluation/deep_holdout_predictions{sfx}.csv"
PRED = Path(PRED_FMT.format(sfx="_serving90"))
DENSE = Path("config/plots_mada_dense.csv")
FIELDS = Path("data/fieldlevel_s2/fields.json")
OUT = Path("data/evaluation")
BOOT = 1000
SIZE_BANDS = [(0.2, 0.5, "0.2-0.5 ha"), (0.5, 1.0, "0.5-1 ha"), (1.0, 3.0, "1-3 ha"), (3.0, np.inf, "> 3 ha")]
BANDS = [(0.10, "Elevated"), (0.30, "Moderate"), (1.01, "Low")]


def load(variant: str) -> pd.DataFrame:
    p = pd.read_csv(PRED, dtype={"fold": str})
    p = p[(p["variant"] == variant) & (p["sigma_db"] == 0) & p["served"]].reset_index(drop=True)
    reg = pd.read_csv(DENSE, comment="#")[["name", "lat", "lon"]].rename(columns={"name": "plot"})
    p = p.merge(reg, on="plot", how="left")
    lat_m, lon_m = reg["lat"].median(), reg["lon"].median()
    p["region"] = np.where(p["lat"] >= lat_m, "north", "south") + "-" + np.where(p["lon"] >= lon_m, "east", "west")
    fields = json.loads(FIELDS.read_text())
    area = pd.DataFrame([(v["box"], v["area_ha"]) for v in fields.values()], columns=["plot", "a"]).groupby("plot")["a"].median()
    p["field_area_ha"] = p["plot"].map(area)
    p["farm_size"] = "no outlines"
    for lo, hi, name in SIZE_BANDS:
        p.loc[(p["field_area_ha"] >= lo) & (p["field_area_ha"] < hi), "farm_size"] = name
    p["declined"] = False
    for fold, g in p.groupby("fold"):
        p.loc[g.index, "declined"] = ~decline_top_within_season(g["prob"].to_numpy(), g["window_id"].to_numpy(), 0.05)
    p["band"] = ""
    for (fold, w), g in p.groupby(["fold", "window_id"]):
        q = g["prob"].rank(ascending=False, method="first") / len(g)
        p.loc[g.index, "band"] = [next(b for c, b in BANDS if x <= c) for x in q]
    return p


def group_stats(g: pd.DataFrame) -> dict:
    y, dec = g["y"].to_numpy(), g["declined"].to_numpy()
    goods = (y == 0).sum()
    bad_rate = y.mean() if len(y) else np.nan
    dec_share = dec.mean() if len(y) else np.nan
    return {"rows": len(g), "bad": int(y.sum()), "bad_rate": bad_rate,
            "auc_within_w": R._within(R._window_aucs(y, g["prob"].to_numpy(), g["window_id"].to_numpy()), weighted=True),
            "declined_share": dec_share,
            "declined_over_bad_rate": dec_share / bad_rate if bad_rate else np.nan,
            "fpr": (dec & (y == 0)).sum() / goods if goods else np.nan}


def boot(g_all: pd.DataFrame, col: str, value: str, keys_metric=("fpr", "declined_over_bad_rate", "auc_within_w")):
    """Tile bootstrap of a group's metrics (resampling whole tiles of the fold)."""
    tiles = g_all["tile"].to_numpy()
    idx_by = {t: np.where(tiles == t)[0] for t in np.unique(tiles)}
    keys = list(idx_by)
    rng = np.random.default_rng(0)
    out = {k: [] for k in keys_metric}
    for _ in range(BOOT):
        idx = np.concatenate([idx_by[k] for k in rng.choice(keys, len(keys), replace=True)])
        s = g_all.iloc[idx]
        s = s[s[col] == value] if col else s
        st = group_stats(s)
        for k in keys_metric:
            out[k].append(st[k])
    return {f"{k}_{e}": float(np.nanquantile(v, q)) for k, v in out.items() for e, q in (("lo", 0.025), ("hi", 0.975))}


def b1(p: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for fold, gf in p.groupby("fold"):
        overall = {**group_stats(gf), **boot(gf, None, None)}
        rows.append({"fold": fold, "dimension": "all", "group": "all", **overall})
        bad_by_tile = gf.groupby("tile")["y"].sum()
        for col in ("region", "farm_size", "tile"):
            for value, g in gf.groupby(col):
                if col == "tile" and bad_by_tile[value] < 10:
                    continue
                rows.append({"fold": fold, "dimension": col, "group": value, **group_stats(g), **boot(gf, col, value)})
    out = pd.DataFrame(rows)
    ov = out[out["dimension"] == "all"].set_index("fold")
    out["fpr_vs_overall"] = out["fpr"] / out["fold"].map(ov["fpr"])
    out["ratio_vs_overall"] = out["declined_over_bad_rate"] / out["fold"].map(ov["declined_over_bad_rate"])
    out["flag_fpr"] = (out["fpr_vs_overall"] > 2) & (out["fpr_lo"] > out["fold"].map(ov["fpr"]))
    out["flag_ratio"] = (out["ratio_vs_overall"] < 0.5) | (out["ratio_vs_overall"] > 2)
    out["flagged"] = (out["dimension"] != "all") & (out["flag_fpr"] | out["flag_ratio"])
    return out


def b2(p: pd.DataFrame):
    p = p.copy()
    p["cal"] = np.nan
    for fold, gf in p.groupby("fold"):
        for h in ("A", "B"):
            tr, te = gf[gf["half"] != h], gf[gf["half"] == h]
            iso = IsotonicRegression(out_of_bounds="clip", y_min=0, y_max=1).fit(tr["prob"], tr["y"])
            p.loc[te.index, "cal"] = iso.predict(te["prob"])
    cal_rows, rel_rows = [], []
    for fold, gf in p.groupby("fold"):
        y = gf["y"].to_numpy()
        row = {"fold": fold, "rows": len(gf), "bad_rate": y.mean(),
               "brier_raw": brier_score_loss(y, gf["prob"]), "brier_cal": brier_score_loss(y, gf["cal"])}
        tiles = gf["tile"].to_numpy()
        idx_by = {t: np.where(tiles == t)[0] for t in np.unique(tiles)}
        keys = list(idx_by)
        rng = np.random.default_rng(0)
        draws = {b: [] for _, b in BANDS}
        bands = gf["band"].to_numpy()
        for _ in range(BOOT):
            idx = np.concatenate([idx_by[k] for k in rng.choice(keys, len(keys), replace=True)])
            for _, b in BANDS:
                m = bands[idx] == b
                draws[b].append(y[idx][m].mean() if m.any() else np.nan)
        for _, b in BANDS:
            m = bands == b
            row.update({f"bad_rate_{b}": y[m].mean(), f"bad_rate_{b}_lo": float(np.nanquantile(draws[b], 0.025)),
                        f"bad_rate_{b}_hi": float(np.nanquantile(draws[b], 0.975)), f"n_{b}": int(m.sum())})
        row["bands_in_order"] = row["bad_rate_Elevated"] > row["bad_rate_Moderate"] > row["bad_rate_Low"]
        cal_rows.append(row)
        gf = gf.assign(bin=pd.qcut(gf["cal"].rank(method="first"), 10, labels=False))
        for b, g in gf.groupby("bin"):
            rel_rows.append({"fold": fold, "bin": int(b), "rows": len(g), "mean_raw": g["prob"].mean(),
                             "mean_cal": g["cal"].mean(), "observed": g["y"].mean()})
    cal = pd.DataFrame(cal_rows)
    show = bool(((cal["brier_cal"] < cal["brier_raw"]) & cal["bands_in_order"]).all())
    return cal, pd.DataFrame(rel_rows), show


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--variant", default="cnn_seq_feat")
    ap.add_argument("--suffix", default="_serving90", help="_serving90_c2 after C2")
    args = ap.parse_args()
    global PRED
    PRED = Path(PRED_FMT.format(sfx=args.suffix))
    p = load(args.variant)
    print(f"{args.variant}: {len(p)} served rows; farm size bands {p['farm_size'].value_counts().to_dict()}", flush=True)
    f = b1(p)
    f.to_csv(OUT / f"b1_fairness{args.suffix}.csv", index=False)
    cal, rel, show = b2(p)
    cal.to_csv(OUT / f"b2_calibration{args.suffix}.csv", index=False)
    rel.to_csv(OUT / f"b2_reliability{args.suffix}.csv", index=False)
    cols = ["fold", "dimension", "group", "rows", "bad", "bad_rate", "auc_within_w", "declined_share", "fpr", "fpr_lo",
            "fpr_hi", "fpr_vs_overall", "ratio_vs_overall", "flagged"]
    with pd.option_context("display.width", 240, "display.max_rows", 200, "display.float_format", "{:.3f}".format):
        print("\nB1 fairness (served, un-jittered):")
        print(f[cols].to_string(index=False))
        print("\nB2 calibration:")
        print(cal.to_string(index=False))
    print(f"\nB2 DECISION (calibrated Brier < raw and bands in order, both years): "
          f"{'SHOW band bad rates' if show else 'stay rank-only'}")


if __name__ == "__main__":
    main()
