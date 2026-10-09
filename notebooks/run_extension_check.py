"""Archive-extension check (2026-10-09): does radar history back to 2017 help?

Needs data/timeseries_2017 (see notebooks/extend_archive.py). Four variants, 20 jittered runs each:
production; longer history with today's labels; full extension on its own labels; full extension
graded on today's answer key. Writes data/evaluation/robustness_extension_{runs,summary}.csv.
Run from repo root:  .venv/bin/python notebooks/run_extension_check.py
"""
import sys; sys.path.insert(0, "src")
from concurrent.futures import ProcessPoolExecutor
import pandas as pd
from canopy.evaluation.robustness import Variant, run_variant, summarise
FIX = Variant("ext_history_fixedlabels", "data/timeseries_2017", label_ts="data/timeseries")
V = [Variant("production", "data/timeseries"),
     FIX,
     Variant("ext_full_ownlabels", "data/timeseries_2017", archive_start="2017-01-01"),
     Variant("ext_full_gradedtoday", "data/timeseries_2017", archive_start="2017-01-01", test_variant=FIX)]
jobs = [(v, s, seed) for v in V for s, seed in [(0.0, 0)] + [(0.15, k) for k in range(1, 21)]]
if __name__ == "__main__":
    rows = []
    with ProcessPoolExecutor(max_workers=6) as pool:
        for i, r in enumerate(pool.map(run_variant, *zip(*jobs)), 1):
            rows += r; print(i, "/", len(jobs), flush=True)
    df = pd.DataFrame(rows); df.to_csv("data/evaluation/robustness_extension_runs.csv", index=False)
    summarise(df).to_csv("data/evaluation/robustness_extension_summary.csv", index=False)
