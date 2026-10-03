"""Unit tests for the robustness harness's guard rails.

Window alignment is the part that matters: on 2026-10-02 two of five jittered
pipeline runs shifted a regional window's start by days, its id stopped
matching TEST_WINDOWS, and the test set silently halved. These tests pin the
fix: shifted windows map to their slot, far-off or colliding windows fail.
"""

import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from canopy.evaluation.robustness import (REFERENCE_WINDOWS, WindowAlignmentError, _align_windows,
                                          _rename_windows, jitter)


def _w(day):
    return SimpleNamespace(window_id=day, start=pd.Timestamp(day))


def test_exact_windows_map_to_themselves_with_no_shifts():
    mapping, shifts = _align_windows([_w(d) for d in REFERENCE_WINDOWS])
    assert mapping == {d: d for d in REFERENCE_WINDOWS}
    assert shifts == {}


def test_shifted_window_maps_to_its_slot_and_records_shift():
    mapping, shifts = _align_windows([_w("2025-05-06"), _w("2024-04-08")])
    assert mapping == {"2025-05-06": "2025-04-03", "2024-04-08": "2024-03-27"}
    assert shifts == {"2025-04-03": 33, "2024-03-27": 12}


def test_window_far_from_every_slot_fails_loudly():
    with pytest.raises(WindowAlignmentError):
        _align_windows([_w("2023-07-15")])


def test_two_windows_in_one_slot_fail_loudly():
    with pytest.raises(WindowAlignmentError):
        _align_windows([_w("2025-04-01"), _w("2025-04-20")])


def test_zero_jitter_returns_series_unchanged():
    ts = {"p": pd.DataFrame({"VH": [-20.0, -15.0]})}
    assert jitter(ts, 0.0, 1) is ts


def test_jitter_is_reproducible_and_leaves_input_untouched():
    ts = {"p": pd.DataFrame({"VH": np.zeros(1000)})}
    a, b = jitter(ts, 0.15, 7), jitter(ts, 0.15, 7)
    assert np.array_equal(a["p"]["VH"], b["p"]["VH"])
    assert (ts["p"]["VH"] == 0).all()
    assert abs(a["p"]["VH"].std() - 0.15) < 0.02


def test_shared_table_is_renamed_once():
    """Regression: with no grey zone the train and test tables are one object;
    renaming it twice turned shifted ids into NaN and emptied the test set."""
    t = pd.DataFrame({"window_id": ["2025-05-06", "2024-10-17"]})
    _rename_windows([t, t], {"2025-05-06": "2025-04-03", "2024-10-17": "2024-10-17"})
    assert list(t["window_id"]) == ["2025-04-03", "2024-10-17"]


def test_unmapped_window_id_fails_loudly():
    t = pd.DataFrame({"window_id": ["2025-05-06"]})
    with pytest.raises(WindowAlignmentError):
        _rename_windows([t], {"2025-04-03": "2025-04-03"})


def test_duplicate_passes_are_merged_once_per_date_and_track():
    from canopy.data.bulk_extraction import merge_duplicate_passes
    df = pd.DataFrame({
        "date": pd.to_datetime(["2024-01-01", "2024-01-01", "2024-01-13", "2024-01-01"]),
        "VV": [-10.0, -12.0, -11.0, -9.0], "VH": [-20.0, -22.0, -21.0, -19.0],
        "orbit_pass": ["ASCENDING", "ASCENDING", "ASCENDING", "DESCENDING"],
        "relative_orbit": [70, 70, 70, 164],
    })
    out = merge_duplicate_passes(df)
    assert len(out) == 3
    asc = out[(out.orbit_pass == "ASCENDING") & (out.date == "2024-01-01")]
    assert asc.VH.iloc[0] == -21.0 and asc.VV.iloc[0] == -11.0


def test_early_season_features_cannot_see_past_checkpoint():
    """A flood that happens AFTER the checkpoint must not change any feature."""
    from canopy.evaluation.nowcast import early_season_features
    dates = pd.date_range("2025-01-01", periods=30, freq="12D")
    base = pd.DataFrame({"date": dates, "VH": -16.0, "VV": -9.0, "orbit_pass": "ASCENDING", "relative_orbit": 70})
    start, cp = pd.Timestamp("2025-04-01"), pd.Timestamp("2025-06-01")
    later_flood = base.copy()
    later_flood.loc[later_flood.date > cp + pd.Timedelta(days=10), "VH"] = -26.0
    a, b = early_season_features(base, start, cp), early_season_features(later_flood, start, cp)
    for k in ("flood_seen", "min_vh_db", "rise_since_min_db", "last_vh_db"):
        assert a[k] == b[k], k
    assert a["_max_date"] < cp
