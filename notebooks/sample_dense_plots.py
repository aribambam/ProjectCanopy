"""Training-only expansion pool for the deep-learning test (2026-10-11).

Same recipe as the 584 production boxes (250 m box, ESA WorldCover cropland
>= 95%, same MADA bounding box), on a denser ~333 m grid so neighbouring new
boxes never overlap. Any candidate whose box would touch one of the 584
production boxes is dropped, so test boxes never share pixels with training
boxes. If more than N_TARGET qualify, a fixed-seed random subsample is kept.

These boxes are used ONLY for training (and label-free pre-training); every
test row stays on the 584 production boxes' 2024 / 2025 seasons.

Run:  .venv/bin/python notebooks/sample_dense_plots.py
Writes config/plots_mada_dense.csv (names mada_d00001...).
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from canopy.data import sentinel1 as s1
from canopy.data.sampling import CROPLAND_FRACTION_MIN, METERS_PER_DEGREE, batch_cropland_fractions, generate_grid

EXISTING = Path("config/plots_mada.csv")
OUT = Path("config/plots_mada_dense.csv")
SPACING_M = 333
BOX_SIDE_M = 250
N_TARGET = 5000
SEED = 7


def main():
    s1.init()
    existing = pd.read_csv(EXISTING, comment="#")
    grid = generate_grid(spacing_m=SPACING_M)
    ex_lat, ex_lon = existing["lat"].to_numpy(), existing["lon"].to_numpy()
    keep = []
    for lon, lat in grid:
        dy = np.abs(ex_lat - lat) * METERS_PER_DEGREE
        dx = np.abs(ex_lon - lon) * METERS_PER_DEGREE * np.cos(np.radians(lat))
        if not ((dx < BOX_SIDE_M) & (dy < BOX_SIDE_M)).any():      # boxes would overlap
            keep.append((lon, lat))
    print(f"grid {len(grid)}, not touching a production box {len(keep)}")
    fractions = batch_cropland_fractions(keep, log=lambda *_: None)
    qualifying = [(lon, lat, f) for (lon, lat), f in zip(keep, fractions) if f >= CROPLAND_FRACTION_MIN]
    print(f"qualifying (cropland >= {CROPLAND_FRACTION_MIN:.0%}): {len(qualifying)}")
    rng = np.random.default_rng(SEED)
    if len(qualifying) > N_TARGET:
        qualifying = [qualifying[i] for i in sorted(rng.choice(len(qualifying), N_TARGET, replace=False))]
    rows = [{"name": f"mada_d{i:05d}", "lat": lat, "lon": lon, "role": "paddy_candidate_train_only",
             "note": f"dense grid {SPACING_M} m (2026-10-11); WorldCover cropland {f:.1%}"}
            for i, (lon, lat, f) in enumerate(qualifying, start=1)]
    header = ("# config/plots_mada_dense.csv -- training-only expansion pool for the deep-learning test (2026-10-11).\n"
              f"# ~{SPACING_M} m grid over the Task 5 MADA bounding box, WorldCover cropland >= 95% per 250 m box,\n"
              "# boxes touching any config/plots_mada.csv box removed; fixed-seed subsample. NEVER used as test rows.\n")
    OUT.write_text(header + pd.DataFrame(rows).to_csv(index=False))
    print(f"wrote {len(rows)} boxes to {OUT}")


if __name__ == "__main__":
    main()
