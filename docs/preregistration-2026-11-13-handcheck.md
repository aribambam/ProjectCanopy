# Pre-registration: stage V, which answer key does a human eye agree with? (written 2026-11-13, before any V answer)

This file fixes the sample, the way answers are recorded, the scoring and how results are read **before** any square is
looked at. It is committed alone, so git dates the rules ahead of the answers. Any later change is a new dated section below,
with its reason, never an edit to the rules above. Earlier stages: `docs/preregistration-2026-10-30.md` to `-2026-11-03-dip.md`.

## Why this stage

The radar key (bad season = no planting flood, or a weak climb after it) and the optical key (season peak greenness well below the
block's usual) mostly disagree: only 9–17% of radar-bad plot-seasons were also optical-bad (stage G), and the scores sit near
0.5 on the optical key (stage P). Neither key can be checked against the other. On 2026-11-13 the student got an ArcGIS Online
account (APU, full access), which shows Esri's dated sharp imagery (World Imagery Wayback, 0.3–0.5 m). A person looking at a
dated picture is a third key, independent of both.

## What was already known when these rules were written

- **Coverage, from Esri's capture dates and footprints only (no pixels seen):** sharp pictures over the 584 blocks come from
  about 30 dates in 2020–2025, mostly December to March.
- **The sample step was run on 2026-11-13, before any square was looked at** (`data/handcheck/sample_summary.json`): 475 eligible
  block-seasons, of which 27 radar-bad (11 missed, 16 weak; 3 of them also optical-bad), 49 radar-normal and optical-bad, 399
  both normal. The 63 squares (57 + 6 repeats) use three Wayback releases: 2021-10-13, 2024-08-15 and 2025-05-29. Pictures
  are 25 to 113 days into their season (median 74); 22 of the 57 are under 45 days in.
- **Esri's current basemap holds 2026 pictures over 71 blocks** (January, April and May 2026). It is not used (below).
- The student has seen radar charts and labels for a few blocks in the dashboard and in chat (e.g. mada_0118). The sample
  IDs are neutral, so a square cannot be matched to a block by its ID.
- No square has been looked at for this stage.

## Ground rules

- **2026 stays sealed.** Only Wayback releases dated 2025-12-18 or earlier are used, so no picture from 2026 can appear. The
  default World Imagery basemap, the Wayback app and the Canopy dashboard's imagery are not opened for any sample square while
  answering. E4, stage G, stage H and the served model are unchanged by this stage.
- **Blind.** The person answering sees only the square, the picture's date, how many days into the season it was taken, and the
  season's dates. The key (`data/handcheck/key.csv`, block IDs and labels) is not opened, and no sample square is looked up in the
  dashboard, until every answer is exported. The scoring script joins the two.
- **One pass.** Answers are final once exported. No square is re-looked at after any result is seen. A typing slip found by the
  script (an unreadable code) is fixed against the person's own notes, and logged.
- **Reporting.** Every result goes into `docs/execution-notes.md` and the thesis, whichever way it comes out.
- **Licence.** Tracing and viewing are done inside ArcGIS Online under APU's licence, for non-commercial academic work.
  Pictures in the thesis carry Esri's attribution. **Assumption, not yet confirmed in writing:** that APU's licence covers
  tracing from World Imagery.

## The sample (`python -m canopy.evaluation.handcheck sample`, seed 13)

**Pictures.** Esri metadata footprints are read for every Wayback release from 2021-01 to 2023-01 (the 1.2 m metadata layer,
which describes what is shown at zoom 17) and about one release a quarter from 2022-10 to 2025-12-18 (the 60 cm layer, zoom 18).
A picture counts if its source resolution is 0.6 m or finer, it was captured by 2025-12-31, and its footprint covers at least
90% of the block's 250 m square.

**Eligible block-season:** a 2021–2025 season in `data/labels/season_labels.csv` with a counting picture captured from 25 days
after the window start to the window end. If there are several, the one closest to 70 days in is used.

**Strata** (radar key = `label` in `season_labels.csv`; optical key = block greenness from `data/evaluation/label_audit_ndvi.csv`,
season peak minus the median of the block's other 2021–2025 seasons, each with at least 2 clear views, bad if ≤ −0.15):

| Stratum | Rows | Taken |
|---|---|---|
| A | radar-bad | all |
| B | radar-normal, optical-bad | 15 at random (all if fewer) |
| C | radar-normal, optical-normal | 15 at random |

Radar-normal rows with no optical value are not sampled. **Repeats:** 6 sampled squares are shown a second time under new
IDs, to measure how consistent the answers are. Squares are numbered HC-001 onward, grouped by Wayback release (one imagery
layer per sitting) and in random order within a release.

## How a square is answered

In ArcGIS Online Map Viewer, with the sample layer on a non-imagery basemap and only the named Wayback layer added, zoomed
in no further than the square's `max_zoom`:

| Code | Meaning |
|---|---|
| **P** planted | Most of the paddy in the square shows a crop: green and even, or, late in the season, harvested stubble or straw lines. |
| **M** mixed | Roughly a quarter to three quarters of the paddy shows a crop. |
| **F** flooded | Most of the paddy is under water or freshly levelled, with no crop visible yet. |
| **N** not planted | Most of the paddy shows no crop and no sign of planting: dry and bare, weedy, fallow or overgrown. |
| **X** can't tell | Cloud, haze, a seam between pictures, or anything else that stops a call. |

`sure` is **Y** or **N**. `notes` is free text. Non-paddy land in the square (roads, houses, trees) is ignored.

## Scoring (`python -m canopy.evaluation.handcheck score <answers.csv>`)

**F is turned into P or N by the picture's date, fixed now:** under 60 days into the season it is a planting under way (P);
60 days or more, it is a crop that should be up and is not (N). Both are reported before the conversion.

**Eye-bad.** Primary: N. Secondary: N or M. X rows are left out and counted per stratum. Repeats are left out of everything
but the consistency count.

- **Per stratum:** share eye-bad, Wilson 95% interval.
- **Radar key:** A − C, Newcombe 95% interval. **Optical key:** B − C, the same.
- **Inside A:** eye-bad by radar flag (missed, weak) and by optical key (bad, normal, no value). Reported, no rule.
- **Consistency:** repeats given the same code both times, out of 6.

**How it is read** (primary eye-bad):

- Interval of A − C above 0: "the eye sees more failure where the radar says bad than in normal seasons".
- Interval containing 0 or below it: "no sign the radar key finds what the eye sees".
- The same two readings for B − C and the optical key.
- Fewer than 10 decided rows in a stratum or in C: "too few to read" for that comparison.
- Both above 0, one above 0, or neither: each is reported as it comes; neither key is declared "right".

**Wording fixed now:** results describe agreement with one person's eye on sharp single-date pictures, for the seasons that had
such a picture. They are not a failure rate, not a true AUC, and not a statement about repayment.

## Stage T (optional, after every V answer is exported): outlines traced by hand

On the Wayback picture of the first 10 C squares answered P, trace every field that lies wholly inside the square, as a polygon
in a separate layer. For each traced field, the best intersection-over-union with the Fields of The World outlines
(`data/boundaries/ftw_mada.parquet`) and with the served Sentinel-2 outlines (`data/fieldlevel_s2/fields.json`). Reported: the
median, the share at 0.5 or more, and the number of traced fields with no outline over 0.1. Descriptive only, no rule. The
outlines are used for this comparison only, not for training or scoring.

## Caveats written in advance

- **Not a random sample of seasons.** Pictures cluster in December to March, so most checkable seasons are early in the
  off-season or late in the main season. The blocks and seasons with pictures may differ from the rest.
- **One picture, one date.** A crop sown late, or lost after the picture, is called by what was there on that date.
  `days_in` is given so the answer can allow for it.
- **An early picture cannot show a weak harvest.** Most radar-bad squares here are weak harvests (16 of 27), and a weak climb
  shows late in the season, if at all. A planted call on an early picture does not contradict a weak harvest; the split by
  radar flag is reported for that reason.
- **The square is not the farm.** About nine fields share a 250 m square; M exists for that.
- **One person, no second reader.** The repeats measure consistency, not accuracy. A second reader is future work.
- **Small numbers.** About 30 radar-bad squares give wide intervals. The stage can show a large disagreement, not a small one.
- **The optical key used here is the block-level label audit,** not stage P's plot key, because stage P has no values before 2024.
