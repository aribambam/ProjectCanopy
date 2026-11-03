"""E4 of docs/preregistration-2026-11-01.md (rules 5f7d2f1, frozen F 8b1971a): final test on untouched data.

Stages:
  windows   regional windows on the extended 584 pool: dates only, no label or score read.
  checks    labels on the extended series: how many earlier-window labels change, and
            the share of the test window's rows with a label.
  compare   F, the dip rule, persistence and lr_hist_all on the 2026 window, on the radar
            label and on optical-bad, plus the D1 (VV) retest. Needs the two runs:
              deep_holdout.py --serving --fresh --runs 0 --train-seeds 0 1 2 --variants cnn_seq_feat lr_hist_all --tag e4
              deep_holdout.py --serving --fresh --runs 0 --train-seeds 0 1 2 --variants cnn_seq_feat --extra vv --tag e4vv

Reading (fixed in the pre-registration):
  Holds up: F's 95% interval lies above 0.5 on both labels and its radar-label AUC is >= 0.68.
  Serve the CNN if E1's "adds to the rule" holds (it did not) or a paired 95% interval of
  (F - dip rule) lies above 0 in E4 on the radar label or on optical-bad. Otherwise serve the dip rule.

Run:  PYTHONPATH=src .venv/bin/python notebooks/e4_final_test.py windows|checks|compare
Out:  data/evaluation/e4_*.csv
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
from canopy.features.seasons import detect_plot_seasons
from canopy.labels.proxy_labels import build_season_labels

OUT = Path("data/evaluation")
SEEDS = (0, 1, 2)
BOOT = 1000
Q = (0.025, 0.975)
LEAD = pd.Timedelta(days=90)
CUT = -0.15
GREEN_WEEKS = (16, 26)
MIN_LABELLED = 0.80
HOLD_MIN_AUC = 0.68


def _labels(t, plots, ts):
    rule = R.LabelRule()
    seasons = {n: detect_plot_seasons(ts[n], rule.max_season_days)[0] for n in plots["name"]}
    return build_season_labels(plots, seasons, ts, t.windows, max_season_days=rule.max_season_days,
                               exclude_flooded_overlong=rule.exclude_flooded_overlong,
                               exclude_flooded_shortfall=rule.exclude_flooded_shortfall,
                               same_track_amplitude=rule.same_track_amplitude,
                               exclude_flooded_no_harvest=rule.exclude_flooded_no_harvest,
                               exclude_merged_season=rule.exclude_merged_season)


def windows():
    from canopy.features.canonical import cluster_canonical_events
    from canopy.features.credit_features import canonical_event_summary
    plots, ts = R.load_series(H.E4_TS)
    cap = R.LabelRule().max_season_days
    seasons = {n: detect_plot_seasons(ts[n], cap)[0] for n in plots["name"]}
    from canopy.labels.windows import detect_regional_windows
    pooled = [(n, canonical_event_summary(c)) for n in plots["name"]
              for c in cluster_canonical_events(seasons[n], tolerance_days=30)]
    w, _ = detect_regional_windows(pooled, pd.Timestamp(R.ARCHIVE_START))
    print(pd.DataFrame([(x.window_id, x.start.date(), x.end.date()) for x in w], columns=["id", "start", "end"]).to_string(index=False))
    print("latest reading", max(ts[n]["date"].max() for n in plots["name"]).date())


def checks():
    H.use_fresh_data()
    t = R.variant_tables(R.Variant("holdout", str(H.E4_TS)), 0.0, 0)
    plots, ts = DN.load_dense()
    lab = _labels(t, plots, ts).assign(pool="dense")
    lab["window_id"] = lab["window_id"].map(t.mapping)
    return lab, t


def main():
    {"windows": windows, "checks": run_checks, "compare": compare}[sys.argv[1]]()


def run_checks():
    lab, t = checks()
    plots, _ = DN.load_dense()
    print("detected windows (start, end, slot):", [(str(w.start.date()), str(w.end.date()), t.mapping[w.window_id]) for w in t.windows[-5:]])
    print("labelled rows per window, dense boxes (no flags read):")
    print((lab.groupby("window_id").size() / len(plots)).round(3).to_string())
    old = pd.read_csv(OUT / "e0_rows.csv", dtype={"fold": str})[["plot", "window_id", "y", "criteria_flags"]]
    m = old.merge(lab[["plot", "window_id", "label", "criteria_flags"]], on=["plot", "window_id"], how="left", suffixes=("", "_new"))
    m["changed"] = m["y"] != m["label"]
    print("earlier-window labels on hold-out rows that change on the longer series:")
    print(m.groupby("window_id")["changed"].agg(rows="size", changed="sum"))
    w = lab[lab["window_id"] == H.E4_TEST_WINDOW]
    share = len(w) / len(plots)
    print(f"test window {H.E4_TEST_WINDOW}: {len(w)} labelled rows of {len(plots)} dense boxes, share {share:.3f} "
          f"(needs >= {MIN_LABELLED}), flag counts withheld until compare")
    pd.DataFrame([{"window": H.E4_TEST_WINDOW, "labelled": len(w), "boxes": len(plots), "share": share}]).to_csv(OUT / "e4_checks.csv", index=False)
    m.groupby("window_id")["changed"].agg(rows="size", changed="sum").to_csv(OUT / "e4_label_changes.csv")


def optical(rows: pd.DataFrame, start: pd.Timestamp) -> pd.DataFrame:
    """Anomaly per test row: peak NDVI (>= 2 views) in the green period minus the median of the
    box's peaks in the earlier seasons of E0 (at least 2 with >= 2 views)."""
    import e0_label_oddities as E0
    daily = E0.box_ndvi_daily(rows)
    daily.to_parquet(OUT / "e4_box_ndvi_daily.parquet", index=False)
    a, b = GREEN_WEEKS
    x = daily[(daily["date"] >= start + pd.Timedelta(weeks=a)) & (daily["date"] < start + pd.Timedelta(weeks=b))]
    m = x.groupby("plot")["ndvi"].agg(peak_ndvi="max", peak_views="size")
    old = pd.read_csv(OUT / "e0_rows.csv", dtype={"fold": str})
    old = old[old["peak_views"] >= 2].groupby("plot")["peak_ndvi"].agg(ref="median", n_ref="size")
    r = rows.join(m, on="plot").join(old, on="plot")
    r["peak_views"] = r["peak_views"].fillna(0)
    r["anomaly"] = np.where((r["peak_views"] >= 2) & (r["n_ref"] >= 2), r["peak_ndvi"] - r["ref"], np.nan)
    return r


