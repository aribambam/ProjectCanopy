# Gridded yield, paddy map and crop condition products as an independent answer key for Muda, 2024 to 2026

Researched 3 November 2026.

**Bottom line:** no published gridded rice yield product I could find reaches 2024. The closest for Malaysia is AsiaRiceYield4km Version 2 (0.05°, Southeast Asia), which ends in 2021. The products that do cover 2024 to 2026 and do not use Sentinel-1 or Sentinel-2 are vegetation and weather signals, not yield: Copernicus Land 300 m NDVI, FAPAR and DMP, FAO ASIS at 1 km, and ERA5-Drought and CHIRPS.

**Evidence labels used throughout:**
- **[P]** read on the primary page, API record or paper full text in this session.
- **[D]** I opened the data files myself.
- **[S]** seen only as a search-result extract of the linked page. I did not open the page, so treat it as weaker.
- **[NC]** not confirmed.

Inferences are kept in the Inferences subsections.

## 1. Rice yield and paddy map products: years, resolution, seasons, Malaysia, inputs, access, accuracy

### Takeaway
Every yield product fails the 2024 to 2026 test. Several end years are later than summaries suggest: AsiaRiceYield4km carries a title saying 1995 to 2015, but its Zenodo record now also holds a 1991 to 2021 Southeast Asia file. The only 2024 paddy maps either exclude Malaysia or use Sentinel-1/2, and maps show where rice is, not whether it failed.

### Cited Findings

**Table 1a. Yield and production products**

