"""Mid-season monitoring score for the season under way (see
canopy.reports.monitoring). Run after run_layer9.py (it reuses its routing).

Run:  .venv/bin/python notebooks/run_monitoring.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from canopy.reports.monitoring import run

if __name__ == "__main__":
    run()
