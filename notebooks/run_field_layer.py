"""Field layer under the square score (2026-10-16): scores every plot outline
inside a production square with the field CNN (Sentinel-2 outlines since
2026-10-20; CANOPY_FIELD_SET in canopy.evaluation.fields).

The square score from run_layer9.py stays the headline and the only input to
the decision; run that first. See canopy.reports.field_scoring.

Run:  .venv/bin/python notebooks/run_field_layer.py [--refit]
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pandas as pd

from canopy.reports.field_scoring import FIELD_CNN_PATH, fit_field_cnn, load_field_cnn, score_fields
from canopy.reports.scoring import SCORES_DIR


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--refit", action="store_true", help="retrain the field CNN")
    args = ap.parse_args()
    squares = pd.read_csv(SCORES_DIR / "scores.csv")
    if args.refit or not FIELD_CNN_PATH.exists():
        ens, meta = fit_field_cnn()
    else:
        ens, meta = load_field_cnn()
        print(f"  loaded {FIELD_CNN_PATH} ({meta['n_training_rows']} field-seasons); --refit to retrain")
    out = score_fields(squares, ens, meta)
    print(out.loc[out["route"] == "auto", ["scored_in_square"]].value_counts().sort_index().to_string())


if __name__ == "__main__":
    main()
