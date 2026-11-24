"""Proxy distress labels — one row per (plot, regional season window).

See docs/proxy-label-methodology.md for the why (anti-circularity firewall,
validation plan) and docs/execution-plan.md Task 6 for the exact label
definition this implements. Distress = 1 if ANY of:

1. amplitude_shortfall — season's peak amplitude < reference - margin_db.
2. missed_season — no transplant in a window where the plot is
   historically active (planted in >=2 prior recognized windows).
   Since 2026-10-03, a window where the radar shows a planting flood but
   the season ran past the length cap is NOT a missed season (the field was
   flooded); it is left unlabelled. See flooded_but_overlong.
   Since 2026-10-30 (pre-registered test C2), a window that follows a
   season the radar may have merged with the next one is also left
   unlabelled. See merged_season_transplants.
3. flood_damage — a flood anomaly inside the season's growth phase, AND
   the season already fails criterion 1 (this is a refinement flag, never
   independent of amplitude_shortfall).

in_progress seasons are never label targets (their outcome isn't known
yet) — a (plot, window) with an in_progress match is skipped entirely, not
labeled 0. A plot with no season in a window it was never historically
active in is also skipped — "missed" is only meaningful for a plot that
actually had a pattern to miss.
"""

from dataclasses import dataclass

import numpy as np
import pandas as pd

from canopy.features.canonical import DEFAULT_TOLERANCE_DAYS, cluster_canonical_events
from canopy.features.credit_features import canonical_event_summary, detect_flood_anomalies
import canopy.features.seasons as SEAS
from canopy.features.seasons import MAX_SEASON_DAYS, detect_track_seasons

AMPLITUDE_MARGIN_DB_DEFAULT = 3.0
MIN_OWN_SEASONS_FOR_OWN_REFERENCE = 3
MIN_PRIOR_WINDOWS_FOR_HISTORICAL_ACTIVITY = 2
# Near-dip bands of the merged-season guard = robustness.GreyZone's dip/drop bands.
MERGED_NEAR_DIP_BAND_DB = 2.0
MERGED_NEAR_DROP_BAND_DB = 1.0


def build_events_by_plot(plots_df: pd.DataFrame, seasons_by_plot: dict, tolerance_days: int = DEFAULT_TOLERANCE_DAYS) -> dict:
    events_by_plot = {}
    for name in plots_df["name"]:
        clusters = cluster_canonical_events(seasons_by_plot[name], tolerance_days=tolerance_days)
        events = sorted((canonical_event_summary(c) for c in clusters), key=lambda e: e["transplant_date"])
        events_by_plot[name] = events
    return events_by_plot


def plot_flood_anomaly_dates(ts_df: pd.DataFrame, seasons: list, tolerance_days: int = DEFAULT_TOLERANCE_DAYS) -> list:
    """Deduped flood-anomaly dates for one plot, across all its tracks —
    same dedup approach as credit_features.compute_plot_features's feature
    #7 (a real anomaly can be seen by more than one track)."""
    all_transplants = [s.transplant_date for s in seasons]
    raw = []
    for _, track_df in ts_df.groupby(["orbit_pass", "relative_orbit"]):
        raw.extend(detect_flood_anomalies(track_df, all_transplants))
    clusters = []
    for d in sorted(raw):
        placed = False
        for c in clusters:
            if abs((c[0] - d).days) <= tolerance_days:
                c.append(d)
                placed = True
                break
        if not placed:
            clusters.append([d])
    return [c[0] for c in clusters]


def event_harvest_date(event: dict):
    """canonical_event_summary doesn't carry harvest_date directly (only
    transplant_date + length_days, mean-aggregated across cluster members
    the same way) — derive it the same way rather than touching Task 4's
    approved code. None for in_progress events (no length_days)."""
    if event["status"] != "complete" or event["length_days"] is None:
        return None
    return event["transplant_date"] + pd.Timedelta(days=event["length_days"])


