# Execution Plan — Layer 1: Extraction & Season Detection

Briefing for the implementing session. Read fully before writing any code.
Architecture context: `README.md`; science context: `docs/sentinel1-feature-set.md`
and `docs/proxy-label-methodology.md`. Follow this plan; where it conflicts with
your instincts, the plan wins unless evidence says otherwise (see Escalation).

## Environment (already working — do not re-setup)

- Python: `.venv/bin/python` (3.11). NEVER system python3 (3.9, broken deps).
- Earth Engine: authenticated. Always `ee.Initialize(project="project-canopy-499215")`
  — `canopy.data.sentinel1.init()` does this.
- Run from repo root with `sys.path.insert(0, "src")` (see `notebooks/demo_plot_extraction.py`).
- `/data/` is gitignored (anchored — do not change to `data/`, that pattern
  previously swallowed `src/canopy/data/`). Artifacts go in `data/`, code in `src/`.

## Ground rules

- Small steps, run after each, look at outputs. For figures: actually Read the PNG.
- Keep GEE queries per-plot `reduceRegion` at `scale=10` with `.getInfo()` —
  fine at this scale. NEVER use Export tasks or fetch raw imagery.
- Don't refactor `sentinel1.py` beyond what tasks require.
- Commit only when the user asks.

## Task 1 — Plot registry

Create `config/plots.csv` (tracked in git) + a loader in `src/canopy/data/plots.py`
returning a DataFrame. Columns: `name,lat,lon,role,note`.

```
kedah_north_01,6.328474,100.289434,paddy,user-picked; WorldCover 99.7% cropland
kedah_alor_02,6.214722,100.297760,paddy,user-picked; 100% cropland
kedah_gurun_03,5.947846,100.384723,paddy,user-picked; 97.6% cropland
control_forest_04,6.345113,100.611815,control,user-picked; 100% trees — negative control
kedah_A,6.205000,100.385000,paddy,demo plot; 100% cropland
kedah_B,6.300000,100.330000,paddy,demo plot; 100% cropland
kedah_C,5.985000,100.420000,paddy,demo plot; 100% cropland
```

## Task 2 — Dual-orbit extraction

`sentinel1.s1_timeseries()` already takes `orbit_pass`. Extract BOTH
`"ASCENDING"` and `"DESCENDING"` per plot, 2024-01-01 → today.

Critical physics constraint: **never merge ascending and descending into one
series** — different viewing angles produce level shifts that mimic crop change.
Same applies within a pass direction if multiple `relativeOrbitNumber_start`
values cover a plot: the series key is `(plot, orbit_pass, relative_orbit)`.
Group accordingly; treat each track as an independent witness of the same field.

Save per plot to `data/timeseries/<plot_name>.parquet` (one file, columns:
date, VV, VH, orbit_pass, relative_orbit).

## Task 3 — Season detection (the heart; take the most care here)

Input: one (plot, track) VH series in dB, spacing ~12–24 days.
Output: list of season objects.

Algorithm:
1. Light smoothing: rolling median, window 3, centered. Detect on smoothed,
   report dates from nearest raw observation.
2. **Transplant dip** = local minimum satisfying BOTH: VH < −21 dB, AND ≥ 4 dB
   below the preceding local maximum. (Flooded paddy is radar-dark; forest
   never gets near −21.)
3. A **season** spans dip→next dip. Within it: peak = max VH; peak amplitude =
   peak − dip (dB); harvest ≈ first sustained drop below the dip/peak midpoint
   after the peak; season length = transplant→harvest days.
4. Sanity bounds: reject "seasons" shorter than 70 or longer than 200 days
   (rice is ~100–120); log rejects, don't silently drop.
