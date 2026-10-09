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

from canopy.evaluation.robustness import (ORIGINAL_RULE, PRODUCTION_MODEL, GreyZone, LabelRule, Variant,
                                          run_variant, summarise)

OUT_DIR = Path("data/evaluation")
METRICS_PATH = Path("data/models/metrics.json")
SELF_CHECK_TOL = 1e-6


def parse_variant(spec: str) -> Variant:
    name, rest = spec.split("=", 1)
    parts = rest.split(",")
    opts = dict(p.split("=", 1) if "=" in p else (p, True) for p in parts[1:])
    if opts.get("original"):
        rule = ORIGINAL_RULE
    else:
        rule = LabelRule(max_season_days=int(opts.get("maxdays", LabelRule().max_season_days)),
                         exclude_flooded_overlong=not opts.get("keepoverlong"))
    return Variant(name=name, feature_ts=parts[0], label_ts=opts.get("labels"),
                   grey=GreyZone() if opts.get("grey") else None, rule=rule, model=opts.get("model", PRODUCTION_MODEL),
                   archive_start=opts.get("archive", Variant.archive_start),
                   drop_features=tuple(opts["drop"].split("+")) if opts.get("drop") else (),
                   add_features=tuple(opts["add"].split("+")) if opts.get("add") else ())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", required=True)
    ap.add_argument("--variant", action="append", required=True,
                    help="name=features_dir[,labels=labels_dir][,grey][,original][,maxdays=N][,keepoverlong] -- "
                         "labels_dir fixes the answer key; grey = training-time label grey zone; original = "
                         "pre-2026-10-03 label rule (200-day cap, overlong flooded windows called missed); "
                         "maxdays / keepoverlong tweak the production rule; model=xgb|logreg|xgb_fixed|logreg_fixed picks the model; drop=f1+f2 removes features; archive=YYYY-MM-DD first day of the series (extended archives); add=f1+f2 adds training-table columns")
    ap.add_argument("--runs", type=int, default=20)
    ap.add_argument("--sigma", type=float, default=0.15)
    ap.add_argument("--workers", type=int, default=6)
    args = ap.parse_args()
    variants = [parse_variant(v) for v in args.variant]

    jobs = []
    for v in variants:
        jobs.append((v, 0.0, 0))
        jobs += [(v, args.sigma, seed) for seed in range(1, args.runs + 1)]

    rows = []
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        for i, result in enumerate(pool.map(run_variant, *zip(*jobs)), 1):
            rows += result
            print(f"  {i}/{len(jobs)} runs done", flush=True)
    df = pd.DataFrame(rows)

    own = [v.name for v in variants if v.grey is None and v.rule == LabelRule() and v.model == PRODUCTION_MODEL and not v.drop_features and not v.add_features
           and v.label_ts in (None, v.feature_ts)
           and Path(v.feature_ts).resolve() == Path("data/timeseries").resolve()]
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
