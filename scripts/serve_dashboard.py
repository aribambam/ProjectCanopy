"""Serves the dashboard on http://127.0.0.1:8001 from the latest weekly refresh (data/live/current) when there is one,
otherwise from the repository's own data/. Run by launchd (scripts/install_schedule.sh) or by hand:
  ~/.venvs/canopy/bin/python scripts/serve_dashboard.py
"""
import os
import sys
from pathlib import Path

repo = Path(__file__).resolve().parents[1]
live = repo / "data" / "live" / "current"
os.chdir(live if live.is_dir() else repo)
sys.path.insert(0, "src")
os.environ["PYTHONPATH"] = "src"

import uvicorn  # noqa: E402

uvicorn.run("canopy.reports.api:app", host="127.0.0.1", port=int(os.environ.get("CANOPY_PORT", "8001")))
