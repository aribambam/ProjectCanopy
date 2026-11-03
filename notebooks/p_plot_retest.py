"""Stage P of docs/preregistration-2026-11-02.md (rules committed in 4c5ec5e).

Does the plot model still beat the block score once it has the block model's
fixes (inputs at the decision date, merged-season guard labels), and does it
beat it on a key that uses no radar?

Reads no 2026 test data: not data/e4, and Sentinel-2 only inside the four green
periods, the latest ending before 2026-03-06 (amendment of 2026-11-02).

Stages (each cached; re-run to resume):
  PYTHONPATH=src .venv/bin/python notebooks/p_plot_retest.py tables
  PYTHONPATH=src .venv/bin/python notebooks/p_plot_retest.py run [--workers 4]
  PYTHONPATH=src .venv/bin/python notebooks/p_plot_retest.py optical
  PYTHONPATH=src .venv/bin/python notebooks/p_plot_retest.py dip [--workers 6]
  PYTHONPATH=src .venv/bin/python notebooks/p_plot_retest.py analyse
Out: data/evaluation/p_*.csv
"""

import argparse
import json
import sys
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from canopy.evaluation import fields as FL
from canopy.evaluation import robustness as R

assert FL.FIELD_SET == "s2", "stage P is on the Sentinel-2 outlines"
OUT = Path("data/evaluation")
S2 = Path("data/fieldlevel_s2")
RUNS = FL.OUT / "runs_serving90"
LEAD = pd.Timedelta(days=90)
BLOCK = OUT / "deep_holdout_predictions_serving90_c2.csv"
BLOCK_3 = OUT / "deep_holdout_predictions_serving90_d0.csv"
BLOCK_DIP = OUT / "a2_baselines_serving90_c2.csv"
PREDS = OUT / "p_predictions.csv"
NDVI = OUT / "p_plot_ndvi.csv"
DIP = OUT / "p_plot_dip.csv"
SEEDS = [(0.0, 0, 0), (0.0, 0, 1), (0.0, 0, 2), (0.15, 1, 0), (0.15, 2, 0), (0.15, 3, 0)]   # sigma, jitter seed, training
GREEN_WEEKS = {"2024-03-27": (16, 26), "2024-10-17": (12, 22), "2025-04-03": (16, 26), "2025-10-15": (12, 22)}
LAST_S2 = pd.Timestamp("2026-03-06")     # end of the last green period, before the 2026 window's start slot (2026-03-20)
CLEAR_SCL = (4, 5, 6, 7)
MIN_CLEAR, MIN_VIEWS, MIN_OTHERS = 0.5, 2, 2
CUT, SENSITIVITY, MIN_BAD = -0.15, (-0.10, -0.20), 30
BOOT = 1000
Q = (0.025, 0.975)


def tables():
    from deep_holdout import _serving_folds
    FL.TABLES_SERVING.mkdir(exist_ok=True)
    for sigma, seed in sorted({(a, b) for a, b, _ in SEEDS}):
        path = FL.table_path(sigma, seed, FL.TABLES_SERVING)
        if path.exists():
            print(f"table sigma={sigma} seed={seed} cached", flush=True)
            continue
        t = R.variant_tables(R.Variant("fieldlevel", "data/timeseries"), sigma, seed)
        folds = _serving_folds(t, LEAD)
        print(f"sigma={sigma} seed={seed} folds {[(f.name, f.train_through) for f in folds]}", flush=True)
        tab, _, counts = FL.field_table(t, sigma, seed, log=lambda m: print(m, flush=True), lead=LEAD)
        pd.to_pickle((tab, counts, folds), path)
        print(f"table sigma={sigma} seed={seed} written", flush=True)


