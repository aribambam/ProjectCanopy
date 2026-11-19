"""Which model the dashboard serves, and where its files are. Kept apart from scoring.py so the dashboard loads no model code.

CANOPY_SERVED_MODEL=dip reads the dip-depth rule's files, built by notebooks/run_dip_serving.py, in place of the CNN's.
E4 (docs/preregistration-2026-11-01.md) decides which is final.
"""

import os
from pathlib import Path

SERVED_MODEL = os.environ.get("CANOPY_SERVED_MODEL", "cnn")
assert SERVED_MODEL in ("cnn", "dip"), SERVED_MODEL
DIP_SERVED = SERVED_MODEL == "dip"
SERVED_VARIANT = "dip_rule" if DIP_SERVED else "cnn_seq_feat"
HOLDOUT_SUFFIX = "_serving90_c2_dip" if DIP_SERVED else "_serving90_c2"
SERVED_SCORES_DIR = Path("data/scores_dip") if DIP_SERVED else Path("data/scores")
SERVED_META_FILE = Path("data/models") / ("dip_served.meta.json" if DIP_SERVED else "cnn_served.meta.json")
MOBILE_DIR = Path("data/mobile/dip") if DIP_SERVED else Path("data/mobile")


# E4 seal (pre-registration 2026-11-01): per-block planting timing in the 2026 season (opened 2026-03-20) stays hidden
# on every page until E4 settles. Plantings, dips and seasons dated on or after this day are not served.
E4_SEAL_FROM = "2026-03-20"


def before_seal(date) -> bool:
    return date is None or str(date)[:10] < E4_SEAL_FROM
