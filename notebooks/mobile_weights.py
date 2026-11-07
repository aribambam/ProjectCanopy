"""Weights for the dashboard's phone overlay: how far each phone input moves the satellite score (2026-10-30;
14 inputs since 2026-11-07).

A SIMULATION, like run_mobile_capacity.py. No farmer's phone data exists, so these weights are what a
fusion model WOULD learn if phone behaviour were linked to bad seasons at an assumed strength.

Inputs: the six Findex 2024 answers (real Findex profiles, generate_joint) and, since 7 Nov, eight prepaid
features from the simulated 12-month history before each decision (canopy.mobile.telco): SIM tenure,
top-up value, count, median size, harvest ratio, peak month, low-balance days, days since the last top-up.
Both follow one connectedness score per row, linked to the row's season label at strength r. The harvest
months of the row's history rise less after the box's earlier bad seasons (labels before the decision
date only, data/mobile/holdout_past_labels.csv).

Strengths: r is set so that phone data ALONE sorts bad seasons at the band from other countries' studies
(phone-only AUC 0.60 / 0.68 / 0.76): a logistic regression on the 14 inputs, fitted on one test year and
scored on the other, within-season AUC weighted by bad seasons (the headline metric). Until 7 Nov r came
from the capacity study's six-answer curve; with 14 inputs the same r would carry more signal, so the
band, not r, is what stays fixed.

Weights: at each strength, the fusion logistic regression (CNN log-odds + the 14 inputs, standardised,
C = 1) on each test year's hold-out, 10 seeds, averaged; each input's worth in CNN log-odds (c_k / b),
in SDs of the CNN score. A weight fitted against the assumed direction is set to 0. Gains: the same
fusion fitted on one year and scored on the other, headline metric, minus the CNN alone (until 7 Nov the
capacity study's per-tile-half figures).

Out:  MOBILE_DIR/fusion_weights.json
Run:  PYTHONPATH=src ~/.venvs/canopy/bin/python notebooks/mobile_weights.py
"""

import json
import sys
import warnings
from pathlib import Path

sys.path.insert(0, "src")

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score

from canopy.evaluation import robustness as R
from canopy.evaluation.serving_consistent import SERVING_LEAD_DAYS
from canopy.mobile import telco as T
from canopy.mobile.phone_features import FINDEX_FEATURES, FINDEX_MARGINALS, generate_joint, load_profiles
from canopy.models.dataset import EXCLUDED_WINDOW
EXCLUDED = {EXCLUDED_WINDOW}

warnings.filterwarnings("ignore")

from canopy.reports.scoring import HOLDOUT_SUFFIX, MOBILE_DIR, SERVED_VARIANT
PRED = Path(f"data/evaluation/deep_holdout_predictions{HOLDOUT_SUFFIX}.csv")   # the served model's hold-out
CURVE = MOBILE_DIR / "capacity_lift_curve_joint.csv"
BAND_CMP = MOBILE_DIR / "capacity_band_comparison.csv"
OUT = MOBILE_DIR / "fusion_weights.json"
SEEDS = range(1, 11)
LEVELS = {"low": 0.60, "mid": 0.68, "high": 0.76}


def fit(y, logit, mob):
    X = np.hstack([logit[:, None], mob])
    mu, sd = X.mean(0), X.std(0) + 1e-9
    coef = LogisticRegression(C=1.0, max_iter=500).fit((X - mu) / sd, y).coef_[0] / sd
    return coef[1:] / coef[0]          # each answer's worth in CNN log-odds


PAST = MOBILE_DIR.parent / "holdout_past_labels.csv" if MOBILE_DIR.name == "dip" else MOBILE_DIR / "holdout_past_labels.csv"
LABELS = Path("data/labels/season_labels.csv")
FIT_SEEDS = SEARCH_SEEDS = range(1, 11)   # the same draws for the search and the fit
ANSWER_DIRECTION = {f: -1 for f in FINDEX_FEATURES}


def within(y, s, w):
    return R._within(R._window_aucs(np.asarray(y), np.asarray(s), np.asarray(w)), weighted=True)


