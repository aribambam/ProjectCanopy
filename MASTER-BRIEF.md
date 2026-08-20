# Project Canopy — Master Brief

**Purpose of this document:** a single, self-contained briefing for anyone (human or AI model)
joining this project cold. Reading this should give full understanding of what exists, what the
evidence actually supports, what remains open, and the current strategy. Written 2026-07-03,
after the build phase completed and the post-build strategy session. Ground truth for details:
`docs/execution-plan.md`, `docs/execution-notes.md` (1,679 lines, full audit trail),
`docs/proxy-label-methodology.md`, `docs/sentinel1-feature-set.md`, `docs/dashboard-glossary.md`.

---

## 1. What this project is

Final-year project (FYP). **Alternative credit scoring for underserved Malaysian smallholder
paddy farmers using free satellite radar archives.** A farmer with no credit file, no payslip,
and often no formal land documents cannot be scored by conventional means. But their field's
entire farming history — every planting, every harvest, every failed season since 2021 — is
sitting in the public Sentinel-1 archive. The project turns that history into a per-plot
probability of next-season agricultural distress, with explainable reports and a lender
dashboard.

Target region: the Kedah rice bowl (MADA irrigation scheme). 300 auto-sampled candidate paddy
plots + 7 hand-verified plots, radar history January 2021 → June 2026 (~5.5 years, ~10 cropping
cycles; MADA double-crops).

**Positioning (settled in the post-build strategy session):** this is a *satellite-based
distress predictor being packaged into credit-scoring form* — not yet a credit score validated
against repayment. The title's original "Mobile Analytics-Based" framing does not match the
evidence (mobile data is simulation-only, see §5) and is slated for adjustment to
satellite-first. Every claim below is stated at the strength the evidence supports.

## 2. Architecture and pipeline (all built, all approved)

Three layers, built through Tasks 1–9 under a plan/execute/review discipline ("Mastermind"
review gates; every task's acceptance criteria, escalations, and rulings are in
`docs/execution-notes.md`).

1. **Layer 1 — Radar pipeline.** Google Earth Engine extraction of dual-orbit Sentinel-1
   VH/VV series per plot (tracks never merged — different viewing angles mimic crop change;
   each track is an independent witness). Season detection: transplant = VH local minimum
   < −21 dB AND ≥ 4 dB below preceding max (flooded paddy is radar-dark); season = dip→dip;
   sanity bounds 70–200 days. Validated against a forest control that must (and does) detect
   zero seasons. Per-plot credit features in 8 families: cycles/year, season length,
   peak amplitude, growth rate, consistency, calendar synchrony, flood anomalies,
   observation quality.
