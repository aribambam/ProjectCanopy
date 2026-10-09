"""Credit-relevant features per plot, computed from detected seasons.

See docs/sentinel1-feature-set.md #1-8 for definitions and the physics/
credit rationale behind each. Features operate on *canonical events* —
cross-track-deduped season detections (canonical.py) — so a single physical
flooding seen by both orbit tracks contributes one event, not two.

Honesty convention: when a plot has too few (or zero) canonical events to
support a statistic (e.g. a forest control with zero seasons, or a single-
season plot with no variance to measure), the feature is reported as 0.0
rather than NaN — 0.0 here means "no signal to measure", not "measured and
found to be exactly zero". `n_canonical_events` is always emitted alongside
so a downstream consumer can tell the difference.
"""

import numpy as np
import pandas as pd

from canopy.features.canonical import DEFAULT_TOLERANCE_DAYS, cluster_canonical_events
from canopy.features.seasons import local_extrema, smooth

# Feature 7: flood anomaly detection.
FLOOD_ANOMALY_VH_THRESHOLD_DB = -25.0
FLOOD_ANOMALY_RISE_DB = 4.0
FLOOD_ANOMALY_RISE_WINDOW_DAYS = 40
# A raw dip within this many days of an already-detected season's transplant
# is that season's own flood, not a separate anomaly.
SEASON_DIP_MATCH_TOLERANCE_DAYS = 5

# Feature 6: regional calendar window. Wider than the 30-day within-plot
# cross-track tolerance because this groups independent plots' planting
# decisions, not the same physical flood seen by two tracks. Kept well
# below the ~150-190 day gap between one plot's own consecutive seasons,
# so it can't merge two of one plot's own cycles into the same window.
REGIONAL_WINDOW_TOLERANCE_DAYS = 60


def _safe_mean(values):
    values = [v for v in values if v is not None and not (isinstance(v, float) and np.isnan(v))]
    return float(np.mean(values)) if values else 0.0


def _safe_std(values):
    values = [v for v in values if v is not None and not (isinstance(v, float) and np.isnan(v))]
    return float(np.std(values, ddof=0)) if len(values) > 1 else 0.0


def _coefficient_of_variation(values):
    values = [v for v in values if v is not None]
    if len(values) < 2:
        return None
    mean = np.mean(values)
    if mean == 0:
        return None
    return float(np.std(values, ddof=0) / abs(mean))


def consistency_score(lengths, amplitudes, growth_rates):
    """Feature #5. Coefficient of variation (CV = std/mean) of season
    length, peak amplitude, and growth rate across a plot's canonical
    events, averaged across whichever of the three have >=2 events to
    compare, then inverted to a [0, 1] regularity score via
    score = 1 / (1 + mean_CV).

    CV=0 (perfectly regular) -> score=1. Higher variability decays toward
    0 but never reaches it. Returns 0.0 (not NaN) when no metric has
    enough events to compute a CV — "no evidence of regularity yet".
    """
    cvs = [c for c in (
        _coefficient_of_variation(lengths),
        _coefficient_of_variation(amplitudes),
        _coefficient_of_variation(growth_rates),
    ) if c is not None]
    if not cvs:
        return 0.0
    return 1.0 / (1.0 + float(np.mean(cvs)))


_CONFIDENCE_RANK = {"low": 0, "medium": 1, "high": 2}


def canonical_event_summary(cluster):
    """Collapse a cluster of Season objects (one physical planting, seen by
    possibly more than one track) into one event-level record."""
    transplant_ord = np.mean([s.transplant_date.toordinal() for s in cluster])
    transplant_date = pd.Timestamp.fromordinal(int(round(transplant_ord)))
    complete = [s for s in cluster if s.status == "complete"]
    growth_rates = []
    for s in cluster:
        days = (s.peak_date - s.transplant_date).days
        if days > 0:
            growth_rates.append(s.peak_amplitude_db / days)
    return {
        "transplant_date": transplant_date,
        "status": "complete" if complete else "in_progress",
        "length_days": _safe_mean([s.length_days for s in complete]) if complete else None,
        "peak_amplitude_db": _safe_mean([s.peak_amplitude_db for s in cluster]),
        # per viewing geometry, so labels can compare like with like (the two
        # tracks read ~2 dB apart in some years; audit 2026-10-09)
        "peak_by_track": {t: _safe_mean([s.peak_amplitude_db for s in cluster if s.track == t])
                          for t in sorted(set(s.track for s in cluster))},
        "growth_rate_db_per_day": _safe_mean(growth_rates) if growth_rates else None,
        "n_obs": int(sum(s.n_obs for s in cluster)),
        "confidence": max((s.confidence for s in cluster), key=lambda c: _CONFIDENCE_RANK[c]),
        "n_tracks": len(set(s.track for s in cluster)),
        "tracks": sorted(set(s.track for s in cluster)),
    }


