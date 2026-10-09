"""Sub-group check (IR section 3.6), 2026-10-09. No farmer demographics exist,
so groups are geographic (four quadrants of the sampling box, split at the
median latitude / longitude) and structural (whether one field dominates the
250 m box, from Fields of The World polygons). Production model, rolling folds,
un-jittered, test rows the product would score (routing v2).

For each group: test rows, bad-season rate, share declined under the pre-set
"riskiest 5% within each season" policy, share of the group's bad seasons
caught, and within-season AUC. The question is whether any group is declined
out of proportion to its actual bad-season rate, or ranked much worse.

Run from repo root:  .venv/bin/python notebooks/run_fairness.py
Writes data/evaluation/fairness_subgroups.csv.
"""

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

sys.path.insert(0, "src")

from canopy.data.plots import load_mada_candidates
from canopy.evaluation.robustness import FOLDS, PRODUCTION_MODEL, SELECTORS, add_label_history
from canopy.models.dataset import AGRONOMIC_FEATURES, X_y, load_full_table, primary_dataset
from canopy.models.economics import decline_top_within_season

OUT = Path("data/evaluation/fairness_subgroups.csv")


def ftw_dominated(plots) -> dict:
    """True where one FTW field covers >= 50% of the 250 m box (None if no FTW file)."""
    path = Path("data/boundaries/ftw_malaysia.parquet")
    if not path.exists():
        return {}
    import pyarrow.compute as pc
    import pyarrow.parquet as pq
    import shapely
    t = pq.read_table(path, columns=["geometry", "bbox"])
    bb = t["bbox"].combine_chunks()
    m = pc.and_(pc.and_(pc.greater(bb.field("xmax"), plots.lon.min() - .01), pc.less(bb.field("xmin"), plots.lon.max() + .01)),
                pc.and_(pc.greater(bb.field("ymax"), plots.lat.min() - .01), pc.less(bb.field("ymin"), plots.lat.max() + .01)))
    g = shapely.from_wkb(t.filter(m)["geometry"].to_numpy(zero_copy_only=False))
    tree = shapely.STRtree(g)
    out = {}
    for r in plots.itertuples(index=False):
        dx, dy = 125 / 111320 / np.cos(np.radians(r.lat)), 125 / 111320
        sq = shapely.box(r.lon - dx, r.lat - dy, r.lon + dx, r.lat + dy)
        shares = [g[i].intersection(sq).area / sq.area for i in tree.query(sq, predicate="intersects")]
        out[r.name] = max(shares, default=0) >= 0.5
    return out


def main():
    plots = load_mada_candidates()
    d = primary_dataset(load_full_table())
    add_label_history(d, pd.read_csv("data/labels/season_labels.csv"))
    loc = plots.set_index("name")[["lat", "lon"]]
    d = d.join(loc, on="plot")
    lat_mid, lon_mid = loc.lat.median(), loc.lon.median()
    d["region"] = np.where(d.lat >= lat_mid, "north", "south") + "-" + np.where(d.lon >= lon_mid, "east", "west")
    dom = ftw_dominated(plots)
    d["box"] = d["plot"].map(dom).map({True: "one field dominates", False: "mixed fields"}).fillna("unknown")

    preds = []
    for f in FOLDS:
        tr = d[d.window_id <= f.train_through]
        te = d[d.window_id.isin(f.test) & ~d.last2_missed].copy()
        X, y = X_y(tr, AGRONOMIC_FEATURES)
        model = SELECTORS[PRODUCTION_MODEL](X, y, tr["plot"].to_numpy())[0]
        te["p"] = model.predict_proba(X_y(te, AGRONOMIC_FEATURES)[0])[:, 1]
        te["declined"] = ~decline_top_within_season(te["p"].to_numpy(), te["window_id"].to_numpy(), 0.05)
        te["fold"] = f.name
        preds.append(te)
    p = pd.concat(preds)
    rows = []
    for col in ("region", "box"):
        for gname, g in p.groupby(col):
            aucs = [(roc_auc_score(w.label, w.p), w.label.sum()) for _, w in g.groupby("window_id") if 0 < w.label.sum() < len(w)]
            rows.append({"grouping": col, "group": gname, "rows": len(g), "fields": g["plot"].nunique(),
                         "bad_rate": g.label.mean(), "declined_share": g.declined.mean(),
                         "bad_caught": g.loc[g.label == 1, "declined"].mean() if g.label.sum() else np.nan,
                         "within_auc_w": np.average([a for a, _ in aucs], weights=[n for _, n in aucs]) if aucs else np.nan})
    out = pd.DataFrame(rows)
    out["declined_vs_bad_rate"] = out.declined_share / out.bad_rate
    out.to_csv(OUT, index=False)
    print(out.round(3).to_string(index=False))
    print(f"\noverall: bad rate {p.label.mean():.3f}, declined {p.declined.mean():.3f}")


if __name__ == "__main__":
    main()
