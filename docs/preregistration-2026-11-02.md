# Pre-registration: stage P, does the plot model still beat the block score after the fixes? (written 2026-11-02, before any P result)

This file fixes the question, the method and the decision rule **before** anything is run. It is committed alone, so git
dates the rules ahead of the results. Any later change to a rule is a new dated section below, with its reason, and is
never an edit to the rules above. Stages A–E are in `docs/preregistration-2026-10-30.md` and
`docs/preregistration-2026-11-01.md`.

## Why this stage

The plot model passed its test on 20 Oct 2026 (Sentinel-2 outlines, plot minus block +0.103 and +0.058 within-season AUC).
The block model has since been refit on inputs cut at the decision date (A1) and on the merged-season guard labels (C2).
The plot model has had neither, so the two are not like for like. Its answer key is also built from the plot's own radar,
which may favour a plot model, and it has had no independent check of the kind E1 gave the block model.

The student asked for this test on 2026-11-02, after learning that the block alone sets approve or decline.

## What was already known when these rules were written

- The 20 Oct result: plot AUC 0.729 / 0.719, block 0.626 / 0.661 on the plot answer key, intervals above 0 in both years.
- The earlier Fields of The World outlines did not pass (2 Oct-built outlines, result 14 Oct).
- E1 on the block model: optical AUC 0.513 / 0.589, signal not real by its rule, and the dip rule ties the CNN.
- The same boxes and years were used on 20 Oct, so **this is a re-test on seen data, not a fresh test.**
- No plot-level optical label, and no plot-level score under the fixes, has been computed.

## Ground rules

- **No 2026 test data.** Nothing here reads `data/e4` or any Sentinel-2 file dated 2026 or later. The 2026 window is not
  used. Frozen configuration F and the E4 rules are unchanged by this stage. The plot model is not F.
- **Data, split, metric.** As stages A–E: tile halves `SPLIT_SEED=11`, Sentinel-2 outlines (`data/fieldlevel_s2/fields.json`),
  bad-weighted within-season AUC per fold (2024, 2025), paired tile bootstrap (1,000 resamples of whole tiles, rng seed 0).
- **Reporting.** Every result goes into `docs/execution-notes.md` and the thesis, whichever way it comes out.

## The plot model under test

`cnn_seq_feat`, settings unchanged, trained on plot series, with these changes only:

- **Inputs at the decision date,** d = window start − 90 days: the curve and encoder (already so), the 9 measurements
  (complete seasons before d), `calendar_synchrony_days` pooled over all plots at d, and `prior_missed` and `last2_missed`
  (windows ending before d).
- **Training windows:** only those ended before the fold's first decision date (as `deep_holdout._serving_folds`).
- **Labels:** the current label rule, including the merged-season guard, on the plot's own radar, with the existing v2
  check on missed seasons (a "missed" plot-season with a v2 planting is left unlabelled).

The other half's plots and the production boxes' plots train the model; the held-out half's plots are scored.

**Block score:** `cnn_seq_feat` from `deep_holdout_predictions_serving90_c2.csv`, unchanged, matched by box, window, jitter
and seed, so it cannot be tuned against this test. Each plot takes its box's score.

**Test rows:** plot-seasons of held-out boxes in the 2024 and 2025 folds with a plot label and a served block score, as on
20 Oct.

## P1. Radar answer key (the same rule as before)

Plot model − block score on the plot radar key.

- **CONFIRMED:** the paired 95% interval lies above 0 in both 2024 and 2025 on the un-jittered run, training t = 0.
- **Otherwise:** NOT CONFIRMED.

## P2. Independent answer key (optical)

The E0/E1 definition, applied to each plot and carried over unchanged. It uses no radar reading and no model score.

- **Plot NDVI on a date:** the median over pixels whose centre lies in the outline (on the 10 m tile grid of the outline's
  own tile), on dates when at least half of them are clear (SCL 4–7).