def detect_flood_anomalies(track_df: pd.DataFrame, season_transplant_dates) -> list:
    """Feature #7, single-track pass. Deep dips (VH < -25 dB) that aren't
    part of an already-detected season and aren't followed by a canopy
    rise (>=4 dB within 40 days) — i.e. a flood with no crop growth after
    it. Distinguishes damage/unscheduled flooding from farming floods."""
    track_df = track_df.sort_values("date").reset_index(drop=True)
    raw = track_df["VH"].to_numpy()
    dates = track_df["date"]
    smoothed = smooth(track_df["VH"])
    minima, _ = local_extrema(smoothed, raw)

    anomalies = []
    for i in minima:
        # Gate on the raw reading, not smoothed: with very sparse tracks
        # (a handful of points in 2024) a centered rolling median's edge
        # window can drag a point's smoothed value well past the threshold
        # even when its own raw VH is nowhere close (seen on
        # kedah_alor_02's DESCENDING track: raw -17.2 dB, smoothed -25.5
        # dB from a 2-point edge window). local_extrema already picks the
        # raw-argmin index within a plateau, so raw[i] is trustworthy here.
        if raw[i] >= FLOOD_ANOMALY_VH_THRESHOLD_DB:
            continue
        d = pd.Timestamp(dates.iloc[i])
        if any(abs((d - std).days) <= SEASON_DIP_MATCH_TOLERANCE_DAYS for std in season_transplant_dates):
            continue
        # Undecidable yet: the track's record ends before the rise window does,
        # so "no crop growth after it" can't be judged. Counting it turned the
        # current season's own planting flood into an "anomaly" at every cutoff
        # (51% of fields at the serving date vs <2% at training cutoffs;
        # audit 2026-10-09).
        if d + pd.Timedelta(days=FLOOD_ANOMALY_RISE_WINDOW_DAYS) > pd.Timestamp(dates.iloc[-1]):
            continue
        window = (dates > d) & (dates <= d + pd.Timedelta(days=FLOOD_ANOMALY_RISE_WINDOW_DAYS))
        future = smoothed[window.to_numpy()]
        rose = len(future) > 0 and (future.max() - smoothed[i]) >= FLOOD_ANOMALY_RISE_DB
        if not rose:
            anomalies.append(d)
    return anomalies


