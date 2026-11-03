"""Stage G of docs/preregistration-2026-11-02-greenness.md (rules committed in f57f51a).

Can a simple model trained on the greenness label rank next season's greenness failures?

  PYTHONPATH=src .venv/bin/python notebooks/g_greenness.py inputs [--workers 6]   before the test's decision date only
  PYTHONPATH=src .venv/bin/python notebooks/g_greenness.py checks                 seen seasons, no rule
  PYTHONPATH=src .venv/bin/python notebooks/g_greenness.py freeze [--workers 2]   fits and saves every score
  PYTHONPATH=src .venv/bin/python notebooks/g_greenness.py test [--workers 6]     one use, refuses until E4 is settled
Out: data/evaluation/g_*.csv, data/models/g_greenness_*.joblib
"""

import argparse
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from canopy.evaluation import fields as FL
from canopy.evaluation import robustness as R
from p_plot_retest import CLEAR_SCL, CUT, MIN_BAD, MIN_CLEAR, MIN_VIEWS, NDVI, OUT, S2, SENSITIVITY, _plot_pixels, report, wauc

LEAD = pd.Timedelta(days=90)
LOOK_BACK = pd.Timedelta(days=175)
TEST = "2026-03-20"
STARTS = {"2024-10-17": "2024-09-23", "2025-04-03": "2025-03-22", "2025-10-15": "2025-10-03", TEST: TEST}
DECISION = {w: pd.Timestamp(s) - LEAD for w, s in STARTS.items()}
TEST_D = DECISION[TEST]
TEST_GREEN = (pd.Timestamp("2026-07-10"), pd.Timestamp("2026-09-18"))
ALL_SEASONS = ("2024-03-27", "2024-10-17", "2025-04-03", "2025-10-15")
REFERENCE = {"2024-10-17": ("2024-03-27", "2025-04-03", "2025-10-15"),
             "2025-04-03": ("2024-10-17", "2025-10-15"),
             "2025-10-15": ("2024-03-27", "2025-04-03"),
             TEST: ("2024-03-27", "2024-10-17", "2025-10-15")}
TRAIN = ("2024-10-17", "2025-04-03")
CHECKS = (("2024-10-17",), "2025-04-03"), (TRAIN, "2025-10-15")
INPUTS = ["green_recent", "dip_plot"]
E4_DONE = OUT / "e4_auc.csv"
E4_LAST_CHECK = pd.Timestamp("2026-12-07")
G_INPUTS = OUT / "g_inputs.csv"
G_SCORES = OUT / "g_scores.csv"
G_NDVI = OUT / "g_ndvi_2026.csv"
MODELS = Path("data/models")


def _dense_by_tile() -> dict:
    by = {}
    for n, v in FL.field_catalogue().items():
        if v["pool"] == "dense":
            by.setdefault(v["seg_id"].split(":")[0], {})[n] = v["geometry"]
    return by


def _plot_rows() -> pd.DataFrame:
    """field, box, tile, half for every dense plot."""
    from deep_holdout import tile_halves
    split = tile_halves().set_index("plot")
    rows = [{"field": n, "box": v["box"], "area_ha": v["area_ha"]} for n, v in FL.field_catalogue().items() if v["pool"] == "dense"]
    d = pd.DataFrame(rows)
    return d.assign(tile=d["box"].map(split["tile"]), half=d["box"].map(split["half"]))


def _tile_values(job) -> list:
    """(field, date, NDVI) on the dates inside `spans`, for the plots of one tile."""
    tile, fields, spans = job
    grid = json.loads((S2 / "grid.json").read_text())
    rows, pixels = [], None
    for f in sorted((S2 / "tiles" / tile).glob("*.npy")):
        day = pd.Timestamp(f.stem)
        if not any(a <= day < b for a, b in spans):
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
                rows.append((n, day, float(np.nanmedian(v))))
    return rows


def _dip_part(job) -> list:
    from a2_baselines import dip_depth
    names, dates = job
    out = []
    for n in names:
        ts = pd.read_parquet(FL.S1_DIR / f"{n}.parquet")
        out += [(n, w, dip_depth(ts, d)) for w, d in dates.items()]
    return out