def find_matched_event(events: list, window) -> dict:
    """The plot's canonical event (if any) whose transplant falls in this
    window. Windows are built from these same events with a gap-based cut,
    so at most one should match; defensively returns the earliest."""
    matches = [e for e in events if window.start <= e["transplant_date"] <= window.end]
    return matches[0] if matches else None


def _label_track(event: dict):
    """The viewing geometry an event's amplitude is judged on: the ascending
    track when it saw the season (consistent ~26-31 passes a year throughout
    the archive), else whichever track did."""
    tracks = sorted(event.get("peak_by_track", {}))
    asc = [t for t in tracks if t.startswith("ASCENDING")]
    return asc[0] if asc else (tracks[0] if tracks else None)


def amplitude_reference(this_event: dict, own_events: list, window, margin_db: float, same_track: bool = False):
    """Reference peak_amplitude_db for the amplitude-shortfall criterion.
    Plot's own OTHER complete seasons if it has >=3; else the pool median
    of other plots' complete seasons within this same window.

    same_track (option, NOT the default): the event's peak and every reference
    peak are read from ONE viewing geometry (_label_track). Tested 2026-10-09:
    physically more consistent, but agreement with Sentinel-2 greenness fell
    (0.572 -> 0.531), so production keeps the track-averaged peak. Returns
    (reference, source, n, own peak)."""
    if same_track:
        track = _label_track(this_event)
        if track is None:
            return None, "no_track", 0, None
        own_peak = this_event["peak_by_track"][track]
        get = lambda e: e.get("peak_by_track", {}).get(track)
    else:
        own_peak = this_event["peak_amplitude_db"]
        get = lambda e: e["peak_amplitude_db"]
    own_others = [get(e) for e in own_events
                  if e is not this_event and e["status"] == "complete" and get(e) is not None]
    if len(own_others) >= MIN_OWN_SEASONS_FOR_OWN_REFERENCE:
        return float(np.median(own_others)), "own_history", len(own_others), own_peak

    pool_vals = [get(e) for _, e in window.plot_events if e["status"] == "complete" and get(e) is not None]
    if not pool_vals:
        return None, "pool_window", 0, own_peak
    return float(np.median(pool_vals)), "pool_window", len(pool_vals), own_peak


@dataclass
class LabelRow:
    plot: str
    window_id: str
    window_start: pd.Timestamp
    window_end: pd.Timestamp
    label: int
    criteria_flags: str
    n_prior_seasons: int
    confidence_context: str
    peak_amplitude_db: float
    reference_db: float
    reference_source: str


def label_plot_window(
    plot_name: str,
    window,
    prior_windows: list,
    events_by_plot: dict,
    flood_dates_by_plot: dict,
    margin_db: float = AMPLITUDE_MARGIN_DB_DEFAULT,
    same_track: bool = False,
) -> LabelRow:
    """Returns None if this (plot, window) is excluded entirely (in-progress
    match, or no season and not historically active)."""
    events = events_by_plot[plot_name]
    this_event = find_matched_event(events, window)

    if this_event is not None and this_event["status"] == "in_progress":
        return None

    n_prior_seasons = sum(
        1
        for e in events
        if e["status"] == "complete" and event_harvest_date(e) is not None and event_harvest_date(e) < window.start
    )

    if this_event is not None:
        ref_db, ref_source, _, own_peak = amplitude_reference(this_event, events, window, margin_db, same_track)
        amp_fired = ref_db is not None and own_peak < ref_db - margin_db
        flood_dates = flood_dates_by_plot[plot_name]
        this_harvest = event_harvest_date(this_event)
        flood_fired = amp_fired and this_harvest is not None and any(
            this_event["transplant_date"] <= d <= this_harvest for d in flood_dates
        )
        flags = []
        if amp_fired:
            flags.append("amplitude_shortfall")
        if flood_fired:
            flags.append("flood_damage")
        return LabelRow(
            plot=plot_name,
            window_id=window.window_id,
            window_start=window.start,
            window_end=window.end,
            label=1 if flags else 0,
            criteria_flags=",".join(flags) if flags else "none",
            n_prior_seasons=n_prior_seasons,
            confidence_context=this_event["confidence"],
            peak_amplitude_db=own_peak,
            reference_db=ref_db,
            reference_source=ref_source,
        )

    # No season in this window — only "missed" if historically active.
    active_prior_matches = [
        find_matched_event(events, w) for w in prior_windows
    ]
    n_active = sum(1 for m in active_prior_matches if m is not None)
    if n_active < MIN_PRIOR_WINDOWS_FOR_HISTORICAL_ACTIVITY:
        return None  # never active in this wave — excluded, not labeled

    last_active = next((m for m in reversed(active_prior_matches) if m is not None), None)
    return LabelRow(
        plot=plot_name,
        window_id=window.window_id,
        window_start=window.start,
        window_end=window.end,
        label=1,
        criteria_flags="missed_season",
        n_prior_seasons=n_prior_seasons,
        confidence_context=last_active["confidence"] if last_active else "unknown",
        peak_amplitude_db=None,
        reference_db=None,
        reference_source=None,
    )


