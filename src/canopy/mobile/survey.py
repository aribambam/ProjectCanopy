"""Task 10a: survey ingestion, marginal fitting, and the rho anchor band.

This module turns the farmer mobile-money survey (docs/mobile-survey-instrument.md)
into two things Task 10 needs: (1) real marginal distributions for the five
synthetic features in generator.py, replacing its literature-guess TODO(user)
defaults, and (2) an empirical anchor BAND for the signal-strength dial rho,
so Task 8's lift curve can be read at a plausible location instead of across
its whole domain.

WHAT THIS MODULE DOES NOT DO. It does not establish that mobile data predicts
crop distress, and nothing built on it may say so. The anchor is the
correlation between mobile behaviour and formal-loan REJECTION inside a survey
sample. Rejection is not default and default is not crop distress. Every
artifact that shows the band or a fused score carries CAVEAT verbatim.

HARD PRIVACY RULE. Respondents are a population-level calibration sample. They
are NOT the 300 satellite plots. Nothing here returns or enables a
per-respondent score, and no output of this module may ever be joined to a
plot. Real responses live in data/survey/ and are never committed; the
committed fixture at tests/fixtures/survey_fixture.csv is invented.

Two interpretation decisions are made here that the instrument document does
not settle. Both are flagged rather than buried, because they move the band:

  1. NON-USER TRANSACTION VALUE. A respondent who answered "no" to B1 (no
     e-wallet) has no B2 answer, but does have a defensible mapped value for
     ewallet_txn_per_month: zero. They are mapped to 0.0 for the CORRELATION,
     since "does not transact" is real behaviour and dropping those rows would
     restrict the anchor to e-wallet users only. They are excluded from the
     fitted MARGINAL, where the instrument explicitly requires the non-user
     share to be reported separately as a zero-inflation statistic rather than
     folded in. Set NON_USER_TXN_VALUE to None to drop them from both instead.
  2. FREE-TEXT NORMALISATION. banking_apps and urgent_sources allow "other:
     ____" on paper. Data entry is assumed to normalise any such write-in to
     the bare token `other`. Unknown tokens are rejected loudly rather than
     silently bucketed.
"""

from pathlib import Path
from typing import NamedTuple, Optional

import numpy as np
import pandas as pd
from scipy.stats import beta as beta_dist

from canopy.mobile.generator import MOBILE_FEATURE_COLUMNS

# Verbatim, non-negotiable. Travels with the band everywhere it is shown.
CAVEAT = (
    "Anchor derived from loan-rejection correlation in a survey sample; "
    "rejection is not default, and default is not crop distress — the band "
    "locates a plausible region, not a measured signal strength."
)

COLUMNS = [
    "respondent_id", "age_band", "farm_size_band", "mada", "smartphone",
    "ewallet_user", "ewallet_txn_band", "topup_band", "tenure_band",
    "regularity_likert", "night_likert", "banking_apps", "onlinebank_freq",
    "applied_loan", "loan_outcome", "no_apply_reason", "urgent_sources",
]

# Legal values per the data-entry table in docs/mobile-survey-instrument.md.
# A blank cell is a skipped question and is legal in EVERY column except
# respondent_id — enforced separately.
YES_NO = {"y", "n"}
LEGAL_VALUES = {
    "age_band": {"<30", "30-44", "45-59", "60+"},
    "farm_size_band": {"<2", "2-5", "6-10", ">10"},
    "mada": YES_NO,
    "smartphone": YES_NO,
    "ewallet_user": YES_NO,
    "ewallet_txn_band": {"1-5", "6-10", "11-20", "21-40", ">40"},
    "topup_band": {"0", "1", "2-3", "4-6", "7+"},
    "tenure_band": {"<6m", "6-12m", "1-2y", "2-5y", ">5y"},
    "regularity_likert": {"1", "2", "3", "4", "5"},
    "night_likert": {"never", "rarely", "sometimes", "often"},
    "onlinebank_freq": {"never", "yearly", "monthly", "weekly"},
    "applied_loan": YES_NO,
    "loan_outcome": {"approved", "rejected", "waiting"},
    "no_apply_reason": {"no_need", "paperwork", "expected_reject", "riba", "other"},
}
# Semicolon-delimited multi-select columns, validated token by token.
LIST_VALUES = {
    "banking_apps": {"mae", "cimb", "agrobank", "bank_islam", "tng_go", "other", "none"},
    "urgent_sources": {"family", "bank", "cooperative", "middleman", "savings", "other"},
}

