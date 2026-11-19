"""E4 of docs/preregistration-2026-11-01.md: extend the radar series to 2026-10-31 in new folders.

The current series are read, never written. For every box in the 584 pool and the
dense pool, the tail (from TAIL_START) is extracted with the same geometry and
averaging as the original (bulk_extraction: 250 m box, mean of dB, both orbits);
readings later than the box's last existing date are appended, so earlier
readings stay byte-identical in value.

  data/e4/tails/<name>.parquet            the raw tail (resumable cache)
  data/e4/timeseries/<name>.parquet       584 pool, extended
  data/e4/timeseries_dense/<name>.parquet dense pool, extended

Run:  PYTHONPATH=src .venv/bin/python notebooks/e4_extract.py tail PART NPARTS   (Earth Engine)
      PYTHONPATH=src .venv/bin/python notebooks/e4_extract.py merge
      PYTHONPATH=src .venv/bin/python notebooks/e4_extract.py s2                 (Sentinel-2 tiles, 2026-06-25 to END)

A later pull needs an empty tails folder, because the cache skips boxes it already holds. Sentinel-2 needs no later pull:
the 2026 green period ended on 2026-09-18.
"""

import sys
import time
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

ROOT = Path("data/e4")
TAILS = ROOT / "tails"
SOURCES = (("config/plots_mada.csv", Path("data/timeseries"), ROOT / "timeseries"),
           ("config/plots_mada_dense.csv", Path("data/timeseries_dense"), ROOT / "timeseries_dense"))
TAIL_START, END = "2026-04-01", "2026-11-01"   # END: the Sentinel-2 pull (green period ended 18 Sep; not re-run)
# Radar tails run to the day of each pull (2026-11-19 amendment to the 1 Nov pre-registration: weekly pulls on
# 24 Nov, 1 Dec and 7 Dec, each up to its own date). Set E4_PULL_END=YYYY-MM-DD only to repeat a past pull exactly.
TAIL_END = __import__("os").environ.get("E4_PULL_END") or __import__("datetime").date.today().isoformat()


def all_plots() -> pd.DataFrame:
    return pd.concat([pd.read_csv(p, comment="#")[["name", "lat", "lon"]] for p, _, _ in SOURCES], ignore_index=True)


def tail(part: int, nparts: int):
    import ee
    from canopy.data import bulk_extraction, sentinel1 as s1
    reduce_batch = bulk_extraction._reduce_batch

    def retry(*a, **k):
        for attempt in range(10):
            try:
                return reduce_batch(*a, **k)
            except ee.EEException as e:
                if ("concurrent" not in str(e) and "429" not in str(e)) or attempt == 9:
                    raise
                time.sleep(15 * (attempt + 1))

    bulk_extraction._reduce_batch = retry
    s1.init()
    plots = all_plots().iloc[part::nparts].reset_index(drop=True)
    bulk_extraction.extract_plots_bulk(plots, TAIL_START, TAIL_END, out_dir=TAILS)


def merge():
    for plots_csv, src, dst in SOURCES:
        dst.mkdir(parents=True, exist_ok=True)
        names = pd.read_csv(plots_csv, comment="#")["name"]
        added, last = [], []
        for n in names:
            if not (src / f"{n}.parquet").exists():
                continue
            old = pd.read_parquet(src / f"{n}.parquet")
            new = pd.read_parquet(TAILS / f"{n}.parquet")
            new = new[new["date"] > old["date"].max()]
            out = pd.concat([old, new[old.columns]], ignore_index=True).sort_values("date").reset_index(drop=True)
            out.to_parquet(dst / f"{n}.parquet", index=False)
            added.append(len(new))
            last.append(out["date"].max())
        a, l = pd.Series(added), pd.Series(last)
        print(f"{dst}: {len(a)} boxes, readings added median {a.median():.0f} (min {a.min()}, max {a.max()}), "
              f"last reading {l.min().date()} .. {l.max().date()}", flush=True)


if __name__ == "__main__":
    if sys.argv[1] == "tail":
        tail(int(sys.argv[2]), int(sys.argv[3]))
    elif sys.argv[1] == "s2":
        sys.path.insert(0, "notebooks")
        import s2_outlines as S
        S.START, S.END = "2026-06-25", END
        S.fetch(8)
    else:
        merge()
