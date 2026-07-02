"""Plot registry loader — reads config/plots.csv into a DataFrame."""

from pathlib import Path

import pandas as pd

REGISTRY_PATH = Path(__file__).resolve().parents[3] / "config" / "plots.csv"


def load_plots(path: Path = REGISTRY_PATH) -> pd.DataFrame:
    """Load the plot registry (name, lat, lon, role, note)."""
    return pd.read_csv(path)
