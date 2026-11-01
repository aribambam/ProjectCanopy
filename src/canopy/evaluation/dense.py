"""The 4,756 training-only boxes (config/plots_mada_dense.csv, 2026-10-11).

Same recipe as the 584 production boxes, on a denser grid, never touching a
production box. Their labels use the production rule and the SAME regional
windows (detected on the 584 pool); their calendar-synchrony feature is
computed against their own pool. Used by the deep-learning test, the fresh
hold-out and the served CNN's training set; never scored on the dashboard.
"""

from pathlib import Path

import pandas as pd

from canopy.evaluation import robustness as R
from canopy.features.seasons import detect_plot_seasons
from canopy.labels.proxy_labels import build_season_labels
from canopy.labels.training import build_training_table

DENSE_PLOTS = Path("config/plots_mada_dense.csv")
DENSE_TS = Path("data/timeseries_dense")
JITTER_SEED_OFFSET = 300_000

_cache = None


def load_dense():
    """(plots, {name: series}) for every dense box whose series was extracted."""
    global _cache
    if _cache is None:
        plots = pd.read_csv(DENSE_PLOTS, comment="#")
        plots = plots[plots["name"].map(lambda n: (DENSE_TS / f"{n}.parquet").exists())].reset_index(drop=True)
        _cache = (plots, {n: pd.read_parquet(DENSE_TS / f"{n}.parquet") for n in plots["name"]})
    return _cache


def dense_table(t, sigma: float, seed: int):
    """Training table for the dense boxes, aligned to t (a VariantTables):
    t's regional windows and window renaming, production label rule, label
    history columns. Returns (table, jittered series)."""
    plots, ts = load_dense()
    ts = R.jitter(ts, sigma, seed + JITTER_SEED_OFFSET)
    rule = R.LabelRule()
    cap = rule.max_season_days
    seasons = {n: detect_plot_seasons(ts[n], cap)[0] for n in plots["name"]}
    labels = build_season_labels(plots, seasons, ts, t.windows, max_season_days=cap,
                                 exclude_flooded_overlong=rule.exclude_flooded_overlong,
                                 exclude_flooded_shortfall=rule.exclude_flooded_shortfall,
                                 same_track_amplitude=rule.same_track_amplitude,
                                 exclude_flooded_no_harvest=rule.exclude_flooded_no_harvest,
                                 exclude_merged_season=rule.exclude_merged_season)
    tab = build_training_table(plots, seasons, ts, labels, t.windows, log=lambda *_: None, max_season_days=cap)
    R.add_label_history(tab, labels)
    R._rename_windows([tab], t.mapping)
    return tab, ts
