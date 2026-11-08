"""Weights for the dashboard's phone overlay: how far each phone input moves the satellite score (2026-10-30;
14 inputs since 2026-11-07; one simulated world since 2026-11-08).

A SIMULATION. No farmer's phone data exists, so these weights are what a fusion model WOULD learn if phone
behaviour were linked to a farmer's record at an assumed strength.

ONE WORLD (8 Nov, Phoenix review): the weights are fitted on simulated people built exactly like the
dashboard's applicants (canopy.mobile.applicants.draw + canopy.mobile.telco). Until 8 Nov the fit tied phone
data to the row's current outcome only, while the applicants were tied to their past record, so the weights
came from a different world than the one they were applied in.
Farmer-type world: each farmer has a hidden reliability that shapes ALL their seasons and their phone
behaviour. Connectedness follows the best estimate of it from the seasons KNOWN about that farmer: for a
training row, the box's seasons ended before the decision date (window start - 90 days) plus the season
being predicted (a lender's training data knows how it ended); for an applicant, the seasons known by
1 Nov 2026. Shrunk to the overall share (k = 2). A first try anchored training rows on past seasons only:
phone data then sorted the current season at AUC 0.50-0.51 and lowered the fused AUC, because it only
repeated the record the satellite model already reads (8 Nov, reported in docs/execution-notes.md).

Strength: r is set so that phone data ALONE sorts the anchoring known seasons at the band from other
countries' studies (AUC 0.60 / 0.68 / 0.76; a logistic regression on the inputs, fitted on one test year's
rows and scored on the other's, within-season, bad-weighted). How well phone data then sorts the CURRENT
season is an outcome of the simulation, reported as phone_only_auc_current, not set.

No smartphone = no information: those rows' inputs are set to the typical smartphone user's values, so they
get no push (Arielle, 8 Nov: thin-file practice). The typical values are means over smartphone users.

Weights: at each strength, the fusion logistic regression (CNN log-odds + the inputs, standardised, C = 1) on
each test year's hold-out, 10 seeds, averaged; each input's worth in CNN log-odds (c_k / b), in SDs of the CNN
score. A weight fitted against the assumed direction is set to 0. Gains: the same fusion fitted on one year and
scored on the other, headline metric, minus the CNN alone.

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
from canopy.mobile.applicants import draw
from canopy.mobile.phone_features import FINDEX_FEATURES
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
    decision = (pd.to_datetime(p["window_id"].map(regional["start"])) - pd.Timedelta(days=SERVING_LEAD_DAYS)).to_numpy()
    return {"decision_day": decision, "mstart": mstart, "days": (mstart + 1).astype("datetime64[D]") - mstart.astype("datetime64[D]"),
            "harvest": harvest, "lift": lift, "end_day": (mstart[:, -1] + 1).astype("datetime64[D]")}


APPLICANTS = Path("data/mobile/applicants.json")   # the fitted answer loadings (same generator as the dashboard)
K_SHRINK = 2.0


def past_anchor(p, ctx):
    """Per row: standardised share of the box's seasons that ended before the decision date (shrunk, k = 2),
    and the long table of those seasons (row, window_id, label) that the strength is measured on."""
    past = pd.read_csv(PAST)
    past = past[~past["window_id"].isin(EXCLUDED)]
    overall = past["label"].mean()
    rows = pd.DataFrame({"row": np.arange(len(p)), "plot": p["plot"].to_numpy(), "asof": ctx["decision_day"]})
    m = rows.merge(past, on="plot")
    m = m[pd.to_datetime(m["window_end"]).to_numpy() < m["asof"].to_numpy()]
    # the season being predicted is part of what is known about a TRAINING farmer (farmer-type world)
    cur = pd.DataFrame({"row": rows["row"], "window_id": p["window_id"].to_numpy(), "label": p["y"].to_numpy()})
    m = pd.concat([m[["row", "window_id", "label"]], cur], ignore_index=True)
    g = m.groupby("row")["label"].agg(["sum", "count"]).reindex(rows["row"]).fillna(0)
    share = ((g["sum"] + K_SHRINK * overall) / (g["count"] + K_SHRINK)).to_numpy()
    z = (share - share.mean()) / (share.std() + 1e-12)
    return z, m[["row", "window_id", "label"]].reset_index(drop=True)


def simulate_inputs(z, r, seed, loadings, ctx, cal):
    """The 14 phone inputs for each row, made exactly as for the dashboard's applicants."""
    ans = draw(z, r, loadings, seed)
    tr = T.traits(ans["connectedness"].to_numpy(), cal, np.random.default_rng(seed + 50_000))
    sim_start = ctx["end_day"] - tr["tenure_days"].astype(int).astype("timedelta64[D]")
    arr = T.simulate(tr, T.first_active(sim_start, ctx["mstart"]), ctx["days"].astype(int), ctx["lift"],
                     np.random.default_rng(seed + 60_000), cal["month_sd"])
    f = T.window_features(arr, ctx["mstart"], 12, ctx["harvest"], sim_start, ans["phone_use_frequency"].to_numpy() > 0)
    return pd.concat([ans[FINDEX_FEATURES].reset_index(drop=True), f[T.FEATURES]], axis=1)


def design(raw, typical=None):
    """Transformed inputs. No smartphone = no information: every input set to the typical smartphone user's
    value (no push). A missing prepaid feature of a smartphone user (history too short) also counts as typical."""
    x = pd.concat([raw[FINDEX_FEATURES].astype(float), T.transform(raw)], axis=1)
    sp = (raw["smartphone"] == 1).to_numpy()
    typ = typical if typical is not None else x[sp].mean()
    x[T.FEATURES] = x[T.FEATURES].fillna(typ[T.FEATURES])
    x.loc[~sp, :] = typ[x.columns].to_numpy()
    return x, typ


