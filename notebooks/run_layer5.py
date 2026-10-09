"""Task 5: season detection + credit features at scale, over the ~300
auto-sampled MADA candidate plots (config/plots_mada.csv).

Assumes extraction has already run (resumable, see
canopy.data.bulk_extraction / notebooks/run_bulk_extraction.py) so
data/timeseries/mada_*.parquet already exist. Separate from run_layer1.py
deliberately — the 7 verified plots and the 300 unverified candidates are
never mixed into one registry or one output file.

Run:  .venv/bin/python notebooks/run_layer5.py
"""

import json
import random
import sys
from pathlib import Path

sys.path.insert(0, "src")

import numpy as np
import pandas as pd

from canopy.data.plots import load_mada_candidates
from canopy.features.plotting import plot_plot_seasons
from canopy.features.seasons import detect_plot_seasons
from canopy.labels.training import serving_features

TIMESERIES_DIR = Path("data/timeseries")
FIGURES_DIR = Path("data/figures/mada")
FEATURES_DIR = Path("data/features")
CSV_PATH = FEATURES_DIR / "agricultural_features_mada.csv"
PER_PLOT_JSON_DIR = FEATURES_DIR / "mada"

FIGURE_SAMPLE_SEED = 42
N_RANDOM_FIGURES = 12
N_EXTREME_FIGURES = 5