def one_run(sigma: float, seed: int, train_seed: int, test_half: str) -> pd.DataFrame:
    """field_level_test.one_run with the serving-consistent folds and tables, and training seeds as D."""
    import deep_bakeoff as D
    from deep_holdout import tile_halves
    from canopy.models import sequence as S
    S.SEED = 42 + 1000 * train_seed
    S.EXTRA = ()
    split = tile_halves().set_index("plot")
    tab, counts, folds = pd.read_pickle(FL.table_path(sigma, seed, FL.TABLES_SERVING))
    R.FOLDS = folds
    _, ts = FL.load_field_series()
    ts = R.jitter(ts, sigma, seed + FL.FIELD_JITTER_OFFSET)
    tab["half"] = tab["box"].map(split["half"])             # NaN for production boxes (always training)
    test = tab[tab["half"] == test_half].reset_index(drop=True)
    train = tab[tab["half"] != test_half].reset_index(drop=True)
    assert not set(train["box"]) & set(test["box"])

    D.CACHE.clear(); D.ROW_WINDOW.clear(); D.ENCODERS.clear()
    keys = pd.concat([train, test])[["plot", "window_id", "window_start"]].drop_duplicates(["plot", "window_id"])
    keys = keys.reset_index(drop=True)
    keys["row_id"] = np.arange(len(keys))
    for r in keys.itertuples(index=False):
        D.CACHE[r.row_id] = S.sequence(ts[r.plot], pd.Timestamp(r.window_start) - LEAD)
        D.ROW_WINDOW[r.row_id] = r.window_id
    idmap = keys.set_index(["plot", "window_id"])["row_id"]
    for x in (train, test):
        x["row_id"] = idmap.loc[list(zip(x["plot"], x["window_id"]))].to_numpy()
    pre_series = [ts[n] for n in train["plot"].unique()]
    for f in R.FOLDS:
        first_test = pd.to_datetime(test.loc[test["window_id"].isin(f.test), "window_start"]).min()
        D.ENCODERS[f.name] = S.pretrain_encoder(pre_series, first_test - LEAD, seed=S.SEED + seed)
    preds = []
    for r in R.evaluate_folds(train, D.SEQ_FEAT_FEATS, test_training=test, model="cnn_seq_feat", keep_predictions=True):
        if r["valid"]:
            preds.append(r["_predictions"].assign(fold=str(r["fold"]), half=test_half, sigma_db=sigma, seed=seed,
                                                  train_seed=train_seed))
    out = pd.concat(preds, ignore_index=True).rename(columns={"plot": "field", "prob": "prob_field", "served": "served_field"})
    out["box"] = out["field"].map(tab.drop_duplicates("plot").set_index("plot")["box"])
    out["tile"] = out["box"].map(split["tile"])
    out["window_start"] = list(zip(out["field"], out["window_id"]))
    starts = tab.set_index(["plot", "window_id"])["window_start"]
    out["window_start"] = starts.loc[out["window_start"].tolist()].to_numpy()
    return out


def run(workers: int):
    RUNS.mkdir(exist_ok=True)
    jobs = [(a, b, c, h) for a, b, c in SEEDS for h in ("A", "B")]
    path = lambda j: RUNS / f"sigma{j[0]}_seed{j[1]}_t{j[2]}_{j[3]}.csv"
    todo = [j for j in jobs if not path(j).exists()]
    print(f"{len(jobs) - len(todo)} of {len(jobs)} jobs already done", flush=True)
    with ProcessPoolExecutor(workers) as pool:
        futs = {pool.submit(one_run, *j): j for j in todo}
        for fut in as_completed(futs):
            fut.result().to_csv(path(futs[fut]), index=False)
            print(f"done {futs[fut]}", flush=True)
    pd.concat([pd.read_csv(path(j)) for j in jobs], ignore_index=True).to_csv(PREDS, index=False)
    print(f"wrote {PREDS}", flush=True)


# --------------------------------------------------------------------------- optical key per plot

def _window_starts() -> dict:
    e0 = pd.read_csv(OUT / "e0_rows.csv", usecols=["window_id", "p_start"], parse_dates=["p_start"]).drop_duplicates()
    assert e0["window_id"].is_unique
    return dict(zip(e0["window_id"], e0["p_start"]))


def _green_dates(starts: dict) -> dict:
    """{window: (first date, first date after)} of each green period."""
    out = {w: (starts[w] + pd.Timedelta(weeks=a), starts[w] + pd.Timedelta(weeks=b)) for w, (a, b) in GREEN_WEEKS.items()}
    assert all(b <= LAST_S2 for _, b in out.values()), "stage P reads no imagery of the 2026 window (amendment 2026-11-02)"
    return out


