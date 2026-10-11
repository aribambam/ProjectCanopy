"""Plot-level planting history: "was this field planted this season?"

The production season detector needs a whole season (flood, growth and a
clean harvest). On one small field the radar is noisier, and a stray dip
after the season reads as "the next flood", so planted seasons get thrown
out. Planting alone needs much less: the pre-planting flood (VH drops 5-10 dB)
and the crop growing back after it.

Rule chosen on 2026-10-11 (notebooks/plot_level_planting_v2.py): 120
candidates chosen on half the boxes, scored once on the other half. Per orbit
track, after a centred 3-reading rolling median, a field counts as planted in
a regional window if some reading from window start - 30 d to window end is
<= -22 dB and a later reading within 120 d is >= that reading + 3 dB. Either
track is enough.

What it is good for: on fields >= 0.2 ha it agrees with Sentinel-2 standing
water about as well as the 250 m box's own call, and it is that field's own
record. Below 0.2 ha it raises too many false "not planted" calls, so
MIN_PLOT_HA gates it. It is a planting signal only (no crop strength) and it
has never been checked against repayment.
"""

import numpy as np
import pandas as pd

PLANT_DIP_DB = -22.0
PLANT_RISE_DB = 3.0
REGROW_DAYS = 120
LEAD_DAYS = 30
SMOOTH_READINGS = 3
MIN_PLOT_HA = 0.2
MIN_READINGS_IN_WINDOW = 3


def _tracks(ts: pd.DataFrame) -> list:
    out = []
    for _, t in ts.sort_values("date").groupby(["orbit_pass", "relative_orbit"]):
        vh = t["VH"].rolling(SMOOTH_READINGS, center=True, min_periods=1).median().to_numpy()
        out.append((t["date"].to_numpy(), vh))
    return out


def _track_planted(dates, vh, w0, w1):
    """(planted, deepest reading in the period). Planted if some reading in
    [w0, w1] is <= the dip threshold and a later one within REGROW_DAYS has
    risen by PLANT_RISE_DB."""
    inwin = (dates >= w0) & (dates <= w1)
    deepest = float(vh[inwin].min()) if inwin.any() else None
    for i in np.where(inwin & (vh <= PLANT_DIP_DB))[0]:
        later = (dates > dates[i]) & (dates <= dates[i] + np.timedelta64(REGROW_DAYS, "D"))
        if later.any() and vh[later].max() >= vh[i] + PLANT_RISE_DB:
            return True, deepest
    return False, deepest


def planted_in_window(ts: pd.DataFrame, start, end) -> bool:
    w0, w1 = np.datetime64(pd.Timestamp(start) - pd.Timedelta(days=LEAD_DAYS)), np.datetime64(pd.Timestamp(end))
    return any(_track_planted(d, v, w0, w1)[0] for d, v in _tracks(ts))


def planting_history(ts: pd.DataFrame, windows: list) -> list:
    """windows: [(window_id, start, end), ...]. One dict per window with
    status 'planted', 'not_planted', 'pending' (no flood seen yet and the
    record ends before regrowth could show) or 'no_data' (too few readings)."""
    tracks = _tracks(ts)
    last = pd.Timestamp(ts["date"].max()) if len(ts) else None
    out = []
    for wid, start, end in windows:
        start, end = pd.Timestamp(start), pd.Timestamp(end)
        w0, w1 = np.datetime64(start - pd.Timedelta(days=LEAD_DAYS)), np.datetime64(end)
        n = sum(int(((d >= w0) & (d <= w1)).sum()) for d, _ in tracks)
        results = [_track_planted(d, v, w0, w1) for d, v in tracks]
        planted = any(r[0] for r in results)
        deepest = min((r[1] for r in results if r[1] is not None), default=None)
        if planted:
            status = "planted"
        elif n < MIN_READINGS_IN_WINDOW:
            status = "no_data"
        elif last is None or last < end + pd.Timedelta(days=REGROW_DAYS):
            status = "pending"
        else:
            status = "not_planted"
        out.append({"window_id": wid, "start": start.date().isoformat(), "end": end.date().isoformat(),
                    "status": status, "readings": n,
                    "deepest_db": None if deepest is None else round(deepest, 2)})
    return out


def summarise(history: list) -> dict:
    decided = [h for h in history if h["status"] in ("planted", "not_planted")]
    return {"planted": sum(h["status"] == "planted" for h in decided), "decided": len(decided),
            "pending": sum(h["status"] == "pending" for h in history),
            "no_data": sum(h["status"] == "no_data" for h in history)}
