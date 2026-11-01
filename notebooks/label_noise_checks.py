"""Does the field-level result survive doubt about the "missed season" labels? (2026-10-27)

Why: the visual audit (visual_label_audit.py, execution notes 2026-10-26) could not settle
whether radar "missed season" labels are right, and missed season is 3.5x more common on the
smallest quarter of plots than the largest. If those labels are partly radar errors on small
plots, the field model could be scoring "small plot" rather than distress.

Uses the existing test predictions (no refit): data/evaluation/field_level_predictions_s2outlines.csv
joined to the area scores exactly as field_level_test.py analyse does.

Checks, reading fixed before running:
  1. Weak-harvest only: drop "missed season" rows; bad = weak harvest, against normal seasons.
     Holds if the paired tile-bootstrap 95% interval of field minus area AUC is above 0 in
     both test years (same rule as the main test).
  2. Within plot size: split test field-seasons into size quarters (all labels). Holds if the
     field model's AUC beats the area score's in every quarter in both years (point estimates;
     intervals reported).
  Also reported: plot size alone as a score (smaller = riskier), on all labels and weak-only,
  as the yardstick for "is it just size".
The un-jittered run is the main one; jittered runs give the AUC ranges.

Run:  python notebooks/label_noise_checks.py
Out:  data/evaluation/label_noise_checks_s2outlines.csv
"""

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
import field_level_test as T  # noqa: E402

OUT = Path(f"data/evaluation/label_noise_checks{T.EVAL_SUFFIX}.csv")


def _auc(g, col):
    return T._wauc(g["y"].to_numpy(), g[col].to_numpy(), g["window_id"].to_numpy())


def _diff(g):
    return _auc(g, "prob_field") - _auc(g, "prob_area")


def main():
    rows, _ = T.test_rows()
    fields = json.loads((T.OUT / "fields.json").read_text())
    rows["area_ha"] = rows["field"].map(lambda k: fields[k]["area_ha"])
    rows["prob_small"] = -rows["area_ha"]
    det = rows[rows["sigma_db"] == 0]
    edges = det["area_ha"].quantile([0.25, 0.5, 0.75]).to_numpy()
    rows["size_q"] = np.searchsorted(edges, rows["area_ha"].to_numpy(), side="right") + 1

    subsets = [("all labels", lambda d: d), ("weak harvest only", lambda d: d[d["flag"] != "missed_season"])]
    subsets += [(f"size Q{q} (all labels)", lambda d, q=q: d[d["size_q"] == q]) for q in (1, 2, 3, 4)]
    out = []
    for name, sel in subsets:
        for fold in sorted(rows["fold"].unique()):
            sub = sel(rows[rows["fold"] == fold])
            jit = pd.DataFrame([{"f": _auc(g, "prob_field"), "a": _auc(g, "prob_area")}
                                for _, g in sub.groupby(["sigma_db", "seed"])])
            g0 = sub[sub["sigma_db"] == 0].reset_index(drop=True)
            lo, hi, share, _ = T._tile_boot(g0, _diff)
            out.append({"subset": name, "fold": fold, "rows": len(g0), "bad": int(g0["y"].sum()),
                        "area_ha_median": round(float(g0["area_ha"].median()), 2),
                        "auc_field_min": jit["f"].min(), "auc_field_max": jit["f"].max(),
                        "auc_area_min": jit["a"].min(), "auc_area_max": jit["a"].max(),
                        "auc_size_only": _auc(g0, "prob_small"),
                        "diff": _diff(g0), "diff_lo": lo, "diff_hi": hi, "share_above_0": share})
            print(out[-1]["subset"], fold, "done", flush=True)
    res = pd.DataFrame(out)
    res.to_csv(OUT, index=False)
    with pd.option_context("display.width", 250, "display.max_columns", 30, "display.float_format", "{:.3f}".format):
        print(res.to_string(index=False))
    w = res[res["subset"] == "weak harvest only"]
    q = res[res["subset"].str.startswith("size Q")]
    print("\nCHECK 1 (weak harvest only, interval above 0 both years):",
          "HOLDS" if (w["diff_lo"] > 0).all() else "DOES NOT HOLD")
    print("CHECK 2 (field beats area in every size quarter, both years):",
          "HOLDS" if (q["diff"] > 0).all() else "DOES NOT HOLD")


if __name__ == "__main__":
    main()