def _plot_pixels(tile: str, fields: dict, grid: dict, shape: tuple) -> dict:
    """{field: (rows, cols)} of pixels whose centre lies in the outline, on the tile's 10 m grid."""
    from rasterio import Affine
    from rasterio.features import rasterize
    from rasterio.warp import transform_geom
    c0, r0 = grid["tiles"][tile]
    tf = Affine(10, 0, grid["x0"] + c0 * 10, 0, -10, grid["y1"] - r0 * 10)
    out = {}
    for n, geom in fields.items():
        g = transform_geom("EPSG:4326", grid["crs"], geom)
        mask = rasterize([(g, 1)], out_shape=shape, transform=tf, fill=0, all_touched=False, dtype="uint8")
        out[n] = np.where(mask == 1)
    return out


def _tile_ndvi(job) -> list:
    tile, fields, green = job
    grid = json.loads((S2 / "grid.json").read_text())
    rows, pixels = [], None
    files = sorted((S2 / "tiles" / tile).glob("*.npy"))
    for f in files:
        day = pd.Timestamp(f.stem)
        win = [w for w, (a, b) in green.items() if a <= day < b]
        if not win:
            continue
        a = np.load(f).astype(np.float32)
        if pixels is None:
            pixels = _plot_pixels(tile, fields, grid, a.shape[1:])
        red, nir, scl = a[0], a[3], a[4]
        nd = (nir - red) / np.maximum(nir + red, 1.0)
        nd[~np.isin(scl, CLEAR_SCL) | (red == 0) | (nir == 0)] = np.nan
        for n, (r, c) in pixels.items():
            if len(r) == 0:
                continue
            v = nd[r, c]
            if np.isfinite(v).mean() >= MIN_CLEAR:
                rows.append((n, win[0], float(np.nanmedian(v))))
    return rows


def optical(workers: int):
    cat = FL.field_catalogue()
    green = _green_dates(_window_starts())
    by_tile = {}
    for n, v in cat.items():
        if v["pool"] == "dense":
            by_tile.setdefault(v["seg_id"].split(":")[0], {})[n] = v["geometry"]
    # Outlines must land on their own pixels: pixel count x 0.01 ha should match the catalogued area.
    grid = json.loads((S2 / "grid.json").read_text())
    t0 = next(iter(by_tile))
    shape = np.load(next((S2 / "tiles" / t0).glob("*.npy"))).shape[1:]
    px = _plot_pixels(t0, by_tile[t0], grid, shape)
    ratio = pd.Series({n: len(px[n][0]) * 0.01 / cat[n]["area_ha"] for n in px})
    print(f"pixel area / catalogued area, tile {t0}: median {ratio.median():.3f}, min {ratio.min():.3f}, max {ratio.max():.3f}", flush=True)
    assert 0.9 < ratio.median() < 1.1
    with ProcessPoolExecutor(workers) as pool:
        parts = list(pool.map(_tile_ndvi, [(t, f, green) for t, f in by_tile.items()]))
    d = pd.DataFrame([r for p in parts for r in p], columns=["field", "window_id", "ndvi"])
    m = d.groupby(["field", "window_id"])["ndvi"].agg(peak_ndvi="max", peak_views="size").reset_index()
    ok = m[m["peak_views"] >= MIN_VIEWS]
    values = ok.groupby("field")["peak_ndvi"].apply(list).to_dict()
    def anomaly(r):
        if r.peak_views < MIN_VIEWS:
            return np.nan
        vs = list(values[r.field])
        vs.remove(r.peak_ndvi)
        return r.peak_ndvi - float(np.median(vs)) if len(vs) >= MIN_OTHERS else np.nan
    m["anomaly"] = [anomaly(r) for r in m.itertuples()]
    m.to_csv(NDVI, index=False)
    print(f"wrote {NDVI}: {len(m)} plot-windows, {m['anomaly'].notna().sum()} with an anomaly", flush=True)
    print(m.groupby("window_id")["anomaly"].agg(n="count", bad=lambda s: int((s <= CUT).sum())), flush=True)


# --------------------------------------------------------------------------- simple rule per plot

def _dip_part(job) -> list:
    from a2_baselines import dip_depth
    names, rows = job
    out = []
    for n in names:
        ts = pd.read_parquet(FL.S1_DIR / f"{n}.parquet")
        out += [(n, w, dip_depth(ts, pd.Timestamp(s) - LEAD)) for w, s in rows[n]]
    return out