def inputs(workers: int):
    spans = [(d - LOOK_BACK, d) for d in DECISION.values()]
    assert all(b <= TEST_D for _, b in spans), "inputs read nothing on or after the test's decision date"
    by = _dense_by_tile()
    with ProcessPoolExecutor(workers) as pool:
        parts = list(pool.map(_tile_values, [(t, f, spans) for t, f in by.items()]))
    daily = pd.DataFrame([r for p in parts for r in p], columns=["field", "date", "ndvi"])
    print(f"{len(daily)} plot-dates read, last {daily['date'].max().date()}", flush=True)
    assert daily["date"].max() < TEST_D
    green = []
    for w, d in DECISION.items():
        x = daily[(daily["date"] >= d - LOOK_BACK) & (daily["date"] < d)]
        m = x.groupby("field")["ndvi"].agg(green_recent="max", views="size").reset_index()
        green.append(m[m["views"] >= MIN_VIEWS].assign(window_id=w).drop(columns="views"))
    green = pd.concat(green, ignore_index=True)
    names = sorted(n for f in by.values() for n in f)
    chunks = [names[i:i + 500] for i in range(0, len(names), 500)]
    with ProcessPoolExecutor(workers) as pool:
        res = list(pool.map(_dip_part, [(c, DECISION) for c in chunks]))
    dip = pd.DataFrame([r for p in res for r in p], columns=["field", "window_id", "dip_plot"])
    out = dip.merge(green, on=["field", "window_id"], how="left")
    out.to_csv(G_INPUTS, index=False)
    print(out.groupby("window_id")[INPUTS].agg(["count", "median"]).round(3), flush=True)


def _block_dip() -> pd.DataFrame:
    from a2_baselines import dip_depth
    from canopy.evaluation import dense as DN
    plots, ts = DN.load_dense()
    want = plots["name"].tolist()
    rows = [(n, w, dip_depth(ts[n], d)) for n in want for w, d in DECISION.items()]
    return pd.DataFrame(rows, columns=["box", "window_id", "dip_block"])


def _peaks(extra: pd.DataFrame = None) -> pd.DataFrame:
    """field x season table of green-period peaks with at least 2 views."""
    nd = pd.read_csv(NDVI)
    if extra is not None:
        nd = pd.concat([nd, extra], ignore_index=True)
    return nd[nd["peak_views"] >= MIN_VIEWS].pivot_table(index="field", columns="window_id", values="peak_ndvi")


def _label(wide: pd.DataFrame, window: str, reference: tuple) -> pd.DataFrame:
    if window not in wide:
        return pd.DataFrame(columns=["field", "anomaly", "reference"])
    ref = wide[list(reference)]
    r = pd.DataFrame({"peak": wide[window], "reference": ref.median(axis=1).where(ref.notna().sum(axis=1) >= 2)})
    r["anomaly"] = r["peak"] - r["reference"]
    return r.dropna(subset=["anomaly"]).reset_index()[["field", "anomaly", "reference"]]


def _table(windows, wide) -> pd.DataFrame:
    inp = pd.read_csv(G_INPUTS)
    return pd.concat([_label(wide, w, REFERENCE[w]).assign(window_id=w).merge(inp, on=["field", "window_id"], how="left") for w in windows],
                     ignore_index=True)


def _fit(train: pd.DataFrame, cols: list):
    med = train[cols].median()
    m = make_pipeline(StandardScaler(), LogisticRegression())
    m.fit(train[cols].fillna(med).to_numpy(), (train["anomaly"] <= CUT).astype(int).to_numpy())
    return m, med


def _score(m, med, x: pd.DataFrame, cols: list) -> np.ndarray:
    return m.predict_proba(x[cols].fillna(med).to_numpy())[:, 1]


def crossfit(train: pd.DataFrame, test: pd.DataFrame) -> tuple:
    """Each half scored by models fitted on the other half. Returns (scored rows, {half: fitted}, coefficients)."""
    parts, fitted, coefs = [], {}, []
    sets = {"model": INPUTS, "green_only": ["green_recent"], "dip_only": ["dip_plot"], "reference_only": ["reference"]}
    for h in ("A", "B"):
        a, x = train[train["half"] != h], test[test["half"] == h].copy()
        fitted[h] = {}
        for name, cols in sets.items():
            m, med = _fit(a, cols)
            fitted[h][name] = (m, med, cols)
            x[name] = _score(m, med, x, cols)
            coefs.append({"half": h, "score": name, **dict(zip(cols, m[-1].coef_[0].round(3)))})
        parts.append(x)
    return pd.concat(parts, ignore_index=True), fitted, coefs


