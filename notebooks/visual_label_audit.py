"""Visual audit of "missed season" labels where the two satellite checks disagree
(design fixed 2026-10-26, before any case was looked at).

Why: on the Sentinel-2 outlines, the radar answer key calls 415 sampled plot-seasons
"missed season" (not planted), and the Sentinel-2 standing-water rule (LSWI + 0.05 >=
EVI on any clear date in the planting window) says 399 of them had water at planting.
Either the radar labels are mostly wrong there, or the water rule is too lenient.
The student looks at each plot's photos and judges planted / not planted.

Cases (test windows 2024-03-27 .. 2025-10-15, un-jittered run, water verdict with >= 3
clear views, same 600-square sample as field_level_test.py s2water), seed 26:
  - D  40 disagreements: radar missed season, Sentinel-2 water says planted;
  - A  10 agreements: radar missed season, Sentinel-2 water says not planted
       (all of them if fewer than 10);
  - N  30 controls: radar normal season, Sentinel-2 water says planted.
Only cases with >= 4 photos (below) are eligible; the shortfall, if any, is reported.
Shown shuffled, with no label, group or score: photos only.

What is shown per case: every downloaded Sentinel-2 date (data/fieldlevel_s2/tiles,
open AWS archive) from window start - 30 d to window end + 30 d on which >= 95% of the
plot's pixels are clear (SCL 4-7), at most 12, evenly spread; true colour and false
colour (NIR, red, green), the plot outline, a square frame of the plot's extent + 60 m
(300-1000 m; changed 2026-10-26 before any judging, as long strips ran off a fixed 300 m frame); and the plot's median NDVI
on each date. Radar is not shown (it made the label being checked).

Answers: planted / not planted / can't tell.
Judging rule (clarified on the page 2026-10-26 after 2 answers, matching proxy_labels.py:
"missed_season" = no detected transplant between window start and end): planted at any
point inside the window -> planted; first planted only after the window ends -> not planted.

Reading, fixed now:
  - D: share judged "not planted" among D cases with a planted / not planted answer,
    Wilson 95% interval.
      lower bound > 0.5  -> radar labels mostly right here; the water rule is too lenient;
      upper bound < 0.5  -> radar labels mostly wrong here; the answer key over-calls
                            missed seasons, which goes in the thesis as a limitation;
      otherwise          -> inconclusive.
  - N and A check the judging: N should be judged mostly planted; A mostly not planted.
    Reported, not used to change the reading.
  - "Can't tell" is reported per group.

Stages:  sample   -> data/fieldlevel_s2/visual_audit/{cases.csv, page_data.json, img/}
         analyse  -> reads data/fieldlevel_s2/visual_audit/answers.csv (case, answer)
"""

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

S2 = Path("data/fieldlevel_s2")
OUT = S2 / "visual_audit"
PREDS = Path("data/evaluation/field_level_predictions_s2outlines.csv")
WATER = S2 / "s2_water.csv"
LABELS = Path("data/labels/season_labels.csv")
SEED = 26
N_D, N_A, N_N = 40, 10, 30
MIN_PHOTOS, MAX_PHOTOS = 4, 12
CLEAR = (4, 5, 6, 7)
PLOT_CLEAR = 0.95
PAD_DAYS = 30
MARGIN_M, MIN_HALF_M, MAX_HALF_M = 60, 150, 500   # frame: plot extent + 60 m, square, 300-1000 m
V2_FLOOD_MARGIN, V2_MIN_CLEAR = 0.05, 3       # as field_level_test.py analyse


def _candidates() -> pd.DataFrame:
    p = pd.read_csv(PREDS, dtype={"window_id": str})
    p = p[p["sigma_db"] == 0]
    w = pd.read_csv(WATER, dtype={"window_id": str})
    w = w[w["clear_wet"].fillna(0) >= V2_MIN_CLEAR].dropna(subset=["wet"])
    w["s2_not_planted"] = (w["wet"] < -V2_FLOOD_MARGIN).astype(int)
    m = p.merge(w[["field", "window_id", "s2_not_planted"]], on=["field", "window_id"])
    m["group"] = np.select(
        [(m["flag"] == "missed_season") & (m["s2_not_planted"] == 0),
         (m["flag"] == "missed_season") & (m["s2_not_planted"] == 1),
         (m["flag"] == "none") & (m["s2_not_planted"] == 0)], ["D", "A", "N"], "")
    return m[m["group"] != ""].reset_index(drop=True)


