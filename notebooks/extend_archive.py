"""Extend cached radar series backward into a SEPARATE directory, so the
production series stay untouched until the extension is judged by the
robustness harness.

Run:  .venv/bin/python notebooks/extend_archive.py --start 2017-01-01 --dir data/timeseries_2017
(copy data/timeseries/mada_*.parquet into --dir first).
"""

import argparse
import sys
import time

sys.path.insert(0, "src")

from canopy.data import sentinel1 as s1
from canopy.data.bulk_extraction import extend_plots_backward
from canopy.data.plots import load_mada_candidates


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", required=True)
    ap.add_argument("--dir", required=True)
    a = ap.parse_args()
    s1.init()
    t0 = time.time()
    written = extend_plots_backward(load_mada_candidates(), a.start, out_dir=a.dir)
    print(f"extended {len(written)} plots in {(time.time() - t0) / 60:.1f} min")


if __name__ == "__main__":
    main()
