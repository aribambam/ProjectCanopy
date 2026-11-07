import numpy as np
import pandas as pd

from canopy.mobile import farmers as FM
from canopy.mobile import telco as T

WIN = pd.DataFrame({"window_id": ["2022-04-07", "2023-03-21", "2024-03-27"],
                    "window_start": ["2022-03-26", "2023-03-09", "2024-03-15"]})


def test_one_current_holder_per_block_and_no_overlap():
    blocks = [f"b{i}" for i in range(200)]
    farmers, h = FM.build(blocks, WIN, transfer_share=0.1)
    assert h[h["held_to"].isna()].groupby("block_id").size().eq(1).all()
    assert set(h["block_id"]) == set(blocks)
    for _, g in h.groupby("block_id"):
        g = g.sort_values("held_from")
        assert (g["held_from"].iloc[1:].to_numpy() > g["held_to"].iloc[:-1].to_numpy()).all()
    assert (farmers["status"] == "Current holder").sum() == len(blocks)
    assert FM.holder_on(h, "b0", pd.Timestamp("2026-01-01")) == "FMR-0001"


def test_no_transfers_when_share_is_zero():
    _, h = FM.build(["a", "b"], WIN, transfer_share=0.0)
    assert len(h) == 2 and h["held_to"].isna().all()


def _arr(value, months):
    n, M = 2, len(months)
    return {"active": np.array([[True] * M, [False] * M]), "topups": np.full((n, M), 2),
            "value": np.array([value, [np.nan] * M]), "median": np.full((n, M), 10.0),
            "last_day": np.full((n, M), 20.0), "low": np.full((n, M), 3), "lift": np.zeros((n, M))}


def test_window_features_read_harvest_and_dates():
    months = pd.date_range("2025-11-01", "2026-10-01", freq="MS")
    value = [40.0 if m.month in (1, 2) else 20.0 for m in months]
    harvest = np.zeros((2, 12), bool); harvest[:, 2] = True          # January
    f = T.window_features(_arr(value, months), months, 12, harvest,
                          [pd.Timestamp("2024-01-01"), pd.Timestamp("2024-01-01")], [True, False])
    assert f.loc[0, "harvest_topup_ratio"] == 2.0
    assert f.loc[0, "low_balance_days_90d"] == 9 and f.loc[0, "days_since_last_topup"] == 12
    assert f.loc[0, "topup_value_rm_month"] == round(np.mean(value), 2)
    assert f.loc[1, "has_phone_history"] == 0 and f.loc[1, T.FEATURES].isna().all()


def test_per_person_calendars_match_one_calendar():
    months = pd.date_range("2025-11-01", "2026-10-01", freq="MS")
    arr = _arr([20.0] * 12, months)
    h = np.zeros((2, 12), bool)
    a = T.window_features(arr, months, 12, h, ["2024-01-01"] * 2, [True, True])
    b = T.window_features(arr, np.tile(np.asarray(months, dtype="datetime64[M]"), (2, 1)), 12, h, ["2024-01-01"] * 2, [True, True])
    pd.testing.assert_frame_equal(a, b)
