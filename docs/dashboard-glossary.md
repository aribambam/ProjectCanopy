# Dashboard Glossary — every term on the Layer 3 screen, explained

This document explains every term, number, and design decision visible in the
Project Canopy lender dashboard (`notebooks/run_dashboard.py` →
http://127.0.0.1:8000/), assuming no prior satellite or credit-risk
background. Read it top to bottom once and you should be able to defend any
element of the demo in a viva.

The last section explains how this relates to *actual* credit scoring — what
this system is, what it is not yet, and what would close the gap.

---

## 1. What the dashboard actually is

A **read-only viewer over pre-computed results**. The heavy work (satellite
extraction, season detection, model scoring, narrative generation) happens in
a batch run (`notebooks/run_layer9.py`) that writes files to `data/scores/`.
The dashboard (FastAPI + one HTML page) only reads those files. It makes no
Google Earth Engine calls, no model calls, no LLM calls at serve time.

Why this matters: a loan officer's tool must work in a branch office with
flaky internet, and its outputs must be **reproducible** — the same inputs
always produce the same screen. "The dashboard is thin by design" is a
feature, not a shortcut.

**Time period**: every plot carries a Sentinel-1 radar history from
**January 2021 to late June 2026** (~5.5 years, ~10–11 rice cropping cycles,
since MADA double-crops). The score compresses that history into a single
forward-looking number.

---

## 2. The core number: `p_distress`

**Estimated probability that the plot's *next* cropping season ends in
agricultural distress**, produced by an XGBoost model trained on 2021–2025
history (Task 7).

Three things to be precise about:

- **It is a forecast, not a grade.** The model looks at a plot's track
  record and predicts the *upcoming* season — which is exactly the lender's
  question, because a seasonal loan is repaid from the upcoming harvest.
- **"Distress" is a satellite-observed proxy, not a repayment record.**
  A season counts as distressed if the radar shows one of two things
  (full definition in `docs/proxy-label-methodology.md`):
  1. **Amplitude shortfall** — the crop grew, but its peak radar signal fell
     far below the plot's own historical norm (weak harvest);
  2. **Missed season** — the plot didn't plant when its neighbours and its
     own history say it should have. (Since 2026-10-03: if the radar shows
     the field *was* flooded for planting but the season ran past the
     250-day length cap, the season is left unlabelled, not called missed.)
  (Until 2026-10-09 a third, **flood damage**, also counted. A Sentinel-2
  check showed those fields were greener than normal ones: water under a
  healthy crop fooled the radar. Such seasons are now left unlabelled.)
- **Headline metric (from 2026-10-04): within-season AUC.** A lender ranks one
  season's applicants against each other, never across seasons, so AUC is
  computed inside each test season and averaged. Pre-season model: 0.654
  (2024 seasons) and 0.723 (2025 seasons), 20 jittered runs. Pooled AUC
  (below) is still reported; it also rewards ranking a whole high-prevalence
  season above a low one, which no plot measurement can know.
- **The model's honest accuracy, pooled** (robustness harness, 2026-10-04, 584 plots,
  10 measurements, fixed XGBoost settings: 20 runs with small radar jitter, two
  rolling test periods): AUC-ROC mean 0.643 (2.5–97.5% range 0.57–0.70) on
  the 2024 seasons and 0.674 (0.60–0.78) on the 2025 seasons; PR-AUC about
  3.8× and 4.9× the base rate.
  A single run (e.g. the recorded 0.666 for 2025) is one draw from that
  spread, so quote the ranges. Useful discrimination for 11 features from
  free public radar; nowhere near a claim of certainty about any individual farm.

## 3. `risk_level` — Low / Moderate / Elevated

A display bucketing of `p_distress`, nothing more:

| Level | p_distress | Recommendation shown |
|---|---|---|
| **Low** | < 15% | eligible for standard terms |
| **Moderate** | 15–35% | standard terms with enhanced monitoring |
| **Elevated** | ≥ 35% | enhanced due diligence before extending terms |

These cut-points are **demo defaults, not tuned constants** (declared as such
in `src/canopy/reports/narrative.py`). In a real deployment they would be set
from the lender's risk appetite and cost of error, not picked by a student or
a model. Be upfront about this in the viva — it is the correct answer.

