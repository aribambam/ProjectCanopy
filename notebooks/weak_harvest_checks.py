"""Can the model see weak harvests better? Two exploratory checks (2026-11-06; seen seasons only, test years 2024 and
2025; changes no served model, label rule or decision).

a) "two" -- model the two kinds of bad season separately. On the served model's training table (584 + 4,756 boxes,
   inputs at the decision date, as A1), for each hold-out fold: a binary model of any bad season (as now) against a
   three-class model (normal / missed season / weak harvest) whose P(missed) + P(weak) is the risk. Same learner and
   settings for both: fixed logistic (C = 0.1, standardised) and fixed XGBoost (FIXED_XGB), no class weights so the
   three-class probabilities add up. Inputs: the 9 measurements + prior_missed (the CNN's scalar inputs; no curve).
   Graded on the served hold-out rows (e0_rows.csv) against the radar labels (all bad, missed only, weak only) and
   against the greenness label (E1's optical-bad: peak NDVI at least 0.15 below the box's usual peak), which no radar
   label touches. Paired plot bootstrap (500) for the differences.
c) "nowcast" -- the mid-season score, re-tested: the 584 blocks, production label rule, at 90 and 120 days into the
   season, history at the checkpoint plus this season's radar so far (evaluation/nowcast.py). Within-season AUC on
   all bad, missed only and weak only.

Run:  PYTHONPATH=src ~/.venvs/canopy/bin/python notebooks/weak_harvest_checks.py two
      PYTHONPATH=src ~/.venvs/canopy/bin/python notebooks/weak_harvest_checks.py nowcast
Out:  data/evaluation/weak_two_{auc,paired}.csv, weak_nowcast.csv, weak_harvest_checks.log
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from xgboost import XGBClassifier

from canopy.evaluation import robustness as R
from canopy.evaluation import serving_consistent as SC
from canopy.models.dataset import AGRONOMIC_FEATURES, EXCLUDED_WINDOW
from canopy.models.train import FIXED_XGB, RANDOM_SEED

EV = Path("data/evaluation")
FEATS = list(AGRONOMIC_FEATURES) + ["prior_missed"]
KINDS = {"all": None, "missed": "missed", "weak": "weak", "greenness": "optical"}
BOOT = 500
LOGF = EV / "weak_harvest_checks.log"


def log(*m):
    s = " ".join(str(x) for x in m)
    print(s, flush=True)
    with open(LOGF, "a") as f:
        f.write(s + "\n")


def kind(flags: pd.Series, label: pd.Series) -> np.ndarray:
    """0 normal, 1 missed season, 2 weak harvest (any other bad season)."""
    return np.where(label == 0, 0, np.where(flags == "missed_season", 1, 2))


def learner(name: str, classes: int):
    if name == "logistic":
        return Pipeline([("s", StandardScaler()), ("m", LogisticRegression(C=0.1, max_iter=3000))])
    return XGBClassifier(**FIXED_XGB, random_state=RANDOM_SEED, n_jobs=-1,
                         **({"objective": "multi:softprob", "num_class": 3} if classes == 3 else {}))


def within(y, s, w):
    """Within-season AUC, weighted by bad seasons (the headline metric)."""
    return R._within(R._window_aucs(np.asarray(y), np.asarray(s), np.asarray(w)), weighted=True)


def grade(te: pd.DataFrame, scores: dict) -> list:
    """AUC per (score, key). Keys: radar all bad / missed vs normal / weak vs normal / greenness."""
    rows = []
    k = te["kind"].to_numpy()
    for name, s in scores.items():
        for key in KINDS:
            if key == "greenness":
                m = te["optical"].notna().to_numpy()
                y = te.loc[m, "optical"].astype(int).to_numpy()
            else:
                m = np.ones(len(te), bool) if key == "all" else np.isin(k, [0, 1 if key == "missed" else 2])
                y = (k[m] > 0).astype(int)
            rows.append({"score": name, "key": key, "auc": within(y, s[m], te["window_id"].to_numpy()[m]),
                         "rows": int(m.sum()), "bad": int(y.sum())})
    return rows


def two():
    t = R.variant_tables(R.Variant("served", "data/timeseries"), 0.0, 0)
    dtab, _ = SC.lag_tables(t, pd.Timedelta(days=SC.SERVING_LEAD_DAYS))
    tab = pd.concat([t.train_tab, dtab], ignore_index=True)
    tab = tab[tab["window_id"] != EXCLUDED_WINDOW].reset_index(drop=True)
    tab["kind"] = kind(tab["criteria_flags"], tab["label"])
    log(f"table: {len(tab)} rows; kinds {pd.Series(tab['kind']).value_counts().sort_index().to_dict()}")

    served = pd.read_csv(EV / "e0_rows.csv", dtype={"fold": str})
    served["optical"] = np.where(served["anomaly"].isna(), np.nan, (served["anomaly"] <= -0.15).astype(float))
    out, paired = [], []
    rng = np.random.default_rng(0)
    for f in R.FOLDS:
        tr = tab[tab["window_id"] <= f.train_through]
        te = tab[tab["window_id"].isin(f.test)].merge(served[served["fold"] == f.name][["plot", "window_id", "optical"]],
                                                      on=["plot", "window_id"], how="inner").reset_index(drop=True)
        log(f"fold {f.name}: train {len(tr)} rows, test {len(te)} served rows "
            f"({int((te['kind'] == 1).sum())} missed, {int((te['kind'] == 2).sum())} weak, "
            f"{int(te['optical'].sum())} greenness-bad of {int(te['optical'].notna().sum())})")
        X, Xt = tr[FEATS].to_numpy(float), te[FEATS].to_numpy(float)
        for lname in ("logistic", "xgboost"):
            b = learner(lname, 2).fit(X, (tr["kind"] > 0).astype(int))
            m3 = learner(lname, 3).fit(X, tr["kind"])
            p3 = m3.predict_proba(Xt)
            scores = {f"{lname} one model": b.predict_proba(Xt)[:, 1], f"{lname} two kinds": p3[:, 1] + p3[:, 2],
                      f"{lname} weak part only": p3[:, 2]}
            for r in grade(te, scores):
                out.append({"fold": f.name, **r})
            # paired plot bootstrap: two kinds minus one model, and weak part minus one model
            plots = te["plot"].unique()
            idx = {p: np.flatnonzero(te["plot"].to_numpy() == p) for p in plots}
            for other in (f"{lname} two kinds", f"{lname} weak part only"):
                for key in KINDS:
                    d = []
                    for _ in range(BOOT):
                        rows = np.concatenate([idx[p] for p in rng.choice(plots, len(plots))])
                        sub = te.iloc[rows].reset_index(drop=True)
                        g = {r["score"]: r["auc"] for r in grade(sub, {"a": scores[other][rows], "b": scores[f"{lname} one model"][rows]})
                             if r["key"] == key}
                        d.append(g["a"] - g["b"])
                    d = np.array(d)[~np.isnan(d)]
                    paired.append({"fold": f.name, "score": other, "against": f"{lname} one model", "key": key,
                                   "lo": float(np.percentile(d, 2.5)), "hi": float(np.percentile(d, 97.5))})
    a, p = pd.DataFrame(out), pd.DataFrame(paired)
    a.to_csv(EV / "weak_two_auc.csv", index=False)
    p.to_csv(EV / "weak_two_paired.csv", index=False)
    piv = a.pivot_table(index=["score"], columns=["key", "fold"], values="auc").round(3)
    log("\nwithin-season AUC (radar keys: all, missed, weak; greenness: optical-bad)\n" + piv.to_string())
    log("\npaired 95% intervals, against one model\n" + p.round(3).to_string(index=False))


def nowcast():
    from canopy.evaluation.nowcast import EARLY_FEATURES, nowcast_table
    from canopy.models.dataset import X_y
    t = R.variant_tables(R.Variant("production", "data/timeseries"), 0.0, 0)
    feats = list(AGRONOMIC_FEATURES) + list(EARLY_FEATURES)
    out = []
    for days in (90, 120):
        tab = nowcast_table(t.plots, t.feat_ts, days, t.labels, t.windows)
        tab["window_id"] = tab["window_id"].map(lambda w: t.mapping.get(w, w))     # detected ids -> reference slots
        assert set(tab["window_id"]) >= {w for f in R.FOLDS for w in f.test}, sorted(set(tab["window_id"]))
        tab = tab[tab["window_id"] != EXCLUDED_WINDOW].reset_index(drop=True)
        tab["kind"] = kind(tab["criteria_flags"], tab["label"])
        for model in ("xgb_bagged", "logreg_fixed"):
            for f in R.FOLDS:
                tr = tab[tab["window_id"] <= f.train_through].reset_index(drop=True)
                te = tab[tab["window_id"].isin(f.test)].reset_index(drop=True)
                fitted, _, _ = R.SELECTORS[model](*X_y(tr, feats), tr["plot"].to_numpy())
                p = fitted.predict_proba(te[feats].to_numpy(float))[:, 1]
                k, w = te["kind"].to_numpy(), te["window_id"].to_numpy()
                row = {"days": days, "model": model, "fold": f.name, "rows": len(te)}
                for key, keep in (("all", None), ("missed", 1), ("weak", 2)):
                    m = np.ones(len(te), bool) if keep is None else np.isin(k, [0, keep])
                    row[key] = within((k[m] > 0).astype(int), p[m], w[m])
                    row[f"{key}_bad"] = int((k[m] > 0).sum())
                out.append(row)
    d = pd.DataFrame(out)
    d.to_csv(EV / "weak_nowcast.csv", index=False)
    log("\nmid-season score, within-season AUC\n" + d.round(3).to_string(index=False))


if __name__ == "__main__":
    {"two": two, "nowcast": nowcast}[sys.argv[1]]()