# Calibration mapping (question -> generator parameter), exactly as tabulated
# in docs/mobile-survey-instrument.md. Bin midpoints are the declared ones; do
# not re-derive them.
EWALLET_TXN_MIDPOINTS = {"1-5": 3.0, "6-10": 8.0, "11-20": 15.5, "21-40": 30.5, ">40": 55.0}
TOPUP_MIDPOINTS = {"0": 0.0, "1": 1.0, "2-3": 2.5, "4-6": 5.0, "7+": 8.5}
TENURE_MIDPOINTS = {"<6m": 3.0, "6-12m": 9.0, "1-2y": 18.0, "2-5y": 42.0, ">5y": 72.0}
# B5 likert 1 (very regular) .. 5 (very irregular) -> regularity in [0, 1],
# 1.0 = most regular, matching the generator's "more is healthier" direction.
REGULARITY_FROM_LIKERT = {1: 1.0, 2: 0.75, 3: 0.5, 4: 0.25, 5: 0.0}
# DECLARED ASSUMPTIONS, not measured fractions. The instrument says so and the
# thesis must repeat it: B6 records a frequency word, and these are the
# fractions we assume those words correspond to.
NIGHT_ANCHORS = {"never": 0.02, "rarely": 0.08, "sometimes": 0.20, "often": 0.40}

NON_USER_TXN_VALUE: Optional[float] = 0.0

# Below this many decided applicants the band's lower edge is forced to zero
# (see estimate_rho_band). The instrument sets 25.
MIN_APPLICANTS_FOR_NARROW_BAND = 25
BOOTSTRAP_RESAMPLES = 1000
BOOTSTRAP_SEED = 20260706  # fixed: same survey in, same band out (IR s3.6 reproducibility)
BAND_CI = 90  # percent


class RhoBand(NamedTuple):
    """The rho anchor band. `wide_band` is not decoration: every downstream
    consumer (figure caption, dashboard, thesis sentence) must surface it when
    True, because it means the lower edge is a floor we imposed, not one the
    data supported."""

    lo: float
    mid: float
    hi: float
    n_applied: int
    wide_band: bool
    caveat: str = CAVEAT


class SurveyValidationError(ValueError):
    """Raised with EVERY offending cell listed, not just the first. Loud by
    design — a silently coerced survey value becomes a silently wrong band."""


def load_responses(path) -> pd.DataFrame:
    """Read the survey CSV per the data-entry schema, validating every cell.

    Leading `#` comment lines are skipped (the fixture marks itself that way).
    Everything is read as string: these are categorical band labels, and
    letting pandas infer types turns `0` into an int and `<2` into an object
    in the same frame. Blank cells stay as empty strings rather than NaN so
    that "skipped" is representable without competing with a missing column.
    """
    path = Path(path)
    with path.open(encoding="utf-8") as fh:
        lines = [ln for ln in fh if not ln.lstrip().startswith("#")]
    if not lines:
        raise SurveyValidationError(f"{path}: no data rows after comment stripping")

    from io import StringIO

    df = pd.read_csv(StringIO("".join(lines)), dtype=str, keep_default_na=False)
    df.columns = [c.strip() for c in df.columns]

    missing = [c for c in COLUMNS if c not in df.columns]
    extra = [c for c in df.columns if c not in COLUMNS]
    if missing or extra:
        raise SurveyValidationError(
            f"{path}: column mismatch — missing {missing}, unexpected {extra}. "
            f"Expected exactly: {COLUMNS}"
        )
    df = df[COLUMNS].apply(lambda s: s.str.strip())

    problems = []
    blank_ids = df.index[df["respondent_id"] == ""].tolist()
    if blank_ids:
        problems.append(f"respondent_id blank on row(s) {[i + 2 for i in blank_ids]}")
    dupes = df["respondent_id"][df["respondent_id"].duplicated()].unique().tolist()
    if len(dupes):
        problems.append(f"duplicate respondent_id: {sorted(dupes)}")

    for col, legal in LEGAL_VALUES.items():
        bad = df.loc[~df[col].isin(legal | {""}), col]
        for idx, value in bad.items():
            problems.append(f"row {idx + 2} ({df.at[idx, 'respondent_id']}): {col}={value!r} not in {sorted(legal)}")

    for col, legal in LIST_VALUES.items():
        for idx, cell in df[col].items():
            if cell == "":
                continue
            unknown = [t for t in cell.split(";") if t.strip() not in legal]
            if unknown:
                problems.append(
                    f"row {idx + 2} ({df.at[idx, 'respondent_id']}): {col} token(s) {unknown} not in {sorted(legal)}"
                )

    if problems:
        raise SurveyValidationError(
            f"{path}: {len(problems)} invalid value(s) — fix the data, do not coerce:\n  "
            + "\n  ".join(problems)
        )
    return df


