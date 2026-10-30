# Pre-registration: model improvements A–D (written 2026-10-30, before any result)

This file fixes the question, the method and the decision rule for each test **before** it is run. It is committed
alone, so git dates the rules ahead of the results. Any later change to a rule is a new dated section below, with
its reason, and is never an edit to the rules above.

Origin: the 30 Oct audit panel (findings M-2, SK-2, CL-7/FA-6, CL-3, SK-1/M-3/FA-1, and the weak-harvest AUC of
0.53 / 0.60).

## Shared ground rules

- **Data and split.** The fresh hold-out of `notebooks/deep_holdout.py`: 4,756 training-only boxes, ~5 km tiles
  dealt into halves A/B (`SPLIT_SEED=11`), cross-fitted, test windows 2024-03-27 / 2024-10-17 (fold 2024) and
  2025-04-03 / 2025-10-15 (fold 2025). The split is unchanged.
- **Metric.** Bad-weighted within-season AUC on served rows, pooled over halves (`R._within(..., weighted=True)`):
  the headline metric. Also reported: missed-season and weak-harvest AUC, and catch at decline-5%.
- **Comparisons.** Paired tile bootstrap: 1,000 resamples of whole tiles, rng seed 0, un-jittered run. Jittered runs
  (0.15 dB, seeds 1–5) are reported as ranges and never used in a rule.
- **No overwriting.** Every new run writes new file suffixes. The current `*_lead90` files that feed the dashboard
  are not touched until a rule below says the served model changes.
- **Order.** A → B → C → D. The model adopted at the end of each stage is the baseline of the next.
- **Reporting.** Every result goes into `docs/execution-notes.md` and the thesis, whichever way it comes out.

---

## A. Honest numbers

### A1. Serving-consistent hold-out

**Question.** How well does the served model rank bad seasons when it gets only the information it would have at
serving?

**Why.** At serving, the CNN, the 9 measurements and `prior_missed` are all taken at the decision date, about 90
days before the window. In the hold-out only the radar curve is cut at `window_start − 90`. The measurements and
`prior_missed` are cut at `window_start`, so `prior_missed` includes the previous window's label in every test
window, before that label could be known. Training windows also include seasons not yet resolved at the decision
date.

**Method.** Decision date `d = window_start − 90 days` for each test window. Changes from the original run:
1. The 9 measurements are computed from readings before `d` (complete seasons only, as `serving_features`).
2. `prior_missed` and the `last2_missed` routing mask count only windows with `window_end < d`.
3. Training rows come only from windows with `window_end < d_first`, where `d_first` is the decision date of the
   fold's first test window.
4. The radar curve and encoder pre-training stay cut at `d`, as before.

All four contenders (`cnn_seq_feat`, `cnn_seq`, `lr_hist_584`, `lr_hist_all`) are refit under these rules. Output
suffix `_serving90`.

**Known residual.** A weak-harvest label needs readings after `window_end` (the harvest), so for those labels rule 3
is still slightly optimistic. This is stated in the thesis, not fixed.

**Decision rules (fixed now).**
- The `_serving90` CNN figures **replace 0.720 / 0.746 as the headline**, whatever they are.
- The CNN-vs-logistic verdict is re-run with the **unchanged** deep_holdout rule: CONFIRMED only if the 95% interval
  is above zero against both logistic models in both years.
- The served model is **refit under rules 1–4** (the honest training regime) in every case. If the verdict is NOT
  CONFIRMED *and* `lr_hist_all` has the higher point estimate in both years, the served model switches to
  `lr_hist_all`. Otherwise the CNN stays.

### A2. Simple baselines

**Question.** Does the CNN beat rules that need no training?

**Baselines.** Both use the A1 rows, the A1 decision date and served rows.
- **Dip depth.** For each track, take the smoothed VH (`seasons.smooth`, readings before `d` only). Cut
  `[d − 730, d)` into four 182-day blocks and take each block's minimum. The box score is the median of those
  minima, averaged across tracks. A higher (shallower) dip means riskier. No fitting.
- **Persistence.** The score is `prior_missed` at `d` (count of earlier missed windows). Ties count as half in AUC.

**Decision rule.** For each year separately, "the CNN adds value over baseline X" **only if** the paired 95% interval
of (CNN − X) lies above zero. The thesis states, year by year, where this holds and where it doesn't. Also reported
(descriptive only): CNN AUC within dip-depth tertiles.

