"""Task 9c: deterministic per-plot narrative renderer.

DETERMINISTIC TEMPLATE CORE — this is a regulated-industry design choice.
Every number in the rendered narrative is copied directly from the scored
row (scores.csv / confidence routing output); every directional phrase
("contributing risk factor" vs. "supports a lower risk assessment") is
derived directly from the sign of that specific driver's contribution
(SHAP value under the old tree model; since 2026-10-11, the CNN's change in
log-odds when that part is replaced by a typical field's -- same sign rule).
There is no LLM anywhere in this path, and none is needed for it to work —
an LLM hallucinating a credit-decision justification is a regulatory
nightmare, so this design makes that structurally impossible rather than
policy-impossible.

An OPTIONAL LLM "polish" pass exists strictly behind an ANTHROPIC_API_KEY
environment check (see `polish_with_llm` below) — it may only reword the
deterministic text for tone; it is never given license to alter a number,
a direction, or the route. Absent the key, the deterministic `render_narrative`
output ships as-is: it is the deliverable, not a fallback.
"""

import math
import os

import pandas as pd

RISK_BINS = [(0.15, "Low"), (0.35, "Moderate"), (1.01, "Elevated")]  # demo thresholds, not tuned
# Since 2026-10-09 production bands are RANK-based (share of scored fields at or
# above this one's risk): the model's raw score is not a calibrated probability
# (bad seasons are up-weighted in training), so absolute cut-offs put 65% of
# fields in "Elevated" and none in "Low" (audit). Same 10% / 20% split as the
# mid-season view; a display choice, not tuned.
RANK_BANDS = [(0.10, "Elevated"), (0.30, "Moderate"), (1.01, "Low")]

FEATURE_DESCRIPTIONS = {
    "cycles_per_year": "cropping frequency (cycles per year)",
    "season_length_mean_days": "typical season length",
    "season_length_std_days": "season-length consistency",
    "peak_amplitude_mean_db": "typical canopy vigor at peak growth",
    "peak_amplitude_std_db": "peak-vigor consistency across seasons",
    "growth_rate_mean_db_per_day": "canopy growth rate after transplanting",
    "consistency_score": "overall cropping-cycle regularity",
    "flood_anomaly_count": "count of unscheduled flood/damage signals",
    "n_canonical_events": "number of observed cropping cycles on record",
    "observed_years": "length of the satellite observation history",
    "calendar_synchrony_days": "alignment with the regional planting calendar",
    "prior_missed": "number of earlier seasons left unplanted",
}


def describe_feature(feature: str) -> str:
    """Plain-language name. Radar-curve stretches (CNN explanations, since
    2026-10-11) are named radar_<first day>_<last day>."""
    if feature.startswith("radar_"):
        _, d0, d1 = feature.split("_")
        fmt = lambda d: pd.Timestamp(d).strftime("%b %Y")
        return f"the radar record for {fmt(d0)} to {fmt(d1)}"
    return FEATURE_DESCRIPTIONS.get(feature, feature)

RISK_FACTOR_PHRASE = "is a contributing risk factor"
LOWER_RISK_PHRASE = "supports a lower risk assessment"
NEUTRAL_PHRASE = "is roughly neutral"



def risk_level(p_distress: float, risk_share: float = None) -> str:
    """risk_share: this field's rank share among scored fields (0 = riskiest).
    When given (production), bands are rank-based; else the legacy absolute bins."""
    if risk_share is not None:
        for cut, label in RANK_BANDS:
            if risk_share <= cut:
                return label
    for threshold, label in RISK_BINS:
        if p_distress < threshold:
            return label
    return RISK_BINS[-1][1]


def driver_phrase(feature: str, shap_value: float) -> str:
    desc = describe_feature(feature)
    if shap_value > 0:
        return f"{desc} {RISK_FACTOR_PHRASE}"
    if shap_value < 0:
        return f"{desc} {LOWER_RISK_PHRASE}"
    return f"{desc} {NEUTRAL_PHRASE}"


def recommendation_line(route: str, level: str) -> str:
    if route == "manual_review":
        return "Recommendation: route to manual review before any lending decision."
    if level == "Low":
        return "Recommendation: eligible for standard terms."
    if level == "Moderate":
        return "Recommendation: eligible for standard terms with enhanced monitoring."
    return "Recommendation: enhanced due diligence recommended before extending terms."


def render_narrative(scored_row: dict) -> dict:
    """scored_row: {plot, route, route_reasons, p_distress (optional if
    route=="manual_review"), drivers: [{feature, shap_value}, ...]}.

    Returns {plot, route, risk_level, p_distress_pct, drivers (rendered),
    text}. p_distress_pct and risk_level are None when route is
    "manual_review" — the score is never rendered into the text in that
    case, by construction, not by a display-layer filter.
    """
    plot = scored_row["plot"]
    route = scored_row["route"]

    if route == "manual_review":
        text_lines = [
            f"Block {plot}: MANUAL REVIEW REQUIRED — no automated score is displayed.",
            f"Reason: {scored_row['route_reasons']}.",
            recommendation_line(route, None),
        ]
        return {
            "plot": plot, "route": route, "risk_level": None, "p_distress_pct": None,
            "drivers": [], "text": "\n".join(text_lines),
        }

    p_pct = round(scored_row["p_distress"] * 100, 1)
    level = risk_level(scored_row["p_distress"], scored_row.get("risk_share"))
    drivers_rendered, driver_lines = [], []
    for d in scored_row["drivers"]:
        phrase = driver_phrase(d["feature"], d["shap_value"])
        driver_lines.append(f"- {phrase} (impact magnitude {abs(d['shap_value']):.3f}).")
        drivers_rendered.append({"feature": d["feature"], "shap_value": d["shap_value"], "phrase": phrase})

    text_lines = [
        (f"Block {plot}: {level} risk, among the riskiest {math.ceil(scored_row['risk_share'] * 100)}% of scored blocks "
         f"(uncalibrated model score {p_pct}%; compare blocks by rank, not by this number).")
        if scored_row.get("risk_share") is not None else
        f"Block {plot}: {level} risk (uncalibrated model score {p_pct}%; compare blocks by rank, not by this number).",
        "Key drivers:",
        *driver_lines,
        recommendation_line(route, level),
        f"Confidence: {scored_row['route_reasons']}.",
    ]
    return {
        "plot": plot, "route": route, "risk_level": level, "p_distress_pct": p_pct,
        "drivers": drivers_rendered, "text": "\n".join(text_lines),
    }


def polish_with_llm(narrative: dict) -> dict:
    """Optional wording-only polish pass, strictly behind an
    ANTHROPIC_API_KEY check. Absent the key, returns `narrative` unchanged
    — the deterministic text IS the deliverable, not a degraded fallback.

    NOT exercised in this session (no key configured in this environment);
    the faithfulness test in tests/test_narrative_faithfulness.py validates
    only the deterministic path, which is what ships by default.
    """
    if not os.environ.get("ANTHROPIC_API_KEY"):
        return narrative
    raise NotImplementedError(
        "LLM polish pass is not implemented in this demo — ANTHROPIC_API_KEY "
        "was detected but no wording-only polish call exists yet. Fall back "
        "to the deterministic narrative rather than silently skipping polish."
    )
