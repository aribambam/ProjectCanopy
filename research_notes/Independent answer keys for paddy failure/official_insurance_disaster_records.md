# Official, insurance and disaster records as an independent answer key for paddy failure in Muda (Kedah/Perlis), seasons 2024 to 2026

Research date: 3 November 2026. Evidence tags used throughout:
- **[V]** I downloaded or opened the primary document and read the figure myself.
- **[N]** I opened a news report that quotes an official. This is the primary public record for that event, but it is secondary to the agency's own count.
- **[S]** Search-result summary only. I could not open the page, so check it before relying on it.
- **[I]** My inference or calculation.

Access limits that affect these notes:
- The live MADA site (mada.gov.my) could not be read with my tools. It gave a certificate-chain error or a refused connection.
- A request that skipped certificate checking was blocked by the permission system, and I did not work around it. The Internet Archive route was also unavailable.
- Every MADA-site item below is therefore [S] and should be opened in a normal browser.
- Berita Harian, MDPI and DOAJ pages returned 403. USDA IPAD returned 503.

## Objective summary: which records exist, what do they cover, and can a student get them?

### Takeaway
No public record gives plot-level or 10 km-block-level failure for 2024 to 2026. Two records are usable at coarse scale:
1. A dated flood and drought event list built from public statements, with hectares by MADA wilayah for at least one season.
2. The Department of Agriculture (DOA) crop-cut survey, which publishes yield with error bars for each MADA wilayah, but only up to the 2021 off-season on the public page I checked.

The best free next step is to ask DOA, not MADA, for the 2023/24 to 2025 survey tables.

### Cited Findings

