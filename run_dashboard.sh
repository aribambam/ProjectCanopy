#!/bin/zsh
# Starts the full dashboard on this computer: http://127.0.0.1:8001
cd "${0:A:h}"
PYTHONPATH=src exec ~/.venvs/canopy/bin/python -m uvicorn canopy.reports.api:app --port 8001
