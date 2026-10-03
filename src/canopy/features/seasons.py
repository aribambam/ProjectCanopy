"""Season detection from a single (plot, track) Sentinel-1 VH series.

Physics: flooded paddy is radar-dark (VH dip = transplanting); growing canopy
raises VH to a peak at max biomass; harvest drops VH back down. One
dip-rise-peak-drop is one cropping cycle. See docs/sentinel1-feature-set.md.

Detection runs per track (one orbit_pass + relative_orbit series) — never
across tracks, since mixing viewing geometries reintroduces the level shifts
this whole pipeline exists to avoid. Cross-track agreement is only used
afterwards, to upgrade confidence.
"""

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from canopy.features.canonical import DEFAULT_TOLERANCE_DAYS

DIP_VH_THRESHOLD_DB = -21.0
DIP_MIN_DROP_DB = 4.0
MIN_SEASON_DAYS = 70
# Season-length sanity cap (flood to harvest). Raised from 200 to 250 days on
# 2026-10-03: at 12-day revisits a 192-day season passed and a 204-day one was
# rejected, and 121 of 281 "missed season" labels came from seasons measured
# at 201-250 days that Sentinel-2 shows were planted and green (median NDVI
# 0.82 vs 0.61 for normal seasons). ORIGINAL_MAX_SEASON_DAYS reproduces the
# earlier pipeline. Evidence: FYP folder before/after note, section 4.
MAX_SEASON_DAYS = 250
ORIGINAL_MAX_SEASON_DAYS = 200
MIN_OBS_FOR_CONFIDENCE = 5
# Was a separate hardcoded 20-day window; aligned to the canonical-event
# clustering tolerance (Task 5 pre-task, 2026-07-03) so a pair of tracks
# that canonical.py already treats as "the same planting" can't end up
# tagged confidence="medium" here just because this window was tighter.
CROSS_TRACK_TRANSPLANT_TOLERANCE_DAYS = DEFAULT_TOLERANCE_DAYS


@dataclass
class Season:
    track: str
    transplant_date: pd.Timestamp
    peak_date: pd.Timestamp
    harvest_date: pd.Timestamp | None
    peak_amplitude_db: float
    length_days: int | None
    n_obs: int
    confidence: str = "low"
    status: str = "complete"


@dataclass
class Rejection:
    track: str
    reason: str
    transplant_date: pd.Timestamp = None


def smooth(vh: pd.Series) -> np.ndarray:
    """Rolling median, window 3, centered. Edges use whatever window is available."""
    return vh.rolling(window=3, center=True, min_periods=1).median().to_numpy()


def local_extrema(smoothed: np.ndarray, raw: np.ndarray) -> tuple[list[int], list[int]]:
    """Extrema of the smoothed series; edge points count if extreme vs. their
    one neighbor.

    The window-3 median smoothing routinely produces runs of equal
    consecutive values around a real dip/peak (a plateau), which a naive
    strict `<`/`>` comparison never flags — the tie defeats itself on both
    sides. Plateaus are grouped and compared as a unit instead; the returned
    index is the raw observation within the plateau closest to the true
    extreme, per "report dates from nearest raw observation".
    """
    n = len(smoothed)
    plateaus = []
    i = 0
    while i < n:
        j = i
        while j + 1 < n and smoothed[j + 1] == smoothed[i]:
            j += 1
        plateaus.append((i, j))
        i = j + 1

    minima, maxima = [], []
    for k, (s, e) in enumerate(plateaus):
        v = smoothed[s]
        left_v = smoothed[plateaus[k - 1][0]] if k > 0 else None
        right_v = smoothed[plateaus[k + 1][0]] if k < len(plateaus) - 1 else None
        is_min = (left_v is None or v < left_v) and (right_v is None or v < right_v)
        is_max = (left_v is None or v > left_v) and (right_v is None or v > right_v)
        if is_min:
            minima.append(s + int(np.argmin(raw[s : e + 1])))
        if is_max:
            maxima.append(s + int(np.argmax(raw[s : e + 1])))
    return minima, maxima


def transplant_dip_indices(values: np.ndarray, minima: list[int], maxima: list[int]) -> list[int]:
    """Local minima that are radar-dark AND a sharp drop from the preceding peak.

    If a minimum sits before any observed peak (series starts mid-flood), the
    drop condition is treated as satisfied by the absolute threshold alone —
    there is no prior data to compare against.
    """
    dips = []
    for i in minima:
        preceding_maxima = [m for m in maxima if m < i]
        if preceding_maxima:
            drop = values[preceding_maxima[-1]] - values[i]
        else:
            drop = (max(values[:i]) - values[i]) if i > 0 else float("inf")
        if values[i] < DIP_VH_THRESHOLD_DB and drop >= DIP_MIN_DROP_DB:
            dips.append(i)
    return dips


