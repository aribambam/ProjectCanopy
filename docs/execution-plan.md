# Execution Plan — Layer 1: Extraction & Season Detection

Briefing for the implementing session. Read fully before writing any code.
Architecture context: `README.md`; science context: `docs/sentinel1-feature-set.md`
and `docs/proxy-label-methodology.md`. Follow this plan; where it conflicts with
your instincts, the plan wins unless evidence says otherwise (see Escalation).

## Environment (already working — do not re-setup)

- Python: `.venv/bin/python` (3.11). NEVER system python3 (3.9, broken deps).
- Earth Engine: authenticated. Always `ee.Initialize(project="project-canopy-499215")`
  — `canopy.data.sentinel1.init()` does this.
- Run from repo root with `sys.path.insert(0, "src")` (see `notebooks/demo_plot_extraction.py`).
- `/data/` is gitignored (anchored — do not change to `data/`, that pattern
  previously swallowed `src/canopy/data/`). Artifacts go in `data/`, code in `src/`.

## Ground rules

- Small steps, run after each, look at outputs. For figures: actually Read the PNG.
- Keep GEE queries per-plot `reduceRegion` at `scale=10` with `.getInfo()` —
  fine at this scale. NEVER use Export tasks or fetch raw imagery.
- Don't refactor `sentinel1.py` beyond what tasks require.
- Commit only when the user asks.

## Task 1 — Plot registry

Create `config/plots.csv` (tracked in git) + a loader in `src/canopy/data/plots.py`
returning a DataFrame. Columns: `name,lat,lon,role,note`.

```
kedah_north_01,6.328474,100.289434,paddy,user-picked; WorldCover 99.7% cropland
kedah_alor_02,6.214722,100.297760,paddy,user-picked; 100% cropland
kedah_gurun_03,5.947846,100.384723,paddy,user-picked; 97.6% cropland
control_forest_04,6.345113,100.611815,control,user-picked; 100% trees — negative control
kedah_A,6.205000,100.385000,paddy,demo plot; 100% cropland
kedah_B,6.300000,100.330000,paddy,demo plot; 100% cropland
kedah_C,5.985000,100.420000,paddy,demo plot; 100% cropland
```

## Task 2 — Dual-orbit extraction

`sentinel1.s1_timeseries()` already takes `orbit_pass`. Extract BOTH
`"ASCENDING"` and `"DESCENDING"` per plot, 2024-01-01 → today.

Critical physics constraint: **never merge ascending and descending into one
series** — different viewing angles produce level shifts that mimic crop change.
Same applies within a pass direction if multiple `relativeOrbitNumber_start`
values cover a plot: the series key is `(plot, orbit_pass, relative_orbit)`.
Group accordingly; treat each track as an independent witness of the same field.

Save per plot to `data/timeseries/<plot_name>.parquet` (one file, columns:
date, VV, VH, orbit_pass, relative_orbit).

## Task 3 — Season detection (the heart; take the most care here)

Input: one (plot, track) VH series in dB, spacing ~12–24 days.
Output: list of season objects.

Algorithm:
1. Light smoothing: rolling median, window 3, centered. Detect on smoothed,
   report dates from nearest raw observation.
2. **Transplant dip** = local minimum satisfying BOTH: VH < −21 dB, AND ≥ 4 dB
   below the preceding local maximum. (Flooded paddy is radar-dark; forest
   never gets near −21.)
3. A **season** spans dip→next dip. Within it: peak = max VH; peak amplitude =
   peak − dip (dB); harvest ≈ first sustained drop below the dip/peak midpoint
   after the peak; season length = transplant→harvest days.
4. Sanity bounds: reject "seasons" shorter than 70 or longer than 200 days
   (rice is ~100–120); log rejects, don't silently drop.
