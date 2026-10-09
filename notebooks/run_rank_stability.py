"""Rank and explanation stability test (IR section 3.6). See
canopy.evaluation.rank_stability for what is measured and why.

Run (from repo root):  .venv/bin/python notebooks/run_rank_stability.py [--runs 20] [--workers 6]

Writes data/evaluation/rank_stability_{summary.json, fields_<source>.csv, tests.csv}.
Self-check first: the un-disturbed run must reproduce the served scores in
data/scores/scores.csv.
"""

import argparse
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from canopy.evaluation.robustness import PRODUCTION_MODEL
from canopy.evaluation.rank_stability import SCORES_PATH, one_run, summarise_tests, summarise_today

OUT_DIR = Path("data/evaluation")
SELF_CHECK_TOL = 1e-6


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=20)
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--drop", default="", help="f1+f2: features removed (candidate model; skips the self-check)")
    ap.add_argument("--tag", default="")
    ap.add_argument("--model", default=PRODUCTION_MODEL, help="model family (default: production)")
    args = ap.parse_args()
    drop = tuple(args.drop.split("+")) if args.drop else ()
    sfx = f"_{args.tag}" if args.tag else ""

    base = one_run("none", 0, drop_features=drop, model=args.model)
    served = pd.read_csv(SCORES_PATH).set_index("plot")["p_distress"].dropna()
    diff = (base["scored"]["p_distress"] - served.reindex(base["scored"].index)).abs().max()
    print(f"self-check vs scores.csv: max score difference {diff:.2e} -> {'PASS' if diff < SELF_CHECK_TOL else 'FAIL'}")
    if not drop and args.model == PRODUCTION_MODEL and not diff < SELF_CHECK_TOL:
        raise SystemExit("un-disturbed run does not reproduce the served scores; results not trusted")

    jobs = [(s, seed) for s in ("jitter", "bootstrap") for seed in range(1, args.runs + 1)]
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        results = list(pool.map(one_run, *zip(*jobs), ["data/timeseries"] * len(jobs), [drop] * len(jobs),
                                  [args.model] * len(jobs)))
    out = {}
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    pd.to_pickle({"base": base, "runs": results}, OUT_DIR / f"rank_stability_raw{sfx}.pkl")
    for source in ("jitter", "bootstrap"):
        runs = [r for r in results if r["source"] == source]
        summary, fields = summarise_today(base, runs)
        out[source] = summary
        fields.to_csv(OUT_DIR / f"rank_stability_fields_{source}{sfx}.csv")
    tests = summarise_tests(base, [r for r in results if r["source"] == "jitter"])
    tests.to_csv(OUT_DIR / f"rank_stability_tests{sfx}.csv", index=False)
    out["tests"] = tests.to_dict(orient="records")
    (OUT_DIR / f"rank_stability_summary{sfx}.json").write_text(json.dumps(out, indent=2, default=float))
    print(json.dumps({k: out[k] for k in ("jitter", "bootstrap")}, indent=2))
    with pd.option_context("display.width", 200, "display.precision", 3):
        print(tests.to_string(index=False))


if __name__ == "__main__":
    main()
