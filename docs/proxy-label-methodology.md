# Proxy-Label Methodology

## Problem

Credit scoring is supervised learning: each training example requires an outcome label
(repaid / defaulted). No lender repayment data is available to this project. Generating
synthetic labels would make validation circular — the model would merely recover the
rules used to fabricate the labels — and the results chapter indefensible.

## Design

We substitute the unobservable outcome (loan default) with a measurable proxy that is
causally linked to it: **a season of severe agricultural underperformance ("distress")**.
For smallholders, yield failure → income shock → repayment failure is the dominant
default pathway, and is well documented in agricultural finance literature (cite:
smallholder credit risk / yield-shock studies — to be compiled in lit review).

The thesis claim becomes a two-link chain, each independently defensible:

1. **Empirical link (this project):** satellite-derived features predict *future*
   agricultural distress, validated on real archive data at scale.
2. **Literature link (cited):** agricultural distress is a primary driver of
   smallholder default.

## Label definition

Unit of observation: **plot-season** (one plot, one cropping cycle).

A plot-season is labeled **distress = 1** if any of the following hold, else 0:

- **Yield-shortfall criterion:** seasonal peak vegetation amplitude (S1 VH amplitude,
  cross-checked with peak NDVI where cloud-free observations exist) falls below a
  threshold relative to the plot's own historical median — initial choice: < 60% of
  plot median, sensitivity-tested at 50/60/70%.
- **Missed-season criterion:** no transplanting signature detected in a season where
  the MADA irrigation calendar scheduled one. *Revised 2026-10-03:* a window where a
  planting flood IS detected but the season runs past the length cap (now 250 days,
  previously 200) is excluded rather than labelled missed — those seasons were shown
  to be planted (see execution-notes, "Label-rule revision").
- **Flood-damage criterion:** an unscheduled flooded-ground radar signature (sustained
  backscatter collapse) during the growth phase, followed by failure to reach normal
  peak amplitude. *Revised 2026-10-09:* such seasons are now left unlabelled. A
  Sentinel-2 audit found them greener than normal seasons (agreement 0.37, 95% CI
  0.26-0.48, 27 labels): standing water under a healthy crop lowers the radar peak, so
  the "shortfall" is a measurement artefact. Bad labels are now amplitude shortfall
  and missed season only (see execution-notes, "Label audit").

Thresholds are hyperparameters of the label, not the model — report label prevalence
under each setting and show result robustness across them.

## Anti-circularity firewall

Features and labels both derive from satellite data, so they MUST be separated in time:

- **Features:** seasons 1…k for a plot (consistency, cycles/year, growth rates,
  flood history, calendar synchrony).
- **Label:** distress outcome of season k+1.

The model therefore performs genuine forecasting — past behavior predicting a future
outcome — structurally identical to payment history predicting future default in
conventional bureau scoring. No feature may use any observation from the labeled season.

## Validation plan

- **Temporal holdout:** train on seasons up to 2023, test on 2024+. No random k-fold.
- **Spatial holdout:** train on a subset of MADA irrigation blocks, test on held-out
  blocks, to demonstrate geographic generalization.
- **Ground-truth survey (50–100 farmers, via FAMA / Pertubuhan Peladang):** ask about
  recent bad seasons and whether they caused loan/supplier payment difficulty.
  Agreement between survey responses and satellite-derived labels validates link 1→2
  empirically. This repurposes the survey from "collect mobile-behavior distributions"
  to "validate the proxy" — a sharper, smaller, more publishable job.

## Stated limitations (for thesis)

- Distress is a component of default risk, not its entirety (off-farm income,
  household savings, and informal borrowing buffer some farmers through bad seasons).
- Label noise from boundary errors on small plots (~0.3–0.6 ha → 30–60 Sentinel pixels).
- Mobile behavioral features remain simulation-based unless partner data materializes;
  their contribution is framed as a sensitivity study, not an empirical claim.
