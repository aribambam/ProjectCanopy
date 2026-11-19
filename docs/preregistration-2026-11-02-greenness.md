# Pre-registration: stage G, can a model trained on greenness rank next season's greenness failures? (written 2026-11-02, before any G result)

This file fixes the question, the method and the decision rule **before** anything is run. It is committed alone, so git
dates the rules ahead of the results. Any later change to a rule is a new dated section below, with its reason, and is
never an edit to the rules above. Stages A–E are in `docs/preregistration-2026-10-30.md` and `docs/preregistration-2026-11-01.md`,
stage P in `docs/preregistration-2026-11-02.md`.

## Why this stage

Stage P found the plot model near chance on the optical key (0.521 / 0.516). That model was trained on the radar key and has no
greenness input. The student asked on 2026-11-02 to try a model trained on the key it is graded on, and to report it if it fails.

## What was already known when these rules were written

- **Stage P:** on the optical key, plot 0.521 / 0.516, block 0.535 / 0.497, dip rule per block 0.554 / 0.555.
- **Keys disagree:** in 2024–2025, 9% / 17% of radar-bad plot-seasons were also optical-bad.
- **Exploratory, 2 Nov:** the previous season's peak scored 0.646 / 0.585 on optical-bad. **That figure is not usable:** the
  previous season's green period mostly falls after the decision date, so a lender would not have had it. It suggested this
  stage; no number from it enters a rule.
- **Optical-bad clusters in space:** neighbours' same-season rate scored 0.77 / 0.75. Not known at the decision date.
- **2026 readable rows, from file names only, no values read:** 88 tiles and 5,979 of 21,498 dense plots have at least 2 clear
  tile dates in the green period, because July to September 2026 was cloudy.
- No model in this stage has been fitted, and no plot NDVI dated after 2026-03-06 has been read.

## Ground rules

- **E4 comes first.** No plot or box NDVI from the 2026 green period is read until E4 has been read (`data/evaluation/e4_auc.csv`
  exists) or E4 has been reported as unreadable after its last check on 2026-12-07. The script enforces this. E4's rules,
  frozen configuration F and the served model are unchanged by this stage.
- **Before that point**, Sentinel-2 is read only for dates before 2025-12-20, the test's decision date, plus the four green
  periods stage P already read.
- **One use.** The 2026 result is read once. Nothing is changed or retried on it.
- **Reporting.** Every result goes into `docs/execution-notes.md` and the thesis, whichever way it comes out.

## The model

Logistic regression, standardised inputs, scikit-learn defaults (C = 1), no class weights, no season term, no tuning. Per plot, at
the decision date d = window start − 90 days, on the Sentinel-2 outlines:

1. **`green_recent`:** the highest plot NDVI in the 175 days before d, with at least 2 views. Plot NDVI on a date is stage P's:
   the median over pixels whose centre lies in the outline, on dates when at least half are clear (SCL 4–7). 175 days is the
   longest look-back the earliest training row allows, because the imagery starts on 2024-01-01.
2. **`dip_plot`:** the A2 dip-depth rule on the plot's own radar, cut at d.

A missing input takes the training half's median, as A2.

**Training:** tile halves, `SPLIT_SEED=11`; each half is scored by a model fitted on the other half's dense plots.
**Training windows:** 2024-10-17 and 2025-04-03. 2024-03-27 has no imagery before its decision date. 2025-10-15's green period
ends after the test's decision date.

## The label

Stage P's optical-bad (peak in the green period, at least 2 views, anomaly ≤ −0.15), with one change. **The reference leaves out
the season the input read,** because otherwise the input and the label share a number:

| Window | Decision date | Season the input read | Reference seasons (median, at least 2 with a value) |
|---|---|---|---|
| 2024-10-17 | 2024-06-25 | none in the set | 2024-03-27, 2025-04-03, 2025-10-15 |
| 2025-04-03 | 2024-12-22 | 2024-03-27 | 2024-10-17, 2025-10-15 |
| 2025-10-15 (check only) | 2025-07-05 | 2024-10-17 | 2024-03-27, 2025-04-03 |
| 2026-03-20 (test) | 2025-12-20 | 2025-04-03 | 2024-03-27, 2024-10-17, 2025-10-15 |

The 2026 green period is weeks 16–26: 2026-07-10 to before 2026-09-18.

## Checks on seen seasons (reported, no rule, no change follows from them)

Fitted as above: on 2024-10-17 only, tested on 2025-04-03; on both training windows, tested on 2025-10-15. A poor result here does
not stop the test.

## Freeze

Before any 2026 NDVI is read, a dated section below records that the fitted models and all comparison scores are saved, committed alone.

## The test: G1 and G2

**Rows:** dense plots with a 2026 label on the key above, scored by the model of the other half. If fewer than 30 are optical-bad,
report "too few to test", and G cannot pass. AUC, tile bootstrap (1,000 resamples of whole tiles, rng seed 0), 95%.

- **G1, signal real:** the model's interval lies above 0.5.
- **G2, better than the simple rule:** the paired interval of (model − dip rule per block) lies above 0. The dip rule per block
  scored highest on the optical key in stage P, and is the likelier final block model.