| Candidate | Exists? | Finest public scale | Seasons public now | Student access | Independent of Sentinel? | Tag |
|---|---|---|---|---|---|---|
| [DOA Paddy Production Survey, main 2020/21](https://www.doa.gov.my/doa/resources/aktiviti_sumber/sumber_awam/penerbitan/statistik_tanaman/laporan_penyiasatan_padi_musim_utama_2020_2021.pdf) and [off-season 2021](https://www.doa.gov.my/doa/resources/aktiviti_sumber/sumber_awam/penerbitan/statistik_tanaman/laporan_penyiasatan_padi_luar_musim_2021.pdf) | Yes | MADA Wilayah I to IV, and districts | Latest found is off-season 2021 | Free PDF. Newer years would need a request to DOA | Yes, 5 m x 4 m crop cuts | V |
| [DOA Booklet Statistik Tanaman 2025](https://www.doa.gov.my/doa/resources/aktiviti_sumber/sumber_awam/penerbitan/statistik_tanaman/booklet_statistik_tanaman_2025_v3.pdf) | Yes | MADA as one unit, and state | Annual to 2024 | Free PDF | Yes | V |
| [KPKM Agrofood Statistics 2024](https://storage.data.gov.my/agriculture/pub/agrofood_2024.pdf) | Yes | MADA as one unit, and state. Season split only for all granaries together | Annual to 2024 | Free PDF | Yes | V |
| [OpenDOSM crops_state](https://open.dosm.gov.my/data-catalogue/crops_state) | Yes | State, annual | 2014 to 2024 | [Free CSV](https://storage.data.gov.my/agriculture/crops_state.csv) | Yes | V |
| [OpenDOSM crops by district](https://open.dosm.gov.my/data-catalogue/crops_district_production) | Yes, but no paddy rows | District | 2017 only | Free CSV | Not applicable | V |
| [STTP takaful](https://www.malaymail.com/news/malaysia/2026/03/08/rm246m-paid-to-10726-paddy-farmers-under-sttp-since-2024-says-agrobank-group-ceo/211803) claims | Scheme exists. No public claims table found | National totals and ceremony figures | Since September 2024 | Not public. Run by a lender's subsidiary | Yes, but partial take-up | N |
| [TBTP disaster fund payouts](https://berita.rtm.gov.my/?p=103903) | Yes, in press statements | Wilayah, one event found | Aug/Sep 2023 event, reported June 2024 | Free news | Yes | N |
| Flood and drought event statements (see event table below) | Yes | Wilayah, sometimes village or river | Sept 2024 to Oct 2026 | Free news | Yes | N |
| [DOSM flood impact report 2025](https://storage.dosm.gov.my/floods/flood_impact_2025.pdf) | Yes | National agriculture loss. State losses are all-sector | 2024, 2025 | Free PDF | Yes | V |
| [FAO GIEWS Malaysia](https://cb.apps.fao.org/country.jsp?code=MYS), [USDA GAIN](https://agriexchange.apeda.gov.in/MarketReport/1024506052026427115524148.pdf) | Yes | National | Current | Free | Yes | V |

### Inferences
- [I] Ranked by value for the project:
  1. Hectares by wilayah in the event list, for a contrast test within a season.
  2. DOA survey wilayah yields, if newer tables can be obtained. The two public seasons could also be used for a backtest outside the 2024 to 2026 window.
  3. MADA annual yield, for a sanity check only.
  4. National sources, for context only.

### Gaps
- I could not confirm whether DOA holds a public wilayah table for any season after off-season 2021.

## Paddy yield, production and area statistics (DOSM, DOA, KPKM, data.gov.my)

### Takeaway
Official statistics reach 2024 only, with nothing yet for 2025 or 2026 in the files I opened. Muda appears as a single annual unit in those recent files. Wilayah-level and district-level yields exist only in the DOA survey reports, the latest public one being off-season 2021.

### Cited Findings
- [V] OpenDOSM state file: paddy for Kedah and Perlis runs 2014 to 2024, with one row per year and no season field. 2024 values are Kedah 213,556 ha and 777,021 t, and Perlis 56,899 ha and 246,440 t — [crops_state.csv](https://storage.data.gov.my/agriculture/crops_state.csv).
- [S] The catalogue entry lists the last update as 11 October 2026 and the next as 31 December 2026 — [OpenDOSM](https://open.dosm.gov.my/data-catalogue/crops_state?visual=production).
- [V] The OpenDOSM district tables are a trap. The page text lists paddy among the crops, but the CSVs hold only 2017 and contain zero paddy rows. Crop types in the area file are cash crops, fruit, herbs, industrial crops, spices and vegetables — [district production page](https://open.dosm.gov.my/data-catalogue/crops_district_production); [area CSV](https://storage.data.gov.my/agriculture/crops_district_area.csv); [production CSV](https://storage.data.gov.my/agriculture/crops_district_production.csv).
- [V] MADA annual figures, 2024: planted 200,194 ha, production 790,658 t, harvested 199,023 ha, yield 3,949 kg/ha — [DOA Booklet 2025, Tables A8, A9, A18](https://www.doa.gov.my/doa/resources/aktiviti_sumber/sumber_awam/penerbitan/statistik_tanaman/booklet_statistik_tanaman_2025_v3.pdf).
- [V] MADA yield series in kg/ha: 2019 4,933; 2020 4,833; 2021 4,192; 2022 4,240; 2023 3,878; 2024 3,949 — [KPKM Agrofood 2024, Table 2.1.9](https://storage.data.gov.my/agriculture/pub/agrofood_2024.pdf). That booklet was published in November 2025.
- [V] State yield in kg/ha, 2024: Kedah 3,638 and Perlis 4,331 — [KPKM Agrofood 2024, Table 2.1.13](https://storage.data.gov.my/agriculture/pub/agrofood_2024.pdf).
- [V] Season tables in the Agrofood booklet (2.1.5 to 2.1.8) split main and off-season only for all granaries combined. MADA has no season split there. A text search found the MADA name in the yield table and the abbreviations list, while the production tables also list it by annual year — [KPKM Agrofood 2024](https://storage.data.gov.my/agriculture/pub/agrofood_2024.pdf).
- [V] DOA survey method: a stratified multi-stage design that ends in a 5 m x 4 m test plot, with lots drawn from cadastral sheets. Estimates are issued at district, state and granary level — [DOA survey, main 2020/21, sections 1 and 4.2](https://www.doa.gov.my/doa/resources/aktiviti_sumber/sumber_awam/penerbitan/statistik_tanaman/laporan_penyiasatan_padi_musim_utama_2020_2021.pdf).
- [V] DOA survey sample in MADA: 675 lots analysed in main season 2020/21 — [same report](https://www.doa.gov.my/doa/resources/aktiviti_sumber/sumber_awam/penerbitan/statistik_tanaman/laporan_penyiasatan_padi_musim_utama_2020_2021.pdf).
- [V] DOA survey wilayah results, cleaned yield in kg/ha with relative standard error (Table B12 of the main-season report; equivalent table in the off-season report):

| Unit | Main 2020/21 | RSE % | Off-season 2021 | RSE % |
|---|---|---|---|---|
| MADA | 3,921 | 0.8 | 4,462 | 0.6 |
| Wilayah I | 4,039 | 1.0 | 4,498 | 0.7 |
| Wilayah II | 4,153 | 1.5 | 4,420 | 1.3 |
| Wilayah III | 3,289 | 2.1 | 4,317 | 1.5 |
| Wilayah IV | 4,115 | 1.4 | 4,630 | 1.0 |

  Sources: [main 2020/21](https://www.doa.gov.my/doa/resources/aktiviti_sumber/sumber_awam/penerbitan/statistik_tanaman/laporan_penyiasatan_padi_musim_utama_2020_2021.pdf); [off-season 2021](https://www.doa.gov.my/doa/resources/aktiviti_sumber/sumber_awam/penerbitan/statistik_tanaman/laporan_penyiasatan_padi_luar_musim_2021.pdf).
- [V] The same report records yield-affecting factors at sample locations. For MADA in main 2020/21, out of 675 samples: drought 109 (16.1%), flood 7 (1.0%), weeds 354 (52.4%), lodging 60 (8.9%). It also has a MADA season series for 2011 to 2021, with main and off-season yield — [Appendix 52 and the MADA time-series appendix](https://www.doa.gov.my/doa/resources/aktiviti_sumber/sumber_awam/penerbitan/statistik_tanaman/laporan_penyiasatan_padi_musim_utama_2020_2021.pdf).
- [V] The DOA statistics index lists only those two survey reports. Six filenames I tried for 2021/22 to 2024 all returned 404 — [DOA Laporan Statistik Tanaman](https://www.doa.gov.my/index.php/pages/view/622?mid=239).
- [S] An older DOA archive also holds [booklet 2024](https://www.doa.gov.my/doa/resources/aktiviti_sumber/arkib/statistik_tanaman/2024/booklet_statistik_tanaman_2024.pdf). I did not enumerate the archive pages for survey reports.
- [V] Totals conflict for 2024. DOA says national paddy was 2.06 million t, down 5.3%, at 3.55 t/ha — [DOA Booklet 2025, foreword](https://www.doa.gov.my/doa/resources/aktiviti_sumber/sumber_awam/penerbitan/statistik_tanaman/booklet_statistik_tanaman_2025_v3.pdf). GIEWS gave about 2.2 million t, 8% below average — [GIEWS archive, 20 Nov 2024](https://cb.apps.fao.org/country/MYS/pdf_archive/MYS_Archive.pdf).
- [S] The [Agricultural Census 2024 interim paddy report](https://storage.dosm.gov.my/census/census_agri_2023_paddy.pdf) uses reference year 2023. The PDF is scanned images (410 pages), so I did not read its tables.
- [S] DOSM [MyAgriStats 2024](https://www.dosm.gov.my/portal-main/release-content/myagristats-2024) exists, but I did not open it.
- [S] A third-party [state-year dataset for 2017 to 2024](https://data.mendeley.com/datasets/zzwvk2fzkk/2) is derived from the same statistics, so it adds no new key.

### Inferences
- [I] DOA's annual year is main season plus the following off-season. Check for 2021: main 394,731 t (100,671 ha at 3,921 kg/ha) plus off-season 100,676 ha at 4,462 kg/ha gives about 449,216 t, which sums to 843,947 t, exactly the MADA 2021 figure in Table A7.
- [I] Therefore "2024" should be Musim 2/2023 plus Musim 1/2024. If so, only one season in the project window (1/2024) has an official MADA number today, and it is blended with a season outside the window.
- [I] Based on last year's timing (November 2025 publications), 2025 data may appear around late 2026 and 2026 data around late 2027. Check before submission.
- [I] State figures are poor proxies for Muda. MADA is about 74% of Kedah plus Perlis planted area in 2024 (200,194 of 270,455 ha).
- [I] Official planted minus harvested area does not measure failure. The gap was 241 ha (2020), 343 ha (2021), 0 (2022), 0 (2023) and 1,171 ha (2024). Yet 3,276.4 ha were reported damaged in Aug/Sep 2023, and 5,915.53 ha affected at the Sept 2024 peak. Do not use this difference as a label.
- [I] Press yields are not comparable with DOA yields. Press figures near 5 t/ha resemble DOA's wet yield (5,033 kg/ha MADA, main 2020/21), not its cleaned yield (3,921 kg/ha). Do not mix the two series.
- [I] Perlis planted area jumps from 51,598 ha (2020) to 60,478 ha (2021), which looks like a definition change rather than real expansion. Treat Perlis trends across 2020/21 with care.

### Gaps
- No public mukim-level or locality-level paddy yield was found for Kedah or Perlis. A [Kelantan jajahan-level file](https://archive.data.gov.my/data/dataset/statistik-keluasan-dan-penghasilan-tanaman-padi-mengikut-jajahan-di-negeri-kelantan/resource/5bbf08da-e963-4a4f-bcd4-8198684240f1) exists, but I found no Kedah equivalent.
- Whether DOA would release newer survey tables on request is untested.
- No public boundary layer for the four wilayah was found. Matching wilayah to blocks needs one.

## Published MADA statistics (public-document-only, and flagged against the no-MADA rule)

### Takeaway
MADA figures do reach the public through press conferences and statements, sometimes split by wilayah, but I found no public MADA table of season yield by wilayah for 2024 to 2026. Quoting public statements needs no agreement or cooperation. **Flag: these are public-document-only sources. They become a real dependency if the project asks MADA for tables, locality lists or wilayah boundary files.**

### Cited Findings
- [S] MADA's site lists a [Statistic of Paddy Plant Area page](http://www.mada.gov.my/?page_id=14059&lang=en), and a [site map](http://www.mada.gov.my/?page_id=22814&lang=en) lists a "Rice Yield Average" item. I could not open either.
- [S] A [MADA Paddy Industry page](https://mada.gov.my/?lang=en&page=3&page_id=3683) reportedly shows 2019 to 2020 yields by variety, season and scheme. Another [MADA page](https://mada.gov.my/?page=2&page_id=13757) gives whole-area gross yield of 6.194 t/ha in 2016 against 5.725 t/ha in 2015. Neither was opened.
- [S] A [2023 MADA media statement](https://www.mada.gov.my/dist/doc/kenyataan-media/PESAWAH-MADA-CEKAL-TEMPUH-CABARAN-IKLIM.pdf) says 2,724 ha were affected by soil cracking in 2022. MADA therefore publishes statements as PDFs under that path.
- [N] Press figure for Musim 1/2024: 5.11 t/ha against 4.86 t/ha a year earlier. It rests on only 84.1 ha harvested, 0.3% of the area, so it is an early reading — [The Star, 24 Aug 2024](https://thestar.com.my/news/nation/2024/08/24/rice-yields-up-despite-hot-weather).
- [S] Press figure for 2025: an average of 5.09 t/ha, with a 2026 target of 6.1 t/ha — [Kosmo, 8 Mar 2026](https://www.kosmo.com.my/2026/03/08/paras-empangan-di-kedah-menyusut-akibat-kemarau/).
- [N] MADA's expected yield for Musim 1/2026 was about 4 t/ha, and it listed past dry-seeded seasons (2.3 t/ha in 1987; 5.98 t/ha in 2017; 5.96 t/ha in 2020) — [Utusan, 2 Apr 2026](https://www.utusan.com.my/nasional/2026/04/mada-laksana-kaedah-tanam-padi-tabur-kering/).
- [N] MADA statements carried by the press give planting progress and dam levels, and sometimes rainfall by wilayah, but not outcomes by wilayah — [Utusan, 11 Jun 2026](https://www.utusan.com.my/nasional/2026/06/aktiviti-tanaman-padi-masih-perlahan-bawah-30-peratus/); [Bernama, 19 Jun 2026](https://bernama.com/en/news.php?id=2570449).
- [V] The DOA survey's wilayah table is a federal publication, so it gives wilayah yields without going through MADA. The report's acknowledgements do name MADA among contributing agencies — [DOA survey](https://www.doa.gov.my/doa/resources/aktiviti_sumber/sumber_awam/penerbitan/statistik_tanaman/laporan_penyiasatan_padi_musim_utama_2020_2021.pdf).

### Inferences
- [I] Dependency assessment: reading public press statements is not an operational dependency, since nothing breaks if MADA stops cooperating. The numbers do still originate with MADA, so this is a provenance dependency that should be disclosed. Whether that fits the rule is a judgement for the student and supervisor. The rule as stated covers surveys and parcel data.
- [I] Prefer DOA where it offers the same information, because it avoids the question altogether.

### Gaps
- MADA annual reports (laporan tahunan): I found none publicly, but the site was unreadable, so this is not proof of absence.
- Season 2/2025 yield and any final 1/2026 yield were not found. A search summary said 72.1% of 2/2025 was harvested and that output was not affected because the drought came late, but I could not trace this to a specific article.

## Crop insurance and takaful (STTP)

### Takeaway
STTP exists and pays by crop age, but only national totals and ceremony-level figures are public. I found no claims table by area and season. Its data sits with a subsidiary of Agrobank, a lender, so getting it would be gated and may conflict with the project's exclusion of lender data.

### Cited Findings
- [N] Launched September 2024, it covers floods, drought, pests and disease. Payout per hectare per season by crop age: 1 to 50 days RM1,500; 51 to 75 days RM2,250; over 75 days RM3,000 — [Utusan, 9 Dec 2024](https://www.utusan.com.my/nasional/2024/12/pesawah-digesa-daftar-segera-skim-takaful-tanaman-padi/).
- [N] Farmers pay no premium, RM50 million was allocated for the first year, and unlike TBTP there is no 3-hectare cap. About 10,000 of about 50,000 MADA farmers had signed up by December 2024 — [NST, 9 Dec 2024](https://nst.com.my/amp/news/nation/2024/12/1145911/16000-hectares-mada-padi-fields-affected-recent-floods).
- [N] National payouts to 7 March 2026: 10,726 farmers, RM24.6 million. Four farmers from Kedah and six from Perlis received over RM507,000 at a ceremony, and the article gives no full state split — [Malay Mail, 8 Mar 2026](https://www.malaymail.com/news/malaysia/2026/03/08/rm246m-paid-to-10726-paddy-farmers-under-sttp-since-2024-says-agrobank-group-ceo/211803); [Bernama](https://www.bernama.com/en/news.php?id=2531616).
- [N] 18,595 Kedah farmers were still unregistered in March 2026 — [Kosmo, 9 Mar 2026](https://www.kosmo.com.my/?p=913495).
- [N] STTP is managed by Agro Captive Takaful Ltd, an Agrobank subsidiary, and eligibility requires registration under the federal fertiliser scheme. Perlis had 860 eligible farmers identified, under verification — [The Sun, undated, Perlis assembly answer](https://thesun.my/malaysia-news/news-malaysia-news-perlis-floods-rm780k-compensation-paid-to-padi-farmers-eb14624660/).
- [N] A payout ceremony example outside the study area: 62 farmers in Sri Aman received RM48,363 — [Kosmo, 13 Apr 2026](https://www.kosmo.com.my/?p=930711).
- [S] KADA expected to pay over RM2.2 million in claims — [Berita Harian, Dec 2025](https://www.bharian.com.my/amp/berita/nasional/2025/12/1484965/bhplus). The page returned 403, so the figure is unverified.

### Inferences
- [I] Even if obtained, claims would be a biased key. They reflect registration, not just damage, and a low early take-up means a zero claim does not mean a healthy crop. Claims could rise over time simply because enrolment rises.
- [I] Asking Agrobank or its subsidiary for records looks like the same channel the project ruled out for lender data. I treat this as out of scope unless the student and supervisor decide otherwise.

### Gaps
- No public STTP claim data by wilayah, PPK or season was found.
- The claim assessment procedure (who inspects, and what evidence is needed) was not found.
- Parliamentary and state assembly answers may hold state splits, as the Perlis answer did. One search found no federal Hansard figure, so this is not exhausted.

## Disaster and damage records: can a coarse event list be built?

### Takeaway
Yes. A student can build a dated list from public statements, with places and hectares. The table below has nine entries, of which seven are distinct events inside the 2024 to 2026 window. Only some give numbers by wilayah, and the November 2025 flood is the cleanest. "Affected" is not the same as "failed", and no official JPS or NADMA paddy damage table was found.

### Cited Findings

Event list. Season labels are mine unless the source gives them.

| Date | Event | Place | Size | Crop stage or season | Source and tag |
|---|---|---|---|---|---|
| Aug/Sep 2023 (before window) | Flood | Muda; payouts by wilayah: I RM59,544 and 35 farmers; II RM705,912 and 566; III RM1.8m and 1,156; IV RM715,415 and 789 | 3,276.4 ha, RM3.28m, 2,546 farmers | Likely 1/2023 | [RTM, 27 Jun 2024](https://berita.rtm.gov.my/?p=103903) [N] |
| Early 2024 | Heat and drought | Kedah, including Pendang Selatan | Farmer leader estimate RM700,000. MADA expected no significant yield change | Between 2/2023 and 1/2024. 1/2024 started 17 Apr | [The Star, 24 Aug 2024](https://thestar.com.my/news/nation/2024/08/24/rice-yields-up-despite-hot-weather) [N] |
| Peak 21 Sep 2024 | Flood | Kedah and Perlis; Pendang hardest hit; 7 Kedah districts | 5,915.53 ha, 2,928 farmers, about RM40m preliminary | Mostly near harvest (1/2024) | [NST, 30 Sep 2024](https://nst.com.my/amp/news/nation/2024/09/1112835/over-2900-farmers-affected-floods-kedah-perlis); [NST, 25 Sep 2024](https://www.nst.com.my/amp/news/nation/2024/09/1110667/floods-30000-tonnes-padi-worth-over-rm50mil-wiped-out%C2%A0) [N] |
| 28 Nov 2024 onward | Flood | Kedah and Perlis, no wilayah split found | About 16,000 ha | Early 2/2024, some planted | [NST, 9 Dec 2024](https://nst.com.my/amp/news/nation/2024/12/1145911/16000-hectares-mada-padi-fields-affected-recent-floods) [N] |
| Sept to Dec, likely 2024 | Flood aid | Perlis | 2,639.53 ha, RM780,146.28 under TBTP | Year inferred | [The Sun, assembly answer](https://thesun.my/malaysia-news/news-malaysia-news-perlis-floods-rm780k-compensation-paid-to-padi-farmers-eb14624660/) [N, I] |
| Reported 6 Oct 2025 | Flood | Wilayah III Pendang; Kg Permatang Limau; Sg Padang Kerbau and others | About 624 ha, about RM4.6m | Ready to harvest (likely 1/2025) | [Utusan, 6 Oct 2025](https://www.utusan.com.my/nasional/2025/10/624-hektar-padi-wilayah-iii-mada-tenggelam-banjir-rugi-lebih-rm4-juta/) [N] |
| From 23 Nov 2025 | Flood | Wilayah I Perlis 5,721 ha; II Jitra 5,648; III Pendang 271; IV Kota Sarang Semut 16.74 | 11,657 ha, nearly RM20m, over 5,500 farmers | 2/2025, mostly 7 to 45 days old | [Sinar Harian, 11 Dec 2025](https://www.sinarharian.com.my/ampArticle/760177); [Kosmo, 9 Mar 2026](https://www.kosmo.com.my/?p=913495) [N] |
| Feb to Jun 2026 | Drought and water shortage | All Muda. Muda dam 11.52% on 2 Apr; rain 56 mm against a 225 mm 20-year average | Whole-area shift to dry seeding announced, then dropped 16 Apr. Planting 12.5% on 3 Jun, 28.8% on 10 Jun, 49.3% about 18 Jun | 1/2026, heavily delayed | [Utusan, 2 Apr](https://www.utusan.com.my/nasional/2026/04/mada-laksana-kaedah-tanam-padi-tabur-kering/); [Utusan, 16 Apr](https://www.utusan.com.my/nasional/2026/04/tabur-kering-tidak-relevan-mada-saran-pesawah-optimum-penggunaan-air-hujan/); [Bernama, 4 Jun](https://www.bernama.com/en/news.php?id=2564589); [Utusan, 11 Jun](https://www.utusan.com.my/nasional/2026/06/aktiviti-tanaman-padi-masih-perlahan-bawah-30-peratus/); [Bernama, 19 Jun](https://bernama.com/en/news.php?id=2570449) [N] |
| Reported 30 Oct 2026 | Flood | Region 3 Pendang; Phase One areas in Yan | 5 to 10% of MADA fields, per a farmer group and not an official count | End of 1/2026 and new seeding of 2/2026 | [NST, 30 Oct 2026](https://www.nst.com.my/amp/news/regional/2026/10/1566796/floods-damage-unharvested-padi-newly-seeded-fields-kedah) [N] |

Supporting records:
- [N] TBTP pays and caps by farmer. For the September 2024 floods, 4,233 MADA farmers received RM1,000 each, totalling RM4.23m — [NST, 9 Dec 2024](https://nst.com.my/amp/news/nation/2024/12/1145911/16000-hectares-mada-padi-fields-affected-recent-floods).
- [S] TBTP rates: RM1,800/ha for 71 to 120 days and RM876/ha for 1 to 70 days, up to 3 ha — [NST, Sept 2024](https://www.nst.com.my/amp/news/nation/2024/09/1110437/floods-submerge-nearly-6000ha-padi-fields-kedah-perlis). Not opened.
- [N] Areas outside MADA but in Kedah have separate records. LPP reported 1,260 ha, 64 Farmers' Units and 853 farmers in September 2024 — [NST, 25 Sep 2024](https://www.nst.com.my/amp/news/nation/2024/09/1110667/floods-30000-tonnes-padi-worth-over-rm50mil-wiped-out%C2%A0).
- [N] National context: about 23,548 ha of padi damaged by floods as of November 2024, equal to 83,408 t — [The Star, 6 Jan 2025](https://thestar.com.my/news/nation/2025/01/06/padi-production-under-threat).
- [V] DOSM special report: national agriculture flood losses of RM185.2m in 2024 and RM52.6m in 2025, with agriculture data from government agencies. State totals are not agriculture-specific — [DOSM 2025 report](https://storage.dosm.gov.my/floods/flood_impact_2025.pdf). The [2024 report](https://storage.dosm.gov.my/floods/flood_impact_2024.pdf) has district flood narratives, including Kota Setar and its rivers. I did not extract a paddy table from it.
- [S] Dam and schedule records continue: Musim 2/2026 scheduled for 99,489 ha with storage at 35.76%, and advice to rely on rain — [Berita Harian, Sept 2026](https://www.bharian.com.my/amp/berita/nasional/2026/09/1637632/takungan-air-di-3-empangan-mada-terhad-penanaman-padu-bergantung). This page returned 403.

Conflicts and quality problems seen:
- MADA and farmer accounts disagree on the 2024 drought. MADA expected no significant yield change — [The Star](https://thestar.com.my/news/nation/2024/08/24/rice-yields-up-despite-hot-weather). A Kedah farmer estimated about 40% income loss — [Asia News Network](https://asianews.network/malaysias-padi-farmers-losing-half-their-income-due-to-hot-spell/) [S].
- One NST article describes the September 2024 crop as both ready for harvest and early in the season — [NST, 30 Sep 2024](https://nst.com.my/amp/news/nation/2024/09/1112835/over-2900-farmers-affected-floods-kedah-perlis).
- The November 2025 farmer count is 5,500 in Sinar and 5,550 in Kosmo — [Sinar](https://www.sinarharian.com.my/ampArticle/760177); [Kosmo](https://www.kosmo.com.my/?p=913495).
- Dam figures within one Utusan article do not reconcile — [Utusan, 16 Apr 2026](https://www.utusan.com.my/nasional/2026/04/tabur-kering-tidak-relevan-mada-saran-pesawah-optimum-penggunaan-air-hujan/).

### Inferences
- [I] November 2025 wilayah shares, using 2021 planted areas from the DOA report: Wilayah I about 28.5%, II about 17.3%, III about 1.2%, IV about 0.07%. The four parts sum to 11,656.74 ha, matching the headline. This gives a clear, pre-registrable test: did season 2/2025 radar flags rank I > II > III > IV?
- [I] Share of Muda (100,641 ha) by event: Sept 2024 about 5.9%; Nov/Dec 2024 about 15.9%; Nov 2025 about 11.6%. Early-season events may be re-sown, so "affected" can overstate season failure. Near-harvest events are closer to true loss. Record crop stage as a field in the list.
- [I] Records with RM value calculated from hectares and assumed yield (for example, 5 t/ha in the Oct 2025 and Sept 2024 reports) add no information beyond the hectares.
- [I] Drought events are mostly whole-area, so they test time, not place. Flood events have spatial contrast. Their reliable places are wilayah names, PPK names, villages and rivers, which would need manual geocoding.
- [I] Sept 2024 is the most useful event for the "failure" meaning, because the crop was close to harvest. It lacks a published wilayah split in what I read, beyond Pendang being the worst hit.

### Gaps
- No JPS Laporan Banjir Tahunan or NADMA report with paddy damage for 2024 to 2026 was found. [ReliefWeb](https://reliefweb.int/disaster/fl-2024-000218-mys) holds humanitarian updates, which I did not check for paddy data.
- No official final damage census (after the "impact survey" MADA mentioned) was found for any event.
- A wilayah split for the Nov/Dec 2024 flood and the 2026 drought was not found. It may exist in Malay press I did not reach.

## International sources (GIEWS, FAOSTAT, USDA, AMIS, GEOGLAM)

### Takeaway
These are national context only and cannot serve as a key. They are useful to confirm which years were bad, not where.

### Cited Findings
- [V] GIEWS brief archive: Kedah or Perlis appear only once, in the 3 November 2014 brief. Nothing from 2024 to 2025 names either state — [GIEWS archive](https://cb.apps.fao.org/country/MYS/pdf_archive/MYS_Archive.pdf).
- [V] GIEWS wording by season:
  - 2024 output at 2.2 million t, 8% below average, linked to El Nino dry weather (20 Nov 2024 brief).
  - Late-2024 floods hindered main-crop planting, with 2025 estimated at 2.2 million t (27 Nov 2025 brief).
  - Same source: [GIEWS archive](https://cb.apps.fao.org/country/MYS/pdf_archive/MYS_Archive.pdf).
- [N] Latest GIEWS brief (9 July 2026): 2026 output forecast at 2.1 million t, 4.5% below the five-year average, citing dry weather and floods. El Nino is expected to strengthen in the second half of 2026 — [GIEWS Malaysia](https://cb.apps.fao.org/country.jsp?code=MYS). I read this through a page summary tool, not the raw text.
- [V] USDA report MY2026-0005 (23 April 2026): production in MY2025/26 at 1.60 million t. Kedah had prolonged hot and dry conditions early in the year. Pedu and Muda dams are named. No sub-national numbers — [USDA GAIN mirror on APEDA](https://agriexchange.apeda.gov.in/MarketReport/1024506052026427115524148.pdf). The official landing page series is [FAS](https://fas.usda.gov/data/malaysia-grain-and-feed-annual-7), which I did not open.
- [V] The USDA text is internally awkward: it says the estimate is lower than previously forecast, and also that production is higher than the prior year on better yields — [same report](https://agriexchange.apeda.gov.in/MarketReport/1024506052026427115524148.pdf).
- [S] AMIS: FAO documents list G20 members plus invited countries, and Malaysia is not among them. The wording came from a search summary of one of two FAO papers, and I did not open either to confirm which — [FAO paper 1](https://www.fao.org/docrep/meeting/025/md431E.pdf); [FAO paper 2](https://www.fao.org/docrep/meeting/023/mc144e.pdf). I did not find a current official roster.
- [S] GEOGLAM Crop Monitor issues exist, including August 2026, but I found no Malaysia-specific rice assessment — [Crop Monitor reference](https://opsaa.iica.int/en/resource-2979-global-crop-monitor-no-46-august-2026).

### Inferences
- [I] USDA uses milled rice and GIEWS paddy, so their numbers cannot be compared directly.
- [I] FAOSTAT is used as a national comparison in the literature (Ginting et al., below), so I treat it as national annual. I did not open it.

### Gaps
- USDA IPAD country summary returned 503 and could not be checked.
- FAOSTAT was not opened.

## How has the literature used such records? What scale of match was achieved?

### Takeaway
I found no paper validating satellite rice yield or failure in Muda against official or MADA records. Elsewhere, official records are matched at district or province level, sometimes municipality, and none supports plot-level validation. That is an honest limit to state in the report, based on a limited search.

### Cited Findings
- [V] Ginting et al. 2024 (preprint): Sentinel-1 and Sentinel-2 rice maps for Southeast Asia, compared with statistics at district and province level. Malaysia's paddy parcel area is R² 0.94 and harvested area 0.84 in Table 5, while the text says 0.97. This validates area, not yield — [ESSD preprint](https://essd.copernicus.org/preprints/essd-2024-90/essd-2024-90.pdf).
- [V, repository abstract only] Arumugam et al. 2021, India: yields downscaled from district reports using MODIS LAI. Out-of-sample district r = 0.85, MAE 0.15 t/ha. Out-of-sample years r = 0.84 (2016) and 0.77 (2017). Uses block-level yields as independent validation — [TIB record](https://oa.tib.eu/renate/items/4af1f33f-1496-456d-bf7b-48097355c9af).
- [S] Setiyono et al. 2018, Vietnam Red River Delta: Sentinel-1 and MODIS with the ORYZA model replicate official yield with RMSE 0.30 and 0.46 t/ha for two 2016 seasons, with district aggregation reported as reliable — [DOAJ record](https://doaj.org/article/ee2e5c32524847e1844c04bf33304e09). Page returned 403, so this is from a search summary.
- [V] Raviz et al. (IRRI, PCIC, PhilRice): a satellite index insurance simulation for 2023 to 2024 in six Philippine municipalities. It reports validation as "RMSE of 86% and 89%", which looks mislabelled and should not be quoted without checking — [CGSpace PDF](https://cgspace.cgiar.org/server/api/core/bitstreams/a9efa39b-af1d-4898-927a-bccdd57bc5c8/content).
- [S] Malaysian yield work near but not on the Muda satellite question:
  - Selangor, Landsat-8 and RADARSAT-2 regression against reported yield — [ACRS 2020](https://acrs-aars.org/proceeding/ACRS2020/5swtcj.docx).
  - Sungai Besar, Landsat TM, NDVI r = 0.85 — [ACRS 1994](https://acrs-aars.org/proceeding/ACRS1994/Papers/AGS94-3.htm).
  - Kedah UAV growth-stage study, not a yield key — [Karim and Pradhan 2023](https://opus.lib.uts.edu.au/handle/10453/177792).
  - Kedah site, remote sensing with resistivity, 2003 — [EAGE](https://www.earthdoc.org/content/papers/10.3997/2214-4609.201414525).
- [S] Crop-model studies for Muda use yield records, but not satellite validation — [DSSAT study](https://www.ripublication.com/ijaes17/ijaesv12n8_05.pdf).
- [S] RIICE insurance materials claim radar use for claims, and I found no independent evaluation against official district damage records. This is mostly project and promotional material — [GIZ](https://giz.de/en/worldwide/52991.html).

### Inferences
- [I] A defensible claim for this project is "agreement at wilayah or season scale", not "plot accuracy validated by official records". Plot-level claims need ground observations, which official records do not give.
- [I] A Muda validation against the DOA survey would appear to be new, subject to the search limit below.

### Gaps
- Scopus and Google Scholar were not searched directly, so a Muda paper could exist. Treat "none found" as a limit of this search.

## Effective sample size

### Takeaway
Official and event records can support a descriptive agreement check and a small pre-stated rank test, not a claim of statistical validation. True independent units are events and seasons, numbering about 5 to 9, not the plot count or wilayah-season cells.

### Cited Findings
- [V] Muda is split into four wilayah in the DOA tables, and DOA reports them as units with RSE — [DOA survey](https://www.doa.gov.my/doa/resources/aktiviti_sumber/sumber_awam/penerbitan/statistik_tanaman/laporan_penyiasatan_padi_musim_utama_2020_2021.pdf).
- [V] The KPKM booklet lists MADA with 27 in a table of farmers' organisations and about 53,000 members, so 27 PPK is the likely next level down. I did not read the table header closely, and I found no outcome data at that level — [KPKM Agrofood 2024](https://storage.data.gov.my/agriculture/pub/agrofood_2024.pdf).
- [N] Season calendar: 1/2024 began 17 April, and 2/2025 crops were young in November 2025, so Musim 1 is roughly off-season and Musim 2 roughly main season — [The Star](https://thestar.com.my/news/nation/2024/08/24/rice-yields-up-despite-hot-weather); [Sinar Harian](https://www.sinarharian.com.my/ampArticle/760177).

### Inferences
All counts below are [I]. The r values are standard two-sided 5% critical values for Pearson correlation, from my own knowledge.

| Unit | Possible N, 2024 to 2026 | Available today | What it can test |
|---|---|---|---|
| Country-year | 3 | 2 to 3 | Nothing |
| State-year (Kedah, Perlis) | 6 | 2 (2024 only) | Nothing. n=6 would need r about 0.81 |
| MADA-year | 3 | 1 (2024) | Nothing inside the window |
| MADA-year, backfilled 2017 to 2024 | 8 | 8, if radar scoring extends back | Weak trend check. Needs r about 0.71 |
| Wilayah-season | 20 (1/2024 to 1/2026), 24 with 2/2026 | 0 yield cells in the window. 8 cells exist for 2020/21 and 2021 | n=20 would need r about 0.44, but cells share weather, so real N is lower |
| Season cluster | 5 to 6 | 5 complete | A perfect sign test on 5 seasons gives two-sided p = 0.0625 |
| Single-season wilayah rank (Nov 2025) | 4 | 4 | A perfect order gives one-sided p about 0.042 (1/24), and it cannot reach two-sided 0.05 |
| Flood and drought events | About 9 listed, about 7 in the window with usable dates | About 7 | Descriptive hit-rate only |

- Practical reading: run the November 2025 rank test and report it as one check that could have failed. Add Oct 2025 (Wilayah III) and Sept 2024 (Pendang) as dated hit checks.
- Fix the expected direction and thresholds before looking at results. With so few units, trying several thresholds would make any match meaningless.
- Plots cannot be scored against these records. A 10 km block can be matched only via geocoded places or a wilayah layer, and the match will be loose.
- Worthwhile backtest: the two public DOA seasons give 8 crop-cut wilayah cells with RSE, and the Wilayah III low in main 2020/21 (3,289 kg/ha against 4,039 to 4,153) is a real contrast. It is outside the window and requires scoring those seasons.

### Gaps
- Whether the project's radar scoring can extend to 2017 to 2021 or to 2/2023 is for the project to check. I did not access project data.
- Spatial autocorrelation between wilayah was not estimated.
