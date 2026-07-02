# Execution Notes — Layer 1

Written per the execution plan's Escalation clause: acceptance criterion 2
still fails after one honest debugging pass. Not tuning thresholds further
by hand — flagging for mastermind review instead.

## Status of acceptance criteria

1. **Forest control detects ZERO seasons** — PASS. `control_forest_04` VH
   stays in [-18.0, -11.8] dB across both tracks over the full 2024-01 →
   2026-07 window, never close to the -21 dB dip threshold.
2. **Paddy plots average 1.5–2.5 seasons/year over 2025–2026** — **FAIL**.
   Measured average: **1.33/yr** (12 canonical seasons across 6 paddy plots
   over a 1.508-year window). See breakdown and hypothesis below.
3. **Expected dB ranges** — PASS. Paddy plots range roughly -34 to -14.4 dB;
   no positive/near-zero values.
4. **Figures visually correct** — PASS. Read every `data/figures/seasons_*.png`
   by hand; transplant/peak/harvest marks land on the actual dips/peaks/drops
   on all 6 paddy plots and the control. No spurious marks.
5. **Runs end-to-end via one script** — PASS. `.venv/bin/python notebooks/run_layer1.py`.

## What was fixed during the debugging pass (real bugs, not threshold tuning)

1. **Plateau tie-breaking bug in local-extrema detection.** The window-3
   rolling median routinely produces runs of *equal* consecutive smoothed
   values around a real dip (e.g. two samples both at -25.66 dB). A naive
   strict `<`/`>` neighbor comparison never flags a tie as a local extremum —
   it defeats itself on both sides — so several genuine transplant dips were
   silently skipped (e.g. `kedah_A`'s 2025-06 dip). Fixed by grouping
   consecutive equal-valued smoothed points into plateaus and comparing
   plateaus as a unit; the reported index is the raw observation within the
   plateau closest to the true extreme.
2. **Off-by-one in the harvest search window.** `range(peak+1, window_end)`
   with `window_end = next_dip_index` excluded the next dip's own point from
   the harvest search. When a field goes from harvest almost straight into
   the next flood (no intermediate sample crosses the dip/peak midpoint),
   the season was wrongly rejected as "no harvest observed" even though the
   drop is right there at the next dip. Fixed by extending the harvest
   search to include the next dip's index when one exists.
3. **Single-point sensor artifact.** `kedah_gurun_03` had one GRD scene
   (2025-04-15, ASCENDING) at VH = -48.2 dB, sandwiched between -18.0 and
   -25.4 dB neighbors — physically implausible even for specular flooded
   water (paddy floor is ~-28 to -30 dB in this dataset). Added a
   `VH_PHYSICAL_FLOOR_DB = -35` floor in `extraction.py` that drops such
   scenes before they reach detection. This is a data-quality guard, not a
   change to the season-detection thresholds themselves.

These three fixes moved the measured average from 1.22/yr to 1.33/yr. Still
short of the 1.5 floor.

## Hypothesis for the remaining shortfall

**Right-censoring at the data window's trailing edge.** The extraction runs
`2024-01-01 → today (2026-07-03)`. A season needs an *observed* harvest
(smoothed VH crossing back below the dip/peak midpoint) to count; a field
transplanted in spring 2026 whose canopy is still rising as of today has no
harvest yet and is correctly excluded — but that means any season still
in-progress at the query date is invisible to the criterion 2 count, biasing
it downward. Evidence: rerunning detection and looking at "no harvest
observed" rejections with `transplant_date >= 2025-01-01`:

| plot | 2025 full-year seasons (raw, pre-dedup) | right-censored candidates since 2025 |
|---|---|---|
| kedah_north_01 | 4 | 2026-04-16, 2026-05-28 |
| kedah_alor_02 | 3 | 2025-11-23, 2026-06-09 |
| kedah_gurun_03 | 3 | 2025-10-30, 2026-05-16 |
| kedah_A | 2 | 2025-11-23 |
| kedah_B | 3 | 2025-11-29 |
| kedah_C | 0 | (none) |

5 of 6 paddy plots have at least one plausible transplant dip near the
window's trailing edge that is being held back purely because no harvest
crossing has been observed yet — not because the detector missed it. If even
half of these resolve into real seasons on the next data pull, the average
would land inside [1.5, 2.5].

**Separately, `kedah_C` looks like a real outlier, not a detector bug.**
Unlike the other 5 paddy plots — which all show clean dip→rise→peak→drop
cycles by eye — `kedah_C`'s VH after 2024-10 oscillates in a narrow band
(roughly -14 to -22 dB) and never cleanly crosses the -21 dB dip threshold
again through mid-2026. It contributes 0 seasons to the 2025-2026 window
(0 even before dedup). Visual inspection of `data/figures/seasons_kedah_C.png`
doesn't show a missed dip sitting just above threshold — the pattern is
genuinely flatter than the other plots. Possible causes: this plot may be
single-cropping rather than double-cropping (the plan already flags this as
expected farmer heterogeneity), or the 125 m buffer boundary may include a
non-flooding edge (road, bund, drainage) that dilutes the per-plot mean
backscatter below the paddy plots' typical amplitude. Not resolved here;
would need a smaller/adjusted plot geometry or ground-truth to disambiguate,
which is a threshold/geometry change, not something to hand-tune to pass
this criterion.

## Recommendation

Both effects are plausible and neither is fixable by adjusting the -21 dB /
4 dB / 70–200 day thresholds without risking overfitting the detector to
this particular snapshot of data (exactly what the plan's escalation clause
warns against). Two honest paths forward, for the mastermind to weigh in on:

1. Let more data accumulate (the right-censored seasons above should
   resolve naturally within 1–2 months) and re-run — cheapest, no code change.
2. Treat `kedah_C` as a genuine single-cropping / non-representative plot
   and either exclude it from the seasons/year average or investigate its
   plot geometry — this is a data/methodology question, not a detector fix.

---

# Mastermind review (Fable, 2026-07-03)

Reviewed the notes, all three bug fixes, and the figures directly
(kedah_B, kedah_C, control_forest_04). Verdict on each open item:

## Accepted

- All three debugging-pass fixes (plateau tie-breaking, harvest-window
  off-by-one, −35 dB physical floor) are legitimate engineering, not
  threshold tuning. Keep them.
- Forest control result verified by eye: flat, never near threshold, and the
  ~4.5 dB ascending/descending level offset on the same land is visible —
  standing confirmation of the never-mix-orbits rule.

## Ruling 1 — criterion 2 was mis-specified (metric bug, mine)

Counting only *completed* seasons (observed harvest required) right-censors
any season in progress at the query date, biasing seasons/year downward.
The right-censoring hypothesis is accepted.

**Directive for next implementing session:** redefine the seasons/year
metric to count **transplant events per year** (season initiations). Keep
seasons whose harvest has not yet been observed, marked
`"status": "in_progress"` in the season JSON (with transplant/peak fields
as available, harvest fields null). Rejection for "no harvest observed"
applies only when the *next* transplant dip arrives without any harvest
crossing — i.e., mid-archive, not at the trailing edge. Re-run and
re-verify criterion 2 (target 1.5–2.5 transplants/plot/year over
2025–2026) on paddy plots **excluding kedah_C** (see Ruling 2). No changes
to the −21 dB / 4 dB / 70–200 day thresholds are authorized.

## Ruling 2 — kedah_C is atypical data, not a detector failure

Figure inspection confirms: after 2024-10 the plot genuinely never
develops deep flood dips; there is no near-threshold missed dip. It was a
hand-placed demo plot (not among the user-verified four). Directive:
change its role in `config/plots.csv` from `paddy` to `paddy_atypical`,
exclude `paddy_atypical` from acceptance-criterion averages, but KEEP it
in extraction and season detection — zero detected cycles on an active
registry plot is exactly the heterogeneity the credit features must be
able to express (feature #2, cycles/year). Adapt any code that filters on
`role == "paddy"` accordingly. Optional follow-up (not required to pass):
re-check kedah_C with a smaller geometry (half_side_m=75) to test the
boundary-dilution hypothesis; report, don't tune.

## After both rulings

If criterion 2 then passes, Layer 1 season detection is APPROVED and
feature computation (docs/sentinel1-feature-set.md #1–8) is unlocked as
the next task. If it still fails, stop and escalate again with the new
numbers — do not proceed to features on an unvalidated detector.

---

# Implementing session response (2026-07-03)

Applied both rulings, no threshold changes.

## Ruling 1 — implemented in `src/canopy/features/seasons.py`

`Season` gained a `status` field (`"complete"` / `"in_progress"`) and
nullable `harvest_date`/`length_days`. In `detect_track_seasons`, a dip with
no next dip (trailing edge) and no harvest crossing is now emitted as
`status="in_progress"` instead of rejected; a dip *with* a next dip and no
harvest crossing is still a real rejection (mid-archive miss, per the
ruling's distinction — the harvest search already covers up to and
including the next dip's own index from the earlier bug fix, so this case
means the cycle genuinely never dropped below the dip/peak midpoint before
the next flood). `run_layer1.py`'s criterion-2 check now counts canonical
transplant-event clusters (any status) with `transplant_date >= 2025-01-01`,
not just completed ones. `plotting.py` skips the harvest marker for
in-progress seasons and outlines their markers in black to distinguish them
on the figures.

## Ruling 2 — implemented in `config/plots.csv`

`kedah_C`'s role changed from `paddy` to `paddy_atypical`. It still runs
through extraction and season detection every pipeline run; only the
criterion-2 average and the acceptance-criterion-3 dB-range check treat its
role specially (criterion 3 was widened to include `paddy_atypical` — the
ruling only asked to exclude it from *seasons/year averages*, and dB
plausibility isn't an average).

**Optional follow-up (smaller geometry) — result: does not support the
boundary-dilution hypothesis.** Re-ran extraction+detection for `kedah_C` at
`half_side_m=75` and `half_side_m=50` (vs. the production 125 m):

| half_side_m | VH range (dB) | seasons detected | notes |
|---|---|---|---|
| 125 (production) | [-28.9, -14.4] | 3 (1 in-progress) | current pipeline output |
| 75 | [-29.8, -14.3] | 2 (both in-progress, 0 complete) | no cleaner cycles |
| 50 | [-29.1, -13.8] | 1 (in-progress) | no cleaner cycles |

Shrinking the plot boundary doesn't recover the clean double-cropping
pattern seen on the other 5 paddy plots — if anything, fewer complete
cycles resolve at smaller sizes (likely just less signal per pass, not more
signal). This is evidence *against* mixed-pixel boundary dilution and
*for* Ruling 2's framing: `kedah_C` is most likely genuine field-level
heterogeneity (single-cropping, fallow periods, or an atypical
practice) rather than a geometry or detector artifact. No production code
changed as a result — reported per the ruling's "report, don't tune"
instruction.

## Re-verification result

Ran `.venv/bin/python notebooks/run_layer1.py` end-to-end (no cached state
reused — full re-extraction and re-detection for all 7 plots):

1. Forest control zero seasons — **PASS** (0 detected).
2. Paddy avg transplants/year (2025–2026, excl. `paddy_atypical`) —
   **PASS**, avg = **2.13/yr** (target 1.5–2.5):
   `kedah_north_01` 3.33, `kedah_alor_02` 2.00, `kedah_gurun_03` 2.67,
   `kedah_A` 1.33, `kedah_B` 1.33. Of the 16 canonical transplant events
   counted since 2025-01-01, 8 are `in_progress` (awaiting harvest as of
   today) — these are exactly the events Ruling 1 stopped right-censoring.
3. dB ranges sane — **PASS** (paddy + paddy_atypical all within
   [-33.8, -14.3], no positive/near-zero values).
4. Figures visually correct — **PASS**. Read every updated
   `data/figures/seasons_*.png` by hand, including the new in-progress
   markers (black-outlined) at the trailing edge of `kedah_north_01`,
   `kedah_A`, `kedah_alor_02`, `kedah_B`, `kedah_gurun_03` — they sit on
   real dips, not noise, and none of the added complete seasons (8 total
   now vs. 4 before on `kedah_north_01`, for example) look spurious.
5. Runs end-to-end via one script — **PASS**.

**All five acceptance criteria pass. Layer 1 season detection is APPROVED**
per the Mastermind's "after both rulings" directive. Feature computation
(`docs/sentinel1-feature-set.md` #1–8) is unlocked as the next task, but not
started in this session — out of the original execution plan's scope and
not requested.

---

# Task 4 — Credit feature computation (2026-07-03)

## Pre-task: dedup-window sensitivity (required first)

Re-ran canonical-event clustering (`src/canopy/features/canonical.py`,
extracted from the duplicate ±20-day logic previously inlined in
`run_layer1.py`) at ±20/±30/±40 days against the already-extracted
timeseries. Full table (`transplants since 2025-01-01` / `rate per year`):

| plot | role | ±20 | ±20/yr | ±30 | ±30/yr | ±40 | ±40/yr |
|---|---|---|---|---|---|---|---|
| kedah_north_01 | paddy | 5 | 3.33 | 4 | 2.67 | 4 | 2.67 |
| kedah_alor_02 | paddy | 3 | 2.00 | 3 | 2.00 | 3 | 2.00 |
| kedah_gurun_03 | paddy | 4 | 2.67 | 3 | 2.00 | 3 | 2.00 |
| control_forest_04 | control | 0 | 0.00 | 0 | 0.00 | 0 | 0.00 |
| kedah_A | paddy | 2 | 1.33 | 2 | 1.33 | 2 | 1.33 |
| kedah_B | paddy | 2 | 1.33 | 2 | 1.33 | 2 | 1.33 |
| kedah_C | paddy_atypical | 0 | 0.00 | 0 | 0.00 | 0 | 0.00 |

Paddy-only average: 2.13/yr at ±20, **1.87/yr at ±30, 1.87/yr at ±40**
(identical — the window has plateaued, no further merging happens between
±30 and ±40). Inspected every merge by hand: both changes (`kedah_north_01`
and `kedah_gurun_03`) are cross-track pairs (one ASCENDING + one
DESCENDING date, 27–34 days apart), never two dates from the *same* track
— exactly the same-event-seen-twice pattern the Mastermind's figure review
flagged, not two genuinely distinct plantings getting merged. Nothing
surprising. **Adopted ±30 days** (`canonical.DEFAULT_TOLERANCE_DAYS`), per
the default instruction. `run_layer1.py`'s Layer 1 criterion-2 check now
also uses this shared constant instead of its own ±20 duplicate, so the
Layer 1 acceptance average is now 1.87/yr (still comfortably inside
[1.5, 2.5] — re-verified below).

One related item *not* changed: `seasons.py`'s `assign_confidence` still
uses its own hardcoded ±20-day window for the "high confidence" cross-track
corroboration check inside season detection (that value was fixed by the
original Task 3 spec text, not by this ruling). The same tightness issue
plausibly applies there too — a real single season could show `confidence:
"medium"` instead of `"high"` purely because its cross-track partner is
24–30 days out — but the pre-task directive was scoped to "canonical-event
clustering," and I didn't take that as authorization to touch season
detection's own thresholds. Flagging for a future ruling if it matters.

## Implementation

- `src/canopy/features/canonical.py` — shared, tolerance-parameterized
  cross-track clustering (used by both the Layer 1 acceptance metric and
  Task 4 features, so they can't silently disagree on what counts as "one
  season").
- `src/canopy/features/credit_features.py` — features #1–5, #7, #8 per
  plot (`compute_plot_features`) plus #6 across the paddy pool
  (`compute_calendar_synchrony`).
- `notebooks/run_layer1.py --features` — runs the pre-task report, then
  feature computation, then the Task 4 acceptance checks, after the normal
  Layer 1 run. Documented in `README.md`.

Modeling choices not fully pinned down by the plan, made explicitly here:

- **Feature #1 (cycles_per_year)** is annualized over each plot's own data
  span (`observed_years` = raw archive span in years), not a fixed
  2025–2026 window — this is a full-archive feature per the plan's "per
  plot, over full archive" framing. `per_year_counts` in the per-plot JSON
  gives the calendar-year breakdown for anyone who wants the narrower view.
- **Feature #3 (peak_amplitude)** includes in-progress seasons (peak is
  always known once a season clears the "no rise after dip" check, harvest
  or not) — matches the spec's explicit "complete + in-progress-with-peak."
- **Feature #4 (growth_rate)** is computed per track, averaged within a
  canonical event (per spec), then averaged again across a plot's events
  for the single CSV column.
- **Feature #5 (consistency_score)** = `1 / (1 + mean_CV)` where `mean_CV`
  averages the coefficient of variation (`std/mean`) of season length,
  peak amplitude, and growth rate across a plot's canonical events —
  documented in the function docstring. CV=0 (perfectly regular) → score 1;
  more variable → decays toward 0. A metric needs ≥2 events to contribute a
  CV; a plot with too few events for any metric gets 0.0, not NaN.
- **Feature #6 (calendar_synchrony_days)** builds regional planting windows
  from the `role == "paddy"` pool only (a forest or the atypical plot
  shouldn't get to define what "on calendar" means), then scores *every*
  plot — including `control_forest_04` and `kedah_C` — against the nearest
  window median. `kedah_C` scores 70.0 days, far outside the healthy
  paddies' 4.5–30.75-day range — one more independent signal (on top of
  cycles/year and peak amplitude) that it's off the regional rhythm, not
  just a low-cycle-count outlier.
- **Feature #7 (flood_anomaly_count)**: while testing, found and fixed a
  real bug — the deep-dip gate was checking the *smoothed* VH value, and on
  a very sparse track (`kedah_alor_02` DESCENDING, 4 points in 2024) a
  centered rolling-median edge window dragged one point's smoothed value to
  -25.5 dB even though its raw reading was -17.2 dB, nowhere near flood
  territory — a false anomaly. Same smoothing-edge-artifact class as the
  two bugs fixed in the original debugging pass. Fixed by gating on the raw
  value at the (already raw-selected) extremum index instead; the "rise
  after the dip" check still uses smoothed values, which is fine since a
  false negative there is lower-stakes than a false positive anomaly count.
- **No-signal fallback = 0.0, not NaN**, for every feature when a plot has
  too few canonical events to support it (`control_forest_04` always; a
  metric needing ≥2 events on a single-season plot). `n_canonical_events`
  is always emitted alongside so 0.0 is distinguishable from "actually
  measured as zero." Documented in `credit_features.py`'s module docstring.

## Re-verification (`.venv/bin/python notebooks/run_layer1.py --features`)

Task 4 acceptance criteria, all four pass:

1. **Features computed for all 7 plots** — PASS (7/7, including
   `control_forest_04` and `kedah_C`).
2. **Separation check** — PASS both halves:
   - Forest: `cycles_per_year=0.0`, `peak_amplitude_mean_db=0.0` exactly.
   - `kedah_C` (`paddy_atypical`): `cycles_per_year=1.21`, below every
     healthy paddy's 1.61–2.42 range; `peak_amplitude_mean_db=5.42` dB,
     also below the healthy range (7.7–11.7 dB); `calendar_synchrony_days`
     the highest of any plot (70.0 vs. 4.5–30.75). Three independent
     features agree kedah_C is atypical, not just one threshold artifact.
3. **No NaN/inf** — PASS, checked programmatically over every numeric
   column in `agricultural_features.csv`.
4. **One command end-to-end** — PASS, `--features` flag on the existing
   script; documented in `README.md`.

Outputs: `data/features/agricultural_features.csv` (7 rows) and
`data/features/<plot_name>.json` per plot (per-year breakdown + full
canonical-event list).

**Task 4 is APPROVED.** Next out-of-scope items remain proxy labels, any
modeling, Sentinel-2/NDVI, weather data, dashboards — none started.

---

# Mastermind review of Task 4 (Fable, 2026-07-03)

Approval confirmed after independent verification of the sensitivity table,
the CSV, and the separation results. Notes for the record:

- The ±30 adoption is validated by the *pattern* of merges (only cross-track
  pairs 27–34 days apart; plateau at ±30/±40), not just the averages.
- kedah_C separates on three independent axes (cycles, amplitude, growth
  rate) plus calendar synchrony — strongest possible outcome for the
  separation criterion.
- The flood-anomaly smoothed-vs-raw fix is accepted (raw for gates, smoothed
  for shape checks is the right general rule).
- Thesis note (write down before it's forgotten): season_length of 165–168
  days spans flood onset → post-harvest backscatter recovery, NOT agronomic
  transplant → harvest (~100–120 d). Both endpoints lag the agronomic event.
  State this explicitly in the methodology chapter.
- **Ruling on the flagged item:** aligning `seasons.assign_confidence`'s
  hardcoded ±20-day cross-track window to `canonical.DEFAULT_TOLERANCE_DAYS`
  is AUTHORIZED (consistency with an adopted decision, not tuning). Do it in
  Task 5; report frac_low_confidence_seasons before/after.

---

# Task 5 — Scale-up to ~300 plots (2026-07-03)

## Pre-task (authorized ruling): align confidence window

Changed `seasons.CROSS_TRACK_TRANSPLANT_TOLERANCE_DAYS` from a hardcoded
`20` to `canonical.DEFAULT_TOLERANCE_DAYS` (30) — one line, `seasons.py`
now imports the constant from `canonical.py` instead of duplicating it.

`frac_low_confidence_seasons` on the existing 7 plots, before vs. after:

| plot | before (±20) | after (±30) |
|---|---|---|
| kedah_north_01 | 0.333 | 0.333 |
| kedah_alor_02 | 0.250 | 0.250 |
| kedah_gurun_03 | 0.000 | 0.000 |
| control_forest_04 | 0.000 | 0.000 |
| kedah_A | 0.000 | 0.000 |
| kedah_B | 0.000 | 0.000 |
| kedah_C | 0.000 | 0.000 |

**No observed change** — identical per-season confidence labels before and
after on all 7 plots (checked at the raw per-season level too, not just the
aggregated fraction). The fix is architecturally correct and required for
consistency with `canonical.py`, but inert at n=7. Expected to matter more
once sparser DESCENDING tracks are common at n=300 — confirmed below
(mean `frac_low_confidence_seasons` across the 300-plot pool is 0.131,
noticeably above the 7-plot pool's ~0.083 average, consistent with sparser
tracks being more common at scale, though this wasn't an apples-to-apples
before/after on the same plots so it's supporting evidence, not proof).

## 5a — Automated plot sampling

`src/canopy/data/sampling.py`: ~1km grid over the Kedah bbox
(lat 5.95–6.45, lon 100.18–100.52) → 2128 candidates. WorldCover cropland
fraction checked **server-side, batched** (`reduceRegions` with
`frequencyHistogram`, 200 candidates/call, 11 calls, ~15s total — not 2128
individual `getInfo` calls). 584 candidates qualified (cropland ≥ 95%).
Fixed-seed (`random.Random(42)`) subsample down to 300, written to
`config/plots_mada.csv` with a `#`-commented methodology header (grid
spacing, qualifying count, seed, regeneration command). Role
`paddy_candidate` throughout — kept in a separate file/loader
(`plots.load_mada_candidates`) from the 7 verified plots, per the plan's
"never mix the files" instruction. Final sample spans nearly the full bbox
(lat 5.950–6.444, lon 100.180–100.512) — no corner-clustering.

## 5b — Server-side bulk extraction

`src/canopy/data/bulk_extraction.py`. Restructured from "one `getInfo` per
(plot, image)" to "one `reduceRegions` per (plot-batch, date-chunk)": for
each 90-day date window, one server-side call reduces a whole batch of up
to 50 plot geometries against every Sentinel-1 image in that window at
once (`ImageCollection.map(reduceRegions).flatten()`), both orbit passes
together (differentiated after the fact via the `orbitProperties_pass`
image property, rather than querying each pass separately — halves the
number of calls). 6 plot-batches × 11 date-chunks = 66 `getInfo` calls
total for the whole 2024-01-01→today archive, all 300 plots.

**Correctness check:** re-extracted plot `mada_0001` via the old
single-plot path (`extraction.extract_plot_timeseries`) and diffed against
the bulk result — 104/104 rows matched, max VH/VV difference ~1e-15
(floating-point noise only).

**Resumability check:** ran extraction on 10 plots, then re-ran on the
same 10 + 5 new — log confirmed "10 plots total, 10 already cached, 0 to
extract" / "5 to extract" respectively, only the 5 new plots hit Earth
Engine. Full 300-plot re-run after completion: "300 already cached, 0 to
extract", 0.0s.

**Timing:** full 300-plot extraction, cold cache: **101.5s (1.7 min)**,
against a 60-min budget. Output: 300 files in `data/timeseries/mada_*.parquet`,
same schema as the 7-plot registry (date, VV, VH, orbit_pass,
relative_orbit), 104–133 rows/plot (a few plots near track-overlap zones
see extra `relative_orbit` coverage — expected, not a bug), 0 empty files,
VH range [-34.9, -12.9] dB (sane, matches the 7-plot pool's range).

## 5c — Detection + features at scale

Ran season detection (unchanged) and `credit_features.build_feature_table`
(shared with Task 4, see below) over all 300 plots via
`notebooks/run_layer5.py`. Calendar synchrony (feature #6) uses the
300-plot pool itself as the regional-window reference — no `role=="paddy"`
plots exist in this file, and self-referencing at n=300 is arguably a
*better* regional-calendar estimate than the original 7-plot pool anyway.
Output: `data/features/agricultural_features_mada.csv` (300 rows) +
`data/features/mada/<plot_name>.json` per plot.

**Refactor note:** extracted the CSV-row/per-plot-JSON assembly out of
`run_layer1.py`'s `run_features` into `credit_features.build_feature_table`,
shared by both the 7-plot and 300-plot pipelines, so the two output
schemas can't silently drift apart. Re-ran `run_layer1.py --features`
after the refactor — identical output to before (same 7-row CSV, same
separation-check numbers).

**Distribution report** (300 plots):

| feature | p5 | p25 | p50 | p75 | p95 |
|---|---|---|---|---|---|
| cycles_per_year | 1.21 | 1.61 | 2.01 | 2.01 | 2.42 |
| peak_amplitude_mean_db | 5.71 | 7.17 | 8.21 | 9.31 | 11.26 |
| season_length_mean_days | 135.95 | 150.00 | 157.75 | 164.00 | 172.03 |

Zero-canonical-event plots: 3/300 (1.0%). Mean
`frac_low_confidence_seasons` across the pool: 0.131.

**Figures** (21 total: 12 random, seed=42, + the 5 lowest + 5 highest
`cycles_per_year`, with overlap deduped): read every one by hand.

- The 3 zero-event plots (`mada_0027`, `mada_0028`, `mada_0111`) show flat,
  noisy VH oscillating mostly between -14 and -22 dB with only brief,
  isolated touches near -21 to -24 — no sustained flood-rise-peak-drop
  cycle anywhere in 2.5 years, on either track. Not a near-threshold miss
  (nothing sits just above -21 waiting to be caught by a slightly looser
  threshold) — genuinely flat. Read as non-rice cropland (the plan's own
  expectation: "some non-rice crops and orchards will score low or zero").
- The two highest-`cycles_per_year` plots (`mada_0181`, 8 seasons;
  `mada_0271`, 7 seasons) show clean, dense double-cropping with marks
  landing correctly on every dip/peak/harvest — no over-detection.
- One random plot (`mada_0086`) has an isolated single-point spike to
  -33 dB (neighbors around -19 to -20 dB) that does NOT get flagged as a
  transplant — confirmed why: the window-3 median of a 3-point neighborhood
  where one point is a deep outlier returns one of the two *normal*
  neighboring values, not the outlier, so the smoothing correctly
  suppresses exactly this kind of single-sample artifact before it reaches
  the dip-detection threshold. No bug; this is the smoothing step working
  as designed, worth noting as positive evidence for the algorithm's
  robustness at scale.

## Task 5 acceptance criteria — all five PASS

1. **≥250 plots extracted, detected, featured end-to-end** — PASS (300/300).
2. **Median cycles_per_year in [1.0, 3.0]** — PASS (2.01).
3. **Zero-event plots ≤ 30%** — PASS (1.0%, 3/300); hand-inspected anyway
   (see above) even though the threshold wasn't breached, since the figures
   were already being pulled for the required random/extreme sample.
4. **No NaN/inf in the scaled features CSV** — PASS (checked
   programmatically, same method as Task 4).
5. **Runtime and resumability per 5b** — PASS (1.7 min, both correctness
   and resumability independently verified above).

**Task 5 is APPROVED** by this session's own re-verification (no separate
Mastermind pass has reviewed this section yet). Outputs:
`config/plots_mada.csv`, `data/timeseries/mada_*.parquet` (300),
`data/features/agricultural_features_mada.csv`,
`data/features/mada/<plot>.json` (300), `data/figures/mada/seasons_*.png`
(21). Next out-of-scope items unchanged: proxy-label generation (Task 6,
needs this pool), any modeling, Sentinel-2/NDVI, weather, dashboards —
none started.

---

# Mastermind review of Task 5 (Fable, 2026-07-03)

Approval confirmed after independent verification: re-computed the
distribution table, NaN check, zero-event count, and percentiles directly
from `agricultural_features_mada.csv` (all match the report exactly), and
read the extreme figures by eye — `mada_0181` (highest cycles) shows dense
clean double-cropping with no over-detection; `mada_0027` (zero events)
never even crosses −21 dB in 2.5 years, correctly non-rice.

For the record:

- The bulk-extraction verification pattern (bit-identical diff against the
  single-plot path + resumability test) is exactly the right way to prove a
  performance refactor didn't change semantics. 1.7 min vs 60-min budget.
- The `mada_0086` observation — window-3 median suppressing single-sample
  artifacts before they reach the dip threshold — is good positive evidence
  and belongs in the thesis's robustness discussion.
- Only 1% zero-event plots in generic WorldCover cropland tells us the
  Kedah bbox cropland is overwhelmingly paddy — useful context for the
  thesis, and it means the 300-plot pool is usable for labels essentially
  in full.
- Confidence-window alignment: inert at n=7 as measured, adopted for
  consistency; the 0.131 pool-level low-confidence fraction is the honest
  scale-level number to quote.
