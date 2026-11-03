"""Exploratory, 2026-11-03, seen seasons only: are high block scores less reliable when the block's season record has a two-year gap?
For each block-season, the gap is measured on radar cut at the decision date (window start - 90 days), as the dashboard measures it today.
Run from the repo root with PYTHONPATH=src. Changes nothing."""
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import numpy as np
import pandas as pd
sys.path.insert(0, "notebooks")
from canopy.features.canonical import cluster_canonical_events
from canopy.features.credit_features import canonical_event_summary
from canopy.features.seasons import detect_plot_seasons
from canopy.reports.block_facts import season_gap
OUT = Path("data/evaluation")
STARTS = {"2024-03-27": "2024-03-15", "2024-10-17": "2024-09-23", "2025-04-03": "2025-03-22", "2025-10-15": "2025-10-03"}
CUT = -0.15


def part(boxes):
    rows = []
    for b in boxes:
        p = Path("data/timeseries_dense") / f"{b}.parquet"
        if not p.exists():
            continue
        s = pd.read_parquet(p)
        for w, st in STARTS.items():
            d = pd.Timestamp(st) - pd.Timedelta(days=90)
            ts = s[pd.to_datetime(s["date"]) < d]
            ev = [canonical_event_summary(c)["transplant_date"] for c in cluster_canonical_events(detect_plot_seasons(ts)[0], tolerance_days=30)]
            rows.append({"plot": b, "window_id": w, **season_gap(ts, sorted(ev))})
    return rows


if __name__ == "__main__":
    e = pd.read_csv(OUT / "e0_rows.csv", dtype={"fold": str})
    boxes = sorted(e["plot"].unique())
    with ProcessPoolExecutor(7) as pool:
        res = list(pool.map(part, [boxes[i:i + 200] for i in range(0, len(boxes), 200)]))
    g = pd.DataFrame([r for p in res for r in p])
    g.to_csv(OUT / "k8_gaps.csv", index=False)
    print(g.head(2).to_string(), flush=True)
    b = pd.read_csv("data/evaluation/deep_holdout_predictions_serving90_c2.csv", dtype={"fold": str})
    b = b[(b["variant"] == "cnn_seq_feat") & (b["sigma_db"] == 0) & (b["seed"] == 0)].drop_duplicates(["plot", "window_id"])[["plot", "window_id", "prob"]]
    d = e.merge(b, on=["plot", "window_id"]).merge(g, on=["plot", "window_id"])
    gapcol = [c for c in g.columns if "gap" in c and "days" in c][0]
    d["gap2y"] = d[gapcol] >= 730
    d["o"] = (d["anomaly"] <= CUT).where(d["anomaly"].notna()).astype(float)
    d["top5"] = d.groupby("window_id")["prob"].rank(pct=True) > 0.95
    t = d.groupby(["fold", "top5", "gap2y"]).agg(rows=("plot", "size"), radar_bad=("y", "mean"), missed=("flag", lambda s: (s == "missed_season").mean()), optical_rows=("o", "count"), optical_bad=("o", "mean")).reset_index()
    t.to_csv(OUT / "k8_top5.csv", index=False)
    print(t.round(3).to_string(index=False))
    # Decline list with and without holding back gap blocks: what share of the list is bad?
    rows = []
    for f, x in d.groupby("fold"):
        for rule, y in (("all", x), ("gap blocks held back", x[~x["gap2y"]])):
            y = y.assign(top=y.groupby("window_id")["prob"].rank(pct=True) > 0.95)
            s = y[y["top"]]
            rows.append({"fold": f, "rule": rule, "rows_scored": len(y), "declines": len(s), "radar_bad": s["y"].mean(), "optical_bad": s["o"].mean(), "optical_rows": int(s["o"].count()), "gap_share_of_all": x["gap2y"].mean()})
    print(pd.DataFrame(rows).round(3).to_string(index=False))
    pd.DataFrame(rows).to_csv(OUT / "k8_rule.csv", index=False)
