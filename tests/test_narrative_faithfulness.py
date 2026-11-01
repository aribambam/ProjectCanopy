"""Faithfulness test for the Task 9c narrative renderer.

This is the whole point of Layer 3's report generator: since the template
is deterministic (no LLM), faithfulness should hold by construction — this
test is the check that the construction is actually correct, not a hope.
Asserts, for every rendered narrative: (a) every number in the text
matches its source value exactly, (b) every driver's directional phrase
matches the sign of its SHAP value, (c) a manual_review plot's text never
leaks a distress percentage.
"""

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from canopy.reports.narrative import (
    LOWER_RISK_PHRASE,
    NEUTRAL_PHRASE,
    RISK_FACTOR_PHRASE,
    render_narrative,
    risk_level,
)

AUTO_CASES = [
    {
        "plot": "mada_test_pos", "route": "auto", "p_distress": 0.421,
        "route_reasons": "sufficient observation history",
        "drivers": [
            {"feature": "cycles_per_year", "shap_value": 0.312},
            {"feature": "peak_amplitude_mean_db", "shap_value": -0.204},
            {"feature": "consistency_score", "shap_value": 0.0},
        ],
    },
    {
        "plot": "mada_test_low", "route": "auto", "p_distress": 0.05,
        "route_reasons": "sufficient observation history",
        "drivers": [
            {"feature": "growth_rate_mean_db_per_day", "shap_value": -0.9},
            {"feature": "season_length_std_days", "shap_value": -0.5},
            {"feature": "flood_anomaly_count", "shap_value": -0.1},
        ],
    },
    {
        "plot": "mada_test_elevated", "route": "auto", "p_distress": 0.876,
        "route_reasons": "sufficient observation history",
        "drivers": [
            {"feature": "cycles_per_year", "shap_value": 1.2},
            {"feature": "unknown_feature_xyz", "shap_value": 0.7},
            {"feature": "observed_years", "shap_value": -0.3},
        ],
    },
]

MANUAL_REVIEW_CASE = {
    "plot": "mada_test_manual", "route": "manual_review", "p_distress": 0.999,
    "route_reasons": "only 1 completed season(s) on record (minimum 2 for a scored assessment)",
    "drivers": [{"feature": "cycles_per_year", "shap_value": 5.0}],
}

# Any decimal number possibly followed by a %, so we can diff against
# source values without caring about surrounding words.
NUMBER_RE = re.compile(r"-?\d+\.?\d*%?")


def _numbers_in(text: str) -> set:
    return set(NUMBER_RE.findall(text))


def test_auto_case_percentage_matches_source():
    for case in AUTO_CASES:
        rendered = render_narrative(case)
        expected_pct = round(case["p_distress"] * 100, 1)
        assert rendered["p_distress_pct"] == expected_pct
        assert f"{expected_pct}%" in rendered["text"], (
            f"{case['plot']}: rendered text does not contain the exact source percentage {expected_pct}%"
        )


def test_auto_case_risk_level_matches_bins():
    for case in AUTO_CASES:
        rendered = render_narrative(case)
        assert rendered["risk_level"] == risk_level(case["p_distress"])
        assert rendered["risk_level"] in rendered["text"]


def test_driver_direction_matches_shap_sign():
    for case in AUTO_CASES:
        rendered = render_narrative(case)
        assert len(rendered["drivers"]) == len(case["drivers"])
        for source_driver, rendered_driver in zip(case["drivers"], rendered["drivers"]):
            assert rendered_driver["feature"] == source_driver["feature"]
            assert rendered_driver["shap_value"] == source_driver["shap_value"]
            shap_value = source_driver["shap_value"]
            phrase = rendered_driver["phrase"]
            if shap_value > 0:
                assert RISK_FACTOR_PHRASE in phrase, f"{case['plot']}/{source_driver['feature']}: expected risk-factor phrasing for positive SHAP"
                assert LOWER_RISK_PHRASE not in phrase
            elif shap_value < 0:
                assert LOWER_RISK_PHRASE in phrase, f"{case['plot']}/{source_driver['feature']}: expected lower-risk phrasing for negative SHAP"
                assert RISK_FACTOR_PHRASE not in phrase
            else:
                assert NEUTRAL_PHRASE in phrase
            # the rendered magnitude in the text must match abs(shap_value) to 3 decimals
            assert f"{abs(shap_value):.3f}" in rendered["text"]


def test_driver_magnitude_numbers_match_source():
    for case in AUTO_CASES:
        rendered = render_narrative(case)
        text_numbers = _numbers_in(rendered["text"])
        for d in case["drivers"]:
            magnitude_str = f"{abs(d['shap_value']):.3f}"
            assert magnitude_str in text_numbers, (
                f"{case['plot']}: driver magnitude {magnitude_str} for {d['feature']} not found verbatim in rendered text"
            )


def test_manual_review_never_displays_a_score():
    rendered = render_narrative(MANUAL_REVIEW_CASE)
    assert rendered["route"] == "manual_review"
    assert rendered["p_distress_pct"] is None
    assert rendered["risk_level"] is None
    # The source p_distress (0.999 -> 99.9%) must never leak into the text,
    # even though it was present in the input row.
    leaked_pct = f"{round(MANUAL_REVIEW_CASE['p_distress'] * 100, 1)}%"
    assert leaked_pct not in rendered["text"]
    assert "MANUAL REVIEW" in rendered["text"]
    assert "Recommendation: route to manual review" in rendered["text"]


def test_manual_review_reason_rendered_verbatim():
    rendered = render_narrative(MANUAL_REVIEW_CASE)
    assert MANUAL_REVIEW_CASE["route_reasons"] in rendered["text"]


def test_recommendation_line_present_for_every_case():
    for case in AUTO_CASES + [MANUAL_REVIEW_CASE]:
        rendered = render_narrative(case)
        assert "Recommendation:" in rendered["text"]


def test_no_placeholder_text_shown():
    # The Bahasa Malaysia placeholder was removed 2026-10-27 (BM output is future work).
    for case in AUTO_CASES + [MANUAL_REVIEW_CASE]:
        rendered = render_narrative(case)
        assert "TODO" not in rendered["text"]


def test_unrecognized_feature_falls_back_to_raw_name():
    # mada_test_elevated includes "unknown_feature_xyz", not in
    # FEATURE_DESCRIPTIONS — must not crash, and must still render the sign
    # correctly using the raw feature name.
    rendered = render_narrative(AUTO_CASES[2])
    driver = next(d for d in rendered["drivers"] if d["feature"] == "unknown_feature_xyz")
    assert RISK_FACTOR_PHRASE in driver["phrase"]
    assert "unknown_feature_xyz" in driver["phrase"]


if __name__ == "__main__":
    import pytest

    raise SystemExit(pytest.main([__file__, "-v"]))