def _photos(field: str, win_start, win_end, fields, bt, grid) -> list:
    """[(day, rgb uint8 HxWx3, false colour, ndvi median)] for clear dates, plus outline in px."""
    from rasterio.features import rasterize
    from rasterio.warp import transform_geom
    from shapely.geometry import shape
    v = fields[field]
    tile = bt.at[v["box"], "tile"]
    c0, r0 = grid["tiles"][tile]
    x0, y1 = grid["x0"] + c0 * 10, grid["y1"] - r0 * 10
    g = shape(transform_geom("EPSG:4326", grid["crs"], v["geometry"]))
    gx0, gy0, gx1, gy1 = g.bounds
    cx, cy = (gx0 + gx1) / 2, (gy0 + gy1) / 2
    hw = min(max((gx1 - gx0) / 2 + MARGIN_M, MIN_HALF_M), MAX_HALF_M)
    hh = min(max((gy1 - gy0) / 2 + MARGIN_M, MIN_HALF_M), MAX_HALF_M)
    hw = hh = max(hw, hh)
    a0, a1 = int((cx - hw - x0) // 10), int(np.ceil((cx + hw - x0) / 10))
    b0, b1 = int((y1 - (cy + hh)) // 10), int(np.ceil((y1 - (cy - hh)) / 10))
    a0, b0 = max(a0, 0), max(b0, 0)
    a1, b1 = min(a1, grid["tile_px"]), min(b1, grid["tile_px"])
    from affine import Affine
    tr = Affine(10, 0, x0 + a0 * 10, 0, -10, y1 - b0 * 10)
    mask = rasterize([g], out_shape=(b1 - b0, a1 - a0), transform=tr).astype(bool)
    lo = pd.Timestamp(win_start) - pd.Timedelta(days=PAD_DAYS)
    hi = pd.Timestamp(win_end) + pd.Timedelta(days=PAD_DAYS)
    out = []
    for p in sorted((S2 / "tiles" / tile).glob("*.npy")):
        day = pd.Timestamp(p.stem)
        if not lo <= day <= hi:
            continue
        a = np.load(p)[:, b0:b1, a0:a1].astype(np.float32)
        if np.isin(a[4][mask], CLEAR).mean() < PLOT_CLEAR:
            continue
        ndvi = (a[3] - a[0]) / (a[3] + a[0] + 1e-6)
        out.append((day, a[:4], float(np.median(ndvi[mask]))))
    if len(out) > MAX_PHOTOS:
        out = [out[i] for i in np.linspace(0, len(out) - 1, MAX_PHOTOS).round().astype(int)]
    edge = [((x - (x0 + a0 * 10)) / 10, ((y1 - b0 * 10) - y) / 10) for x, y in
            (g.exterior.coords if g.geom_type == "Polygon" else max(g.geoms, key=lambda q: q.area).exterior.coords)]
    return out, edge


def _strip(case: str, photos, edge, path: Path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Polygon
    n = len(photos)
    fig, axes = plt.subplots(2, n, figsize=(2.6 * n, 5.6), dpi=150, squeeze=False)
    stack = np.stack([p[1] for p in photos])
    for row, bands in enumerate([(0, 1, 2), (3, 0, 1)]):
        sel = stack[:, list(bands)]
        lo, hi = np.percentile(sel, 2), np.percentile(sel, 98)
        for i, (day, a, _) in enumerate(photos):
            ax = axes[row, i]
            img = np.clip((np.moveaxis(a[list(bands)], 0, -1) - lo) / (hi - lo), 0, 1) ** 0.85
            ax.imshow(img, interpolation="bicubic")   # smoothed for viewing; 10 m pixels, no detail added
            ax.add_patch(Polygon(edge, closed=True, fill=False, ec="#ffd400" if row == 0 else "#00e5ff", lw=1.4))
            ax.set_xticks([]); ax.set_yticks([])
            if row == 0:
                ax.set_title(day.strftime("%d %b %Y"), fontsize=11)
    axes[0, 0].set_ylabel("true colour", fontsize=9)
    axes[1, 0].set_ylabel("false colour", fontsize=9)
    fig.tight_layout(pad=0.4)
    fig.savefig(path, bbox_inches="tight", pil_kwargs={"quality": 88})
    plt.close(fig)


def sample():
    cand = _candidates()
    fields = json.loads((S2 / "fields.json").read_text())
    bt = pd.read_csv(S2 / "box_tiles.csv").set_index("name")
    grid = json.loads((S2 / "grid.json").read_text())
    lab = pd.read_csv(LABELS, parse_dates=["window_start", "window_end"])
    wins = lab.assign(window_id=lab["window_id"].astype(str)).groupby("window_id")[["window_start", "window_end"]].first()
    rng = np.random.default_rng(SEED)
    (OUT / "img").mkdir(parents=True, exist_ok=True)
    print(cand["group"].value_counts().to_string(), flush=True)
    picked = []
    for grp, want in [("D", N_D), ("A", N_A), ("N", N_N)]:
        pool = cand[cand["group"] == grp]
        order = rng.permutation(len(pool))
        got = 0
        for i in order:
            if got == want:
                break
            r = pool.iloc[i]
            ws, we = wins.loc[r["window_id"]]
            photos, edge = _photos(r["field"], ws, we, fields, bt, grid)
            if len(photos) < MIN_PHOTOS:
                continue
            picked.append((grp, r, ws, we, photos, edge))
            got += 1
        print(f"  {grp}: {got} of {want} (pool {len(pool)})", flush=True)
    order = rng.permutation(len(picked))
    rows, page = [], []
    for k, j in enumerate(order, 1):
        grp, r, ws, we, photos, edge = picked[j]
        case = f"case{k:02d}"
        _strip(case, photos, edge, OUT / "img" / f"{case}.jpg")
        rows.append({"case": case, "group": grp, "field": r["field"], "box": r["box"], "window_id": r["window_id"],
                     "flag": r["flag"], "s2_not_planted": int(r["s2_not_planted"]), "photos": len(photos)})
        page.append({"case": case, "window_start": str(ws.date()), "window_end": str(we.date()),
                     "area_ha": round(fields[r["field"]]["area_ha"], 2),
                     "ndvi": [[str(d.date()), round(v, 3)] for d, _, v in photos]})
    pd.DataFrame(rows).to_csv(OUT / "cases.csv", index=False)
    (OUT / "page_data.json").write_text(json.dumps(page))
    print(f"wrote {len(rows)} cases to {OUT}")


def _wilson(k: int, n: int, z: float = 1.96) -> tuple:
    if n == 0:
        return (np.nan, np.nan)
    p = k / n
    c = (p + z * z / (2 * n)) / (1 + z * z / n)
    h = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return (c - h, c + h)


def analyse():
    cases = pd.read_csv(OUT / "cases.csv")
    ans = pd.read_csv(OUT / "answers.csv")
    m = cases.merge(ans, on="case", how="left")
    m["answer"] = m["answer"].fillna("unanswered")
    print(pd.crosstab(m["group"], m["answer"]).to_string())
    for grp in ("D", "A", "N"):
        g = m[(m["group"] == grp) & m["answer"].isin(["planted", "not_planted"])]
        k, n = int((g["answer"] == "not_planted").sum()), len(g)
        lo, hi = _wilson(k, n)
        print(f"{grp}: judged not planted {k} of {n} ({k / n if n else np.nan:.2f}), Wilson 95% {lo:.2f}-{hi:.2f}")
        if grp == "D":
            verdict = ("radar labels mostly right; water rule too lenient" if lo > 0.5 else
                       "radar labels mostly wrong here" if hi < 0.5 else "inconclusive")
            print(f"  READING (pre-set): {verdict}")


if __name__ == "__main__":
    {"sample": sample, "analyse": analyse}[sys.argv[1]]()