def compute_plot_features(
    plot_name: str,
    timeseries_df: pd.DataFrame,
    seasons: list,
    tolerance_days: int = DEFAULT_TOLERANCE_DAYS,
) -> dict:
    """Features #1-5, #7, #8 for one plot. Feature #6 (calendar synchrony)
    needs the whole paddy-plot pool and is computed separately by
    `compute_calendar_synchrony` then merged in by the caller."""
    clusters = cluster_canonical_events(seasons, tolerance_days=tolerance_days)
    events = sorted((canonical_event_summary(c) for c in clusters), key=lambda e: e["transplant_date"])

    span_days = (timeseries_df.date.max() - timeseries_df.date.min()).days if len(timeseries_df) else 0
    observed_years = span_days / 365.25 if span_days > 0 else 0.0

    # 1. cycles/year
    cycles_per_year = (len(events) / observed_years) if observed_years else 0.0

    # 2. season length (complete seasons only)
    lengths = [e["length_days"] for e in events if e["length_days"] is not None]

    # 3. peak amplitude (complete + in-progress-with-peak == every event;
    # peak is always available once a season is accepted at all)
    amplitudes = [e["peak_amplitude_db"] for e in events]

    # 4. growth rate
    growth_rates = [e["growth_rate_db_per_day"] for e in events if e["growth_rate_db_per_day"] is not None]

    # 7. flood anomalies, deduped across tracks the same way canonical
    # events are (a real anomaly can be seen by both orbit passes).
    all_season_transplants = [s.transplant_date for s in seasons]
    raw_anomalies = []
    for (orbit_pass, relative_orbit), track_df in timeseries_df.groupby(["orbit_pass", "relative_orbit"]):
        for d in detect_flood_anomalies(track_df, all_season_transplants):
            raw_anomalies.append(d)
    anomaly_clusters = []
    for d in sorted(raw_anomalies):
        placed = False
        for cluster in anomaly_clusters:
            if abs((cluster[0] - d).days) <= tolerance_days:
                cluster.append(d)
                placed = True
                break
        if not placed:
            anomaly_clusters.append([d])
    flood_anomaly_count = len(anomaly_clusters)

    # 8. observation quality
    n_obs_total = len(timeseries_df)
    obs_per_year = (n_obs_total / observed_years) if observed_years else 0.0
    frac_low_confidence = (
        sum(1 for e in events if e["confidence"] == "low") / len(events) if events else 0.0
    )
    if n_obs_total > 1:
        gaps = timeseries_df.sort_values("date")["date"].diff().dt.days.dropna()
        longest_gap_days = int(gaps.max()) if len(gaps) else 0
    else:
        longest_gap_days = 0

    recency = recency_features(events, timeseries_df)

    per_year_counts = {}
    for e in events:
        y = int(e["transplant_date"].year)
        per_year_counts[y] = per_year_counts.get(y, 0) + 1

    return {
        "cycles_per_year": cycles_per_year,
        "season_length_mean_days": _safe_mean(lengths),
        "season_length_std_days": _safe_std(lengths),
        "peak_amplitude_mean_db": _safe_mean(amplitudes),
        "peak_amplitude_std_db": _safe_std(amplitudes),
        "growth_rate_mean_db_per_day": _safe_mean(growth_rates),
        "consistency_score": consistency_score(lengths, amplitudes, growth_rates),
        "flood_anomaly_count": flood_anomaly_count,
        "obs_per_year": obs_per_year,
        "frac_low_confidence_seasons": frac_low_confidence,
        "longest_gap_days": longest_gap_days,
        "n_canonical_events": len(events),
        "observed_years": observed_years,
        **recency,
        "per_year_counts": per_year_counts,
        "events": events,
    }


RECENCY_FEATURES = (
    "recent_shortfall_db",
    "recent2_shortfall_db",
    "amplitude_trend_db_per_season",
    "days_since_last_transplant",
    "last_season_length_days",
    "last_growth_rate_db_per_day",
)
MIN_EARLIER_FOR_REFERENCE = 2
TREND_WINDOW = 4


def recency_features(events: list, timeseries_df: pd.DataFrame) -> dict:
    """How the most recent FINISHED seasons went, relative to the plot's own
    earlier ones (added 2026-10-04, experimental).

    The other features average a plot's whole history, but bad seasons
    cluster: after a bad season the next is bad ~20% of the time vs ~3%
    after a normal one. Only complete seasons are used, so the meaning is the
    same at a training cutoff (where truncate_for_cutoff keeps finished
    seasons only) and when scoring today (where the newest season may still
    be in progress). NaN where there is too little history; XGBoost handles
    missing values natively.

    recent_shortfall_db     median peak of earlier seasons minus last season's peak
    recent2_shortfall_db    same, for the mean of the last two seasons
    amplitude_trend_db_per_season  slope of peak over the last TREND_WINDOW seasons
    days_since_last_transplant     from the last finished season's planting to the
                                   end of the observed record (long = skipped season)
    last_season_length_days / last_growth_rate_db_per_day   of the last finished season
    """
    nan = float("nan")
    done = sorted((e for e in events if e["status"] == "complete"), key=lambda e: e["transplant_date"])
    out = {k: nan for k in RECENCY_FEATURES}
    if not done:
        return out
    last = done[-1]
    amps = [e["peak_amplitude_db"] for e in done]
    if len(done) - 1 >= MIN_EARLIER_FOR_REFERENCE:
        out["recent_shortfall_db"] = float(np.median(amps[:-1]) - amps[-1])
    if len(done) - 2 >= MIN_EARLIER_FOR_REFERENCE:
        out["recent2_shortfall_db"] = float(np.median(amps[:-2]) - np.mean(amps[-2:]))
    tail = amps[-TREND_WINDOW:]
    if len(tail) >= 3:
        out["amplitude_trend_db_per_season"] = float(np.polyfit(np.arange(len(tail)), tail, 1)[0])
    if len(timeseries_df):
        out["days_since_last_transplant"] = float((timeseries_df["date"].max() - last["transplant_date"]).days)
    out["last_season_length_days"] = float(last["length_days"]) if last["length_days"] is not None else nan
    out["last_growth_rate_db_per_day"] = (float(last["growth_rate_db_per_day"])
                                          if last["growth_rate_db_per_day"] is not None else nan)
    return out


