"""A2 of docs/preregistration-2026-10-30.md: does the CNN beat rules that need no training?

Rules committed in 4531d6c before this script was written. Rows: the
serving-consistent hold-out (deep_holdout.py --serving, un-jittered run),
served rows, decision date d = window_start - 90 days.

Baselines (no fitting):
  dip_depth    per track, smoothed VH (seasons.smooth) on readings in
               [d - 730, d); four 182-day blocks; each block's minimum; the
               track score is the median of those minima; the box score is the
               mean across tracks. Shallower (higher) = riskier.
  persistence  prior_missed at d (earlier missed windows that ENDED before d).
               Ties count half in AUC.

Rule: per year, "the CNN adds value over X" only if the paired 95% interval of
(CNN - X), 1,000 whole-tile resamples, rng seed 0, lies above zero. Also
reported (descriptive): CNN AUC within dip-depth tertiles.

Run:  PYTHONPATH=src .venv/bin/python notebooks/a2_baselines.py [suffix]   (default _serving90; _serving90_c2 after C2)
Out:  data/evaluation/a2_baselines_serving90.csv (scores per row),
      data/evaluation/a2_baselines_paired_serving90.csv
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import deep_holdout as H
from canopy.evaluation import dense as DN
from canopy.evaluation import robustness as R
from canopy.features.seasons import detect_plot_seasons, smooth
from canopy.labels.proxy_labels import build_season_labels

SFX = sys.argv[1] if len(sys.argv) > 1 else "_serving90"
PRED = Path(f"data/evaluation/deep_holdout_predictions{SFX}.csv")
OUT = Path("data/evaluation")
LEAD = pd.Timedelta(days=H.SERVING_LEAD_DAYS)
BLOCK_DAYS, N_BLOCKS = 182, 4
BOOT = 1000


def dip_depth(ts: pd.DataFrame, d: pd.Timestamp) -> float:
    start = d - pd.Timedelta(days=BLOCK_DAYS * N_BLOCKS)
    scores = []
    for _, g in ts[ts["date"] < d].groupby(["orbit_pass", "relative_orbit"]):
        g = g.sort_values("date")
        sm = pd.Series(smooth(g["VH"].reset_index(drop=True)), index=g["date"].to_numpy())
        sm = sm[sm.index >= start]
        mins = [sm[(sm.index >= start + pd.Timedelta(days=BLOCK_DAYS * k)) &
                   (sm.index < start + pd.Timedelta(days=BLOCK_DAYS * (k + 1)))].min() for k in range(N_BLOCKS)]
        mins = [m for m in mins if not np.isnan(m)]
        if mins:
            scores.append(float(np.median(mins)))
    return float(np.mean(scores)) if scores else np.nan


def within_w(y, s, w):
    return R._within(R._window_aucs(y, s, w), weighted=True)


def main():
    p = pd.read_csv(PRED, dtype={"fold": str})
    p = p[(p["variant"] == "cnn_seq_feat") & (p["sigma_db"] == 0) & p["served"]].reset_index(drop=True)

    # Window starts and the dense labels exactly as the un-jittered run built them.
    t = R.variant_tables(R.Variant("holdout", "data/timeseries"), 0.0, 0)
    start = {t.mapping[w.window_id]: w.start for w in t.windows}
    plots, ts = DN.load_dense()
    rule = R.PRE_C2_RULE if SFX == "_serving90" else R.LabelRule()   # _serving90 ran before C2's guard
    seasons = {n: detect_plot_seasons(ts[n], rule.max_season_days)[0] for n in plots["name"]}
    labels = build_season_labels(plots, seasons, ts, t.windows, max_season_days=rule.max_season_days,
                                 exclude_flooded_overlong=rule.exclude_flooded_overlong,
                                 exclude_flooded_shortfall=rule.exclude_flooded_shortfall,
                                 same_track_amplitude=rule.same_track_amplitude,
                                 exclude_flooded_no_harvest=rule.exclude_flooded_no_harvest,
                                 exclude_merged_season=rule.exclude_merged_season)

    p["window_start"] = p["window_id"].map(start)
    hist = p[["plot", "window_start"]].copy()
    H._history_at(hist, labels, LEAD)
    p["persistence"] = hist["prior_missed"].to_numpy()
    p["dip_depth"] = [dip_depth(ts[a], b - LEAD) for a, b in zip(p["plot"], p["window_start"])]
    print(f"rows {len(p)}, dip_depth missing {int(p['dip_depth'].isna().sum())}", flush=True)
    p["dip_depth"] = p["dip_depth"].fillna(p["dip_depth"].median())
    p.to_csv(OUT / f"a2_baselines{SFX}.csv", index=False)

    rows = []
    for fold, g in p.groupby("fold"):
        y, w, tiles = g["y"].to_numpy(), g["window_id"].to_numpy(), g["tile"].to_numpy()
        s = {k: g[k].to_numpy(dtype=float) for k in ("prob", "dip_depth", "persistence")}
        point = {k: within_w(y, v, w) for k, v in s.items()}
        idx_by = {tt: np.where(tiles == tt)[0] for tt in np.unique(tiles)}
        keys = list(idx_by)
        rng = np.random.default_rng(0)
        diffs = {"dip_depth": [], "persistence": []}
        for _ in range(BOOT):
            idx = np.concatenate([idx_by[k] for k in rng.choice(keys, len(keys), replace=True)])
            cnn = within_w(y[idx], s["prob"][idx], w[idx])
            for b in diffs:
                diffs[b].append(cnn - within_w(y[idx], s[b][idx], w[idx]))
        for b, dd in diffs.items():
            dd = np.asarray(dd)
            lo, hi = np.nanquantile(dd, 0.025), np.nanquantile(dd, 0.975)
            rows.append({"fold": fold, "baseline": b, "cnn_auc": point["prob"], "baseline_auc": point[b],
                         "diff": point["prob"] - point[b], "lo": lo, "hi": hi,
                         "cnn_adds_value": bool(lo > 0), "rows": len(g), "bad": int(y.sum()), "tiles": len(keys)})
        # descriptive: CNN within dip-depth tertiles
        g = g.assign(tertile=pd.qcut(g["dip_depth"], 3, labels=["deep", "middle", "shallow"]))
        for tt, gg in g.groupby("tertile", observed=True):
            print(f"  {fold} dip tertile {tt}: rows {len(gg)}, bad {int(gg['y'].sum())}, "
                  f"CNN within-season AUC {within_w(gg['y'].to_numpy(), gg['prob'].to_numpy(), gg['window_id'].to_numpy()):.3f}")
    out = pd.DataFrame(rows)
    out.to_csv(OUT / f"a2_baselines_paired{SFX}.csv", index=False)
    with pd.option_context("display.width", 200, "display.float_format", "{:.3f}".format):
        print(out.to_string(index=False))


if __name__ == "__main__":
    main()
