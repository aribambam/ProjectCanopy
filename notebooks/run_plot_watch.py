"""Plot watch for the Monitor desk: a replay of the Oct 2025 season at day 100 while the 2026 season stays sealed
for E4 (see canopy.reports.plot_watch). Run after run_layer9.py (it reuses its routing).

Run:  .venv/bin/python notebooks/run_plot_watch.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from canopy.reports.plot_watch import run

if __name__ == "__main__":
    run()
