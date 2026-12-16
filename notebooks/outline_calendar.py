import sys

from canopy.reports.block_scoring import build_block_calendar
from canopy.reports.outline_scoring import build_calendar

if __name__ == "__main__":
    if "--blocks-only" not in sys.argv:
        cal = build_calendar()
        print(f"field calendar at {cal['cutoff']}: {len(cal['medians'])} planting windows from {cal['n_fields']} fields")
    cal = build_block_calendar()
    print(f"block calendar at {cal['cutoff']}: {len(cal['medians'])} planting windows from {cal['n_blocks']} blocks")
