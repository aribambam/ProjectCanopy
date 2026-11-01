# Pre-registration: stage E, is the signal real and does it hold on untouched data? (written 2026-11-01, before any E result)

This file fixes the question, the method and the decision rule for each test **before** it is run. It is committed
alone, so git dates the rules ahead of the results. Any later change to a rule is a new dated section below, with
its reason, and is never an edit to the rules above. Stages A–D are in `docs/preregistration-2026-10-30.md`.

## Why this stage

The C-stage CNN (3-run average AUC 0.735 / 0.726) is strong on missed seasons (0.80 / 0.86) and weak on weak harvests
(0.56 / 0.60). Its ranking follows the untrained dip-depth rule closely (within-season Spearman 0.61–0.70), and the rule
ties it. Both the missed-season label and the rule rest on the same −21 dB line, so the score may partly measure
radar readings near that line, not failed seasons. Stage E tests that with a label that does not use the line.

## What was already known when these rules were written

`notebooks/e0_label_oddities.py` used labels and imagery only and read no model score.

- **2024's "normal but not green" rows are mainly an imagery gap.** In window 2024-03-27, 878 normal rows have no clear
  view in the green period, and 90.5% of those read "not green" on C3's measure. With a view in that period the share is
  8.5%, still higher than the other windows (0.0–1.8%). Only 35% of rows in that window have 2 or more views there.
- **C3's 2024 result is contaminated.** 31 of its 72 agree-bad rows in 2024 have no view in the green period.
- **Radar-missed rows mostly look like their own usual seasons.** Peak NDVI minus the box's median peak in its other
  seasons has a median of −0.024 for radar-missed rows and +0.001 for normal rows. 38 of 190 radar-missed rows (20%) are
  at −0.15 or lower.
- **NDVI does not separate weak harvests from normal seasons in any window** (median peak 0.84–0.88 against 0.86–0.89),
  so this stage cannot check that label.
- **The 2025 rise in weak-harvest labels is not caused by track mixing:** on one track the 2025-10-15 count rises from
  179 to 303 rather than falling. The count does depend on the track choice (2025-04-03: 31 against 121).

Earlier work limits what can serve as ground truth (`docs/execution-notes.md`):
- Boxes that both field-level calls said were not planted reach a median p90 NDVI of 0.75.
- The S2 water check calls 98% of field-seasons flooded.
- The 26 Oct photo judging did not separate groups whose answer was otherwise known.
- A planting detector run on single fields ranked no better than the box call (0.67 against 0.68).

So stage E uses no NDVI level cut, no water rule and no new photo judging, and it does not build a per-field radar label.

## Shared ground rules

- **Data, split and metric** as in stages A–D: the hold-out of `deep_holdout.py --serving`, tile halves `SPLIT_SEED=11`,
  bad-weighted within-season AUC on served rows, paired tile bootstrap (1,000 resamples of whole tiles, rng seed 0).
- **Order.** E1 → E2 → E3 → freeze → E4.
- **Reporting.** Every result goes into `docs/execution-notes.md` and the thesis, whichever way it comes out.

## The optical label

Used in E1, E2 and E4. It uses no radar reading and no model score.

- **Box NDVI on a date:** the median over the 25 × 25 pixel box, on dates when at least half the box is clear (SCL 4–7).
- **Green period:** the weeks after window start, read off the regional NDVI curve over all rows. Off-seasons (2024-03-27,
  2025-04-03, and the 2026 window in E4): weeks 16–26. Main seasons (2024-10-17, 2025-10-15): weeks 12–22.
- **Peak NDVI:** the box's highest value in the green period, with at least 2 views. Otherwise no value.
- **Anomaly:** peak NDVI minus the median of the box's peaks in its other seasons (at least 2 others with a value).
  Comparing a box with itself removes boxes that are always low because of roads, houses or field mixing.
- **Optical-bad:** anomaly ≤ −0.15. Sensitivity, reported but not used in a rule: −0.10 and −0.20.
- **Row counts at −0.15:** 93 (2024) and 96 (2025), from 5,655 and 7,959 rows with a value; 10 and 33 of them carry a
  radar-missed label. The cut was chosen from these label distributions, with no model score read.
- **Limits:** a fallow box with weeds can still green up. A low peak can have other causes, such as a late season or a
  view that misses the peak. The label is an independent second opinion, not ground truth.

---

## E1. Does the model rank seasons that look failed from Sentinel-2?

**Contenders.** The C-stage CNN (trainings t = 0, 1, 2, `_serving90_d0`, AUC averaged over trainings, as in D), the
dip-depth rule, persistence and `lr_hist_all`.

**Method.** AUC against optical-bad on served rows with an anomaly value, per test year. Tile bootstrap for each AUC and
for (CNN − dip rule). If a year has fewer than 30 optical-bad rows, report "too few to test" for that year.