5. Confidence: `low` if a season is supported by < 5 observations (2024 is
   sparse — the Sentinel-1B gap; expect low confidence there, that's honest).
   `high` if the same season (transplant within ±20 days) appears independently
   in ≥ 2 orbit tracks.
6. Emit `data/seasons/<plot_name>.json`: per season — track, transplant_date,
   peak_date, harvest_date, peak_amplitude_db, length_days, n_obs, confidence.

Then one figure per plot (`data/figures/seasons_<plot>.png`): VH series per
track with detected transplant/peak/harvest marked. Read each PNG and check
the marks sit where a human would put them.

## Acceptance criteria (all must pass before claiming done)

1. **Forest control detects ZERO seasons.** If it detects any, the thresholds
   are wrong — this is the point of the control. Fix thresholds, not the control.
2. Paddy plots average **1.5–2.5 seasons/year over 2025–2026** (MADA
   double-crops; some farmers single-crop). 2024 may undercount — acceptable
   if flagged low-confidence, not acceptable to tune thresholds against 2024.
3. Expected dB ranges: paddy VH roughly −28 (flooded) to −14 (peak). Values
   near 0 or positive mean wrong band/units — stop and check.
4. Figures visually correct (marks on actual dips/peaks, not noise).
5. Everything runs end-to-end via one script: `.venv/bin/python notebooks/run_layer1.py`.

## Escalation — when to stop

If an acceptance criterion still fails after ONE honest debugging pass, do not
iterate thresholds until it passes — that's overfitting the detector by hand.
Write what you found to `docs/execution-notes.md` (what fails, your hypothesis,
evidence) and tell the user it needs mastermind review.

## Out of scope (do not start)

~~Feature computation beyond seasons~~ (unlocked 2026-07-03 as Task 4, below),
proxy labels, any modeling, Sentinel-2/NDVI, weather data, dashboards.

---

# Task 4 — Credit feature computation (unlocked 2026-07-03)

Season detection is APPROVED (see execution-notes.md). Compute per-plot
credit features from the season objects + raw series. Reference:
`docs/sentinel1-feature-set.md` #1–8. Same ground rules and escalation
clause as above.

## Pre-task: dedup-window sensitivity (REQUIRED first)

Mastermind figure review found transplant pairs ~4–5 weeks apart on
`kedah_north_01` (e.g. 2025-04 + 2025-05) that are likely ONE transplanting
seen by different orbit tracks, split by the ±20-day cross-track clustering
window — too tight when track spacing stretches to ~24 days. Before
computing features: re-run canonical-event clustering at ±20/±30/±40 days,
report the transplants/plot/year table for each, and adopt ±30 unless the
table shows something surprising (then escalate). Feature #1 must not
double-count a single field flooding.

## Features (per plot, over full archive; emit per-year values too)

1. `cycles_per_year` — canonical transplant events / observed years.
2. `season_length_mean_days`, `_std` — complete seasons only.
3. `peak_amplitude_mean_db`, `_std` — complete + in-progress-with-peak.
4. `growth_rate_mean_db_per_day` — (peak − dip) / (peak_date − transplant_date),
   per track, then averaged within a canonical event.
5. `consistency_score` — coefficient of variation of #2–4 across seasons,
   inverted/scaled to [0,1] where 1 = perfectly regular. Document the formula.
6. `calendar_synchrony_days` — abs deviation of each transplant date from the
   regional median transplant date of that season window, computed across our
   paddy plots (stand-in for the MADA official calendar, which we don't have;
   note this in a docstring).
7. `flood_anomaly_count` — deep dips (VH < −25) outside any detected season's
   transplant phase that are NOT followed by a canopy rise (≥ 4 dB within
   40 days). Distinguishes damage-floods from farming-floods.
8. `observation_quality` — n_obs/year, fraction of low-confidence seasons,
   longest gap in days. Honesty features for downstream confidence.

Output: `data/features/agricultural_features.csv` (one row per plot) and a
per-plot JSON with per-year breakdowns. This is the artifact Layer 2 consumes.

## Acceptance criteria

1. Features computed for ALL 7 plots including forest control and kedah_C.
2. **Separation check:** forest control must score ~0 on cycles_per_year and
   peak_amplitude; kedah_C must land visibly below the 5 healthy paddies on
   cycles_per_year. Print a small table (plots × features) and eyeball it —
   if a feature fails to separate roles that we KNOW differ, it's broken.
3. No NaN/inf in outputs; in-progress seasons contribute only to features
   that don't need a harvest date.
4. One command end-to-end: `.venv/bin/python notebooks/run_layer1.py --features`
   (or a new script; document it in README).

---

# Task 5 — Scale-up to ~300 plots (unlocked 2026-07-03)

Task 4 APPROVED (see execution-notes.md). Proxy labels (see
docs/proxy-label-methodology.md) need plot-seasons in the thousands, which
means hundreds of plots. This task scales the pipeline from 7 hand-picked
plots to ~300 auto-sampled ones. Same ground rules and escalation clause.

## Pre-task (authorized ruling)

Align `seasons.assign_confidence`'s hardcoded ±20-day window to
`canonical.DEFAULT_TOLERANCE_DAYS`. Report `frac_low_confidence_seasons`
before/after on the existing 7 plots. No other detection changes.

## 5a — Automated plot sampling

Generate `config/plots_mada.csv` (~300 plots) inside the Kedah rice bowl
bounding box (lat 5.95–6.45, lon 100.18–100.52):

- Sample candidate centers on a regular grid (~1 km spacing), then filter:
  WorldCover cropland fraction ≥ 0.95 within the standard 250 m box
  (reuse `landcover_check`, but batch it server-side — see 5b — not one
  getInfo per candidate).
- Keep a stratified spread (don't let all 300 land in one corner): simple
  approach — sample the qualifying grid cells uniformly at random with a
  fixed seed, recorded in the CSV header comment.
- Roles: all `paddy_candidate` (unverified). The original 7 keep their
  roles and stay in `config/plots.csv`; never mix the files.

## 5b — Extraction must move server-side

The per-plot `getInfo` loop is fine for 7 plots and hopeless for 300
(2 tracks × ~230 images × 300 plots of sequential blocking calls). Restructure:

- Build one `ee.FeatureCollection` of all plot geometries; for each
  Sentinel-1 image use `reduceRegions` (mean, scale=10) over the whole
  collection; flatten to a long table (plot, date, orbit metadata, VV, VH).
- Pull results in chunks (by date range or plot batch) sized to stay under
  GEE's payload limits; `ee.data.computeFeatures` or chunked `getInfo` both
  acceptable. NO Export-to-Drive tasks.
- Cache to `data/timeseries/` parquet as today, one file per plot, same
  schema — season detection and features must run UNCHANGED downstream.
- Acceptance: full 300-plot extraction completes in < 60 min wall-clock and
  is resumable (re-running skips already-cached plots).

## 5c — Run detection + features at scale, report distributions

- Run season detection and Task 4 features over all ~300 plots.
- Figures: random sample of 12 plots + the 5 highest and 5 lowest
  cycles_per_year (eyeball the extremes, they're where bugs live).
- Report (append to execution-notes.md): percentiles (5/25/50/75/95) of
  cycles_per_year, peak_amplitude, season_length; % of plots with zero
  canonical events; % low-confidence seasons.

## Acceptance criteria

1. ≥ 250 plots extracted, detected, and featured end-to-end.
2. Median cycles_per_year of the sampled pool in [1.0, 3.0]. (The pool is
   generic cropland, not verified paddy — some non-rice crops and orchards
   will score low or zero. That's expected; we're measuring the pipeline,
   not the farmers.)
3. Zero-event plots ≤ 30% of the pool. If higher, don't tune — inspect 5 of
   them by hand (figure + WorldCover + a look at the raw series) and
   escalate with evidence: are they non-rice cropland (fine, document) or
   is detection failing at scale (stop)?
4. No NaN/inf anywhere in the scaled features CSV.
5. Runtime and resumability per 5b.

## Out of scope (do not start)

Proxy-label generation (Task 6, needs this pool first), any modeling,
Sentinel-2/NDVI, weather, dashboards.

---

# Task 6 — Proxy distress labels (unlocked 2026-07-03)

Task 5 APPROVED. This task turns the 300-plot pool into a supervised
learning dataset per docs/proxy-label-methodology.md. It is the
methodological heart of the thesis — precision here matters more than
speed. Same ground rules and escalation clause.

## Label unit

One label per **(plot, regional season window)**. Build regional windows
by clustering the pool's transplant dates (they already cluster into
MADA's two annual planting waves); each plot-window either contains a
canonical season or it doesn't. This design lets "no season where one was
expected" be labeled — a plot-season list alone cannot express absence.

## Distress = 1 when ANY of:

1. **Amplitude shortfall:** season's peak_amplitude_db < reference − 3 dB.
   Amplitude is logarithmic, so a fixed-dB deficit (−3 dB ≈ half the
   linear power ratio) is the physically meaningful comparison — do NOT
   use a percentage of a dB value. Reference = median peak_amplitude over
   the plot's OTHER complete seasons when it has ≥ 3; else the pool
   median for that window. Sensitivity: report prevalence at −2/−3/−4 dB.
2. **Missed season:** no transplant in window w, for a plot that planted
   in ≥ 2 corresponding prior windows (historically active). Plots never
   active in that window's wave are excluded, not labeled.
3. **Flood damage:** flood anomaly (feature #7 logic) inside the season's
   growth phase AND the season fails criterion 1's reference. Record which
   criteria fired per label (criteria_flags column).

`in_progress` seasons are NEVER label targets (outcome unknown). The
final (trailing-edge) window of the archive is excluded entirely.

## Temporal firewall (the non-negotiable)

Training rows pair label(plot, window w) with features computed ONLY from
observations strictly before w's start: trailing cycles/year, amplitude
mean/std, growth rate, consistency, flood count, calendar synchrony,
observation quality — the Task 4 feature logic re-scoped to a cutoff
date. Require ≥ 2 complete prior seasons for a row to exist.

**Programmatic leakage check (required, in code, run every build):**
assert max(feature source observation date) < window w start for every
row. A single violation fails the build.

## Outputs

- `data/labels/season_labels.csv` — (plot, window, label, criteria_flags,
  n_prior_seasons, confidence_context)
- `data/training/training_table.csv` — one row per labeled (plot, window)
  with trailing features + label. This is Layer 2's direct input.

## Acceptance criteria

1. ≥ 400 training rows after all exclusions.
2. Distress prevalence at baseline (−3 dB) in [2%, 25%]. Outside that
   band: DO NOT tune — escalate with histograms of amplitude deficits and
   per-criterion counts. (Too low → labels may be missing real distress;
   too high → reference definition may be broken. Either needs a ruling.)
3. Leakage check passes (and is wired to fail loudly, not warn).
4. Pull figures for 6 distress-labeled seasons (mix of criteria) — the VH
   curves must visibly look like bad seasons next to that plot's normal
   ones. Eyeball evidence, in the notes.
5. Report: prevalence by year, by criterion, by sensitivity setting;
   rows-per-plot distribution; example rows.

## Out of scope (do not start)

Model training (Task 7), mobile behavioral features, Sentinel-2/NDVI,
weather integration, dashboards.

---

# Task 6b — Archive extension to 2021 (unlocked 2026-07-03)

Resolves the Task 6 row-count escalation. Same ground rules and
escalation clause. This is a data-range change, NOT an algorithm change —
detection, features, and label code run unmodified.

## Why 2021-01-01

- Matches the vintage of the ESA WorldCover v200 (2021) map used for plot
  sampling — land cover is verified *as of* the archive's start, a
  principled floor (don't extend earlier without a new land-cover check).
- 2021 still has Sentinel-1B (failed Dec 2021), so the earliest year is
  densely observed; 2022–2023 are single-satellite (sparser, like 2024) —
  the existing confidence flags already express this honestly.
- Expected effect: labelable windows roughly 4 → ~9–10, and ≥2-complete-
  priors eligibility reached by most plots from ~mid-2022 onward.

## 6b-1 — Backward extraction

Extend the archive to 2021-01-01 → today for ALL plots (300 mada + 7
registry). The existing cache covers 2024-01-01 → today: extract ONLY the
missing 2021-01-01 → 2024-01-01 range and concatenate with the existing
parquet per plot (sort by date, dedupe on (date, orbit_pass,
relative_orbit) exact matches at the boundary). Do not silently re-extract
the whole range; do not invalidate the cache wholesale. Verify: row counts
strictly increase for every plot; VH stays within [-35, -10] dB sane range;
per-track observation density 2021 > 2022 (S1B loss visible in OUR data —
report the per-year obs/plot table).

## 6b-2 — Re-run detection → features → windows → labels → training

Full re-run downstream on the extended archive, all code unmodified.
Expectations to check (report, don't tune):

- The Task 6 archive-start artifact cluster (2024-01-03, n=35, span=0)
  should DISAPPEAR — those dips now have preceding maxima to test against.
  Its 2021 analogue may appear at the new start; drop it by the same rule.
- Season/window structure 2024–2026 should be broadly stable vs Task 6
  (same waves found); large disagreements = escalate.
- 2021–2023 will carry more low-confidence seasons (sparser tracks) —
  expected and honest; report frac_low_confidence by year.

## Acceptance criteria

1. ≥ 400 training rows (expectation is now comfortably above; if STILL
   short, escalate with the rows-by-window table — do not touch the
   ≥2-priors rule).
2. Baseline prevalence in [2%, 25%] on the extended label set; sensitivity
   table re-reported at −2/−3/−4 dB.
3. Leakage check passes on every cutoff.
4. Windows 2024–2026 broadly match Task 6's structure (stability check).
5. Training table includes rows from ≥ 6 distinct windows spanning ≥ 3
   calendar years — this is what unlocks temporal holdout in Task 7.

## Out of scope

Model training (Task 7 — directive comes after 6b passes), mobile
features, Sentinel-2/NDVI, weather, dashboards, the deferred seasons.py
spike-date fix.

---

# Task 7 — Layer 2: Credit-risk models, satellite-only (unlocked 2026-07-03)

Task 6b APPROVED. This is the results chapter of the thesis: do satellite
features predict next-season agricultural distress? Same ground rules and
escalation clause. Empirical core is SATELLITE-ONLY — no synthetic mobile
features anywhere in this task (that is Task 8, later, as a declared
sensitivity study).

## Data

`data/training/training_table.csv`. PRIMARY runs exclude window
2022-10-04 (Mastermind Ruling 1 — label mechanism contaminated by sparse
coverage there): 1788 rows, 12.7% prevalence. Keep the excluded rows for
the required ablation.

## Models (in this order)

1. **Logistic regression** — baseline. Standardized features, class
   weights for imbalance, L2. Report coefficients with signs.
2. **XGBoost** — primary. Modest depth (3–5), early stopping against the
   grouped validation folds. No exotic tuning; this is not a Kaggle run.
3. **Feedforward NN** — contrast only. Small MLP (1–2 hidden layers),
   dropout, early stopping. If it can't beat LogReg on 1788 rows, say so
   plainly — that IS the expected outcome and it's a fine result.

## Validation design (the crown of the thesis — no shortcuts)

- **Temporal holdout (headline):** train on windows through 2024-10-17,
  test on 2025-04-03 + 2025-10-15 (~539 rows). Test windows are touched
  EXACTLY ONCE, by the final fitted models. No peeking, no re-runs after
  seeing test numbers — if something looks wrong, escalate before
  re-touching.
- **Hyperparameter selection:** grouped CV *within the training windows
  only*, grouped by plot (a plot never appears in both train and val
  folds).
- **Spatial holdout (secondary):** assign plots to blocks via a 4×4
  lat/lon grid over the bbox; leave-blocks-out CV within training
  windows. Reports geographic generalization.

## Metrics — report for every model, every split

AUC-ROC, PR-AUC (prevalence ~13%, PR-AUC matters more), precision/recall/
F1 at the max-F1 operating point, Brier score, and a reliability
(calibration) table. Per-window breakdown on the temporal test set.

## Required ablations (Mastermind rulings — not optional)

1. **± window 2022-10-04** in training (test set unchanged). Report deltas.
2. **± the #8 observation-quality feature family** (obs_per_year,
   frac_low_confidence_seasons, longest_gap_days). If skill collapses
   without them, that is label-mechanism leakage — escalate, do not ship
   the with-#8 numbers as the headline.

## Explainability

SHAP on the final XGBoost (global importance + 3 worked examples: one
clear approve, one clear flag, one borderline). LogReg coefficients
alongside. Sanity: agronomic features (amplitude, consistency, cycles)
should carry real weight; if a single bookkeeping feature dominates,
treat as a red flag and investigate before reporting.

## Acceptance criteria

1. Best model temporal-holdout AUC-ROC ≥ 0.60 AND PR-AUC ≥ 1.5× prevalence.
   Below that: escalate (the honest possibility that satellite features
   lack signal must be reported, not tuned away).
2. Test windows evaluated exactly once; tuning logs demonstrate grouped
   CV within training windows only.
3. Both required ablations run and reported.
4. SHAP + coefficient report with the three worked examples.
5. Reproducible: fixed seeds, one command
   (`.venv/bin/python notebooks/run_layer7.py`), models saved under
   `data/models/`, metrics to `data/models/metrics.json`, human-readable
   summary appended to execution-notes.md.

## Out of scope (do not start)

Mobile features / synthetic data (Task 8), LLM reports & dashboard
(Layer 3), score calibration to a credit scale, the deferred seasons.py
spike-date fix.

---

# Task 8 — Mobile-analytics sensitivity study (unlocked 2026-07-03)

Task 7 APPROVED; headline model = 11-feature XGBoost (see notes). This
task quantifies what mobile behavioral data WOULD add, as a function of
its assumed signal strength. It makes NO empirical claim that the signal
exists — that honesty is the design, state it in every output. Same
ground rules and escalation clause.

## Generator design (src/canopy/mobile/)

Synthetic mobile features per training-table row, built on a latent-
variable construction:

- Latent u ~ N(0,1) per row, correlated with the TRUE label at a
  controlled point-biserial level ρ (the dial). Mobile features derive
  from u plus independent noise, calibrated so each feature's correlation
  with the label ≈ ρ (report achieved correlations; exact hit not
  required).
- Features (marginals to be literature-grounded; leave the citation slots
  as TODO(user) comments for the lit review): ewallet_txn_per_month
  (lognormal), txn_regularity_score [0,1] (beta), topup_frequency_per_month
  (negative binomial), mobile_money_tenure_months (uniform-ish),
  night_usage_fraction [0,1] (beta).
- ρ grid: {0.0, 0.05, 0.1, 0.2, 0.3}. Seeds: ≥5 per ρ; report mean ± std
  of every metric. Direction of correlation: distress ↔ LOWER regularity/
  frequency (document the sign convention).

## Evaluation protocol

For each (ρ, seed): fuse synthetic features with the 11-feature satellite
set; rerun the EXACT Task 7 pipeline — same temporal split, same grouped
CV for hyperparameters, same metrics. Two configurations per cell:
satellite+mobile (fused) vs satellite-only (the Task 7 headline re-run
under the identical harness, as the paired baseline).

**Disclosure requirement:** the temporal test set is being reused across
cells. That is acceptable ONLY because Task 8's claims are conditional
statements about a simulation, not empirical generalization claims —
write this caveat into the results doc verbatim-level clearly.

## Outputs

- `data/mobile/lift_curve.csv` — per (ρ, seed): AUC-ROC, PR-AUC for fused
  and baseline, deltas.
- `data/figures/mobile_lift_curve.png` — delta AUC-ROC and delta PR-AUC
  vs ρ, mean ± std band across seeds. This figure is the entire point of
  the task; give it care.
- Summary appended to execution-notes.md.

## Acceptance criteria

1. **Null check:** at ρ=0.0, |mean delta AUC-ROC| < 0.02. If synthetic
   noise "adds skill," the harness leaks — stop and escalate. This is the
   criterion designed to fail if the construction is wrong.
2. Mean lift is non-decreasing in ρ (within seed noise; a single
   inversion inside ±1 std is tolerable, a trend is not).
3. Achieved feature-label correlations within ±0.05 of target ρ per cell
   (report the table).
4. ≥5 seeds per ρ; all results reported as mean ± std.
5. Reproducible: one command (`notebooks/run_layer8.py`), fixed seed list.

## Out of scope (do not start)

Layer 3 (LLM reports, dashboard), real mobile data integration, thesis
text, the deferred seasons.py fix.

---

# Task 9 — Layer 3: Reports + lender dashboard, THIN demo (unlocked 2026-07-03)

Tasks 7 & 8 APPROVED. Layer 3 is deliberately the thinnest layer — a demo
that makes the pipeline legible to a loan officer, NOT a product. Resist
every temptation to gold-plate it. Same ground rules and escalation clause.

## 9a — Production-style scoring pass

Score ALL 300 mada plots with the headline 11-feature XGBoost
(data/models/xgboost.joblib is the 14-feature primary — refit/reload the
11-feature ablation config as the served model, or persist it now under
data/models/xgboost_11feat.joblib): features computed as-of today over
each plot's full history. Output data/scores/scores.csv: plot, P(distress),
top-3 SHAP drivers (feature, sign, magnitude), confidence route (below).

## 9b — Confidence layer (Task 7 ruling made real)

The #8 observation-quality family routes, it does not score: a plot in the
worst decile of longest_gap_days OR with n_canonical_events < 3 gets
`route = "manual_review"` (no displayed score); all others `route = "auto"`.
Document the thresholds in one place; they are demo defaults, not tuned
constants.

## 9c — Report generator (src/canopy/reports/)

DETERMINISTIC template core — this is a regulated-industry design choice,
state it in the module docstring: every number in the narrative is
rendered directly from scores.csv, every directional phrase from the SHAP
sign. Output per plot: a short structured assessment (risk level, top
drivers in plain agronomic language, recommendation line, confidence
note). English; leave `TODO(user)` slots for Bahasa Malaysia translation
review. OPTIONAL LLM polish pass strictly behind an ANTHROPIC_API_KEY env
check — absent key, deterministic output ships as-is (it is the
deliverable, not a fallback).

**Faithfulness is an automated test, not a hope:** a unit test that parses
every rendered narrative and asserts (a) each number matches its source
value, (b) each direction word matches its SHAP sign. This test is the
whole point of the layer — an LLM hallucinating a credit justification is
a regulatory nightmare; our design makes it structurally impossible.

## 9d — Dashboard, minimal

FastAPI backend + ONE static HTML/JS page (no React build chain — thin):

- GET /plots → list with score/route; GET /plots/{name} → detail.
- List view: sortable table (plot, score or "manual review" badge, top
  driver). Detail view: score, SHAP bar chart (top 5), the narrative, the
  confidence badge, and the plot's VH series image if present.
- Feature the three Task 7 worked examples (mada_0117 approve, mada_0072
  flag, mada_0086 borderline) as linked demo cases on the list view.

## Acceptance criteria

1. One command launches everything (document in README); all 300 plots
   scored and browsable.
2. Faithfulness unit test exists, runs in the one-command flow, passes.
3. Confidence routing active and visible (some plots genuinely route to
   manual review; report how many).
4. Screenshots of list + detail (one per worked example) saved under
   data/figures/dashboard/ and READ by eye before claiming done.
5. No GEE calls at serve time — the dashboard reads only local artifacts.

## Out of scope

Deployment/auth/hosting, full BM translation, model retraining, thesis
text, the deferred seasons.py fix.

---

# Task 10 — Survey-calibrated mobile fusion (written 2026-07-06)

**Status: buildable NOW against a fixture; final calibration blocked on
real survey data.** The user is fielding the survey in
`docs/mobile-survey-instrument.md`. Build the entire pipeline against
`tests/fixtures/survey_fixture.csv`; the day real responses land at
`data/survey/responses.csv`, the only change is the input path.

**Context.** Task 8 established the honest instrument: a lift curve of
fusion benefit vs assumed mobile-signal strength ρ, with zero-crossings
at ρ≈0.07 (AUC) and ρ≈0.15 (PR-AUC). Task 10 localizes Malaysia on that
curve using the survey: real marginals for the five generator features,
and an empirical anchor *band* for ρ derived from the correlation between
mobile behaviors and formal-loan rejection within the survey sample.

**The epistemic rule, non-negotiable.** Nothing in code, docs, figures,
or UI may claim mobile data empirically improves the model. Every fused
artifact is a *conditional, survey-calibrated simulation*. The verbatim
caveat sentence in docs/mobile-survey-instrument.md (§ρ anchor) must
appear on every artifact that shows the band or a fused score. Rejection
≠ default ≠ distress; the band locates a plausible region, nothing more.

**Hard privacy rule.** Survey respondents are a population-level
calibration sample. They are NOT the 300 plots. No join, no linkage, no
per-respondent scoring — ever. Real responses (`data/survey/`) are never
committed (already covered by the anchored `/data/` gitignore rule —
which, permanent note, is anchored precisely so `src/canopy/data/` still
commits; do not "fix" it).

## 10a — Survey ingestion (`src/canopy/mobile/survey.py`)

- `load_responses(path)` — read the CSV per the data-entry schema in
  docs/mobile-survey-instrument.md; validate every column against its
  legal values; blanks are legal everywhere; reject unknown values loudly.
- `fit_marginals(df)` — implement the calibration-mapping table exactly
  (lognormal MLE / nbinom moments / empirical quantiles / two betas via
  method of moments, using the bin midpoints and declared anchors from
  the instrument doc). Return fitted params + `n` used per feature +
  non-user share for `ewallet_txn_per_month` (zero-inflation reported
  separately, not folded in).
- `estimate_rho_band(df)` — point-biserial |r| of each mapped feature vs
  `rejected` among `applied_loan == "y"` with a decided outcome; pooled
  mean; 1,000-resample bootstrap → 90% CI. Return
  `(lo, mid, hi, n_applied)`. If `n_applied < 25`, return
  `(0.0, mid, hi, n_applied)` and set a `wide_band` flag that every
  downstream consumer must surface.
- Author `tests/fixtures/survey_fixture.csv`: n=60 hand-written rows,
  plausible but INVENTED values, ~30 applicants, header comment line
  marking it as fixture. Unit tests for all three functions run on it.

## 10b — Generator calibration upgrade (`src/canopy/mobile/generator.py`)

- `MARGINALS` becomes provenance-aware: survey-fitted params when
  provided, existing literature-guess defaults otherwise; every generated
  batch's metadata records `marginal_source: survey | default` per
  feature. The five `TODO(user)` citation slots close when source=survey.
- Do NOT touch the copula/bisection machinery. Regression gate: at ρ=0
  with default marginals, Task 7 headline metrics reproduce bit-for-bit
  (Task 8 already proved this path; keep it proven).

## 10c — Locate Malaysia on the lift curve

- Re-render the Task 8 lift curve with the ρ band shaded (band from 10a
  on the fixture for now), zero-crossings annotated, and the verbatim
  caveat sentence as the figure caption. Save to
  `data/figures/mobile_lift_band.png`.
- Emit the expected-lift statement with CI, read at band edges:
  "at ρ ∈ [lo, hi], simulated fusion changes AUC by [Δlo, Δhi]".

## 10d — Fused model at the anchored operating point

- Same evaluation protocol as Task 8 (this adds a band readout to the
  existing sensitivity family — no new holdout exposure beyond Task 8's
  accepted design). Train the fused XGBoost (11 satellite + 5 mobile) at
  ρ = band mid and both edges; report AUC/PR-AUC deltas vs the Task 7
  headline; SHAP on the mid-point model, noting the mixed-sign
  convention (night_usage_fraction is +1, the rest −1).

## 10e — Dashboard fusion view

- Each auto-routed plot gets a second score: "Satellite + mobile
  (SIMULATED)". The word SIMULATED must be visible everywhere the number
  appears — list view, detail view, narrative text. Toggle default OFF;
  satellite-only remains the headline score.
- Narrative template: simulated mobile drivers rendered in their own
  subsection headed "Simulated mobile signal (survey-calibrated)", never
  interleaved with real satellite drivers.
- Extend the faithfulness suite: any narrative that mentions a mobile
  feature without the SIMULATED marker fails; the fused probability in
  prose must equal the stored value; manual-review plots show neither
  score. Prove the new tests can fail (break one narrative deliberately,
  observe red, restore).

## Acceptance criteria

1. Full pipeline runs end-to-end on the fixture CSV with one command;
   report the fixture-derived band and expected-lift statement.
2. ρ=0 regression gate passes (Task 7 metrics bit-for-bit).
3. Shaded lift-curve figure exists with the caveat caption.
4. Extended faithfulness suite passes, and the deliberate-break check
   demonstrated red-then-green.
5. Dashboard fused view behind a default-off toggle, SIMULATED labeling
   on every surface; screenshots saved and READ by eye.
6. Self-check before claiming done: grep the diff and web/ strings for
   claim language ("mobile data improves", "mobile analytics shows") —
   any hit is a bug.

## Out of scope

Real telco/bank data ingestion; any respondent-to-plot linkage; BM
dashboard translation; re-tuning satellite features or thresholds;
thesis text; the deferred seasons.py fix.
