# Project Canopy

**Mobile Analytics-Based Alternative Credit Scoring for Underserved Malaysian Smallholder Farmers**

Final-year project. Goal: make smallholder farms financially legible to lenders the way
mobile-wallet data made urban consumers legible — using free satellite archives
(Sentinel-1 radar + Sentinel-2 optical) fused with mobile behavioral features.

## Architecture

| Layer | What it does | Status |
|-------|--------------|--------|
| 1 — Agricultural data pipeline | Sentinel-1 SAR + Sentinel-2 NDVI + weather → per-plot seasonal features via Google Earth Engine | in progress |
| 2 — Labels & scoring models | Proxy-label generation (satellite-observed distress), LogReg / XGBoost / FFNN comparison, SHAP explainability | not started |
| 3 — Reporting | LLM narrative credit assessments + lender dashboard (thin demo) | not started |

Target region for the technical work: **Kedah rice bowl (MADA irrigation scheme)**.
Kelantan and Johor are discussed as extensions, not implemented.

## Key methodology documents

- [`docs/proxy-label-methodology.md`](docs/proxy-label-methodology.md) — how we obtain
  defensible outcome labels without lender repayment data
- [`docs/sentinel1-feature-set.md`](docs/sentinel1-feature-set.md) — radar-derived
  per-plot features and the physics behind them

## Repository layout

```
src/canopy/
  data/       # Earth Engine extraction (Sentinel-1, Sentinel-2, weather)
  features/   # per-plot, per-season feature engineering
  labels/     # proxy-label (distress) generation
  models/     # scoring models, evaluation, SHAP
docs/         # methodology (feeds thesis chapters)
notebooks/    # exploration and figures
data/         # local artifacts — gitignored, never commit raw imagery
```

## Setup

1. Python 3.11+, then `pip install -r requirements.txt`
2. Register for Google Earth Engine (free academic tier):
   <https://code.earthengine.google.com/register> — choose *Unpaid usage / Academia & research*
3. Authenticate locally: `earthengine authenticate`
