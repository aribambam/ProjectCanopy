"""Simulated prepaid phone history, one row per farmer per month (P1, 2026-11-07).

SIMULATED. No farmer's phone data exists. This adds the telco side a Malaysian
lender could plausibly see with consent (a telco feed through a credit
reporting agency, as CTOS is piloting): SIM tenure, prepaid top-ups and
low-balance days. See reports/Simulated phone data for credit scoring.md.

Where each part comes from:
  shapes      Kaggle "Delinquency Telecom" (209,593 airtime micro-loans,
              Indonesia, 2016; dictionary read 2026-11-07). Only derived
              statistics are kept (calibrate() -> telco_calibration.json):
              SIM tenure quantiles, spread of monthly top-up counts and sizes
              and how they move together, month-to-month persistence.
  level       mean monthly top-up value RM28, CelcomDigi prepaid ARPU per SIM,
              Q4 2024 (national, per SIM; no rural figure exists).
  link        the applicant's connectedness score (canopy.mobile.applicants)
              moves every trait a little (LOADING, assumed). The Delinquency
              Telecom strengths are NOT used: there the outcome is repaying an
              airtime advance, which is done by topping up, so top-ups predict
              it almost mechanically (AUC ~0.80).
  harvest     two lump-sum harvest incomes a year (KRI 2019, MADA). Top-ups
              rise in the harvest month and the month after, by HARVEST_LIFT
              after a normal season and HARVEST_LIFT_BAD after a bad one
              (ASSUMED sizes). Only labelled seasons before 2026 use their
              label; others use the expected lift, so no 2026 outcome is read.
  low balance days with almost no airtime: share LOW_BALANCE_SHARE (ASSUMED;
              M-Shwari's poor Kenyan sample had ~58% of days, an upper
              reference), more in months with no top-up.

Assumed throughout: everyone who uses a phone is on prepaid; people who never
use a phone (Findex: 7.5%) have no SIM and no history.
"""

import json
import warnings

import numpy as np
import pandas as pd
from scipy.stats import norm

CAL_PATH = "data/mobile/telco_calibration.json"
ARPU_RM = 28.0
LOADING = {"count": 0.45, "size": 0.45, "tenure": 0.30, "low": 0.45}   # ASSUMED link of each trait to connectedness
HARVEST_LIFT, HARVEST_LIFT_BAD = 0.30, 0.05                          # ASSUMED
LOW_BALANCE_SHARE = 0.15                                              # ASSUMED
NO_TOPUP_LOW_FACTOR = 3.0                                             # ASSUMED: low days triple in a month with no top-up
SIZE_JITTER = 0.30                                                    # ASSUMED: spread of one person's top-up sizes (log sd)
# Fitted once by fit_settings() on a standard population and stored in telco_calibration.json, so the
# applicants and the weight fit run the same simulator: month_sd (month-to-month spread, to Delinquency
# Telecom's 30- vs 90-day persistence), count_size_rho (to its count-size Spearman), size_unit (so the mean
# monthly top-up value is ARPU_RM).

FEATURES = ["sim_tenure_months", "topup_value_rm_month", "topups_per_month", "topup_median_rm",
            "harvest_topup_ratio", "peak_month_topup_rm", "low_balance_days_90d", "days_since_last_topup"]