def context(p):
    """Per row: its 12-month window before the decision (window start - 90 days), harvest months and lifts."""
    regional = pd.read_csv(LABELS).groupby("window_id").agg(start=("window_start", "first"), end=("window_end", "first"))
    past = pd.read_csv(PAST)
    lab = past.set_index(["plot", "window_id"])["label"]
    p_bad = past.loc[~past["window_id"].isin(EXCLUDED), "label"].mean()
    expected = (1 - p_bad) * T.HARVEST_LIFT + p_bad * T.HARVEST_LIFT_BAD
    asof = (pd.to_datetime(p["window_id"].map(regional["start"])) - pd.Timedelta(days=SERVING_LEAD_DAYS)).dt.to_period("M").dt.to_timestamp()
    m0 = asof.to_numpy().astype("datetime64[M]") - 12
    mstart = m0[:, None] + np.arange(12)
    harvest, lift = np.zeros((len(p), 12), bool), np.zeros((len(p), 12))
    ends = pd.to_datetime(regional["end"]).dt.to_period("M").dt.to_timestamp().to_numpy().astype("datetime64[M]")
    for i, (plot, a0) in enumerate(zip(p["plot"], mstart[:, 0])):
        for wid, e in zip(regional.index, ends):
            j = int((e - a0).astype(int))
            if 0 <= j < 12 and e < a0 + 12:
                known = (plot, wid) in lab.index and wid not in EXCLUDED
                L = (T.HARVEST_LIFT_BAD if lab[(plot, wid)] == 1 else T.HARVEST_LIFT) if known else expected
                harvest[i, j] = True
                lift[i, j] = L
                if j + 1 < 12:
                    lift[i, j + 1] = L
    return {"mstart": mstart, "days": (mstart + 1).astype("datetime64[D]") - mstart.astype("datetime64[D]"),
            "harvest": harvest, "lift": lift, "end_day": (mstart[:, -1] + 1).astype("datetime64[D]")}


def simulate_inputs(y, r, seed, profiles, ctx, cal):
    """The 14 phone inputs for each row: six Findex answers and eight prepaid features (raw)."""
    ans, g = generate_joint(y, r, seed, profiles, return_latent=True)
    g = (g - g.mean()) / g.std()
    tr = T.traits(g, cal, np.random.default_rng(seed + 50_000))
    sim_start = ctx["end_day"] - tr["tenure_days"].astype(int).astype("timedelta64[D]")
    arr = T.simulate(tr, T.first_active(sim_start, ctx["mstart"]), ctx["days"].astype(int), ctx["lift"],
                     np.random.default_rng(seed + 60_000), cal["month_sd"])
    f = T.window_features(arr, ctx["mstart"], 12, ctx["harvest"], sim_start, ans["phone_use_frequency"].to_numpy() > 0)
    return pd.concat([ans.reset_index(drop=True), f[T.FEATURES]], axis=1)


def design(raw, typical_tel=None):
    """Transformed inputs; a missing prepaid feature (no phone, too short a history) counts as typical."""
    x = pd.concat([raw[FINDEX_FEATURES].astype(float), T.transform(raw)], axis=1)
    typ = typical_tel if typical_tel is not None else x[T.FEATURES].mean()
    x[T.FEATURES] = x[T.FEATURES].fillna(typ)
    return x, typ


def phone_only_auc(p, X):
    out = []
    for a, b in ((2024, 2025), (2025, 2024)):
        tr, te = (p.fold == a).to_numpy(), (p.fold == b).to_numpy()
        mu, sd = X[tr].mean(0), X[tr].std(0) + 1e-9
        m = LogisticRegression(C=1.0, max_iter=1000).fit((X[tr] - mu) / sd, p.y[tr])
        out.append(within(p.y[te], m.decision_function((X[te] - mu) / sd), p.window_id[te]))
    return float(np.mean(out))


def fused_gain(p, X):
    out = {}
    for a, b in ((2024, 2025), (2025, 2024)):
        tr, te = (p.fold == a).to_numpy(), (p.fold == b).to_numpy()
        Z = np.hstack([p.logit.to_numpy()[:, None], X])
        mu, sd = Z[tr].mean(0), Z[tr].std(0) + 1e-9
        m = LogisticRegression(C=1.0, max_iter=1000).fit((Z[tr] - mu) / sd, p.y[tr])
        out[str(b)] = within(p.y[te], m.decision_function((Z[te] - mu) / sd), p.window_id[te]) - within(p.y[te], p.logit[te], p.window_id[te])
    return out


