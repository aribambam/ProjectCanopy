"""Weekly refresh of the served scores (2026-11-06): the pieces notebooks/refresh.py puts together.

The research files are never rewritten. Each refresh builds a dated copy of the serving folders under data/live/,
runs the usual pipeline inside it, checks the result, and only then points data/live/current at it. The dashboard
serves data/live/current when it exists, and the repository's own data/ otherwise.

New radar is held back until the E4 rule allows it (docs/preregistration-2026-11-01.md): 2026 planting dates are read
only after E4's labelled share has passed its check, or after its last check (7 Dec 2026) has gone by. Until then a
scheduled run only checks that Earth Engine answers and records that it is on hold.
"""

import json
import os
from datetime import date, datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

LIVE = Path("data/live")
REFRESH = Path("data/refresh")
STATUS = REFRESH / "status.json"
E4_SETTLED = REFRESH / "e4_settled.json"
E4_LAST_CHECK = date(2026, 12, 7)

# Copied into each snapshot because the pipeline rewrites them (about 35 MB). Everything else in data/ is linked,
# read-only by convention; a check after the run makes sure nothing outside the snapshot changed.
COPIED = ("timeseries", "features", "labels", "training", "scores", "scores_dip", "models", "figures")
# Never linked: the E4 pull must not reach the dashboard, and live/ would loop.
NOT_LINKED = {"e4", "live"}
SCRIPTS = ("run_layer5.py", "run_layer6.py", "run_layer9.py", "run_monitoring.py", "run_dip_serving.py")
KEEP_SNAPSHOTS = 4

# Sunday, 03:00, Malaysia time (the Mac runs on +08:00). launchd's weekday: 0 = Sunday.
SCHEDULE = {"weekday": 6, "hour": 3, "minute": 0}     # Python's weekday(): Monday = 0, Sunday = 6
TAIL_DAYS = 45            # re-ask this far back, for scenes Earth Engine ingests late
KEY = ["date", "orbit_pass", "relative_orbit"]


def new_radar_allowed(today: date = None) -> tuple:
    """(allowed, reason). Open once E4 is settled (marker written by hand) or its last check has gone by."""
    today = today or date.today()
    if E4_SETTLED.exists():
        return True, f"E4 settled ({json.loads(E4_SETTLED.read_text()).get('date', '?')})"
    if today > E4_LAST_CHECK:
        return True, f"E4's last check ({E4_LAST_CHECK:%-d %b %Y}) has gone by"
    return False, f"on hold until E4 settles ({E4_LAST_CHECK:%-d %b %Y} at the latest)"


def next_run(now: datetime = None) -> datetime:
    now = now or datetime.now()
    run = now.replace(hour=SCHEDULE["hour"], minute=SCHEDULE["minute"], second=0, microsecond=0)
    run += timedelta(days=(SCHEDULE["weekday"] - now.weekday()) % 7)
    return run if run > now else run + timedelta(days=7)


def merge_tail(old: pd.DataFrame, tail: pd.DataFrame) -> tuple:
    """Adds readings from a freshly fetched tail that the series does not hold yet. Existing rows are kept exactly
    (a re-fetch never overwrites a value or moves a row); a reading counts as new if its date, pass and orbit are not in the series
    and it is no earlier than TAIL_DAYS before the series' last reading. Returns (merged, number added)."""
    if tail is None or not len(tail):
        return old, 0
    tail = tail[old.columns]
    if len(old):
        floor = old["date"].max() - pd.Timedelta(days=TAIL_DAYS)
        held = set(map(tuple, old[KEY].astype(str).to_numpy()))
        new_key = np.array([tuple(k) not in held for k in tail[KEY].astype(str).to_numpy()], dtype=bool)
        fresh = tail[(tail["date"] >= floor).to_numpy() & new_key]
    else:
        fresh = tail
    if not len(fresh):
        return old, 0
    # Held rows keep their order (the archive is not stored in date order); new readings go after them, in date order.
    fresh = fresh.sort_values(["date", "orbit_pass"], kind="stable")
    return pd.concat([old, fresh], ignore_index=True), len(fresh)


def build_snapshot(repo: Path, name: str) -> Path:
    """A folder laid out like the repository: code linked, serving folders copied, other data linked."""
    import shutil
    snap = (repo / LIVE / "snapshots" / name).resolve()
    if snap.exists():
        shutil.rmtree(snap)
    (snap / "data").mkdir(parents=True)
    for d in ("src", "config"):
        os.symlink(repo / d, snap / d)
    (snap / "notebooks").mkdir()
    for f in SCRIPTS:
        shutil.copy(repo / "notebooks" / f, snap / "notebooks" / f)
    shutil.copytree(repo / "tests", snap / "tests", ignore=shutil.ignore_patterns("__pycache__"))
    for entry in sorted((repo / "data").iterdir()):
        if entry.name in NOT_LINKED or entry.name.startswith("."):
            continue
        if entry.name in COPIED:
            shutil.copytree(entry, snap / "data" / entry.name, symlinks=True)
        else:
            os.symlink(entry.resolve(), snap / "data" / entry.name)
    return snap


def point_current(repo: Path, snap: Path):
    """Atomically points data/live/current at snap."""
    cur, tmp = repo / LIVE / "current", repo / LIVE / "current.tmp"
    if tmp.is_symlink() or tmp.exists():
        tmp.unlink()
    os.symlink(Path("snapshots") / snap.name, tmp)
    os.replace(tmp, cur)


def prune(repo: Path, keep: int = KEEP_SNAPSHOTS):
    import shutil
    snaps = sorted((repo / LIVE / "snapshots").glob("*"))
    current = (repo / LIVE / "current").resolve() if (repo / LIVE / "current").exists() else None
    for s in snaps[:-keep]:
        if s.resolve() != current:
            shutil.rmtree(s)


def tree_state(repo: Path) -> dict:
    """(size, mtime) of every file in the repository outside the snapshots, the site and the refresh log: a run must
    leave all of them as they were."""
    skip = {repo / LIVE, repo / "data" / "site", repo / REFRESH, repo / ".git"}
    out = {}
    for root, dirs, files in os.walk(repo):
        r = Path(root)
        dirs[:] = [d for d in dirs if r / d not in skip and d not in ("__pycache__", ".pytest_cache")]
        for f in files:
            p = r / f
            try:
                st = p.stat()
            except FileNotFoundError:
                continue
            out[str(p.relative_to(repo))] = (st.st_size, st.st_mtime_ns)
    return out


def radar_to(timeseries: Path) -> str:
    """Last radar reading over the served blocks."""
    last = max(pd.read_parquet(p, columns=["date"])["date"].max() for p in Path(timeseries).glob("mada_*.parquet"))
    return str(pd.Timestamp(last).date())


def write_status(repo: Path, **fields):
    path = repo / STATUS
    path.parent.mkdir(parents=True, exist_ok=True)
    old = json.loads(path.read_text()) if path.exists() else {}
    status = {**old, **fields, "next_run": next_run().isoformat(timespec="minutes"),
              "schedule": "Sunday at 3 am, Malaysia time"}
    path.write_text(json.dumps(status, indent=2))
    return status
