"""Served features must be defined like training rows: complete seasons only,
as of the day after the archive's last reading (bug fixed 2026-10-09: the
served features counted the season still under way)."""

import pandas as pd

import canopy.labels.training as training
from canopy.features.seasons import Season

T = pd.Timestamp


def test_serving_features_drop_in_progress_season(monkeypatch):
    ts = pd.DataFrame({"date": pd.date_range("2025-01-01", "2026-06-28", freq="12D"), "VH": -18.0})
    done = Season("ASC", T("2025-03-01"), T("2025-05-01"), T("2025-07-01"), -14.0, 122, 10, "high", "complete")
    running = Season("ASC", T("2026-04-01"), T("2026-06-01"), None, -17.0, None, 6, "low", "in_progress")
    seen = {}

    def fake_build(plots_df, seasons_by_plot, ts_by_plot, calendar_pool_names):
        seen.update(seasons=seasons_by_plot, ts=ts_by_plot)
        return pd.DataFrame({"plot": ["p"]}), {}

    monkeypatch.setattr(training, "build_feature_table", fake_build)
    # seasons are re-detected from the readings before the cutoff (as-of detection)
    monkeypatch.setattr(training, "detect_plot_seasons", lambda ts_df, cap=None: ([done, running], []))
    _, _, cutoff = training.serving_features(pd.DataFrame({"name": ["p"]}), {"p": []}, {"p": ts})
    assert cutoff == ts["date"].max() + pd.Timedelta(days=1)
    assert seen["seasons"]["p"] == [done]
    assert len(seen["ts"]["p"]) == len(ts)


def test_trailing_features_redetect_on_truncated_series(monkeypatch):
    """Seasons at a cutoff are detected from readings before the cutoff only."""
    ts = pd.DataFrame({"date": pd.date_range("2025-01-01", "2026-06-28", freq="12D"), "VH": -18.0})
    cutoff = T("2025-09-01")
    seen = {}

    def fake_detect(ts_df, cap=None):
        seen["max_date"] = ts_df["date"].max()
        return [], []

    monkeypatch.setattr(training, "detect_plot_seasons", fake_detect)
    monkeypatch.setattr(training, "build_feature_table", lambda *a, **k: (pd.DataFrame({"plot": ["p"]}), {}))
    training.compute_trailing_features(pd.DataFrame({"name": ["p"]}), {"p": []}, {"p": ts}, cutoff)
    assert seen["max_date"] < cutoff
