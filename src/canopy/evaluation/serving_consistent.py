"""Inputs cut at the decision date, as at serving (2026-10-30).

At serving, the CNN curve, the 9 measurements and prior_missed are all taken
at the day after the last radar reading, about 90 days before the next
planting window. Training and the hold-out used to cut only the curve there:
the measurements and prior_missed were taken at the window start, so
prior_missed included the previous window's label before it could be known
(audit 30 Oct, M-2). These helpers recompute both at the decision date
window_start - lead. Used by notebooks/deep_holdout.py --serving (A1 of
docs/preregistration-2026-10-30.md) and by the served-model fit.
"""

import pandas as pd

from canopy.evaluation import dense as DN
from canopy.evaluation import robustness as R
from canopy.features.seasons import detect_plot_seasons
from canopy.labels.proxy_labels import build_season_labels
from canopy.labels.training import assert_no_leakage, build_training_table, compute_trailing_features
from canopy.models.dataset import AGRONOMIC_FEATURES

SERVING_LEAD_DAYS = 90


def history_at(tab: pd.DataFrame, labels: pd.DataFrame, lead: pd.Timedelta) -> None:
    """prior_missed / last2_missed as R.add_label_history, but counting only
    windows that ended before the row's decision date (window_start - lead).
    In place."""
    shifted = tab.assign(window_start=pd.to_datetime(tab["window_start"]) - lead)
    R.add_label_history(shifted, labels)
    tab["prior_missed"] = shifted["prior_missed"].to_numpy()
    tab["last2_missed"] = shifted["last2_missed"].to_numpy()


def features_at(tab: pd.DataFrame, plots: pd.DataFrame, seasons: dict, ts: dict, lead: pd.Timedelta) -> None:
    """Replaces the 9 measurements with the same features computed at the
    decision date (window_start - lead), over the same pool. In place."""
    for start, idx in tab.groupby(pd.to_datetime(tab["window_start"])).groups.items():
        d = start - lead
        feat, _, max_used = compute_trailing_features(plots, seasons, ts, d)
        assert_no_leakage(max_used, d, context=f"serving-consistent features at {d.date()}")
        feat = feat.set_index("plot")
        for col in AGRONOMIC_FEATURES:
            tab.loc[idx, col] = tab.loc[idx, "plot"].map(feat[col]).to_numpy()


def dense_with_labels(t, sigma: float, seed: int):
    """DN.dense_table, also returning the dense plots, seasons and labels
    (needed to recompute measurements and label history at the decision date)."""
    plots, ts = DN.load_dense()
    ts = R.jitter(ts, sigma, seed + DN.JITTER_SEED_OFFSET)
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
    R._rename_windows([tab], t.mapping)
    return tab, ts, plots, seasons, labels


def lag_tables(t, lead: pd.Timedelta, sigma: float = 0.0, seed: int = 0):
    """The 584-box training table (t.train_tab, in place) and the dense table,
    both with measurements and label history at window_start - lead.
    Returns (dense table, dense series)."""
    dtab, dts, dplots, dseasons, dlabels = dense_with_labels(t, sigma, seed)
    features_at(dtab, dplots, dseasons, dts, lead)
    history_at(dtab, dlabels, lead)
    features_at(t.train_tab, t.plots, t.feat_seasons, t.feat_ts, lead)
    history_at(t.train_tab, t.labels, lead)
    return dtab, dts