**Reported, not in a rule.** The same AUCs on radar-normal rows only (failures the radar label did not flag), the two
sensitivity cuts, and optical-bad's agreement with the radar label.

**Reading.**
- **Signal real:** the CNN's 95% interval lies above 0.5 in both years.
- **CNN adds to the rule:** the paired 95% interval of (CNN − dip rule) lies above 0 in at least one year, and the point
  estimate is ≥ 0 in the other.

## E2. Is the disagreement concentrated in mixed boxes?

**Measure.** Purity of a box: area of its largest outline in `data/fieldlevel_s2/fields.json` divided by 6.25 ha, capped
at 1. Terciles over the boxes with an outline; boxes with none are reported separately. These outlines use test-year
imagery, which is acceptable here because they only group rows and do not enter a score.

**Method.** Among radar-missed rows with an anomaly value, pooled over both years, the share with anomaly > −0.15 ("looks
like its usual seasons") in the most mixed and the purest tercile. Tile bootstrap of the difference.

**Reported, not in a rule.** The CNN's AUC on the radar label and on optical-bad per tercile.

**Reading.**
- **Mixing supported:** the 95% interval of (most mixed − purest) lies above 0. A hold-back rule for mixed boxes may then
  be pre-registered as a dated section here before the freeze.
- **Not supported:** no further work on mixing in this stage.

## E3. Does averaging trainings stabilise the score?

**Runs.** Three more trainings of the C-stage configuration, t = 3, 4, 5 (`--train-seeds 3 4 5`, new suffix).

**Measures,** per year:
- **Decline-5% overlap,** using each window's riskiest 5% of served rows: the mean over all 15 pairs of the six single
  trainings, against the average of t = 0, 1, 2 versus the average of t = 3, 4, 5.
- **AUC** of the 3-training averaged score, against the mean AUC of the single trainings.

**Rule.** Serve the average of 3 trainings if, in both years, the overlap rises by at least 0.10 and the averaged score's
AUC is no more than 0.005 below the mean single-training AUC. Otherwise serve a single training, as now.

## Freeze

After E3 and before any E4 data is extracted, a dated section here names the frozen configuration F, committed alone. No
change to labels, inputs or training after that commit.

## E4. Final test on untouched data (one use only)

**Data.**
- **Test window:** the 2026 off-season window. No model has seen it and its results have not been looked at.
- **Radar:** extended to 2026-10-31 for all 5,340 boxes, in new folders so the current series are not overwritten.
- **Sentinel-2:** tiles extended to the same date.
- **Label checks:** the window must have ended and at least 80% of its rows must carry a label; if not, report that and
  do not read a verdict. Report how many labels in earlier windows change because the series are longer.

**Method.**
- Cross-fitted with the same tile halves, as `deep_holdout.py --serving`: inputs cut at window start − 90 days, training
  on windows that ended before that date, 3 trainings.
- **Contenders:** F, the dip-depth rule, persistence, `lr_hist_all`.
- **Labels:** the radar label and optical-bad.
- **Intervals:** tile bootstrap, 95%.

**Retest of D1 (reported, no automatic adoption).** F with VV added, 3 trainings, paired against F.

**Reading.**
- **Holds up:** F's 95% interval lies above 0.5 on both labels, and its point AUC on the radar label is at least 0.68
  (the 3-run average of 0.73 minus 0.05).
- **Otherwise:** "does not hold on fresh data", reported as the main result.
- One off-season is one test, with few bad rows and a wide interval. It does not replace the 2024–2025 results.

## Which model is served at the end

- **Keep the CNN** if it beats the dip rule on any of: E1's "adds to the rule" reading, or a paired 95% interval above 0 in
  E4 on the radar label or on optical-bad.
- **Otherwise serve the dip-depth rule,** which is simpler and has not been shown to be worse, and report the CNN as tried.

**What this stage cannot show.** With no repayment data, nothing here links the score to default.
A second rice area is not part of this stage. It would need its own section before any of its data is extracted.

---

## Freeze (2026-11-01, after E1–E3, before any E4 data is extracted)

E1: signal real no; CNN adds to the rule no. E2: mixing not supported, so no hold-back rule. E3: keep a single training
(overlap gain 0.004 / 0.075 against the required 0.10).

**Frozen configuration F:** the C-stage model, unchanged.
- `cnn_seq_feat`, `S.N_ENSEMBLE` = 5 networks, a single training per fit, no extra input channels.
- Labels: `LabelRule()` with the merged-season guard, −21 dB line, track-averaged amplitude.
- Inputs cut at window start − 90 days, as `deep_holdout.py --serving`.

**E4's figure for F** is the mean AUC over trainings t = 0, 1, 2, as in D, with each training also reported. The trainings
only measure training luck; they are not an averaged model.

No change to labels, inputs or training after this commit. Code changes for E4 only add the 2026 window and the new data
folders. They must reproduce the existing labels on earlier windows, apart from any changes caused by the longer series,
and those changes are counted and reported.
