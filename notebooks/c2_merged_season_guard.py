"""C2 of docs/preregistration-2026-10-30.md: a guard against merged seasons.

Rules committed in 4531d6c (C1's outcome, committed 178de14 before C1 ran,
adds: evaluate the guard at all three thresholds).

Guard. On each radar track, a COMPLETE season (as detect_track_seasons
accepts it) is flagged when either
  (a) its harvest index is the next dip itself (no reading between the crop's
      decline and the next flood fell below the midpoint), or
  (b) between its dip and its harvest there is a local minimum of the
      smoothed VH below threshold + 2 dB with a drop of at least 3 dB from the
      preceding maximum (the robustness.GreyZone near-miss bands: a second
      flood the dip test narrowly failed to count).
The "following window" of a flagged season is the first regional window that
starts after its transplant date. A missed_season label there is unlabelled,
as flooded_but_overlong does. "Affected" = such labels.

Stages:
  count    affected labels at -21.0 / -20.5 / -21.5 dB, 584 + hold-out boxes,
           all windows (un-jittered)
  sample   10 affected cases at -21.0, rng seed 30, for Arielle to judge by eye
           (radar curve + monthly Sentinel-2 photos) BEFORE any AUC is seen
  analyse  reads her answers (data/evaluation/c2_guard/answers.txt): guard
           adopted if >= 6 of the decided cases are judged planted (then labels
           are rebuilt and A1 re-run on them); then checks that the guard as
           implemented in labels.proxy_labels removes exactly the counted
           labels at each threshold

Run:  PYTHONPATH=src .venv/bin/python notebooks/c2_merged_season_guard.py count|sample|analyse
"""

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import c1_threshold_sensitivity as C1
import canopy.features.seasons as SEAS
from canopy.evaluation import dense as DN
from canopy.evaluation import robustness as R

OUT = Path("data/evaluation/c2_guard")
SEED = 30
N_CASES = 10
NEAR_DIP_BAND_DB, NEAR_DROP_BAND_DB = R.GreyZone().dip_band_db, R.GreyZone().drop_band_db


def flagged_seasons(ts: pd.DataFrame, cap: int) -> list:
    """[(track, transplant_date, harvest_date, reason)] for flagged complete seasons."""
    out = []
    for (op, ro), tdf in ts.groupby(["orbit_pass", "relative_orbit"]):
        tdf = tdf.sort_values("date").reset_index(drop=True)
        seasons, _ = SEAS.detect_track_seasons(tdf, f"{op}_{ro}", cap)
        sm = SEAS.smooth(tdf["VH"])
        minima, maxima = SEAS.local_extrema(sm, tdf["VH"].to_numpy())
        dips = SEAS.transplant_dip_indices(sm, minima, maxima)
        idx_of = {d: i for i, d in enumerate(tdf["date"])}
        for s in seasons:
            if s.status != "complete":
                continue
            dip, harv = idx_of[s.transplant_date], idx_of[s.harvest_date]
            nxt = [d for d in dips if d > dip]
            reason = None
            if nxt and harv == nxt[0]:
                reason = "harvest is the next dip"
            else:
                for i in minima:
                    if dip < i < harv:
                        prev = [m for m in maxima if m < i]
                        drop = sm[prev[-1]] - sm[i] if prev else float("inf")
                        if sm[i] < SEAS.DIP_VH_THRESHOLD_DB + NEAR_DIP_BAND_DB and drop >= SEAS.DIP_MIN_DROP_DB - NEAR_DROP_BAND_DB:
                            reason = "near-dip inside the season"
                            break
            if reason:
                out.append((f"{op}_{ro}", s.transplant_date, s.harvest_date, reason))
    return out