def flooded_but_overlong(ts: pd.DataFrame, start, end, max_season_days: int = MAX_SEASON_DAYS,
                         include_no_harvest: bool = True) -> bool:
    """True if any track has a planting flood in [start, end] whose season was
    rejected only for running past the length cap, or for having no harvest
    drop before the next dip -- a field that was flooded and planted, which
    "missed season" (didn't plant) would misdescribe."""
    for (op, ro), tdf in ts.groupby(["orbit_pass", "relative_orbit"]):
        _, rej = detect_track_seasons(tdf.sort_values("date").reset_index(drop=True), f"{op}_{ro}", max_season_days)
        for r in rej:
            if r.transplant_date is None or not (start <= r.transplant_date <= end):
                continue
            if r.reason.startswith("length_days=") and int(r.reason.split("=")[1].split()[0]) > max_season_days:
                return True
            # Since 2026-10-09: a planting flood followed by crop growth whose
            # harvest drop was not seen before the next dip is also a planted
            # field, not a missed season. Audit: these 35 labels were greener on
            # Sentinel-2 than normal seasons (median NDVI 0.88 vs 0.85).
            if include_no_harvest and r.reason.startswith("no harvest observed"):
                return True
    return False


def merged_season_transplants(ts: pd.DataFrame, max_season_days: int = MAX_SEASON_DAYS) -> list:
    """Transplant dates of complete seasons, on any track, that may hide a
    second planting (pre-registered test C2, adopted 2026-10-30 after a blind
    visual check: 7 of 9 decided cases were planted). A season is flagged when
    (a) its harvest index is the next dip itself, or (b) between its dip and
    its harvest the smoothed VH has a local minimum below the dip threshold +
    MERGED_NEAR_DIP_BAND_DB that dropped at least DIP_MIN_DROP_DB -
    MERGED_NEAR_DROP_BAND_DB from the preceding maximum: a second flood the dip
    test narrowly failed to count. The threshold is read at call time."""
    out = []
    for (op, ro), tdf in ts.groupby(["orbit_pass", "relative_orbit"]):
        tdf = tdf.sort_values("date").reset_index(drop=True)
        seasons, _ = detect_track_seasons(tdf, f"{op}_{ro}", max_season_days)
        sm = SEAS.smooth(tdf["VH"])
        minima, maxima = SEAS.local_extrema(sm, tdf["VH"].to_numpy())
        dips = SEAS.transplant_dip_indices(sm, minima, maxima)
        idx_of = {d: i for i, d in enumerate(tdf["date"])}
        for s in seasons:
            if s.status != "complete":
                continue
            dip, harv = idx_of[s.transplant_date], idx_of[s.harvest_date]
            nxt = [d for d in dips if d > dip]
            if nxt and harv == nxt[0]:
                out.append(s.transplant_date)
                continue
            for i in minima:
                if dip < i < harv:
                    prev = [m for m in maxima if m < i]
                    drop = sm[prev[-1]] - sm[i] if prev else float("inf")
                    if (sm[i] < SEAS.DIP_VH_THRESHOLD_DB + MERGED_NEAR_DIP_BAND_DB
                            and drop >= SEAS.DIP_MIN_DROP_DB - MERGED_NEAR_DROP_BAND_DB):
                        out.append(s.transplant_date)
                        break
    return out


