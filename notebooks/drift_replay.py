"""Regime-change replay (2026-11-06, exploratory; changes no served model, rule or decision).

Question: if the ground changed the way it did between 2018-2020 and 2021 onwards, how much would a model trained
before the change lose, and would the monitoring in canopy.evaluation.stability have noticed?

Data: the 2017 extension of the 584 blocks (data/timeseries_2017, notebooks/extend_archive.py), labelled on its own
record (the 9 Oct "full extension, own labels" variant). Seen seasons only: windows up to 2025-10-15. No 2026 value.
Model family: the bagged fixed XGBoost on the 9 measurements (production before the CNN), and the fixed logistic, so
the result does not hang on one learner. The CNN is not refit here.

  old regime   trained on the windows before 2021, scored on every window from 2021
  in regime    trained as the hold-out folds are (through 2023-10-11 for 2024, through 2024-10-17 for 2025)
Compared on the four test windows of 2024 and 2025, same rows, with a paired block bootstrap (1,000 resamples).
Monitoring: PSI of each measurement, the radar level and the score, against each model's own training rows; and the
season back-test (bands and AUC) on each scored window. Thresholds are the ones in stability.py, set before this ran.

Run:  PYTHONPATH=src ~/.venvs/canopy/bin/python notebooks/drift_replay.py
Out:  data/evaluation/drift_replay_{auc,psi,backtest}.csv, drift_replay_summary.json, drift_replay.log
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

from canopy.evaluation import robustness as R
from canopy.evaluation import stability as ST
from canopy.models.dataset import EXCLUDED_WINDOW

EV = Path("data/evaluation")
CHANGE = pd.Timestamp("2021-01-01")
TEST = ("2024-03-27", "2024-10-17", "2025-04-03", "2025-10-15")
MODELS = ("xgb_bagged", "logreg_fixed")
B = 1000
LOG = []


def log(*m):
    s = " ".join(str(x) for x in m)
    print(s, flush=True)
    LOG.append(s)


def fit(tab, feats, model):
    m, _, _ = R.SELECTORS[model](tab[feats].to_numpy(), tab["label"].to_numpy(), tab["plot"].to_numpy())
    return m


def score(m, tab, feats):
    return m.predict_proba(tab[feats].to_numpy())[:, 1]


def main():
    v = R.Variant("ext_full_ownlabels", "data/timeseries_2017", archive_start="2017-01-01")
    t = R.variant_tables(v, 0.0, 0)
    feats = t.features
    tab = t.standard[t.standard["window_id"] != EXCLUDED_WINDOW].copy()
    tab["ws"] = pd.to_datetime(tab["window_start"])
    log(f"{len(tab)} block-seasons, windows {sorted(tab['window_id'].unique())}")
    # radar level at each row's decision date (window start - 90 days), from the same series
    dec = tab["ws"] - pd.Timedelta(days=90)
    lv = [ST.radar_level(t.feat_ts[p], d) for p, d in zip(tab["plot"], dec)]
    tab["radar_median_vh"], tab["radar_p5_vh"] = [x[0] for x in lv], [x[1] for x in lv]
    chars = feats + ["radar_median_vh", "radar_p5_vh"]

    old_train = tab[tab["ws"] < CHANGE]
    log(f"old regime training: {len(old_train)} rows, {int(old_train['label'].sum())} bad, windows {sorted(old_train['window_id'].unique())}")
    later = tab[tab["ws"] >= CHANGE]

    auc_rows, psi_rows, bt_rows, scored = [], [], [], {}
    for model in MODELS:
        m_old = fit(old_train, feats, model)
        p_old_train = score(m_old, old_train, feats)
        base_old = ST.make_baseline({**{c: old_train[c] for c in chars}, "score": p_old_train}, "old-regime training rows")
        for w, g in later.groupby("window_id"):
            if len(g) < 100:       # 2021-10-06 has 6 rows: too few to rank
                continue
            p = score(m_old, g, feats)
            scored[(model, "old regime", w)] = pd.Series(p, index=g["plot"].to_numpy())
            cmp = ST.compare(base_old, {**{c: g[c] for c in chars}, "score": p})
            psi_rows += [{"model": model, "scenario": "old regime", "window": w, **r} for r in cmp.to_dict("records")]
            bt = ST.backtest(p, g["label"])
            bt_rows.append({"model": model, "scenario": "old regime", "window": w, "n": bt["n"], "bad": bt["bad"],
                            "auc": bt["auc"], "verdict": bt["verdict"], "bands_in_order": bt["bands_in_order"],
                            **{f"rate_{b}": bt["bands"][b]["rate"] for b in ("Elevated", "Moderate", "Low")},
                            **{f"psi_{k}": v for k, v in ST.overall(cmp).items()}})
        for fold in R.FOLDS:
            tr = tab[(tab["ws"] >= CHANGE) & (tab["ws"] <= pd.Timestamp(fold.train_through))]
            m_in = fit(tr, feats, model)
            p_tr = score(m_in, tr, feats)
            base_in = ST.make_baseline({**{c: tr[c] for c in chars}, "score": p_tr}, f"in-regime training rows, fold {fold.name}")
            for w in fold.test:
                g = tab[tab["window_id"] == w]
                p = score(m_in, g, feats)
                scored[(model, "in regime", w)] = pd.Series(p, index=g["plot"].to_numpy())
                cmp = ST.compare(base_in, {**{c: g[c] for c in chars}, "score": p})
                psi_rows += [{"model": model, "scenario": "in regime", "window": w, **r} for r in cmp.to_dict("records")]
                bt = ST.backtest(p, g["label"])
                bt_rows.append({"model": model, "scenario": "in regime", "window": w, "n": bt["n"], "bad": bt["bad"],
                                "auc": bt["auc"], "verdict": bt["verdict"], "bands_in_order": bt["bands_in_order"],
                                **{f"rate_{b}": bt["bands"][b]["rate"] for b in ("Elevated", "Moderate", "Low")},
                                **{f"psi_{k}": v for k, v in ST.overall(cmp).items()}})

    # paired block bootstrap on the four test windows: mean within-season AUC, old regime minus in regime
    rng = np.random.default_rng(0)
    test = tab[tab["window_id"].isin(TEST)]
    plots = test["plot"].unique()
    by_w = {w: g.set_index("plot") for w, g in test.groupby("window_id")}

    def mean_auc(model, scen, idx):
        a = []
        for w in TEST:
            g = by_w[w]
            keep = [p for p in idx if p in g.index]
            y = g.loc[keep, "label"].to_numpy()
            s = scored[(model, scen, w)].reindex(keep).to_numpy()
            if 0 < y.sum() < len(y):
                a.append(roc_auc_score(y, s))
        return float(np.mean(a))

    summary = {"windows_tested": TEST, "change": str(CHANGE.date()), "models": {}}
    for model in MODELS:
        point_old, point_in = mean_auc(model, "old regime", plots), mean_auc(model, "in regime", plots)
        diffs = []
        for _ in range(B):
            idx = rng.choice(plots, len(plots), replace=True)
            diffs.append(mean_auc(model, "old regime", idx) - mean_auc(model, "in regime", idx))
        lo, hi = np.percentile(diffs, [2.5, 97.5])
        summary["models"][model] = {"in_regime_auc": point_in, "old_regime_auc": point_old,
                                    "difference": point_old - point_in, "ci95": [float(lo), float(hi)]}
        log(f"{model}: mean within-season AUC on 2024-25, in regime {point_in:.3f}, old regime {point_old:.3f}, "
            f"difference {point_old - point_in:+.3f} [{lo:+.3f}, {hi:+.3f}]")
        for w in TEST:
            for scen in ("in regime", "old regime"):
                g = by_w[w]
                s = scored[(model, scen, w)].reindex(g.index).to_numpy()
                auc_rows.append({"model": model, "scenario": scen, "window": w, "auc": roc_auc_score(g["label"], s),
                                 "n": len(g), "bad": int(g["label"].sum())})

    auc, psi_t, bt = pd.DataFrame(auc_rows), pd.DataFrame(psi_rows), pd.DataFrame(bt_rows)
    auc.to_csv(EV / "drift_replay_auc.csv", index=False)
    psi_t.to_csv(EV / "drift_replay_psi.csv", index=False)
    bt.to_csv(EV / "drift_replay_backtest.csv", index=False)
    log("\nback-test and stability per scored window:")
    log(bt[["model", "scenario", "window", "auc", "verdict", "rate_Elevated", "rate_Low", "psi_verdict", "psi_worst", "psi_worst_psi"]]
        .round(3).to_string(index=False))
    summary["backtest_old_regime"] = bt[bt["scenario"] == "old regime"].groupby("model")["verdict"].value_counts().unstack(fill_value=0).to_dict("index")
    summary["psi_old_regime"] = bt[bt["scenario"] == "old regime"].groupby("model")["psi_verdict"].value_counts().unstack(fill_value=0).to_dict("index")
    summary["psi_in_regime"] = bt[bt["scenario"] == "in regime"].groupby("model")["psi_verdict"].value_counts().unstack(fill_value=0).to_dict("index")
    ST.save_json(EV / "drift_replay_summary.json", summary)
    (EV / "drift_replay.log").write_text("\n".join(LOG) + "\n")


if __name__ == "__main__":
    main()