def auc(y, s, w):
    return R._within(R._window_aucs(y, s, w), weighted=True)


def boot(g: pd.DataFrame, y: np.ndarray, cols: dict):
    """cols: {name: [score arrays]}; a model's AUC is the mean over its arrays."""
    w, tiles = g["window_id"].to_numpy(), g["tile"].to_numpy()
    score = lambda idx: {m: float(np.nanmean([auc(y[idx], c[idx], w[idx]) for c in cs])) for m, cs in cols.items()}
    point = score(np.arange(len(g)))
    idx_by = {t: np.where(tiles == t)[0] for t in np.unique(tiles)}
    keys = list(idx_by)
    rng = np.random.default_rng(0)
    res = {m: [] for m in cols}
    for _ in range(BOOT):
        s = score(np.concatenate([idx_by[k] for k in rng.choice(keys, len(keys), replace=True)]))
        for m, v in s.items():
            res[m].append(v)
    return point, {m: np.asarray(v, dtype=float) for m, v in res.items()}


def compare():
    import a2_baselines as A2
    keys = ["plot", "window_id"]
    p = pd.read_csv(OUT / "deep_holdout_predictions_serving90_e4.csv", dtype={"fold": str})
    p = p[(p["sigma_db"] == 0) & p["served"]]
    vv = pd.read_csv(OUT / "deep_holdout_predictions_serving90_e4vv.csv", dtype={"fold": str})
    vv = vv[(vv["sigma_db"] == 0) & vv["served"]]
    cnn = p[p["variant"] == "cnn_seq_feat"].pivot_table(index=keys, columns="train_seed", values="prob")
    cnn.columns = [f"cnn_{s}" for s in cnn.columns]
    vvw = vv.pivot_table(index=keys, columns="train_seed", values="prob")
    vvw.columns = [f"vv_{s}" for s in vvw.columns]
    lr = p[(p["variant"] == "lr_hist_all") & (p["train_seed"] == 0)].set_index(keys)["prob"].rename("lr_hist_all")
    meta = p[p["variant"] == "cnn_seq_feat"].drop_duplicates(keys).set_index(keys)[["y", "flag", "tile", "fold"]]
    d = meta.join(cnn).join(vvw).join(lr).reset_index()
    assert not d.drop(columns=["flag"]).isna().any().any(), "contenders were scored on different rows"

    H.use_fresh_data()
    t = R.variant_tables(R.Variant("holdout", str(H.E4_TS)), 0.0, 0)
    start = {t.mapping[w.window_id]: w.start for w in t.windows}[H.E4_TEST_WINDOW]
    plots, ts = DN.load_dense()
    d["window_start"] = start
    d["dip_depth"] = [A2.dip_depth(ts[n], start - LEAD) for n in d["plot"]]
    d["dip_depth"] = d["dip_depth"].fillna(d["dip_depth"].median())
    labels = _labels(t, plots, ts)
    hist = d[["plot", "window_start"]].copy()
    H._history_at(hist, labels, LEAD)
    d["persistence"] = hist["prior_missed"].to_numpy()

    d["p_start"] = start
    d = optical(d, start)
    d.to_csv(OUT / "e4_rows.csv", index=False)

    cols = lambda g: {"F": [g[f"cnn_{s}"].to_numpy() for s in SEEDS], "F_vv": [g[f"vv_{s}"].to_numpy() for s in SEEDS],
                      **{m: [g[m].to_numpy(dtype=float)] for m in ("dip_depth", "persistence", "lr_hist_all")}}
    has = d[d["anomaly"].notna()]
    sets = {"radar": (d, d["y"].to_numpy()), "optical": (has, (has["anomaly"] <= CUT).astype(int).to_numpy())}
    aucs, paired = [], []
    for name, (g, y) in sets.items():
        point, sam = boot(g, y, cols(g))
        for m, v in point.items():
            aucs.append({"label": name, "model": m, "auc": v, "lo": np.nanquantile(sam[m], Q[0]), "hi": np.nanquantile(sam[m], Q[1]),
                         "bad": int(y.sum()), "rows": len(g), "tiles": g["tile"].nunique()})
        for a, b in (("F", "dip_depth"), ("F_vv", "F")):
            dd = sam[a] - sam[b]
            paired.append({"label": name, "a": a, "b": b, "diff": point[a] - point[b], "lo": np.nanquantile(dd, Q[0]),
                           "hi": np.nanquantile(dd, Q[1]), "share_above_0": float(np.nanmean(dd > 0))})
    seedrows = [{"label": n, "train_seed": s, "auc": auc(y, g[f"cnn_{s}"].to_numpy(), g["window_id"].to_numpy())}
                for n, (g, y) in sets.items() for s in SEEDS]
    A, P, S = pd.DataFrame(aucs), pd.DataFrame(paired), pd.DataFrame(seedrows)
    A.to_csv(OUT / "e4_auc.csv", index=False)
    P.to_csv(OUT / "e4_paired.csv", index=False)
    S.to_csv(OUT / "e4_seeds.csv", index=False)
    flags = d["flag"].fillna("none").value_counts().to_dict()
    both = int(((d["anomaly"] <= CUT) & (d["y"] == 1)).sum())
    with pd.option_context("display.width", 200, "display.float_format", "{:.3f}".format):
        print("flags", flags, "| optical-bad with a radar-bad label:", both)
        print(A.to_string(index=False))
        print(P.to_string(index=False))
        print(S.to_string(index=False))
    f = A[A["model"] == "F"].set_index("label")
    holds = bool((f["lo"] > 0.5).all() and f.at["radar", "auc"] >= HOLD_MIN_AUC)
    win = P[(P["a"] == "F") & (P["lo"] > 0)]
    print(f"\nE4 reading: {'HOLDS UP' if holds else 'DOES NOT HOLD ON FRESH DATA'}")
    print(f"SERVED MODEL: {'keep the CNN' if len(win) else 'serve the dip-depth rule'} (F beats the rule on: {win['label'].tolist() or 'nothing'}; E1 did not)")


if __name__ == "__main__":
    main()
