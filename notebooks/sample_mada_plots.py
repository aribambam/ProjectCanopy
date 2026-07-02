"""Regenerate config/plots_mada.csv — ~300 auto-sampled MADA candidate
plots (Task 5, 5a). Rarely needs re-running: the seed is fixed, so this
is only for reproducing or extending the pool, not routine use.

Run:  .venv/bin/python notebooks/sample_mada_plots.py
"""

import io
import sys

sys.path.insert(0, "src")

from canopy.data import sentinel1 as s1
from canopy.data.sampling import sample_plots

N_TARGET = 300
SEED = 42
OUT_PATH = "config/plots_mada.csv"

HEADER = (
    "# config/plots_mada.csv -- auto-sampled MADA rice-bowl candidate plots (Task 5).\n"
    "# Methodology: ~1km grid over lat[5.95,6.45] x lon[100.18,100.52] (2128 candidates),\n"
    "# ESA WorldCover cropland (class 40) fraction >= 0.95 within each 250m plot box\n"
    "# (server-side batched reduceRegions, not per-point getInfo), then a fixed-seed\n"
    f"# random subsample down to {N_TARGET}. seed={SEED} (Python random.Random({SEED}).sample).\n"
    "# Regenerate via this script (canopy.data.sampling.sample_plots).\n"
    "# Unverified candidates -- role=paddy_candidate. Never merge with config/plots.csv\n"
    "# (the 7 hand-picked/verified plots).\n"
)


def main():
    s1.init()
    df = sample_plots(n_target=N_TARGET, seed=SEED)

    buf = io.StringIO()
    df.to_csv(buf, index=False)
    with open(OUT_PATH, "w") as f:
        f.write(HEADER)
        f.write(buf.getvalue())
    print(f"wrote {OUT_PATH} ({len(df)} plots)")


if __name__ == "__main__":
    main()