def map_features(df: pd.DataFrame) -> pd.DataFrame:
    """Map band labels onto the five generator features' numeric scales.

    Returns a frame with MOBILE_FEATURE_COLUMNS, NaN wherever the respondent
    skipped the question. Non-e-wallet-users are mapped to NON_USER_TXN_VALUE
    for ewallet_txn_per_month (see module docstring, decision 1).
    """
    out = pd.DataFrame(index=df.index)

    txn = df["ewallet_txn_band"].map(EWALLET_TXN_MIDPOINTS)
    if NON_USER_TXN_VALUE is not None:
        txn = txn.where(df["ewallet_user"] != "n", NON_USER_TXN_VALUE)
    out["ewallet_txn_per_month"] = txn.astype(float)

    out["topup_frequency_per_month"] = df["topup_band"].map(TOPUP_MIDPOINTS).astype(float)
    out["mobile_money_tenure_months"] = df["tenure_band"].map(TENURE_MIDPOINTS).astype(float)
    likert = pd.to_numeric(df["regularity_likert"].replace("", np.nan), errors="coerce")
    out["txn_regularity_score"] = likert.map(REGULARITY_FROM_LIKERT).astype(float)
    out["night_usage_fraction"] = df["night_likert"].map(NIGHT_ANCHORS).astype(float)

    return out[MOBILE_FEATURE_COLUMNS]


def _fit_beta_mom(values: np.ndarray) -> dict:
    """Method of moments on [0, 1] data. Beta cannot represent a sample whose
    variance meets or exceeds m(1-m) (nor a zero-variance one), so those cases
    are clamped and flagged rather than returning silently absurd shapes."""
    m = float(np.mean(values))
    v = float(np.var(values, ddof=1)) if len(values) > 1 else 0.0
    ceiling = m * (1.0 - m)
    degenerate = not (0.0 < v < ceiling)
    if degenerate:
        v = max(min(v, ceiling * 0.99), ceiling * 1e-6) if ceiling > 0 else 1e-9
    common = ceiling / v - 1.0
    return {
        "dist": "beta", "a": float(m * common), "b": float((1.0 - m) * common),
        "mean": m, "var": v, "n_obs": int(len(values)), "degenerate": bool(degenerate),
        "source": "survey",
    }


def fit_marginals(df: pd.DataFrame) -> dict:
    """Fit each generator feature's marginal from the survey, per the
    calibration-mapping table. Returns {feature: params}; every entry carries
    `n_obs` (respondents who actually answered) and `source: "survey"` so
    generator metadata can record provenance per feature.

    The e-wallet non-user share is returned as its own zero-inflation
    statistic on the ewallet entry and is NOT folded into the lognormal — the
    instrument is explicit that a population where 30% transact zero times is
    a different fact from the shape of the spending among those who do.
    """
    mapped = map_features(df)
    fitted = {}

    answered_b1 = df["ewallet_user"].isin(YES_NO)
    n_b1 = int(answered_b1.sum())
    users = df["ewallet_user"] == "y"
    txn_users = mapped.loc[users, "ewallet_txn_per_month"].dropna().to_numpy()
    logs = np.log(txn_users[txn_users > 0])
    fitted["ewallet_txn_per_month"] = {
        "dist": "lognorm",
        # scipy parameterisation used by generator.py: lognorm.ppf(p, s=sigma, scale=exp(mu))
        "s": float(np.std(logs, ddof=0)) if len(logs) > 1 else 0.0,
        "mu": float(np.mean(logs)) if len(logs) else 0.0,
        "scale": float(np.exp(np.mean(logs))) if len(logs) else 1.0,
        "n_obs": int(len(txn_users)),
        # Reported separately, deliberately. Do not add this to the marginal.
        "non_user_share": float((df["ewallet_user"] == "n").sum() / n_b1) if n_b1 else float("nan"),
        "non_user_share_n": n_b1,
        "source": "survey",
    }

    topup = mapped["topup_frequency_per_month"].dropna().to_numpy()
    m = float(np.mean(topup)) if len(topup) else 0.0
    v = float(np.var(topup, ddof=1)) if len(topup) > 1 else 0.0
    # nbinom(r, p): mean = r(1-p)/p, var = r(1-p)/p^2, so p = m/v and
    # r = m^2/(v-m). Needs v > m; an underdispersed sample is not
    # representable as a negative binomial, so clamp toward the Poisson limit
    # and flag it rather than emitting a negative r.
    underdispersed = not (v > m > 0)
    if underdispersed and m > 0:
        v = m * 1.01
    fitted["topup_frequency_per_month"] = {
        "dist": "nbinom",
        "r": float(m**2 / (v - m)) if m > 0 and v > m else float("nan"),
        "p": float(m / v) if v > 0 else float("nan"),
        "mean": m, "var": v, "n_obs": int(len(topup)),
        "underdispersed": bool(underdispersed), "source": "survey",
    }

    tenure = np.sort(mapped["mobile_money_tenure_months"].dropna().to_numpy())
    fitted["mobile_money_tenure_months"] = {
        # Replaces the generator's uniform(6, 60) with the survey's own shape.
        "dist": "empirical", "quantile_knots": tenure.tolist(),
        "n_obs": int(len(tenure)), "source": "survey",
    }

    fitted["txn_regularity_score"] = _fit_beta_mom(mapped["txn_regularity_score"].dropna().to_numpy())
    night = _fit_beta_mom(mapped["night_usage_fraction"].dropna().to_numpy())
    # The values fitted here are declared anchors, not measured fractions.
    night["anchors_are_assumptions"] = True
    night["anchors"] = dict(NIGHT_ANCHORS)
    fitted["night_usage_fraction"] = night

    return fitted


