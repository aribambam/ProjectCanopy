"""The deep model's input (canopy.models.sequence.sequence) must respect the
temporal firewall exactly as the hand-made features do: only readings
strictly before the cutoff, two years back, both orbits kept apart."""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from canopy.models.sequence import CHANNELS, N_STEPS, SEQ_DAYS, VH_CENTER, VH_SCALE, sequence


def ts(start="2022-01-01", end="2025-01-01", vh=-18.0, orbit="ASCENDING", step=12):
    d = pd.date_range(start, end, freq=f"{step}D")
    return pd.DataFrame({"date": d, "VH": vh, "VV": -10.0, "orbit_pass": orbit, "relative_orbit": 70})


def test_shape_and_scaling():
    s = sequence(ts(), "2024-06-01")
    assert s.shape == (CHANNELS, N_STEPS)
    present = s[1] > 0
    assert present.sum() > 50
    assert np.allclose(s[0][present], (-18.0 - VH_CENTER) / VH_SCALE)
    assert s[3].sum() == 0                                  # no descending readings


def test_nothing_on_or_after_cutoff_leaks_in():
    cutoff = pd.Timestamp("2024-06-01")
    before = ts(end="2024-05-31", vh=-18.0)
    after = ts(start="2024-06-01", end="2025-01-01", vh=-30.0)   # would show up as a flood
    s = sequence(pd.concat([before, after]), cutoff)
    assert np.allclose(s[0][s[1] > 0], (-18.0 - VH_CENTER) / VH_SCALE)


def test_only_two_years_back():
    cutoff = pd.Timestamp("2024-06-01")
    old = ts(start="2020-01-01", end=str((cutoff - pd.Timedelta(days=SEQ_DAYS + 1)).date()), vh=-30.0)
    s = sequence(old, cutoff)
    assert s[1].sum() == 0


def test_orbits_go_to_separate_channels():
    both = pd.concat([ts(vh=-18.0), ts(vh=-24.0, orbit="DESCENDING", start="2022-01-05")])
    s = sequence(both, "2024-06-01")
    assert np.allclose(s[0][s[1] > 0], (-18.0 - VH_CENTER) / VH_SCALE)
    assert np.allclose(s[2][s[3] > 0], (-24.0 - VH_CENTER) / VH_SCALE)
