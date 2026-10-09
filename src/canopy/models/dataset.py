"""Layer 2 dataset: loads data/training/training_table.csv and provides
the primary (2022-10-04-excluded) dataset, the temporal train/test split,
feature-column definitions, and the spatial block assignment used by the
secondary (leave-blocks-out) validation.
"""

from pathlib import Path

import numpy as np
import pandas as pd

from canopy.data.plots import load_mada_candidates

TRAINING_TABLE_PATH = Path("data/training/training_table.csv")

# Mastermind Ruling 1 (Task 7 data section): window 2022-10-04's label
# mechanism is contaminated by sparse 2022-2023 coverage (see
# docs/execution-notes.md, Task 6b) — excluded from PRIMARY runs, kept for
# the required +/- ablation.
EXCLUDED_WINDOW = "2022-10-04"

# Temporal holdout: train on windows through 2024-10-17, test on the two
# 2025 windows. window_id is YYYY-MM-DD, so lexicographic string
# comparison is chronological comparison.
TRAIN_WINDOWS_THROUGH = "2024-10-17"
TEST_WINDOWS = ("2025-04-03", "2025-10-15")

ID_COLUMNS = ["plot", "window_id", "window_start", "label", "criteria_flags"]

# The Task 4 #8 "observation_quality" feature family — honesty features
# about data availability, not agronomy. Required ablation #2 removes these.
OBS_QUALITY_FEATURES = ["obs_per_year", "frac_low_confidence_seasons", "longest_gap_days"]

ALL_FEATURE_COLUMNS = [
    "cycles_per_year",
    "season_length_mean_days",
    "season_length_std_days",
    "peak_amplitude_mean_db",
    "peak_amplitude_std_db",
    "growth_rate_mean_db_per_day",
    "consistency_score",
    "flood_anomaly_count",
    "obs_per_year",
    "frac_low_confidence_seasons",
    "longest_gap_days",
    "n_canonical_events",
    "observed_years",
    "calendar_synchrony_days",
]

# observed_years is the length of the radar record before a cutoff. At each
# training cutoff it is identical for every plot, so it encodes WHICH SEASON a
# row comes from (and that season's base rate), not anything about the farm;
# today it sits beyond the training range for every plot. Removed from the
# model 2026-10-04 (harness: no accuracy cost for XGBoost or logistic).
# n_canonical_events (added 2026-10-09) is a running count of seasons seen,
# so it rises ~1 per season (Spearman +0.90 with season order) and today sits
# beyond every training row; it made today's decline list churn between
# re-runs. Harness: no accuracy cost; rank stability improved.
TIME_PROXY_FEATURES = ["observed_years", "n_canonical_events"]

AGRONOMIC_FEATURES = [c for c in ALL_FEATURE_COLUMNS
                      if c not in OBS_QUALITY_FEATURES and c not in TIME_PROXY_FEATURES]

LAT_MIN, LAT_MAX = 5.95, 6.45
LON_MIN, LON_MAX = 100.18, 100.52
SPATIAL_GRID_N = 4


def load_full_table(path: Path = TRAINING_TABLE_PATH) -> pd.DataFrame:
    return pd.read_csv(path)


def primary_dataset(df: pd.DataFrame = None) -> pd.DataFrame:
    """Excludes EXCLUDED_WINDOW. This is what every non-ablation run uses."""
    df = df if df is not None else load_full_table()
    return df[df["window_id"] != EXCLUDED_WINDOW].reset_index(drop=True)


def temporal_split(df: pd.DataFrame):
    """Train = windows through TRAIN_WINDOWS_THROUGH (inclusive); test = the
    2025 windows. Window inclusion (e.g. whether 2022-10-04 is present) is
    controlled by the caller via `df`, not by this function."""
    train = df[df["window_id"] <= TRAIN_WINDOWS_THROUGH].reset_index(drop=True)
    test = df[df["window_id"].isin(TEST_WINDOWS)].reset_index(drop=True)
    return train, test


def assign_spatial_blocks(df: pd.DataFrame, plots_df: pd.DataFrame = None) -> pd.Series:
    """4x4 lat/lon grid block id (e.g. "2_1") per row, joined by plot name."""
    plots_df = plots_df if plots_df is not None else load_mada_candidates()
    coords = plots_df.set_index("name")[["lat", "lon"]]
    lat_edges = np.linspace(LAT_MIN, LAT_MAX, SPATIAL_GRID_N + 1)
    lon_edges = np.linspace(LON_MIN, LON_MAX, SPATIAL_GRID_N + 1)

    lats = df["plot"].map(coords["lat"])
    lons = df["plot"].map(coords["lon"])
    lat_idx = np.clip(np.searchsorted(lat_edges, lats, side="right") - 1, 0, SPATIAL_GRID_N - 1)
    lon_idx = np.clip(np.searchsorted(lon_edges, lons, side="right") - 1, 0, SPATIAL_GRID_N - 1)
    return pd.Series([f"{i}_{j}" for i, j in zip(lat_idx, lon_idx)], index=df.index, name="spatial_block")


def X_y(df: pd.DataFrame, feature_columns: list = None):
    feature_columns = feature_columns if feature_columns is not None else ALL_FEATURE_COLUMNS
    return df[feature_columns].to_numpy(dtype=float), df["label"].to_numpy(dtype=int)