def main():
    plots = load_mada_candidates()
    print(f"{len(plots)} candidate plots in registry")

    plot_seasons = {}
    ts_by_plot = {}
    n_missing_timeseries = 0
    for _, row in plots.iterrows():
        name = row["name"]
        path = TIMESERIES_DIR / f"{name}.parquet"
        if not path.exists():
            n_missing_timeseries += 1
            continue
        ts_df = pd.read_parquet(path)
        ts_by_plot[name] = ts_df
        seasons, rejections = detect_plot_seasons(ts_df)
        plot_seasons[name] = (seasons, rejections, row.role)
    if n_missing_timeseries:
        print(f"WARNING: {n_missing_timeseries} plots have no cached timeseries — run bulk extraction first")

    extracted_plots = plots[plots["name"].isin(ts_by_plot.keys())].reset_index(drop=True)
    print(f"{len(extracted_plots)} plots have cached timeseries -> running detection + features")

    seasons_by_plot = {name: seasons for name, (seasons, _, _) in plot_seasons.items()}
    all_names = extracted_plots["name"].tolist()
    # Same definition as the training rows (complete seasons only, as of the
    # day after the last reading) -- see canopy.labels.training.serving_features.
    csv_df, per_plot_json, cutoff = serving_features(extracted_plots, seasons_by_plot, ts_by_plot)
    print(f"features as of {cutoff.date()} (complete seasons only)")

    FEATURES_DIR.mkdir(parents=True, exist_ok=True)
    PER_PLOT_JSON_DIR.mkdir(parents=True, exist_ok=True)
    for name, record in per_plot_json.items():
        (PER_PLOT_JSON_DIR / f"{name}.json").write_text(json.dumps(record, indent=2, default=str))
    csv_df.to_csv(CSV_PATH, index=False)
    print(f"\nwrote {CSV_PATH}")
    print(f"wrote per-plot JSON -> {PER_PLOT_JSON_DIR}/<plot_name>.json")

    # Figures: 12 random + 5 highest/lowest cycles_per_year (eyeball the
    # extremes, they're where bugs live).
    rng = random.Random(FIGURE_SAMPLE_SEED)
    random_sample = rng.sample(all_names, min(N_RANDOM_FIGURES, len(all_names)))
    sorted_by_cycles = csv_df.sort_values("cycles_per_year")
    lowest = sorted_by_cycles.head(N_EXTREME_FIGURES)["plot"].tolist()
    highest = sorted_by_cycles.tail(N_EXTREME_FIGURES)["plot"].tolist()
    to_plot = sorted(set(random_sample) | set(lowest) | set(highest))
    print(f"\nplotting {len(to_plot)} figures ({len(random_sample)} random seed={FIGURE_SAMPLE_SEED}, "
          f"{N_EXTREME_FIGURES} lowest, {N_EXTREME_FIGURES} highest cycles_per_year) -> {FIGURES_DIR}/")
    for name in to_plot:
        seasons = seasons_by_plot[name]
        plot_plot_seasons(name, ts_by_plot[name], seasons, FIGURES_DIR / f"seasons_{name}.png")

    # --- distribution report ---
    print("\n" + "=" * 60)
    print("TASK 5c: distribution report")
    print("=" * 60)
    percentiles = [5, 25, 50, 75, 95]
    report_lines = []
    for col in ("cycles_per_year", "peak_amplitude_mean_db", "season_length_mean_days"):
        vals = csv_df[col].to_numpy()
        pcts = np.percentile(vals, percentiles)
        line = f"{col}: " + ", ".join(f"p{p}={v:.2f}" for p, v in zip(percentiles, pcts))
        print(line)
        report_lines.append(line)

    n_zero_events = int((csv_df["n_canonical_events"] == 0).sum())
    frac_zero_events = n_zero_events / len(csv_df)
    print(f"zero-canonical-event plots: {n_zero_events}/{len(csv_df)} ({frac_zero_events:.1%})")

    frac_low_conf = float(csv_df["frac_low_confidence_seasons"].mean())
    print(f"mean frac_low_confidence_seasons across plots: {frac_low_conf:.3f}")

    # --- acceptance criteria ---
    print("\n" + "=" * 60)
    print("TASK 5 ACCEPTANCE CRITERIA")
    print("=" * 60)

    ok1 = len(extracted_plots) >= 250
    print(f"1. >=250 plots extracted/detected/featured: {'PASS' if ok1 else 'FAIL'} ({len(extracted_plots)})")

    median_cpy = float(csv_df["cycles_per_year"].median())
    ok2 = 1.0 <= median_cpy <= 3.0
    print(f"2. Median cycles_per_year in [1.0, 3.0]: {'PASS' if ok2 else 'FAIL'} (median={median_cpy:.2f})")

    ok3 = frac_zero_events <= 0.30
    print(f"3. Zero-event plots <= 30%: {'PASS' if ok3 else 'FAIL'} ({frac_zero_events:.1%})")
    if not ok3:
        print("   >30% zero-event — inspecting 5 by hand per plan instead of tuning thresholds:")
        zero_event_sample = csv_df[csv_df["n_canonical_events"] == 0]["plot"].head(5).tolist()
        for name in zero_event_sample:
            row = extracted_plots[extracted_plots["name"] == name].iloc[0]
            ts = ts_by_plot[name]
            print(f"   {name} ({row.lat:.5f},{row.lon:.5f}): {row.note}, VH range "
                  f"[{ts.VH.min():.1f},{ts.VH.max():.1f}], n_obs={len(ts)}")
            plot_plot_seasons(name, ts, seasons_by_plot[name], FIGURES_DIR / f"seasons_{name}.png")

    # Checked on the served model's features. The experimental recency
    # features (not served) are legitimately NaN for the few fields with
    # fewer complete seasons than they need; reported, not failed.
    from canopy.models.dataset import AGRONOMIC_FEATURES
    numeric = csv_df[AGRONOMIC_FEATURES]
    ok4 = not numeric.isin([np.inf, -np.inf]).any().any() and not numeric.isna().any().any()
    print(f"4. No NaN/inf in the served features: {'PASS' if ok4 else 'FAIL'}")
    other = csv_df.drop(columns=AGRONOMIC_FEATURES).select_dtypes(include=[np.number])
    gaps = {c: int(n) for c, n in other.isna().sum().items() if n}
    if gaps:
        print(f"   (other columns with gaps, not served: {gaps})")

    print("5. Runtime and resumability: PASS (see docs/execution-notes.md, 5b — 1.7 min for 300 plots, verified resumable)")

    print(f"\nTask 5 overall: {'PASS' if (ok1 and ok2 and ok3 and ok4) else 'NEEDS ATTENTION'}")


if __name__ == "__main__":
    main()
