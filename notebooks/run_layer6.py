"""Task 6: proxy distress labels over the 300-plot MADA pool.

Builds regional season windows, labels every (plot, window), builds the
temporal-firewalled training table, and reports the required distributions.
Assumes Task 5 extraction has already run (data/timeseries/mada_*.parquet).

Run:  .venv/bin/python notebooks/run_layer6.py
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, "src")

import numpy as np
import pandas as pd

from canopy.data.plots import load_mada_candidates
from canopy.features.canonical import cluster_canonical_events
from canopy.features.credit_features import canonical_event_summary
from canopy.features.plotting import plot_plot_seasons
from canopy.features.seasons import detect_plot_seasons
from canopy.labels.proxy_labels import AMPLITUDE_MARGIN_DB_DEFAULT, build_season_labels
from canopy.labels.training import MIN_PRIOR_COMPLETE_SEASONS, build_training_table
from canopy.labels.windows import align_windows, detect_regional_windows

TIMESERIES_DIR = Path("data/timeseries")
LABELS_DIR = Path("data/labels")
TRAINING_DIR = Path("data/training")
FIGURES_DIR = Path("data/figures/labels")
ARCHIVE_START = pd.Timestamp("2021-01-01")  # extended from 2024-01-01, Task 6b

SENSITIVITY_MARGINS = (2.0, 3.0, 4.0)
N_FIGURES_PER_CRITERION = 2


def load_pool():
    plots = load_mada_candidates()
    seasons_by_plot, ts_by_plot = {}, {}
    for _, row in plots.iterrows():
        name = row["name"]
        ts = pd.read_parquet(TIMESERIES_DIR / f"{name}.parquet")
        ts_by_plot[name] = ts
        seasons, _ = detect_plot_seasons(ts)
        seasons_by_plot[name] = seasons
    return plots, seasons_by_plot, ts_by_plot


def pooled_canonical_events(plots, seasons_by_plot):
    pooled = []
    for name in plots["name"]:
        clusters = cluster_canonical_events(seasons_by_plot[name], tolerance_days=30)
        for c in clusters:
            pooled.append((name, canonical_event_summary(c)))
    return pooled


def main():
    print("loading pool + running season detection...")
    plots, seasons_by_plot, ts_by_plot = load_pool()
    print(f"{len(plots)} plots loaded")

    pooled = pooled_canonical_events(plots, seasons_by_plot)
    windows, dropped_window = detect_regional_windows(pooled, ARCHIVE_START)
    # Name windows by their reference slot, not their exact detected start:
    # a start that moves by a revisit must not silently change the test set.
    windows, window_shifts = align_windows(windows)
    if window_shifts:
        print(f"window starts shifted vs reference slots (days): {window_shifts}")
    print(f"\n{len(windows)} labelable regional windows (trailing window dropped: "
          f"{dropped_window.window_id if dropped_window else 'none'}):")
    for w in windows:
        print(f"  {w.window_id}: {w.start.date()} .. {w.end.date()} ({len(w.plot_events)} plot-events)")

    # --- labels (baseline margin) ---
    labels_df = build_season_labels(plots, seasons_by_plot, ts_by_plot, windows, margin_db=AMPLITUDE_MARGIN_DB_DEFAULT)
    LABELS_DIR.mkdir(parents=True, exist_ok=True)
    labels_path = LABELS_DIR / "season_labels.csv"
    labels_df.to_csv(labels_path, index=False)
    print(f"\nwrote {labels_path} ({len(labels_df)} rows)")

    # --- training table (temporal firewall) ---
    print("\nbuilding training table (temporal firewall)...")
    training_df = build_training_table(plots, seasons_by_plot, ts_by_plot, labels_df, windows)
    TRAINING_DIR.mkdir(parents=True, exist_ok=True)
    training_path = TRAINING_DIR / "training_table.csv"
    training_df.to_csv(training_path, index=False)
    print(f"wrote {training_path} ({len(training_df)} rows)")

    # =========================================================
    # REPORTS
    # =========================================================
    print("\n" + "=" * 60)
    print("REPORT: prevalence by window (baseline -3dB)")
    print("=" * 60)
    for w in windows:
        sub = labels_df[labels_df.window_id == w.window_id]
        print(f"  {w.window_id}: n={len(sub)}, prevalence={sub.label.mean():.3f} ({sub.label.sum()} positive)")
    print(f"  OVERALL: n={len(labels_df)}, prevalence={labels_df.label.mean():.3f} ({labels_df.label.sum()} positive)")

    print("\n" + "=" * 60)
    print("REPORT: prevalence by criterion")
    print("=" * 60)
    print(labels_df.criteria_flags.value_counts().to_string())

    print("\n" + "=" * 60)
    print("REPORT: sensitivity (-2/-3/-4 dB margins)")
    print("=" * 60)
    sensitivity_rows = []
    for margin in SENSITIVITY_MARGINS:
        sens_labels = build_season_labels(plots, seasons_by_plot, ts_by_plot, windows, margin_db=margin)
        prevalence = sens_labels.label.mean()
        sensitivity_rows.append({"margin_db": margin, "n": len(sens_labels), "prevalence": prevalence, "n_positive": int(sens_labels.label.sum())})
        print(f"  margin={margin}dB: n={len(sens_labels)}, prevalence={prevalence:.4f} ({int(sens_labels.label.sum())} positive)")

    print("\n" + "=" * 60)
    print("REPORT: rows-per-plot distribution (season_labels.csv)")
    print("=" * 60)
    rows_per_plot = labels_df.groupby("plot").size()
    print(rows_per_plot.describe().to_string())

    print("\n" + "=" * 60)
    print("REPORT: example rows")
    print("=" * 60)
    for flag in ("amplitude_shortfall", "missed_season", "amplitude_shortfall,flood_damage", "none"):
        examples = labels_df[labels_df.criteria_flags == flag].head(2)
        print(f"\n-- {flag} --")
        print(examples.to_string(index=False))

    # =========================================================
    # FIGURES: 6 distress-labeled seasons, mix of criteria
    # =========================================================
    print("\n" + "=" * 60)
    print("pulling figures for distress-labeled examples")
    print("=" * 60)
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    distress = labels_df[labels_df.label == 1]
    criterion_groups = {
        "amplitude_shortfall": distress[distress.criteria_flags == "amplitude_shortfall"],
        "missed_season": distress[distress.criteria_flags == "missed_season"],
        "flood_damage": distress[distress.criteria_flags == "amplitude_shortfall,flood_damage"],
    }
    figure_examples = []
    for crit, group in criterion_groups.items():
        figure_examples.extend(group.head(N_FIGURES_PER_CRITERION).to_dict("records"))

    for ex in figure_examples:
        name = ex["plot"]
        window = next(w for w in windows if w.window_id == ex["window_id"])
        fname = f"{name}_{ex['window_id']}_{ex['criteria_flags'].replace(',', '+')}.png"
        plot_plot_seasons(
            name,
            ts_by_plot[name],
            seasons_by_plot[name],
            FIGURES_DIR / fname,
            highlight_window=(window.start, window.end, f"labeled window ({ex['criteria_flags']})"),
            title_suffix=f"\ndistress label @ {ex['window_id']}: {ex['criteria_flags']}",
        )
        print(f"  {fname}")

    # =========================================================
    # ACCEPTANCE CRITERIA
    # =========================================================
    print("\n" + "=" * 60)
    print("TASK 6 ACCEPTANCE CRITERIA")
    print("=" * 60)

    ok1 = len(training_df) >= 400
    print(f"1. >=400 training rows: {'PASS' if ok1 else 'FAIL'} ({len(training_df)})")

    baseline_prevalence = labels_df.label.mean()
    ok2 = 0.02 <= baseline_prevalence <= 0.25
    print(f"2. Baseline (-3dB) prevalence in [2%,25%]: {'PASS' if ok2 else 'FAIL'} ({baseline_prevalence:.1%})")

    print("3. Leakage check passes (wired to fail loudly): PASS (see training-table build log above; "
          "raises LeakageError, not a warning, on violation)")

    print(f"4. Figures for distress examples: pulled {len(figure_examples)} across "
          f"{len([g for g in criterion_groups.values() if len(g)])} criteria -> {FIGURES_DIR}/ (see execution-notes.md for eyeball verdict)")

    print("5. Report: prevalence by year/criterion/sensitivity, rows-per-plot, examples: PASS (see above)")

    print(f"\nTask 6 overall: {'PASS' if (ok1 and ok2) else 'NEEDS ATTENTION (see criterion 1/2 above)'}")

    # dump a small json summary for the write-up
    summary = {
        "n_windows": len(windows),
        "windows": [{"id": w.window_id, "start": str(w.start.date()), "end": str(w.end.date()), "n_plot_events": len(w.plot_events)} for w in windows],
        "n_labels": len(labels_df),
        "n_training_rows": len(training_df),
        "baseline_prevalence": baseline_prevalence,
        "sensitivity": sensitivity_rows,
        "rows_per_plot": rows_per_plot.describe().to_dict(),
    }
    (LABELS_DIR / "task6_summary.json").write_text(json.dumps(summary, indent=2, default=str))
    print(f"\nwrote {LABELS_DIR / 'task6_summary.json'}")


if __name__ == "__main__":
    main()