## 4. `route` — auto vs. manual_review

The dashboard's most important design idea: **the system knows when not to
answer.**

- **`auto`** — the plot's observation history is good enough to trust a
  score; `p_distress` is shown.
- **`manual_review`** — the score is **withheld entirely** (not shown
  greyed-out; not stored in `scores.csv`; structurally absent) and the plot
  is routed to a human. 30 of the 300 demo plots take this path.

A plot is routed to manual review for either of two reasons (shown verbatim
as `route_reasons`):

1. **Longest observation gap in the worst ~10% of the scored pool** —
   ranked cut, not a fixed day-count, because "poor coverage" is relative to
   the population being scored. (Implementation note: the gap distribution
   in this pool is nearly bimodal — most plots cluster at 24 or 30 days
   because they all share the same 2023–24 satellite-coverage trough — so a
   naive value-based percentile would flag 47% of plots. The rank-based cut
   flags an actual ~10%. See `src/canopy/reports/confidence.py`.)
2. **Fewer than 3 observed cropping cycles on record** — too little history
   to score against.

**Why routing exists** (the Task 7 story, worth telling): during modeling, a
model given observation-quality features let one of them (`obs_per_year`)
dominate its explanations — it was learning "how well the satellite saw the
plot," not "how the farm performs." The ruling: observation-quality features
**route, they do not score**. A farmer must never get a worse credit score
because a satellite happened to look at their field less often; instead, thin
evidence sends the case to a human.

## 5. The 11 features the model scores with

These are the model's entire view of a farm. Each is computed from the plot's
own radar time series (physics in `docs/sentinel1-feature-set.md`). Grouped
by what they mean to a lender:

**Productivity / activity**
- **`cycles_per_year`** — how many cropping cycles per year (MADA target: 2).
  The single strongest predictor. Credit meaning: land utilisation and
  income frequency; a plot cropping once a year in a double-cropping scheme
  earns half the income and signals water, capital, or tenure problems.
- **`n_canonical_events`** — total cropping cycles observed across the whole
  history (a volume-of-track-record measure; also feeds routing).
- **`observed_years`** — length of the observation history in years. *Removed from the model 2026-10-04: identical for every plot at each cutoff, so it encoded the season, not the farm.*

**Crop vigor**
- **`peak_amplitude_mean_db`** — typical radar signal at peak growth. Radar
  bounces harder off tall, dense, structured rice canopy, so a higher peak =
  stronger crop = better expected yield.
- **`growth_rate_mean_db_per_day`** — how fast the canopy signal climbs
  after transplanting. Fast establishment = healthy inputs and water.

**Stability / consistency** (variance features — credit is as much about
predictability as about level)
- **`season_length_mean_days`** — typical cycle length. (Thesis note: this
  measures flood-onset→post-harvest signal span, ~165–168 days here, not the
  agronomic transplant→harvest 100–120 days — the radar sees the field
  flooded before transplanting and drying after harvest.)
- **`season_length_std_days`** — how variable that length is season to
  season. Erratic = management or water instability.
- **`peak_amplitude_std_db`** — how variable the peak vigor is. A farm with
  good-year/bad-year swings is riskier than a steady one at the same mean.
- **`consistency_score`** — composite regularity of the whole cropping
  pattern.
- **`calendar_synchrony_days`** — how closely the plot plants with the
  regional schedule. MADA releases irrigation water on a schedule; planting
  far off it means the farmer is fighting the water calendar.

**Shocks**
- **`flood_anomaly_count`** — unscheduled flood/damage signatures (a radar
  dip *outside* the normal transplant window). Direct crop-damage history.

**Deliberately excluded from scoring** (the obs-quality family — see §4):
`obs_per_year`, `frac_low_confidence_seasons`, `longest_gap_days`. They
describe how well the *satellite* saw the plot, not how the *farm* performs.

## 6. "Key drivers", SHAP, and "impact magnitude"

Each scored plot shows its **top 3 drivers** — the features that pushed
*this particular plot's* score most, with direction:

