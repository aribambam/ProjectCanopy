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
