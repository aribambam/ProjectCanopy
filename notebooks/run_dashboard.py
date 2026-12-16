import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import uvicorn

HOST = "127.0.0.1"
PORT = 8000

if __name__ == "__main__":
    print(f"Project Canopy Layer 3 demo -> http://{HOST}:{PORT}/")
    uvicorn.run("canopy.reports.api:app", host=HOST, port=PORT, log_level="info")
