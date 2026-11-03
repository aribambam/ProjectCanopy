# Pre-registration: stage R, is the dip rule reading the detector or the crop? (written 2026-11-03, before any R result)

This file fixes the questions, the method and how results are read **before** anything is run. It is committed alone, so git
dates the rules ahead of the results. Any later change is a new dated section below, with its reason, never an edit to the rules above.

## Why this stage

The dip rule (A2's `dip_depth`) is likely to be served in the 9 Nov build. It ranks blocks by how deep their flood dips were over
the two years before the decision date. The radar key calls a season "missed" when no dip clears −21 dB. So a block whose dips sit
near that line may score as risky because the next dip may fall just short of the line, even when the field was planted. The
student asked on 2026-11-03 to test this.

## What was already known when these rules were written (seen seasons)

- **A2 / E1, served block rows:** dip rule 0.709 / 0.695 on the radar key, CNN 0.737 / 0.694 (first training). On the block optical
  key: dip rule 0.512 / 0.611, CNN (3 trainings) 0.513 / 0.589.
- **A2 tertiles:** 220 of 348 and 224 of 365 bad seasons fall in the shallowest third of dip depth.
- **C1:** moving the line to −20.5 dB removes 20.5% of missed labels, and −21.5 dB adds 33.4%; weak-harvest labels move ≤ 12%. The
  CNN's AUC went −0.020 / −0.028 and +0.021 / +0.031. The dip rule was not scored on these labels.
- **C3 / E0:** with a green-period view, 82% / 73% of radar-missed rows have peak NDVI ≥ 0.60. E2: three in four radar-missed rows
  look like the box's usual seasons even in the purest boxes.
- **Not in the notes:** the dip rule's block AUC split by outcome type, and on line-robust labels. The row files were opened only to
  check that they join (C1's −21.0 labels match all 18,038 rows' labels).
- No 2026 value was read.

## Ground rules

- **Rows:** `data/evaluation/a2_baselines_serving90_c2.csv`, 18,038 served hold-out block rows, test years 2024 and 2025, un-jittered.
  Scores: `dip_depth` (higher = riskier) and the CNN `prob` (first training, as A2). 2026 is not read.
- **Labels:** `y` as served. Threshold labels from `c1_threshold_labels.csv` (C1, before the C2 guard; they match `y` on all rows).
  Optical anomaly from `e0_rows.csv` (E1's key: peak NDVI in the green period minus the box's median peak in its other seasons).
- **Method:** within-season AUC, weighted by bad rows (as A2). 95% tile bootstrap, 1,000 resamples of whole tiles, rng seed 0.
  Floor: 30 bad rows in a set, otherwise "too few to test".
- **One run.** A code error may be fixed and logged. No method changes because of a result.
- **Changes nothing automatically.** The served model and every earlier rule stay as they are.

## R1. Line-robust labels (primary)

A row is **line-sensitive** if its C1 label at −20.5 dB or at −21.5 dB differs from its label at −21.0 dB, or it has no label at
either. All other rows are **line-robust**.

- AUC of the dip rule and the CNN on line-robust rows, per year.
- Reported: counts of line-sensitive rows, bad and normal; each score's AUC on all rows minus on robust rows (paired).
- **R1 passes** if the dip rule's interval on line-robust rows lies above 0.5 in both years.

## R2. Weak harvests

AUC on weak-harvest rows (`amplitude_shortfall`) against normal rows (`none`), with missed seasons left out. Weak harvest is judged
on the size of the season's peak against the box's own seasons, not on the −21 dB line.

- **R2 passes** if the dip rule's interval lies above 0.5 in both years.

## R3. Missed seasons that look planted (descriptive, with a reading)

On rows with an optical value: **missed, looks planted** = missed season with anomaly > −0.15; **missed, not green** = missed season
with anomaly ≤ −0.15. AUC of each score for each group against normal rows with a value. Both years pooled (within-season AUC
across all four windows), because the not-green group is small. Paired interval of (looks planted − not green).

- **Reading:** if the dip rule reads real failure to plant, it should rank not-green misses higher than ones that look planted. An
  interval below 0 reads "points to real non-planting"; above 0 reads "points to the detector"; containing 0 reads "cannot tell".
  Under 30 rows in either group: "too few to test".

## Reported, not in a rule

- AUC of both scores on the −20.5 and −21.5 dB labels, per year.
- Each score's riskiest 5% per window: share line-sensitive, share missed, and share of missed rows that look planted.
- Dip rule − CNN, paired, on line-robust rows and on weak harvests.

## How the result is read

- **Reads more than the line:** R1 and R2 pass.
- **Mostly the line:** R1 fails in either year.
- **Otherwise:** mixed, reported with each part.

## Caveats written in advance

- **Robust rows are not free of the line.** Rows far from the line can still be shaped by the same detector. R1 removes only the
  half-decibel cases.
- **The optical key is noisy and cloud-limited,** and box NDVI mixes neighbouring fields and weeds, so a "looks planted" miss may
  still be unplanted, and the reverse.
- **Weak harvests need a detected season,** so the detector still has a part in R2.
- **Seen seasons,** and the CNN is graded on the same key, so this cannot show which score is closer to real crop failure, only how
  much of the dip rule's lead depends on the line.
- Plots are not farmers, and nothing here connects to repayment.
