"""C1 of docs/preregistration-2026-10-30.md: is the bad-season label robust to the -21 dB dip threshold?

Rules committed in 4531d6c; the definition of "flip" was fixed in the
pre-registration's "Changes" section before this script was run.

Re-label the 584 production boxes and the 4,756 hold-out boxes (un-jittered)
at -21.0 (baseline), -20.5 and -21.5 dB. Labels only: no features are rebuilt
and no model is refit. The threshold is the module constant
canopy.features.seasons.DIP_VH_THRESHOLD_DB, read at call time by the dip
test (seasons.py:113), the only place it enters season detection, regional
windows, labels and flooded_but_overlong; patching it changes all of them.

Reported per threshold:
  - whether the regional windows move (start / end per reference slot);
  - flips, on rows labelled at the baseline (n_prior_seasons rule as built):
      out  = baseline missed_season rows whose label at the new threshold is
             anything else or is gone (unlabelled), / baseline missed count
      in   = rows missed_season at the new threshold that were not missed at
             the baseline (any flag or unlabelled), / baseline missed count
    likewise for amplitude_shortfall. The rule uses max(out, in), pooled over
    both box sets and every window.
  - AUC: the A-stage model's hold-out predictions (deep_holdout --serving,
    cnn_seq_feat, un-jittered, served mask as in A1) scored against the
    relabelled test rows; rows unlabelled at the new threshold are dropped,
    rows newly labelled have no prediction and are counted, not scored.

Rule: "robust to the threshold" if at BOTH thresholds max(out, in) <= 15% for
missed_season AND |AUC change| <= 0.03 in both test years.

Run:  PYTHONPATH=src .venv/bin/python notebooks/c1_threshold_sensitivity.py
Out:  data/evaluation/c1_threshold_labels.csv, c1_threshold_summary.csv
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import canopy.features.seasons as SEAS
from canopy.evaluation import dense as DN
from canopy.evaluation import robustness as R
from canopy.features.canonical import cluster_canonical_events
from canopy.features.credit_features import canonical_event_summary
from canopy.labels.proxy_labels import build_season_labels
from canopy.labels.windows import REFERENCE_WINDOW_IDS, detect_regional_windows, reference_mapping

PRED = Path("data/evaluation/deep_holdout_predictions_serving90.csv")
OUT = Path("data/evaluation")
THRESHOLDS = (-21.0, -20.5, -21.5)
FLAGS = ("missed_season", "amplitude_shortfall")


def labels_at(th: float, rule: R.LabelRule = R.PRE_C2_RULE):
    """(labels for 584 + dense boxes keyed by reference window id, windows table).
    C1 ran before C2's guard was adopted, so its rule stays PRE_C2_RULE."""
    SEAS.DIP_VH_THRESHOLD_DB = th
    cap = rule.max_season_days
    kw = dict(max_season_days=cap, exclude_flooded_overlong=rule.exclude_flooded_overlong,
              exclude_flooded_shortfall=rule.exclude_flooded_shortfall,
              same_track_amplitude=rule.same_track_amplitude, exclude_flooded_no_harvest=rule.exclude_flooded_no_harvest,
              exclude_merged_season=rule.exclude_merged_season)
    plots, ts = R.load_series("data/timeseries")
    seasons = {n: SEAS.detect_plot_seasons(ts[n], cap)[0] for n in plots["name"]}
    pooled = [(n, canonical_event_summary(c)) for n in plots["name"]
              for c in cluster_canonical_events(seasons[n], tolerance_days=30)]
    windows, _ = detect_regional_windows(pooled, pd.Timestamp(R.Variant("c1", "data/timeseries").archive_start))
    mapping, _ = reference_mapping(windows, reference=R.EXTENDED_REFERENCE_WINDOW_IDS + REFERENCE_WINDOW_IDS)
    lab = build_season_labels(plots, seasons, ts, windows, **kw).assign(pool="584")
    dplots, dts = DN.load_dense()
    dseasons = {n: SEAS.detect_plot_seasons(dts[n], cap)[0] for n in dplots["name"]}
    dlab = build_season_labels(dplots, dseasons, dts, windows, **kw).assign(pool="dense")
    out = pd.concat([lab, dlab], ignore_index=True)
    out["window_id"] = out["window_id"].map(mapping)
    win = pd.DataFrame([(mapping[w.window_id], w.start, w.end) for w in windows], columns=["window_id", "start", "end"])
    return out[["plot", "pool", "window_id", "label", "criteria_flags"]], win