- **CONFIRMED:** G1 and G2. **Otherwise:** NOT CONFIRMED, reported as such.

## Reported, not in a rule

- `green_recent` alone, `dip_plot` alone, and the plot's own reference level alone. The last checks a statistical effect, since a
  plot with a high reference has further to fall, and it uses no season's outcome.
- The plot CNN: stage P's settings, trained on windows ending before d, by half, with inputs cut at d.
- F, the served block score, if E4 was read.
- Cuts −0.10 and −0.20, stage P's unchanged label (all other seasons in the reference), the radar label if E4 was read, and the
  area-weighted plot mean against the block score on E4's optical rows, if there are at least 30 bad rows.

## What the result means for the decision

- **Changes nothing automatically.** The block keeps the approve or decline decision either way, and the served model follows E4's rule.
- **If CONFIRMED:** one fresh season shows greenness history adds signal on this key. The student decides whether it appears on the
  dashboard as a second view. Using it in a decision would need more seasons.
- **If NOT CONFIRMED:** reported as tried. No variant is tested on 2026.

## Caveats written in advance

- **One season, off-season, cloud-selected.** Only tiles clear on at least 2 dates are readable, which may not represent the area.
- **The key is a second opinion,** not ground truth. Weeds, a late season or a missed peak can mislead it, and clouds can affect
  neighbouring plots together. Tile-level intervals allow for that only in part.
- **Seen training seasons.** The training windows were read in stage P, and the idea came from looking at them.
- **Outlines use later imagery.** They are traced from images up to mid-2026, after the decision date.
- **A later reference.** Training labels and the test label use 2025-10-15 in the reference, which ends after the decision date. It
  holds no 2026 data, and each half is trained on other tiles' plots, but a lender could not have computed that exact label at d.
- **A small overlap.** 2025-04-03's look-back includes the first 6 days of 2024-10-17's green period, which stays in its reference.
- **Plots are not farmers,** and passing does not show the model predicts repayment.

## Freeze (2026-11-02, before any 2026 greenness value was read)

Nothing has been read from the 2026 green period: `data/evaluation/g_ndvi_2026.csv` does not exist. The test stage refused to run when tried, because E4 is not settled. No rule above has changed.

**Saved, with SHA-256:**
- `data/evaluation/g_scores.csv` (every score for all 21,498 dense plots): `3fab77d1119decee264025c914be79df07c202e1de1f6002a54b7cf8d9c25491`
- `data/models/g_greenness_models.joblib`: `d6111aa06b4d0d16979ffacb6a79213511333cde533b083f9f21138778485a0e`
- `notebooks/g_greenness.py`: `ee4597d6ec1b393d99ce3c5a7eea77d04b4f3c2f2dc5b2c49986b3868923fa39`

**Seen before freezing, no change followed from them:**

| Check on seen seasons | Rows (bad) | Model [95%] | Dip rule per block [95%] | Model − dip rule per block [95%] |
|---|---|---|---|---|
| Off-season 2025-04-03 | 20,075 (1,177) | 0.661 [0.620, 0.703] | 0.542 [0.490, 0.585] | +0.120 [0.048, 0.198] |
| Main season 2025-10-15 | 8,824 (298) | 0.481 [0.400, 0.536] | 0.624 [0.566, 0.681] | −0.144 [−0.258, −0.046] |

- **Fitted coefficients:** lower recent greenness and deeper plot dips raise the score, in both halves.
- **Rank correlations of the frozen scores**, which use no label: model against dip rule per block −0.42, against plot CNN −0.14.
- **Dry run of the test stage,** on made-up 2026 peaks and no imagery, to check the code runs: model 0.469 [0.446, 0.494], reference level alone 0.347. So on pure noise the label's chance level is not exactly 0.5: a plot with a high reference has further to fall. On this run the effect worked against the model. The result was not used to change anything.

**Failed runs:** the first freeze stopped on a lookup bug (a repeated box index) in the plot CNN step, after saving the logistic models and before any comparison score. The refit models have the same hash, and the fix touched only that lookup. The first version of the script called a method that does not exist; that was fixed before any run.

**Still to add, reported only:** the comparisons with F, the radar label and E4's block rows need E4's files, so they are added when those exist. They cannot change G1 or G2.


## Added 2026-11-03, before any 2026 greenness value was read: late planting

**No rule above changes.** Press reports found on 2026-11-03 say the 2026 off-season ran late because of a water shortage: planting about 49% around 18 June and 98% by 16 September, harvest 9.3% on 16 September. The green period is fixed at 10 July to before 18 September, so a healthy late plot may not reach its peak inside it and can read as optical-bad. The size is unknown.

**Reported beside G1 and G2, no rule:** the same AUCs with the latest quartile of radar-detected planting removed, and on a key re-read from 35 to before 105 days after each plot's planting. Planting dates for 2026 are read only after E4 is settled. Stage K (`docs/preregistration-2026-11-03-keys.md`) measures the effect on past seasons.

## Added 2026-11-19: deferred

Under the 2026-11-19 amendment to `docs/preregistration-2026-11-01.md` (option B), this stage is deferred to future work. No 2026 data is read for it in this project. The rules and hashes above stand unchanged.
