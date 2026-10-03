"""List the qualifying MADA candidates NOT in the 300-plot pool (Task 5 sampled
300 of the 584 grid points that pass the WorldCover cropland filter).

Recomputes the same grid and cropland fractions as sample_mada_plots.py,
checks every existing plot is among the qualifying points (so the filter
reproduces), and writes the remainder to config/plots_mada_extra.csv with
names continuing from mada_0301. Existing names are never changed.

History: run on 2026-10-03, its 284 plots were then merged into
config/plots_mada.csv (now 584 plots), so a re-run finds nothing to add.

Run:  .venv/bin/python notebooks/sample_extra_plots.py
"""

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from canopy.data import sentinel1 as s1
from canopy.data.sampling import CROPLAND_FRACTION_MIN, batch_cropland_fractions, generate_grid

EXISTING = Path("config/plots_mada.csv")
OUT = Path("config/plots_mada_extra.csv")
MATCH_DEG = 1e-6


def main():
    s1.init()
    existing = pd.read_csv(EXISTING, comment="#")
    grid = generate_grid()
    fractions = batch_cropland_fractions(grid)
    qualifying = [(lon, lat, f) for (lon, lat), f in zip(grid, fractions) if f >= CROPLAND_FRACTION_MIN]
    print(f"grid {len(grid)}, qualifying {len(qualifying)}")

    def is_existing(lon, lat):
        return ((existing["lon"] - lon).abs() < MATCH_DEG).any() and \
               (((existing["lon"] - lon).abs() < MATCH_DEG) & ((existing["lat"] - lat).abs() < MATCH_DEG)).any()

    found = sum(is_existing(lon, lat) for lon, lat, _ in qualifying)
    if found != len(existing):
        raise SystemExit(f"only {found} of {len(existing)} existing plots are among the qualifying points; "
                         "the filter no longer reproduces Task 5 -- not writing extras")
    extra = sorted([(lon, lat, f) for lon, lat, f in qualifying if not is_existing(lon, lat)], key=lambda t: (t[1], t[0]))
    if not extra:
        print(f"all {found} existing plots reproduced; every qualifying candidate is already in the pool")
        return
    start = len(existing) + 1
    rows = [{"name": f"mada_{i:04d}", "lat": lat, "lon": lon, "role": "paddy_candidate",
             "note": f"auto-sampled (expansion 2026-10-03); WorldCover cropland {f:.1%}"}
            for i, (lon, lat, f) in enumerate(extra, start=start)]
    header = ("# config/plots_mada_extra.csv -- the qualifying MADA grid candidates NOT sampled into\n"
              "# config/plots_mada.csv (same ~1 km grid and WorldCover cropland >= 95% filter as Task 5).\n"
              "# Expansion pool (2026-10-03). Unverified candidates -- role=paddy_candidate.\n")
    OUT.write_text(header + pd.DataFrame(rows).to_csv(index=False))
    print(f"all {found} existing plots reproduced; wrote {len(rows)} extra plots to {OUT} "
          f"({rows[0]['name']}..{rows[-1]['name']})")


if __name__ == "__main__":
    main()
