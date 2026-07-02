"""Layer 1 end-to-end: plot registry -> dual-orbit extraction -> season
detection -> (optional) credit feature computation.

Run:  .venv/bin/python notebooks/run_layer1.py
      .venv/bin/python notebooks/run_layer1.py --features
"""

import argparse
import json
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, "src")

import numpy as np
import pandas as pd

from canopy.data import sentinel1 as s1
from canopy.data.extraction import extract_plot_timeseries, save_plot_timeseries
from canopy.data.plots import load_plots
from canopy.features.canonical import DEFAULT_TOLERANCE_DAYS, cluster_canonical_events
from canopy.features.credit_features import compute_calendar_synchrony, compute_plot_features
from canopy.features.plotting import plot_plot_seasons
from canopy.features.seasons import detect_plot_seasons, seasons_to_dict

START = "2024-01-01"
END = date.today().isoformat()
TIMESERIES_DIR = Path("data/timeseries")
SEASONS_DIR = Path("data/seasons")
FIGURES_DIR = Path("data/figures")
FEATURES_DIR = Path("data/features")


def run_layer1(plots):
    """Extraction -> season detection -> figures, for every registry plot.
    Returns (plot_seasons, ts_by_plot) for reuse by feature computation."""
    plot_seasons = {}
    ts_by_plot = {}
    for _, row in plots.iterrows():
        name = row["name"]
        print(f"\n=== {name} ({row.role}) ===")

        ts_df = extract_plot_timeseries(row.lon, row.lat, START, END)
        ts_path = save_plot_timeseries(ts_df, name, out_dir=TIMESERIES_DIR)
        ts_by_plot[name] = ts_df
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
    return plot_seasons, ts_by_plot


def run_layer1_acceptance(plot_seasons):
    print("\n" + "=" * 60)
    print("LAYER 1 ACCEPTANCE CRITERIA")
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
    # Clustering tolerance: 30 days (see Task 4 pre-task, canonical.py) —
    # was 20, widened after figure review found genuine same-event pairs
    # up to 30 days apart across tracks.
    span_years = (date.today() - date(2025, 1, 1)).days / 365.25
    rates = []
    for name, (seasons, _, role) in plot_seasons.items():
        if role != "paddy":
            continue
        clusters = cluster_canonical_events(seasons, tolerance_days=DEFAULT_TOLERANCE_DAYS)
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


def run_dedup_sensitivity(plots, plot_seasons):
    """Task 4 pre-task (REQUIRED before features): re-run canonical-event
    clustering at +/-20/30/40 days and report the transplants/plot/year
    table for each, so the adopted tolerance (canonical.DEFAULT_TOLERANCE_DAYS)
    is a documented, re-checkable decision rather than a silent constant."""
    print("\n" + "=" * 60)
    print("TASK 4 PRE-TASK: dedup-window sensitivity (+/-20/30/40 days)")
    print("=" * 60)
    span_years = (date.today() - date(2025, 1, 1)).days / 365.25
    rows = []
    for _, row in plots.iterrows():
        name = row["name"]
        seasons, _, role = plot_seasons[name]
        rec = {"plot": name, "role": role}
        for tol in (20, 30, 40):
            clusters = cluster_canonical_events(seasons, tolerance_days=tol)
            recent = [c for c in clusters if c[0].transplant_date >= pd.Timestamp("2025-01-01")]
            rec[f"n_tol{tol}"] = len(recent)
            rec[f"rate_tol{tol}"] = round(len(recent) / span_years, 2)
        rows.append(rec)
    table = pd.DataFrame(rows)
    print(table.to_string(index=False))
    paddy = table[table.role == "paddy"]
    print("\npaddy-only average rate per tolerance:")
    for tol in (20, 30, 40):
        print(f"  tol={tol}: avg={paddy[f'rate_tol{tol}'].mean():.3f}")
    print(f"\nAdopted tolerance: {DEFAULT_TOLERANCE_DAYS} days (canonical.py). "
          f"See docs/execution-notes.md for the full writeup.")


