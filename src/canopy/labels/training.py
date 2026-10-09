"""Temporal firewall + training table (Task 6).

The non-negotiable: a training row pairs label(plot, window w) with
features computed ONLY from observations strictly before w's start. This
re-scopes the Task 4 feature logic (build_feature_table) to a cutoff date
by truncating both the raw timeseries and the season list before calling
it — no changes to compute_plot_features/compute_calendar_synchrony
themselves, so there's no way for this to silently diverge from the
already-approved Task 4 feature definitions.
"""

import pandas as pd

from canopy.features.credit_features import build_feature_table
from canopy.features.seasons import MAX_SEASON_DAYS, detect_plot_seasons

MIN_PRIOR_COMPLETE_SEASONS = 2


class LeakageError(Exception):
    pass


def truncate_for_cutoff(ts_df: pd.DataFrame, seasons: list, cutoff: pd.Timestamp):
    """Observations and seasons strictly before cutoff. A season only
    counts if FULLY resolved before cutoff (complete, harvest < cutoff) —
    an in_progress season, or one that finishes at/after cutoff, hasn't
    happened yet as far as a model standing at cutoff is concerned."""
    ts_trunc = ts_df[ts_df["date"] < cutoff].reset_index(drop=True)
    seasons_trunc = [
        s for s in seasons if s.status == "complete" and s.harvest_date is not None and s.harvest_date < cutoff
    ]
    return ts_trunc, seasons_trunc


def compute_trailing_features(plots_df: pd.DataFrame, seasons_by_plot: dict, ts_by_plot: dict, cutoff: pd.Timestamp,
                              max_season_days: int = MAX_SEASON_DAYS, redetect: bool = True):
    """Task 4 features re-scoped to `cutoff`. Returns (csv_df, per_plot_json,
    max_date_used) — max_date_used feeds the leakage assertion.

    redetect (default since 2026-10-09): seasons are detected afresh on the
    readings before the cutoff, instead of detecting on the full record and
    truncating. Detection looks ahead (a peak or harvest is found from later
    readings), so full-record seasons gave ~7% of training rows segmentation
    that was not knowable at their cutoff (audit). seasons_by_plot is then
    unused."""
    ts_trunc_by_plot, seasons_trunc_by_plot = {}, {}
    max_date_used = pd.Timestamp.min
    for name in plots_df["name"]:
        if redetect:
            ts_cut = ts_by_plot[name][ts_by_plot[name]["date"] < cutoff].reset_index(drop=True)
            fresh = detect_plot_seasons(ts_cut, max_season_days)[0] if len(ts_cut) else []
            ts_t, seasons_t = truncate_for_cutoff(ts_cut, fresh, cutoff)
        else:
            ts_t, seasons_t = truncate_for_cutoff(ts_by_plot[name], seasons_by_plot[name], cutoff)
        ts_trunc_by_plot[name] = ts_t
        seasons_trunc_by_plot[name] = seasons_t
        if len(ts_t):
            max_date_used = max(max_date_used, ts_t["date"].max())
        for s in seasons_t:
            max_date_used = max(max_date_used, s.harvest_date)

    all_names = plots_df["name"].tolist()
    csv_df, per_plot_json = build_feature_table(
        plots_df, seasons_trunc_by_plot, ts_trunc_by_plot, calendar_pool_names=all_names
    )
    return csv_df, per_plot_json, max_date_used


def serving_features(plots_df: pd.DataFrame, seasons_by_plot: dict, ts_by_plot: dict):
    """Features for scoring TODAY, defined exactly as every training row is:
    trailing features at a cutoff (the day after the archive's last reading),
    counting complete seasons only. The season still under way is left out,
    as it is for every training cutoff -- scoring it would feed the model a
    half-grown crop it never saw in training (fixed 2026-10-09; before that
    the served features counted in-progress seasons). Returns (csv_df,
    per_plot_json, cutoff)."""
    archive_end = max(ts["date"].max() for ts in ts_by_plot.values())
    cutoff = archive_end + pd.Timedelta(days=1)
    csv_df, per_plot_json, max_used = compute_trailing_features(plots_df, seasons_by_plot, ts_by_plot, cutoff)
    assert_no_leakage(max_used, cutoff, context="serving features")
    return csv_df, per_plot_json, cutoff


def assert_no_leakage(max_date_used: pd.Timestamp, cutoff: pd.Timestamp, context: str = ""):
    """Required, run on every build: a single violation fails it loudly,
    not a warning. See docs/execution-plan.md Task 6, "temporal firewall"."""
    if pd.isna(max_date_used):
        return
    if not (max_date_used < cutoff):
        raise LeakageError(
            f"LEAKAGE{f' ({context})' if context else ''}: max feature-source date "
            f"{max_date_used.date()} is not strictly before window start {cutoff.date()}"
        )


def build_training_table(plots_df: pd.DataFrame, seasons_by_plot: dict, ts_by_plot: dict, labels_df: pd.DataFrame, windows: list, log=print,
                         max_season_days: int = MAX_SEASON_DAYS) -> pd.DataFrame:
    """One row per (plot, window) label that satisfies the temporal
    firewall (>= MIN_PRIOR_COMPLETE_SEASONS complete seasons strictly
    before the window starts) — trailing features + label."""
    eligible = labels_df[labels_df["n_prior_seasons"] >= MIN_PRIOR_COMPLETE_SEASONS]
    windows_by_id = {w.window_id: w for w in windows}

    rows = []
    for window_id, group in eligible.groupby("window_id"):
        window = windows_by_id[window_id]
        cutoff = window.start
        feat_csv, _, max_date_used = compute_trailing_features(plots_df, seasons_by_plot, ts_by_plot, cutoff,
                                                               max_season_days=max_season_days)
        assert_no_leakage(max_date_used, cutoff, context=f"window {window_id}")
        log(f"  window {window_id} (cutoff {cutoff.date()}): trailing features built, "
            f"max observation used {max_date_used.date() if not pd.isna(max_date_used) else 'n/a'} — OK")

        feat_by_plot = feat_csv.set_index("plot").to_dict("index")
        for _, lrow in group.iterrows():
            if lrow["plot"] not in feat_by_plot:
                continue
            # Redundant per-row check (same cutoff, same max_date_used for
            # the whole window) — required "for every row", not just once
            # per cutoff, as defense against a future refactor that breaks
            # the per-window batching.
            assert_no_leakage(max_date_used, cutoff, context=f"{lrow['plot']}/{window_id}")
            frow = feat_by_plot[lrow["plot"]]
            rows.append(
                {
                    "plot": lrow["plot"],
                    "window_id": window_id,
                    "window_start": window.start,
                    "label": lrow["label"],
                    "criteria_flags": lrow["criteria_flags"],
                    **{k: v for k, v in frow.items() if k not in ("plot", "role")},
                }
            )
    return pd.DataFrame(rows)