def detect_track_seasons(track_df: pd.DataFrame, track_name: str,
                         max_season_days: int = MAX_SEASON_DAYS) -> tuple[list[Season], list[Rejection]]:
    """track_df: one (plot, orbit_pass, relative_orbit) series, sorted by date.

    max_season_days: upper sanity bound on flood-to-harvest length. Default
    keeps the original 200 days; see canopy.evaluation.robustness.LabelRule
    for the evidence on raising it."""
    dates = track_df["date"].to_numpy()
    raw = track_df["VH"].to_numpy()
    smoothed = smooth(track_df["VH"])
    minima, maxima = local_extrema(smoothed, raw)
    dips = transplant_dip_indices(smoothed, minima, maxima)

    seasons, rejections = [], []
    for k, dip in enumerate(dips):
        has_next_dip = k + 1 < len(dips)
        window_end = dips[k + 1] if has_next_dip else len(smoothed)
        if window_end <= dip + 1:
            continue
        peak_offset = int(np.argmax(smoothed[dip:window_end]))
        peak = dip + peak_offset
        if peak == dip:
            rejections.append(Rejection(track_name, "no rise after dip", pd.Timestamp(dates[dip])))
            continue
        midpoint = (smoothed[dip] + smoothed[peak]) / 2.0
        # Harvest search includes the next dip's own index when one exists:
        # a field can go straight from harvest into the next flood with no
        # intermediate sample between them, and that next dip is obviously
        # below the midpoint. Excluding it wrongly rejected fast-turnaround
        # seasons as "no harvest observed" even though the drop is right there.
        harvest_search_end = window_end + 1 if has_next_dip else window_end
        harvest = next(
            (j for j in range(peak + 1, harvest_search_end) if smoothed[j] <= midpoint),
            None,
        )
        transplant_date = pd.Timestamp(dates[dip])

        if harvest is None:
            if has_next_dip:
                # Genuine mid-archive miss: the cycle should have completed
                # before the next flood but no drop showed up. That's a
                # real detection gap, not censoring — reject it.
                rejections.append(
                    Rejection(track_name, "no harvest observed before next dip", transplant_date)
                )
                continue
            # Trailing edge of the series: the season may simply not be
            # finished yet as of the query date. Report it rather than
            # silently discarding a real transplant (Mastermind ruling 1) —
            # counting seasons/year on completed-only seasons right-censors
            # anything still in progress.
            seasons.append(
                Season(
                    track=track_name,
                    transplant_date=transplant_date,
                    peak_date=pd.Timestamp(dates[peak]),
                    harvest_date=None,
                    peak_amplitude_db=float(smoothed[peak] - smoothed[dip]),
                    length_days=None,
                    n_obs=window_end - dip,
                    status="in_progress",
                )
            )
            continue

        harvest_date = pd.Timestamp(dates[harvest])
        length_days = (harvest_date - transplant_date).days
        n_obs = harvest - dip + 1

        if not (MIN_SEASON_DAYS <= length_days <= max_season_days):
            rejections.append(
                Rejection(track_name, f"length_days={length_days} outside [{MIN_SEASON_DAYS},{max_season_days}]", transplant_date)
            )
            continue

        seasons.append(
            Season(
                track=track_name,
                transplant_date=transplant_date,
                peak_date=pd.Timestamp(dates[peak]),
                harvest_date=harvest_date,
                peak_amplitude_db=float(smoothed[peak] - smoothed[dip]),
                length_days=length_days,
                n_obs=n_obs,
            )
        )
    return seasons, rejections


def assign_confidence(seasons: list[Season]) -> None:
    """Mutates seasons in place: high if corroborated by another track within
    +/-20 days of transplant, else low/high by observation count."""
    for s in seasons:
        corroborated = any(
            other.track != s.track
            and abs((other.transplant_date - s.transplant_date).days) <= CROSS_TRACK_TRANSPLANT_TOLERANCE_DAYS
            for other in seasons
        )
        if corroborated:
            s.confidence = "high"
        elif s.n_obs < MIN_OBS_FOR_CONFIDENCE:
            s.confidence = "low"
        else:
            s.confidence = "medium"


def detect_plot_seasons(timeseries_df: pd.DataFrame,
                        max_season_days: int = MAX_SEASON_DAYS) -> tuple[list[Season], list[Rejection]]:
    """timeseries_df: full per-plot frame (date, VV, VH, orbit_pass, relative_orbit)."""
    all_seasons, all_rejections = [], []
    for (orbit_pass, relative_orbit), track_df in timeseries_df.groupby(["orbit_pass", "relative_orbit"]):
        track_name = f"{orbit_pass}_{relative_orbit}"
        track_df = track_df.sort_values("date").reset_index(drop=True)
        seasons, rejections = detect_track_seasons(track_df, track_name, max_season_days)
        all_seasons.extend(seasons)
        all_rejections.extend(rejections)
    assign_confidence(all_seasons)
    all_seasons.sort(key=lambda s: (s.track, s.transplant_date))
    return all_seasons, all_rejections


def seasons_to_dict(plot_name: str, seasons: list[Season], rejections: list[Rejection]) -> dict:
    return {
        "plot": plot_name,
        "seasons": [
            {
                "track": s.track,
                "transplant_date": s.transplant_date.strftime("%Y-%m-%d"),
                "peak_date": s.peak_date.strftime("%Y-%m-%d"),
                "harvest_date": s.harvest_date.strftime("%Y-%m-%d") if s.harvest_date is not None else None,
                "peak_amplitude_db": round(s.peak_amplitude_db, 2),
                "length_days": s.length_days,
                "n_obs": s.n_obs,
                "confidence": s.confidence,
                "status": s.status,
            }
            for s in seasons
        ],
        "rejected_seasons": [
            {
                "track": r.track,
                "reason": r.reason,
                "near_date": r.transplant_date.strftime("%Y-%m-%d") if r.transplant_date is not None else None,
            }
            for r in rejections
        ],
    }
