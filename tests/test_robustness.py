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