def flips(base: pd.DataFrame, new: pd.DataFrame, flag: str) -> dict:
    m = base.merge(new, on=["plot", "window_id"], how="outer", suffixes=("_b", "_n"))
    is_b = m["criteria_flags_b"] == flag
    is_n = m["criteria_flags_n"] == flag
    nb = int(is_b.sum())
    out_, in_ = int((is_b & ~is_n).sum()), int((is_n & ~is_b).sum())
    return {f"{flag}_base": nb, f"{flag}_new": int(is_n.sum()), f"{flag}_out": out_, f"{flag}_in": in_,
            f"{flag}_out_share": out_ / nb if nb else np.nan, f"{flag}_in_share": in_ / nb if nb else np.nan}


def main():
    built = {th: labels_at(th) for th in THRESHOLDS}
    SEAS.DIP_VH_THRESHOLD_DB = -21.0
    lab = pd.concat([l.assign(threshold=th) for th, (l, _) in built.items()], ignore_index=True)
    lab.to_csv(OUT / "c1_threshold_labels.csv", index=False)

    base, wbase = built[-21.0]
    pred = pd.read_csv(PRED, dtype={"fold": str})
    pred = pred[(pred["variant"] == "cnn_seq_feat") & (pred["sigma_db"] == 0) & pred["served"]]
    chk = pred.merge(base, on=["plot", "window_id"], how="left")
    agree = float((chk["label"] == chk["y"]).mean())
    print(f"baseline check: -21.0 relabel equals the A1 test labels on {agree:.4f} of {len(chk)} served test rows",
          flush=True)

    def auc_with(labels):
        m = pred.drop(columns="y").merge(labels[["plot", "window_id", "label"]], on=["plot", "window_id"], how="inner")
        return ({f: R._within(R._window_aucs(g["label"].to_numpy(), g["prob"].to_numpy(), g["window_id"].to_numpy()),
                              weighted=True) for f, g in m.groupby("fold")},
                {f: int(len(g)) for f, g in m.groupby("fold")})

    auc_base, _ = auc_with(base)
    rows = []
    for th in THRESHOLDS[1:]:
        new, wnew = built[th]
        w = wbase.merge(wnew, on="window_id", how="outer", suffixes=("_base", "_new"))
        moved = w[(w["start_base"] != w["start_new"]) | (w["end_base"] != w["end_new"])]
        auc_new, n_new = auc_with(new)
        test_new = new[new["window_id"].isin(pred["window_id"].unique()) & new["plot"].isin(pred["plot"].unique())]
        unscored = len(test_new.merge(pred[["plot", "window_id"]], on=["plot", "window_id"], how="left", indicator=True)
                       .query("_merge == 'left_only'"))
        row = {"threshold": th, "windows_moved": len(moved),
               "windows_moved_detail": "; ".join(f"{r.window_id}: {r.start_base} -> {r.start_new}, {r.end_base} -> {r.end_new}"
                                                 for r in moved.itertuples()),
               "test_rows_new_unscored": unscored}
        for flag in FLAGS:
            row.update(flips(base, new, flag))
            for pool in ("584", "dense"):
                row.update({f"{pool}_{k}": v for k, v in flips(base[base["pool"] == pool], new[new["pool"] == pool], flag).items()
                            if k.endswith("share")})
        for f in sorted(auc_base):
            row.update({f"auc_{f}_base": auc_base[f], f"auc_{f}_new": auc_new.get(f, np.nan),
                        f"auc_{f}_change": auc_new.get(f, np.nan) - auc_base[f], f"rows_{f}_new": n_new.get(f, 0)})
        row["missed_flip_max"] = max(row["missed_season_out_share"], row["missed_season_in_share"])
        row["passes"] = bool(row["missed_flip_max"] <= 0.15 and
                             all(abs(row[f"auc_{f}_change"]) <= 0.03 for f in sorted(auc_base)))
        rows.append(row)
    s = pd.DataFrame(rows)
    s.to_csv(OUT / "c1_threshold_summary.csv", index=False)
    with pd.option_context("display.width", 220, "display.max_columns", 60, "display.float_format", "{:.3f}".format):
        print(s.T.to_string())
    robust = bool(s["passes"].all())
    print(f"\nC1 VERDICT (both thresholds: missed-season flips <= 15% and |AUC change| <= 0.03 both years): "
          f"{'ROBUST to the threshold' if robust else 'NOT robust: threshold sensitivity is a main limitation; C2 at all three thresholds'}")


if __name__ == "__main__":
    main()