- **Green period:** as E1. Off-seasons weeks 16–26, main seasons weeks 12–22 after window start.
- **Peak:** the highest value in the green period, with at least 2 views.
- **Anomaly:** peak minus the median of the plot's peaks in its other seasons, at least 2 others with a value, among the
  four windows 2024-03-27, 2024-10-17, 2025-04-03, 2025-10-15.
- **Optical-bad:** anomaly ≤ −0.15. Sensitivity, reported but not used in a rule: −0.10 and −0.20. The cut is not changed
  after the counts are seen.
- **Rows:** P1's test rows with an anomaly value. If a year has fewer than 30 optical-bad rows, report "too few to test"
  for that year, and P2 cannot pass.

**Reading.**
- **Signal real:** the plot model's 95% interval lies above 0.5 in both years.
- **Plots beat blocks:** the paired 95% interval of (plot model − block score) lies above 0 in both years.

## Reported, not in a rule

- **Block's own scale:** the area-weighted mean plot score per box against the block score, on the block's radar label
  and on the block's optical label (E1 rows). Paired tile bootstrap. These keys favour the block, as P1 may favour plots.
- **Simple rule:** the dip-depth rule (A2) run on each plot's series, and the block's dip-depth score given to its plots,
  against the plot model on P1's and P2's keys. The dip rule is the likelier final block model.
- **Three trainings:** t = 0, 1, 2 for the plot model, AUC averaged, against the block's `_serving90_d0` t = 0, 1, 2. A single
  run varies by about ±0.02 and the bootstrap does not capture it.
- **Also:** within-box ordering, missed-season and weak-harvest AUCs, decline-5% caught, jittered runs (0.15 dB, seeds 1–3,
  matching block seeds), coverage, the existing Sentinel-2 standing-water check, and the plot rows' served-only AUC.

## What the result means for the decision

- **Eligible to replace the block:** P1 CONFIRMED **and** P2 "plots beat blocks". Eligible does not mean switched. The
  student decides, and a switch needs its own pre-registered test on fresh data, because this one re-uses seen seasons.
- **Otherwise:** the block keeps the decision and the plot model stays a layer under it, described with the result found.

Whichever way it comes out, the served plot layer is refit once on the same inputs and labels, because the dashboard shows
its ranks, and the change in ranks is reported. That refit does not touch the block model or its scores.

## Caveats written in advance

- **Seen data.** The same boxes and years as 20 Oct; the S2 outlines were chosen after the FTW outlines failed.
- **Outlines use test-year imagery.** They are traced from Sentinel-2 images from 2024 on, which include the test seasons.
  A plot that failed may separate from its neighbours and so get a cleaner outline, which the block score cannot use.
  This could favour the plot model on both keys and is not measured here. S2 was not fetched before 2024.
- **Radar key.** P1's key comes from the same radar as the plot model's inputs.
- **Optical key.** A second opinion, not ground truth: weeds, a late season or a view missing the peak can all mislead it.
  Plot medians are purer than box medians, so the label itself is not on the same footing as E1's.
- **Plots are not farmers.** Outlines can merge neighbours who plant on the same days, and no plot is linked to a borrower.
- **Two years, one run.** Passing does not show the model predicts repayment.

## Amendment, 2026-11-02 (before any P result)

**The Sentinel-2 date limit.** The ground rules above say nothing reads a Sentinel-2 file dated 2026 or later. That contradicts
P2, which adopts E1's green periods: the main season 2025-10-15 runs from 2025-12-26 to before 2026-03-06. The script's guard
stopped the run on this before any file was read, so no plot NDVI, label or score had been computed.

**Rule from here:** Sentinel-2 files are read only inside the four green periods of P2, the latest ending before 2026-03-06.
This is 14 days before the 2026 test window's start slot (2026-03-20) and months before its green period (weeks 16–26). It
keeps what the rule was for: no reading of the 2026 window's imagery. `data/e4` stays unread, and the 2026 window stays unused.
E1 read the same dates for the block label.

**Correction, no rule affected.** "What was already known" says "2 Oct-built outlines" for the Fields of The World set. That
was wrong: those outlines were selected on 13 Oct and their test result came on 14 Oct.
