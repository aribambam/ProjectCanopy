"""Cross-track canonical event clustering.

Season detection runs per (plot, orbit_pass, relative_orbit) track (see
seasons.py) — the same physical flooding event is often seen independently
by more than one track. This groups same-event detections (transplant dates
within `tolerance_days` of each other) into one canonical planting event, so
downstream counting (seasons/year, cycles_per_year) doesn't double-count a
single field flooding.

Tolerance history: originally 20 days (matching the within-season
cross-track *confidence* window in seasons.py). Mastermind figure review
(2026-07-03) found real same-event pairs up to 30 days apart when track
revisit spacing stretches beyond 20 days, undercounting seasons on plots
with sparser descending coverage. See docs/execution-notes.md Task 4
pre-task for the sensitivity check that adopted 30 days as the default.
"""

DEFAULT_TOLERANCE_DAYS = 30


def cluster_canonical_events(seasons, tolerance_days: int = DEFAULT_TOLERANCE_DAYS):
    """Group Season objects whose transplant_date falls within
    tolerance_days of a cluster's first (earliest) member. Returns a list
    of clusters, each a list of Season objects sorted by transplant_date."""
    remaining = sorted(seasons, key=lambda s: s.transplant_date)
    clusters = []
    for s in remaining:
        placed = False
        for cluster in clusters:
            if abs((cluster[0].transplant_date - s.transplant_date).days) <= tolerance_days:
                cluster.append(s)
                placed = True
                break
        if not placed:
            clusters.append([s])
    return clusters
