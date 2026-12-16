#!/bin/zsh
cd "${0:A:h}"
PYTHONPATH=src exec ~/.venvs/canopy/bin/python -m uvicorn canopy.reports.api:app --port 8001
