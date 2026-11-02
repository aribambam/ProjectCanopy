# Pre-registration: stage K, how far can the two answer keys be trusted? (written 2026-11-03, before any K result)

This file fixes the questions, the method and how results are read **before** anything is run. It is committed alone, so git dates
the rules ahead of the results. Any later change is a new dated section below, with its reason, never an edit to the rules above.
Earlier stages: `docs/preregistration-2026-10-30.md`, `-2026-11-01.md`, `-2026-11-02.md`, `-2026-11-02-greenness.md`.

## Why this stage

A literature search (`reports/Independent answer keys for paddy failure.md`, 2026-11-03) found no better independent key for 2024–2026.
On 2026-11-03 the student chose its first two steps: arithmetic on how noise limits the scores (K1), and attempts to break the keys
and the scores with dated events, control land, placebos and cloud checks (K3–K6). The student also asked whether late planting,
known for 2026 from press reports, may have affected past seasons too. K2 measures that from the radar.

## What was already known when these rules were written

- **Stage P:** radar key plot 0.732 / 0.723, block 0.647 / 0.616. Optical key plot 0.521 / 0.516, block 0.535 / 0.497, dip rule per
  block 0.554 / 0.555. Optical failures the radar called normal: plot 0.509 / 0.462.
- **Pooled overlap on 61,620 rows:** 2,407 optical-bad, 4,394 radar-bad, 599 both, 3.5 times chance. That gives about 0.185 for
  P(radar-bad | optical-bad) − P(radar-bad | optical-normal), a cap of about 0.61 at 0.52, and an expected optical AUC of about 0.54. The
  report computed these pooled, with spatial clustering not removed.
- **Exploratory:** optical-bad clusters strongly in tiles and blocks.
- **Press, not checked against data:** the floods and the 2026 water shortage in the report's event list.
- **One season's planting dates seen for one plot,** while checking the file format. No planting date has been compared with any key.

## Ground rules

- **2026 stays sealed.** Radar is cut at 2026-03-06. Sentinel-2 is read only for dates before 2025-12-20 and from 2025-12-26 to before
  2026-03-06. `data/e4`, `g_ndvi_2026.csv` and any 2026 window are not read. E4 and stage G are not changed by this stage.
- **Rows.** Stage P's rows and scores unchanged (`p_predictions.csv`, sigma 0, training 0). Results must first reproduce stage P's AUCs
  to 0.001, or the run stops.
- **One run.** A code error may be fixed and logged. No method changes because of a result.
- **Reporting.** Everything goes in `docs/execution-notes.md`, whichever way it comes out.
- **Changes nothing automatically.** The served model, its decisions, E4's rule and G's rule stay as they are.

Common method: within-season AUC as stage P, per test year (2024, 2025). 95% tile bootstrap, 1,000 resamples of whole tiles, rng seed 0.
Optical-bad is stage P's: anomaly ≤ −0.15. Radar-bad is stage P's `y`.

## K1. Attenuation arithmetic

On the rows with both keys. Write O for optical-bad and R for radar-bad.

- **Overlap:** rates, both, ratio to chance, odds ratio, per season and year.
- **d′ = P(R | O) − P(R | not O),** two ways: within season, and within tile-season (weights n₊n₋/(n₊+n₋)). The tile-season version
  removes shared local causes and is the primary one.
- **Cap on the true AUC:** 0.5 + (AUC on O − 0.5) / d′, limited to 1. Holds only if the keys' errors are independent given true failure, and
  errors in O are independent of the score given true failure (Menon et al. 2015; Sun et al. 2024; derived for this project).
- **Radar-only expectation:** 0.5 + d′ × (AUC on R − 0.5). This is the optical AUC expected if the score reaches O only through R.
  Observed minus expected, with interval. An interval containing 0 reads "no sign of skill on the optical key beyond the radar key".