def compute_calendar_synchrony(plot_events_by_name: dict, pool_plot_names: list, all_plot_names: list = None) -> dict:
    """Feature #6. Builds shared regional planting windows (a stand-in for
    the MADA official calendar, which we don't have — see
    docs/sentinel1-feature-set.md #7) from `pool_plot_names`' canonical
    transplant dates only (the healthy, role=="paddy" plots — a forest
    control or an atypical plot shouldn't get to define what "on calendar"
    means). Every plot in `all_plot_names` (defaults to the pool) is then
    scored against the *nearest* window median, so forest/atypical plots
    still get a number — how far their planting sits from the regional
    rhythm even though they didn't help define it. Returns 0.0 (not NaN)
    for a plot with zero events."""
    all_plot_names = all_plot_names or pool_plot_names

    pooled = []
    for name in pool_plot_names:
        for e in plot_events_by_name.get(name, []):
            pooled.append(e["transplant_date"])
    pooled.sort()

    windows = []
    for d in pooled:
        placed = False
        for w in windows:
            if abs((w[0] - d).days) <= REGIONAL_WINDOW_TOLERANCE_DAYS:
                w.append(d)
                placed = True
                break
        if not placed:
            windows.append([d])
    window_medians = [np.median([d.toordinal() for d in w]) for w in windows]

    deviations_by_plot = {}
    for name in all_plot_names:
        devs = []
        for e in plot_events_by_name.get(name, []):
            if window_medians:
                devs.append(min(abs(e["transplant_date"].toordinal() - m) for m in window_medians))
        deviations_by_plot[name] = _safe_mean(devs)
    return deviations_by_plot


# Peer comparison (2026-10-09, experimental). A dry season or a late water
# release hits every field in a block at once, so a field's absolute peak
# mixes "this farm" with "this season here". Comparing each past season with
# neighbouring fields that planted in the same wave keeps only the farm part
# (credit analogy: performance relative to the borrower's peer group).
# Constants chosen a priori, not tuned: 3 km ~ a few irrigation blocks on the
# ~1 km sampling grid; 45 days ~ one planting wave; >=3 peers for a median;
# 2 dB below peers counts as clearly behind.
PEER_RADIUS_KM = 3.0
PEER_WAVE_DAYS = 45
PEER_MIN_NEIGHBOURS = 3
PEER_BEHIND_DB = 2.0
PEER_FEATURES = ("peer_amplitude_gap_db", "peer_growth_gap_db_per_day", "peer_behind_share")


def _neighbours(plots_df: pd.DataFrame, radius_km: float) -> dict:
    lat = np.radians(plots_df["lat"].to_numpy(float))
    lon = np.radians(plots_df["lon"].to_numpy(float))
    dlat, dlon = lat[:, None] - lat[None, :], lon[:, None] - lon[None, :]
    a = np.sin(dlat / 2) ** 2 + np.cos(lat[:, None]) * np.cos(lat[None, :]) * np.sin(dlon / 2) ** 2
    dist = 2 * 6371.0 * np.arcsin(np.sqrt(a))
    names = plots_df["name"].tolist()
    return {names[i]: [names[j] for j in np.where((dist[i] <= radius_km) & (dist[i] > 0))[0]] for i in range(len(names))}