def calibrate(dt: pd.DataFrame) -> dict:
    """Derived statistics from Delinquency Telecom; no rows are kept."""
    c = dt[dt.aon.between(0, 3650) & dt.last_rech_date_ma.between(0, 90) & dt.cnt_ma_rech30.between(0, 60)
           & (dt.sumamnt_ma_rech30 >= 0) & (dt.daily_decr30 >= 0) & dt.medianmarechprebal30.between(0, 1e5)]
    act = c[(c.cnt_ma_rech30 > 0) & (c.medianamnt_ma_rech30 > 0)]
    lc, ls = np.log(act.cnt_ma_rech30), np.log(act.medianamnt_ma_rech30)
    sp = lambda a, b: float(c[[a, b]].corr("spearman").iloc[0, 1])
    q = [0.05, 0.1, 0.25, 0.5, 0.75, 0.9, 0.95]
    return {
        "source": "Kaggle sivakrishna3311/delinquency-telecom-dataset (CC0 as asserted by the uploader), cleaned of sentinel values",
        "rows_used": int(len(c)), "rows_total": int(len(dt)),
        "tenure_days_quantiles": {str(p): float(c.aon.quantile(p)) for p in np.linspace(0, 1, 41).round(3)},
        "share_no_topup_30d": float((c.cnt_ma_rech30 == 0).mean()),
        "log_count_sd": float(lc.std()), "log_size_sd": float(ls.std()), "log_count_log_size_corr": float(np.corrcoef(lc, ls)[0, 1]),
        "count_median": float(act.cnt_ma_rech30.median()),
        "spearman": {"sum30~count30": sp("sumamnt_ma_rech30", "cnt_ma_rech30"), "sum30~median30": sp("sumamnt_ma_rech30", "medianamnt_ma_rech30"),
                     "count30~median30": sp("cnt_ma_rech30", "medianamnt_ma_rech30"), "sum30~sum90": sp("sumamnt_ma_rech30", "sumamnt_ma_rech90"),
                     "tenure~sum30": sp("aon", "sumamnt_ma_rech30")},
        "days_since_last_quantiles": {str(p): float(c.last_rech_date_ma.quantile(p)) for p in q},
        "count30_quantiles": {str(p): float(c.cnt_ma_rech30.quantile(p)) for p in q},
        "repayment_auc_not_used": "top-up fields vs 5-day airtime-advance default, AUC ~0.80: mechanical, not used for strength",
    }


def load_calibration(path: str = CAL_PATH) -> dict:
    cal = json.loads(open(path).read())
    assert "month_sd" in cal, "run notebooks/mobile_farmers.py --calibrate first (it adds the fitted settings)"
    return cal


def write_calibration(dt: pd.DataFrame, path: str = CAL_PATH) -> dict:
    """Derived statistics + the simulator settings fitted to them."""
    cal = calibrate(dt)
    cal.update(fit_settings({**cal}))
    open(path, "w").write(json.dumps(cal, indent=1))
    return cal


def _tenure_days(u: np.ndarray, cal: dict) -> np.ndarray:
    qs = cal["tenure_days_quantiles"]
    p = np.array([float(k) for k in qs]); v = np.array(list(qs.values()))
    return np.interp(u, p, v)


def traits(c: np.ndarray, cal: dict, rng) -> dict:
    """Per-person levels. Higher connectedness: more and larger top-ups, longer tenure, fewer low-balance days."""
    n = len(c)
    e = lambda: rng.standard_normal(n)
    mix = lambda lam, x: lam * c + np.sqrt(1 - lam ** 2) * x
    rho, msd = cal["count_size_rho"], cal["month_sd"]
    e1 = e(); e2 = rho * e1 + np.sqrt(1 - rho ** 2) * e()
    zc, zs = mix(LOADING["count"], e1), mix(LOADING["size"], e2)
    za, zl = mix(LOADING["tenure"], e()), -mix(LOADING["low"], e())
    sc = np.sqrt(max(cal["log_count_sd"] ** 2 - msd ** 2, 0.05))     # person-level part of the count spread
    return {"count_level": cal["count_median"] * np.exp(sc * zc),
            "size_level": cal["size_unit"] * np.exp(cal["log_size_sd"] * zs),
            "tenure_days": _tenure_days(norm.cdf(za), cal),
            "p_low": norm.cdf(norm.ppf(LOW_BALANCE_SHARE) + 0.5 * zl)}


def simulate(tr: dict, first: np.ndarray, days: np.ndarray, lift: np.ndarray, rng, month_sd: float) -> dict:
    """Arrays (people x months). first: index of each person's first month with the SIM (months before
    are inactive). days: days in each month. lift: extra share of top-ups (harvest), people x months."""
    n, M = lift.shape
    days = np.broadcast_to(np.asarray(days)[None, :] if np.ndim(days) == 1 else np.asarray(days), (n, M))
    active = np.arange(M)[None, :] >= first[:, None]
    lam = tr["count_level"][:, None] * np.exp(month_sd * rng.standard_normal((n, M)) - month_sd ** 2 / 2) * (1 + lift)
    k = np.where(active, rng.poisson(lam), 0)
    kf = k.ravel()
    cell = np.repeat(np.arange(n * M), kf)
    size = np.round(np.repeat(np.broadcast_to(tr["size_level"][:, None], (n, M)).ravel(), kf)
                    * np.exp(SIZE_JITTER * rng.standard_normal(len(cell)) - SIZE_JITTER ** 2 / 2), 2).clip(min=1.0)
    value = np.bincount(cell, weights=size, minlength=n * M).reshape(n, M)
    order = np.lexsort((size, cell)); ss = size[order]
    start = np.concatenate([[0], np.cumsum(kf)[:-1]])
    med = np.full(n * M, np.nan)
    has = kf > 0
    lo = start[has] + (kf[has] - 1) // 2; hi = start[has] + kf[has] // 2
    med[has] = (ss[lo] + ss[hi]) / 2
    dim = days.ravel()
    day = rng.integers(1, np.repeat(dim, kf) + 1) if len(cell) else np.array([], int)
    last = np.full(n * M, np.nan)
    if len(cell):
        mx = np.zeros(n * M); np.maximum.at(mx, cell, day); last[has] = mx[has]
    p = np.minimum(1.0, tr["p_low"][:, None] * np.where(k == 0, NO_TOPUP_LOW_FACTOR, 1.0))
    low = np.where(active, rng.binomial(days, p), 0)
    return {"active": active, "topups": k, "value": np.where(active, value, np.nan), "median": med.reshape(n, M),
            "last_day": last.reshape(n, M), "low": low, "lift": lift}


