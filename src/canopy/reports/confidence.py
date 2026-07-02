"""Task 9b: confidence routing layer.

Confirms the Task 7 mastermind ruling in code: the #8 observation-quality
feature family (obs_per_year, frac_low_confidence_seasons, longest_gap_days)
ROUTES, it does not SCORE. It never enters the served model's feature set
(see scoring.py, AGRONOMIC_FEATURES) — instead, a plot with poor
observation coverage is routed to manual review with no displayed score,
rather than letting the model quietly extrapolate on thin evidence.

Thresholds below are DEMO DEFAULTS for this thin Layer 3 demo, not tuned
constants — documented here, in one place, per the plan.
"""

import pandas as pd

# Demo default: worst decile (90th percentile) of longest_gap_days across
# the scored pool -> manual review. Recomputed per scoring run from the
# pool's own distribution, not a fixed day count, since "worst decile" is
# inherently relative to the population being scored.
LONGEST_GAP_WORST_DECILE = 0.90

# Demo default: fewer than 3 observed canonical cropping cycles is treated
# as too little history to trust a score against.
MIN_CANONICAL_EVENTS = 3

ROUTE_AUTO = "auto"
ROUTE_MANUAL_REVIEW = "manual_review"


def assign_routes(features_df: pd.DataFrame) -> pd.DataFrame:
    """features_df must have 'plot', 'longest_gap_days', 'n_canonical_events'.
    Returns a DataFrame with plot, route, and the reason fields the
    confidence note (narrative.py) renders verbatim.

    "Worst decile" is implemented as a RANK-based cut (worst ~10% of plots
    by longest_gap_days, ties broken by fewest n_canonical_events first),
    not a `.quantile()` value threshold. Investigated why before shipping:
    longest_gap_days is nearly bimodal across this pool — 160 plots at 24
    days, 140 at exactly 30 — because almost every plot shares the same
    2023-2024 sparse-DESCENDING-coverage trough (see docs/execution-notes.md,
    Task 6b), not a per-plot data-quality difference. A value threshold via
    `.quantile(0.90)` lands exactly on the "30-day" cluster's value and a
    `>=` comparison then flags that whole 140-plot (47%) cluster — nowhere
    near a decile. Ranking and taking the worst ~10% by position, instead of
    by value, gives an actual ~10% split regardless of how the underlying
    values are distributed.
    """
    n_flag = max(1, round(len(features_df) * (1 - LONGEST_GAP_WORST_DECILE)))
    ranked = features_df.sort_values(["longest_gap_days", "n_canonical_events"], ascending=[False, True])
    gap_flagged_plots = set(ranked.head(n_flag)["plot"])
    gap_threshold = ranked.iloc[n_flag - 1]["longest_gap_days"]

    rows = []
    for _, row in features_df.iterrows():
        reasons = []
        if row["plot"] in gap_flagged_plots:
            reasons.append(
                f"longest observation gap ({int(row['longest_gap_days'])} days) ranks in the "
                f"worst {int((1 - LONGEST_GAP_WORST_DECILE) * 100)}% of scored plots by rank"
            )
        if row["n_canonical_events"] < MIN_CANONICAL_EVENTS:
            reasons.append(
                f"only {int(row['n_canonical_events'])} observed cropping cycles on record "
                f"(minimum {MIN_CANONICAL_EVENTS} required for a scored assessment)"
            )
        route = ROUTE_MANUAL_REVIEW if reasons else ROUTE_AUTO
        rows.append({
            "plot": row["plot"],
            "route": route,
            "route_reasons": "; ".join(reasons) if reasons else "sufficient observation history",
            "longest_gap_days": row["longest_gap_days"],
            "n_canonical_events": row["n_canonical_events"],
            "gap_threshold_used": float(gap_threshold),
        })
    return pd.DataFrame(rows)