def checks():
    wide = _peaks()
    plots = _plot_rows()
    dips = _block_dip()
    A, P = [], []
    for train_w, test_w in CHECKS:
        tr = _table(train_w, wide).merge(plots, on="field")
        te = _table((test_w,), wide).merge(plots, on="field").merge(dips, on=["box", "window_id"], how="left")
        scored, _, coefs = crossfit(tr, te)
        scored = scored.dropna(subset=["dip_block"]).reset_index(drop=True)
        y = (scored["anomaly"] <= CUT).astype(int).to_numpy()
        cols = {k: k for k in ("model", "green_only", "dip_only", "reference_only", "dip_block")}
        print(f"\ncheck: train {train_w}, test {test_w}: {len(scored)} rows, {int(y.sum())} bad of {len(tr)} train rows with {int((tr['anomaly'] <= CUT).sum())} bad")
        print(pd.DataFrame(coefs).to_string(index=False), flush=True)
        report(scored, y, cols, f"check_{test_w}", test_w, [("model", "dip_block"), ("model", "dip_only"), ("model", "green_only")], A, P)
    A, P = pd.DataFrame(A), pd.DataFrame(P)
    A.to_csv(OUT / "g_checks_auc.csv", index=False)
    P.to_csv(OUT / "g_checks_paired.csv", index=False)
    with pd.option_context("display.width", 200, "display.float_format", "{:.3f}".format):
        print(A.to_string(index=False)); print(P.to_string(index=False))


def _cnn_half(h: str) -> pd.DataFrame:
    """The plot CNN for one half: stage P's table and settings, windows ended before the test's decision date, inputs at it."""
    from canopy.models import sequence as S
    from canopy.reports.scoring import SCALAR_COLUMNS, serving_inputs
    plots = _plot_rows()
    tab = pd.read_pickle(FL.table_path(0.0, 0, FL.TABLES_SERVING))[0]
    meta, ts = FL.load_field_series()
    split = plots.drop_duplicates("box").set_index("box")["half"]
    tab["half"] = tab["box"].map(split)
    train = tab[(tab["half"] != h) & (tab["window_id"] <= "2025-04-03") & (tab["window_id"] != R.EXCLUDED_WINDOW)].reset_index(drop=True)
    cache = {i: S.sequence(ts[p], pd.Timestamp(ws) - LEAD) for i, (p, ws) in enumerate(zip(train["plot"], train["window_start"]))}
    X = np.column_stack([np.arange(len(train)), train[SCALAR_COLUMNS].to_numpy(dtype=float)])
    encoder = S.pretrain_encoder([ts[n] for n in train["plot"].unique()], TEST_D, seed=S.SEED)
    ens, _, _ = S.fit_sequence_model(X, train["label"].to_numpy(dtype=int), train["plot"].to_numpy(), cache, encoder_state=encoder)
    names = plots.loc[(plots["half"] == h) & plots["field"].isin(ts), "field"].tolist()
    feats = FL.serving_field_features(ts, names, TEST_D, log=lambda *_: None)
    t = R.variant_tables(R.Variant("fieldlevel", "data/timeseries"), 0.0, 0)
    pl = pd.DataFrame({"name": names}).assign(lat=0.0, lon=0.0, role="field", note="")
    labels, _, _ = FL.field_labels(pl, ts, t.windows, R.LabelRule())
    seqs, scal = serving_inputs(feats, ts, labels, TEST_D)
    return pd.DataFrame({"field": feats["plot"], "plot_cnn": ens.margin(seqs, scal)})


def freeze(workers: int):
    wide = _peaks()
    plots = _plot_rows()
    tr = _table(TRAIN, wide).merge(plots, on="field")
    # The test rows' inputs and reference level; the label is not computed here.
    inp = pd.read_csv(G_INPUTS)
    te = inp[inp["window_id"] == TEST].merge(plots, on="field")
    ref = wide[list(REFERENCE[TEST])]
    te["reference"] = te["field"].map(ref.median(axis=1).where(ref.notna().sum(axis=1) >= 2))
    scored, fitted, coefs = crossfit(tr, te)
    print(pd.DataFrame(coefs).to_string(index=False), flush=True)
    MODELS.mkdir(exist_ok=True)
    joblib.dump(fitted, MODELS / "g_greenness_models.joblib")
    dips = _block_dip()
    scored = scored.merge(dips[dips["window_id"] == TEST][["box", "dip_block"]], on="box", how="left")
    with ProcessPoolExecutor(workers) as pool:
        cnn = pd.concat(list(pool.map(_cnn_half, ("A", "B"))), ignore_index=True)
    scored = scored.merge(cnn, on="field", how="left")
    scored.to_csv(G_SCORES, index=False)
    print(f"wrote {G_SCORES}: {len(scored)} plots; missing {scored[['model', 'dip_block', 'plot_cnn']].isna().sum().to_dict()}", flush=True)