def panel(arr: dict, ids, months: pd.DatetimeIndex, block_of=None) -> pd.DataFrame:
    """One row per person per active month."""
    i, j = np.nonzero(arr["active"])
    ids = np.asarray(ids)
    df = pd.DataFrame({"farmer_id": ids[i], "month": months[j], "topups": arr["topups"][i, j],
                       "topup_value_rm": arr["value"][i, j].round(2), "median_topup_rm": arr["median"][i, j],
                       "last_topup_day": arr["last_day"][i, j], "low_balance_days": arr["low"][i, j],
                       "harvest_month": arr["lift"][i, j] > 0})
    if block_of is not None:
        df.insert(2, "block_id", [block_of(f, m) for f, m in zip(df["farmer_id"], df["month"])])
    return df


def window_features(arr: dict, mstart, end: int, harvest: np.ndarray, sim_start, has_phone) -> pd.DataFrame:
    """The 8 P1 features from months [end-12, end) for every person. mstart: month starts, either one calendar
    (DatetimeIndex, M) or one per person (datetime64 array, people x M). harvest: people x months, True in
    the first month of each harvest the person held land for. No phone or no active month: every feature NaN."""
    n, M = arr["topups"].shape
    ms = np.broadcast_to(np.asarray(mstart, dtype="datetime64[M]"), (n, M))
    w = slice(max(end - 12, 0), end)
    act = arr["active"][:, w]
    val = np.where(act, arr["value"][:, w], np.nan)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)     # rows with no active month stay NaN
        out = {"topup_value_rm_month": np.nanmean(val, 1), "topups_per_month": np.nanmean(np.where(act, arr["topups"][:, w], np.nan), 1),
               "topup_median_rm": np.nanmedian(np.where(act, arr["median"][:, w], np.nan), 1), "peak_month_topup_rm": np.nanmax(val, 1)}
    v = np.nan_to_num(arr["value"])
    num, cnt_h = np.zeros(n), np.zeros(n)
    for h in range(w.start + 2, end - 1):
        pre = v[:, h - 2] + v[:, h - 1]
        ok = harvest[:, h] & arr["active"][:, h - 2:h + 2].all(1) & (pre > 0)
        num += np.where(ok, (v[:, h] + v[:, h + 1]) / np.where(pre > 0, pre, 1), 0); cnt_h += ok
    out["harvest_topup_ratio"] = np.where(cnt_h > 0, num / np.maximum(cnt_h, 1), np.nan)
    out["low_balance_days_90d"] = arr["low"][:, max(end - 3, 0):end].sum(1).astype(float)
    t = arr["topups"][:, w] > 0
    jl = (t.shape[1] - 1 - np.argmax(t[:, ::-1], 1)) + w.start
    end_day = (ms[:, end - 1] + 1).astype("datetime64[D]")
    rows = np.arange(n)
    ld = np.nan_to_num(arr["last_day"][rows, jl], nan=1).astype(int)
    when = ms[rows, jl].astype("datetime64[D]") + (ld - 1).astype("timedelta64[D]")
    out["days_since_last_topup"] = np.where(t.any(1), (end_day - when).astype(float), np.nan)
    start = np.asarray(pd.DatetimeIndex(np.broadcast_to(np.asarray(sim_start, dtype="datetime64[ns]"), (n,))), dtype="datetime64[D]")
    out["sim_tenure_months"] = np.round((end_day - start).astype(float) / 30.44, 1)
    df = pd.DataFrame(out)[FEATURES]
    for k in ("topup_value_rm_month", "topup_median_rm", "peak_month_topup_rm", "topups_per_month"):
        df[k] = df[k].round(2)
    df["harvest_topup_ratio"] = df["harvest_topup_ratio"].round(3)
    ok = np.asarray(has_phone, bool) & act.any(1)
    df.loc[~ok, FEATURES] = np.nan
    df.insert(0, "has_phone_history", ok.astype(int))
    return df