def _cross_auc(Xtr, ytr, Xte, yte, wte):
    mu, sd = Xtr.mean(0), Xtr.std(0) + 1e-9
    m = LogisticRegression(C=1.0, max_iter=1000).fit((Xtr - mu) / sd, ytr)
    return within(yte, m.decision_function((Xte - mu) / sd), wte)


def phone_only_auc_past(p, X, long):
    """Phone data alone against the past seasons it was anchored on (the dial): fit on one fold's rows, score the other."""
    fold = p["fold"].to_numpy()[long["row"]]
    Xl = X[long["row"].to_numpy()]
    out = []
    for a, b in ((2024, 2025), (2025, 2024)):
        tr, te = fold == a, fold == b
        out.append(_cross_auc(Xl[tr], long["label"].to_numpy()[tr], Xl[te], long["label"].to_numpy()[te],
                              long["window_id"].to_numpy()[te]))
    return float(np.mean(out))


def phone_only_auc(p, X):
    """Phone data alone against the CURRENT season (an outcome of the simulation, not set)."""
    out = []
    for a, b in ((2024, 2025), (2025, 2024)):
        tr, te = (p.fold == a).to_numpy(), (p.fold == b).to_numpy()
        out.append(_cross_auc(X[tr], p.y[tr], X[te], p.y[te], p.window_id[te]))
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
    loadings = json.loads(APPLICANTS.read_text())["loadings"]
    cal = T.load_calibration()
    ctx = context(p)
    z, long = past_anchor(p, ctx)
    print(f"{len(p)} hold-out rows; past seasons per row {long.groupby('row').size().mean():.2f}; "
          f"harvest months in window per row: {ctx['harvest'].sum(1).mean():.2f}")
    cols = FINDEX_FEATURES + T.FEATURES
    direction = {**ANSWER_DIRECTION, **T.DIRECTION}
    y = p.y.to_numpy()

    def inputs(r, s, typ=None):
        return design(simulate_inputs(z, r, s, loadings, ctx, cal), typ)

    # typical smartphone user (transformed), from a middle-strength draw; the dashboard measures shifts from it
    _, typ = inputs(0.4, 1)
    levels = {}
    for name, auc in LEVELS.items():
        f = lambda r: np.mean([phone_only_auc_past(p, inputs(r, s, typ)[0].to_numpy(), long) for s in SEARCH_SEEDS]) - auc
        if f(0.99) < 0:
            print(f"{name}: phone-only AUC {auc} not reachable in this world (r = 0.99 gives {f(0.99) + auc:.3f}); skipped")
            levels[name] = {"phone_only_auc": auc, "reachable": False}
            continue
        r = brentq(f, 0.0, 0.99, xtol=2e-3)
        ws, gains, got, cur, shifts = [], [], [], [], []
        for s in FIT_SEEDS:
            X = inputs(r, s, typ)[0]
            got.append(phone_only_auc_past(p, X.to_numpy(), long))
            cur.append(phone_only_auc(p, X.to_numpy()))
            gains.append(fused_gain(p, X.to_numpy()))
            for fold, d in p.groupby("fold"):
                ix = d.index.to_numpy()
                ws.append(fit(y[ix], p.logit.to_numpy()[ix], X.to_numpy()[ix]) / p.logit[ix].std())
        w = np.nan_to_num(np.mean(ws, 0))
        w = np.array([min(v, 0.0) if direction[c] < 0 else max(v, 0.0) for c, v in zip(cols, w)])
        X = inputs(r, FIT_SEEDS[0], typ)[0]
        spread = float(((X.to_numpy() - typ[cols].to_numpy()) @ w).std())
        levels[name] = {"phone_only_auc": auc, "phone_only_auc_achieved": round(float(np.mean(got)), 4),
                        "phone_only_auc_current": round(float(np.mean(cur)), 4), "r": round(float(r), 4),
                        "gain": {k: round(float(np.mean([g[k] for g in gains])), 4) for k in ("2024", "2025")},
                        "weight_sd": {c: round(float(v), 4) for c, v in zip(cols, w)}, "shift_spread_sd": round(spread, 4)}
        print(f"{name}: r = {r:.3f}, phone-only AUC on past seasons {np.mean(got):.3f} (target {auc}), on the current season "
              f"{np.mean(cur):.3f}; gain {levels[name]['gain']}; shift SD {spread:.3f}")
        for c, v in zip(cols, w):
            print(f"  {c:24s} {v:+.4f}")

    cnn_auc = {}
    for fold, d in p.groupby("fold"):
        cnn_auc[str(fold)] = round(float(within(d.y, d.prob, d.window_id)), 4)
    print("CNN alone, headline within-season AUC (served, bad-weighted):", cnn_auc)
    OUT.write_text(json.dumps({
        "note": "Simulated weights (notebooks/mobile_weights.py), one world since 8 Nov: fitted on people made like the "
                "dashboard's applicants. Change in the CNN log-odds per step of each input, in SDs of the CNN score; the shift "
                "is measured from the typical smartphone user. No smartphone = no push. Prepaid inputs are transformed first.",
        "design": "one_world_2026-11-08", "no_smartphone": "no_push",
        "typical": {c: round(float(typ[c]), 4) for c in cols}, "cnn_auc": cnn_auc,
        "telco": {"features": T.FEATURES, "transform": T.TRANSFORM, "direction": T.DIRECTION},
        "levels": levels}, indent=2))
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