def affected_at(th: float) -> pd.DataFrame:
    labels, windows = C1.labels_at(th)
    SEAS.DIP_VH_THRESHOLD_DB = th
    windows = windows.sort_values("start").reset_index(drop=True)
    _, ts584 = R.load_series("data/timeseries")
    _, tsd = DN.load_dense()
    series = {**ts584, **tsd}
    missed = labels[labels["criteria_flags"] == "missed_season"]
    cap = R.LabelRule().max_season_days
    rows = []
    for plot, g in missed.groupby("plot"):
        for track, tdate, hdate, reason in flagged_seasons(series[plot], cap):
            later = windows[windows["start"] > tdate]
            if later.empty:
                continue
            wid = later.iloc[0]["window_id"]
            if wid in set(g["window_id"]):
                rows.append({"plot": plot, "pool": g["pool"].iloc[0], "window_id": wid, "track": track,
                             "flagged_transplant": tdate, "flagged_harvest": hdate, "reason": reason})
    SEAS.DIP_VH_THRESHOLD_DB = -21.0
    a = pd.DataFrame(rows)
    a = a.sort_values(["plot", "window_id", "track"]).drop_duplicates(["plot", "window_id"]) if len(a) else a
    return a, labels, windows


def count():
    OUT.mkdir(parents=True, exist_ok=True)
    rows = []
    for th in C1.THRESHOLDS:
        a, labels, windows = affected_at(th)
        n_missed = int((labels["criteria_flags"] == "missed_season").sum())
        a.to_csv(OUT / f"affected_{th:+.1f}.csv", index=False)
        if th == -21.0:
            windows.to_csv(OUT / "windows_-21.0.csv", index=False)
        rows.append({"threshold": th, "missed_labels": n_missed, "affected": len(a),
                     "affected_share": len(a) / n_missed if n_missed else np.nan,
                     "affected_584": int((a["pool"] == "584").sum()) if len(a) else 0,
                     "by_reason": a["reason"].value_counts().to_dict() if len(a) else {},
                     "by_window": a["window_id"].value_counts().sort_index().to_dict() if len(a) else {}})
        print(rows[-1], flush=True)
    pd.DataFrame(rows).to_csv(OUT / "count.csv", index=False)


PAD = pd.Timedelta(days=30)