def follows_merged_season(transplants: list, window, windows: list) -> bool:
    """True if `window` is the first window starting after a flagged transplant."""
    starts = sorted(w.start for w in windows)
    for t in transplants:
        later = [s for s in starts if s > t]
        if later and later[0] == window.start:
            return True
    return False


def build_season_labels(
    plots_df: pd.DataFrame,
    seasons_by_plot: dict,
    ts_by_plot: dict,
    windows: list,
    margin_db: float = AMPLITUDE_MARGIN_DB_DEFAULT,
    max_season_days: int = MAX_SEASON_DAYS,
    exclude_flooded_overlong: bool = True,
    exclude_flooded_shortfall: bool = True,
    same_track_amplitude: bool = False,
    exclude_flooded_no_harvest: bool = True,
    exclude_merged_season: bool = True,
) -> pd.DataFrame:
    """max_season_days must match the cap the seasons were detected with.
    exclude_flooded_overlong=False reproduces the pre-2026-10-03 labels.
    exclude_flooded_shortfall (production default since 2026-10-09): a season flagged amplitude_shortfall AND
    flood_damage (a deep radar dip during growth) is left unlabelled instead
    of bad. Sentinel-2 audit 2026-10-09: these 27 labels were GREENER than
    normal seasons (agreement 0.37, 95% CI 0.26-0.48) -- standing water under
    a healthy crop lowers the radar peak, so the shortfall is a measurement
    artefact rather than a weak crop.
    same_track_amplitude: option, off by default; see amplitude_reference.
    exclude_flooded_no_harvest (default since 2026-10-09): see flooded_but_overlong.
    exclude_merged_season (default since 2026-10-30): see merged_season_transplants."""
    events_by_plot = build_events_by_plot(plots_df, seasons_by_plot)
    flood_dates_by_plot = {
        name: plot_flood_anomaly_dates(ts_by_plot[name], seasons_by_plot[name])
        for name in plots_df["name"]
    }

    merged = {}
    rows = []
    for w_idx, window in enumerate(windows):
        prior_windows = windows[:w_idx]
        for name in plots_df["name"]:
            row = label_plot_window(name, window, prior_windows, events_by_plot, flood_dates_by_plot, margin_db,
                                    same_track=same_track_amplitude)
            if row is None:
                continue
            if (exclude_flooded_overlong and row.criteria_flags == "missed_season"
                    and flooded_but_overlong(ts_by_plot[name], window.start, window.end, max_season_days,
                                             include_no_harvest=exclude_flooded_no_harvest)):
                continue
            if exclude_merged_season and row.criteria_flags == "missed_season":
                if name not in merged:
                    merged[name] = merged_season_transplants(ts_by_plot[name], max_season_days)
                if follows_merged_season(merged[name], window, windows):
                    continue
            if exclude_flooded_shortfall and row.criteria_flags == "amplitude_shortfall,flood_damage":
                continue
            rows.append(row)

    # No window got a label (a block or field with no season at all): keep the columns, so callers that sort or
    # filter by them see an empty record rather than crash (pre-UAT 2026-11-25: scoring and saving such places gave 500s).
    if not rows:
        from dataclasses import fields as _fields
        return pd.DataFrame(columns=[f.name for f in _fields(LabelRow)])
    return pd.DataFrame([r.__dict__ for r in rows])
