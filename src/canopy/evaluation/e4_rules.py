"""E4's decision rules as code (docs/preregistration-2026-11-01.md and its dated amendments).

Code only, no rule change (approved 2026-11-19). Used by notebooks/e4_final_test.py and notebooks/deep_holdout.py
--fresh, and tested on synthetic tables in tests/test_e4_rules.py. Each rule is quoted beside the code that applies it.
"""

from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score

from canopy.models.economics import MARGIN, PRINCIPAL_RM, decline_top_within_season

TEST_WINDOW = "2026-03-20"                      # the 2026 slot (2026-11-02 amendment)
CHECKS = Path("data/evaluation/e4_checks.csv")  # written by `e4_final_test.py checks`: counts only
MIN_LABELLED = 0.80        # E4 "Label checks": "at least 80% of its rows must carry a label"
OPTICAL_FLOOR = 30         # 2026-11-02 amendment, rule 3 (E1's floor): "fewer than 30 optical-bad rows"
HOLD_MIN_AUC = 0.68        # E4 "Holds up": "point AUC on the radar label is at least 0.68"
DECLINE_SHARE = 0.05       # 2026-11-19 amendment, reported beside: "Lender figures at the 5% cut"

# Wording fixed in the pre-registration (quoted exactly).
TOO_FEW = "too few to test"
HOLDS = "holds up"
HOLDS_RADAR_ONLY = "holds on the radar label; no independent check on fresh data"
NOT_HOLD = "does not hold on fresh data"
RADAR_ONLY = "The served-model rule is unchanged and can then only be met on the radar label."
KEEP_CNN, SERVE_DIP = "keep the CNN", "serve the dip-depth rule"
PRIMARY_QUESTION = "does the CNN beat the dip-depth rule on fresh data?"
UNREADABLE = "could not be read before the report"
PHONE_NOT_TESTED = ("The phone part is not tested. E4 tests the satellite score only. The decision with simulated "
                    "phone data has no outcome to test against and is reported as a simulation.")
ONE_TEST = "One off-season is one test, with few bad rows and a wide interval."
E1_ADDS_TO_RULE = False    # E1 result (EN 1 Nov, e1_paired.csv): "CNN adds to the rule" did not hold


def labelled_share(path: Path = CHECKS) -> float | None:
    """The test window's labelled share, and nothing else: only the `window` and `share` columns are read."""
    path = Path(path)
    if not path.exists():
        return None
    c = pd.read_csv(path, usecols=["window", "share"], dtype={"window": str})
    c = c[c["window"] == TEST_WINDOW]
    return float(c["share"].iloc[-1]) if len(c) else None


def require_share(what: str, path: Path = CHECKS) -> float:
    """2026-11-02 amendment, rule 1: "No E4 model run and no E4 flag or NDVI value is read while the share is below
    80%." Exits before anything beyond the share is read."""
    share = labelled_share(path)
    if share is not None and share >= MIN_LABELLED:
        return share
    state = (f"no labelled share on file ({path}); run `e4_final_test.py checks` on the latest pull first"
             if share is None else f"labelled share {share:.3f}, below {MIN_LABELLED:.2f}")
    raise SystemExit(
        f"Refused: {what} needs E4's labelled share at or above {MIN_LABELLED:.0%} (2026-11-02 amendment, rule 1); "
        f"{state}. Only the share was read: no label, flag, planting date, NDVI value or score. If the share is still "
        f"below {MIN_LABELLED:.0%} at the last check on 7 Dec 2026, E4 is reported as \"{UNREADABLE}\", no model is "
        f"run on the window, and the dip-depth rule is served (rule 2).")


def optical_counts(n_bad: int) -> bool:
    """Rule 3: "with fewer than 30 optical-bad rows, the optical label is reported as 'too few to test' and its
    paired interval is not used." """
    return int(n_bad) >= OPTICAL_FLOOR


def reading(radar_auc: float, radar_lo: float, optical_lo: float | None) -> str:
    """E4 "Reading", with rule 3 when the optical label misses its floor (optical_lo=None).
    Holds up: "F's 95% interval lies above 0.5 on both labels, and its point AUC on the radar label is at least 0.68".
    Rule 3: "If F's radar interval lies above 0.5 and its radar AUC is at least 0.68, the result is 'holds on the radar
    label; no independent check on fresh data'. Otherwise 'does not hold on fresh data'." """
    radar_ok = bool(radar_lo > 0.5 and radar_auc >= HOLD_MIN_AUC)     # NaN compares False: does not hold
    if optical_lo is None:
        return HOLDS_RADAR_ONLY if radar_ok else NOT_HOLD
    return HOLDS if radar_ok and optical_lo > 0.5 else NOT_HOLD


def served_model(paired_lo: dict, optical_ok: bool) -> tuple[str, list]:
    """"Keep the CNN if it beats the dip rule on any of: E1's 'adds to the rule' reading, or a paired 95% interval
    above 0 in E4 on the radar label or on optical-bad. Otherwise serve the dip-depth rule." With optical-bad under
    its floor, its paired interval is not used (rule 3). paired_lo: {label: lower end of (F - dip rule)}."""
    labels = ["radar"] + (["optical"] if optical_ok else [])
    won = [lab for lab in labels if paired_lo.get(lab, np.nan) > 0]
    return (KEEP_CNN if (won or E1_ADDS_TO_RULE) else SERVE_DIP), won


def latest_quartile(late_days: pd.Series) -> pd.Series:
    """2026-11-03 note: "the optical and radar AUCs with the latest quartile of radar-detected planting removed".
    Quartiles as stage K (k_keys.plant_table): qcut into 4, the top quartile is "latest"; rows with no detected
    planting (missed seasons) are not in it, so they stay in the reduced set, as in K."""
    late = pd.to_numeric(late_days, errors="coerce")
    if late.notna().sum() < 4:
        return pd.Series(False, index=late.index)
    q = pd.qcut(late, 4, labels=False, duplicates="drop")
    return (q == q.max()).fillna(False).astype(bool)


def pr_auc(y, prob, windows) -> float:
    """2026-11-19 amendment, beside item 3: PR-AUC (average precision), within window and bad-weighted like the AUC."""
    y, prob, windows = np.asarray(y), np.asarray(prob, dtype=float), np.asarray(windows)
    v = [(average_precision_score(y[m], prob[m]), y[m].sum()) for w in pd.unique(windows)
         for m in [windows == w] if 0 < y[m].sum() < m.sum()]
    return float(np.average([a for a, _ in v], weights=[n for _, n in v])) if v else np.nan


def lender_figures(y, prob, windows, share: float = DECLINE_SHARE) -> dict:
    """2026-11-19 amendment, beside item 2, defined as the dashboard's (reports/api._false_declines): decline the
    riskiest `share` within the window; share of bad seasons caught; share of declined blocks that farmed normally
    (false declines); base bad rate; and the loss in a bad season (share of the loan, and RM) above which declining
    pays under the placeholder terms in models.economics: (1 - precision) * margin / precision."""
    y, prob = np.asarray(y), np.asarray(prob, dtype=float)
    declined = ~decline_top_within_season(prob, windows, share)
    k, caught = int(declined.sum()), int(y[declined].sum())
    prec = caught / k if k else np.nan
    be = (1 - prec) * MARGIN / prec if prec else np.nan
    return {"caught": caught / y.sum() if y.sum() else np.nan, "false_decline": 1 - prec, "base_bad": float(y.mean()),
            "breakeven_loss_share": be, "breakeven_loss_rm": be * PRINCIPAL_RM}
