"""Robustness suite: every variant, one un-jittered run plus N jittered runs,
evaluated on both rolling folds. See canopy.evaluation.robustness.

Run (from repo root):
  .venv/bin/python notebooks/run_robustness.py --tag baseline \
      --variant baseline=data/timeseries [--variant masked=/path/to/timeseries ...] \
      [--runs 20] [--sigma 0.15] [--workers 6]

Writes data/evaluation/robustness_<tag>_runs.csv (one row per run x fold)
and data/evaluation/robustness_<tag>_summary.csv.

Sigma: 0.15 dB is a perturbation of the size a modest preprocessing change
produces (the road mask moved readings by 0.13 dB on average). It is a
stress test of the pipeline's stability, not an estimate of Sentinel-1's
measurement error.

Before any jittered run, the un-jittered baseline must reproduce the Task 7
headline (fold 2025, AUC 0.7075 / PR-AUC 0.3695 in data/models/metrics.json)
when the variant's series are the project's own data/timeseries -- the
harness checks itself before it is trusted.
"""

import argparse
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from canopy.evaluation.robustness import run_one, summarise

OUT_DIR = Path("data/evaluation")
METRICS_PATH = Path("data/models/metrics.json")
SELF_CHECK_TOL = 1e-6


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", required=True)
    ap.add_argument("--variant", action="append", required=True, help="name=timeseries_dir")
    ap.add_argument("--runs", type=int, default=20)
    ap.add_argument("--sigma", type=float, default=0.15)
    ap.add_argument("--workers", type=int, default=6)
    args = ap.parse_args()
    variants = dict(v.split("=", 1) for v in args.variant)

    jobs = []
    for name, ts_dir in variants.items():
        jobs.append((name, ts_dir, 0.0, 0))
        jobs += [(name, ts_dir, args.sigma, seed) for seed in range(1, args.runs + 1)]

    rows = []
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        for i, result in enumerate(pool.map(run_one, *zip(*jobs)), 1):
            rows += result
            print(f"  {i}/{len(jobs)} runs done", flush=True)
    df = pd.DataFrame(rows)

    own = [n for n, d in variants.items() if Path(d).resolve() == Path("data/timeseries").resolve()]
    if own and METRICS_PATH.exists():
        rec = json.loads(METRICS_PATH.read_text())["ablation_2_exclude_obs_quality"]["test_metrics"]
        det = df[(df.variant == own[0]) & (df.sigma_db == 0) & (df.fold == "2025")].iloc[0]
        ok = abs(det.auc - rec["auc_roc"]) < SELF_CHECK_TOL and abs(det.pr_auc - rec["pr_auc"]) < SELF_CHECK_TOL
        print(f"self-check vs metrics.json: {'PASS' if ok else 'FAIL'} "
              f"(AUC {det.auc:.4f} vs {rec['auc_roc']:.4f}, PR-AUC {det.pr_auc:.4f} vs {rec['pr_auc']:.4f})")
        if not ok:
            raise SystemExit("harness does not reproduce the recorded headline; results not trusted")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUT_DIR / f"robustness_{args.tag}_runs.csv", index=False)
    summary = summarise(df)
    summary.to_csv(OUT_DIR / f"robustness_{args.tag}_summary.csv", index=False)
    with pd.option_context("display.width", 200, "display.max_columns", 20, "display.precision", 3):
        print(summary.to_string(index=False))
    shifted = df[df.window_shifts != ""]
    if len(shifted):
        print(f"\n{shifted.seed.nunique()} runs had window start shifts (aligned to reference slots), e.g. "
              f"{shifted.window_shifts.iloc[0]}")


if __name__ == "__main__":
    main()
