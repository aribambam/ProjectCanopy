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
agricultural distress**, produced since 2026-10-12 by a 1D convolutional
neural network (CNN) that reads the field's last two years of radar
directly, plus its 9 summary measurements and its count of past missed
seasons (`prior_missed`). It is trained on every labelled season of the 584
production boxes and 4,756 training-only boxes (30,511 seasons, 1,535 bad).
Before 2026-10-12 the score came from bagged XGBoost on the 9 measurements.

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
- **Headline metric: within-season AUC, weighted by bad seasons, on the
  fields the dashboard actually scores.** A lender ranks one season's
  applicants against each other, never across seasons, so AUC is computed
  inside each test season; each season counts in proportion to its bad
  seasons.
- **The model's tested accuracy** (fresh hold-out, 2026-10-11/12): 4,756
  boxes the model never trained on, grouped into 69 tiles of ~5 km and scored
  by cross-fitting. Served model (curves ending 90 days before each window):
  **0.72 (2024) / 0.75 (2025)** un-jittered; jittered runs 0.715–0.723 /
  0.729–0.762. Logistic regression with the history flag scores about
  0.67–0.70 on the same fields. The CNN is better in both years; the gap is
  beyond sampling doubt in 2025 but not in 2024 against logistic regression
  trained on the larger data (95% interval −0.002 to +0.050).
- **What it predicts well**: seasons the field does not plant (missed-season
  AUC about 0.79 / 0.89). Weak harvests are much harder (about 0.54 / 0.61).
- **Superseded numbers**: 0.707, 0.654/0.723, 0.656/0.744 and the audit's
  0.59/0.63 (bagged XGBoost) describe earlier models or protocols. Do not
  quote them as the current model.

## 3. `risk_level` — Low / Moderate / Elevated

A display bucketing by **rank among today's scored fields**, nothing more:

| Level | Share of scored fields | Recommendation shown |
|---|---|---|
| **Elevated** | riskiest 10% | enhanced due diligence before extending terms |
| **Moderate** | next 20% | standard terms with enhanced monitoring |
| **Low** | remaining 70% | eligible for standard terms |

Why rank, not probability (since 2026-10-09): bad seasons are up-weighted in
training, so `p_distress` is a ranking score, not a calibrated probability.
Absolute cut-offs (the old 15% / 35%) put 65% of fields in "Elevated". Read
`p_distress` as "higher = riskier", not as a literal chance.

These cut-points are **demo defaults, not tuned constants** (declared as such
in `src/canopy/reports/narrative.py`). In a real deployment they would be set
from the lender's risk appetite and cost of error, not picked by a student or
a model. Be upfront about this in the viva — it is the correct answer.

## 4. `route` — auto vs. manual_review

The dashboard's most important design idea: **the system knows when not to
answer.**

- **`auto`** — the evidence is good enough to score; `p_distress` is shown.
- **`manual_review`** — the score is **withheld entirely** (not shown
  greyed-out; not stored in `scores.csv`; structurally absent) and the plot
  is routed to a human. Today 10 of 584 fields take this path; 574 are scored.

Routing v2 (since 2026-10-09) holds a field back only for a reason about the
evidence, shown verbatim as `route_reasons`:

1. **No planting flood in either of the last two seasons** (8 fields today) —
   the field may no longer be farmed as paddy, so a person should look first.
2. **Fewer than 2 completed seasons on record** (2 fields) — the same minimum
   a training row needs.
3. **Fewer than 20 ascending satellite passes in the last 12 months** (0
   fields; every field has 31).

The original rule ("worst 10% by longest observation gap") was dropped: every
field has the same coverage, so in practice it held back the fields that plant
least, which are the riskiest ones, not the thinly observed ones.

**Why routing exists** (the Task 7 story, worth telling): during modeling, a
model given observation-quality features let one of them (`obs_per_year`)
dominate its explanations — it was learning "how well the satellite saw the
plot," not "how the farm performs." The ruling: observation-quality features
**route, they do not score**. A farmer must never get a worse credit score
because a satellite happened to look at their field less often; instead, thin
evidence sends the case to a human.

## 5. What the model reads

Three inputs:

1. **The radar curve itself**: the last two years of Sentinel-1 VH readings,
   both orbits, on a 12-day grid (61 steps). This is new with the CNN: it
   reads the shape of every season directly, rather than only the summaries
   below. Credit analogy: reading the full monthly statement history instead
   of a few ratios computed from it.
2. **9 summary measurements** of the field's past seasons (listed below).
3. **`prior_missed`** — how many past seasons the field failed to plant
   (only seasons finished before the cutoff). Credit analogy: number of
   previous delinquencies on file.

The 9 measurements, each computed from the plot's own radar time series
(physics in `docs/sentinel1-feature-set.md`), grouped by what they mean to a
lender:

**Productivity / activity**
- **`cycles_per_year`** — how many cropping cycles per year (MADA target: 2).
  Credit meaning: land utilisation and
  income frequency; a plot cropping once a year in a double-cropping scheme
  earns half the income and signals water, capital, or tenure problems.
