"""Sentinel-1 for the training-only dense pool (config/plots_mada_dense.csv),
same span and averaging as data/timeseries (250 m box, mean of dB, both
orbits, 2021-01-01 .. 2026-06-29). Cached per box in data/timeseries_dense/;
re-run to resume. Earth Engine refuses work past a per-project concurrency
limit, so each call waits and retries on that error.

Run:  .venv/bin/python notebooks/extract_dense.py PART NPARTS
"""

import sys
import time
from pathlib import Path

import ee
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from canopy.data import bulk_extraction, sentinel1 as s1

START, END = "2021-01-01", "2026-06-29"
OUT = Path("data/timeseries_dense")
_reduce = bulk_extraction._reduce_batch


def _reduce_retry(*a, **k):
    for attempt in range(10):
        try:
            return _reduce(*a, **k)
        except ee.EEException as e:
            if ("concurrent" not in str(e) and "429" not in str(e)) or attempt == 9:
                raise
            time.sleep(15 * (attempt + 1))


bulk_extraction._reduce_batch = _reduce_retry

if __name__ == "__main__":
    part, nparts = int(sys.argv[1]), int(sys.argv[2])
    s1.init()
    plots = pd.read_csv("config/plots_mada_dense.csv", comment="#")
    bulk_extraction.extract_plots_bulk(plots.iloc[part::nparts].reset_index(drop=True), START, END, out_dir=OUT)
