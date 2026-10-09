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

# Routing v2 (2026-10-09, after the model audit). The original rule held back
# the "worst 10% by longest observation gap", but every field has the same
# radar coverage (31 ascending + 22-23 descending readings in the last year);
# the gap differences come from one track's 2023-24 trough, and ties were
# broken by "fewest cropping cycles" -- so it in effect held back the fields
# that plant least, i.e. the riskiest ones, not the thinly observed ones.
# A field is now held back only for a reason that concerns the evidence:
MIN_COMPLETE_SEASONS = 2         # same minimum as a training row (MIN_PRIOR_COMPLETE_SEASONS)
MIN_ASC_READINGS_12M = 20        # ascending passes in the last 12 months (all fields have 31 today)
# ...or because the field shows no planting at all in its last two seasons:
# probably not being farmed as paddy, so a person should look before any
# lending decision (a rule, not a model score).

ROUTE_AUTO = "auto"
ROUTE_MANUAL_REVIEW = "manual_review"


def assign_routes(features_df: pd.DataFrame) -> pd.DataFrame:
    """features_df needs 'plot', 'n_canonical_events' (complete seasons on
    record as of scoring), 'asc_readings_12m' and 'last2_missed' (bool; the
    field's two most recent resolved seasons were both missed). Returns plot,
    route, route_reasons (rendered verbatim by narrative.py)."""
    rows = []
    for _, row in features_df.iterrows():
        reasons = []
        if row.get("last2_missed", False):
            reasons.append("no planting flood seen in either of the last two seasons; the field may no longer "
                           "be farmed as paddy, so inspect it before any lending decision")
        if row["n_canonical_events"] < MIN_COMPLETE_SEASONS:
            reasons.append(f"only {int(row['n_canonical_events'])} completed season(s) on record "
                           f"(minimum {MIN_COMPLETE_SEASONS} for a scored assessment)")
        if row.get("asc_readings_12m", MIN_ASC_READINGS_12M) < MIN_ASC_READINGS_12M:
            reasons.append(f"only {int(row['asc_readings_12m'])} satellite passes in the last 12 months "
                           f"(minimum {MIN_ASC_READINGS_12M})")
        rows.append({
            "plot": row["plot"],
            "route": ROUTE_MANUAL_REVIEW if reasons else ROUTE_AUTO,
            "route_reasons": "; ".join(reasons) if reasons else "sufficient observation history",
            "n_canonical_events": row["n_canonical_events"],
        })
    return pd.DataFrame(rows)
