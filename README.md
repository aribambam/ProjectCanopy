# Project Canopy

**Mobile Analytics-Based Alternative Credit Scoring for Underserved Malaysian Smallholder Farmers**

Final-year project. Goal: make smallholder farms financially legible to lenders the way
mobile-wallet data made urban consumers legible — using free satellite archives
(Sentinel-1 radar + Sentinel-2 optical) fused with mobile behavioral features.

**What this is.** A working demonstration of a credit-scoring system for paddy smallholders in the
MADA scheme: real satellite data (Part 1) plus simulated phone data (Part 2), showing how the model
would decide if a lender had both. It is not validated for lending and makes no claim to score real
farmers: no repayment data and no real phone data were available to the project.

## Current state (8 Nov 2026)

| Part | What is served | Where |
|------|----------------|-------|
| Satellite score | 1D CNN on each 250 m block's radar history (`cnn_seq_feat`), inputs cut 90 days before the season. Fresh hold-out within-season AUC 0.737 / 0.694 (2024 / 2025); it ties an untrained dip-depth rule. The pre-registered E4 test on the 2026 season decides which is served (`docs/preregistration-2026-11-01.md`); `CANOPY_SERVED_MODEL=dip` serves the rule. | `notebooks/run_layer9.py`, `notebooks/run_dip_serving.py` |
| Phone part (simulated) | Each block's current holder (farmer register + land holdings) has 6 Findex 2024 answers and 8 features from a simulated 12-month prepaid history. Weights are fitted in the same simulated world the applicants come from; no smartphone = no push. | `notebooks/mobile_weights.py`, then `notebooks/mobile_farmers.py` |
| Decision | Satellite log-odds + phone push, re-rank the 574 scored blocks, decline the riskiest 5% (29); an officer confirms each decline. Ten blocks with too little radar history are held back for a person. | `src/canopy/reports/decide.py` (tested; the dashboard mirrors it) |
| Dashboard | Portfolio (Decide and Monitor phases) and How it's built | `notebooks/run_dashboard.py`, or launchd on :8001 |

Every result, decision and correction is dated in `docs/execution-notes.md`; pre-registered tests are in
`docs/preregistration-*.md`. Sections below that describe older steps (Tasks 7, 8 and the economics layer)
are kept for the record and marked where they are superseded.

## Architecture

| Layer | What it does | Status |
|-------|--------------|--------|
| 1 — Agricultural data pipeline | Sentinel-1 SAR (Sentinel-2 for label checks) → per-plot seasonal features via Google Earth Engine | done |
| 2 — Labels & scoring models | Proxy-label generation (satellite-observed distress); production model since 2026-10-12 is a 1D CNN on the raw 2-year radar curve + 9 measurements + past missed seasons, with occlusion explanations | done |
| 3 — Reporting | Deterministic narratives (no LLM in the path) + lender dashboard | done (demo) |

Target region for the technical work: **Kedah rice bowl (MADA irrigation scheme)**.
Kelantan and Johor are discussed as extensions, not implemented.

## Running the Layer 1 pipeline

```
PYTHONPATH=src ~/.venvs/canopy/bin/python notebooks/run_layer1.py             # extraction + season detection
PYTHONPATH=src ~/.venvs/canopy/bin/python notebooks/run_layer1.py --features   # also runs Task 4 credit features
```

