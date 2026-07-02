"""Task 9d: launches the Layer 3 demo dashboard.

Serves only local artifacts already produced by run_layer9.py — no GEE
calls at serve time. Run run_layer9.py first if data/scores/ is empty.

Run:  .venv/bin/python notebooks/run_dashboard.py
Then open http://127.0.0.1:8000/
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import uvicorn

HOST = "127.0.0.1"
PORT = 8000

if __name__ == "__main__":
    print(f"Project Canopy Layer 3 demo -> http://{HOST}:{PORT}/")
    uvicorn.run("canopy.reports.api:app", host=HOST, port=PORT, log_level="info")
