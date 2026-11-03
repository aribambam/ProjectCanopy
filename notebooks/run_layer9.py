"""Task 9: Layer 3 — reports + lender dashboard, thin demo.

Deliberately the thinnest layer: a demo that makes the pipeline legible to
a loan officer, not a product. One command runs the full pipeline
(scoring -> confidence routing -> narratives -> faithfulness test); the
dashboard is started separately (see README) since it's a long-running
server, not a batch step.

Run:  .venv/bin/python notebooks/run_layer9.py
"""

import argparse
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, "src")

import numpy as np
import pandas as pd

from canopy.data.plots import load_mada_candidates
from canopy.reports.block_facts import BLOCK_FACTS, write_block_facts
from canopy.reports.confidence import assign_routes
from canopy.reports.narrative import render_narrative, risk_level
from canopy.reports.scoring import (N_TOP_DRIVERS, SERVED_CNN_PATH, fit_served_cnn, load_served_cnn, score_plots,
                                     serving_cutoff, serving_inputs)

FEATURES_PATH = Path("data/features/agricultural_features_mada.csv")
SCORES_DIR = Path("data/scores")
FIGURES_MADA_DIR = Path("data/figures/mada")

# Fields walked through in the docs. Picked under the July model as clear
# approve / clear flag / borderline; those roles no longer hold (routing v2
# holds back 0072 and 0086; the CNN ranks 0117 mid-pack), so they are tagged
# neutrally and the dashboard shows each one's live rank instead.
WORKED_EXAMPLES = {
    "mada_0117": "example",
    "mada_0072": "example",
    "mada_0086": "example",
}


