"""First look: Sentinel-1 VH time series over candidate MADA rice plots.

Candidates are hand-placed in the Kedah rice bowl; the WorldCover check
filters out any that aren't actually cropland before we trust the curves.
Run:  .venv/bin/python notebooks/demo_plot_extraction.py
"""

import sys

sys.path.insert(0, "src")

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from canopy.data import sentinel1 as s1

CANDIDATES = {
    "kedah_A (N of Alor Setar)": (100.385, 6.205),
    "kedah_B (E of Kangar rd)": (100.330, 6.300),
    "kedah_C (S rice bowl)": (100.420, 5.985),
}
START, END = "2024-01-01", "2026-06-01"

s1.init()

verified = {}
for name, (lon, lat) in CANDIDATES.items():
    geom = s1.plot_geometry(lon, lat)
    classes = s1.landcover_check(geom)
    cropland = classes.get("40", 0.0)
    print(f"{name}: WorldCover classes {classes} -> cropland {cropland:.0%}")
    if cropland >= 0.9:
        verified[name] = geom

if not verified:
    sys.exit("No candidate plot passed the cropland check — move the points.")

fig, axes = plt.subplots(len(verified), 1, figsize=(12, 3.2 * len(verified)), sharex=True)
axes = [axes] if len(verified) == 1 else list(axes)

for ax, (name, geom) in zip(axes, verified.items()):
    df = s1.s1_timeseries(geom, START, END)
    print(f"{name}: {len(df)} passes from {df.date.min().date()} to {df.date.max().date()}")
    ax.plot(df.date, df.VH, "o-", ms=3, lw=1, color="tab:green", label="VH backscatter")
    ax.plot(df.date, df.VH.rolling(3, center=True).mean(), lw=2, color="tab:green", alpha=0.4)
    ax.set_ylabel("VH (dB)")
    ax.set_title(f"{name} — dips = flooded/transplanting, peaks = max biomass", fontsize=10)
    ax.grid(alpha=0.3)

axes[-1].set_xlabel("date")
fig.suptitle("Sentinel-1 VH over MADA rice plots — every point sees through cloud", y=1.0)
fig.tight_layout()
out = "data/demo_vh_timeseries.png"
fig.savefig(out, dpi=140, bbox_inches="tight")
print(f"saved {out}")