---

## B. Fairness and calibration (on the A-stage served model's hold-out predictions)

### B1. Fairness

**Groups.**
- **Region:** quadrant by the median lat/lon of the hold-out boxes.
- **Tile:** the ~5 km tiles. Only tiles with ≥ 10 bad rows are listed individually.
- **Farm size:** median Sentinel-2 field area per box (`data/fieldlevel_s2/fields.json`), in bands 0.2–0.5 / 0.5–1 /
  1–3 / > 3 ha, plus "no outlines".

**Metrics per group.** Rows, bad rate, within-season AUC, share declined at the top 5% (per window), declined share
÷ bad rate, and false-positive rate (declined goods ÷ goods). Each comes with a tile-bootstrap 95% interval.

**Flag rule.** A group is **flagged** if either holds:
- its false-positive rate is more than 2× the overall rate, with an interval excluding the overall rate; or
- its declined-share ÷ bad-rate is outside 0.5–2× the overall ratio.

Every flagged group goes into Ch6 limitations, with its possible mechanisms (radar mixed pixels on small plots vs real
behaviour). Those mechanisms are stated as unresolved unless separately tested.

**Not testable, and said so.** Age, gender and income: no borrower data exists.

### B2. Calibration

**Method.** Cross-fitted isotonic calibration of the raw CNN score within each fold: fit on half A's predictions and
apply to half B, then the reverse. Report Brier score before and after, a 10-bin reliability table, and the observed
bad rate per risk band (Elevated 10% / Moderate 20% / Low 70%) with tile-bootstrap intervals.

**Decision rule.** The dashboard shows **"bad-season rate per band, from the hold-out"** (not a per-block
probability) if both hold:
- calibrated Brier < raw Brier in both years; and
- the band bad rates are in order (Elevated > Moderate > Low) in both years.

Otherwise the dashboard stays rank-only, and the thesis reports why.

---

## C. Better labels (each re-runs the A1 comparison on the new labels)

### C1. Dip-threshold sensitivity

**Method.** Re-label the 584 production boxes and the hold-out boxes at **−20.5 and −21.5 dB**. Labels only: the
measurements stay at −21 dB. The threshold is threaded through every call site, `flooded_but_overlong` included.
Report:
- the share of `missed_season` and `amplitude_shortfall` labels that flip at each threshold;
- whether the regional windows move;
- the A-stage model's AUC scored against each label set, with no refit.

**Decision rule.** The label is **"robust to the threshold"** if, at both thresholds:
- ≤ 15% of missed-season labels flip; and
- the AUC changes by ≤ 0.03.

Otherwise the thesis reports threshold sensitivity as a main limitation, and C2's guard is evaluated at all three
thresholds.

### C2. Merged-season guard

**Method.** In `detect_track_seasons`, flag a season when either holds:
- its harvest index equals the next dip; or
- its window holds an internal near-dip (the `robustness._near_miss_dip` bands).

A flagged season is rejected with a new reason that **unlabels** the following window, as `flooded_but_overlong`
does. Report how many missed-season labels this removes.

**Decision rule.** **Arielle** views the radar curve and monthly photos of 10 randomly drawn affected cases (seed 30)
and records planted / not planted / can't tell **before** seeing any AUC.
- If ≥ 6 of the decided cases are judged planted, the guard is adopted, the labels are rebuilt, and A1 is re-run on
  them. The new figures become the headline.
- Otherwise the guard is dropped.

### C3. Radar–optical agreement subset

**Method.**
1. Compute box-level NDVI p90 for every hold-out box × test window from the local Sentinel-2 tiles. Use the
   `label_audit` definition: window start to window end + 90 days, and SCL in place of s2cloudless.
2. Define "agree-bad" as radar `missed_season` **and** NDVI p90 < 0.60. Define "agree-good" as radar `none` **and**
   NDVI p90 ≥ 0.60.
3. Report the model's AUC on the agreement subset.

**Decision rule.** Reported only if each year has ≥ 30 agree-bad rows. Otherwise the counts are reported with
"too few to test". This is descriptive and changes no model.

---

## D. More signal (each variant against the C-stage model, A1 regime, same split)

