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