2. **Layer 2 — Labels and models.** Proxy distress labels per (plot, regional season window):
   distress = amplitude shortfall (peak < reference − 3 dB), missed season (historically
   active plot didn't plant), or flood damage (growth-phase flood + failed amplitude).
   10 windows 2021–2026, 2,877 labels, 12.4% baseline prevalence, sensitivity-tested at
   −2/−3/−4 dB. Temporal firewall: training features computed only from observations strictly
   before each window starts, enforced by a programmatic leakage check that fails the build.
   2,067 training rows. Models: LogReg / XGBoost / MLP, hyperparameters by grouped-by-plot CV
   within training windows only.
3. **Layer 3 — Reports and dashboard (deliberately thin).** All 300 plots scored as-of-today;
   confidence routing (worst-decile observation gap OR <3 observed cycles → manual review, no
   score shown: 30 of 300 plots); fully deterministic narrative per plot (every number from
   scores.csv, every direction word from the SHAP sign — an automated faithfulness test parses
   every narrative and fails on any drift; 9/9 passing). FastAPI + one static HTML page.

## 3. Headline empirical results (the real numbers)

- **Temporal holdout, touched exactly once:** train through window 2024-10-17, test on
  2025-04-03 + 2025-10-15 (539 rows, 6.5% prevalence). Headline 11-feature XGBoost:
  **AUC-ROC 0.707, PR-AUC 0.369** (≈3.2× lift over the 6.5% base rate at the top of the
  ranking). Max-F1 operating point: 69% precision, 31% recall. LogReg: AUC 0.603. MLP: 0.524
  (expected on ~1.8k rows; reported plainly).
- **Primary dataset excludes window 2022-10-04** (Mastermind ruling: label mechanism
  contaminated by sparse single-satellite coverage). Kept for ablation; deltas modest.
- **The most important negative finding:** SHAP showed `obs_per_year` (a bookkeeping feature)
  dominating attribution — a leakage channel, since observation density also affects label
  detectability. Ruling: the observation-quality family was **removed from scoring** (14 → 11
  features) and **repurposed to route** low-information plots to manual review. The headline
  model is the 11-feature one. This "honesty features route, they don't score" design is a
  thesis-grade methodological contribution.
- **Spatial leave-block-out CV:** positive but heterogeneous across blocks (small-n blocks
  noisy). Geographic generalization is weaker evidence than temporal.

## 4. Decision-economics layer (added post-build, 2026-07-03)

`notebooks/run_economics.py` converts the holdout predictions into lender language. It refits
the exact Task 7 headline model from the hyperparameters recorded in `metrics.json` and
**asserts bit-identical AUC/PR-AUC before proceeding** (reproduced: diff 0.0), then sweeps
approval cutoffs under documented demo assumptions (RM3,000 seasonal loan, 6% margin if no
distress, 40% loss-given-distress; 3×3 sensitivity grid over margin 4/6/8% × LGD 20/40/60%).

Results (central scenario, on the 539-row holdout):

- Approve-all portfolio profit RM48,720. **Optimal cutoff p<0.78: RM61,020 (+25%)** — achieved
  by declining just the top 3% riskiest applications, which avoids **31% of all distress
  events** (bad rate among approved falls 6.5% → 4.6%). The model's value is concentrated
  exactly where a ranking model's value should be: the extreme tail.
- The +25% lift holds direction across the whole sensitivity grid (range +5% to +68% for
  ordinary cells; the harshest cell, margin 4%/LGD 60%, shifts the optimum to a 51% approval
  rate — i.e., under near-uneconomic lending assumptions the model wants to be conservative).
- **Score-scale drift finding:** the production model (refit on all data) has a different
  score distribution than the holdout model — raw cutoffs don't transfer. Policy is therefore
  applied by approval *rate*: approving 97% of auto-routed production plots declines 8 named
  plots (implied production cutoff p<0.571). This is precisely the problem probability
  calibration solves and motivates it as concrete future work.
- All monetary parameters are demo defaults **pending the loan-officer interview**; the claim
  is the shape of the curve, not any ringgit figure. Test-set reuse disclosure is in the
  script docstring: this is a post-hoc re-expression of already-published predictions, with
  no model decision conditioned on test outcomes.

Outputs: `data/economics/profit_curves.csv`, `data/economics/summary.json`,
`data/figures/economics_profit_curve.png`.

## 5. The mobile-data question (settled)

Real mobile behavioral data is unobtainable for this project. The resolution is **not** to
fake it — it is Task 8's declared-simulation design: synthetic mobile features with a
*controlled* correlation-to-distress ρ, fused with the satellite set and run through the exact
Task 7 harness. At ρ=0 the fused model gains nothing (null check: |ΔAUC| = 0.014 < 0.02 —
the harness doesn't leak, which is the anti-circularity proof). Lift becomes real around
ρ≥0.2 (ΔAUC +0.14) and strong at ρ=0.3 (+0.23); **below ρ≈0.07 fusing mobile data actively
damages AUC.**

Strategy (updated 2026-07-06 — now a designed instrument, not just interview questions): a
**farmer calibration survey** (`mobile-survey-instrument.md`, 16 questions, ~5 min, fully
anonymous) localizes Task 8 to Malaysia with three real-data products: (1) empirical marginal
distributions for the five synthetic mobile features (replacing the literature-guess TODO
slots), (2) an **empirical ρ anchor band** via bootstrap correlation of mobile behaviors with
formal-loan rejection among respondents who applied (target n≥50, ≥25 applicants), shaded
directly onto the Task 8 lift curve, and (3) primary financial-exclusion statistics. Survey
respondents are a population calibration sample — NEVER joined to the 300 plots. Standing
caveat, verbatim in every artifact: rejection ≠ default ≠ distress; the band locates a
plausible region, not a measured signal strength. If the anchored band lands ~0.05–0.1, the
honest headline becomes: *real mobile data would likely add little or negative value here;
satellite is the workhorse.* That is a finding, not a failure. Fieldwork access runs through
MADA HQ → PPK gatherings (LPP Kedah secondary; FAMA is the wrong door — it is a marketing
authority): request letters in `docs/outreach-survey-request.md`, ethics clearance first.

## 6. The load-bearing assumption and the validation strategy

Everything rests on one substitution: **satellite-observed crop distress ⇄ repayment default.**
The model predicts distress (validated, AUC 0.707); the link distress→default is assumed from
literature, not tested on Malaysian data. The claim chain is two independently defensible
links: (1) empirical — features predict future distress (done); (2) literature + fieldwork —
distress drives smallholder default (open). Closing link 2, in priority order:

1. **Agrobank aggregate ask (highest value):** aggregate, anonymised arrears rates by
   district/season. If satellite distress rates co-move with real arrears rates, the proxy is
   validated with zero individual data. Channel: the loan-officer interview (Set A Q12).
2. **Official disaster-compensation records:** MADA/state flood and drought compensation
   payouts by area/season (and the padi crop takaful scheme) are an independent, obtainable
   check that satellite-labeled distress corresponds to officially recognized crop loss.
3. **Farmer survey (30–100 respondents, via FAMA / Pertubuhan Peladang):** each farmer rates
   their recent seasons good/bad and whether bad seasons caused payment difficulty → a per-
   season 2×2 against the labels, validating both links at once. The Set C interview is the
   pilot instrument.
4. **Literature transfer analysis:** propagate published yield-shock→default elasticities
   (index-insurance literature: India, Kenya, Vietnam) through the measured AUC — explicit
   assumptions, honest arithmetic, a legitimate thesis section.

## 7. Current gaps and next steps (single ordered list)

1. Ethics approval covering BOTH the three interviews (question sets in
   `docs/fyp-status-and-interview-guide.docx`) AND the farmer calibration survey
   (`mobile-survey-instrument.md`); then send the MADA/PPK survey-access request
   (`docs/outreach-survey-request.md`) from a university email with the supervisor's
   support letter attached; book the three interviews: a credit/loan officer (workflow, cutoff
   economics, the arrears-data channel), a CTOS/credit-scoring expert (validation norms,
   CRA Act 2010 / BNM constraints, fairness of geographic features, integration path), and a
   MADA farmer (label ground-truthing, distress→repayment link from the borrower side,
   real mobile-money behaviour, acceptability).
2. Send the Agrobank aggregate-arrears request; pursue disaster-compensation records in
   parallel.
3. Retitle satellite-first (e.g. "Satellite-Based Alternative Credit Scoring for Underserved
   Malaysian Smallholders, with a Mobile-Data Sensitivity Analysis"); state Sentinel-2/NDVI
   and weather fusion as future work explicitly (promised in early docs, never implemented).
4. Thesis skeleton mapping chapters to existing docs (methodology docs → methods chapters;
   execution-notes Tasks 7–9 → results; dashboard-glossary → demonstration; interviews +
   economics layer → discussion/validation).
5. Fill the literature TODOs: yield-shock→default studies (proxy chain link 2) and the five
   mobile-feature distribution citation slots in `src/canopy/mobile/generator.py`.
6. Optional if time: probability calibration (isotonic/Platt) + scorecard scaling
   (points-to-double-odds → 300–850) — directly motivated by the score-scale drift finding in
   §4; the deferred `seasons.py` spike-date fix.

## 8. Things NOT to claim (drift guards for anyone writing about this project)

- Do not call `p_distress` a default probability, or the system a validated credit score —
  it predicts satellite-observed distress; the default link is assumed pending §6.
- Do not present Task 8 results as evidence about real mobile data — they are conditional
  simulation statements; the ρ=0 null check is the anti-circularity proof.
- Do not quote the economics layer's ringgit figures as findings — the finding is the curve
  shape and the tail concentration; parameters are demo defaults pending the loan-officer
  interview.
- Do not present interview anecdotes as statistical evidence; they validate framing and
  assumptions, in separate thesis sections from the holdout metrics.
- The temporal test set was touched once by Task 7; Task 8 and the economics layer reuse
  those same predictions under explicit disclosures — no re-tuning has ever been conditioned
  on test outcomes, and nothing new should be.

## 9. Repository map

```
config/plots.csv, plots_mada.csv      # 7 verified + 300 sampled plot registries
src/canopy/data/                      # GEE extraction (dual-orbit S1, server-side bulk)
src/canopy/features/                  # season detection, credit features, canonical events
src/canopy/labels/                    # windows, proxy labels, temporally-firewalled training
src/canopy/models/                    # dataset split, model selection, metrics
src/canopy/mobile/                    # Task 8 synthetic generator (declared simulation)
src/canopy/reports/                   # scoring, routing, deterministic narratives, web UI
notebooks/run_layer1|5|6|7|8|9.py     # one-command reproducible stages
notebooks/run_economics.py            # decision-economics layer (post-build)
notebooks/run_dashboard.py            # serve dashboard at 127.0.0.1:8000
tests/test_narrative_faithfulness.py  # the faithfulness gate (9/9)
data/                                 # gitignored artifacts: timeseries, features, labels,
                                      #   training, models, scores, economics, figures
docs/                                 # methodology + full execution audit trail
docs/fyp-status-and-interview-guide.docx  # status, gaps, 3 interview question sets
```

Environment: Python 3.11 `.venv` (never system python), Earth Engine project
`project-canopy-499215`, run everything from repo root. Exact reproduction of model results
requires the `.venv` versions (xgboost 3.2.0, scikit-learn 1.9.0) — `run_economics.py`
sidesteps CV version-sensitivity by refitting from recorded hyperparameters and verifying
against `data/models/metrics.json`.