- *Removed as "clocks"* (they encoded the season, not the farm):
  `observed_years` (2026-10-04) and `n_canonical_events` (2026-10-09; still
  used by routing).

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

## 6. "Key drivers" and the "what if typical" chart

Each scored plot shows its **top drivers** — the inputs that moved *this
particular plot's* score most, with direction:

- "…**is a contributing risk factor**" — pushed the score **up**;
- "…**supports a lower risk assessment**" — pushed it **down**.

**How they are computed (since 2026-10-12): occlusion against a typical
field.** The model is re-run with one part of the input swapped for a typical
value, and the change in score is that part's contribution:

- the two-year radar curve is cut into **8 stretches of about 3 months**; each
  stretch in turn is replaced by the per-date median curve of today's fields.
  A driver such as "the radar record for Oct 2024 to Dec 2024" means that
  stretch of this field's curve moved its score;
- each of the 10 measurements in turn is set to its training average.

The case file shows the top 10 as bars in percentage points ("what if only
this part were typical?").

**These contributions do not add up to the score.** The earlier XGBoost
explanations (SHAP) were additive; occlusion is not, because the network
combines inputs. Compare sizes within one plot; don't sum them. Credit
analogy: "if this applicant's 2024 statements looked like an average
customer's, their score would drop by 6 points", asked one item at a time.

Stored in `data/scores/contributions.csv`; the `driver_k_shap` columns in
`scores.csv` keep their old names but hold these values.

## 7. The narrative report

The paragraph of prose per plot is generated by a **deterministic template**
(`src/canopy/reports/narrative.py`) — every number is copied from the scored
row, every directional phrase derived from the sign of that input's
contribution. **There is no LLM in this path.** An LLM inventing a credit-decision
justification is a regulatory nightmare, so the design makes hallucination
*structurally impossible* rather than policy-forbidden. (An optional
LLM "polish" pass exists behind an API-key check and may only reword tone —
never alter a number, direction, or route. It is off by default and was
never exercised.)

**Faithfulness test** (`tests/test_narrative_faithfulness.py`, 9 tests, runs
inside the batch pipeline and *blocks* completion on failure): machine-checks
that every number in every narrative matches the underlying data, that
directional phrases match contribution signs, and that manual-review narratives
contain no score. This is the thesis line: *the system's explanations are
tested, not trusted.*

**`TODO(user): Bahasa Malaysia translation`** — a deliberate placeholder
marking where the BM farmer/officer-facing text goes; documented future work.

## 8. The worked examples

The "How it works" tab walks through a few fields. Their labels are computed
live from today's scores (since 2026-10-12), because fixed labels went stale:

- **`mada_0072`, `mada_0086`** — both **held back** under routing v2 (no
  planting flood seen in either of the last two seasons). They demonstrate
  "the model knows when not to answer": no score anywhere, just the reason
  and a human hand-off.
- **`mada_0117`** — scored; its rank among the 574 scored fields is shown live
  (127th riskiest under the CNN on 2026-10-12).
- **Today's riskiest and lowest-risk fields** — picked live, so the tab always
  shows the two ends of the current book.

## 8b. "Check a plot" (added 2026-10-11)

The other views score **250 m blocks**: each box holds several farm
fields, so a block score describes a neighbourhood, not one farmer. This tab
is how an officer gets to the farmer's own plot.

- **Outline**: the officer draws the plot (click each corner) or zooms in and
  clicks one of the project's **Sentinel-2 field outlines** (the outlines the
  field model was tested on; not surveyed parcels), and can adjust its corners.
  Until 2026-11-22 this offered Fields of The World outlines instead. Since
  2026-11-22 the officer can save fields to the case or to a new applicant
  (each scored by the field model, which was tested on Sentinel-2 outlines,
  not hand-drawn ones; the block's score still decides).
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
| Application data / bureau file | 2-year radar curve + 9 measurements + past missed seasons | Complete |
| Out-of-time validation | Two test years under a robustness harness, plus a fresh cross-fitted hold-out on 4,756 unseen boxes (AUC 0.72 / 0.75) | Complete |
| Adverse-action reasons | Occlusion drivers ("what if typical") + deterministic narrative | Complete, machine-tested |
| Refer-to-underwriter rules | Confidence routing (manual_review) | Complete (demo thresholds) |
| Scorecard scaling (300–850) | Not built | Trivial rescaling; add if a partner wants it |
| Probability calibration | Not tuned | Standard post-processing (Platt/isotonic) |
| Cutoff policy | Rank bands (top 10% / next 20%) and a decline-5% demo policy | Needs a lender's economics |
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
about a quarter of next-season distress in its riskiest 5% (22% / 28% on the
hold-out), explains itself per-farm, and
abstains on thin evidence is a genuine underwriting input — an instrument
for the unscorable, with a documented path to becoming a fully validated
score.

---

*Cross-references: physics and feature derivations in
`docs/sentinel1-feature-set.md`; label definition and anti-circularity
firewall in `docs/proxy-label-methodology.md`; every threshold's origin in
`docs/execution-plan.md` (directives) and `docs/execution-notes.md`
(results and rulings).*
