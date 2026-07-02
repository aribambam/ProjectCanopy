"""Bulk Sentinel-1 extraction for the ~300 MADA candidate plots (Task 5, 5b).
Resumable: re-running skips plots already cached in data/timeseries/ at all
(existence-only check) — for a plot whose cache exists but starts later
than START (e.g. pre-Task-6b-extension), use
canopy.data.bulk_extraction.extend_plots_backward instead, which is
date-aware. This script is for genuinely new plots only.

Run:  .venv/bin/python notebooks/run_bulk_extraction.py
"""

import sys
import time
from datetime import date
from pathlib import Path

sys.path.insert(0, "src")

from canopy.data import sentinel1 as s1
from canopy.data.bulk_extraction import extract_plots_bulk
from canopy.data.plots import load_mada_candidates

START = "2021-01-01"  # extended from 2024-01-01, Task 6b
END = date.today().isoformat()
TIMESERIES_DIR = Path("data/timeseries")


def main():
    s1.init()
    plots = load_mada_candidates()
    t0 = time.time()
    written = extract_plots_bulk(plots, START, END, out_dir=TIMESERIES_DIR)
    elapsed = time.time() - t0
    print(f"\nwrote {len(written)} plot files this run in {elapsed:.1f}s ({elapsed / 60:.2f} min)")


if __name__ == "__main__":
    main()
