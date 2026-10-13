"""Rank and explanation stability test (IR section 3.6). See
canopy.evaluation.rank_stability for what is measured and why.

Run (from repo root):  .venv/bin/python notebooks/run_rank_stability.py [--runs 20] [--workers 6]
       --cnn  measures the served CNN (since 2026-10-12; outputs get a _cnn suffix)

Writes data/evaluation/rank_stability_{summary.json, fields_<source>.csv, tests.csv}.
Self-check first: the un-disturbed run must reproduce the served scores in
data/scores/scores.csv.
"""

import argparse
import json
import sys
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from canopy.evaluation.robustness import PRODUCTION_MODEL
from canopy.evaluation.rank_stability import SCORES_PATH, one_run, one_run_cnn, summarise_tests, summarise_today

OUT_DIR = Path("data/evaluation")
SELF_CHECK_TOL = 1e-6
SELF_CHECK_TOL_CNN = 1e-5     # float32 network


def _self_check(base) -> float:
    served = pd.read_csv(SCORES_PATH).set_index("plot")["p_distress"].dropna()
    return float((base["scored"]["p_distress"] - served.reindex(base["scored"].index)).abs().max())


def main_cnn(args):
    """All runs in one pool, the un-disturbed one first; stops if it does not
    reproduce the served scores."""
    sfx = f"_{args.tag or 'cnn'}"
    jobs = [("none", 0)] + [(s, seed) for s in ("jitter", "bootstrap") for seed in range(1, args.runs + 1)]
    results, base = [], None
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        futs = {pool.submit(one_run_cnn, s, seed): (s, seed) for s, seed in jobs}
        for fut in as_completed(futs):
            r = fut.result()
            print(f"  done {futs[fut]}", flush=True)
            if r["source"] == "none":
                base = r
                diff = _self_check(base)
                print(f"self-check vs scores.csv: max score difference {diff:.2e} -> "
                      f"{'PASS' if diff < SELF_CHECK_TOL_CNN else 'FAIL'}", flush=True)
                if not diff < SELF_CHECK_TOL_CNN:
                    for f in futs:
                        f.cancel()
                    raise SystemExit("un-disturbed CNN run does not reproduce the served scores; results not trusted")
            else:
                results.append(r)
    write_outputs(base, results, sfx)


def write_outputs(base, results, sfx):
    out = {}
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    pd.to_pickle({"base": base, "runs": results}, OUT_DIR / f"rank_stability_raw{sfx}.pkl")
    for source in ("jitter", "bootstrap"):
        runs = sorted([r for r in results if r["source"] == source], key=lambda r: r["seed"])
        summary, fields = summarise_today(base, runs)
        out[source] = summary
        fields.to_csv(OUT_DIR / f"rank_stability_fields_{source}{sfx}.csv")
    tests = summarise_tests(base, sorted([r for r in results if r["source"] == "jitter"], key=lambda r: r["seed"]))
    tests.to_csv(OUT_DIR / f"rank_stability_tests{sfx}.csv", index=False)
    out["tests"] = tests.to_dict(orient="records")
    (OUT_DIR / f"rank_stability_summary{sfx}.json").write_text(json.dumps(out, indent=2, default=float))
    print(json.dumps({k: out[k] for k in ("jitter", "bootstrap")}, indent=2))
    with pd.option_context("display.width", 200, "display.precision", 3):
        print(tests.to_string(index=False))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=20)
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--drop", default="", help="f1+f2: features removed (candidate model; skips the self-check)")
    ap.add_argument("--tag", default="")
    ap.add_argument("--model", default=PRODUCTION_MODEL, help="model family (default: production)")
    ap.add_argument("--cnn", action="store_true", help="measure the served CNN")
    args = ap.parse_args()
    if args.cnn:
        return main_cnn(args)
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