- "…**is a contributing risk factor**" — pushed the probability **up**;
- "…**supports a lower risk assessment**" — pushed it **down**;
- **impact magnitude** — how hard it pushed (in probability-ish units;
  compare sizes within one plot, don't over-read the absolute number).

The machinery is **SHAP (SHapley Additive exPlanations)**: a game-theoretic
attribution that splits a prediction into per-feature contributions, so
"the model said 41%" becomes "41% *because* cropping frequency is low (+)
and peak vigor is steady (−)." This is per-plot, not global: the same
feature can raise one farm's risk and lower another's.

**`excluded_drivers.json`**: one feature (`observed_years`) is barred from
the driver display in this batch because it has near-zero variance across
the 300 plots — every plot has essentially the same history length, so it
cannot explain why any plot differs from another *today*, even if SHAP
attributes weight to it. Filtering it is an honesty measure, not cosmetics.

## 7. The narrative report

The paragraph of prose per plot is generated by a **deterministic template**
(`src/canopy/reports/narrative.py`) — every number is copied from the scored
row, every directional phrase derived from the sign of that feature's SHAP
value. **There is no LLM in this path.** An LLM inventing a credit-decision
justification is a regulatory nightmare, so the design makes hallucination
*structurally impossible* rather than policy-forbidden. (An optional
LLM "polish" pass exists behind an API-key check and may only reword tone —
never alter a number, direction, or route. It is off by default and was
never exercised.)

**Faithfulness test** (`tests/test_narrative_faithfulness.py`, 9 tests, runs
inside the batch pipeline and *blocks* completion on failure): machine-checks
that every number in every narrative matches the underlying data, that
directional phrases match SHAP signs, and that manual-review narratives
contain no score. This is the thesis line: *the system's explanations are
tested, not trusted.*

**`TODO(user): Bahasa Malaysia translation`** — a deliberate placeholder
marking where the BM farmer/officer-facing text goes; documented future work.

## 8. The three worked examples

Hand-picked plots demonstrating the three decision archetypes:

- **`mada_0117` — clear approve**: strong regular double-cropping, low
  p_distress, drivers all favourable.
- **`mada_0072` — clear flag**: routed to **manual review** — the headline
  demo of "the model knows when not to answer": no score anywhere, just the
  routing reason and a human hand-off.
- **`mada_0086` — borderline**: mid-range probability with mixed drivers —
  the case where SHAP earns its keep, because "42%" alone doesn't tell an
  officer *what to go check*.

## 8b. "Check a plot" (added 2026-10-11)

The other views score **250 m blocks**: each box holds a median of 7 farm
fields (Fields of The World outlines), so a block score describes a
neighbourhood, not one farmer. This tab is how an officer gets to the
farmer's own plot.

- **Outline**: the officer draws the plot (click each corner) or zooms in and
  clicks a **Fields of The World** outline (open, AI-predicted field
  boundaries, CC-BY-4.0; not surveyed parcels).
- **This plot: planted X of Y seasons**: from the plot's *own* radar, pulled
  from Earth Engine on demand (about 10 s the first time, then cached in
  `data/drawn/`). "Planted" = the radar dropped to −22 dB or lower around the
  planting window (the pre-planting flood), then climbed back at least 3 dB
  within 120 days (the crop growing). Rule in `canopy.features.planting`,
  chosen on half of 1,530 test fields and scored once on the other half
  against Sentinel-2 standing water (`notebooks/plot_level_planting_v2.py`).
  On plots ≥ 0.2 ha it agrees with Sentinel-2 about as well as the block's own
  reading; it is a planting signal only (no crop strength) and has never been
  checked against repayment.
- **Too small to read**: plots under 0.2 ha. Their radar is too noisy (the
  rule raised many false "not planted" flags there), so no plot history is
  shown.
- **Too early to say**: the record ends before regrowth could show.
- **Its block**: the score of the scored 250 m box the plot's centre sits in,
  shown separately and never relabelled as the plot's score. If the plot is
  outside every scored box, no block score is given (the nearest box is named
  with its distance only). Held-back blocks show no score, as everywhere else.

Credit analogy: the block score is a postcode score; the planting history is
the individual's own record of *whether* they paid each month, not *how much*.

---

## 9. How this relates to actual credit scoring

The honest framing, in five steps. This is the section to internalise for
the "so is this a real credit score?" question.

### What a real credit score is

A production consumer/agri credit model estimates **PD — probability of
default**: the chance a borrower misses payments over a defined horizon
(e.g. 90+ days past due within 12 months, roughly Basel-style). It is
trained on **actual repayment records**, calibrated so the probabilities
mean what they say, often rescaled onto a familiar **scorecard** range
(e.g. 300–850), and cut into approve/refer/decline bands by an explicit
business policy that prices the cost of a bad loan against the profit of a
good one. It lives under model-risk governance: documentation, validation
on out-of-time samples, monitoring for drift, and adverse-action reasons
for every decline.

### What Project Canopy is, in those terms

A **PD-style model for a proxy of default**. The full mapping:

| Real credit scoring concept | Project Canopy equivalent | Status |
|---|---|---|
| Default event (90+ DPD) | Satellite-observed distress (proxy label) | **The one substitution everything rests on** |
| PD | `p_distress` | Same mathematical object, different target |
| Application data / bureau file | 11 radar features from the plot's own history | Complete |
| Out-of-time validation | Two rolling temporal folds under a robustness harness, 584 plots (AUC ~0.64–0.67, with ranges) | Complete; 2025 seasons no longer untouched |
| Adverse-action reasons | SHAP drivers + deterministic narrative | Complete, machine-tested |
| Refer-to-underwriter rules | Confidence routing (manual_review) | Complete (demo thresholds) |
| Scorecard scaling (300–850) | Not built | Trivial rescaling; add if a partner wants it |
| Probability calibration | Not tuned | Standard post-processing (Platt/isotonic) |
| Cutoff policy | Demo bins (15%/35%) | Needs a lender's economics |
| Validation against real repayment | **Missing** | The Agrobank aggregate-arrears ask |

### The load-bearing assumption

The whole system rests on one economic claim: **for a smallholder whose
income is the harvest, crop distress and loan default are tightly coupled.**
A farmer whose season fails has, mechanically, less money to repay. That
claim is plausible and literature-supported, but this project has **not
verified it against Malaysian repayment data** — and says so. That is why
the model predicts "distress," never "default," in every document and every
screen.

### What would turn it into actual credit scoring

1. **Validate the proxy** — the single highest-value step: obtain
   *aggregate, anonymised* arrears rates by area/season from a lender
   (the Agrobank thread) and check that satellite-distress rates move with
   real arrears rates. No individual data needed; a correlation at district
   level already converts the proxy from assumption to evidence.
2. **Calibrate and set cutoffs with a lender** — probabilities tuned on
   their portfolio economics, bins replaced by their risk appetite.
3. **Fuse with conventional data where it exists** — satellite features as
   a *complement* to repayment history for thin-file farmers, not a
   replacement. (The Task 8 lift curve already quantifies when adding a
   second data source helps vs. hurts: below signal-correlation ρ≈0.07 it
   damages AUC; the same logic applies to any fused source.)
4. **Governance wrapper** — model documentation, drift monitoring
   (retraining as new seasons arrive), and human-override logging. The
   deterministic-narrative and routing designs were chosen precisely so
   this wrapper bolts on without redesign.

### Why it's still a credit-scoring contribution as-is

The population this targets is **unscorable by conventional means** — no
bureau file, no formal income record, often no collateral history. The
relevant comparison is not "Canopy vs. a bank's scorecard" but "Canopy vs.
nothing": a lender who currently declines all thin-file smallholders, or
approves them blind. Against *that* baseline, a free-data signal that finds
3.2× concentrations of next-season distress, explains itself per-farm, and
abstains on thin evidence is a genuine underwriting input — an instrument
for the unscorable, with a documented path to becoming a fully validated
score.

---

*Cross-references: physics and feature derivations in
`docs/sentinel1-feature-set.md`; label definition and anti-circularity
firewall in `docs/proxy-label-methodology.md`; every threshold's origin in
`docs/execution-plan.md` (directives) and `docs/execution-notes.md`
(results and rulings).*