def _pooled_abs_corr(mapped: pd.DataFrame, rejected: np.ndarray) -> float:
    """Mean |point-biserial r| across the five features, pairwise-complete.

    Point-biserial correlation IS Pearson's r with one binary variable, so
    np.corrcoef is the right instrument. Features with fewer than three usable
    pairs, or with no variation, contribute nothing rather than a spurious
    1.0 or a NaN that poisons the mean.
    """
    rs = []
    for col in MOBILE_FEATURE_COLUMNS:
        pair = pd.DataFrame({"x": mapped[col].to_numpy(), "y": rejected}).dropna()
        if len(pair) < 3 or pair["x"].nunique() < 2 or pair["y"].nunique() < 2:
            continue
        r = np.corrcoef(pair["x"], pair["y"])[0, 1]
        if np.isfinite(r):
            rs.append(abs(float(r)))
    return float(np.mean(rs)) if rs else float("nan")


def estimate_rho_band(df: pd.DataFrame, n_resamples: int = BOOTSTRAP_RESAMPLES,
                      seed: int = BOOTSTRAP_SEED) -> RhoBand:
    """Anchor band for rho, from mobile behaviour vs formal-loan rejection.

    Restricted to respondents who applied AND have a decided outcome —
    "waiting" is not an outcome and must not be read as approval. Pooled
    statistic is the mean |r| across the five mapped features; the band is the
    90% percentile bootstrap interval over respondents.

    Below MIN_APPLICANTS_FOR_NARROW_BAND decided applicants the lower edge is
    forced to 0.0 and `wide_band` set, because at that n the interval is a
    statement about the sample, not the population — and Task 8's zero
    crossings sit at rho ~0.07/0.15, so a band that excludes zero on thin
    evidence would imply fusion helps when the data cannot say that.
    """
    applicants = df[(df["applied_loan"] == "y") & (df["loan_outcome"].isin({"approved", "rejected"}))]
    n_applied = int(len(applicants))
    if n_applied == 0:
        return RhoBand(0.0, float("nan"), float("nan"), 0, True)

    mapped = map_features(applicants).reset_index(drop=True)
    rejected = (applicants["loan_outcome"] == "rejected").to_numpy(dtype=float)
    mid = _pooled_abs_corr(mapped, rejected)

    rng = np.random.default_rng(seed)
    draws = []
    for _ in range(n_resamples):
        idx = rng.integers(0, n_applied, n_applied)
        value = _pooled_abs_corr(mapped.iloc[idx].reset_index(drop=True), rejected[idx])
        if np.isfinite(value):
            draws.append(value)

    tail = (100 - BAND_CI) / 2
    lo = float(np.percentile(draws, tail)) if draws else float("nan")
    hi = float(np.percentile(draws, 100 - tail)) if draws else float("nan")

    wide_band = n_applied < MIN_APPLICANTS_FOR_NARROW_BAND
    if wide_band:
        lo = 0.0
    return RhoBand(lo, mid, hi, n_applied, wide_band)
