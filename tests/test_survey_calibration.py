"""Unit tests for Task 10a: survey ingestion, marginal fitting, rho band.

Three things these tests exist to protect, in order of how much damage their
failure would do:

  (a) The loader must REJECT bad data rather than coerce it. A survey value
      silently turned into NaN becomes a silently wrong band, which becomes a
      wrong sentence in the thesis that nothing downstream can catch.
  (b) The calibration mapping must match docs/mobile-survey-instrument.md
      exactly. The midpoints and anchors there are declared, not derived, so
      the only way they can be wrong in code is transcription — which is
      exactly what a test can catch.
  (c) The band must be reproducible and must widen honestly on thin data.

Everything here runs on tests/fixtures/survey_fixture.csv, whose values are
INVENTED. No number asserted below is a finding about Malaysian farmers.
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from canopy.mobile.generator import MOBILE_FEATURE_COLUMNS
from canopy.mobile.survey import (
    CAVEAT,
    COLUMNS,
    EWALLET_TXN_MIDPOINTS,
    MIN_APPLICANTS_FOR_NARROW_BAND,
    NIGHT_ANCHORS,
    REGULARITY_FROM_LIKERT,
    SurveyValidationError,
    TENURE_MIDPOINTS,
    TOPUP_MIDPOINTS,
    estimate_rho_band,
    fit_marginals,
    load_responses,
    map_features,
)

FIXTURE = Path(__file__).parent / "fixtures" / "survey_fixture.csv"


@pytest.fixture(scope="module")
def df():
    return load_responses(FIXTURE)


def _write(tmp_path, df, name="edited.csv"):
    path = tmp_path / name
    df.to_csv(path, index=False)
    return path


# --- (a) the loader refuses to coerce -------------------------------------

def test_fixture_loads_with_comment_line_stripped(df):
    assert len(df) == 60
    assert list(df.columns) == COLUMNS
    assert df["respondent_id"].iloc[0] == "r001"
    assert not df["respondent_id"].str.startswith("#").any()


def test_blanks_are_legal_everywhere_but_id(df):
    # r001 skipped all of sections B and C (no smartphone); it must survive
    # loading with empty strings rather than being dropped or NaN-filled.
    row = df[df["respondent_id"] == "r001"].iloc[0]
    assert row["smartphone"] == "n"
    assert row["ewallet_user"] == "" and row["night_likert"] == "" and row["banking_apps"] == ""
    assert (df["respondent_id"] != "").all()


def test_unknown_value_is_rejected_loudly(tmp_path, df):
    bad = df.copy()
    bad.loc[3, "age_band"] = "25-29"
    with pytest.raises(SurveyValidationError) as exc:
        load_responses(_write(tmp_path, bad))
    message = str(exc.value)
    assert "age_band" in message and "25-29" in message
    assert bad.loc[3, "respondent_id"] in message


def test_unknown_list_token_is_rejected(tmp_path, df):
    bad = df.copy()
    bad.loc[21, "banking_apps"] = "mae;publicbank"
    with pytest.raises(SurveyValidationError, match="publicbank"):
        load_responses(_write(tmp_path, bad))


def test_all_problems_reported_not_just_the_first(tmp_path, df):
    bad = df.copy()
    bad.loc[3, "age_band"] = "25-29"
    bad.loc[7, "loan_outcome"] = "maybe"
    bad.loc[9, "night_likert"] = "always"
    with pytest.raises(SurveyValidationError) as exc:
        load_responses(_write(tmp_path, bad))
    assert "3 invalid value(s)" in str(exc.value)


def test_missing_and_extra_columns_rejected(tmp_path, df):
    with pytest.raises(SurveyValidationError, match="column mismatch"):
        load_responses(_write(tmp_path, df.drop(columns=["night_likert"])))
    with pytest.raises(SurveyValidationError, match="column mismatch"):
        load_responses(_write(tmp_path, df.assign(gps_lat="6.1")))


def test_duplicate_respondent_id_rejected(tmp_path, df):
    bad = df.copy()
    bad.loc[5, "respondent_id"] = bad.loc[4, "respondent_id"]
    with pytest.raises(SurveyValidationError, match="duplicate respondent_id"):
        load_responses(_write(tmp_path, bad))


# --- (b) the calibration mapping matches the instrument document ----------

def test_mapping_uses_the_declared_midpoints_and_anchors(df):
    mapped = map_features(df)
    assert list(mapped.columns) == MOBILE_FEATURE_COLUMNS
    assert EWALLET_TXN_MIDPOINTS == {"1-5": 3.0, "6-10": 8.0, "11-20": 15.5, "21-40": 30.5, ">40": 55.0}
    assert TOPUP_MIDPOINTS == {"0": 0.0, "1": 1.0, "2-3": 2.5, "4-6": 5.0, "7+": 8.5}
    assert TENURE_MIDPOINTS == {"<6m": 3.0, "6-12m": 9.0, "1-2y": 18.0, "2-5y": 42.0, ">5y": 72.0}
    assert REGULARITY_FROM_LIKERT == {1: 1.0, 2: 0.75, 3: 0.5, 4: 0.25, 5: 0.0}
    assert NIGHT_ANCHORS == {"never": 0.02, "rarely": 0.08, "sometimes": 0.20, "often": 0.40}

    row = df.index[df["respondent_id"] == "r026"][0]  # >40 txn, 7+ topup, >5y, likert 1, never
    assert mapped.at[row, "ewallet_txn_per_month"] == 55.0
    assert mapped.at[row, "topup_frequency_per_month"] == 8.5
    assert mapped.at[row, "mobile_money_tenure_months"] == 72.0
    assert mapped.at[row, "txn_regularity_score"] == 1.0
    assert mapped.at[row, "night_usage_fraction"] == 0.02


def test_non_ewallet_user_maps_to_zero_transactions_but_skips_stay_nan(df):
    mapped = map_features(df)
    non_user = df.index[df["respondent_id"] == "r009"][0]   # smartphone, no e-wallet
    no_phone = df.index[df["respondent_id"] == "r001"][0]   # skipped section B entirely
    assert mapped.at[non_user, "ewallet_txn_per_month"] == 0.0
    assert np.isnan(mapped.at[non_user, "topup_frequency_per_month"])
    assert np.isnan(mapped.at[no_phone, "ewallet_txn_per_month"])


def test_marginals_cover_every_generator_feature_with_provenance(df):
    fitted = fit_marginals(df)
    assert set(fitted) == set(MOBILE_FEATURE_COLUMNS)
    for name, params in fitted.items():
        assert params["source"] == "survey", name
        assert params["n_obs"] > 0, name

    txn = fitted["ewallet_txn_per_month"]
    assert txn["dist"] == "lognorm" and txn["s"] > 0 and txn["scale"] > 0
    assert txn["n_obs"] == int((df["ewallet_user"] == "y").sum())

    topup = fitted["topup_frequency_per_month"]
    assert topup["dist"] == "nbinom" and 0 < topup["p"] < 1 and topup["r"] > 0

    tenure = fitted["mobile_money_tenure_months"]
    knots = tenure["quantile_knots"]
    assert tenure["dist"] == "empirical" and knots == sorted(knots)
    assert min(knots) >= 3.0 and max(knots) <= 72.0

    for name in ("txn_regularity_score", "night_usage_fraction"):
        beta = fitted[name]
        assert beta["dist"] == "beta" and beta["a"] > 0 and beta["b"] > 0, name
        assert not beta["degenerate"], name


def test_non_user_share_is_reported_separately_not_folded_in(df):
    txn = fit_marginals(df)["ewallet_txn_per_month"]
    answered = df["ewallet_user"].isin({"y", "n"}).sum()
    expected = (df["ewallet_user"] == "n").sum() / answered
    assert txn["non_user_share"] == pytest.approx(expected)
    assert txn["non_user_share_n"] == answered
    # the zero-inflation must NOT have been folded into the fitted lognormal
    assert txn["n_obs"] == int((df["ewallet_user"] == "y").sum())
    assert txn["n_obs"] < answered


def test_night_anchors_are_flagged_as_assumptions(df):
    night = fit_marginals(df)["night_usage_fraction"]
    assert night["anchors_are_assumptions"] is True
    assert night["anchors"] == NIGHT_ANCHORS


# --- (c) the band is honest and reproducible ------------------------------

def test_band_is_ordered_and_carries_the_verbatim_caveat(df):
    band = estimate_rho_band(df)
    assert 0.0 <= band.lo <= band.mid <= band.hi <= 1.0
    assert band.caveat == CAVEAT
    assert "rejection is not default" in band.caveat


def test_band_uses_decided_applicants_only(df):
    band = estimate_rho_band(df)
    decided = ((df["applied_loan"] == "y") & df["loan_outcome"].isin({"approved", "rejected"})).sum()
    applied = (df["applied_loan"] == "y").sum()
    assert band.n_applied == decided == 29
    assert applied == 34  # "waiting" is not an outcome and must not count
    assert not band.wide_band


def test_thin_sample_forces_the_lower_edge_to_zero(df):
    decided = df[(df["applied_loan"] == "y") & df["loan_outcome"].isin({"approved", "rejected"})]
    thin = pd.concat([decided.head(20), df[df["applied_loan"] == "n"]])
    band = estimate_rho_band(thin)
    assert band.n_applied == 20 < MIN_APPLICANTS_FOR_NARROW_BAND
    assert band.wide_band is True
    assert band.lo == 0.0


def test_band_is_reproducible_across_runs(df):
    # IR s3.6: same inputs and same seed must return the same numbers.
    assert estimate_rho_band(df) == estimate_rho_band(df)
    assert estimate_rho_band(df, seed=7) != estimate_rho_band(df, seed=8)


def test_empty_applicant_pool_degrades_to_a_maximally_wide_band(df):
    band = estimate_rho_band(df[df["applied_loan"] == "n"])
    assert band.n_applied == 0 and band.wide_band is True and band.lo == 0.0
    assert np.isnan(band.mid)
