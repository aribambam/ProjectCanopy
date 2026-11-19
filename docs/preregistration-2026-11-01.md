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

---

## Amendment (2026-11-02, before any E4 flag, NDVI value or model score was read)

**What the checks found.** Counts and dates only.
- The radar series now reach 2026-10-20. The 2026 window is planting wave 2026-03-20 to 2026-08-30, slot `2026-03-20`.
- 749 of 4,756 dense boxes (15.7%) carry a label in it, against the 80% required. Most seasons are still in progress. By
  this rule **E4 has no verdict today**, and nothing has been trained or scored on the window.
- The same measure on earlier windows, on the full series, gives 0.856–0.992. Cutting an 800-box sample of earlier
  off-seasons at set dates after window start gives 0.056 / 0.256 at day 214, 0.635 / 0.660 at day 228, 0.831 / 0.746 at
  day 242 and 0.911 / 0.919 at day 256 (2024 / 2025). The 80th percentile of 2026 planting comes 7 to 19 days later than in those
  years, so the crossing is expected around 22 Nov to 10 Dec 2026. This date is an estimate.
- 1,245 of 4,710 hold-out boxes (88 tiles) have the 2 clear views and 2 reference seasons the optical label needs, because
  July to September 2026 was cloudy. At the earlier share of optical-bad rows (1.2–1.6%) that is about 15–20 rows, below
  E1's floor of 30. The green period has passed, so waiting does not change this.

**Rules added.**
1. **Waiting.** No E4 model run and no E4 flag or NDVI value is read while the share is below 80%. The share is measured as
   labelled rows over dense boxes. From 24 Nov 2026 the radar is pulled again about weekly and only the share is read. The
   first pull at or above 80% is the one used, and the series are not extended after it.
2. **Last check: 7 Dec 2026.** If the share is still below 80%, E4 is reported as "could not be read before the report", no
   model is run on the window, and the "otherwise" branch of the served-model rule applies: serve the dip-depth rule.
3. **Too few optical rows.** E1's floor applies to E4: with fewer than 30 optical-bad rows, the optical label is reported as
   "too few to test" and its paired interval is not used. F's "holds up" reading then cannot be reached in full. If F's radar
   interval lies above 0.5 and its radar AUC is at least 0.68, the result is "holds on the radar label; no independent
   check on fresh data". Otherwise "does not hold on fresh data". The served-model rule is unchanged and can then only be met
   on the radar label.
4. **Keeping the 2026 wave.** The detector holds back the latest wave as unresolved. Runs with `--fresh` keep it, for E4
   only. Rows still in progress stay unlabelled, as in every window.

**Limit, reported with the result.** Unlabelled rows at the cut are the later planters, so the labelled set leans towards
earlier planters and missed seasons. The count of rows left out is reported.

**Label changes on the longer series, hold-out rows** (rule in the freeze): 10 of 4,565, 3 of 4,577, 9 of 4,606 and 235 of
4,290 for the four test windows in date order. In the last window, 157 rows went unlabelled; 153 of those are now "in
progress", a detector effect: a box's latest detected planting (here about Dec 2025) stays open when no later planting dip
is detected, so a later crop's peak is read as its own. On the longer-series labels, the recorded scores give CNN 0.738 / 0.741
(recorded 0.735 / 0.726) and dip rule 0.709 / 0.705 (recorded 0.709 / 0.695).

## Added 2026-11-03, before any E4 flag, NDVI value or model score was read: late planting

**No rule above changes.** Press reports found on 2026-11-03 say the 2026 off-season ran late because of a water shortage: planting about 49% around 18 June and 98% by 16 September, harvest 9.3% on 16 September. E4's optical green period is fixed, so a healthy late box may read as optical-bad, and a radar label may be delayed or read a late season as missed. The size is unknown.

**Reported beside E4, no rule:** the optical and radar AUCs with the latest quartile of radar-detected planting removed. Planting dates for 2026 are read only after E4's labelled share has passed its check or its last check has gone by. Stage K (`docs/preregistration-2026-11-03-keys.md`) measures the effect on past seasons.

## Amendment (2026-11-19, before any E4 flag, NDVI value, planting date or model score was read): reporting and operations

Signed off by the student on 2026-11-19. Committed and pushed alone, before 24 Nov 2026.

**No rule above changes.** The waiting rule, the 80% share, the last check on 7 Dec 2026, the optical floor, configuration F and the served-model rule all stand as written. This amendment only adds what is reported beside E4 and how the radar is pulled.

**One primary question.** E4 answers one question: *does the CNN beat the dip-depth rule on fresh data?* That means a paired 95% tile-bootstrap interval above 0 on the radar label, or on optical-bad if that label clears its floor. This decides the served model. Everything else below is secondary and reported as description, with no verdicts.

**Reported beside the primary result (secondary, no rule):**
1. **Missed and weak split.** AUC for F and for the dip rule on missed seasons and on weak harvests separately, as in the earlier windows.
2. **Lender figures at the 5% cut, within the window,** for F and the dip rule: share of bad seasons caught; share of declined blocks that farmed normally (false declines); base bad rate; and the loss in a bad season above which declining pays, under the placeholder terms in `src/canopy/models/economics.py`.
3. **PR-AUC** for F and the dip rule, with the base rate beside it.
4. **Context.** E4's figures shown beside the four past test windows. The past windows are tables, never pooled with E4 and never used to re-read its verdict.
5. **The phone part is not tested.** E4 tests the satellite score only. The decision with simulated phone data has no outcome to test against and is reported as a simulation.

**Operations.**
1. **Before 24 Nov:** only an Earth Engine availability and quota check, on one box **outside** the E4 set, for a date before 2026. No E4 data is pulled or read.
2. **From 24 Nov:** pulls as in rule 1 of the 2026-11-02 amendment, reading the labelled share only. Each pull extracts radar up to the day of the pull (`notebooks/e4_extract.py` end date set to the pull date); this carries out "pulled again about weekly" and changes no rule. Pulls: Tue 24 Nov, Tue 1 Dec and Mon 7 Dec 2026, stopping at the first that reaches 80%.
3. **Fallback radar source, named in advance.** If Earth Engine refuses or rate-limits the pull for more than 3 days in a row, the Sentinel-1 GRD scenes come from the **Copernicus Data Space Ecosystem**, processed to the same σ0 VH in dB. Before any E4 row is read from it, the fallback series is compared with the Earth Engine series on 20 boxes over earlier windows (not 2026). If the median absolute difference is above 0.5 dB, E4 is reported as "could not be read before the report" and the served-model rule's "otherwise" branch applies.

**Stages G and H (`preregistration-2026-11-02-greenness.md`, `preregistration-2026-11-03-lateness.md`): option B.** G and H are deferred to future work now. No 2026 data is read for them in this project. Their committed rules and frozen hashes stand unchanged, for whoever runs them later.

**Limits, reported with the result.** One off-season is one test, with few bad rows and a wide interval. The 2026 off-season ran late because of a water shortage (the 2026-11-03 note), so it is a stress test as much as a typical season.