def main():
    from scipy.optimize import brentq
    p = pd.read_csv(PRED)
    p = p[(p.variant == SERVED_VARIANT) & (p.sigma_db == 0) & (p.seed == 0) & p.served].reset_index(drop=True)
    p["logit"] = np.log(p.prob.clip(1e-6, 1 - 1e-6) / (1 - p.prob.clip(1e-6, 1 - 1e-6)))
    profiles = load_profiles()
    cal = T.load_calibration()
    ctx = context(p)
    print(f"{len(p)} hold-out rows; harvest months in window per row: {ctx['harvest'].sum(1).mean():.2f}")
    typical = {f: round(sum(k * v for k, v in m.items()) / sum(m.values()), 4) for f, m in FINDEX_MARGINALS.items()}
    cols = FINDEX_FEATURES + T.FEATURES
    direction = {**ANSWER_DIRECTION, **T.DIRECTION}
    y = p.y.to_numpy()

    def inputs(r, s, typ=None):
        return design(simulate_inputs(y, r, s, profiles, ctx, cal), typ)

    # typical prepaid values (transformed), from a middle-strength draw; the dashboard measures shifts from them
    _, typ_tel = inputs(0.1, 1)
    levels = {}
    for name, auc in LEVELS.items():
        f = lambda r: np.mean([phone_only_auc(p, inputs(r, s, typ_tel)[0].to_numpy()) for s in SEARCH_SEEDS]) - auc
        r = brentq(f, 0.0, 0.9, xtol=2e-3)
        ws, gains, got, shifts = [], [], [], []
        for s in FIT_SEEDS:
            X = inputs(r, s, typ_tel)[0]
            got.append(phone_only_auc(p, X.to_numpy()))
            gains.append(fused_gain(p, X.to_numpy()))
            for fold, d in p.groupby("fold"):
                ix = d.index.to_numpy()
                ws.append(fit(y[ix], p.logit.to_numpy()[ix], X.to_numpy()[ix]) / p.logit[ix].std())
        w = np.mean(ws, 0)
        w = np.array([min(v, 0.0) if direction[c] < 0 else max(v, 0.0) for c, v in zip(cols, w)])
        X = inputs(r, FIT_SEEDS[0], typ_tel)[0]
        base = np.array([typical[c] for c in FINDEX_FEATURES] + [typ_tel[c] for c in T.FEATURES])
        spread = float(((X.to_numpy() - base) @ w).std())
        levels[name] = {"phone_only_auc": auc, "phone_only_auc_achieved": round(float(np.mean(got)), 4), "r": round(float(r), 4),
                        "gain": {k: round(float(np.mean([g[k] for g in gains])), 4) for k in ("2024", "2025")},
                        "weight_sd": {c: round(float(v), 4) for c, v in zip(cols, w)}, "shift_spread_sd": round(spread, 4)}
        print(f"{name}: r = {r:.3f}, phone-only AUC {np.mean(got):.3f} (target {auc}); gain {levels[name]['gain']}; shift SD {spread:.3f}")
        for c, v in zip(cols, w):
            print(f"  {c:24s} {v:+.4f}")

    cnn_auc = {}
    for fold, d in p.groupby("fold"):
        cnn_auc[str(fold)] = round(float(within(d.y, d.prob, d.window_id)), 4)
    print("CNN alone, headline within-season AUC (served, bad-weighted):", cnn_auc)
    OUT.write_text(json.dumps({
        "note": "Simulated weights (notebooks/mobile_weights.py). Change in the CNN log-odds per step of each input, in SDs "
                "of the CNN score; the shift is measured from the typical value. Prepaid inputs are transformed first (telco.transform).",
        "typical": {**typical, **{c: round(float(typ_tel[c]), 4) for c in T.FEATURES}}, "cnn_auc": cnn_auc,
        "telco": {"features": T.FEATURES, "transform": T.TRANSFORM, "direction": T.DIRECTION},
        "levels": levels}, indent=2))
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
