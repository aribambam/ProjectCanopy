"""Plot outlines from the Sentinel-2 time series (2026-10-19, boundary hail mary).

Why: the field layer used Fields of The World (FTW) outlines; on the
dashboard they were jagged, overlapping and missed most of each box (the
kept outlines cover a median 51% of a production box, 13% in mada_0117).
FTW draws from two Sentinel-2 dates. MADA lots are long strips 2-4 pixels
wide that look alike on any one date but differ in planting history, so
this script uses every clear date.

Method (probe on 5 boxes, judged better than FTW by the student 2026-10-19):
  - Sentinel-2 L2A (B4, B3, B2, B8, SCL) from the open AWS archive (Element84
    Earth Search COGs; Earth Engine was in restricted mode), on tiles of one
    10 m UTM 47N grid: 2 km core + 400 m margin each side; each box belongs
    to the tile whose core holds its centre, so every plot that reaches into
    a box lies whole inside its tile. Days 2024-01-01 .. 2026-06-30 (scene
    cloud < 70%) whose tile is >= 90% clear by SCL; reflectance offset-free;
  - per date, NDVI, NDWI, log red, log NIR, standardised over the chip
    (dates < 80% clear dropped, cloudy pixels masked);
  - edge weight between neighbouring pixels = RMS feature difference over
    the dates both are clear (same lot = same history = small);
  - Felzenszwalb graph segmentation on those weights, pieces < 8 pixels
    absorbed into their most similar neighbour.

Fixed before any result beyond the 5-box probe:
  - Split setting k from {1, 2, 3, 4, 6, 8}, chosen by the Johnson & Xie
    (2011) unsupervised segmentation score on the tiles holding the 584
    production boxes (score per k averaged over tiles):
    area-weighted within-segment variance plus Moran's I of segment means
    (each normalised to 0-1 across the k grid), lower is better. No eyeballing.
  - Paddy filter: a segment is paddy if its median NDVI per date reaches
    >= 0.6 (green crop) and drops to <= 0.3 (bare or flooded), taken as the
    90th / 10th percentile over dates so one bad date cannot decide it;
    rivers, villages, orchards and roads fail one of the two.
  - Units for the field-level test: paddy segments >= 0.2 ha whose centroid
    lies in a production or training-only box (same rule as FTW).
  - The field-level test is then re-run unchanged (notebooks/field_level_test.py,
    same answer key, folds, metrics, pass rule) with these outlines; the
    dashboard switches to them only if it passes.

Licences: Copernicus Sentinel-2 (open). The photo layer is only for viewing.

Stages:
  fetch [--workers N]   tiles to data/fieldlevel_s2/tiles/<tile>/<day>.npy (B4,B3,B2,B8,SCL;
                        resumable); box -> tile in box_tiles.csv, grid in grid.json
  choose_k [--workers N]  Johnson & Xie score per k on tiles holding production boxes -> k.json
  outlines [--workers N]  paddy segments >= 0.2 ha per box -> data/fieldlevel_s2/fields.json
"""

import json
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, "src")

OUT = Path("data/fieldlevel_s2")
TILES = OUT / "tiles"
BOX_TILES = OUT / "box_tiles.csv"
CORE_M = 2000
BOX_LISTS = ["config/plots_mada.csv", "config/plots_mada_dense.csv"]
MARGIN_M = 400
TILE_PX = (CORE_M + 2 * MARGIN_M) // 10
CRS = "EPSG:32647"
STAC = "https://earth-search.aws.element84.com/v1"
AWS_BANDS = ["red", "green", "blue", "nir"]
START, END = "2024-01-01", "2026-07-01"
BANDS = ["B4", "B3", "B2", "B8", "SCL"]
CLEAR_SCL = (4, 5, 6, 7)
MIN_CHIP_CLEAR = 0.9


def _boxes() -> pd.DataFrame:
    return pd.concat([pd.read_csv(p, comment="#")[["name", "lat", "lon"]]
                      .assign(pool="production" if "dense" not in p else "dense") for p in BOX_LISTS],
                     ignore_index=True)


