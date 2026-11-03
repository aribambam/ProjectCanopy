# Independent satellite signals as an answer key for paddy failure in Muda, 2024 to 2026

Notes compiled 3 Nov 2026. How much to trust each claim:

- **[V]** I queried the primary catalogue myself on 3 Nov 2026 (NASA CMR, ASF search API, Earth Engine STAC). Counts use an approximate Muda box I chose, 100.10 to 100.60 E, 5.90 to 6.70 N, not the true scheme boundary. They count acquisitions, not cloud-free views.
- **[R]** I read the linked page itself (through a page-reading tool, so quotes are close but check them before citing).
- **[S]** I saw only a search-engine summary of the source. The paper was not opened. Check it before citing in the report.
- **[I]** My inference.

## Objective: what each signal measures and what it can resolve

### Takeaway
No satellite signal measures rice yield directly at plot scale, and I found no head-to-head result where any of them beats optical indices for rice yield at field scale. L-band radar is the only signal that is physically different, sees through cloud and resolves 0.2 ha plots, but its evidence for yield is weak, so treat it as a key for severe failure, not for yield loss.

### Cited Findings
Reference points for the table below:
- Plot size on the ground: 0.2 ha is 2,000 m². Muda's first-season 2026 crop covered 100,641 ha, about 1,006 km² — [NST, 18 Sep 2026](https://www.nst.com.my/amp/news/nation/2026/09/1535124/mada-sounds-warning-kedah-dam-levels-fall-35pc) [R]
- Sensor scales and product status are cited under each question below.

### Inferences
Summary table [I, built from the findings below; pixels per plot is simple arithmetic on 2,000 m²]:

| Signal | Physically different from C-band? | Different from NDVI? | Pixels in a 0.2 ha plot | Finest honest scale | Covers all of 2024 to 2026? | Role |
|---|---|---|---|---|---|---|
| NISAR L-band GCOV | Yes in penetration depth, same radar family | Yes | 20 (10 m) or 5 (20 m) | Plot | No, 16 Jun 2026 onward so far | Primary test, 2026 |
| ALOS-2 ScanSAR L-band | Same as above | Yes | about 3 (25 m) | Large plot or block | Yes on GEE (catalogue dates) | Primary test, 2024 to 2026 |
| PlanetScope | Yes | No (same physics), but 3 m visual reading is a new kind of evidence | about 200 (3 m, background figure) | Plot, on a sample only | Yes | Hand-checked sample key |
| Landsat 8/9 (HLSL30) | Yes | No | about 2 | Large plot or block | Yes | Cloud fill only |
| Landsat surface temperature | Yes | Yes | about 2 (coarser native thermal) | Block | Yes | Supporting |
| ECOSTRESS LST, ET | Yes | Yes | 0.4 (70 m) | Block, few dates | Yes, sparse | Supporting |
| TROPOMI SIF (TROPOSIF) | Yes | Yes, partly | Far below 1 (about 1,925 ha pixel) | Block at best, more safely scheme | Unconfirmed past Apr 2021 | Season-level check |
| GOSIF, RTSIF, eSIF | Not cleanly | No, contains MODIS | Far below 1 | Scheme | GOSIF to Dec 2025 | Do not use as independent key |
| OCO-2, OCO-3 SIF | Yes | Yes | Far below 1 | Scheme, sparse | Files exist to mid-2026 | Weak |
| MODIS, VIIRS, OLCI | Yes | No | Far below 1 (6 to 25 ha) | Block | Yes | Block-level cloud fill |
| MOD16, SSEBop, WaPOR L1 | Yes | Yes in principle | Far below 1 (9 ha to 1 km) | Block or scheme | Mostly | Weak in flooded rice |
| CHIRPS, IMERG, ERA5-Land, SMAP | Yes | Yes | Far below 1 | Scheme | Yes | Explains events, not a label |
| GEDI, ICESat-2 | Yes | Yes | Not applicable, sparse tracks | None useful | GEDI ends mid-2025 in archive | Drop |
| Night lights, machinery | Not established | Not established | n/a | n/a | n/a | Drop, no literature found |

### Gaps
- No source tests any of these against a plot-level yield record in Malaysia. Every plot-scale claim here is extrapolated from elsewhere.

## Solar-induced fluorescence

### Takeaway
SIF is the only signal tied directly to photosynthesis, and its effect sizes for rice are decent (R² about 0.7 to 0.8), but only at county or district scale. Muda is small enough that it works as a season-level check on whole-scheme or block means, and it cannot label plots. The gap-free products most people would reach for are not independent of optical greenness.