def _radar_png(ts: pd.DataFrame, start, end, path: Path):
    """Both tracks' VH (dots) and smoothed curve, 12 months before the window to
    4 months after; the window shaded; the -21 dB line. No label or score."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    lo, hi = start - pd.Timedelta(days=365), end + pd.Timedelta(days=120)
    fig, ax = plt.subplots(figsize=(8.4, 3.0), dpi=150)
    ax.axvspan(start, end, color="#f2c14e", alpha=0.25, lw=0, label="period to judge")
    for (op, ro), tdf in ts.groupby(["orbit_pass", "relative_orbit"]):
        tdf = tdf.sort_values("date").reset_index(drop=True)
        sm = SEAS.smooth(tdf["VH"])
        m = (tdf["date"] >= lo) & (tdf["date"] <= hi)
        col = "#2a78d6" if op.lower().startswith("asc") else "#eb6834"
        ax.plot(tdf["date"][m], tdf["VH"][m], ".", ms=3, color=col, alpha=0.5)
        ax.plot(tdf["date"][m], sm[m.to_numpy()], "-", lw=1.6, color=col, label=f"{op} track")
    ax.axhline(-21, color="#55625d", lw=0.9, ls="--", label="-21 dB flood line")
    ax.set_xlim(lo, hi)
    ax.set_ylabel("VH (dB)")
    ax.legend(loc="lower left", fontsize=7, frameon=False, ncol=4)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def sample():
    from canopy.data.timelapse import IMAGERY_DIR, build_timelapse
    a = pd.read_csv(OUT / "affected_-21.0.csv", parse_dates=["flagged_transplant", "flagged_harvest"])
    win = pd.read_csv(OUT / "windows_-21.0.csv", parse_dates=["start", "end"]).set_index("window_id")
    a = a.sort_values(["plot", "window_id"]).reset_index(drop=True)
    pick = np.random.default_rng(SEED).choice(len(a), size=min(N_CASES, len(a)), replace=False)
    cases = a.iloc[pick].reset_index(drop=True)
    cases.insert(0, "case", [f"C{i + 1:02d}" for i in range(len(cases))])
    reg = pd.concat([pd.read_csv(p, comment="#")[["name", "lat", "lon"]]
                     for p in ("config/plots_mada.csv", "config/plots_mada_dense.csv")]).set_index("name")
    _, ts584 = R.load_series("data/timeseries")
    _, tsd = DN.load_dense()
    series = {**ts584, **tsd}
    img = OUT / "img"
    img.mkdir(parents=True, exist_ok=True)
    page = []
    for c in cases.itertuples():
        start, end = win.at[c.window_id, "start"], win.at[c.window_id, "end"]
        _radar_png(series[c.plot], start, end, img / f"{c.case}_radar.png")
        man = build_timelapse(c.plot, float(reg.at[c.plot, "lon"]), float(reg.at[c.plot, "lat"]))
        photos = [{"month": f["month"], "date": f["date"], "clear": f["clear"], "path": str(IMAGERY_DIR / c.plot / f["file"])}
                  for f in man["frames"] if f["file"]
                  and start - PAD <= pd.Timestamp(f["date"]) <= end + PAD]
        page.append({"case": c.case, "start": str(start.date()), "end": str(end.date()),
                     "radar": str(img / f"{c.case}_radar.png"), "photos": photos})
        print(f"{c.case}: {len(photos)} clear photos in the period", flush=True)
    cases.to_csv(OUT / "cases_key.csv", index=False)     # case -> box, window, reason: NOT shown on the page
    (OUT / "page_data.json").write_text(json.dumps(page, indent=1))
    print(f"wrote {OUT / 'cases_key.csv'} and page_data.json ({len(cases)} cases of {len(a)} affected)")


def analyse():
    import re
    from canopy.labels import proxy_labels as PL
    assert (PL.MERGED_NEAR_DIP_BAND_DB, PL.MERGED_NEAR_DROP_BAND_DB) == (NEAR_DIP_BAND_DB, NEAR_DROP_BAND_DB)
    ans = {}
    for line in (OUT / "answers.txt").read_text().splitlines():
        m = re.match(r"\s*(C\d\d)\s*:\s*(.+?)\s*$", line)
        if m:
            ans[m.group(1)] = m.group(2).lower().replace("\u2019", "'")
    key = pd.read_csv(OUT / "cases_key.csv")
    key["answer"] = key["case"].map(ans)
    assert key["answer"].isin(["planted", "not planted", "can't tell"]).all(), key["answer"].tolist()
    decided = key[key["answer"] != "can't tell"]
    n_planted = int((decided["answer"] == "planted").sum())
    adopted = n_planted >= 6
    key.to_csv(OUT / "judged.csv", index=False)
    print(key[["case", "plot", "pool", "window_id", "reason", "answer"]].to_string(index=False))
    print(f"\nplanted {n_planted} of {len(decided)} decided ({len(key) - len(decided)} can't tell): "
          f"guard {'ADOPTED' if adopted else 'DROPPED'} (rule: >= 6 of the decided cases planted)", flush=True)

    rows = []
    for th in C1.THRESHOLDS:
        off, _ = C1.labels_at(th, R.PRE_C2_RULE)
        on, _ = C1.labels_at(th, R.LabelRule())
        SEAS.DIP_VH_THRESHOLD_DB = -21.0
        m = off.merge(on, on=["plot", "window_id"], how="outer", suffixes=("_off", "_on"), indicator=True)
        removed = m[m["_merge"] == "left_only"]
        other = m[(m["_merge"] != "left_only") & ((m["_merge"] == "right_only") | (m["label_off"] != m["label_on"])
                                                   | (m["criteria_flags_off"] != m["criteria_flags_on"]))]
        counted = pd.read_csv(OUT / f"affected_{th:+.1f}.csv")
        same = (set(map(tuple, removed[["plot", "window_id"]].astype(str).to_numpy()))
                == set(map(tuple, counted[["plot", "window_id"]].astype(str).to_numpy())))
        rows.append({"threshold": th, "labels_before": len(off), "labels_after": len(on), "removed": len(removed),
                     "removed_all_missed": bool((removed["criteria_flags_off"] == "missed_season").all()),
                     "other_changes": len(other), "matches_count_stage": same,
                     "bad_rate_before": off["label"].mean(), "bad_rate_after": on["label"].mean()})
        print(rows[-1], flush=True)
    pd.DataFrame(rows).to_csv(OUT / "implementation_check.csv", index=False)


if __name__ == "__main__":
    {"count": count, "sample": sample, "analyse": analyse}[sys.argv[1]]()
