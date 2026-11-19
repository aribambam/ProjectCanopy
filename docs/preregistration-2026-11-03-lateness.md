# Pre-registration: stage H, does last year's planting lateness add anything? (written 2026-11-03, before any 2026 value was read)

This file fixes the question, the method and the decision rule **before** the test. It is committed alone, so git dates the rules ahead of
the results. Any later change is a new dated section below, with its reason, never an edit to the rules above. The idea came from looking at
seen seasons in stage K, so those seasons cannot count as evidence for it. Only 2026 can.

## Why this stage

Stage K (`docs/preregistration-2026-11-03-keys.md`) was asked whether late planting affects past scores. Its follow-ups, which were not
pre-registered, found a plot's or block's lateness in the same-type season a year earlier was a strong signal on the greenness key. That lateness is known at the
decision date. The served model sees how far planting is from the region's rhythm, without its sign, so it does not have this as an input.

The student asked on 2026-11-03 for testing that might improve the model, at my discretion.

## What was already known when these rules were written (exploratory, all seen seasons)

| Blocks, last-year lateness | 2024-03-27 | 2024-10-17 | 2025-04-03 | 2025-10-15 |
|---|---|---|---|---|
| Greenness key: lateness / block CNN / dip per block | 0.586 / 0.501 / 0.504 | 0.582 / 0.505 / 0.571 | 0.697 / 0.413 / 0.536 | 0.879 / 0.787 / 0.762 |
| Radar key: lateness / block CNN / dip per block | 0.535 / 0.728 / 0.694 | 0.692 / 0.771 / 0.763 | 0.580 / 0.763 / 0.767 | 0.700 / 0.668 / 0.667 |

- **Block score plus lateness.** Fitted on 2024, scored on 2025, radar key: +0.022 [0.012, 0.032] on the CNN. Fitted on 2025, scored on 2024: −0.012 [−0.029, 0.003].
- **Plots, greenness key:** lateness 0.607 [0.526, 0.661] / 0.646 [0.609, 0.681]; plot − dip per block +0.053 [−0.021, 0.134] / +0.091 [0.057, 0.127]. Within tile-season it falls from season to season, for
  example 2025-10-15 from 0.705 to 0.656, and within block to 0.585, so much of the signal is about areas, not single plots.
- **Same plot's lateness this season** on the greenness key: 0.655 / 0.673. It is not known at the decision date, and it is one reason a fixed green period can mislead.
- No 2026 greenness, flag, planting date, E4 row or model score was read.

## Ground rules

- **E4 and G come first.** Nothing in this stage changes their rules or files. The test runs only after E4 is settled, on the rule used in stage G, and does not read any 2026 value before then.
- **One use.** No variant of this rule is tested on 2026.
- **Reporting.** Every result goes into `docs/execution-notes.md` and the thesis.

## The score

**L, last-year lateness:** days from the start of window 2025-04-03 (2025-03-22) to the first transplant before the next window opens (2025-10-03), from the production season detector on the unit's own radar, cut at the test's decision
date 2025-12-20. Higher means more risk. A unit with no transplant takes the median of the set. No fitted parameter.

**C, block score plus lateness:** b₁ × logit(block CNN) + b₂ × (L − mean) / sd, with b₁, b₂, mean and sd frozen now. Logistic regression, scikit-learn defaults, fitted on the radar label on the
out-of-fold 2024 and 2025 block rows (`deep_holdout_predictions_serving90_c2.csv`, sigma 0), each with L from the same-type season a year earlier.

## The test

Tile bootstrap as elsewhere, 1,000 resamples, rng seed 0, 95%. Floor: 30 bad rows, otherwise "too few to test".

- **H1, adds to the served score (radar key, blocks).** On E4's rows, the paired interval of (C − F) lies above 0, each averaged over E4's trainings t = 0, 1, 2 where F has them. If E4 could not be read: "could not be read".
- **H2, greenness key (plots).** On G's rows and label: L's interval lies above 0.5, and the paired interval of (L − dip per block) lies above 0.
- **CONFIRMED:** H1 and H2. **Otherwise:** NOT CONFIRMED, reported with each part.

## Reported, not in a rule

L on E4's block rows on both keys; L within tile-season and within block; the optical cuts −0.10 and −0.20; with the latest quartile of 2026 planting removed, and on a key re-read 35 to before 105 days after planting, where 2026 planting dates can be read; by radar flag.

## What the result means for the decision

- **Changes nothing automatically.** The block keeps the decision and the served model follows E4's rule.
- **If CONFIRMED:** one fresh season supports adding it. The student decides; serving it would still need the fairness point below settled.
- **If NOT CONFIRMED:** reported as tried, and the seen-season figures stay labelled exploratory.

## Caveats written in advance

- **The idea came from seen seasons.** Their figures may be flattered by selection among the follow-ups tried.
- **2026 may flatter it.** A water shortage made 2026 late, the green period is fixed, and lateness is steady (Spearman 0.45–0.57 between years). So H2 may partly reward a calendar effect. H1 is on a different key and carries more weight.
- **Cause unknown.** Possible causes are later water delivery, flood-prone land or farming habits. Late planting after the Nov–Dec 2024 flood may drive the 2025-10-15 figure. These are inferences; nothing here separates them.
- **Fairness.** If lateness comes from where water arrives last, a score using it would mark farmers down for something they do not control, and tail-end land may mark poorer households. That needs thought before any use in a decision.
- **One season, off-season,** radar partly unread by then, plots are not farmers, and nothing here connects to repayment.

## Freeze (2026-11-03, before any 2026 value was read)

Nothing from 2026 has been read: `g_ndvi_2026.csv` and `e4_auc.csv` do not exist, and the test stage refused to run when tried. No rule above has changed. The code was run once on made-up 2026 peaks, with outputs kept outside the project, to check it works; that is noise and no value from it is used.

**Saved, with SHA-256:**
- `data/evaluation/h_scores_box.csv`: `f11bd59ea0239dcc709ece69e38d1f6952b324ef74da607e43a5a0de0650ef79`
- `data/evaluation/h_scores_plot.csv`: `5f6ff14cca54a201e32c88575d41400f0c6a6eccecf8f0160833cdc1cac567ec`
- `data/evaluation/h_coefficients.json` (b₁ 0.748, b₂ 0.257 per sd, mean 61.2, sd 25.4; 18,231 rows, 799 bad): `e9c169da2ba2b25c4e9920b3decc44d774990e8c604cc5b22cecbb941ab849ea`
- `notebooks/h_lateness.py`: `d83462f3c98ce322fdad86f170bf5ba605232ef969ca8f160fd174c86f728c34`

**Still to add, no rule changed:** H1 and the reported comparisons need E4's files, so they are added when those exist. They use C's frozen coefficients.

## Added 2026-11-19: deferred

Under the 2026-11-19 amendment to `docs/preregistration-2026-11-01.md` (option B), this stage is deferred to future work. No 2026 data is read for it in this project. The rules and hashes above stand unchanged.
