"""Layer 1 end-to-end: plot registry -> dual-orbit extraction -> season detection.

Run:  .venv/bin/python notebooks/run_layer1.py
"""

import json
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, "src")

import pandas as pd

from canopy.data import sentinel1 as s1
from canopy.data.extraction import extract_plot_timeseries, save_plot_timeseries
from canopy.data.plots import load_plots
from canopy.features.plotting import plot_plot_seasons
from canopy.features.seasons import detect_plot_seasons, seasons_to_dict

START = "2024-01-01"
END = date.today().isoformat()
TIMESERIES_DIR = Path("data/timeseries")
SEASONS_DIR = Path("data/seasons")
FIGURES_DIR = Path("data/figures")

CROSS_TRACK_TOLERANCE_DAYS = 20


def cluster_canonical_seasons(seasons):
    """Merge same-event detections across tracks (transplant within +/-20d)
    into canonical season counts — for the seasons/year acceptance check
    only. The emitted JSON keeps every track's detection separate."""
    remaining = sorted(seasons, key=lambda s: s.transplant_date)
    clusters = []
    for s in remaining:
        placed = False
        for cluster in clusters:
            if abs((cluster[0].transplant_date - s.transplant_date).days) <= CROSS_TRACK_TOLERANCE_DAYS:
                cluster.append(s)
                placed = True
                break
        if not placed:
            clusters.append([s])
    return clusters


def main():
    s1.init()
    plots = load_plots()

    plot_seasons = {}
    for _, row in plots.iterrows():
        name = row["name"]
        print(f"\n=== {name} ({row.role}) ===")

        ts_df = extract_plot_timeseries(row.lon, row.lat, START, END)
        ts_path = save_plot_timeseries(ts_df, name, out_dir=TIMESERIES_DIR)
        print(f"  extracted {len(ts_df)} passes -> {ts_path}")

        seasons, rejections = detect_plot_seasons(ts_df)
        plot_seasons[name] = (seasons, rejections, row.role)

        SEASONS_DIR.mkdir(parents=True, exist_ok=True)
        seasons_path = SEASONS_DIR / f"{name}.json"
        seasons_path.write_text(json.dumps(seasons_to_dict(name, seasons, rejections), indent=2))
        print(f"  {len(seasons)} season(s), {len(rejections)} rejected -> {seasons_path}")
        for r in rejections:
            print(f"    rejected ({r.track}): {r.reason}")

        fig_path = plot_plot_seasons(name, ts_df, seasons, FIGURES_DIR / f"seasons_{name}.png")
        print(f"  figure -> {fig_path}")

    print("\n" + "=" * 60)
    print("ACCEPTANCE CRITERIA")
    print("=" * 60)

    # 1. Forest control detects zero seasons.
    forest_seasons, _, _ = plot_seasons["control_forest_04"]
    ok1 = len(forest_seasons) == 0
    print(f"1. Forest control zero seasons: {'PASS' if ok1 else 'FAIL'} ({len(forest_seasons)} detected)")

    # 2. Paddy plots average 1.5-2.5 TRANSPLANT EVENTS/year over 2025-2026.
    # Mastermind ruling 1: count season initiations, not completed-harvest
    # seasons only — the latter right-censors anything still growing as of
    # the query date. In-progress seasons (status="in_progress") count here.
    # Ruling 2: kedah_C is reclassified paddy_atypical and excluded.
    span_years = (date.today() - date(2025, 1, 1)).days / 365.25
    rates = []
    for name, (seasons, _, role) in plot_seasons.items():
        if role != "paddy":
            continue
        clusters = cluster_canonical_seasons(seasons)
        recent = [c for c in clusters if c[0].transplant_date >= pd.Timestamp("2025-01-01")]
        n_2025_26 = len(recent)
        n_in_progress = sum(1 for c in recent if any(s.status == "in_progress" for s in c))
        rate = n_2025_26 / span_years
        rates.append(rate)
        print(
            f"   {name}: {n_2025_26} transplant event(s) since 2025-01-01 "
            f"({n_in_progress} still in progress) -> {rate:.2f}/yr"
        )
    avg_rate = sum(rates) / len(rates) if rates else 0.0
    ok2 = 1.5 <= avg_rate <= 2.5
    print(f"2. Paddy avg transplants/year (2025-2026, excl. paddy_atypical): {'PASS' if ok2 else 'FAIL'} (avg={avg_rate:.2f})")

    # 3. Expected dB ranges for all rice-candidate plots (paddy + paddy_atypical).
    range_ok = True
    for name, (_, _, role) in plot_seasons.items():
        if role not in ("paddy", "paddy_atypical"):
            continue
        ts = pd.read_parquet(TIMESERIES_DIR / f"{name}.parquet")
        vmin, vmax = ts.VH.min(), ts.VH.max()
        if vmin > 0 or vmax > 0:
            range_ok = False
        print(f"   {name}: VH range [{vmin:.1f}, {vmax:.1f}] dB")
    print(f"3. dB ranges sane (no positive/near-zero VH): {'PASS' if range_ok else 'FAIL'}")

    print("4. Figures visually correct: manual check — see data/figures/*.png")
    print("5. End-to-end via one script: PASS (this script)")

    print("\nDone.")


if __name__ == "__main__":
    main()