def tile_grid() -> tuple:
    """(boxes with UTM x/y and tile, {tile: (col0, row0)} pixel origin in GRID). Tiles are
    TILE_PX x TILE_PX windows of one 10 m UTM 47N grid: a CORE_M core plus MARGIN_M each side."""
    from rasterio.warp import transform
    b = _boxes()
    b["x"], b["y"] = transform("EPSG:4326", CRS, b["lon"].tolist(), b["lat"].tolist())
    x0 = np.floor(b["x"].min() / CORE_M) * CORE_M
    y1 = np.ceil(b["y"].max() / CORE_M) * CORE_M
    b["tx"] = ((b["x"] - x0) // CORE_M).astype(int)
    b["ty"] = ((y1 - b["y"]) // CORE_M).astype(int)
    b["tile"] = "t" + b["tx"].astype(str).str.zfill(3) + "_" + b["ty"].astype(str).str.zfill(3)
    grid = {"x0": float(x0 - MARGIN_M), "y1": float(y1 + MARGIN_M),
            "width": int((b["tx"].max() + 1) * CORE_M / 10 + 2 * MARGIN_M / 10),
            "height": int((b["ty"].max() + 1) * CORE_M / 10 + 2 * MARGIN_M / 10)}
    tiles = {t: (int(g["tx"].iat[0] * CORE_M / 10), int(g["ty"].iat[0] * CORE_M / 10))
             for t, g in b.groupby("tile")}
    return b, tiles, grid


def _vrt(href, grid, resampling):
    import rasterio
    from rasterio.enums import Resampling
    from rasterio.transform import from_origin
    from rasterio.vrt import WarpedVRT
    src = rasterio.open(href)
    return src, WarpedVRT(src, crs=CRS, transform=from_origin(grid["x0"], grid["y1"], 10, 10),
                          width=grid["width"], height=grid["height"],
                          resampling=getattr(Resampling, resampling), nodata=0)


def _read(href, grid, window, resampling="nearest"):
    from rasterio.windows import Window
    src, vrt = _vrt(href, grid, resampling)
    try:
        c0, r0, c1, r1 = window
        return vrt.read(1, window=Window(c0, r0, c1 - c0, r1 - r0))
    finally:
        vrt.close()
        src.close()


def fetch_day(day: str, items: list, tiles: dict, grid: dict) -> str:
    """One acquisition day: SCL first (all tiles), then B4, B3, B2, B8 only for tiles >= 90% clear.
    Same-day granules (MGRS 47NPG / 47NPH) are mosaicked, first valid pixel wins.
    Earth Search has already removed the processing-baseline offset (earthsearch:boa_offset_applied):
    values match Earth Engine's S2_SR_HARMONIZED, verified on mada_0117, 2024-02-05."""
    todo = {t: o for t, o in tiles.items() if not (TILES / t / f"{day}.npy").exists()
            and not (TILES / t / f"{day}.cloudy").exists()}
    if not todo:
        return f"{day} cached"
    cols = [o[0] for o in todo.values()]
    rows = [o[1] for o in todo.values()]
    win = (min(cols), min(rows), max(cols) + TILE_PX, max(rows) + TILE_PX)
    scl = np.zeros((win[3] - win[1], win[2] - win[0]), np.uint16)
    for it in items:
        a = _read(it.assets["scl"].href, grid, win)
        scl = np.where(scl == 0, a, scl)
    keep = {}
    for t, (c, r) in todo.items():
        s = scl[r - win[1]:r - win[1] + TILE_PX, c - win[0]:c - win[0] + TILE_PX]
        if np.isin(s, CLEAR_SCL).mean() >= MIN_CHIP_CLEAR:
            keep[t] = (c, r)
        else:
            (TILES / t).mkdir(parents=True, exist_ok=True)
            (TILES / t / f"{day}.cloudy").touch()
    if keep:
        cols = [o[0] for o in keep.values()]
        rows = [o[1] for o in keep.values()]
        win2 = (min(cols), min(rows), max(cols) + TILE_PX, max(rows) + TILE_PX)
        bands = []
        for key in AWS_BANDS:
            out = np.zeros((win2[3] - win2[1], win2[2] - win2[0]), np.uint16)
            for it in items:
                a = _read(it.assets[key].href, grid, win2)
                out = np.where(out == 0, a, out)
            bands.append(out)                       # Earth Search applies the BOA offset (checked against EE)
        for t, (c, r) in keep.items():
            sl = (slice(r - win2[1], r - win2[1] + TILE_PX), slice(c - win2[0], c - win2[0] + TILE_PX))
            s = scl[r - win[1]:r - win[1] + TILE_PX, c - win[0]:c - win[0] + TILE_PX]
            (TILES / t).mkdir(parents=True, exist_ok=True)
            np.save(TILES / t / f"{day}.npy", np.stack([b[sl] for b in bands] + [s]))
    return f"{day}: {len(keep)}/{len(todo)} tiles clear"


def fetch(workers: int):
    import os
    from collections import defaultdict
    from pystac_client import Client
    os.environ.update(AWS_NO_SIGN_REQUEST="YES", GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
                      GDAL_HTTP_MERGE_CONSECUTIVE_RANGES="YES", GDAL_HTTP_MULTIRANGE="YES",
                      VSI_CACHE="TRUE", GDAL_HTTP_MAX_RETRY="5", GDAL_HTTP_RETRY_DELAY="2")
    TILES.mkdir(parents=True, exist_ok=True)
    boxes, tiles, grid = tile_grid()
    boxes[["name", "pool", "lat", "lon", "x", "y", "tile"]].to_csv(BOX_TILES, index=False)
    (OUT / "grid.json").write_text(json.dumps({"crs": CRS, **grid, "tile_px": TILE_PX,
                                               "tiles": {t: list(o) for t, o in tiles.items()}}))
    bbox = [boxes["lon"].min() - .01, boxes["lat"].min() - .01, boxes["lon"].max() + .01, boxes["lat"].max() + .01]
    items = Client.open(STAC).search(collections=["sentinel-2-l2a"], bbox=bbox, datetime=f"{START}/{END}",
                                     query={"eo:cloud_cover": {"lt": 70}}).item_collection()
    by_day = defaultdict(list)
    for it in items:
        by_day[it.datetime.strftime("%Y%m%d")].append(it)
    print(f"{len(boxes)} boxes in {len(tiles)} tiles; {len(items)} scenes on {len(by_day)} days", flush=True)
    done, failed = 0, []
    with ThreadPoolExecutor(workers) as ex:
        futs = {ex.submit(fetch_day, d, its, tiles, grid): d for d, its in sorted(by_day.items())}
        for f in as_completed(futs):
            done += 1
            try:
                msg = f.result()
            except Exception as e:                    # retried on the next resumable run
                failed.append(futs[f])
                msg = f"{futs[f]} FAILED {str(e)[:160]}"
            print(f"  [{done}/{len(by_day)}] {msg}", flush=True)
    print(f"done; {len(failed)} failed: {failed}", flush=True)


# ---------------------------------------------------------------------------
# segmentation
# ---------------------------------------------------------------------------

K_GRID = (1, 2, 3, 4, 6, 8)
MIN_SEG_PX = 8
MIN_DATE_CLEAR = 0.8
PADDY_GREEN, PADDY_BARE = 0.6, 0.3
MIN_HA = 0.2
SEGMENTS = OUT / "segments"
FIELDS = OUT / "fields.json"


def load_tile(tile: str) -> tuple:
    """(s2 (T,5,H,W) float, days) for one tile."""
    files = sorted((TILES / tile).glob("*.npy"))
    return np.stack([np.load(p) for p in files]).astype(np.float32), [p.stem for p in files]


def features(s2: np.ndarray) -> tuple:
    """(T,4,H,W) per-date standardised NDVI, NDWI, log red, log NIR; (T,H,W) clear mask; NDVI."""
    b = s2[:, :4] / 10000.0
    valid = np.isin(s2[:, 4], CLEAR_SCL) & (s2[:, 0] > 0)
    keep = valid.mean(axis=(1, 2)) >= MIN_DATE_CLEAR
    b, valid = b[keep], valid[keep]
    red, green, nir = b[:, 0], b[:, 1], b[:, 3]
    ndvi = (nir - red) / (nir + red + 1e-6)
    ndwi = (green - nir) / (green + nir + 1e-6)
    f = np.stack([ndvi, ndwi, np.log(red + 1e-3), np.log(nir + 1e-3)], axis=1)
    for t in range(len(f)):
        for k in range(f.shape[1]):
            v = f[t, k][valid[t]]
            f[t, k] = (f[t, k] - np.median(v)) / (np.percentile(v, 84) - np.percentile(v, 16) + 1e-6) * 2
    return f, valid, ndvi


def edge_weights(f: np.ndarray, valid: np.ndarray) -> tuple:
    """RMS feature difference to the right / lower neighbour over dates both are clear."""
    def rms(a, b, va, vb):
        m = va & vb
        d = ((a - b) ** 2).sum(axis=1)
        return np.sqrt(np.where(m, d, 0).sum(axis=0) / np.maximum(m.sum(axis=0), 1))
    return (rms(f[..., :, 1:], f[..., :, :-1], valid[..., :, 1:], valid[..., :, :-1]),
            rms(f[..., 1:, :], f[..., :-1, :], valid[..., 1:, :], valid[..., :-1, :]))


def felzenszwalb(wr: np.ndarray, wd: np.ndarray, k: float, min_size: int = MIN_SEG_PX) -> np.ndarray:
    """Felzenszwalb & Huttenlocher (2004) graph segmentation on a 4-neighbour grid."""
    H, W = wd.shape[0] + 1, wr.shape[1] + 1
    idx = np.arange(H * W).reshape(H, W)
    a = np.concatenate([idx[:, :-1].ravel(), idx[:-1, :].ravel()])
    b = np.concatenate([idx[:, 1:].ravel(), idx[1:, :].ravel()])
    w = np.concatenate([wr.ravel(), wd.ravel()])
    order = np.argsort(w, kind="stable")
    a, b, w = a[order].tolist(), b[order].tolist(), w[order].tolist()
    parent = list(range(H * W))
    size = [1] * (H * W)
    internal = [0.0] * (H * W)

    def find(x):
        r = x
        while parent[r] != r:
            r = parent[r]
        while parent[x] != r:
            parent[x], x = r, parent[x]
        return r
    for i, j, e in zip(a, b, w):
        ri, rj = find(i), find(j)
        if ri != rj and e <= min(internal[ri] + k / size[ri], internal[rj] + k / size[rj]):
            parent[rj] = ri
            size[ri] += size[rj]
            internal[ri] = max(internal[ri], internal[rj], e)
    for i, j, _ in zip(a, b, w):                      # absorb pieces < min_size into the most similar neighbour
        ri, rj = find(i), find(j)
        if ri != rj and (size[ri] < min_size or size[rj] < min_size):
            parent[rj] = ri
            size[ri] += size[rj]
    lab = np.array([find(i) for i in range(H * W)])
    return np.unique(lab, return_inverse=True)[1].reshape(H, W)


def johnson_xie_parts(lab: np.ndarray, f: np.ndarray, valid: np.ndarray) -> tuple:
    """(area-weighted within-segment variance, Moran's I of segment means), each averaged over
    the (date, feature) channels, clear pixels only (Johnson & Xie 2011)."""
    n = lab.max() + 1
    l = lab.ravel()
    adj = np.concatenate([np.stack([lab[:, :-1].ravel(), lab[:, 1:].ravel()], 1),
                          np.stack([lab[:-1, :].ravel(), lab[1:, :].ravel()], 1)])
    adj = adj[adj[:, 0] != adj[:, 1]]
    adj = np.unique(np.sort(adj, axis=1), axis=0)
    vs, ms = [], []
    for t in range(f.shape[0]):
        m = valid[t].ravel()
        cnt = np.bincount(l[m], minlength=n).astype(float)
        for c in range(f.shape[1]):
            x = f[t, c].ravel()[m]
            s1 = np.bincount(l[m], x, n)
            s2 = np.bincount(l[m], x * x, n)
            ok = cnt > 1
            mean = np.where(cnt > 0, s1 / np.maximum(cnt, 1), np.nan)
            var = np.where(ok, s2 / np.maximum(cnt, 1) - mean ** 2, 0)
            vs.append((cnt[ok] * var[ok]).sum() / cnt[ok].sum())
            y = mean - np.nanmean(mean)
            e = adj[np.isfinite(y[adj[:, 0]]) & np.isfinite(y[adj[:, 1]])]
            fin = np.isfinite(y)
            if len(e) and fin.sum() > 1:
                ms.append(fin.sum() * 2 * (y[e[:, 0]] * y[e[:, 1]]).sum() / (2 * len(e) * np.nansum(y ** 2)))
    return float(np.mean(vs)), float(np.mean(ms))


def _choose_one(tile: str) -> list:
    s2, _ = load_tile(tile)
    f, valid, _ = features(s2)
    wr, wd = edge_weights(f, valid)
    out = []
    for k in K_GRID:
        lab = felzenszwalb(wr, wd, k)
        v, i = johnson_xie_parts(lab, f, valid)
        out.append({"tile": tile, "k": k, "segments": int(lab.max() + 1), "wvar": v, "moran": i})
    return out


def choose_k(workers: int):
    """Johnson & Xie score per k over the tiles holding production boxes; lowest wins."""
    from concurrent.futures import ProcessPoolExecutor
    bt = pd.read_csv(BOX_TILES)
    tiles = sorted(bt.loc[bt["pool"] == "production", "tile"].unique())
    rows = []
    with ProcessPoolExecutor(workers) as ex:
        for r in ex.map(_choose_one, tiles):
            rows += r
            print(f"  {r[0]['tile']} done", flush=True)
    d = pd.DataFrame(rows)
    d.to_csv(OUT / "choose_k_tiles.csv", index=False)
    g = d.groupby("k")[["segments", "wvar", "moran"]].mean()
    for c in ["wvar", "moran"]:
        g[c + "_norm"] = (g[c] - g[c].min()) / (g[c].max() - g[c].min())
    g["score"] = g["wvar_norm"] + g["moran_norm"]
    g.to_csv(OUT / "choose_k.csv")
    k = int(g["score"].idxmin())
    (OUT / "k.json").write_text(json.dumps({"k": k, "tiles": len(tiles)}))
    print(g.round(4).to_string(), f"\nchosen k = {k} ({len(tiles)} tiles)", flush=True)


def _outline_one(args) -> list:
    """Segments of one tile -> paddy segments >= MIN_HA with centroid in one of its boxes."""
    import shapely
    from rasterio.warp import transform_geom
    tile, k, boxes, origin, grid = args
    s2, _ = load_tile(tile)
    f, valid, ndvi = features(s2)
    wr, wd = edge_weights(f, valid)
    lab = felzenszwalb(wr, wd, k)
    n = lab.max() + 1
    # paddy: segment median NDVI per date reaches PADDY_GREEN and drops to PADDY_BARE (90th / 10th pct over dates)
    med = np.full((len(ndvi), n), np.nan)
    for t in range(len(ndvi)):
        m = valid[t]
        d = pd.Series(ndvi[t][m]).groupby(lab[m]).median()
        med[t, d.index] = d.to_numpy()
    hi, lo = np.nanpercentile(med, 90, axis=0), np.nanpercentile(med, 10, axis=0)
    paddy = (hi >= PADDY_GREEN) & (lo <= PADDY_BARE)
    npx = np.bincount(lab.ravel(), minlength=n)
    x0 = grid["x0"] + origin[0] * 10
    y1 = grid["y1"] - origin[1] * 10
    sq = {b.name: shapely.box(b.x - 125, b.y - 125, b.x + 125, b.y + 125) for b in boxes.itertuples(index=False)}
    out = []
    for s in np.nonzero(paddy & (npx * 100 / 1e4 >= MIN_HA))[0]:
        ys, xs = np.nonzero(lab == s)
        g = shapely.union_all(shapely.box(x0 + xs * 10, y1 - (ys + 1) * 10, x0 + (xs + 1) * 10, y1 - ys * 10))
        g = shapely.simplify(g, 0)
        c = g.centroid
        hits = [b for b, q in sq.items() if q.contains(c)]
        for b in hits:
            ll = transform_geom(CRS, "EPSG:4326", shapely.geometry.mapping(g))
            out.append({"box": b, "tile": tile, "seg": int(s), "area_ha": float(g.area / 1e4),
                        "x": float(c.x), "y": float(c.y), "geometry": ll,
                        "ndvi_p90": float(hi[s]), "ndvi_p10": float(lo[s])})
    return out


def outlines(workers: int):
    """fields.json in the FTW field format: {<box>__s<k>: {box, pool, area_ha, seg_id, lon, lat, geometry}}."""
    from concurrent.futures import ProcessPoolExecutor
    from rasterio.warp import transform
    k = json.loads((OUT / "k.json").read_text())["k"]
    grid = json.loads((OUT / "grid.json").read_text())
    bt = pd.read_csv(BOX_TILES)
    jobs = [(t, k, g, grid["tiles"][t], grid) for t, g in bt.groupby("tile")]
    rows = []
    with ProcessPoolExecutor(workers) as ex:
        for r in ex.map(_outline_one, jobs):
            rows += r
    d = pd.DataFrame(rows)
    dup = d.groupby(["tile", "seg"])["box"].transform("size") > 1
    print(f"{int(dup.sum())} segment-box rows where a centroid lies in overlapping boxes (kept in each)", flush=True)
    pool = bt.set_index("name")["pool"]
    d = d.sort_values(["box", "seg"]).reset_index(drop=True)
    lon, lat = transform(CRS, "EPSG:4326", d["x"].tolist(), d["y"].tolist())
    out, kk = {}, {}
    for r, lo_, la_ in zip(d.itertuples(index=False), lon, lat):
        kk[r.box] = kk.get(r.box, 0) + 1
        out[f"{r.box}__s{kk[r.box]}"] = {"box": r.box, "pool": pool[r.box], "area_ha": r.area_ha,
                                         "seg_id": f"{r.tile}:{r.seg}", "confidence": None,
                                         "lon": lo_, "lat": la_, "geometry": r.geometry}
    FIELDS.write_text(json.dumps(out))
    df = pd.DataFrame(out).T
    print(f"k={k}: {len(df)} plots in {df['box'].nunique()} boxes "
          f"(production {int((df.pool == 'production').sum())}, training-only {int((df.pool == 'dense').sum())}); "
          f"median {df['area_ha'].astype(float).median():.2f} ha", flush=True)


if __name__ == "__main__":
    stage = sys.argv[1]
    if stage == "fetch":
        import argparse
        ap = argparse.ArgumentParser()
        ap.add_argument("stage")
        ap.add_argument("--workers", type=int, default=6)
        fetch(ap.parse_args().workers)
    elif stage in ("choose_k", "outlines"):
        import argparse
        ap = argparse.ArgumentParser()
        ap.add_argument("stage")
        ap.add_argument("--workers", type=int, default=4)
        {"choose_k": choose_k, "outlines": outlines}[stage](ap.parse_args().workers)
    else:
        raise SystemExit(f"unknown stage {stage}")