- **Inside each radar group:** AUC on O within radar-bad and within radar-normal rows, for plot, block and dip per block.
- **Baselines on O and on R:** plot, block, dip per plot, dip per block, persistence (`persistence` in the A2 file), rain (minus CHIRPS mm in the 90 days
  before the decision date, at the box's pixel). Paired intervals of plot − each, and block − each. An interval that excludes 0
  supports a sign claim under the same independence condition.

**Wording fixed now:** no true AUC is claimed. 0.73 is not called skill. Any cap is written with its condition.

## K2. Late planting, in past seasons

Planting date per plot-season: the production season detector on the plot's radar, cut as above. The earliest transplant from the
window's start to before the next window's start (2026-03-06 for the last). Lateness: days after the window's start.

1. Distribution per season, and the share planted after the window's end.
2. Per lateness quartile within season: rate of O, of radar weak harvest, of unlabelled rows, and of no optical value.
3. AUC of lateness on O and on radar weak harvest, on planted rows.
4. Missed-season rows with a transplant within 60 days after the window's end: the share of "missed" that may just be late.
5. How steady lateness is: Spearman of a plot's lateness between the two seasons of the same type. If it is high, the model's
   history inputs can already carry it.

**Two re-read versions of the optical key,** same anomaly rule and cut, with all seasons' peaks re-read the same way:
- **Aligned:** peak from 35 to before 105 days after the plot's own planting, or the fixed period if none was found. It borrows a date from
  radar, so it is less independent of the radar key.
- **Wide:** week 8 to before week 30 after the window's start. It uses no radar.

Both stop at the read limits above; rows cut short are counted.

**On each version, and with the latest quartile removed from the fixed key:** AUC of plot, block and dip per block; plot − dip per block; d′.
Radar key with the latest quartile removed. **Read as:** late planting matters to past results if the AUC moves by more than 0.02 or a
paired interval changes side of 0. Otherwise past results are recorded as not sensitive to it.

## K3. Dated event test

Regions: a plot belongs to the nearest of four towns, by great-circle distance, with coordinates from OpenStreetMap read on 2026-11-03: Arau
(6.4307, 100.2719) for Wilayah I, Jitra (6.2668, 100.4197) for II, Pendang (5.9721, 100.5502) for III, Kota Sarang Semut (5.9752, 100.3990) for IV. **This is an
in-house stand-in; no public boundary was found.** North = I + II, south = III + IV. Sensitivity: drop plots within 3 km of the north-south
line (difference between nearest-north and nearest-south distance under 3 km).

**Main test, flood from 23 Nov 2025:** reported 11,369 ha in I + II against 288 ha in III + IV, crops 7–45 days old (press, quoting MADA officials;
provenance disclosed). Season 2025-10-15, baseline 2024-10-17. Per tile: rate in the season minus rate in the baseline. DiD = mean over north tiles minus mean over
south tiles, weighted by rows, with bootstrap by tile within each side.

- **Outcomes:** O; R; radar weak harvest; radar missed season; unlabelled share; no-optical-value share; median planting date.
- **A key responds** if its DiD interval lies above 0.
- **Positive control:** share of radar passes with VH ≤ −22 dB from 23 Nov to 11 Dec 2025, minus the same dates in 2023 (2024 had its own flood),
  north minus south. CHIRPS mm 20 Nov to 5 Dec 2025, reported. If the radar control's interval does not lie above 0, the test reads "the event could not be located
  this way", not "the keys failed".
- **Scores:** AUC of plot, block and dip per block on each key, north and south separately, reported. A pre-season score failing to foresee a sudden flood is not decisive.

**Limits written in advance:** 2024-10-17 had its own flood with no spatial split, which works against a positive DiD. "Affected" is not "failed": crops this young may have been re-sown.
One event, one season.

**Other events:**
- **Sept 2024 flood, near harvest, Pendang worst.** Season 2024-03-27, baseline 2025-04-03, Pendang-nearest against the rest. It falls after the green period, so the optical key should **not**
  respond. A response would point to something else. Reported.
- **Nov–Dec 2024 flood:** no split, so season rates are reported only.
- **Oct 2025 flood:** 624 ha, near harvest. Too small and after the green period; not tested, reason recorded.
- **2026 water shortage:** sealed.

## K4. Negative control land

Pixels that are not paddy: in each tile, outside all dense-plot outlines, at least 15 clear dates before 2025-12-20, and 5th percentile of NDVI ≥ 0.55 on those
dates (a harvested paddy pixel falls well below this). A tile needs at least 50 such pixels. Per tile and date, the median over them, on dates at least half are clear. Peak in the green
period, at least 2 views, anomaly against the median of the tile's other seasons, at least 2.

- **False-alarm rate:** share of tile-seasons with control anomaly ≤ −0.15.
- **Shared-image check:** within season, Spearman across tiles of control anomaly with mean paddy anomaly and with the optical-bad rate. Tile bootstrap.

**Read as:** if control anomaly moves with paddy anomaly (interval above 0 for the mean), part of the key's spatial clustering is shared image or weather effects, not paddy failure. A regional drought
that also affects trees would look the same, so this is written as a warning, not proof.

## K5. Placebos

Each per year, on each key, for plot and block:
- **Shuffled:** scores shuffled within season, 200 times. Must be about 0.5; checks the code.
- **Other tile:** each row takes the score of a random plot in another tile, same season. Should be near 0.5 after the season is held fixed.
- **Neighbour in the block:** each row takes the score of a random other plot in its block, same season. Near the real AUC means the signal is block-level.
- **Time-reversed:** the same plot's score for the later same-type season (2025-04-03 for 2024-03-27, 2025-10-15 for 2024-10-17) on the earlier key. A later score cannot foresee an earlier outcome, so a high value means the score
  reads a steady trait of the plot, or history of that outcome. On the radar key the later score has the earlier label as an input, so that value is expected to be high.

## K6. Cloud

Clouded plot-seasons are like declined applicants: their outcome was never seen.

- Share of rows with an optical value, per season.
- AUC of each score on "has no optical value", on radar-labelled rows.
- Radar AUC on rows with and without an optical value.
- Inverse-probability weights: readable rate by tile-season and plot-score quintile; weighted AUC on O.
- Tipping point: unreadable rows are filled in at random, with the season's optical-bad rate, and with the odds δ times higher in the top half of the plot score. δ = 1, 2, 3, 5; 50 fills each. The AUC on O for each δ. No bias is claimed as corrected.

## Caveats written in advance

- These are seen seasons. K cannot be a fresh test, except that the event list has never been compared with the keys.
- Independence conditions cannot be checked from the keys alone. Late planting, fallow land and clouds may fool both.
- The cap is conditional, derived for this project, and not published in this form.
- Press figures come from officials and were not checked against records.
- Plots are not farmers, and nothing here connects to repayment.