**Variants.**
- **D1:** add VV and VH−VV channels for each orbit to the CNN (8 channels). Jitter applies independent noise to VV.
- **D2:** add CHIRPS daily rainfall as two inputs: the 12-day-binned total over the same 730 days, and the box's
  departure from its own 2017–2023 mean for the same calendar bins. Pulled through Earth Engine at box centroids.
  CHIRPS is ~5.5 km, so this is regional information.
- Sentinel-2 greenness **is not tested as a model input**. Local tiles start in Jan 2024, so they cannot fill a
  2-year curve before the 2024 test windows, and a 2019–2023 Earth Engine pull for 5,340 boxes is out of reach
  under the project's restricted quota. Stated as a limitation.

**Primary outcome.** Overall within-season AUC. **Secondary:** weak-harvest AUC (amplitude_shortfall vs none), which
is the reason for D.

**Decision rule.** Two variants are tested, so the rule uses **97.5% intervals** (Bonferroni over 2). A variant is
**adopted** only if all three hold:
- its paired interval of (variant − C-stage model) on overall AUC lies above zero in at least one year;
- its point estimate is ≥ 0 in the other year;
- its weak-harvest AUC point estimate is not lower in either year.

If both variants qualify, the one with the larger mean gain is adopted. A combined D1+D2 is tested only as a follow-up,
written up as its own dated section here before it is run.

---

## Changes to this pre-registration

### 2026-10-30 (afternoon), before C1 was run: definition of "flip" in C1

The C1 rule says "≤ 15% of missed-season labels flip" without defining a flip. Fixed now, before any C1 output
exists, taking the conservative reading:
- **out:** baseline (−21 dB) `missed_season` rows whose label at the new threshold is anything else, or is gone.
- **in:** rows that are `missed_season` at the new threshold but were not at the baseline.
- Both are divided by the baseline missed count. The rule uses **max(out, in)**, pooled over the 584 and hold-out
  boxes and over every window.
- For the AUC part, rows unlabelled at the new threshold are dropped, and newly labelled rows (no prediction) are
  counted, not scored. The served mask stays as in A1.

The AUC rule ("changes by ≤ 0.03") applies to **each** test year. Implemented in
`notebooks/c1_threshold_sensitivity.py`.

Recorded alongside: one implementation bug found during A1 (a jittered run that merges a test window away crashed
the fold set-up; fixed to mark the fold invalid, as every earlier run does). This was not a rule change.

### 2026-10-31, before any D variant was built or run: D compares seed-averaged models

**Reason.** C2 was adopted and A1 re-run on the new labels (`_serving90_c2`, see `docs/execution-notes.md`).
- The CNN moved from 0.716 / 0.702 to 0.737 / 0.694.
- Scoring the *old* predictions against the new labels gives 0.716 / 0.700. So the shift comes from **retraining**
  on a training set that differs by 13 labels, not from the labels themselves.
- A single CNN fit therefore varies by about ±0.02. That is as large as the gains D looks for, and the paired tile
  bootstrap does not see it, because it holds the model fixed.

**Change.** D's rule stays as written above (97.5% intervals; adopt only if all three conditions hold). Every number
it uses now comes from three trained copies of each contender instead of one.
- **Contenders.** The C-stage model (`cnn_seq_feat`, A1 regime, C2 labels; C3 changes no model), D1 and D2.
- **Training seed** t ∈ {0, 1, 2}. The offset 1000·t is added to every seed the CNN uses: encoder pre-training
  (`S.SEED + seed`) and each ensemble member's initial weights, validation split and batch order (`SEED + k`).
  - t = 0 reproduces the existing un-jittered run.
  - Data, split, labels and folds are identical across seeds. Only the un-jittered data is used.
- **Point estimate** per year and model: the mean over the three seeds of the within-season AUC (and of the
  weak-harvest AUC).
- **Interval.** A paired tile bootstrap: 1,000 resamples of whole tiles, rng seed 0. In each resample, each seed's AUC
  is computed, averaged over the three seeds per model, and the variant minus the C-stage model is taken. The 97.5%
  interval comes from those differences.
- **Also reported, not used in the rule:** the seed-to-seed SD per model and year.
- **Jittered runs are not done for D.** They were never used in a rule, and their compute goes to the seeds.
- **The served model** after D is refit once with t = 0, as now.
