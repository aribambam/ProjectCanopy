"""Regional season windows — the (plot, window) label unit's "window" half.

MADA double-crops: pooling canonical transplant dates across the whole
plot pool reveals two dense annual waves (main season ~Apr-Jul, off season
~Oct-Jan) separated by low-density gaps (~Aug-Sep, ~Feb-Mar). This module
finds those waves directly from the data via 1D gap-based segmentation —
NOT the cluster-anchored dedup in canonical.py, which would chain-drift at
this density (300 plots' jittered planting dates make consecutive pooled
dates only days apart for months at a time, so anchoring to a cluster's
first member risks merging the entire year into one blob). Gap-based
segmentation instead cuts wherever the pooled timeline actually goes quiet,
which is exactly what a "window" boundary should mean here.
"""

from dataclasses import dataclass, field, replace

import numpy as np
import pandas as pd

GAP_THRESHOLD_DAYS = 30
MIN_WINDOW_EVENTS = 30  # ~10% of a 300-plot pool; below this a cluster is noise, not a wave
LEADING_ARTIFACT_MAX_SPAN_DAYS = 10  # see _drop_leading_boundary_artifact


@dataclass
class Window:
    window_id: str
    start: pd.Timestamp
    end: pd.Timestamp
    plot_events: list = field(default_factory=list)  # [(plot_name, event_dict), ...]


def _gap_segment(sorted_items, gap_threshold_days):
    """sorted_items: [(date, plot_name, event), ...] sorted by date.
    Splits wherever the gap since the previous date exceeds the threshold."""
    segments = []
    cur = [sorted_items[0]]
    for item in sorted_items[1:]:
        if (item[0] - cur[-1][0]).days > gap_threshold_days:
            segments.append(cur)
            cur = [item]
        else:
            cur.append(item)
    segments.append(cur)
    return segments


def detect_regional_windows(
    pooled_events: list,
    archive_start: pd.Timestamp,
    gap_threshold_days: int = GAP_THRESHOLD_DAYS,
    min_window_events: int = MIN_WINDOW_EVENTS,
) -> list:
    """pooled_events: [(plot_name, event_dict), ...] with event_dict having
    a "transplant_date" key, pooled across every plot in the pool.

    Returns labelable regional windows in chronological order, after:
    - dropping segments with < min_window_events (noise between waves)
    - dropping a leading segment that's a data-start boundary artifact
      (see _is_leading_boundary_artifact)
    - dropping the trailing (most recent) window entirely — per plan, its
      outcomes aren't resolved yet, so it can never be a label target.
    """
    items = sorted(
        ((e["transplant_date"], name, e) for name, e in pooled_events), key=lambda t: t[0]
    )
    segments = _gap_segment(items, gap_threshold_days)

    windows = []
    for i, seg in enumerate(segments):
        start, end = seg[0][0], seg[-1][0]
        if len(seg) < min_window_events:
            continue
        if i == 0 and _is_leading_boundary_artifact(start, end, archive_start):
            continue
        windows.append(
            Window(
                window_id=start.strftime("%Y-%m-%d"),
                start=start,
                end=end,
                plot_events=[(name, e) for _, name, e in seg],
            )
        )

    if windows:
        dropped = windows.pop()  # trailing window: outcomes unresolved, per plan
        return windows, dropped
    return windows, None


def _is_leading_boundary_artifact(start: pd.Timestamp, end: pd.Timestamp, archive_start: pd.Timestamp) -> bool:
    """A degenerate same-day (or near-same-day) cluster sitting right at
    the archive's start date isn't a real synchronized planting wave —
    it's the "no preceding maximum, auto-pass" edge case in
    seasons.transplant_dip_indices firing on many plots' very first
    observation simultaneously, because the archive happens to start mid-
    flood for some of them, not because farmers actually all planted on
    the literal first day Sentinel-1 was queried. Symmetric to the plan's
    explicit exclusion of the trailing (unresolved) window."""
    span_days = (end - start).days
    return span_days <= LEADING_ARTIFACT_MAX_SPAN_DAYS and (start - archive_start).days <= LEADING_ARTIFACT_MAX_SPAN_DAYS


# Window ids are their detected start dates, so small changes in the data
# (jitter, a new label rule, cleaner pixels) can move a start by a revisit or
# two and silently change the id -- which once emptied the hard-coded test
# set. Production and the robustness harness both align detected windows to
# these reference slots by nearest start date.
REFERENCE_WINDOW_IDS = ["2021-03-19", "2021-10-06", "2022-04-07", "2022-10-04", "2023-03-21",
                        "2023-10-11", "2024-03-27", "2024-10-17", "2025-04-03", "2025-10-15"]
WINDOW_MATCH_DAYS = 45


class WindowAlignmentError(Exception):
    pass


def reference_mapping(windows, reference=REFERENCE_WINDOW_IDS, tol_days=WINDOW_MATCH_DAYS):
    """{detected id: reference id} and {reference id: shift in days}; fails
    loudly on a window far from every slot or two windows in one slot."""
    ref = pd.to_datetime(reference)
    mapping, shifts = {}, {}
    for w in windows:
        d = np.abs((ref - w.start).days)
        k = int(np.argmin(d))
        if d[k] > tol_days:
            raise WindowAlignmentError(f"window {w.window_id} is {d[k]} days from any reference slot")
        mapping[w.window_id] = reference[k]
        if w.window_id != reference[k]:
            shifts[reference[k]] = int((w.start - ref[k]).days)
    if len(set(mapping.values())) != len(mapping):
        raise WindowAlignmentError(f"two detected windows map to one slot: {mapping}")
    return mapping, shifts


def align_windows(windows):
    """Windows renamed to their reference slot ids (start/end unchanged)."""
    mapping, shifts = reference_mapping(windows)
    return [replace(w, window_id=mapping[w.window_id]) for w in windows], shifts