def routing_inputs(features_df):
    """Columns routing v2 needs: ascending passes in the 12 months before the
    last reading, and whether the field's two most recent resolved seasons
    were both missed (from data/labels/season_labels.csv)."""
    out = features_df[["plot", "n_canonical_events"]].copy()
    asc = {}
    for name in out["plot"]:
        ts = pd.read_parquet(Path("data/timeseries") / f"{name}.parquet")
        recent = ts[ts["date"] > ts["date"].max() - pd.Timedelta(days=365)]
        asc[name] = int((recent["orbit_pass"] == "ASCENDING").sum())
    labels = pd.read_csv("data/labels/season_labels.csv").sort_values("window_end")
    last2 = labels.groupby("plot")["criteria_flags"].apply(
        lambda f: len(f) >= 2 and (f.iloc[-2:] == "missed_season").all())
    out["asc_readings_12m"] = out["plot"].map(asc)
    out["last2_missed"] = out["plot"].map(last2).fillna(False).astype(bool)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--refit", action="store_true", help="retrain the served CNN")
    args = ap.parse_args()
    SCORES_DIR.mkdir(parents=True, exist_ok=True)
    features_df = pd.read_csv(FEATURES_PATH)
    print(f"loaded features for {len(features_df)} plots")

    # === 9a: production-style scoring pass ===
    print("\n" + "=" * 60)
    print("9a: production scoring pass (CNN, adopted 2026-10-11)")
    print("=" * 60)
    if args.refit or not SERVED_CNN_PATH.exists():
        model, meta = fit_served_cnn()
    else:
        model, meta = load_served_cnn()
        print(f"  loaded {SERVED_CNN_PATH} (trained {meta['n_training_rows']} seasons, lead {meta['lead_days']} days); "
              "--refit to retrain")
    ts_by_plot = {p: pd.read_parquet(Path("data/timeseries") / f"{p}.parquet") for p in features_df["plot"]}
    cutoff = serving_cutoff(ts_by_plot)
    if str(cutoff.date()) != meta["serving_cutoff"]:
        print(f"  WARNING: radar archive now ends {cutoff.date()}, model was trained for {meta['serving_cutoff']}; --refit")
    seqs, scalars = serving_inputs(features_df, ts_by_plot, pd.read_csv("data/labels/season_labels.csv"), cutoff)
    scored, contributions, excluded_drivers = score_plots(features_df, model, seqs, scalars, cutoff)
    (SCORES_DIR / "excluded_drivers.json").write_text(json.dumps({
        "excluded_features": excluded_drivers,
        "reason": "near-zero variance across this scoring batch (see scoring.py DRIVER_VARIANCE_FLOOR) "
                  "-- can't explain why any plot differs from another today.",
    }, indent=2))
    if excluded_drivers:
        print(f"  (excluded from driver display: {excluded_drivers} -- see data/scores/excluded_drivers.json)")
    # every part's contribution, for the dashboard's case-file chart
    contributions.to_csv(SCORES_DIR / "contributions.csv", index=False)
    print(f"wrote {SCORES_DIR / 'contributions.csv'} (curve stretches + measurements, log-odds vs a typical field)")

    # === 9b: confidence routing ===
    print("\n" + "=" * 60)
    print("9b: confidence routing")
    print("=" * 60)
    routes = assign_routes(routing_inputs(features_df))
    print(routes["route"].value_counts().to_string())

    merged = scored.merge(routes, on="plot")
    auto = merged["route"] == "auto"
    merged["risk_share"] = None
    merged.loc[auto, "risk_share"] = merged.loc[auto, "p_distress"].rank(ascending=False, method="first") / auto.sum()

    # === 9c: deterministic narratives ===
    print("\n" + "=" * 60)
    print("9c: deterministic narrative generation")
    print("=" * 60)
    narratives = {}
    final_rows = []
    for _, row in merged.iterrows():
        # driver_*_shap keeps its old column name; since 2026-10-11 it holds the
        # CNN's contribution (log-odds change vs a typical field, scoring.score_plots).
        drivers = [
            {"feature": row[f"driver_{i}_feature"], "shap_value": row[f"driver_{i}_shap"]}
            for i in range(1, N_TOP_DRIVERS + 1)
        ]
        scored_row = {
            "plot": row["plot"], "route": row["route"], "route_reasons": row["route_reasons"],
            "p_distress": row["p_distress"], "drivers": drivers, "risk_share": row["risk_share"],
        }
        narrative = render_narrative(scored_row)
        narratives[row["plot"]] = narrative

        final_rows.append({
            "plot": row["plot"],
            "p_distress": row["p_distress"] if row["route"] == "auto" else None,
            "risk_level": narrative["risk_level"],
            "route": row["route"],
            "route_reasons": row["route_reasons"],
            "driver_1_feature": row["driver_1_feature"], "driver_1_shap": row["driver_1_shap"],
            "driver_2_feature": row["driver_2_feature"], "driver_2_shap": row["driver_2_shap"],
            "driver_3_feature": row["driver_3_feature"], "driver_3_shap": row["driver_3_shap"],
            "worked_example": WORKED_EXAMPLES.get(row["plot"]),
        })

    scores_out = pd.DataFrame(final_rows)
    scores_path = SCORES_DIR / "scores.csv"
    scores_out.to_csv(scores_path, index=False)
    print(f"wrote {scores_path} ({len(scores_out)} plots)")

    (SCORES_DIR / "narratives.json").write_text(json.dumps(narratives, indent=2, default=str))
    print(f"wrote {SCORES_DIR / 'narratives.json'}")

    write_block_facts(scores_out["plot"].tolist(), Path("data/timeseries"), Path("data/features/mada"))
    print(f"wrote {BLOCK_FACTS}")

    for name in WORKED_EXAMPLES:
        if name not in narratives:
            print(f"  WARNING: worked example {name} not found in scored plots")
        elif not (FIGURES_MADA_DIR / f"seasons_{name}.png").exists():
            print(f"  note: {name} has no cached VH figure yet (dashboard will handle missing images)")

    # === faithfulness unit test, run in this one-command flow ===
    print("\n" + "=" * 60)
    print("Faithfulness unit test (tests/test_narrative_faithfulness.py)")
    print("=" * 60)
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "tests/test_narrative_faithfulness.py", "-v"],
        cwd=Path(__file__).resolve().parents[1],
    )
    if result.returncode != 0:
        print("\nFAITHFULNESS TEST FAILED — stopping, not proceeding to claim Task 9 done.")
        sys.exit(1)

    # === acceptance criteria summary ===
    print("\n" + "=" * 60)
    print("TASK 9 ACCEPTANCE CRITERIA (batch portion)")
    print("=" * 60)
    n_manual = int((scores_out["route"] == "manual_review").sum())
    n_auto = int((scores_out["route"] == "auto").sum())
    n_expected = len(load_mada_candidates())
    print(f"1. All {len(scores_out)} plots scored: {'PASS' if len(scores_out) == n_expected else 'FAIL'} (registry has {n_expected})")
    print("2. Faithfulness unit test passes in this flow: PASS (see above)")
    print(f"3. Confidence routing active: PASS ({n_manual} manual_review, {n_auto} auto)")
    print("4-5. Dashboard/screenshots: see notebooks/run_dashboard.py + README")


if __name__ == "__main__":
    main()
