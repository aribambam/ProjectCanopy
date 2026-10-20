"""Quick stability check for the plot layer (2026-10-16).

Refits the field CNN under radar noise (0.15 dB, seeds 1-3: the jittered
tables the field-level test built) and re-scores today's plots, then compares
with the served plot scores (data/scores/field_scores.csv). Network seeds are
fixed, as in the square-level stability test. Measures, over plots scored in
both runs:
  - top-5% overlap: share of the served riskiest-5% plots still in a refit's top 5%;
  - order within a box: share of same-box plot pairs a refit puts in the same order;
  - same riskiest plot: share of boxes (>= 2 scored plots) whose #1 plot is unchanged;
  - Spearman over all plots.

Run:  .venv/bin/python notebooks/field_layer_stability.py [--workers 2]
"""

import argparse
import itertools
import json
import sys
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import numpy as np
import pandas as pd

from canopy.evaluation.fields import EVAL_SUFFIX  # noqa: E402

OUT = Path("data/evaluation")
SEEDS = (1, 2, 3)
SIGMA = 0.15
TOP = 0.05


def one(seed: int) -> Path:
    from canopy.reports.field_scoring import fit_field_cnn, score_fields
    from canopy.reports.scoring import SCORES_DIR
    path = OUT / f"field_layer_stability_seed{seed}{EVAL_SUFFIX}.csv"
    if path.exists():
        return path
    quiet = lambda *_: None
    ens, meta = fit_field_cnn(log=quiet, sigma=SIGMA, seed=seed, save=False)
    out = score_fields(pd.read_csv(SCORES_DIR / "scores.csv"), ens, meta, log=quiet, sigma=SIGMA, seed=seed, write=False)
    out.to_csv(path, index=False)
    return path


def compare(base: pd.DataFrame, run: pd.DataFrame) -> dict:
    b = base[base["route"] == "auto"].set_index("field")
    r = run[run["route"] == "auto"].set_index("field")
    both = b.index.intersection(r.index)
    b, r = b.loc[both], r.loc[both]
    k = max(1, round(TOP * len(both)))
    top_b = set(b["p_distress"].nlargest(k).index)
    top_r = set(r["p_distress"].nlargest(k).index)
    same, pairs, first_same, boxes = 0, 0, 0, 0
    for box, g in b.groupby("box"):
        if len(g) < 2:
            continue
        boxes += 1
        pb, pr = g["p_distress"], r.loc[g.index, "p_distress"]
        first_same += pb.idxmax() == pr.idxmax()
        for i, j in itertools.combinations(g.index, 2):
            pairs += 1
            same += np.sign(pb[i] - pb[j]) == np.sign(pr[i] - pr[j])
    return {"plots": int(len(both)), "top5_size": k, "top5_overlap": len(top_b & top_r) / k,
            "pairs_same_order": same / pairs, "pairs": pairs,
            "riskiest_plot_same": first_same / boxes, "boxes": boxes,
            "spearman": float(b["p_distress"].rank().corr(r["p_distress"].rank()))}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=2)
    a = ap.parse_args()
    with ProcessPoolExecutor(a.workers) as pool:
        futs = {pool.submit(one, s): s for s in SEEDS}
        for f in as_completed(futs):
            print(f"  done seed {futs[f]}: {f.result()}", flush=True)
    base = pd.read_csv("data/scores/field_scores.csv")
    rows = [{"seed": s, **compare(base, pd.read_csv(OUT / f"field_layer_stability_seed{s}{EVAL_SUFFIX}.csv"))} for s in SEEDS]
    df = pd.DataFrame(rows)
    df.to_csv(OUT / f"field_layer_stability{EVAL_SUFFIX}.csv", index=False)
    print(df.round(3).to_string(index=False))
    # chance levels: random top-5% overlap = 5%; random pair order = 50%
    print(json.dumps({"chance_top5_overlap": TOP, "chance_pairs_same_order": 0.5}))


if __name__ == "__main__":
    main()
