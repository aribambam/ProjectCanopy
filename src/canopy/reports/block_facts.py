"""Plain measurements per block for the lender's to-do list and case file. None of this enters a model.

dip_depth: the A2 dip-depth rule (docs/preregistration-2026-10-30.md): per radar track, the median of the lowest
smoothed VH in each of the last four half-years, averaged over tracks. Higher (shallower) means riskier on that rule.

Season record gap: the longest stretch with no detected planting, from the start of the radar record to its end. A long
gap can be an unplanted field or a detector miss; dips_in_gap says whether the radar itself still dips in that stretch.
"""

import json
from pathlib import Path

import numpy as np
import pandas as pd

from canopy.features.seasons import DIP_VH_THRESHOLD_DB, smooth

BLOCK_DAYS, N_BLOCKS = 182, 4
GAP_MARGIN_DAYS = 30      # a dip this close to a detected planting belongs to that planting
BLOCK_FACTS = Path("data/scores/block_facts.csv")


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


def season_gap(ts: pd.DataFrame, plantings: list) -> dict:
    """The longest stretch without a detected planting, and whether the radar dips inside it."""
    first, last = ts["date"].min(), ts["date"].max()
    marks = [first] + sorted(pd.Timestamp(p) for p in plantings) + [last]
    a, b = max(zip(marks, marks[1:]), key=lambda x: x[1] - x[0])
    margin = pd.Timedelta(days=GAP_MARGIN_DAYS)
    dips = False
    for _, g in ts.groupby(["orbit_pass", "relative_orbit"]):
        g = g.sort_values("date")
        sm = pd.Series(smooth(g["VH"].reset_index(drop=True)), index=g["date"].to_numpy())
        dips = dips or bool((sm[(sm.index > a + margin) & (sm.index < b - margin)] <= DIP_VH_THRESHOLD_DB).any())
    return {"gap_from": a.strftime("%Y-%m-%d"), "gap_to": b.strftime("%Y-%m-%d"), "gap_days": int((b - a).days), "dips_in_gap": dips}


def write_block_facts(names: list, timeseries_dir: Path, features_dir: Path, path: Path = BLOCK_FACTS) -> pd.DataFrame:
    series = {n: pd.read_parquet(timeseries_dir / f"{n}.parquet") for n in names}
    cutoff = max(ts["date"].max() for ts in series.values()) + pd.Timedelta(days=1)    # as scoring.serving_cutoff
    rows = []
    for n, ts in series.items():
        events = json.loads((features_dir / f"{n}.json").read_text()).get("events", [])
        rows.append({"plot": n, "dip_depth": dip_depth(ts, cutoff), **season_gap(ts, [e["transplant_date"] for e in events])})
    out = pd.DataFrame(rows)
    out.to_csv(path, index=False)
    return out
