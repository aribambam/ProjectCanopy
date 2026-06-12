# Sentinel-1 SAR Feature Set (per plot, per season)

## Why radar

Sentinel-2 optical/NDVI is blinded by Malaysia's near-permanent equatorial cloud —
in practice ~1 usable scene/month, with 6–8 week monsoon gaps. Sentinel-1 is C-band
radar: it measures microwave backscatter, passes through cloud, works day/night, and
guarantees an observation every pass. Same 10 m pixels, free via Google Earth Engine
(`COPERNICUS/S1_GRD`, analysis-ready).

Physics exploited for rice:

1. Smooth water reflects radar away (specular) → flooded paddies appear near-black.
   Rice is the only major crop grown in standing water, so a sharp **VH dip** marks
   transplanting — in any weather.
2. Growing canopy volume-scatters → **VH rises** from the flood minimum to a peak at
   max biomass, then drops at harvest. One dip-rise-peak-drop = one cropping cycle.
3. Vertical stems in water produce **double-bounce in VV** during early growth —
   confirms rice rather than open water.

Established literature base: a decade of Sentinel-1 rice mapping across SE Asia
(Vietnam, Mekong; India). We apply it to credit features, which is the novel part.

## Extraction

Per plot: average all pixels inside the plot boundary per pass (also suppresses
speckle noise). Output: VH and VV time series per plot, ~12-day spacing.

**Known data gap:** Sentinel-1B failed Dec 2021; Sentinel-1C restored coverage from
Dec 2024. Expect ~24-day spacing over 2022–2024 in some areas. Check actual pass
density over Kedah early; state in methodology.

## Features

| # | Feature | Derivation | Credit meaning |
|---|---------|-----------|----------------|
| 1 | Transplanting date | local minimum of VH | verifiably active farming; anchors 3 & 7 |
| 2 | Cropping cycles / year | count of flood-dips | income-event frequency (MADA double-cropping ≈ 2× income events) — strongest income proxy |
| 3 | Season length | transplant dip → harvest drop (~100–120 d normal) | abnormally short = failure / abandonment |
| 4 | Peak biomass amplitude | VH max − flood minimum | yield / revenue-per-season proxy |
| 5 | Growth rate | slope of VH rise post-transplant | slow = stressed crop (water, pests, inputs) |
| 6 | Inter-season consistency | variance of #2–5 across archive years | the "regular salary deposits" of farming — most direct credit-language feature |
| 7 | Calendar synchrony | farmer transplant date vs MADA block schedule | deviation flags water-access / management issues |
| 8 | Flood anomaly frequency | unscheduled backscatter collapses outside transplant windows, per archive | per-plot flood-risk; doubles as label input (see proxy-label doc) |

Fusion with Sentinel-2: SAR supplies reliable *timing and structure* (when, how often,
how consistently); NDVI supplies *health quality* on cloud-free days. The hybrid is
the contribution.

Features #4 and #8 also feed the distress label for the *following* season's
prediction target — see anti-circularity firewall in
[proxy-label-methodology.md](proxy-label-methodology.md).