def first_active(sim_start, mstart) -> np.ndarray:
    """Index of each person's first month with the SIM on their month axis (0 if it started before)."""
    s = np.asarray(pd.DatetimeIndex(np.asarray(sim_start, dtype="datetime64[ns]")), dtype="datetime64[M]")
    m0 = np.asarray(mstart, dtype="datetime64[M]")
    m0 = m0[:, 0] if m0.ndim == 2 else m0[0]
    return np.clip((s - m0).astype(int), 0, None)


# How the model reads each feature: log for money, counts and days (heavy right tails), the ratio capped.
TRANSFORM = {"sim_tenure_months": "log1p", "topup_value_rm_month": "log1p", "topups_per_month": "log1p",
             "topup_median_rm": "log1p", "harvest_topup_ratio": "cap3", "peak_month_topup_rm": "log1p",
             "low_balance_days_90d": "none", "days_since_last_topup": "log1p"}
# The assumed direction of each: -1 = more is lower risk. A fitted weight against it is set to 0, as for the answers.
DIRECTION = {"sim_tenure_months": -1, "topup_value_rm_month": -1, "topups_per_month": -1, "topup_median_rm": -1,
             "harvest_topup_ratio": -1, "peak_month_topup_rm": -1, "low_balance_days_90d": 1, "days_since_last_topup": 1}


def transform(df: pd.DataFrame) -> pd.DataFrame:
    out = pd.DataFrame(index=df.index)
    for k in FEATURES:
        x = df[k].astype(float)
        out[k] = np.log1p(x.clip(lower=0)) if TRANSFORM[k] == "log1p" else x.clip(upper=3) if TRANSFORM[k] == "cap3" else x
    return out


def fit_settings(cal: dict, n: int = 20000, seed: int = 0) -> dict:
    """month_sd, count_size_rho and size_unit on a standard population (connectedness ~ N(0, 1), a SIM for
    every month of a year, harvest lift in 2 months of each 6), to Delinquency Telecom and ARPU_RM."""
    months = pd.date_range("2025-01-01", periods=12, freq="MS")
    days = months.days_in_month.to_numpy()
    lift = np.zeros((n, 12)); lift[:, [1, 2, 7, 8]] = (HARVEST_LIFT + HARVEST_LIFT_BAD) / 2
    c = np.random.default_rng(seed).standard_normal(n)

    def run(msd, rho, unit=1.0):
        cc = {**cal, "month_sd": msd, "count_size_rho": rho, "size_unit": unit}
        tr = traits(c, cc, np.random.default_rng(seed + 1))
        return simulate(tr, np.zeros(n, int), days, lift, np.random.default_rng(seed + 2), msd)

    def sp(a, b):
        return float(pd.Series(a).corr(pd.Series(b), method="spearman"))
    target_p, target_cs = cal["spearman"]["sum30~sum90"], cal["spearman"]["count30~median30"]
    best = None
    for msd in (0.0, 0.1, 0.2, 0.3, 0.4):
        a = run(msd, 0.0)
        g = sp(a["value"][:, 11], a["value"][:, 9:].sum(1))
        if best is None or abs(g - target_p) < abs(best[1] - target_p):
            best = (msd, g)
    msd = best[0]
    bc = None
    for rho in np.arange(0.0, 0.41, 0.05):
        a = run(msd, rho)
        m = a["topups"][:, 11] > 0
        g = sp(a["topups"][m, 11], a["median"][m, 11])
        if bc is None or abs(g - target_cs) < abs(bc[1] - target_cs):
            bc = (round(float(rho), 2), g)
    a = run(msd, bc[0])
    unit = ARPU_RM / float(np.nanmean(a["value"]))
    return {"month_sd": msd, "persistence_fit": round(best[1], 3), "count_size_rho": bc[0], "count_size_fit": round(bc[1], 3),
            "size_unit": round(unit, 4)}
