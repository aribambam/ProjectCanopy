"""The plot-level planting rule (canopy.features.planting) on synthetic radar.

The rule was chosen and tested on real fields (notebooks/plot_level_planting_v2.py);
these tests pin its behaviour so a later edit can't quietly change it: a deep
flood followed by regrowth is "planted", a flood with no regrowth or a shallow
dip is not, either orbit is enough, a lone noisy dark reading is smoothed away,
and seasons the record can't judge yet are "pending", not "not planted".
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from canopy.features.planting import (PLANT_DIP_DB, PLANT_RISE_DB, planted_in_window, planting_history,
                                      summarise)

WINDOW = ("w", pd.Timestamp("2024-03-15"), pd.Timestamp("2024-07-15"))


def series(values, start="2024-01-01", orbit=("ASCENDING", 70), step=12):
    dates = pd.date_range(start, periods=len(values), freq=f"{step}D")
    return pd.DataFrame({"date": dates, "VH": values, "VV": -10.0, "orbit_pass": orbit[0], "relative_orbit": orbit[1]})


def season(dip=-27.0, regrow=-16.0, n=40):
    """Dry, then a flood around April 2024, then the crop grows back."""
    v = np.full(n, -17.0)
    v[8:11] = dip
    v[11:20] = np.linspace(dip, regrow, 9)
    v[20:] = regrow
    return v


def test_flood_then_regrowth_is_planted():
    assert planted_in_window(series(season()), *WINDOW[1:])


def test_flood_without_regrowth_is_not_planted():
    v = season()
    v[11:] = -26.5      # stays dark: standing water or abandoned, never grows back
    assert not planted_in_window(series(v), *WINDOW[1:])


def test_shallow_dip_is_not_planted():
    assert not planted_in_window(series(season(dip=PLANT_DIP_DB + 1.0)), *WINDOW[1:])


def test_regrowth_just_below_threshold_is_not_planted():
    dip = -25.0
    assert not planted_in_window(series(season(dip=dip, regrow=dip + PLANT_RISE_DB - 0.2)), *WINDOW[1:])


def test_single_dark_reading_is_smoothed_away():
    v = np.full(40, -17.0)
    v[9] = -30.0        # one speckle outlier, no flood
    assert not planted_in_window(series(v), *WINDOW[1:])


def test_either_orbit_is_enough():
    asc = series(np.full(40, -17.0))
    desc = series(season(), start="2024-01-05", orbit=("DESCENDING", 164))
    assert planted_in_window(pd.concat([asc, desc]), *WINDOW[1:])


def test_flood_outside_window_does_not_count():
    assert not planted_in_window(series(season()), pd.Timestamp("2025-03-15"), pd.Timestamp("2025-07-15"))


def test_history_statuses_and_summary():
    ts = series(season(n=40))                     # record ends 2025-04-27
    later = ("late", pd.Timestamp("2025-03-01"), pd.Timestamp("2025-06-30"))
    empty = ("gap", pd.Timestamp("2026-03-01"), pd.Timestamp("2026-06-30"))
    hist = planting_history(ts, [WINDOW, later, empty])
    assert [h["status"] for h in hist] == ["planted", "pending", "no_data"]
    assert hist[0]["deepest_db"] < PLANT_DIP_DB
    assert summarise(hist) == {"planted": 1, "decided": 1, "pending": 1, "no_data": 1}


def test_dry_season_with_full_record_is_not_planted():
    ts = series(np.full(60, -17.0))                 # record runs well past the window + 120 d
    assert planting_history(ts, [WINDOW])[0]["status"] == "not_planted"