def dip(workers: int):
    p = pd.read_csv(PREDS, usecols=["field", "window_id", "window_start", "sigma_db", "train_seed"])
    p = p[(p["sigma_db"] == 0) & (p["train_seed"] == 0)].drop_duplicates(["field", "window_id"])
    rows = {n: list(zip(g["window_id"], g["window_start"])) for n, g in p.groupby("field")}
    names = sorted(rows)
    parts = [names[i:i + 500] for i in range(0, len(names), 500)]
    with ProcessPoolExecutor(workers) as pool:
        res = list(pool.map(_dip_part, [(c, {n: rows[n] for n in c}) for c in parts]))
    d = pd.DataFrame([r for part in res for r in part], columns=["field", "window_id", "dip_plot"])
    print(f"dip rows {len(d)}, missing {int(d['dip_plot'].isna().sum())}", flush=True)
    d["dip_plot"] = d["dip_plot"].fillna(d["dip_plot"].median())      # as a2_baselines
    d.to_csv(DIP, index=False)


# --------------------------------------------------------------------------- analysis

def wauc(y, s, w):
    return R._within(R._window_aucs(y, s, w), weighted=True)


def boot(g: pd.DataFrame, y: np.ndarray, cols: dict) -> dict:
    """Tile bootstrap: {score: array of AUCs}. A list of columns is an average of AUCs (several trainings)."""
    w, tiles = g["window_id"].to_numpy(), g["tile"].to_numpy()
    arr = {k: ([g[c].to_numpy() for c in v] if isinstance(v, list) else g[v].to_numpy()) for k, v in cols.items()}
    def one(i):
        return {k: (float(np.nanmean([wauc(y[i], c[i], w[i]) for c in v])) if isinstance(v, list) else wauc(y[i], v[i], w[i]))
                for k, v in arr.items()}
    idx_by = {t: np.where(tiles == t)[0] for t in np.unique(tiles)}
    keys = list(idx_by)
    rng = np.random.default_rng(0)
    sam = {k: [] for k in arr}
    for _ in range(BOOT):
        i = np.concatenate([idx_by[k] for k in rng.choice(keys, len(keys), replace=True)])
        for k, v in one(i).items():
            sam[k].append(v)
    point = one(np.arange(len(g)))
    return {"point": point, "samples": {k: np.asarray(v, dtype=float) for k, v in sam.items()}, "tiles": len(keys)}


def report(g, y, cols, name, fold, pairs, rows_a, rows_p):
    b = boot(g, y, cols)
    for k, v in b["point"].items():
        rows_a.append({"set": name, "fold": fold, "score": k, "auc": v, "lo": np.nanquantile(b["samples"][k], Q[0]),
                       "hi": np.nanquantile(b["samples"][k], Q[1]), "rows": len(g), "bad": int(y.sum())})
    for a, c in pairs:
        d = b["samples"][a] - b["samples"][c]
        rows_p.append({"set": name, "fold": fold, "score": a, "minus": c, "diff": b["point"][a] - b["point"][c],
                       "lo": np.nanquantile(d, Q[0]), "hi": np.nanquantile(d, Q[1]), "share_above_0": float(np.nanmean(d > 0)),
                       "tiles": b["tiles"]})


def load_rows() -> tuple:
    fp = pd.read_csv(PREDS, dtype={"fold": str})
    area = pd.read_csv(BLOCK, dtype={"fold": str})
    area = area[area["variant"] == "cnn_seq_feat"]      # this file holds one training, with no train_seed column
    # Reproduce the recorded block result before using this file.
    a0 = area[(area["sigma_db"] == 0) & area["served"]]
    for f, want in (("2024", 0.737), ("2025", 0.694)):
        g = a0[a0["fold"] == f]
        got = wauc(g["y"].to_numpy(), g["prob"].to_numpy(), g["window_id"].to_numpy())
        print(f"check {f}: block AUC on its own rows {got:.3f} (recorded {want})")
        assert abs(got - want) < 0.001
    area = area.rename(columns={"plot": "box", "prob": "prob_area", "served": "served_box"})
    m = fp[fp["train_seed"] == 0].merge(area[["box", "window_id", "sigma_db", "seed", "prob_area", "served_box"]],
                                        on=["box", "window_id", "sigma_db", "seed"], how="left")
    keep = m["prob_area"].notna() & m["served_box"].fillna(False).astype(bool)
    cov = m.assign(kept=keep).groupby(["sigma_db", "seed", "fold"])["kept"].agg(field_rows="size", kept="sum").reset_index()
    return m[keep].reset_index(drop=True), cov, fp