def compute_peer_features(plots_df: pd.DataFrame, events_by_plot: dict) -> dict:
    """{plot: {PEER_FEATURES}} from the events passed in (already truncated
    to the cutoff by the caller, so no future season can enter). NaN where a
    field has no past season with enough same-wave neighbours."""
    nan = {k: np.nan for k in PEER_FEATURES}
    if not {"lat", "lon"} <= set(plots_df.columns):
        return {n: dict(nan) for n in plots_df["name"]}
    nbrs = _neighbours(plots_df, PEER_RADIUS_KM)
    arr = {}
    for n, evs in events_by_plot.items():
        evs = [e for e in evs if e["status"] == "complete"]
        arr[n] = (np.array([e["transplant_date"].toordinal() for e in evs], dtype=float),
                  np.array([e["peak_amplitude_db"] for e in evs], dtype=float),
                  np.array([np.nan if e["growth_rate_db_per_day"] is None else e["growth_rate_db_per_day"]
                            for e in evs], dtype=float))
    out = {}
    for n in plots_df["name"]:
        d0, a0, g0 = arr.get(n, (np.array([]),) * 3)
        amp_gaps, gr_gaps = [], []
        for d, a, g in zip(d0, a0, g0):
            pa, pg = [], []
            for q in nbrs[n]:
                dq, aq, gq = arr.get(q, (np.array([]),) * 3)
                if not len(dq):
                    continue
                k = int(np.argmin(np.abs(dq - d)))
                if abs(dq[k] - d) <= PEER_WAVE_DAYS:
                    pa.append(aq[k]); pg.append(gq[k])
            if len(pa) >= PEER_MIN_NEIGHBOURS:
                amp_gaps.append(a - np.median(pa))
                pg = [x for x in pg if not np.isnan(x)]
                if not np.isnan(g) and len(pg) >= PEER_MIN_NEIGHBOURS:
                    gr_gaps.append(g - np.median(pg))
        out[n] = {
            "peer_amplitude_gap_db": float(np.mean(amp_gaps)) if amp_gaps else np.nan,
            "peer_growth_gap_db_per_day": float(np.mean(gr_gaps)) if gr_gaps else np.nan,
            "peer_behind_share": float(np.mean(np.array(amp_gaps) < -PEER_BEHIND_DB)) if amp_gaps else np.nan,
        }
    return out


_CSV_FEATURE_KEYS = (
    "cycles_per_year",
    "season_length_mean_days",
    "season_length_std_days",
    "peak_amplitude_mean_db",
    "peak_amplitude_std_db",
    "growth_rate_mean_db_per_day",
    "consistency_score",
    "flood_anomaly_count",
    "obs_per_year",
    "frac_low_confidence_seasons",
    "longest_gap_days",
    "n_canonical_events",
    "observed_years",
    *RECENCY_FEATURES,
)


def build_feature_table(plots_df: pd.DataFrame, seasons_by_plot: dict, ts_by_plot: dict, calendar_pool_names: list = None):
    """Runs compute_plot_features + compute_calendar_synchrony over every
    plot in plots_df and returns (csv_df, per_plot_json_dict) ready to
    write out. Shared by the 7-plot Task 4 pipeline and the ~300-plot
    Task 5 one so the row schema can't drift between them.

    calendar_pool_names: plots whose events define the regional calendar
    window (see compute_calendar_synchrony); defaults to all of plots_df.
    """
    features_by_plot = {}
    events_by_plot = {}
    for _, row in plots_df.iterrows():
        name = row["name"]
        feats = compute_plot_features(name, ts_by_plot[name], seasons_by_plot[name])
        features_by_plot[name] = feats
        events_by_plot[name] = feats["events"]

    all_names = plots_df["name"].tolist()
    pool_names = calendar_pool_names if calendar_pool_names is not None else all_names
    synchrony = compute_calendar_synchrony(events_by_plot, pool_names, all_names)
    peers = compute_peer_features(plots_df, events_by_plot)

    csv_rows = []
    per_plot_json = {}
    for _, row in plots_df.iterrows():
        name = row["name"]
        feats = features_by_plot[name]
        rec = {"plot": name, "role": row["role"]}
        rec.update({k: feats[k] for k in _CSV_FEATURE_KEYS})
        rec["calendar_synchrony_days"] = synchrony[name]
        rec.update(peers[name])
        csv_rows.append(rec)
        per_plot_json[name] = {
            **rec,
            "per_year_counts": feats["per_year_counts"],
            "events": [
                {**e, "transplant_date": e["transplant_date"].strftime("%Y-%m-%d")}
                for e in feats["events"]
            ],
        }
    return pd.DataFrame(csv_rows), per_plot_json
