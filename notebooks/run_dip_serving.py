"""Files that let the dashboard serve the dip-depth rule (CANOPY_SERVED_MODEL=dip).

E4 (docs/preregistration-2026-11-01.md) may end with the rule being served, so the dashboard has to be able to show it.
This writes the rule's version of everything the CNN's pipeline writes, under its own names, and changes no CNN file:

  data/scores_dip/       scores, contributions, narratives (same routing as the CNN, same templates)
  data/models/dip_served.meta.json
  data/evaluation/*_serving90_c2_dip*   hold-out predictions and metrics (A2's un-jittered dip scores)

Rank comes from the dip depth alone. The rule has no probability, so the scores go through a one-variable logistic fit on
the hold-out rows: it is increasing, so it cannot change a rank, and it only gives the Phone tab a log-odds scale. No
training and no 2026 test data are involved. Radar comes from data/timeseries, as the served CNN's does.

Run:  PYTHONPATH=src .venv/bin/python notebooks/run_dip_serving.py
Then: CANOPY_SERVED_MODEL=dip PYTHONPATH=src .venv/bin/python notebooks/b_fairness_calibration.py --variant dip_rule --suffix _serving90_c2_dip
      CANOPY_SERVED_MODEL=dip PYTHONPATH=src .venv/bin/python notebooks/run_mobile_capacity.py
      CANOPY_SERVED_MODEL=dip PYTHONPATH=src .venv/bin/python notebooks/mobile_weights.py
      CANOPY_SERVED_MODEL=dip PYTHONPATH=src .venv/bin/python -m uvicorn canopy.reports.api:app --port 8001
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression

from canopy.reports.block_facts import BLOCK_FACTS
from canopy.reports.narrative import render_narrative
from canopy.reports.scoring import SCORES_DIR

SOURCE_SFX, SFX = "_serving90_c2", "_serving90_c2_dip"
EV = Path("data/evaluation")
OUT = Path("data/scores_dip")
META = Path("data/models/dip_served.meta.json")
CNN_META = Path("data/models/cnn_served.meta.json")
VARIANT = "dip_rule"


def holdout() -> tuple:
    """A2's dip scores as hold-out predictions. Returns the fit's (intercept, slope)."""
    from deep_holdout import pooled_metrics
    a2 = pd.read_csv(EV / f"a2_baselines{SOURCE_SFX}.csv", dtype={"fold": str})
    fit = LogisticRegression(C=1e6, max_iter=1000).fit(a2[["dip_depth"]].to_numpy(), a2["y"].to_numpy())
    a, b = float(fit.intercept_[0]), float(fit.coef_[0][0])
    assert b > 0, "a shallower dip must mean more risk, as in A2"
    p = a2.assign(prob=1 / (1 + np.exp(-(a + b * a2["dip_depth"]))), variant=VARIANT, train_seed=0)
    p.drop(columns=["dip_depth", "persistence"]).to_csv(EV / f"deep_holdout_predictions{SFX}.csv", index=False)
    runs = pd.read_csv(EV / f"deep_holdout_runs{SOURCE_SFX}.csv", dtype={"fold": str})
    mine = pd.DataFrame([{"sigma_db": 0.0, "seed": 0, "variant": VARIANT, "fold": f, **pooled_metrics(g)} for f, g in p.groupby("fold")])
    pd.concat([runs, mine], ignore_index=True).to_csv(EV / f"deep_holdout_runs{SFX}.csv", index=False)
    print(mine[["fold", "auc_within_w_served", "caught_5_served", "test_n_served"]].round(3).to_string(index=False))
    return a, b


def serving(a: float, b: float):
    cnn = pd.read_csv(SCORES_DIR / "scores.csv")
    facts = pd.read_csv(BLOCK_FACTS).set_index("plot")
    d = cnn[["plot", "route", "route_reasons", "worked_example"]].join(facts["dip_depth"], on="plot")
    auto = d["route"] == "auto"
    assert d.loc[auto, "dip_depth"].notna().all()
    log_odds = a + b * d["dip_depth"]
    d["p"] = 1 / (1 + np.exp(-log_odds))
    middle = d.loc[auto, "dip_depth"].median()
    d["contrib"] = b * (d["dip_depth"] - middle)     # log-odds against a typical block, as the CNN's contributions
    d["risk_share"] = None
    d.loc[auto, "risk_share"] = d.loc[auto, "p"].rank(ascending=False, method="first") / auto.sum()

    narratives, rows = {}, []
    for r in d.itertuples(index=False):
        n = render_narrative({"plot": r.plot, "route": r.route, "route_reasons": r.route_reasons, "p_distress": r.p,
                              "risk_share": r.risk_share, "drivers": [{"feature": "dip_depth", "shap_value": r.contrib}]})
        narratives[r.plot] = n
        rows.append({"plot": r.plot, "p_distress": r.p if r.route == "auto" else None, "risk_level": n["risk_level"],
                     "route": r.route, "route_reasons": r.route_reasons,
                     "driver_1_feature": "dip_depth", "driver_1_shap": r.contrib,
                     "driver_2_feature": None, "driver_2_shap": None, "driver_3_feature": None, "driver_3_shap": None,
                     "worked_example": r.worked_example})
    OUT.mkdir(exist_ok=True)
    pd.DataFrame(rows).to_csv(OUT / "scores.csv", index=False)
    d[["plot", "contrib"]].rename(columns={"contrib": "dip_depth"}).to_csv(OUT / "contributions.csv", index=False)
    (OUT / "narratives.json").write_text(json.dumps(narratives, indent=2, default=str))
    meta = json.loads(CNN_META.read_text())
    keep = {k: meta[k] for k in ("feature_columns", "dropped_obs_quality", "serving_cutoff", "lead_days") if k in meta}
    META.write_text(json.dumps({**keep, "model": VARIANT, "holdout_suffix": SFX, "logistic": {"intercept": a, "slope": b},
                                "note": "Dip-depth rule (A2). No training; the logistic fit only gives a log-odds scale."}, indent=2))
    print(f"wrote {OUT} and {META}; scored {int(auto.sum())}, held back {int((~auto).sum())}")


if __name__ == "__main__":
    serving(*holdout())
