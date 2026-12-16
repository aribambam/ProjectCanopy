# Project Canopy

**AI-enabled Deep Learning Credit Risk Assessment and Monitoring System for Malaysian Rice Farmers using Satellite Radar and Mobile Data**

Final Year Project, BSc (Hons) Computer Science (Artificial Intelligence), Asia Pacific University.
Arielle Lee Ern Xin (TP074126), intake APU3F2605CS(AI).

Project Canopy is a prototype lender dashboard that scores, explains and monitors loans to paddy smallholders in the
MADA granary in Kedah. Each applicant's 250 m block is scored from its Sentinel-1 radar history, the score is adjusted
by the applicant's phone data, and an officer signs off each decision.

The satellite data is real. The phone data is simulated, calibrated on the Global Findex 2024 survey for Malaysia,
and is labelled as simulated everywhere it appears. No repayment records or real phone records were available, so the
system is a demonstration and is not validated for lending.

## How it works

| Part | What it does | Main files |
|------|--------------|------------|
| Satellite layer | Finds the planting and harvest of each season in a block's radar, marks past seasons that went badly (proxy labels), and scores the next season with a 1D CNN on the block's radar series. Each score comes with an occlusion explanation. 574 of the 584 blocks are scored; 10 with too little radar history are held back for an officer. | `src/canopy/data/`, `src/canopy/features/`, `src/canopy/labels/`, `src/canopy/models/sequence.py` |
| Mobile layer (simulated) | Each applicant has six Findex 2024 survey answers and eight features from a simulated 12-month prepaid top-up history. A logistic regression gives each input a weight, and the result pushes the satellite score up or down on the log-odds scale. No smartphone means no push. | `src/canopy/mobile/` |
| Decision | Adds the phone push to the satellite score, ranks the scored blocks and declines the riskiest share (5% by default). An officer confirms each decision, with an optional AI second opinion that can only comment. | `src/canopy/reports/decide.py` |
| Monitoring | Follows each plot through the season from satellite data alone, with a mid-season model and drift checks. | `src/canopy/reports/plot_watch.py`, `src/canopy/evaluation/stability.py` |
| Dashboard | FastAPI back end (51 endpoints) and a plain JavaScript front end with no build step. Officer records are kept in a 12-table SQLite database. | `src/canopy/reports/api.py`, `src/canopy/reports/store.py`, `src/canopy/reports/web/` |
| Weekly refresh | Pulls new Sentinel-1 readings from Google Earth Engine, re-runs the pipeline in a dated snapshot, checks it, then switches the dashboard over. | `notebooks/refresh.py`, `scripts/install_schedule.sh` |

## Results

- Hold-out seasons: the CNN reached an AUC of 0.735 (2024) and 0.726 (2025), averaged over three trainings.
- Final test on the 2026 off-season, pre-registered and sealed until it was run: the CNN beat the untrained dip-depth
  rule on the radar label (difference in AUC +0.040, 95% interval 0.007 to 0.071), so the CNN stays served.
  `CANOPY_SERVED_MODEL=dip` serves the dip-depth rule instead.

Full results are in Chapter 5 of the report.

## Repository layout

```
src/canopy/
  data/        Earth Engine extraction (Sentinel-1, Sentinel-2, rainfall), block and field outlines
  features/    season detection and per-season features
  labels/      proxy labels and the training table
  models/      candidate models and the 1D CNN (sequence.py)
  mobile/      the simulated phone layer and its Findex calibration
  evaluation/  hold-out tests, the final test rules, robustness and drift checks
  reports/     scoring, decisions, monitoring, the API and the dashboard (web/)
notebooks/     scripts that run each stage of the pipeline and the experiments
scripts/       dashboard service, weekly schedule and the UAT copy of the dashboard
tests/         unit tests (175)
docs/          figures and UAT materials (forms, test IC cards, test phone sheets)
config/        block and village lists for the MADA scheme
```

## Setup

1. Python 3.11. Create an environment and install the exact versions used for the reported results:
   ```
   python3.11 -m venv ~/.venvs/canopy
   ~/.venvs/canopy/bin/pip install -r requirements-lock.txt
   ```
2. Register for Google Earth Engine (free academic tier) and sign in with `earthengine authenticate`.
3. Optional: for the AI second opinion, set `ANTHROPIC_API_KEY`. Without a key the page shows sample answers.

The `data/` folder (about 16 GB of radar series, outlines, models and scores) is not included. It is rebuilt by the
pipeline below. The Findex microdata is not redistributed and must be downloaded from the World Bank Microdata Library.

## Running

All commands run from the repository root.

```
PYTHONPATH=src ~/.venvs/canopy/bin/python notebooks/run_bulk_extraction.py   # Sentinel-1 radar for the 584 blocks
PYTHONPATH=src ~/.venvs/canopy/bin/python notebooks/run_layer5.py            # seasons and features
PYTHONPATH=src ~/.venvs/canopy/bin/python notebooks/run_layer6.py            # proxy labels and training table
PYTHONPATH=src ~/.venvs/canopy/bin/python notebooks/run_layer9.py --refit    # train the CNN, then scores, held-back blocks, explanations
PYTHONPATH=src ~/.venvs/canopy/bin/python notebooks/run_monitoring.py        # mid-season model
PYTHONPATH=src ~/.venvs/canopy/bin/python notebooks/mobile_weights.py        # phone-layer weights
PYTHONPATH=src ~/.venvs/canopy/bin/python notebooks/mobile_farmers.py        # simulated applicants
./run_dashboard.sh                                                           # dashboard at http://127.0.0.1:8001
```

Tests:

```
PYTHONPATH=src ~/.venvs/canopy/bin/python -m pytest
```

All 175 tests pass with the `data/` folder in place. Without it, the tests that read model outputs or outlines
fail or are skipped; the rest still run.
