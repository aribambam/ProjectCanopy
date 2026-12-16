import sys
sys.path.insert(0, "src")
import pandas as pd
from canopy.evaluation import robustness as R
from canopy.evaluation import serving_consistent as SC

t = R.variant_tables(R.Variant("served", "data/timeseries"), 0.0, 0)
_, _, _, _, lab = SC.dense_with_labels(t, 0.0, 0)
lab = lab[pd.to_datetime(lab["window_start"]) < pd.Timestamp("2026-01-01")].copy()
lab["window_id"] = lab["window_id"].map(lambda w: t.mapping.get(w, w))
out = lab[["plot", "window_id", "window_start", "window_end", "label"]]
out.to_csv("data/mobile/holdout_past_labels.csv", index=False)
print(f"{len(out)} labels, {out['plot'].nunique()} boxes, windows {sorted(out['window_id'].unique())}")
