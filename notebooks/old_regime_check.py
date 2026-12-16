import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

from canopy.data.plots import load_mada_candidates
from canopy.evaluation import robustness as R
from canopy.models.dataset import EXCLUDED_WINDOW

MEAS = ("peak_amplitude_mean_db", "growth_rate_mean_db_per_day")
LOG = []


def log(*m):
    s = " ".join(str(x) for x in m)
    print(s, flush=True)
    LOG.append(s)


def auc_low_is_risky(g, col, kind):
    """AUC of -measurement for bad seasons of `kind` against normal seasons."""
    normal = g["criteria_flags"] == "none"
    bad = (g["label"] == 1) if kind == "all" else (g["criteria_flags"] == kind)
    m = normal | bad
    y, x = bad[m].astype(int), -g.loc[m, col]
    return (roc_auc_score(y, x) if 5 <= y.sum() < len(y) else np.nan), int(y.sum())


def per_window(tab, era_label, extra=None):
    rows = []
    for w, g in tab.groupby("window_id"):
        r = {"archive": era_label, "window": w, "rows": len(g), "bad": int(g["label"].sum()),
             "bad_rate": g["label"].mean(), "missed": int((g["criteria_flags"] == "missed_season").sum()),
             "weak": int((g["criteria_flags"] == "amplitude_shortfall").sum()),
             "history_years": g["observed_years"].median(), "seasons_before": g["n_canonical_events"].median()}
        for col in MEAS:
            for kind in ("all", "missed_season", "amplitude_shortfall"):
                r[f"{col}|{kind}"], _ = auc_low_is_risky(g, col, kind)
        if extra:
            r.update(extra(g))
        rows.append(r)
    return pd.DataFrame(rows)


def main():
    ext = R.variant_tables(R.Variant("ext_full_ownlabels", "data/timeseries_2017", archive_start="2017-01-01"), 0.0, 0)
    prod = R.variant_tables(R.Variant("production", "data/timeseries"), 0.0, 0)
    reg = load_mada_candidates().set_index("name")["lat"]
    north = reg > reg.median()
    log("label kinds:", ext.standard["criteria_flags"].value_counts().to_dict())

    def halves(g):
        out = {}
        for half, mask in (("north", g["plot"].map(north)), ("south", ~g["plot"].map(north))):
            for col in MEAS:
                out[f"{col}|{half}"], _ = auc_low_is_risky(g[mask.to_numpy()], col, "all")
        return out

    e = per_window(ext.standard[ext.standard["window_id"] != EXCLUDED_WINDOW], "2017 extension", halves)
    p = per_window(prod.standard[prod.standard["window_id"] != EXCLUDED_WINDOW], "production (from 2021)", halves)
    out = pd.concat([e, p], ignore_index=True)
    out.to_csv("data/evaluation/old_regime_check.csv", index=False)

    pd.set_option("display.width", 250)
    show = ["archive", "window", "rows", "bad", "missed", "weak", "history_years"]
    for col in MEAS:
        log(f"\n=== {col}: AUC with lower = riskier (above 0.5 = the 2021-onwards direction) ===")
        cols = show + [f"{col}|all", f"{col}|missed_season", f"{col}|amplitude_shortfall", f"{col}|north", f"{col}|south"]
        log(out[cols].round(3).to_string(index=False))

    # window spacing (timing of the regional seasons)
    w = sorted(set(ext.standard["window_id"]))
    gaps = np.diff(pd.to_datetime(w)).astype("timedelta64[D]").astype(int)
    log("\nregional windows and days between their starts:", list(zip(w[1:], gaps.tolist())))
    (Path("data/evaluation") / "old_regime_check.log").write_text("\n".join(LOG) + "\n")


if __name__ == "__main__":
    main()
