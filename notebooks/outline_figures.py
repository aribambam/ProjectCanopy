"""Figures of the three plot units over the same squares (2026-10-20):
the 250 m square, the Fields of The World (FTW) fields the 2026-10-14 test
kept, and the Sentinel-2 outlines (notebooks/s2_outlines.py).

Background: one Sentinel-2 true-colour date from the downloaded tiles (open
Copernicus data, 10 m), the clear date with the most contrast between plots
in the window, so the figures can go in the report. Not the Esri photo layer
(viewing only).

Run:  .venv/bin/python notebooks/outline_figures.py [box ...]
Out:  docs/figures/outlines/<box>.png
"""

import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.patches import Polygon, Rectangle
from rasterio.warp import transform_geom
from shapely.geometry import shape

OUT = Path("docs/figures/outlines")
S2 = Path("data/fieldlevel_s2")
FTW_FIELDS = Path("data/fieldlevel/fields.json")
S2_FIELDS = S2 / "fields.json"
DEFAULT = ["mada_0117", "mada_0549", "mada_0077", "mada_0466", "mada_0340"]
HALF_M = 300          # window half-width around the square centre
CLEAR = (4, 5, 6, 7)


def background(tile: str, origin, grid, cx: float, cy: float):
    """(rgb array, extent in metres relative to the square centre, date)."""
    x0 = grid["x0"] + origin[0] * 10
    y1 = grid["y1"] - origin[1] * 10
    c0, c1 = int((cx - HALF_M - x0) // 10), int(np.ceil((cx + HALF_M - x0) / 10))
    r0, r1 = int((y1 - (cy + HALF_M)) // 10), int(np.ceil((y1 - (cy - HALF_M)) / 10))
    best = None
    for p in sorted((S2 / "tiles" / tile).glob("*.npy")):
        a = np.load(p)[:, r0:r1, c0:c1].astype(np.float32)
        if np.isin(a[4], CLEAR).mean() < 0.98:
            continue
        ndvi = (a[3] - a[0]) / (a[3] + a[0] + 1e-6)
        if 0.2 < ndvi.mean() < 0.7 and (best is None or ndvi.std() > best[0]):
            best = (ndvi.std(), a, p.stem)
    _, a, day = best
    rgb = np.stack([a[0], a[1], a[2]], -1)
    lo, hi = np.percentile(rgb, 2), np.percentile(rgb, 98)
    rgb = np.clip((rgb - lo) / (hi - lo), 0, 1) ** 0.8
    ext = (x0 + c0 * 10 - cx, x0 + c1 * 10 - cx, y1 - r1 * 10 - cy, y1 - r0 * 10 - cy)
    return rgb, ext, day


def polys(fields: dict, box: str, cx: float, cy: float) -> list:
    out = []
    for v in fields.values():
        if v["box"] != box:
            continue
        g = shape(transform_geom("EPSG:4326", "EPSG:32647", v["geometry"]))
        for part in getattr(g, "geoms", [g]):
            out.append(np.asarray(part.exterior.coords) - [cx, cy])
    return out


def figure(box: str, bt: pd.DataFrame, grid: dict, ftw: dict, s2: dict) -> Path:
    r = bt.loc[box]
    rgb, ext, day = background(r["tile"], grid["tiles"][r["tile"]], grid, r["x"], r["y"])
    panels = [("1. The 250 m square", []), ("2. FTW fields kept by the test", polys(ftw, box, r["x"], r["y"])),
              ("3. Sentinel-2 outlines", polys(s2, box, r["x"], r["y"]))]
    fig, axes = plt.subplots(1, 3, figsize=(13.5, 4.9), dpi=150)
    for ax, (title, ps) in zip(axes, panels):
        ax.imshow(rgb, extent=ext, interpolation="bilinear")
        for p in ps:
            ax.add_patch(Polygon(p, closed=True, fill=False, ec="#ff3b5c" if "Sentinel" in title else "#ffa630", lw=1.6))
        ax.add_patch(Rectangle((-125, -125), 250, 250, fill=False, ec="white", lw=1.8, ls=(0, (5, 4))))
        ax.set_xlim(-HALF_M, HALF_M); ax.set_ylim(-HALF_M, HALF_M)
        ax.set_xticks([]); ax.set_yticks([])
        ax.set_title(f"{title}" + (f" ({len(ps)})" if ps else ""), fontsize=11, loc="left")
    fig.suptitle(f"{box}: Sentinel-2 true colour {day[:4]}-{day[4:6]}-{day[6:]} (10 m), dashed = 250 m square",
                 fontsize=10, x=0.01, ha="left", color="#444")
    fig.tight_layout()
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"{box}.png"
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    return path


def main():
    boxes = sys.argv[1:] or DEFAULT
    bt = pd.read_csv(S2 / "box_tiles.csv").set_index("name")
    grid = json.loads((S2 / "grid.json").read_text())
    ftw, s2 = json.loads(FTW_FIELDS.read_text()), json.loads(S2_FIELDS.read_text())
    for b in boxes:
        print(figure(b, bt, grid, ftw, s2), flush=True)


if __name__ == "__main__":
    main()