def analyse():
    from field_level_test import V2_FLOOD_MARGIN, V2_MIN_CLEAR, _metrics, within_box_concordance
    rows, cov, fp = load_rows()
    A, P = [], []
    print("\ncoverage\n", cov.to_string(index=False))
    res = pd.DataFrame([{"sigma_db": s, "seed": k, "fold": f, **_metrics(g)} for (s, k, f), g in rows.groupby(["sigma_db", "seed", "fold"])])
    res.to_csv(OUT / "p_runs.csv", index=False)
    det = rows[rows["sigma_db"] == 0].copy()

    bd = pd.read_csv(BLOCK_DIP, dtype={"fold": str})[["fold", "plot", "window_id", "dip_depth"]].rename(columns={"plot": "box", "dip_depth": "dip_block"})
    det = det.merge(bd, on=["fold", "box", "window_id"], how="left").merge(pd.read_csv(DIP), on=["field", "window_id"], how="left")
    assert det["dip_plot"].notna().all(), det["dip_plot"].isna().sum()
    assert det["dip_block"].notna().all(), det["dip_block"].isna().sum()
    wide = fp[(fp["sigma_db"] == 0)].pivot_table(index=["field", "window_id"], columns="train_seed", values="prob_field")
    wide.columns = [f"plot_t{c}" for c in wide.columns]
    b3 = pd.read_csv(BLOCK_3, dtype={"fold": str})
    b3 = b3[(b3["variant"] == "cnn_seq_feat") & (b3["sigma_db"] == 0)].pivot_table(index=["plot", "window_id"], columns="train_seed", values="prob")
    b3.columns = [f"block_t{c}" for c in b3.columns]
    det = det.join(wide, on=["field", "window_id"]).join(b3, on=["box", "window_id"])
    nd = pd.read_csv(NDVI)
    det = det.merge(nd, on=["field", "window_id"], how="left")

    cols = {"plot": "prob_field", "block": "prob_area", "dip_plot": "dip_plot", "dip_block": "dip_block",
            "plot_3": [f"plot_t{t}" for t in (0, 1, 2)], "block_3": [f"block_t{t}" for t in (0, 1, 2)]}
    pairs = [("plot", "block"), ("plot", "dip_plot"), ("plot", "dip_block"), ("dip_plot", "dip_block"), ("plot_3", "block_3")]
    has3 = det[[f"plot_t{t}" for t in (0, 1, 2)] + [f"block_t{t}" for t in (0, 1, 2)]].notna().all(axis=1)
    print("rows with all three trainings:", int(has3.sum()), "of", len(det))
    for fold, g in det[has3].groupby("fold"):
        g = g.reset_index(drop=True)
        print(f"  bootstrap radar key {fold}", flush=True)
        report(g, g["y"].to_numpy(), cols, "P1_radar", fold, pairs, A, P)
        h = g[g["anomaly"].notna()].reset_index(drop=True)
        for name, cut in [("P2_optical", CUT)] + [(f"optical_cut_{c}", c) for c in SENSITIVITY]:
            y = (h["anomaly"] <= cut).astype(int).to_numpy()
            if y.sum() < MIN_BAD:
                A.append({"set": name, "fold": fold, "rows": len(h), "bad": int(y.sum()), "score": "too_few"})
                continue
            print(f"  bootstrap {name} {fold}: {int(y.sum())} bad of {len(h)}", flush=True)
            report(h, y, cols, name, fold, pairs, A, P)
        # Radar-normal plots only: failures the radar key did not flag.
        n = h[h["y"] == 0].reset_index(drop=True)
        y = (n["anomaly"] <= CUT).astype(int).to_numpy()
        if y.sum() >= MIN_BAD:
            report(n, y, cols, "optical_radar_normal_rows", fold, pairs, A, P)
        # Served-only rows.
        s = g[g["served_field"].astype(bool)].reset_index(drop=True)
        report(s, s["y"].to_numpy(), {k: cols[k] for k in ("plot", "block")}, "P1_plot_served_only", fold, [("plot", "block")], A, P)

    # Block's own scale: keys that favour the block.
    cat = FL.field_catalogue()
    d2 = det.assign(ha=det["field"].map(lambda n: cat[n]["area_ha"]))
    d2["w"] = d2["prob_field"] * d2["ha"]
    box = d2.groupby(["fold", "box", "window_id"])[["w", "ha"]].sum()
    box["plot_mean"] = box["w"] / box["ha"]
    e0 = pd.read_csv(OUT / "e0_rows.csv", dtype={"fold": str})
    a = pd.read_csv(BLOCK, dtype={"fold": str})
    a = a[(a["variant"] == "cnn_seq_feat") & (a["sigma_db"] == 0)][["fold", "plot", "window_id", "prob"]].rename(columns={"prob": "block"})
    e = e0.merge(a, on=["fold", "plot", "window_id"]).join(box["plot_mean"], on=["fold", "plot", "window_id"])
    e = e[e["plot_mean"].notna()]
    for fold, g in e.groupby("fold"):
        g = g.reset_index(drop=True)
        report(g, g["y"].to_numpy(), {"plot_mean": "plot_mean", "block": "block"}, "block_scale_radar", fold, [("plot_mean", "block")], A, P)
        h = g[g["anomaly"].notna()].reset_index(drop=True)
        y = (h["anomaly"] <= CUT).astype(int).to_numpy()
        if y.sum() >= MIN_BAD:
            report(h, y, {"plot_mean": "plot_mean", "block": "block"}, "block_scale_optical", fold, [("plot_mean", "block")], A, P)

    A, P = pd.DataFrame(A), pd.DataFrame(P)
    A.to_csv(OUT / "p_auc.csv", index=False)
    P.to_csv(OUT / "p_paired.csv", index=False)

    # Existing standing-water check.
    wat = pd.read_csv(FL.OUT / "s2_water.csv")
    wat = wat[wat["clear_wet"].fillna(0) >= V2_MIN_CLEAR].dropna(subset=["wet"])
    wat["y_s2"] = (wat["wet"] < -V2_FLOOD_MARGIN).astype(int)
    wat["window_id"] = wat["window_id"].astype(str)
    s2 = det.merge(wat[["field", "window_id", "y_s2"]], on=["field", "window_id"])
    W = []
    for fold, g in list(s2.groupby("fold")) + [("both", s2)]:
        g = g.reset_index(drop=True)
        W.append({"fold": fold, "rows": len(g), "not_planted": int(g["y_s2"].sum()),
                  "auc_plot": wauc(g["y_s2"].to_numpy(), g["prob_field"].to_numpy(), g["window_id"].to_numpy()),
                  "auc_block": wauc(g["y_s2"].to_numpy(), g["prob_area"].to_numpy(), g["window_id"].to_numpy())})
    W = pd.DataFrame(W)
    W.to_csv(OUT / "p_s2_water.csv", index=False)

    with pd.option_context("display.width", 240, "display.max_columns", 50, "display.max_rows", 200, "display.float_format", "{:.3f}".format):
        print("\nun-jittered run\n", res[res.sigma_db == 0].drop(columns=["sigma_db", "seed"]).to_string(index=False))
        jit = res[res.sigma_db > 0]
        print("\njittered runs\n", jit.groupby("fold")[["auc_field", "auc_area", "within_box_field", "caught5_field", "caught5_area"]].agg(["min", "mean", "max"]).to_string())
        print("\nAUC\n", A.to_string(index=False))
        print("\npaired\n", P.to_string(index=False))
        print("\nstanding water\n", W.to_string(index=False))
    r1 = P[(P["set"] == "P1_radar") & (P["score"] == "plot") & (P["minus"] == "block")]
    v1 = len(r1) == 2 and bool((r1["lo"] > 0).all())
    a2 = A[(A["set"] == "P2_optical") & (A["score"] == "plot")]
    r2 = P[(P["set"] == "P2_optical") & (P["score"] == "plot") & (P["minus"] == "block")]
    real = len(a2) == 2 and bool((a2["lo"] > 0.5).all())
    v2 = len(r2) == 2 and bool((r2["lo"] > 0).all())
    print(f"\nP1: {'CONFIRMED' if v1 else 'NOT CONFIRMED'}")
    print(f"P2: signal real {real}; plots beat blocks {v2}")
    print(f"Decision: {'ELIGIBLE to replace the block (student decides; needs a fresh test)' if v1 and v2 else 'block keeps the decision; plot model stays a layer'}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("stage", choices=["tables", "run", "optical", "dip", "analyse"])
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    {"tables": tables, "analyse": analyse}.get(a.stage, lambda: {"run": run, "optical": optical, "dip": dip}[a.stage](a.workers))()