def _e4_settled() -> bool:
    return E4_DONE.exists() or pd.Timestamp.today().normalize() > E4_LAST_CHECK


def test(workers: int):
    if not _e4_settled():
        sys.exit(f"Refused: E4 is not settled (no {E4_DONE}, and its last check, {E4_LAST_CHECK.date()}, has not passed). No 2026 NDVI was read.")
    assert G_SCORES.exists(), "run freeze first"
    by = _dense_by_tile()
    with ProcessPoolExecutor(workers) as pool:
        parts = list(pool.map(_tile_values, [(t, f, [TEST_GREEN]) for t, f in by.items()]))
    d = pd.DataFrame([r for p in parts for r in p], columns=["field", "date", "ndvi"])
    m = d.groupby("field")["ndvi"].agg(peak_ndvi="max", peak_views="size").reset_index().assign(window_id=TEST)
    m.to_csv(G_NDVI, index=False)
    wide = _peaks(m)
    scored = pd.read_csv(G_SCORES).drop(columns=["reference"]).assign(window_id=TEST)
    rows = scored.merge(_label(wide, TEST, REFERENCE[TEST]), on="field").dropna(subset=["dip_block", "plot_cnn"]).reset_index(drop=True)
    y = (rows["anomaly"] <= CUT).astype(int).to_numpy()
    cols = {k: k for k in ("model", "green_only", "dip_only", "reference_only", "dip_block", "plot_cnn")}
    pairs = [("model", "dip_block"), ("model", "plot_cnn"), ("model", "dip_only"), ("model", "green_only"), ("model", "reference_only")]
    A, P = [], []
    print(f"test rows {len(rows)}, optical-bad {int(y.sum())}, tiles {rows['tile'].nunique()}", flush=True)
    if y.sum() < MIN_BAD:
        print("G: too few to test; NOT CONFIRMED")
        return
    report(rows, y, cols, "G", TEST, pairs, A, P)
    for c in SENSITIVITY:
        yc = (rows["anomaly"] <= c).astype(int).to_numpy()
        if yc.sum() >= MIN_BAD:
            report(rows, yc, cols, f"cut_{c}", TEST, [("model", "dip_block")], A, P)
    alls = rows.drop(columns=["anomaly", "reference"]).merge(_label(wide, TEST, ALL_SEASONS), on="field").reset_index(drop=True)
    ya = (alls["anomaly"] <= CUT).astype(int).to_numpy()
    if ya.sum() >= MIN_BAD:
        report(alls, ya, cols, "stage_p_label", TEST, [("model", "dip_block")], A, P)
    A, P = pd.DataFrame(A), pd.DataFrame(P)
    A.to_csv(OUT / "g_auc.csv", index=False)
    P.to_csv(OUT / "g_paired.csv", index=False)
    with pd.option_context("display.width", 200, "display.float_format", "{:.3f}".format):
        print(A.to_string(index=False)); print(P.to_string(index=False))
    g1 = bool(A[(A["set"] == "G") & (A["score"] == "model")]["lo"].iloc[0] > 0.5)
    g2 = bool(P[(P["set"] == "G") & (P["minus"] == "dip_block")]["lo"].iloc[0] > 0)
    print(f"\nG1 signal real: {g1}; G2 better than the dip rule per block: {g2}; {'CONFIRMED' if g1 and g2 else 'NOT CONFIRMED'}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("stage", choices=["inputs", "checks", "freeze", "test"])
    ap.add_argument("--workers", type=int, default=6)
    a = ap.parse_args()
    {"checks": checks}.get(a.stage, lambda: {"inputs": inputs, "freeze": freeze, "test": test}[a.stage](a.workers))()