The base command extracts dual-orbit Sentinel-1 series per plot
(`data/timeseries/`), detects seasons (`data/seasons/`), and writes one
figure per plot (`data/figures/`). `--features` additionally re-runs the
canonical cross-track clustering sensitivity check, computes the Task 4
credit features (`docs/sentinel1-feature-set.md` #1–8), and writes
`data/features/agricultural_features.csv` plus one `data/features/<plot>.json`
per plot with a per-year breakdown. See `docs/execution-plan.md` and
`docs/execution-notes.md` for the detection algorithm, feature definitions,
and the Mastermind review history behind current thresholds.

## Running the Task 5 scale-up (584 plots)

```
PYTHONPATH=src ~/.venvs/canopy/bin/python notebooks/sample_mada_plots.py     # regenerate config/plots_mada.csv (rarely needed, fixed seed)
PYTHONPATH=src ~/.venvs/canopy/bin/python notebooks/run_bulk_extraction.py   # server-side bulk extraction, resumable
PYTHONPATH=src ~/.venvs/canopy/bin/python notebooks/run_layer5.py            # season detection + features over the pool
```

`plots_mada.csv` holds 584 auto-sampled, *unverified* candidate plots (300 from Task 5, plus the other 284 qualifying grid points added 2026-10-03)
(role `paddy_candidate`) across the Kedah rice bowl — kept separate from
the 7 hand-picked/verified plots in `plots.csv`. `run_bulk_extraction.py`
uses `reduceRegions` batched server-side (not a per-plot `getInfo` loop);
full extraction is ~2 minutes and safe to re-run (skips already-cached
plots). `run_layer5.py` runs the same season-detection/feature code as
`run_layer1.py --features`, writing
`data/features/agricultural_features_mada.csv` and
`data/features/mada/<plot>.json`, plus a sample of figures in
`data/figures/mada/`. See `docs/execution-notes.md` (Task 5) for the
sampling methodology and distribution report.

## Running the Task 6 proxy labels

```
PYTHONPATH=src ~/.venvs/canopy/bin/python notebooks/run_layer6.py
```

Builds regional season windows from the plot pool's pooled transplant
dates, labels every (plot, window) per
`docs/proxy-label-methodology.md`/`docs/execution-plan.md` Task 6, and
writes `data/labels/season_labels.csv` (every labeled row) and
`data/training/training_table.csv` (the temporally-firewalled subset —
Layer 2's direct input, features computed only from observations strictly
before each window's start). No Earth Engine calls — reuses Task 5's
cached timeseries. See `docs/execution-notes.md` (Task 6) for the window-
detection methodology, label criteria, leakage-check design, and the
training-row-count shortfall under mastermind review (resolved in Task 6b
by extending the archive to 2021).

## Running the Task 7 credit-risk models

```
PYTHONPATH=src ~/.venvs/canopy/bin/python notebooks/run_layer7.py
```

Trains LogReg / XGBoost / feedforward NN on `data/training/training_table.csv`
(window 2022-10-04 excluded from the primary run per Mastermind ruling —
see `docs/execution-notes.md` Task 6b), with hyperparameters selected via
grouped-by-plot CV on training windows only, then evaluates a genuine
temporal holdout (train through 2024-10-17, test on the two 2025 windows)
exactly once. Also runs a spatial leave-block-out CV, the two required
ablations (± window 2022-10-04, ± the observation-quality feature family),
and SHAP explainability on the final XGBoost. Saves models to
`data/models/*.joblib`, full metrics to `data/models/metrics.json`, and a
SHAP summary figure to `data/models/shap_summary.png`. See
`docs/execution-notes.md` (Task 7) for the full results, including an
investigated red flag in feature attribution.

## Running the Task 8 mobile-analytics sensitivity study (superseded)

*Superseded on 5–8 Nov 2026 by the simulated applicants and phone weights below; kept for the record.*

```
PYTHONPATH=src ~/.venvs/canopy/bin/python notebooks/run_layer8.py
```

**Makes no empirical claim that mobile behavioral signal exists** — it
generates synthetic mobile features (`src/canopy/mobile/generator.py`)
calibrated to a controlled, assumed correlation-with-distress `rho`, fuses
them with the Task 7 headline (11-feature) satellite set, and reruns the
exact Task 7 pipeline (same temporal split, same grouped CV, same
metrics) across a `rho` grid with 5 seeds each, to show what such a signal
WOULD be worth if it existed at that strength. Outputs:
`data/mobile/lift_curve.csv`, `data/mobile/achieved_correlations.csv`,
`data/figures/mobile_lift_curve.png` (delta AUC-ROC / PR-AUC vs. rho). See
`docs/execution-notes.md` (Task 8) for the full results and the
conditional-simulation disclosure this task is built around.

## The phone part: simulated applicants and weights (since 2026-11-07)

```
PYTHONPATH=src ~/.venvs/canopy/bin/python notebooks/holdout_past_labels.py   # past labels of the hold-out boxes (no 2026 season)
PYTHONPATH=src ~/.venvs/canopy/bin/python notebooks/mobile_weights.py        # the fusion weights (~1 min)
PYTHONPATH=src ~/.venvs/canopy/bin/python notebooks/mobile_farmers.py --excel "<path>.xlsx"   # applicants + records workbook
```

Everything here is SIMULATED and labelled so on the dashboard. `mobile_weights.py` makes training rows exactly like
the applicants: each simulated farmer has a hidden reliability that shapes their seasons and their phone use, and the
link is set so phone data alone sorts known bad seasons at an assumed strength (AUC 0.60 or 0.68, from other countries'
studies; 0.76 is out of reach with these inputs). The fusion logistic regression then learns each input's weight next
to the satellite score. `mobile_farmers.py` builds the farmer register, land holdings (5% of blocks change holder,
assumed), a monthly prepaid panel (shapes from Kaggle "Delinquency Telecom", level RM28/month), and the applicants as of
1 Nov 2026, with each scored block's decline frequency over 100 draws. Raw Kaggle and Findex files stay local
(`data/external/`, gitignored; Findex microdata is never redistributed).

## Model selection after Task 7 (2026-10-11/12)

```
PYTHONPATH=src ~/.venvs/canopy/bin/python notebooks/model_bakeoff.py      # 6 learners x 2 feature sets on the 584 boxes
PYTHONPATH=src ~/.venvs/canopy/bin/python notebooks/sample_dense_plots.py  # 4,756 training-only boxes (333 m grid)
PYTHONPATH=src ~/.venvs/canopy/bin/python notebooks/extract_dense.py       # their radar series
PYTHONPATH=src ~/.venvs/canopy/bin/python notebooks/deep_bakeoff.py        # CNN vs logistic regression, pre-set adoption rule
PYTHONPATH=src ~/.venvs/canopy/bin/python notebooks/deep_holdout.py --serving   # fresh cross-fitted hold-out, everything cut 90 days ahead (69 tiles)
```

Every script fixes its settings and decision rule in its header before any
result. The adopted model is the CNN (`src/canopy/models/sequence.py`,
`cnn_seq_feat`): fresh hold-out within-season AUC 0.737 / 0.694 (2024 / 2025)
with every input cut 90 days before the window, as at serving, on labels with
the merged-season guard (pre-registered in `docs/preregistration-2026-10-30.md`,
tests A1 and C2), against 0.65–0.67 for logistic regression: better in both
years, beyond sampling doubt against both logistic models in 2024 only (NOT
CONFIRMED overall). Those figures and that verdict use the first training, as
fixed in advance. Averaged over 3 separate trainings the CNN scores 0.735 / 0.726
(2024 trainings 0.737, 0.729, 0.739; 2025 trainings 0.694, 0.728, 0.756), so the
2025 figure of a single run depends on training luck by about ±0.03.
A no-training rule, how close a block's past flood dips sat to the -21 dB
detection line, scores 0.709 / 0.695: the CNN does not beat it beyond
sampling doubt. Full tables in
`docs/execution-notes.md`.

## Running the Task 9 reports + dashboard (Layer 3, thin demo)

```
PYTHONPATH=src ~/.venvs/canopy/bin/python notebooks/run_layer9.py     # score all 584 plots, route, generate narratives, run faithfulness test
PYTHONPATH=src ~/.venvs/canopy/bin/python notebooks/run_dashboard.py   # serve the dashboard at http://127.0.0.1:8000/
```

Deliberately the thinnest layer — legible to a loan officer, not a
product. `run_layer9.py` loads the served CNN (`data/models/cnn_served.pt`;
`--refit` retrains it, ~15 min, on 30,511 labelled seasons from 5,312 boxes,
curves ending 90 days before each window), scores all 584 mada plots
as-of-today, writes per-plot occlusion explanations
(`data/scores/contributions.csv`), applies the confidence-routing layer
(routing v2: no planting in the last two seasons, < 2 completed seasons, or
< 20 ascending passes in 12 months → `manual_review`, no displayed score),
renders a fully deterministic narrative per plot (no LLM — an
optional wording-only polish pass exists strictly behind an
`ANTHROPIC_API_KEY` check), and runs the faithfulness unit test
(`tests/test_narrative_faithfulness.py`) as part of the same command —
it fails loudly if any narrative's numbers or directional language drift
from its source data. `run_dashboard.py` serves a single static HTML/JS
page (no build chain) over a small FastAPI backend reading only
`data/scores/*` and cached VH figures — no Earth Engine calls at serve
time. See `docs/execution-notes.md` (Task 9) for the full results,
including two investigated red flags in the scoring/routing pipeline
(one directly analogous to Task 7's).

## Weekly refresh (2026-11-06)

```
scripts/install_schedule.sh          # launchd: refresh every Sunday at 3 am (Malaysia time) + dashboard on :8001
PYTHONPATH=src ~/.venvs/canopy/bin/python notebooks/refresh.py --status
scripts/install_schedule.sh --remove # take both jobs off
```

`notebooks/refresh.py` adds the new Sentinel-1 readings for the 584 served blocks and re-runs seasons, labels, scores,
routing, written reports (with the faithfulness test), the dip rule's files and the this-season score. It works in a dated
copy, `data/live/snapshots/<date>/`, and only points `data/live/current` at it after its checks pass (all blocks scored,
radar not older, no file outside the copy changed); the research files and `data/e4` are never touched. The dashboard
serves `data/live/current` when it exists. **New radar waits for E4**: until E4 settles (7 Dec 2026 at the latest, or
`refresh.py --e4-settled "note"`), a run only checks that Earth Engine answers. `--dry-run` runs everything on the
radar already held and compares with today's files; `--check-fetch` re-fetches held readings and compares;
`--rebuild-only` re-runs the pipeline on held radar and goes live. Not refreshed: the plot layer's own radar, the models
(a notice says when a new season can be labelled) and the phone applicants. Logs: `data/refresh/logs/`.

Monitoring (`canopy.evaluation.stability`): every run compares today's inputs with a frozen training baseline (PSI) and
back-tests any season whose outcomes have come in; `refresh.py --baseline` freezes the baseline. The replay
`notebooks/drift_replay.py` trains on 2018–2020 and scores 2021–2025 to show what a regime change does.

## Running the decision-economics layer (post-build; XGBoost era)

*Describes the Task 7 XGBoost predictions. The served model's economics are on the dashboard: the hold-out profit
change at the 5% cut, the share of declined blocks that farmed normally, and the loss above which declining pays
(`api._headline_policy`, `api._false_declines`; terms in `src/canopy/models/economics.py`).*

```
PYTHONPATH=src ~/.venvs/canopy/bin/python notebooks/run_economics.py
```

Re-expresses the Task 7 headline (11-feature) temporal-holdout predictions
in lender economics: portfolio profit vs approval cutoff under documented
demo loan assumptions (RM3,000 principal, 6% margin, 40% loss-given-distress;
3×3 sensitivity grid). Reproduces the exact holdout predictions from the
hyperparameters recorded in `data/models/metrics.json` and aborts if the
reproduced AUC/PR-AUC differ — the economics must describe the same
predictions Task 7 published. Applies the optimal policy to the production
scores by approval RATE (raw cutoffs don't transfer across the refit score
scale — see the note in the script). Outputs
`data/economics/{profit_curves.csv,summary.json}` and
`data/figures/economics_profit_curve.png`. Monetary parameters are demo
defaults pending the loan-officer interview.

## Key methodology documents

- [`docs/proxy-label-methodology.md`](docs/proxy-label-methodology.md) — how we obtain
  defensible outcome labels without lender repayment data
- [`docs/sentinel1-feature-set.md`](docs/sentinel1-feature-set.md) — radar-derived
  per-plot features and the physics behind them

## Repository layout

```
src/canopy/
  data/       # Earth Engine extraction (Sentinel-1, Sentinel-2, weather)
  features/   # per-plot, per-season feature engineering
  labels/     # proxy-label (distress) generation
  models/     # candidate learners, the CNN (sequence.py)
  evaluation/ # robustness harness, dense boxes, rank stability
  reports/    # scoring, routing, narratives, dashboard
docs/         # methodology (feeds thesis chapters)
notebooks/    # exploration and figures
data/         # local artifacts — gitignored, never commit raw imagery
```

## Setup

1. Python 3.11. The environment lives outside the (cloud-synced) project folder: `python3.11 -m venv ~/.venvs/canopy`,
   then `~/.venvs/canopy/bin/pip install -r requirements-lock.txt` (exact versions behind the reported results;
   `requirements.txt` gives the loose ranges). The `.venv` file in the repo only records that path.
   Commands run from the repo root as `PYTHONPATH=src ~/.venvs/canopy/bin/python ...`.
2. Register for Google Earth Engine (free academic tier):
   <https://code.earthengine.google.com/register> — choose *Unpaid usage / Academia & research*
3. Authenticate locally: `earthengine authenticate`