| Product | Years (end year checked) | Resolution | Seasonal? | Malaysia? | Built from | Uses S1/S2? | Access, licence | Stated accuracy | Passes 2024 to 2026? |
|---|---|---|---|---|---|---|---|---|---|
| **AsiaRiceYield4km v1** | 1995 to 2015 [P] ([paper](https://essd.copernicus.org/articles/15/791/2023/)) | 4 km | Single, double (early, late), triple. Malaysia's early season excluded for lack of yield records [P] ([preprint text](https://essd.copernicus.org/preprints/essd-2022-273/essd-2022-273.pdf)) | Yes, single rice only. Lowest adjusted R² of all cases [P] ([preprint text](https://essd.copernicus.org/preprints/essd-2022-273/essd-2022-273.pdf)) | GLASS AVHRR LAI, TerraClimate, soil, elevation, APRA500 rice area, and 45,000+ yield records from 1,400 administrative units [P] ([paper](https://essd.copernicus.org/articles/15/791/2023/)) | No | Zenodo, CC BY 4.0 [P] ([record](https://zenodo.org/records/6901968/latest)) | Single rice R² 0.88, RMSE 920 kg/ha at administrative scale. Adjusted R² across cases 0.60 to 0.90 [P] ([paper](https://essd.copernicus.org/articles/15/791/2023/)) | No |
| **AsiaRiceYield4km v2** (same Zenodo record, Version2.zip) | 1991 to 2021 [P] ([record](https://zenodo.org/records/6901968/latest)), confirmed in file time axis [D] | 0.05° [P][D] | Separate single, double and triple files. Over Muda only the single file has data after 1999 [D] | Yes: 22 to 27 cells a year in a Kedah/Perlis box, 2000 to 2021 [D] | "Same yield estimation method" as v1, by a new contributor [P] ([record](https://zenodo.org/records/6901968/latest)). Inputs not separately documented | No sign of it, not separately documented | Zenodo, CC BY 4.0 [P] | None found. I found no paper for v2 | **No, ends 2021** |
| **GGCP10** | 2010 to 2020 [P] ([Dataverse](https://doi.org/10.7910/DVN/G1HBNK)) | 10 km | Annual [P] ([paper full text](https://www.ebi.ac.uk/europepmc/webservices/rest/PMC11655857/fullTextXML)) | Global. Malaysia never named in the paper [P] | MODIS-derived GLASS NPP and LAI, CropWatch agroclimate, GAEZ+ 2015, scaled to FAO national totals [P] ([paper full text](https://www.ebi.ac.uk/europepmc/webservices/rest/PMC11655857/fullTextXML)) | No Sentinel in the paper text [P] | Dataverse, CC0 [P] ([Dataverse](https://doi.org/10.7910/DVN/G1HBNK)). The ESSD preprint was [withdrawn](https://essd.copernicus.org/preprints/essd-2023-346/); cite the [Scientific Data](https://www.nature.com/articles/s41597-024-04248-2) paper | Rice model R² about 0.90 in South and Southeast Asia; RMSE 205% for rice against subnational statistics [P] | No. Also gives production, not yield |
| **GDHY aligned v1.2 + v1.3** | 1981 to 2016 [P] ([paper](https://pmc.ncbi.nlm.nih.gov/articles/PMC7083933/)) | 0.5° | Rice major and second seasons [P] | [NC] Global, Malaysia not named | AVHRR GIMMS3g and MODIS LAI/FPAR, JRA reanalysis radiation, FAOSTAT [P] | No | [PANGAEA](https://doi.org/10.1594/PANGAEA.909132), free; paper CC BY 4.0 [P] | Kappa 0.748 to 0.766 against EarthStat [P] | No |
| **SPAM 2020 V2r2** | Single year, 2020 [P] ([Dataverse](https://doi.org/10.7910/DVN/SWPENT)) | 5 arc-min | No | [NC] Global, Malaysian cells not opened | Statistics spread to cells by a cross-entropy approach [P] (described in [GGCP10 full text](https://www.ebi.ac.uk/europepmc/webservices/rest/PMC11655857/fullTextXML)) | Not stated | Dataverse, CC BY 4.0 [P] | No Malaysian figure found | No, static |
| **GAEZ v5** | Baseline 2020, statistics 2019 to 2021 [P] ([FAO](http://www.fao.org/gaez/en)) | 5 arc-min, not explicitly tied to the 2020 crop layers [P] ([wiki](https://github.com/un-fao/gaezv5/wiki)); some outputs about 1 km [P] ([FAO](http://www.fao.org/gaez/en)) | No | [NC] Rice not named; "33 major crop groups" [P] ([wiki](https://github.com/un-fao/gaezv5/wiki)) | Agro-ecological model plus statistics | Not stated | Open portal; licence not stated [P] | Not found | No, static |
| **CropGRIDS** | Single year, 2020 [P] ([paper full text](https://www.ebi.ac.uk/europepmc/webservices/rest/PMC11035692/fullTextXML)) | 0.05° | No | Global | Area only, no yield. Merges 27 gridded datasets, subnational data for 52 countries, FAOSTAT [P] | Not stated | [Figshare](https://figshare.com/articles/dataset/CROPGRIDS/22491997); paper CC BY [P] | Not relevant | No, area only |
| **RiceAtlas** | Production average scaled to 2010 to 2012 [P] ([paper full text](https://www.ebi.ac.uk/europepmc/webservices/rest/PMC5448352/fullTextXML)) | 2,725 administrative units [P] | Calendars with seasons, monthly production | 115 countries; Malaysia not named in paper text [P] | Statistics, national publications, expert knowledge [S] ([paper record](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC5448352/)) | No | [Dataverse](https://doi.org/10.7910/DVN/JE6R2R) [P]; CC BY 4.0 [S] ([CGSpace](https://cgspace.cgiar.org/items/55e3a976-dd81-4c91-b4e7-1dbd49f13ee4)) | Not relevant | No, static calendar |
| **Global Yield Gap Atlas** | Not a yearly yield record | Not checked | No | [NC] Absent from an Asian list on a WUR test site [S] ([test site](https://yieldgap-test.containers.wur.nl/web/guest/asia)). The official country page returned HTTP 410 | Not read | Not confirmed | Not checked | Not checked | No |
| **Monthly 1 km rice yields** (Iizumi group) | 2012 to 2023 [P] ([Zenodo](https://zenodo.org/records/17076061)) | 1 km, monthly | Yes | **No**: Madagascar, Sri Lanka, Philippines only [P] | MODIS, VIIRS, GCOM-C, process model, field data; no yield statistics [P] | No | CC BY 4.0 [P] | Agreement varies by season, satellite and comparison type [P] | No |
| **MSEA-RiceYield30m** | 2001 to 2021 [S] ([article](https://www.tandfonline.com/doi/abs/10.1080/20964471.2025.2578056); page returned 403) | 30 m | Annual, by cropping system [S] | [NC] "Mainland Southeast Asia" | Annual paddy maps and machine learning [S] | Not confirmed | Zenodo [S] | Not read | No |
| **GlobalCropYield5min** | 1982 to 2015 [S] ([Mendeley](https://data.mendeley.com/datasets/hg8wzgx4yp/4)) | 5 arc-min | Annual [S] | [NC] Global | Not read | Not confirmed | Mendeley Data | Not read | No |

- **"GlobalRiceYield":** I found no dataset with this exact name. Searches returned only products already in this table, so I cannot assess it. If the project has a citation for it, that should be checked directly.
- **GCD-Rice:** a [ScienceDB record](https://www.scidb.cn/en/detail?dataSetId=68ea15cf08d7469f8c1a653f5589701a) exists, but the page returned no usable metadata, so its years and coverage are [NC].

**Table 1b. Paddy map products (area masks, not failure labels)**

| Product | Years | Resolution | Malaysia? | Sensors | Independent of S1/S2? | Access, licence | Accuracy |
|---|---|---|---|---|---|---|---|
| [Zhao et al. 2026, ESSD](https://essd.copernicus.org/articles/18/5583/2026/) | 1995, 2005, 2015, 2024 composites | 30 m | **No** (India, Pakistan, Bangladesh, mainland SE Asia) [P] | Landsat, Sentinel-2; S1 for samples | No | Zenodo 10.5281/zenodo.21349862; article CC BY 4.0 [P] | OA 83.7 to 87.6% [P] |
| [GlobalRice20](https://essd.copernicus.org/preprints/essd-2026-24/) (preprint) | 2015, 2024 | 20 m | [NC] 98 countries per a referee; Malaysia not named [P] | S1 and S2 for 2024, Landsat-8 for 2015 [P] | **No for 2024** | [Zenodo](https://doi.org/10.5281/zenodo.18168302); dataset licence not stated [P] | OA 92.33%; validation design questioned by reviewers [P] |
| [SE Asia cropping intensity, Sci Data 2025](https://pmc.ncbi.nlm.nih.gov/articles/PMC12343852/) | 2020 to 2021 | 10 m | Yes. Malaysia OA 99.7%, F1 0.94 [P] | S1 and S2 [P] | No | Zenodo, CC BY-NC-ND 4.0 [P] | Regional F1 0.879 [P] |
| [NESEA-Rice10](https://essd.copernicus.org/articles/13/5969/2021/) | 2017 to 2019 | 10 m | Yes, notes Malaysian rice is mostly in the peninsula's northwest. No Malaysian statistics comparison [P] | MODIS and S1 [P] | No | [Zenodo](https://doi.org/10.5281/zenodo.5645344) [P] | Area R² 0.80 to 0.97 elsewhere [P] |
| APRA500 | 2000 to 2020 | 500 m | Used for Malaysia in AsiaRiceYield4km, so inferred yes | Not read at source | Not confirmed | Not read | Not read |

APRA500's years and resolution come from the [AsiaRiceYield4km paper](https://essd.copernicus.org/articles/15/791/2023/) [P].

**First-hand inspection of AsiaRiceYield4km v2 over Muda [D]**

I downloaded [Version2.zip](https://zenodo.org/records/11443978) (a 4.5 MB zip holding 136 MB of netCDF) and read a box of 5.85 to 6.65°N, 100.05 to 100.55°E. This box is my approximation, not a Muda boundary, and its northern edge may catch Thai cells.

- **Single file:** 22 to 27 cells have data each year from 2000 to 2021, which is close to the 32 cells expected for 96,000 ha. Mean yield is roughly 4.4 to 5.3 t/ha.
- **Double file:** this has values in the box only for 1991 to 1999, then none. So since 2000 Muda has one annual "single rice" layer, with no split into its two crops.
- **Triple file:** this starts at 8.85°N and does not reach Malaysia.
- **The 1999/2000 break:** the 1991 to 1999 cells and the 2000 to 2021 cells overlap in only 1 of 66 cells. The earlier cells sit to the east of the later ones.
- **Masks:** the number of cells with data changes in three-year blocks after 2000 (for example 22, 23, 26, 24, 27).
- **Interannual variation is very small:** for the 20 cells present every year, 2006 to 2021, the area mean ranges from 5,022 to 5,334 kg/ha, a CV of 1.24%. Per-cell CV has a median of 1.58%.
- **Stress years:** the lowest year is 2019 and the highest is 2020. 2016 (5,250 kg/ha) is above average.
- **Between-cell similarity:** median pairwise correlation is 0.50 over 2006 to 2021.

**Muda stress events in the target period (for sanity checks, not as labels)**
- **2026:** farmers missed two of three wet direct seeding phases, and the main MADA dam stood at about 8% ([Taipei Times/AFP, 10 May 2026](https://www.taipeitimes.com/News/biz/archives/2026/05/10/2003857047)) [P]. By 13 October the combined MADA dams stood at 40.13%, and Pedu catchment rainfall was almost 30% below the January to May average ([Bernama](https://www.bernama.com/en/general/news.php?id=2619829)) [P].
- **2024:** a Pokok Sena farmer reported about 6 t/ha against the previous 7 t/ha in heat ([The Sun/Bernama, March 2024](https://thesun.my/local_news/farmers-in-pokok-sena-claim-padi-yields-falling-due-to-hot-weather-JC12231932)) [S]. Conflicting report: Muda fields were described as unaffected because it had been raining ([Nation Thailand](https://www.nationthailand.com/world/asean/40034900)) [S].

### Inferences
- A yield product cannot serve as the 2024 to 2026 key. All of these depend on statistics or on input pipelines that stop earlier. GGCP10's GLASS inputs, for example, end in 2020 and 2021.
- AsiaRiceYield4km v2 is unlikely to show paddy failure even in the years it covers. A 1 to 2% CV looks like a smooth, statistics-anchored surface. I cannot say from this whether Muda's real yields were this stable, because I did not compare it with official figures.
- The pre-2000 cells should not be used for Muda. The near-zero overlap suggests a mask change, and they sit east of where the later mask places rice.
- Using a paddy map built on S1/S2 as a mask is fine, because that is not the label. It only fails independence if the mask defines the failure outcome.

### Gaps
- No published accuracy for AsiaRiceYield4km v2 was found, and its Malaysian training data are not documented. The Malaysian yield records behind v1 were not traced.
- I did not overlay the project's real Muda boundary on the v2 cells, because the brief excluded project data.
- SPAM 2020 and GAEZ v5 rice layers were not opened, so their values for Kedah and Perlis are unverified.
- The GYGA country list could not be confirmed from the official site.

## 2. Near-real-time crop condition products and Malaysia coverage, 2024 to 2026

### Takeaway
Three things cover 2024 to 2026 without S1/S2: Copernicus Land vegetation products at 300 m, FAO ASIS at 1 km, and the GEOGLAM Crop Monitor for Early Warning. Only the first two are gridded signals. WorldCereal and Sen4Stat fail on both rice and independence.

### Cited Findings

| Product | Malaysia 2024 to 2026? | Resolution, cadence | Inputs | Independent of S1/S2? | Usable as a season-level key? |
|---|---|---|---|---|---|
| **Copernicus NDVI V3** | Global, January 2014 to present [P] ([CLMS](https://land.copernicus.eu/en/news/clms-releases-the-new-ndvi-v3-key-features-and-user-benefits)) | 300 m, 10-daily, delivered within 48 hours [P] | PROBA-V to 2018, Sentinel-3 OLCI from 2019 [P] | Yes, different instrument | Yes at block level |
| **Copernicus DMP V2** | Global, 2014 to present [S] ([CLMS V1 page noting V2](https://land.copernicus.eu/en/products/vegetation/dry-matter-productivity-v1-0-300m); [FEDEO](https://fedeo.ceos.org/series/eo:platform/PROBA-V/clms_dmp_global_300m_10daily_v2_nc)) | 300 m, 10-daily [S] | Built from FAPAR 300 m V2, itself PROBA-V and OLCI [S] | Yes | Yes at block level; closest to a productivity measure |
| **FAO ASIS** | [Malaysia country page](https://www.fao.org/giews/earthobservation/country/index.jsp?code=MYS&type=11113) exists, shows the latest 36 months [P]. Exact latest date not readable | 1 km; dekadal, plus Season 1 and Season 2 indicators [P]; Metop-AVHRR since 2007 [S] ([FAO Agritech Observatory](https://agritechobservatory.review.fao.org/en/agricultural-stress-index-system-asis)) | NDVI-derived VHI, weighted over the growing season [S] | Yes | Yes. Drought intensity comes aggregated by GAUL 2 region; mask is cropland, not rice [P] |
| **Crop Monitor for Early Warning** | Yes, Malaysia named in [October 2026 bulletin, No. 120](https://www.cropmonitor.org/crop-monitor-for-early-warning) [P] | Monthly narrative, national | Remote sensing, ground observations, expert input [P] ([June 2026](https://www.cropmonitor.org/crop-monitor-for-early-warning-202606)) | Partly: exact sensors unstated | Cross-check only |
| **Crop Monitor for AMIS** | Malaysia appears in rainfall forecast lines, not in the rice narrative [P] ([August 2026](https://www.cropmonitor.org/crop-monitor-for-amis-202608)) | Monthly | Analysts and EO data | Partly | No |
| **WorldCereal** | No rice class: "cereals" means wheat, barley, rye [P] ([Zenodo](https://zenodo.org/records/7875105)). Years listed as 2021, 2024, 2025 (to be confirmed) [S] ([CEOS](https://ceos.org/gst/agriculture.html)) | 10 m | S1, S2, Landsat keywords [P] | **No** | No |
| **Sen4Stat** | No sign of Malaysia. Pilots named: Spain, Ecuador, Senegal, Tanzania, then Pakistan and Mali [S] ([ESA](https://sdg.esa.int/sen4sat)) | Toolbox, not a product | S1, S2, Landsat [S] ([ESA slides](https://eo4society.esa.int/wp-content/uploads/2023/02/esa-sentinels-for-agricultural-statistics.pdf)) | **No** | No |
| **NASA Harvest** | I found no Malaysian product ([only a programme chapter surfaced](https://producciocientifica.uv.es/documentos/64609fcac6d6be6c90fc7456)) [S] | Not applicable | Not applicable | Not applicable | No |
| **JRC ASAP** | [NC] 80 countries, GAUL 1 [S] ([JRC paper](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC6360855/)). The Crop Monitor uses its cropland mask [P] ([Crop Monitor](https://www.cropmonitor.org/)) | 10-daily warnings [S] | Rainfall and NDVI anomalies [S] | Not confirmed | Unknown |
| **WaPOR v3 Level 1 NPP** | Global, 50°S to 80°N [S] ([wiki](https://bitbucket.org/cioapps/wapor-et-look/wiki/Understanding_the_WaPOR_Pipeline)); 2024 to 2026 currency [NC] | 300 m, dekadal [S] | Not read | Not confirmed | Possible, not verified |

**What the Crop Monitor said in known stress periods**
- **April 2024 bulletin:** near-average wet-season yield forecast of 4.4 t/ha and dry-season planting at 4.5% of the national plan. Only "western Malaysia" and an unnamed "granary area" are subnational; Kedah is not named [P] ([April 2024](https://www.cropmonitor.org/crop-monitor-for-early-warning-202404)).
- **June 2026 bulletin (conditions as of 28 May):** wet-season rice harvested "with a favourable yield", dry-season planting about 69% of target, crop conditions "generally favourable", and a note that some areas may turn drier [P] ([June 2026](https://www.cropmonitor.org/crop-monitor-for-early-warning-202606)). The same month's press had Kedah planting badly delayed ([Taipei Times/AFP](https://www.taipeitimes.com/News/biz/archives/2026/05/10/2003857047)) [P].

### Inferences
- Copernicus 300 m and ASIS pass the coverage and independence tests, but they are optical, like the S2 label. They should share its weakness to cloud and any phenology-related errors, so errors in them and in the NDVI key may be correlated. Independent sensor does not mean independent error.
- DMP is better suited than NDVI as a season-level signal because it integrates over time, but it is driven by the same FAPAR signal.
- A 300 m pixel in Muda blends many plots, so these are block-level keys only.
- The Crop Monitor is too coarse to be a label. In June 2026 it was favourable nationally while Kedah's planting was in difficulty. The two do not strictly conflict, because the bulletin's favourable yield referred to the crop already harvested.

### Gaps
- The ASIS latest date for Malaysia, its season definitions for Malaysia, and how its Season 1 and 2 map onto Muda's seasons could not be read from the page.
- ASIS data licence and bulk download terms were not confirmed at the dataset level.
- Copernicus FAPAR V2 was only seen through the DMP documentation.
- Crop Monitor coverage maps are images, so I could not confirm how Malaysia is shown on them, other than the text naming it.
- MODIS and VIIRS vegetation indices, and Sentinel-5P TROPOMI SIF, were not assessed in depth. Search found [TROPOSIF only by reference](https://ao.iao.ru/en/content/vol.39-2026/iss.03/11) [S], and [RTSIF ends in 2020](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC9300726/) [S].

## 3. Weather-driven crop models and drought indices as an independent proxy

### Takeaway
Off-the-shelf drought indices cover Kedah and Perlis through 2026 and share nothing with Sentinel data. I found no off-the-shelf crop model output for Muda in 2024 to 2026. Muda is irrigated, so rainfall over the fields is a weak proxy unless the catchment and reservoirs are considered.

### Cited Findings

| Product | Years | Resolution | Notes | Passes 2024 to 2026? |
|---|---|---|---|---|
| **ERA5-Drought** ([CDS](https://cds.climate.copernicus.eu/datasets/derived-drought-historical-monthly)) | January 1940 to near real time [P] | 0.25°, monthly | SPI and SPEI at 1, 3, 6, 12, 24, 36, 48 months; 1991 to 2020 reference; 2 to 3 month lag for consolidated, about 1 month for intermediate; CC-BY [P] | **Yes** |
| **CHIRPS v3** ([CHC](https://www.chc.ucsb.edu/data)) | 1981 to near present [P] | 0.05° | Rainfall from satellite plus stations; 60°N to 60°S [P]. Operational since January 2025, v2 continues through 2026 [S] ([search extract of CHC](https://www.chc.ucsb.edu/data)) | **Yes**, rainfall only |
| **CHIRTS-ERA5** ([CHC](https://www.chc.ucsb.edu/data)) | 1980 to near present [P] | 0.05° | Temperature; about 5 day latency [P] | **Yes**, temperature only |
| **AgERA5** ([community catalogue](https://gee-community-catalog.org/projects/agera5_datasets/)) | 1979 onward [S]; end date [NC] | 0.1°, daily | Includes precipitation, temperature, radiation, reference ET [S]. Suits driving a crop model | Probably, not confirmed |
| **SPEIbase v2.11** ([GEE](https://developers.google.com/earth-engine/datasets/catalog/CSIC_SPEI_2_11)) | 1901 to 2025-01-01 [P] | 0.5°, monthly | CC BY 4.0; Penman-Monteith [P] | **No**, stops around December 2024 |
| **GGCMI Phase 1** ([paper](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC6506552/)) | 1901 to 2012 [S] | 0.5°, annual | Crop model ensemble | No |

- **Off-the-shelf crop models:** search found no WOFOST, DSSAT or ORYZA output for Kedah or Perlis in 2024 to 2026. The closest example is Setiyono et al. (2019), which feeds SAR-derived inputs into ORYZA and was validated in the Philippines, Vietnam, Cambodia, Thailand and Tamil Nadu, not Malaysia [P] ([LSU repository](https://repository.lsu.edu/plantsoil_pubs/726)). It is radar-driven, so it would not be independent anyway.
- **Water supply is the known mechanism in Muda:** 2026 reporting ties the failure risk to dam levels and catchment rainfall, and notes MADA running 117 recycling pumps ([Bernama](https://www.bernama.com/en/general/news.php?id=2619829)) [P].

### Inferences
- Calculate the drought signal over the Pedu and Muda catchments as well as over the paddy cells. Local rain alone would miss a season where dam releases were the constraint.
- A weather proxy can show that a season was stressed. It cannot show that a given plot or block failed, so it suits a year or season check rather than a spatial label. Over Muda's small area, ERA5-Drought gives about one cell.
- Running a home-built WOFOST or ORYZA from AgERA5 is possible within a student budget, but I found no Malaysian calibration to reuse, so its result would largely reflect assumed parameters. Treat it as a side experiment.
- Public dam-level statements are not parcel or survey data, so they may be allowed. That is a call for the project: the brief ruled out MADA parcel and survey routes, and these statements do come from MADA.

### Gaps
- GGCMI Phase 3 and ISIMIP3a end years and rice outputs could not be confirmed.
- A search summary said a Peninsular Malaysia study found SPEI better at 3 and 6 months and SPI better at 1 month. I could not open the likely sources or tie the claim to one paper, so it should not be cited as it stands.
- CHIRPS station density in northern Peninsular Malaysia was not found, and this affects its value at 0.05°.
- A historical dam-level series for Pedu, Muda and Ahning was not looked for.

## 4. How many independent grid cells fall in the Muda area?

### Takeaway
The arithmetic ranges from under one cell at 0.5° to about 32 at 0.05° and about 10,000 at 300 m. Nominal cells overstate independent information. At AsiaRiceYield4km v2's 0.05°, the data show 22 to 27 live cells, with their series correlated at about 0.5.

### Cited Findings

Computed for 96,000 ha (960 km²) at about 6.2°N, using 110.6 km per degree. The plots column assumes 0.2 ha plots and is the number of plots one cell would contain.

| Resolution | Example products | Cell area | Cells in Muda | Cells per 10 km block | Plots per cell |
|---|---|---|---|---|---|
| 0.5° | GDHY, SPEIbase | 3,040 km² | **0.32** | 0.03 | 1.5 million |
| 0.25° | ERA5-Drought | 760 km² | **1.3** | 0.13 | 380,000 |
| 0.1° | AgERA5 | 122 km² | **7.9** | 0.8 | 61,000 |
| 10 km | GGCP10 | 100 km² | **9.6** | 1 | 50,000 |
| 5 arc-min | SPAM, GAEZ | 84 km² | **11.4** | 1.2 | 42,000 |
| 0.05° | AsiaRiceYield v2, CHIRPS, CropGRIDS | 30.4 km² | **31.6** | 3.3 | 15,000 |
| 4 km | AsiaRiceYield v1 | 16 km² | **60** | 6.3 | 8,000 |
| 1 km | ASIS, Iizumi method | 1 km² | **960** | 100 | 500 |
| 500 m | APRA500 | 0.25 km² | **3,840** | 400 | 125 |
| 300 m | Copernicus NDVI, DMP | 0.09 km² | **10,667** | 1,111 | 45 |
| 30 m | Landsat-based maps | 900 m² | 1.07 million | 111,111 | 2.2 cells per plot |
| 10 m | S1, S2-based maps | 100 m² | 9.6 million | 1 million | 20 cells per plot |

- **Check against data:** v2 has 22 to 27 cells with values in my box, 2000 to 2021, against 31.6 expected, and a median pairwise correlation of 0.50 [D].
- **Area figure varies by source:** the brief's 96,000 ha is used here. A search extract gave 100,641.19 ha (Kedah 81,606.66, Perlis 19,034.53), attributed to Deputy PM Ahmad Zahid, but I could not trace the page, so it is [NC]. One life cycle paper gives [191,853 ha of paddy land](https://semarakilmu.com.my/journals/index.php/applied_sciences_eng_tech/article/download/1509/3210/33252) [S], which conflicts with both.

### Inferences
- Any product coarser than about 0.1° can only support a whole-Muda, season-level comparison, so each season gives one data point. Three years of two seasons is about six points.
- At 5 to 10 km, cells match the project's blocks about one to one, but the yield products at those sizes end by 2020. AgERA5 at 0.1° is a similar size but holds weather only.
- Real independence is below the nominal count. Cells can repeat the same spatial model and statistics, and cells sharing a statistics unit can only differ through the model. Sampling should be treated as closer to a handful of effective units than dozens.
- Edge cells matter. A 0.5° or 0.25° cell over Muda includes sea, forest or other land use.

### Gaps
- Effective sample size for the 2024 to 2026 products has not been estimated, since it needs their actual spatial correlation over Muda.

## 5. If a product ends before 2024, is it still useful?

### Takeaway
Yes, as a secondary option only. AsiaRiceYield4km v2 can test whether the model tracks spatial yield patterns over 2015 to 2021 using Sentinel-1. It is a weak test of failure detection because the series barely moves.

### Cited Findings
- AsiaRiceYield v2 runs to 2021 at 0.05° [P] ([record](https://zenodo.org/records/6901968/latest)).
- ESA states Sentinel-1A mapped rice in the Mekong about every 12 days since October 2014 ([ESA](https://www.esa.int/Applications/Observing_the_Earth/Copernicus/Sentinel-1/Sentinel-1_sees_rice_paddy_drop_in_the_Mekong_Delta)) [S]. Kedah's own coverage history was not checked.
- For 21 cells present every year 2015 to 2021, annual means in my Muda box were 5,130, 5,226, 5,106, 5,087, 4,999, 5,307 and 5,145 kg/ha (CV 1.79%) [D].
- GGCP10 (to 2020) and GDHY (to 2016, 0.5°) also overlap some radar years, but GGCP10 gives production and GDHY gives under one cell over Muda (Section 4).

### Inferences
- **What it could support:** a sanity test of whether the 10 km-ish block score, averaged per year, ranks cells similarly to v2's spatial pattern. Spatial agreement is a weak claim, since it may reflect persistent soil and water differences rather than failure.
- **What it cannot support:** a claim of validated failure detection. It is annual, there is no per-season split after 2000, and it has no clear stress signal. A null result would be hard to interpret, because the key itself may be blind.
- **Data care:** use only 2000 onward, and hold the same cells fixed, because the mask changes every few years.
- **Older radar** (for example before Sentinel-1) would widen the overlap but change the sensor the model was trained on. That means a different test, and considerably more work. I would not prioritise it.

### Gaps
- Older radar archives over Kedah (Envisat ASAR, ALOS PALSAR, others) were not researched.
- No comparison of v2 with official Kedah yields was attempted, so it is unknown whether v2's flatness reflects reality.

## 6. How has the literature used these products for field or plot models, and what about scale mismatch?

### Takeaway
I found no study that validates a plot-level rice model against these gridded products. The common practice runs in the opposite direction: aggregate field estimates up to district level and compare there. Dataset authors themselves warn that their grid values are estimates.

### Cited Findings
- **Aggregating up is standard, and agreement is moderate.** Jin et al. (2019) could not match crop cuts to individual fields because GPS was usually off by 10 to 30 m, so they "aggregated up to the district level". SCYM then captured about 40 to 55% of yield variation in western Kenya [P] ([Jin et al. 2019](https://web.stanford.edu/~mburke/papers/jin%20et%20al%202019.pdf)).
- **Dataset authors warn about grid scale.**
  - GDHY: "the grid-cell yield values recorded in the GDHY dataset are model estimates rather than observations" [P] ([Iizumi & Sakai 2020](https://pmc.ncbi.nlm.nih.gov/articles/PMC7083933/)).
  - GGCP10: calibration to national statistics "does not necessarily imply absolute accuracy at the grid scale" [P] ([full text](https://www.ebi.ac.uk/europepmc/webservices/rest/PMC11655857/fullTextXML)).
- **Products are validated at coarse units or against each other.** AsiaRiceYield4km's accuracy is at the administrative scale [P] ([paper](https://essd.copernicus.org/articles/15/791/2023/)). GGCP10 was compared pixel by pixel with SPAM 2010 and AsiaRiceYield4km, plus 2,823 administrative units in 43 countries; its rice RMSE of 205% "suggest[s] significant variability, particularly for smaller production units" [P] ([full text](https://www.ebi.ac.uk/europepmc/webservices/rest/PMC11655857/fullTextXML)).
- **Agreement is variable even with field data in the method.** The Iizumi 1 km product's consistency with crop cuts, household surveys, statistics and other grids varies by season, satellite and data type [P] ([Zenodo](https://zenodo.org/records/17076061)).
- **Datasets disagree.**
  - Harvested-area choice alone produced a 51% relative difference in rice yield aggregates for Japan and weak correlations for Vietnam [S] ([Porwollik et al.](https://integ04-cnspfv.archimed.fr/doc/OAI_1/oai-HAL-hal-02903790v1)).
  - SPAM 2005 estimates depend most on how disaggregated the input statistics are [S] ([Stellenbosch thesis](https://scholar.sun.ac.za/items/a0eb3d16-9831-4494-8152-012152051c17)).
- **Small plots are harder.**
  - A Sentinel-2 review points to scarce ground truth and mixed pixels in small, fragmented fields [S] ([arXiv](https://arxiv.org/pdf/2603.23779)).
  - A benchmark found county-trained models performed worse when moved to field scale [S] ([arXiv](https://arxiv.org/pdf/2601.00857)).
  - A Bihar study argues Landsat and MODIS are likely too coarse for individual field yields [S] ([Bihar paper](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC10333286/)).
- **Malaysia specifically:** I found no study validating a gridded yield product against Muda or Kedah. AsiaRiceYield4km's single-season Malaysian case had the lowest adjusted R² of its cases [P] ([preprint text](https://essd.copernicus.org/preprints/essd-2022-273/essd-2022-273.pdf)), and search for Muda or SPAM validation returned nothing relevant ([example result](https://www.mdpi.com/2077-0472/11/6/569)) [S].

### Inferences
- Coarse keys can only test the aggregate. If the block score averaged to a 0.05° or 300 m product agrees, that says something about blocks and little about any 0.2 ha plot. A plot's score could be wrong and the average still fine.
- The project should report plot and block results separately and claim validation only at the scale tested, as the sources above do when they separate district from field results.
- Cells in a product anchored to statistics may vary mainly through their model inputs. Agreement could then be shared drivers, not shared truth.

### Gaps
- No paper using AsiaRiceYield4km or GGCP10 as a label for a plot-level rice model was found. This is a limit of the search, which was short, not proof that none exists.
- Several of the scale-mismatch sources are [S] only. The arXiv, Bihar, Porwollik and Stellenbosch items should be opened before being cited in the project's report.