5. Confidence: `low` if a season is supported by < 5 observations (2024 is
   sparse — the Sentinel-1B gap; expect low confidence there, that's honest).
   `high` if the same season (transplant within ±20 days) appears independently
   in ≥ 2 orbit tracks.
6. Emit `data/seasons/<plot_name>.json`: per season — track, transplant_date,
   peak_date, harvest_date, peak_amplitude_db, length_days, n_obs, confidence.

Then one figure per plot (`data/figures/seasons_<plot>.png`): VH series per
track with detected transplant/peak/harvest marked. Read each PNG and check
the marks sit where a human would put them.

## Acceptance criteria (all must pass before claiming done)

1. **Forest control detects ZERO seasons.** If it detects any, the thresholds
   are wrong — this is the point of the control. Fix thresholds, not the control.
2. Paddy plots average **1.5–2.5 seasons/year over 2025–2026** (MADA
   double-crops; some farmers single-crop). 2024 may undercount — acceptable
   if flagged low-confidence, not acceptable to tune thresholds against 2024.
3. Expected dB ranges: paddy VH roughly −28 (flooded) to −14 (peak). Values
   near 0 or positive mean wrong band/units — stop and check.
4. Figures visually correct (marks on actual dips/peaks, not noise).
5. Everything runs end-to-end via one script: `.venv/bin/python notebooks/run_layer1.py`.

## Escalation — when to stop

If an acceptance criterion still fails after ONE honest debugging pass, do not
iterate thresholds until it passes — that's overfitting the detector by hand.
Write what you found to `docs/execution-notes.md` (what fails, your hypothesis,
evidence) and tell the user it needs mastermind review.

## Out of scope (do not start)

~~Feature computation beyond seasons~~ (unlocked 2026-07-03 as Task 4, below),
proxy labels, any modeling, Sentinel-2/NDVI, weather data, dashboards.

---

# Task 4 — Credit feature computation (unlocked 2026-07-03)

Season detection is APPROVED (see execution-notes.md). Compute per-plot
credit features from the season objects + raw series. Reference:
`docs/sentinel1-feature-set.md` #1–8. Same ground rules and escalation
clause as above.

## Pre-task: dedup-window sensitivity (REQUIRED first)

Mastermind figure review found transplant pairs ~4–5 weeks apart on
`kedah_north_01` (e.g. 2025-04 + 2025-05) that are likely ONE transplanting
seen by different orbit tracks, split by the ±20-day cross-track clustering
window — too tight when track spacing stretches to ~24 days. Before
computing features: re-run canonical-event clustering at ±20/±30/±40 days,
report the transplants/plot/year table for each, and adopt ±30 unless the
table shows something surprising (then escalate). Feature #1 must not
double-count a single field flooding.

## Features (per plot, over full archive; emit per-year values too)

1. `cycles_per_year` — canonical transplant events / observed years.
2. `season_length_mean_days`, `_std` — complete seasons only.
3. `peak_amplitude_mean_db`, `_std` — complete + in-progress-with-peak.
4. `growth_rate_mean_db_per_day` — (peak − dip) / (peak_date − transplant_date),
   per track, then averaged within a canonical event.
5. `consistency_score` — coefficient of variation of #2–4 across seasons,
   inverted/scaled to [0,1] where 1 = perfectly regular. Document the formula.
6. `calendar_synchrony_days` — abs deviation of each transplant date from the
   regional median transplant date of that season window, computed across our
   paddy plots (stand-in for the MADA official calendar, which we don't have;
   note this in a docstring).
7. `flood_anomaly_count` — deep dips (VH < −25) outside any detected season's
   transplant phase that are NOT followed by a canopy rise (≥ 4 dB within
   40 days). Distinguishes damage-floods from farming-floods.
8. `observation_quality` — n_obs/year, fraction of low-confidence seasons,
   longest gap in days. Honesty features for downstream confidence.

Output: `data/features/agricultural_features.csv` (one row per plot) and a
per-plot JSON with per-year breakdowns. This is the artifact Layer 2 consumes.

## Acceptance criteria

1. Features computed for ALL 7 plots including forest control and kedah_C.
2. **Separation check:** forest control must score ~0 on cycles_per_year and
   peak_amplitude; kedah_C must land visibly below the 5 healthy paddies on
   cycles_per_year. Print a small table (plots × features) and eyeball it —
   if a feature fails to separate roles that we KNOW differ, it's broken.
3. No NaN/inf in outputs; in-progress seasons contribute only to features
   that don't need a harvest date.
4. One command end-to-end: `.venv/bin/python notebooks/run_layer1.py --features`
   (or a new script; document it in README).
