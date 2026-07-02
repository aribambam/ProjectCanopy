"""Plot registry loaders — config/plots.csv (7 hand-picked/verified plots)
and config/plots_mada.csv (auto-sampled candidates, Task 5). Kept as
separate files/loaders deliberately: never merge verified and unverified
plots into one registry."""

from pathlib import Path

import pandas as pd

CONFIG_DIR = Path(__file__).resolve().parents[3] / "config"
REGISTRY_PATH = CONFIG_DIR / "plots.csv"
MADA_CANDIDATES_PATH = CONFIG_DIR / "plots_mada.csv"


def load_plots(path: Path = REGISTRY_PATH) -> pd.DataFrame:
    """Load the plot registry (name, lat, lon, role, note)."""
    return pd.read_csv(path)


def load_mada_candidates(path: Path = MADA_CANDIDATES_PATH) -> pd.DataFrame:
    """Load the auto-sampled MADA candidate plots (name, lat, lon, role,
    note). File has a leading '#'-commented methodology header."""
    return pd.read_csv(path, comment="#")
