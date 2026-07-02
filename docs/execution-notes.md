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