### Cited Findings
**Products, resolution and years**
- TROPOMI pixel is 3.5 x 7.5 km at nadir, changed to 3.5 x 5.5 km from August 2019, daily revisit. The published TROPOSIF paper covers May 2018 to April 2021 — [Guanter et al. 2021, ESSD](https://essd.copernicus.org/articles/13/5423/2021/essd-13-5423-2021.html) [R]
- TROPOSIF is labelled "pre-operational" in S5P-PAL, v01.00.01 (14 Jul 2023) was backprocessed "for full mission timeline", some orbits are missing and the portal gives no date range — [S5P-PAL](https://data-portal.s5p-pal.com/products/troposif.html) [R]
- Sentinel-5P itself is still producing: Earth Engine's TROPOMI NO2 collection runs to 23 Oct 2026 — [GEE STAC](https://storage.googleapis.com/earthengine-stac/catalog/COPERNICUS/COPERNICUS_S5P_OFFL_L3_NO2.json) [V]
- OCO-2 pixel is about 1.3 x 2.25 km with sparse sampling and 16-day revisit — [OCO-2 paper](https://ocov2.jpl.nasa.gov/media/publications/1-s2.0-S0034425714000522-main1.pdf) [S]. GOSAT soundings are circular, about 10 km across; OCO-2 and OCO-3 swaths are about 10 and 13 km — [Doughty et al. 2022, ESSD](https://essd.copernicus.org/articles/14/1513/2022/essd-14-1513-2022.html) [S]
- OCO-2 SIF Lite files exist to 27 Jul 2026 (version 11.2r) and OCO-3 to 30 Aug 2026 (version 11r) — [NASA CMR](https://cmr.earthdata.nasa.gov/search/granules.json?short_name=OCO2_L2_Lite_SIF&version=11.2r&bounding_box=100.10,5.90,100.60,6.70) [V]. These appear to be daily global files, so the hit counts do not show soundings over Muda [I].
- OCO-2 and OCO-3 were proposed for close-out in the FY2026 request and the Senate committee rejected this — [Eos](https://eos.org/research-and-developments/nasa-planning-for-unauthorized-shutdown-of-carbon-monitoring-satellites) [S]. The files above show data continued into mid-2026 [V].
- GOSIF: 0.05 degree, 8-day, 2000 to December 2025, extended 16 Aug 2026 and corrected 7 Oct 2026, built from OCO-2 soundings with MODIS and reanalysis data — [UNH Global Ecology Group](https://globalecology.unh.edu/data/GOSIF.html) [R]. It uses MODIS EVI and MERRA-2 — [UCAR Climate Data Guide](https://climatedataguide.ucar.edu/climate-data/global-dataset-solar-induced-chlorophyll-fluorescence-gosif) [S]
- CSIF was updated to 2020 only — [figshare](https://figshare.com/articles/dataset/CSIF/6387494) [S]. RTSIF is a machine-learning reconstruction for 2001 to 2020 at 0.05 degree, described by its users as "still difficult to match the fragmented rice fields" — [Cai et al. 2025, ERL](https://iopscience.iop.org/article/10.1088/1748-9326/adc942) [R]. eSIF combines TROPOSIF with MODIS reflectance and ERA5 radiation at 0.05 degree, 8-day — [Zenodo](https://zenodo.org/record/6115416) [S]

**Cloud effect**
- Clouds shield SIF photons. TROPOSIF's all-sky product uses cloud fraction below 0.8, its clear-sky product below 0.2, and stricter filters give higher SIF but fewer samples and larger errors — [Guanter et al. 2021](https://essd.copernicus.org/articles/13/5423/2021/essd-13-5423-2021.html) [R]

**Rice evidence**
- Yangtze, 2001 to 2019: SIF plus a light-response model against yearbook yields at county, city and province level, mean R² 0.71 — [Cai et al. 2025](https://iopscience.iop.org/article/10.1088/1748-9326/adc942) [R]
- Punjab, India, district level: elastic net with SIF and climate, R² 0.792, RMSE 300.5 kg/ha — [NITK repository](https://idr.nitk.ac.in/items/28e51cde-61a0-4b53-939f-a63ac265e126/full) [S]
- Nepal: adding SIF to indices and environmental variables cut rice yield prediction error by 21% — [ScienceDirect](https://www.sciencedirect.com/science/article/abs/pii/S2352938524002350) [S; the page refused my fetch, so the scale and product are unverified]
- India cropping systems: TROPOMI SIF r = 0.80 to 0.95 with GPP, except in Southern and Northeastern India, attributed to heterogeneous cropland and low crop fraction — [JGR Biogeosciences 2024 via NOAA repository](https://repository.library.noaa.gov/view/noaa/68429) [S]
- US maize and soybean, a caution: NIRv matched or beat OCO-2 and TROPOMI SIF for yield prediction — [Peng et al. 2020, JAG](https://www.sciencedirect.com/science/article/pii/S0303243419313029) [S]

### Inferences
- GOSIF, RTSIF and eSIF contain MODIS reflectance, so an anomaly in them may simply be a greenness anomaly. They should not count as physically independent of NDVI. Only the raw retrievals (TROPOSIF L2B, OCO-2, OCO-3) qualify.
- Scale check: a TROPOMI pixel is about 1,925 ha, so a 10 km block (10,000 ha) holds about 5 pixels and the scheme about 50. Muda's unusually high paddy fraction should reduce the mixed-pixel problem reported in Southern India, but this has not been tested.
- Clouds are less disqualifying for SIF than for NDVI, because all-sky retrievals are kept, but the signal is damped and that damping varies with cloud amount. The monsoon-season comparisons would need a cloud-fraction control.
- Best use: does the mean SIF for a season or block fall in the bad seasons (2026 drought, late-2024 and late-2025 floods) against a multi-year baseline, and do blocks that the radar score ranks low also have low SIF? With so few seasons the sample is small, so this is a plausibility check, not a validation.

### Gaps
- I found no SIF study on rice in Malaysia or in humid-tropical smallholder rice, and none at plot scale.
- I found no 2024 to 2026 TROPOSIF date range. Check the S5P-PAL STAC before relying on it.
- GOSAT-2 SIF and current GOSAT status were not verified. I found no downscaled SIF product continuing into 2024 to 2026 for this region. One 2024 downscaled TROPOMI study on winter wheat exists — [IISc](https://eprints.iisc.ac.in/85187) [S], but I did not confirm its product is available here.
- Cai et al. report no RMSE in the text, and their per-scale R² values are only in a figure.

## Thermal and evapotranspiration

### Takeaway
ECOSTRESS covers Muda and was still acquiring on 30 Oct 2026, but it gives few daytime looks (6 dates in July to September 2026) and its 70 m pixel is larger than a small plot. Standing water also decouples temperature and ET from crop health for much of the season, so thermal is a supporting signal at best, most useful in the 2026 water shortage and in late grain-fill.

### Cited Findings
**Mission status and coverage**
- ECOSTRESS granules over the Muda box [V, [NASA CMR](https://cmr.earthdata.nasa.gov/search/granules.json?short_name=ECO_L2T_LSTE&version=002&bounding_box=100.10,5.90,100.60,6.70)]. Day and night split is my calculation from UTC start time at 100.3 E:

| Period | LST distinct dates | Daytime | Night | ET (L3 JET) distinct dates |
|---|---|---|---|---|
| 2024 | 46 | 14 | 32 | 5 |
| 2025 | 71 | 24 | 47 | 17 |
| 1 Jan to 3 Nov 2026 | 61 | 21 | 40 | 15 |
| Jul to Sep 2026 | 13 | 6 | 7 | 3 |

- ECOSTRESS products are 70 m — [data.gov](https://catalog.data.gov/dataset/ecostress-swath-land-surface-temperature-and-emissivity-instantaneous-l2-global-70-m-v002) [S]
- The latest LST granule is 30 Oct 2026, which answers both coverage questions: the orbit covers 5 to 7 N and data are still arriving [V]. It is on Earth Engine as NASA/ECOSTRESS/L2T_LSTE/V2 to 1 Nov 2026 — [GEE STAC](https://storage.googleapis.com/earthengine-stac/catalog/NASA/NASA_ECOSTRESS_L2T_LSTE_V2.json) [V]
- Funding: NASA's mission page lists "Extended Mission" — [EOSPSO](https://eospso.nasa.gov/missions/ecosystem-spaceborne-thermal-radiometer-experiment-space-station-evi-2) [S]. JPL states approval through FY2026 with potential operations to FY2029 subject to the 2026 Senior Review — [JPL](https://ecostress.jpl.nasa.gov/front-page/) [S]. The team presented in April 2026 — [JPL digest](https://ecostress.jpl.nasa.gov/news/ecostress-april-may-community-updates-digest) [S]. ECOSTRESS, GEDI and OCO-3 are all in the 2026 review — [NASA call](https://assets.science.nasa.gov/content/dam/science/esd/earth-science-division/senior-reviews/2026/2026_ESD%20Senior_Review_Call_for_Proposals_FINAL.pdf) [S]
- MOD16A2 runs to 16 Oct 2026 over the box [V, [CMR](https://cmr.earthdata.nasa.gov/search/granules.json?short_name=MOD16A2&version=061&bounding_box=100.10,5.90,100.60,6.70)]. The gap-filled MOD16A2GF on Earth Engine runs to 27 Dec 2025 — [GEE STAC](https://storage.googleapis.com/earthengine-stac/catalog/MODIS/MODIS_061_MOD16A2GF.json) [V]
- Landsat 9 Collection 2 Level 2, which includes surface temperature, runs to 31 Oct 2026 and Landsat 8 to 26 Oct 2026 — [GEE STAC L9](https://storage.googleapis.com/earthengine-stac/catalog/LANDSAT/LANDSAT_LC09_C02_T1_L2.json), [L8](https://storage.googleapis.com/earthengine-stac/catalog/LANDSAT/LANDSAT_LC08_C02_T1_L2.json) [V]
- SSEBop global ET: 1 km, dekadal, monthly and annual from FEWS NET, free GeoTIFF. Version 6 uses VIIRS from 2012 to present — [USGS](https://www.usgs.gov/index.php/data/ssebop-evapotranspiration-data-2012-present-dekadal-10-day-monthly-seasonal-and-annual-time) [S]
- OpenET does not apply: its Earth Engine extent is the continental US (-126 to -66, 25 to 50), and the listed monthly collection is deprecated — [GEE STAC](https://storage.googleapis.com/earthengine-stac/catalog/OpenET/OpenET_ENSEMBLE_CONUS_GRIDMET_MONTHLY_v2_0.json) [V]
- WaPOR: the Earth Engine v2 collection stops at longitude 65 E and at March 2023, so it excludes Malaysia — [GEE STAC](https://storage.googleapis.com/earthengine-stac/catalog/FAO/FAO_WAPOR_2_L1_AETI_D.json) [V]. WaPOR v3 Level 1 (300 m) expanded to global coverage, and Level 2 (100 m) lists Africa, the Middle East, Sri Lanka, Pakistan and Colombia — [IEEB](https://ieeb.fundacion-biodiversidad.es/en/recursos/water-productivity-data-is-now-available-to-everyone-with-wapor-v3/) and [WaPOR wiki](https://bitbucket.org/cioapps/wapor-et-look/wiki/Understanding_the_WaPOR_Pipeline) [S]. FAO described a plan to go global at 100 m — [FAO](https://www.fao.org/in-action/remote-sensing-for-water-productivity/project/en) [S]

**Flooded paddy literature**
- MOD16 over flooded rice in southern Brazil, against eddy covariance: bias -33.7% to -38.7%, with the largest errors when a water layer sat over bare soil, and the algorithm could not detect high soil moisture — [Souza et al. 2019](https://lume.ufrgs.br/handle/10183/203587) [S]. A separate Brazilian validation found about -40% — [Redalyc](https://www.redalyc.org/pdf/4675/467547689044.pdf) [S]
- Flooded paddy needs an open-water evaporation term, which a Krishna basin study added to Penman-Monteith — [Teluguntla et al.](https://minerva-access.unimelb.edu.au/server/api/core/bitstreams/e1c9be05-30e2-5f43-8395-33b74c945f29/content) [S]
- Paddies cool daytime land surface temperature by 0.21 to 0.27 C against other croplands in the growing season, mainly through ET — [Nature Communications 2025](https://www.nature.com/articles/s41467-025-67549-z) [S]
- At field-experiment scale, each 1 C rise in canopy temperature came with 1,942 kg/ha less grain, across rice genotypes under water stress — [International Agrophysics](https://www.international-agrophysics.org/Effect-of-water-stress-on-yield-stability-water-productivity-and-canopy-temperature,151642,0,2.html) [S]. This is handheld or close-range canopy temperature, not satellite.
- Satellite CWSI over Java paddy correlated with NDVI and soil moisture (not yield) — [ResearchGate](https://www.researchgate.net/publication/215758848_CROP_WATER_STRESS_INDEX_CWSI_ESTIMATION_USING_MODIS_DATA) [S]. In Iran, a VHI combining temperature and vegetation condition was among the best rice yield predictors — [ResearchGate](https://www.researchgate.net/publication/357605453_Drought_assessment_in_paddy_rice_fields_using_remote_sensing_technology_towards_achieving_food_security_and_SDG2) [S]

### Inferences
- While a field is flooded, a cool surface mostly reports water, not crop vigour, and flooded ET proceeds largely regardless of canopy health. A plot failing from pests or disease under standing water could look normal or even cool. The signal should be most informative after drainage (grain-fill) and in water-short conditions, which makes 2026 the best year to try it.
- Thermal is physically far from C-band, but its coverage is thin. Three ET dates in the 2026 green period, before any cloud loss, cannot be a plot key. Useful only as block-level support.
- Over Muda, ET products at 300 m to 1 km are block-level at best and should be treated as biased low in flooded stages, based on the Brazilian MOD16 results. The size of that bias in Malaysia is unknown.

### Gaps
- I found no study using ECOSTRESS or Landsat surface temperature to estimate rice yield or loss in flooded smallholder systems, and no SSEBop evaluation on rice.
- The 2026 Senior Review outcome for ECOSTRESS was not found, so its status past FY2026 is unconfirmed.
- WaPOR's own catalogue was not opened, so "no 100 m data over Malaysia" rests on secondary summaries from 2024. Check [wapor.apps.fao.org](https://wapor.apps.fao.org) before stating it.
- Cloud-free counts for ECOSTRESS over Muda were not computed; the table counts all acquisitions.

## Optical sources that fill clouds or add dates

### Takeaway
More dates reduce the cloud problem but do not create a new kind of evidence, because every one of these sources shares NDVI's physics. Landsat-only HLS is independent of Sentinel-2 in instrument and adds about 37% more looks, which I estimate would raise readable plots from 28% to at most about 36 to 39%. PlanetScope is the only source that could get near full coverage and truly see plots, and its quota confines it to a sample, which is how it should be used.

### Cited Findings
**Landsat and HLS**
- HLS has two streams: HLSL30 (Landsat) and HLSS30 (Sentinel-2), both on Earth Engine to 31 Oct 2026 — [GEE STAC L30](https://storage.googleapis.com/earthengine-stac/catalog/NASA/NASA_HLS_HLSL30_v002.json), [S30](https://storage.googleapis.com/earthengine-stac/catalog/NASA/NASA_HLS_HLSS30_v002.json) [V]
- Distinct acquisition dates over the Muda box, all-sky [V, [CMR](https://cmr.earthdata.nasa.gov/search/granules.json?short_name=HLSL30&version=2.0&bounding_box=100.10,5.90,100.60,6.70)]:

| Period | HLSL30 (Landsat) | HLSS30 (Sentinel-2) |
|---|---|---|
| 2024 | 45 | 129 |
| 2025 | 44 | 134 |
| 1 Jan to 3 Nov 2026 | 37 | 114 |
| Jul to Sep 2026 | 11 | 30 |

- These counts are for any tile touching the box, so a single plot sees fewer, but the ratio is the useful part [I].
- All-sky HLS revisit is 1.6 days globally and 2.2 days in the tropics, global mean and median 69 and 64 clear observations for 2022 — [USGS](https://www.usgs.gov/publications/towards-seamless-global-30-meter-terrestrial-monitoring-evaluating-2022-cloud-free) [S]. Another paper gives a 66 median — [Ju et al. 2025](https://pubs.usgs.gov/publication/70266349) [S]. The tropics have the fewest clear observations and gain most from combining — [USGS](https://pubs.usgs.gov/publication/70263198) [S]

**Clear-sky evidence**
- Across the tropics, Landsat 7/8 plus Sentinel-2: median clear observations per year were 15 to 17 in 2017 and 2018 (Landsat dominated) and 49 to 50 in 2019 to 2021. Landsat's mask rejects about 23% of usable pixels (relative bias 23.42%), while Sentinel-2 is slightly overestimated (-6.24%). Average waiting time across Asian deforestation fronts was about 100 days. The paper also cites earlier work that Landsat alone cannot deliver cloud-free images for 5 to 10 months of a year — [Flores-Anderson et al. 2023, Scientific Data](https://pmc.ncbi.nlm.nih.gov/articles/PMC10444863/) [R]
- Northern Brazilian states near the equator had 15% average clear-sky occurrence in the main season — [Eberhardt et al. 2016](https://www.alice.cnptia.embrapa.br/alice/bitstream/doc/1060359/1/2016AP07.pdf) [S]. Many agricultural areas have less than half of their 8-day composites even 70% clear, and morning passes are clearer — [Whitcraft et al. 2015](https://modis.gsfc.nasa.gov/sci_team/pubs/abstract_new.php?id=20047) [S]

**PlanetScope (Education and Research)**
- Basic tier: free, students and faculty at accredited degree-granting institutions with a university email, 3,000 km²/month, 30-day delay on PlanetScope, personal research licence. Non-commercial research only, derivative products such as figures in papers or blogs may be published with attribution, and data cannot be sold or used to build products for sale. Paid tiers are $15,000 and $35,000 a year — [Planet](https://planet.com/markets/education-and-research/) [R]
- Any university-affiliated student may apply — [Planet community](https://community.planet.com/resources-89/education-and-research-e-r-120) [R]. Approval may take up to 3 weeks — [Planet support](https://support.planet.com/hc/en-us/articles/360017551718) [S]
- A user post of 15 Aug 2026 states each intersecting scene carries a minimum charge of 100 km². A Planet staff reply pointed to MultiPolygon clipping as more efficient but did not confirm the rule — [Planet community](https://community.planet.com/education-research-84/best-way-to-order-planetscope-data-for-many-small-scattered-research-sites-6551) [R]

**NICFI**
- Planet said tropical mosaics would leave the NICFI programme from 24 Jan 2025 at contract end, with temporary extended access — [Planet community](https://community.planet.com/tropical-basemaps-85/nicfi-satellite-data-program-prolongs-public-access-to-high-resolution-rainforest-satellite-images-6020) [S; the page later returned 404]
- Planet imagery was removed from Global Nature Watch on 1 Apr 2025, including historical mosaics, and the limited return from 26 May 2026 to 25 May 2027 is Amazon-basin only, "not a full re-launch" — [Global Nature Watch](https://globalnaturewatch.org/blog/data-and-tools/planet-imagery-changes-gfw) [R]
- Conflict: the Earth Engine Asia collection page gives availability from 2015-12-01 to 2026-09-01, a bounding box that includes Malaysia, 4.77 m monthly and biannual mosaics, sign-up required, and use restricted to supporting the NICFI programme — [GEE](https://developers.google.com/earth-engine/datasets/catalog/projects_planet-nicfi_assets_basemaps_asia) [R]. The planet.com/nicfi page now redirects away from NICFI [R].

**Coarser and other optical**
- Sentinel-3 OLCI runs to 1 Nov 2026 — [GEE STAC](https://storage.googleapis.com/earthengine-stac/catalog/COPERNICUS/COPERNICUS_S3_OLCI.json) [V]. VIIRS VNP13A1 (500 m) runs to 8 Oct 2026 — [GEE STAC](https://storage.googleapis.com/earthengine-stac/catalog/NASA/NASA_VIIRS_002_VNP13A1.json) [V]
- Maxar Open Data is pre- and post-event disaster imagery, CC BY-NC, now under the Vantor brand — [AWS registry](https://registry.opendata.aws/maxar-open-data/index.html) [S]. Satellogic EarthView is a subset of its archive for AI training — [Satellogic](https://satellogic.com/news/press-releases/satellogic-earthview-dataset-now-openly-accessible-via-registry-of-open-data-on-aws/) [S]

### Inferences
**Clear-sky gain estimate.** The project's readable share is 5,979 of 21,498, or 27.8%. Assume each look is independently clear with the same probability, so 1 minus (1 - p)^n gives 27.8% for Sentinel-2's n looks. Adding r x n looks gives 1 - 0.722^(1 + r), whatever n is:

| Added source | Extra looks as share of Sentinel-2 (r) | Estimated readable share | Plots (of 21,498) |
|---|---|---|---|
| Landsat, from Jul to Sep 2026 date ratio 11/30 | 0.37 | about 36% | about 7,700 |
| Landsat, from Flores-Anderson era ratio | about 0.5 | about 39% | about 8,300 |
| PlanetScope near-daily, if available for all plots | 3 to 5 | about 73 to 86% | not reachable under quota |

The Planet r assumes one look a day over 92 days against 30 Sentinel-2 dates for the box (r about 3) or about 18 per plot at 5-day revisit (r about 5). The Flores-Anderson r is rough: Landsat-dominated years gave about 16 clear views against about 49 once Sentinel-2 joined, so Landsat is about a third of the total.

These are upper limits. Clouds are correlated in space and time and the passes fall in similar mid-morning hours, so real gains will be lower. PlanetScope's cloud masking may also be weaker; this estimate does not allow for that. Actual Landsat coverage per plot can be counted directly on Earth Engine, which would replace this estimate.

**Would it fix the problem?** Partly at block scale, not at plot scale.
- It does not address NDVI's own weaknesses, including the low overlap with the radar key. Adding a second NDVI-like reading improves coverage, not physical independence. Landsat at 30 m has only about 2 pixels per 0.2 ha plot, so edge contamination gets worse for small plots.
- For 10 km blocks, the cloud problem is largely solvable. Daily MODIS, VIIRS or OLCI gives many more chances per block, with no independence gain from NDVI physics, but much better coverage than Sentinel-2 alone at that scale.

**PlanetScope is best used as a sample key.** At about 1,000 km², Muda could be fully covered about 3 times a month at most. If the 100 km² minimum applies, the quota is about 30 scene-intersections a month. A workable design is a stratified sample of plots across a few blocks, ordered with clipping.
- A person reading 3 m imagery can tell standing crop, bare ground, flooded or harvested plots apart at a stated date. That judgement is a different kind of evidence from an index threshold, though it still needs a clear look, and it would be the nearest thing to ground truth available without a survey.
- Assessed-project use looks allowed: non-commercial research with figures published under attribution. But the licence is personal and Planet data cannot go into a product for sale. If Canopy is framed as a tool for lenders, keep Planet out of the served pipeline and use it for validation only, and ask science@planet.com in writing.
- Apply early: approval can take up to 3 weeks, and the newest imagery is always 30 days behind.

**NICFI: do not plan on it.** The programme's end is well sourced, the catalogue date is unexplained, and the licence is tied to NICFI's tropical forest purpose, which a paddy project does not obviously serve. If sign-up is still possible, the actual dates in the collection can be checked in minutes, but monthly mosaics also blur the timing that matters here.

**Maxar, Satellogic:** not usable as a series. Maxar would help only if a Muda flood had been activated, which I did not check.

### Gaps
- No clear-sky figure specific to Peninsular Malaysia or Muda was found. The estimates above extrapolate from the project's own 27.8%, and the seasonal monsoon pattern over Kedah was not analysed.
- Planet's term or tenure, its minimum-charge rule and its dataset sharing rules were not readable (support pages returned 403). Confirm directly.
- I did not establish which dates the NICFI Asia collection really contains after January 2025; the listing requires access.
- Background only, not verified this session: Landsat optical 30 m and native thermal 100 m, MODIS 250 to 500 m, OLCI 300 m, VIIRS 500 m for VNP13A1, PlanetScope about 3 m.

## Radar at another wavelength

### Takeaway
L-band is now practically available for Muda: NISAR has 38 dates from 16 June to 19 October 2026, spanning the 2026 green period, at up to 10 m with HH and HV, and ALOS-2 ScanSAR on Earth Engine reaches back through 2024. This is the strongest candidate, because it sees through cloud and resolves plots, but rice yield evidence is thin and one direct test found L-band contributed much less than optical.

### Cited Findings
**NISAR availability**
- First public L-band release was 20 Jul 2026, for acquisitions on or after 17 Jun 2026, CRID P05023, labelled PROVISIONAL (fully calibrated, partially validated). Level 1 to 3 latency is 36 to 72 hours — [ASF Data User Guide](https://nisar-docs.asf.alaska.edu/availability-overview/), [ASF notice](https://asf.alaska.edu/notices/nisar-l-band-data-now-publicly-available/) [R]
- BETA products cover 17 Oct 2025 to 20 Jan 2026 and are not fully calibrated. L-band has been collected over nearly all land since August 2025. There is a permanent instrument gap from 27 Jul to 10 Aug 2026. A validated reprocessing of the global backlog is planned for Q4 2026, "expected to be complete by the end of 2026". Provisional products generally meet requirements at lower latitudes, where ionospheric variability is low — [ASF Data User Guide](https://nisar-docs.asf.alaska.edu/availability-overview/) [R]
- Over the Muda box, 58 GCOV files on 38 dates, 16 Jun to 19 Oct 2026, none before 16 Jun, and no BETA GCOV at all — [ASF API](https://api.daac.asf.alaska.edu/services/search/param?dataset=NISAR&processingLevel=GCOV&output=jsonlite&intersectsWith=POLYGON((100.10%205.90,100.60%205.90,100.60%206.70,100.10%206.70,100.10%205.90))), [CMR PROVISIONAL](https://cmr.earthdata.nasa.gov/search/granules.json?short_name=NISAR_L2_GCOV_PROVISIONAL_V1&bounding_box=100.10,5.90,100.60,6.70), [CMR BETA](https://cmr.earthdata.nasa.gov/search/granules.json?short_name=NISAR_L2_GCOV_BETA_V1&bounding_box=100.10,5.90,100.60,6.70) [V]. The first date is 16 Jun 22:59 UTC, which is 17 Jun in Malaysia, so this fits ASF's statement [I].
- Tracks over the box [V; share of box is my calculation from product footprints; mode labels are from file names, reading 4005 and 2005 as 40+5 and 20+5 MHz and DHDH and SHSH as dual-pol and single-pol, which is my reading of the naming]:

| Track | Dates | Share of box per date | Mode | Posting |
|---|---|---|---|---|
| 076 descending | 10 | 100% | 40+5 MHz, dual-pol | 10 m |
| 040 ascending | 10 | about 79% | 20+5 MHz, dual-pol except first date | 20 m |
| 112 ascending | 9 | about 72% | 40+5 MHz, dual-pol | 10 m |
| 004 descending | 9 | about 11 to 13% | 20+5 MHz, mixed dual and single-pol | 20 m |

- Track 076 dates, 12 days apart except across the gap: 19 Jun, 1, 13, 25 Jul, 18, 30 Aug, 11, 23 Sep, 5, 17 Oct 2026 [V].
- GCOV posting is 10 m for 40 MHz, 20 m for 20 MHz — [ASF GCOV guide](https://nisar-docs.asf.alaska.edu/gcov/) [S]. HH-HV cross terms are not in GCOV and need GSLC [S, same page]. Interferometric GUNW products also exist over the box for July to October 2026 [V].

**ALOS-2 and ALOS-4**
- JAXA/ALOS/PALSAR-2/Level2_2/ScanSAR on Earth Engine: 4 Aug 2014 to 30 Sep 2026, 25 m, 350 km swath, terrain-corrected gamma naught, CEOS-ARD compatible, mixed polarisation so filter on the Polarizations property — [GEE STAC](https://storage.googleapis.com/earthengine-stac/catalog/JAXA/JAXA_ALOS_PALSAR-2_Level2_2_ScanSAR.json) [V]
- ASF's mirror has 14 ALOS-2 scenes over the box in 2024 and 4 in 2025, latest 29 Mar 2025, mode WBD — [ASF API](https://api.daac.asf.alaska.edu/services/search/param?platform=ALOS-2&output=jsonlite&intersectsWith=POLYGON((100.10%205.90,100.60%205.90,100.60%206.70,100.10%206.70,100.10%205.90))) [V]. JAXA's L2.2 ScanSAR is public — [JAXA EORC](https://www.eorc.jaxa.jp/ALOS/en/dataset/palsar2_l22_e.htm) [S]
- The annual PALSAR mosaic ends with the 2024 epoch — [GEE STAC](https://storage.googleapis.com/earthengine-stac/catalog/JAXA/JAXA_ALOS_PALSAR_YEARLY_SAR_EPOCH.json) [V]
- ALOS-4: I found no open data policy. JAXA slides mention mosaics produced for R&D — [CEOS](https://ceos.org/document_management/Virtual_Constellations/LSI/Meetings/LSI-VC-14/Presentations/2.10_JAXA_Tadono_Rosenqvist_v01.pdf) [S]

**Commercial open data**
- Capella open data is free spot, site and strip samples under CC BY 4.0, with a research grant route — [Capella](https://support.capellaspace.com/what-is-the-capella-open-data-program) [S]. ICEYE's opening is reported only by a trade article — [BeInsure](https://beinsure.com/news/iceye-opens-sar-satellite-data-feed/) [S]

**Rice and L-band**
- Thai Binh, Vietnam (MODIS, Landsat, PALSAR-2 against crop cuts): L-band "contributed much less" to yield estimation than optical, and performed slightly worse for rice mapping. Optical R² was 0.4 across all rice and 0.69 for the dominant type (58% of fields) — [Guan et al. 2018, IEEE JSTARS](https://rsc4earth.de/publication/guan-mapping-2018/) [R]
- For rice paddies, S- and C-band showed good relationships with NDVI, mostly in co-polarisation, while none could be established for L-band — [RSE 2025](https://www.sciencedirect.com/science/article/pii/S0034425725000161) [S]
- L-band is more sensitive to stems and subcanopy water, with signal persisting at higher biomass. A 2026 review says NISAR's contribution to rice monitoring "remains to be established" — [AI 7(11):451](https://www.mdpi.com/2673-2688/7/11/451) [S]
- Ground-based work found L-band HV the best polarisation above 25 degrees incidence — [JAXA proceedings](https://www.eorc.jaxa.jp/ALOS/conf/Proc_PIsymp2007/contents/proceedings/Agriculture/AGR06.pdf) [S]. ALOS-era backscatter correlated with rice height, density, LAI and biomass — [ISPRS 2015](https://isprs-archives.copernicus.org/articles/XL-7-W3/129/2015/) [S]
- Row spacing close to the L-band wavelength can cause Bragg scattering in paddy when ridges run parallel to the azimuth direction — [J-STAGE 2017](https://www.jstage.jst.go.jp/article/rssj/37/2/37_93/_article) [S]

### Inferences
- **What is different and what is shared.** L-band reaches stems and the water or soil beneath, so plot-level canopy disruptions may show differently. But it still responds to standing water and soil moisture, as C-band does. Flood or late planting could fool both in the same way, so L-band agreement is stronger evidence than C-band agreement with itself, but not fully independent of C-band. The NDVI paper's "no relationship" could mean independence or could mean weak sensitivity to the things that matter, and it needs checking before leaning on it.
- **Plot resolution.** Track 076 is the clean series: same geometry, 10 m, dual-pol, whole box, 10 dates across the 2026 green period and harvest. A 0.2 ha plot gets about 20 pixels. ScanSAR at 25 m gives the same plot only about 3 pixels, so it suits larger plots and block means better.
- **Coverage across seasons.** NISAR can only test the 2026 crop now. The backlog expected by end 2026 should add late 2025 and early 2026 for Muda if it is included, but 2024 and early 2025 pre-date NISAR. ALOS-2 is the only free L-band for those, at about 14 scenes a year on ASF's count, which is about 4 to 5 per crop cycle.
- **Fit with the question.** The evidence supports L-band for detecting a severe event (no canopy, flood, not planted, ploughed under) better than for grading yield. A failure key is what the project asks for, so this is acceptable, but expect it to underperform for moderate losses.
- **First test to run.** Compare L-band and C-band on plots across a known event: the December 2025 Perlis Region I flood in ScanSAR if scenes exist, and in NISAR the 2026 crop.
- **Data handling.** NISAR is HDF5 downloaded from ASF with a free Earthdata login, not confirmed on Earth Engine, so it needs local preprocessing. ScanSAR on Earth Engine is the much cheaper first try.

### Gaps
- I found no rice result using actual NISAR data. All NISAR rice statements are pre-launch expectations.
- I did not count ALOS-2 scenes over Muda on Earth Engine (needs authentication), so the catalogue end date of 30 Sep 2026 does not prove recent scenes exist here. ASF's mirror stops at March 2025.
- Costs for ALOS-2 fine-mode or ALOS-4 on-demand scenes were not found. I found no student route, so assume they are outside budget until shown otherwise.
- The S-band side is distributed by ISRO — [Bhoonidhi](https://bhoonidhi.nrsc.gov.in/NISAR/) [S]. I did not establish whether it covers Malaysia.
- Whether Capella or ICEYE samples cover Muda was not checked. Single scenes would not provide a time series regardless, and the X-band ones are not L-band.
- NISAR file sizes were not returned by the API, so download effort is unknown.

## Canopy structure

### Takeaway
Drop both. GEDI's archive stops in mid-2025, neither sensor has a rice validation, and their sparse tracks and vertical precision do not suit a crop under about 1 m on 0.2 ha plots.

### Cited Findings
- Over the Muda box, GEDI L2A has 20 granules in 2024, 13 in 2025 (latest 27 Jun 2025), and none in 2026. Global 2026 hits are also zero, against 2,081 from June to December 2025 — [CMR](https://cmr.earthdata.nasa.gov/search/granules.json?short_name=GEDI02_A&version=002&bounding_box=100.10,5.90,100.60,6.70) [V]. Earth Engine's monthly GEDI ends 1 Jul 2025 with a 51.6 degree latitude limit, so Malaysia is within its range — [GEE STAC](https://storage.googleapis.com/earthengine-stac/catalog/LARSE/LARSE_GEDI_GEDI02_A_002_MONTHLY.json) [V]
- GEDI returned to operations on 26 Apr 2024 — [UMD](https://bsos.umd.edu/featured-content/gedi-forest-mapping-instrument-returning-operation-international-space-station) [S]. At the 2025 science meeting all three lasers were nominal, with ISS orbital resonance reducing tropical coverage — [NASA](https://science.nasa.gov/uncategorized/summary-of-the-2025-gedi-science-team-meeting) [S]
- GEDI separates tall maize from shorter crops such as rice but is unlikely to tell wheat from rice or soybean — [ERL 2021](https://iopscience.iop.org/article/10.1088/1748-9326/ac358c) [S]. Footprint about 25 m, vertical precision about 50 cm — [arXiv 2212.09681](https://ar5iv.labs.arxiv.org/html/2212.09681) [S]
- ICESat-2 ATL08 has 10 granules over the box in 2026, latest 9 Jul 2026 — [CMR](https://cmr.earthdata.nasa.gov/search/granules.json?short_name=ATL08&version=007&bounding_box=100.10,5.90,100.60,6.70) [V]. It reports in 100 m segments — [NSIDC](https://nsidc.org/data/ATL08) [S]. ICESat-2 does better than GEDI over vegetation under 5 m — [Science of Remote Sensing 2025](https://doaj.org/article/d149ea1aa52146f7bf32eb40f22d2522) [S]

### Inferences
- With about 50 cm precision on a crop that peaks near 1 m, plus standing water, a loss signal would sit within instrument noise. A 100 m segment is 1 ha, five times a small plot. Tens of tracks a year can only sample a handful of plots at the right crop stage.
- Whether the 2026 GEDI gap means the instrument stopped or just a processing lag is unclear, and for this purpose it does not matter.

### Gaps
- No rice validation for either sensor, and no quantification of flooded-paddy effects on ground finding.
- GEDI's 2026 operating status could not be confirmed from a primary statement.

## Harvest evidence

### Takeaway
Radar harvest dating is well supported but shares its source with the inputs if done with Sentinel-1, and doing it in L-band has not been shown for rice. Fire detections could offer a truly independent harvest-timing signal only if Muda farmers burn straw at a detectable rate. I found no literature supporting machinery signals or night lights, so leave those out.

### Cited Findings
- Sentinel-1 estimated rice age, planting date and harvest date across the Mekong Delta, validated in the field — [JARS 2020](https://electronicimaging.spiedigitallibrary.org/journals/journal-of-applied-remote-sensing/volume-14/issue-01/014518/Monitoring-rice-growth-status-in-the-Mekong-Delta-Vietnam-using/10.1117/1.JRS.14.014518.full) [S]. Coherence plus backscatter gives harvest timing, with accuracy improving from 12-day to 6-day data — [Remote Sensing 2019](https://doaj.org/article/c98fb0fc29324662a1377f1f8f7eedb4) [S]
- Punjab and Haryana: daily VIIRS active-fire timing matched expected harvest dates — [ISPRS 2019](https://isprs-archives.copernicus.org/articles/XLII-3-W6/31/2019/) [S]. A NASA scientist links fire counts to planted area and yield — [NASA](https://science.nasa.gov/earth/earth-observatory/a-busy-season-for-crop-fires-in-northwestern-india-147547) [S]

### Inferences
- A plot that shows a harvest event had something to harvest, which is close to the definition of non-failure. So "did harvest happen" may be a sharper key than "how green was it". On Sentinel-1 this is not independent. L-band coherence drop from NISAR GUNW would be a more independent version, but it is untested for rice.
- VIIRS fire pixels at about 375 m (background figure) with burn-only detections could give only block-level timing, and burn practice in Muda and any straw-management changes are unknown.

### Gaps
- One combined search returned nothing on combine telematics, mobile-phone signals, night lights or grain dryers. That is weak evidence of absence, as I ran only that one search, but I have nothing to support including them.
- Muda straw-burning rates were not researched.

## Weather as an independent explanation

### Takeaway
All four weather products are live and free on Earth Engine, and they should explain events, not label plots, because they resolve the scheme or at most a few blocks. There were real events to test against: floods in late 2024 and late 2025, and a severe water shortage in 2026 that delayed planting, which may itself be distorting both current keys.

### Cited Findings
**Data status**
- On Earth Engine: IMERG V07 to 31 Oct 2026, CHIRPS daily to 30 Sep 2026, ERA5-Land daily to 24 Oct 2026, SMAP SPL3SMP_E to 30 Oct 2026 — [IMERG](https://storage.googleapis.com/earthengine-stac/catalog/NASA/NASA_GPM_L3_IMERG_V07.json), [CHIRPS](https://storage.googleapis.com/earthengine-stac/catalog/UCSB-CHG/UCSB-CHG_CHIRPS_DAILY.json), [ERA5-Land](https://storage.googleapis.com/earthengine-stac/catalog/ECMWF/ECMWF_ERA5_LAND_DAILY_AGGR.json), [SMAP](https://storage.googleapis.com/earthengine-stac/catalog/NASA/NASA_SMAP_SPL3SMP_E_006.json) [V]

**Skill in Malaysia**
- Peninsular Malaysia, 2011 to 2020: IMERG beat CHIRPS, both better on the east coast than the central region, correlation best in the northeast monsoon — [Chai et al. 2024](https://eprints.ums.edu.my/id/eprint/41520) [S]
- Peninsular Malaysia, 2014 to 2019, seven products: IMERG and CMORPH best for daily dynamics — [Ng et al.](https://dspace-cris.utar.edu.my/handle/123456789/7845) [S]. An older comparison without IMERG ranked TMPA first and CHIRPS second — [Ayoub et al. 2020](https://www2.mdpi.com/2072-4292/12/4/613) [S]

**Events in the area (press reports)**

| When | Event | Reported area | Source |
|---|---|---|---|
| Sep 2024 | Floods, Kedah and Perlis | nearly 6,000 ha, over 2,900 farmers | [NST](https://www.nst.com.my/news/nation/2024/09/1112835/over-2900-farmers-affected-floods-kedah-perlis) [S] |
| Nov to Dec 2024 | Floods | about 16,000 ha of MADA fields; about 4,300 ha in Perlis in and out of MADA | [NST](https://www.nst.com.my/news/nation/2024/12/1145911/16000-hectares-mada-padi-fields-affected-recent-floods), [Malay Mail](https://www.malaymail.com/news/malaysia/2024/12/02/floods-impact-over-4000-hectares-of-paddy-fields-in-perlis-damage-assessment-underway/158704) [S] |
| Oct 2025 | Floods in several Kedah districts | about 624 ha, RM4.6m | [NST](https://www.nst.com.my/news/regional/2025/10/1288397/floods-wipe-out-624-hectares-rm46mil-worth-padi-kedah) [S] |
| Late 2025 | Floods; crops 7 to 45 days old | 11,657 ha, near RM20m; Region I Perlis 5,721 ha | [Bernama](https://bernama.com/en/news.php?id=2501495), [The Star](https://www.thestar.com.my/news/nation/2025/12/11/nearly-12000ha-of-mada-padi-fields-in-perlis-kedah-affected-by-floods) [S] |
| Mar 2026 | Muda Dam at 7.47%, northern stations with no rain in 20 days | no area stated | [Asia News Network, 27 Mar 2026](https://asianews.network/malaysias-rice-bowl-is-thirsting-for-water-as-heat-bakes-in-and-el-nino-isnt-even-here-yet/) [R] |
| Spring 2026 | MADA attributes late planting to water shortage | no area stated | [The Sun](https://thesun.my/news/malaysia-news/people-issues/mada-explains-late-rice-planting-while-emphasising-weather-factors-water-lack/), [Bernama](https://www.bernama.com/tv/news.php?id=2552790) [S] |
| Sep 2026 | Dams average 35.76%, Muda 11.88%; second season to depend on rainfall | see below | [NST](https://www.nst.com.my/amp/news/nation/2026/09/1535124/mada-sounds-warning-kedah-dam-levels-fall-35pc) [R] |

- As of 16 Sep 2026, first-season crop was on 100,641 ha: planting 98.4% complete, harvest only 9.3%. Second season starts in phases from 23 Sep to 13 Oct, with windows ending 4 to 24 Nov. No 2026 crop damage figure appears — [NST](https://www.nst.com.my/amp/news/nation/2026/09/1535124/mada-sounds-warning-kedah-dam-levels-fall-35pc) [R]
- MetMalaysia gave a 96% chance of El Nino by end 2026 — [NST](https://www.nst.com.my/amp/news/nation/2026/09/1535124/mada-sounds-warning-kedah-dam-levels-fall-35pc) [S; not checked against MetMalaysia].

### Inferences
- **Possible confound, worth checking first.** With 9.3% harvested on 16 Sep, the 2026 first-season crop ran late and probably unevenly. If either the radar dip or the NDVI peak uses a fixed calendar window, a late-planted healthy plot could read as bad in one key and not the other, which would by itself lower the 9% and 17% overlap. This is a hypothesis: I did not look at the project code, as instructed.
- **Flood events are a free stress test.** The late-2025 event is named by region and crop age, so Region I plots should score worse than comparable plots elsewhere. Press figures are hectares for a whole region, not parcels, so this is an event check, not a label. These numbers come from MADA officials through the press, so confirm that they fall outside the project's no-MADA rule, which I read as being about parcel and survey data.
- **Recommended stack.** IMERG for rainfall, given the Malaysian skill results, with CHIRPS as a cross-check and ERA5-Land for temperature and radiation. SMAP's value is limited, since standing water and irrigation dominate paddy soil moisture and irrigated Muda rice depends on dam releases at least as much as local rain. Rain alone cannot explain 2026; dam levels and irrigation timing matter too.

### Gaps
- No Kedah-specific gauge validation of these products was found, and no Malaysian study comparing ERA5-Land with both IMERG and CHIRPS.
- I found no reported drought damage in hectares for 2024 to 2026, and no outcome yet for season 2/2026. Press figures disagree across dates and most were seen only as summaries, so open them before citing.
- Background only, not verified this session: IMERG about 0.1 degree, CHIRPS 0.05 degree, ERA5-Land about 0.1 degree, SMAP enhanced 9 km.

## Best evidence for rice yield loss in humid tropical smallholder settings

### Takeaway
Optical vegetation indices against crop cuts still have the most direct evidence, and even that reaches only R² about 0.4 to 0.7, so the current Sentinel-2 key is noisy but not the wrong kind of signal. The evidence does not favour replacing it. Better to add L-band, then a hand-checked PlanetScope sample, and judge the keys as several imperfect raters, because no single signal here can serve as truth.

### Cited Findings
Effect sizes, closest to the target first:

| Signal | Setting | Scale | Effect | Source |
|---|---|---|---|---|
| Fused optical VI (MODIS, Landsat) | Thai Binh, Vietnam, against crop cuts | Field samples | R² 0.4 all rice, 0.69 dominant type | [Guan et al. 2018](https://rsc4earth.de/publication/guan-mapping-2018/) [R] |
| L-band PALSAR-2 | Same study | Same | "Much less" than optical, no R² on that page | Same [R] |
| SAR plus ORYZA crop model (RIICE) | Tamil Nadu, against crop cuts | District and block | 86 to 91% district, 82 to 97% block | [LSU repository](https://repository.lsu.edu/plantsoil_pubs/728) [S] |
| High-res optical, smallholder wheat (not rice) | Bihar, India | Field | R² 0.27 and 0.33 | [Jain et al. 2016, Remote Sensing 8(10):860](https://www.mdpi.com/2072-4292/8/10/860) [S; author and link are my match from a mirror in the search results] |
| SIF-based | Yangtze | County to province | R² 0.71 mean | [Cai et al. 2025](https://iopscience.iop.org/article/10.1088/1748-9326/adc942) [R] |
| SIF with climate | Punjab, India | District | R² 0.792 | [NITK](https://idr.nitk.ac.in/items/28e51cde-61a0-4b53-939f-a63ac265e126/full) [S] |
| SIF added to indices | Nepal | Unverified | 21% less error | [ScienceDirect](https://www.sciencedirect.com/science/article/abs/pii/S2352938524002350) [S] |
| VI in heat-stress chambers | Paddy experiment | Plot | No VI predicted yield without accounting for reduced ripening | [Remote Sensing 2020](https://doi.org/10.3390/RS12162654) [S] |

- Mekong work uses Sentinel-2 NIRv as a yield proxy, with r = 0.30 between field size and yield, but this is not a validation of the proxy against measured yield — [EGU26-6102](https://meetingorganizer.copernicus.org/EGU26/EGU26-6102.html) [S]
- Indonesian crop-cut studies with Sentinel-2 exist, but I saw no R² — [ICAS-X 2026](https://www.isi-next.org/media/abstracts/icas-x-2026_829284fe80f452ccf647058afbff372f.pdf) [S]

### Inferences
**Ranking for this project:**
1. **L-band radar (NISAR for 2026, ScanSAR for 2024 to 2026).** The only option combining cloud immunity, plot resolution and different physics. Unproven for yield, so claim failure detection only, and report its correlated water sensitivity with C-band.
2. **PlanetScope sample, read by hand.** Gives the most credible per-plot evidence without a survey, for a few hundred stratified plots. Same physics as NDVI, but high resolution and many dates. It validates the keys and is not itself a scheme-wide key.
3. **Landsat added to Sentinel-2.** Low effort on Earth Engine, modest gain (28% to at most 36 to 39%), and no new physics.
4. **TROPOSIF means by season and block.** Physically independent at block or scheme scale. Plausibility only.
5. **Weather and press-reported events.** Essential as explanation and as an event test, and should be run regardless.
6. **ECOSTRESS and Landsat thermal.** Optional, mainly for 2026 water stress.
7. **Drop:** GEDI, ICESat-2, night lights, machinery, OpenET, WaPOR Level 2, NICFI, Maxar, Satellogic, commercial SAR samples.

**RIICE is not comparable.** Its 82 to 97% is an accuracy percentage, not R², and it combines radar with a crop model that needs inputs and calibration, so it is neither independent of radar nor a like-for-like figure against the optical R².

**How to read the overlap numbers.** If the best optical key reaches R² of only 0.4 against real crop cuts, then low agreement between two noisy keys does not show that either is wrong. A third, independent key lets the project estimate each key's error rate, for example with a latent class model, which two keys cannot do. This depends on errors being reasonably independent, which is the weakest point for L-band and C-band together. A credit-scoring analogy: it is like judging a scorecard against several imperfect default proxies when no true default flag exists.

**Limit to state in the report.** No key here measures yield or repayment-relevant loss. The defensible claim is agreement with independent evidence of severe crop failure, not validated yield-loss prediction. No published study found tests L-band, SIF or thermal for rice yield loss at plot scale in humid-tropical smallholder systems.

### Gaps
- The Bihar wheat figure came from a search summary of a mirror site. Check it against the original before citing, or drop the row.
- Setiyono et al. 2018, the main SAR plus ORYZA paper, would not open (403), so its RMSE is missing — [MDPI](https://www.mdpi.com/2072-4292/10/2/293). The Thailand study was also not opened — [Southampton](https://eprints.soton.ac.uk/426134/1/Estimating_of_rice_crop_yield_in_Thailand_using_satellite_data_Manuscript_.pdf).
- Most effect sizes are for yield level, not for detecting loss. I found no study reporting failure-detection rates (hit rate, false alarms) for any signal in this setting.
- Thai Binh is in northern Vietnam and is humid subtropical rather than strictly tropical [I], and Punjab, Yangtze and Bihar are further from Muda's climate and farm system.