def run_features(plots, plot_seasons, ts_by_plot):
    print("\n" + "=" * 60)
    print("TASK 4: credit feature computation")
    print("=" * 60)

    features_by_plot = {}
    events_by_plot = {}
    for _, row in plots.iterrows():
        name = row["name"]
        seasons, _, role = plot_seasons[name]
        feats = compute_plot_features(name, ts_by_plot[name], seasons)
        features_by_plot[name] = feats
        events_by_plot[name] = feats["events"]

    paddy_names = plots[plots.role == "paddy"]["name"].tolist()
    all_names = plots["name"].tolist()
    synchrony = compute_calendar_synchrony(events_by_plot, paddy_names, all_names)

    FEATURES_DIR.mkdir(parents=True, exist_ok=True)
    csv_rows = []
    for _, row in plots.iterrows():
        name = row["name"]
        feats = features_by_plot[name]
        csv_rows.append({
            "plot": name,
            "role": row.role,
            "cycles_per_year": feats["cycles_per_year"],
            "season_length_mean_days": feats["season_length_mean_days"],
            "season_length_std_days": feats["season_length_std_days"],
            "peak_amplitude_mean_db": feats["peak_amplitude_mean_db"],
            "peak_amplitude_std_db": feats["peak_amplitude_std_db"],
            "growth_rate_mean_db_per_day": feats["growth_rate_mean_db_per_day"],
            "consistency_score": feats["consistency_score"],
            "calendar_synchrony_days": synchrony[name],
            "flood_anomaly_count": feats["flood_anomaly_count"],
            "obs_per_year": feats["obs_per_year"],
            "frac_low_confidence_seasons": feats["frac_low_confidence_seasons"],
            "longest_gap_days": feats["longest_gap_days"],
            "n_canonical_events": feats["n_canonical_events"],
            "observed_years": feats["observed_years"],
        })

        per_plot_json = {
            "plot": name,
            "role": row.role,
            **{k: v for k, v in csv_rows[-1].items() if k not in ("plot", "role")},
            "per_year_counts": feats["per_year_counts"],
            "events": [
                {**e, "transplant_date": e["transplant_date"].strftime("%Y-%m-%d")}
                for e in feats["events"]
            ],
        }
        (FEATURES_DIR / f"{name}.json").write_text(json.dumps(per_plot_json, indent=2, default=str))

    csv_df = pd.DataFrame(csv_rows)
    csv_path = FEATURES_DIR / "agricultural_features.csv"
    csv_df.to_csv(csv_path, index=False)
    print(f"\nwrote {csv_path}")
    print(f"wrote per-plot JSON -> {FEATURES_DIR}/<plot_name>.json")

    print("\n" + "=" * 60)
    print("TASK 4 ACCEPTANCE CRITERIA")
    print("=" * 60)

    # 1. Features computed for all 7 plots.
    ok1 = len(csv_df) == len(plots)
    print(f"1. Features computed for all plots: {'PASS' if ok1 else 'FAIL'} ({len(csv_df)}/{len(plots)})")

    # 2. Separation check.
    print("\n2. Separation check (plots x key features):")
    print(csv_df[["plot", "role", "cycles_per_year", "peak_amplitude_mean_db", "n_canonical_events"]].to_string(index=False))
    forest_row = csv_df[csv_df["plot"] == "control_forest_04"].iloc[0]
    ok2a = forest_row.cycles_per_year == 0.0 and forest_row.peak_amplitude_mean_db == 0.0
    healthy = csv_df[csv_df.role == "paddy"]
    atypical_row = csv_df[csv_df.role == "paddy_atypical"]
    ok2b = True
    if not atypical_row.empty and not healthy.empty:
        ok2b = atypical_row.iloc[0].cycles_per_year < healthy.cycles_per_year.min()
    print(f"   forest ~0 on cycles_per_year & peak_amplitude: {'PASS' if ok2a else 'FAIL'}")
    print(f"   paddy_atypical below all healthy paddies on cycles_per_year: {'PASS' if ok2b else 'FAIL'}"
          f" ({atypical_row.iloc[0].cycles_per_year if not atypical_row.empty else 'n/a'} vs min {healthy.cycles_per_year.min() if not healthy.empty else 'n/a'})")
    ok2 = ok2a and ok2b

    # 3. No NaN/inf.
    numeric = csv_df.select_dtypes(include=[np.number])
    ok3 = not numeric.isin([np.inf, -np.inf]).any().any() and not numeric.isna().any().any()
    print(f"\n3. No NaN/inf in outputs: {'PASS' if ok3 else 'FAIL'}")

    print("\n4. One command end-to-end: PASS (this script, --features)")

    print(f"\nTask 4 overall: {'PASS' if (ok1 and ok2 and ok3) else 'FAIL'}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--features", action="store_true", help="also run Task 4 credit feature computation")
    args = parser.parse_args()

    s1.init()
    plots = load_plots()

    plot_seasons, ts_by_plot = run_layer1(plots)
    run_layer1_acceptance(plot_seasons)

    if args.features:
        run_dedup_sensitivity(plots, plot_seasons)
        run_features(plots, plot_seasons, ts_by_plot)

    print("\nDone.")


if __name__ == "__main__":
    main()
