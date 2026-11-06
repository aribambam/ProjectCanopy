"""Guards for the weekly refresh (canopy.data.refresh): the E4 hold, the schedule and the radar merge."""

import json
from datetime import date, datetime

import pandas as pd

from canopy.data import refresh as RF


def _series(rows):
    return pd.DataFrame(rows, columns=["date", "VV", "VH", "orbit_pass", "relative_orbit"]).assign(
        date=lambda d: pd.to_datetime(d["date"]))


def test_new_radar_waits_for_e4(tmp_path, monkeypatch):
    monkeypatch.setattr(RF, "E4_SETTLED", tmp_path / "e4_settled.json")
    assert not RF.new_radar_allowed(date(2026, 11, 8))[0]
    assert not RF.new_radar_allowed(date(2026, 12, 7))[0]          # the last check day itself is still held
    assert RF.new_radar_allowed(date(2026, 12, 8))[0]
    RF.E4_SETTLED.write_text(json.dumps({"date": "2026-11-24", "note": "share passed"}))
    assert RF.new_radar_allowed(date(2026, 11, 25))[0]


def test_next_run_is_the_coming_sunday_at_3am():
    assert RF.next_run(datetime(2026, 11, 6, 20, 0)) == datetime(2026, 11, 8, 3, 0)       # Friday evening
    assert RF.next_run(datetime(2026, 11, 8, 2, 59)) == datetime(2026, 11, 8, 3, 0)       # Sunday, just before
    assert RF.next_run(datetime(2026, 11, 8, 3, 0)) == datetime(2026, 11, 15, 3, 0)       # Sunday, just after


def test_merge_keeps_held_readings_and_adds_only_new_ones():
    old = _series([["2026-06-04", -10.0, -20.0, "ASCENDING", 47],
                   ["2026-06-16", -11.0, -21.0, "DESCENDING", 164],
                   ["2026-06-28", -12.0, -22.0, "ASCENDING", 47]])
    tail = _series([["2026-06-28", -99.0, -99.0, "ASCENDING", 47],       # held: a re-fetch never overwrites it
                    ["2026-06-22", -13.0, -23.0, "DESCENDING", 91],      # late-ingested, inside the tail window
                    ["2026-04-01", -14.0, -24.0, "DESCENDING", 91],      # too far back to be a late scene
                    ["2026-07-10", -15.0, -25.0, "ASCENDING", 47]])
    merged, added = RF.merge_tail(old, tail)
    assert added == 2
    assert merged.iloc[:3].equals(old)                             # held rows untouched, in their order
    assert merged["date"].iloc[3:].is_monotonic_increasing
    assert merged.loc[merged["date"] == "2026-06-28", "VH"].tolist() == [-22.0]
    assert set(merged["date"].dt.strftime("%m-%d")) == {"06-04", "06-16", "06-22", "06-28", "07-10"}
    assert RF.merge_tail(old, tail.iloc[:0]) == (old, 0)
