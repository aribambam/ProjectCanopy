"""Builds the shared calendars a saved outline and a new applicant's block are measured against (2026-11-22).

canopy.reports.outline_scoring scores an officer's saved outline with the field model; its calendar_synchrony_days is
measured against the regional planting calendar pooled over all field outlines at the field layer's cutoff
(data/scores/field_calendar.json, served_windows.pkl, field_typical_curve.npy).

canopy.reports.block_scoring scores a new applicant's 250 m block with the served block model, against the served
blocks' calendar, run_layer6's season windows and the 584's typical curve (data/scores/block_calendar.json,
block_windows.pkl, block_typical_curve.npy).

Re-run after the field model or the served model is refitted, or after the weekly refresh moves the cutoff.

    PYTHONPATH=src ~/.venvs/canopy/bin/python notebooks/outline_calendar.py [--blocks-only]
"""

import sys

from canopy.reports.block_scoring import build_block_calendar
from canopy.reports.outline_scoring import build_calendar

if __name__ == "__main__":
    if "--blocks-only" not in sys.argv:
        cal = build_calendar()
        print(f"field calendar at {cal['cutoff']}: {len(cal['medians'])} planting windows from {cal['n_fields']} fields")
    cal = build_block_calendar()
    print(f"block calendar at {cal['cutoff']}: {len(cal['medians'])} planting windows from {cal['n_blocks']} blocks")
