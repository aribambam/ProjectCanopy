"""Field-level scoring test (2026-10-13): does the CNN rank individual
farmers' fields better than giving every field its area's score?

Today each score describes a 250 m square (~5 farm fields). The claim tested
here is the stronger one: a score per field. Credit analogy: an individual
score against a postcode score, both judged on individual outcomes.

Everything below was fixed before any result was seen (choices agreed with
the student 2026-10-13).

Units: Fields of The World polygons (data/boundaries/ftw_mada.parquet,
confidence >= 50) of at least MIN_HA hectares whose centroid lies inside a
production or training-only 250 m square. Smaller fields are left out: the
planting rule below only passed its Sentinel-2 check at >= 0.2 ha.
Named <box>__f<k>; each field belongs to exactly one box.

Series: Sentinel-1 VH averaged over the field polygon, same span, orbits and
averaging as the boxes (2021-01-01 .. 2026-06-29).

Answer key, per field, from the field's own series: the production label
rule (seasons, amplitude shortfall, missed season, the same exclusions), with
one change. A "missed season" counts as bad only if the plot-level planting
rule of 2026-10-11 (notebooks/plot_level_planting_v2.py: VH <= -22 dB then
+3 dB within 120 days, rolling median of 3, either orbit, window start - 30 d
to window end) also finds no planting; if it finds planting, the field-season
is left unlabelled. Reason: on single fields the season detector raised ~4x
too many "not planted" calls. prior_missed is counted from these labels.
Windows: the regional windows of the 584-box pool, renamed as everywhere else.

Field model: cnn_seq_feat with every setting unchanged (curve + 9
measurements + prior_missed, 90-day lead, ensemble of 5), trained on field
series and field labels. Measurements are computed from the field's series.

Area baseline: the square CNN exactly as tested in the fresh hold-out
(data/evaluation/deep_holdout_predictions_lead90.csv, variant cnn_seq_feat,
same tiles and halves); each field gets its box's score for that window. No
new fit, so the baseline cannot be tuned against this test.

Split: the fresh hold-out's tiles and halves (deep_holdout.tile_halves). For
each half H: train the field model on the fields of the 584 production boxes
plus the fields of the other half's boxes; pre-train its encoder on those
fields' series only (crops ending 90 days before the fold's first test
window); score the fields of H's boxes in the 2024 / 2025 test windows.

Test rows: field-seasons of held-out boxes in the 2024 / 2025 folds that have
a field label AND whose box has a served area score for that window (both
models then score exactly the same rows). Coverage is reported.

Metric: bad-weighted within-season AUC on the per-field answer key, pooled
over both halves per fold (as the fresh hold-out).

Pass rule (chosen by the student): CONFIRMED if the paired 95% interval of
(field model - area score) is entirely above zero in BOTH 2024 and 2025 on the
un-jittered run. 1,000 bootstrap resamples of whole tiles, both scores on the
same resampled rows. Otherwise NOT CONFIRMED. Either result is reported.

Also reported, not used for the rule:
  - within-box AUC: only pairs of fields in the same box and season (the area
    score cannot separate them: 0.5 by construction);
  - missed-season / weak-harvest AUCs, decline-5% caught and profit;
  - jittered runs, seeds 1-3 (0.15 dB on field series; area score from the
    matching jittered hold-out seed) for ranges;
  - independent check: on a fixed random sample of S2_SAMPLE_BOXES held-out
    boxes (seed S2_SEED), Sentinel-2 standing water at planting (the v2
    definition, >= 3 clear views) for the test field-seasons above in the
    2024 / 2025 windows. Outcome "not planted" = no standing water. Within-season AUC of
    the field model and of the area score for that outcome, with the tile
    bootstrap interval of the difference. This key does not come from the
    radar either model reads.

Caveats written in advance: FTW outlines are a global model's predictions,
not cadastral parcels, and one outline may still hold more than one farmer;
the field answer key comes from the same field's radar as the field model's
inputs (the Sentinel-2 check addresses missed seasons only); two test years;
a 0.7 ha field averages ~70 pixels against ~625 for the square, so readings
are noisier (why smaller shapes lost on 2026-10-09).

Stages (each cached; re-run to resume):
  .venv/bin/python notebooks/field_level_test.py fields
  .venv/bin/python notebooks/field_level_test.py extract PART NPARTS
  .venv/bin/python notebooks/field_level_test.py time N        (extract N fields into a scratch dir, timed)
  .venv/bin/python notebooks/field_level_test.py tables [RUNS]     # build + cache field tables, one at a time
  .venv/bin/python notebooks/field_level_test.py run [--runs 3] [--workers 4]
  .venv/bin/python notebooks/field_level_test.py s2water
  .venv/bin/python notebooks/field_level_test.py analyse
"""

import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import shapely
from shapely.geometry import mapping

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

OUT = Path("data/fieldlevel")
FIELDS = OUT / "fields.json"
S1_DIR = OUT / "s1"
FTW = Path("data/boundaries/ftw_mada.parquet")
BOX_LISTS = ["config/plots_mada.csv", "config/plots_mada_dense.csv"]
START, END = "2021-01-01", "2026-06-29"
MIN_HA = 0.2
MIN_CONFIDENCE = 50
HALF_M = 125
S2_SAMPLE_BOXES = 600
S2_SEED = 7
LEAD_DAYS = 90
FIELD_JITTER_OFFSET = 400_000
# plot_level_planting_v2 chosen rule (2026-10-11)
V2_DIP, V2_RISE, V2_LEAD, V2_REGROW = -22.0, 3.0, 30, 120
TEST_WINDOWS = ("2024-03-27", "2024-10-17", "2025-04-03", "2025-10-15")
PREDS = Path("data/evaluation/field_level_predictions.csv")
AREA_PREDS = Path("data/evaluation/deep_holdout_predictions_lead90.csv")
S2_WATER = OUT / "s2_water.csv"


def _boxes() -> pd.DataFrame:
    out = []
    for path in BOX_LISTS:
        d = pd.read_csv(path, comment="#")
        out.append(d[["name", "lat", "lon"]].assign(pool="production" if "dense" not in path else "dense"))
    return pd.concat(out, ignore_index=True)


def fields():
    ftw = pd.read_parquet(FTW)
    ftw = ftw[(ftw["confidence"].fillna(0) >= MIN_CONFIDENCE) & (ftw["metrics:area"] / 1e4 >= MIN_HA)].reset_index(drop=True)
    geoms = shapely.from_wkb(ftw["geometry"].to_numpy())
    tree = shapely.STRtree(shapely.centroid(geoms))
    boxes = _boxes()
    dlat = HALF_M / 111_320
    dlon = HALF_M / (111_320 * np.cos(np.radians(boxes["lat"].to_numpy())))
    squares = shapely.box(boxes["lon"] - dlon, boxes["lat"] - dlat, boxes["lon"] + dlon, boxes["lat"] + dlat)
    bi, fi = tree.query(squares, predicate="contains")
    assert len(set(fi)) == len(fi), "a field centroid falls in two boxes"
    out, k = {}, {}
    for b, i in sorted(zip(bi, fi)):
        box = boxes.at[b, "name"]
        k[box] = k.get(box, 0) + 1
        c = shapely.centroid(geoms[i])
        out[f"{box}__f{k[box]}"] = {"box": box, "pool": boxes.at[b, "pool"], "area_ha": float(ftw.at[i, "metrics:area"] / 1e4),
                                     "ftw_id": str(ftw.at[i, "id"]), "confidence": float(ftw.at[i, "confidence"]),
                                     "lon": float(c.x), "lat": float(c.y), "geometry": mapping(geoms[i])}
    OUT.mkdir(parents=True, exist_ok=True)
    FIELDS.write_text(json.dumps(out))
    df = pd.DataFrame(out).T
    print(f"{len(df)} fields in {df['box'].nunique()} boxes "
          f"(production {int((df.pool == 'production').sum())}, training-only {int((df.pool == 'dense').sum())}); "
          f"median {df['area_ha'].astype(float).median():.2f} ha")


def _fields_df():
    f = json.loads(FIELDS.read_text())
    return f, pd.DataFrame([{"name": n, "lon": v["lon"], "lat": v["lat"]} for n, v in f.items()])


def _extract(df, f, out_dir):
    import ee
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import extract_dense  # noqa: F401  (installs the Earth Engine retry wrapper)
    from canopy.data import bulk_extraction, sentinel1 as s1
    s1.init()
    geoms = {n: ee.Geometry(f[n]["geometry"]) for n in df["name"]}
    bulk_extraction.extract_plots_bulk(df, START, END, out_dir=out_dir, geometries=geoms)


def extract(part: int, nparts: int):
    f, df = _fields_df()
    _extract(df.iloc[part::nparts].reset_index(drop=True), f, S1_DIR)


def time_sample(n: int):
    f, df = _fields_df()
    sample = df.sample(n, random_state=0).reset_index(drop=True)
    t0 = time.time()
    _extract(sample, f, OUT / "timing_sample")
    dt = time.time() - t0
    print(f"TIMING: {n} fields in {dt / 60:.1f} min -> {dt / n:.2f} s per field; "
          f"{len(df)} fields ~ {dt / n * len(df) / 3600:.1f} h in one process")


# ---------------------------------------------------------------------------
# answer key and training table per field
# ---------------------------------------------------------------------------

def v2_planted(ts: pd.DataFrame, start, end) -> bool:
    """plot_level_planting_v2 chosen rule on one field-window."""
    w0 = np.datetime64(pd.Timestamp(start) - pd.Timedelta(days=V2_LEAD))
    w1 = np.datetime64(pd.Timestamp(end))
    for _, t in ts.sort_values("date").groupby(["orbit_pass", "relative_orbit"]):
        d = t["date"].to_numpy()
        v = t["VH"].rolling(3, center=True, min_periods=1).median().to_numpy()
        for i in np.where((d >= w0) & (d <= w1) & (v <= V2_DIP))[0]:
            later = (d > d[i]) & (d <= d[i] + np.timedelta64(V2_REGROW, "D"))
            if later.any() and v[later].max() >= v[i] + V2_RISE:
                return True
    return False


def load_field_series() -> tuple:
    f = json.loads(FIELDS.read_text())
    have = {p.stem for p in S1_DIR.glob("*.parquet")}
    names = [n for n in f if n in have]
    meta = pd.DataFrame([{"name": n, "lat": f[n]["lat"], "lon": f[n]["lon"], "box": f[n]["box"], "pool": f[n]["pool"]}
                         for n in names])
    return meta, {n: pd.read_parquet(S1_DIR / f"{n}.parquet") for n in names}


TABLE_CHUNK = 2000          # fields per chunk; labels and features are per field, so chunking is exact
TABLES = OUT / "tables"


def _field_table_part(plots, ts, t, rule) -> tuple:
    from canopy.evaluation import robustness as R
    from canopy.features.seasons import detect_plot_seasons
    from canopy.labels.proxy_labels import build_season_labels
    from canopy.labels.training import build_training_table
    cap = rule.max_season_days
    seasons = {n: detect_plot_seasons(ts[n], cap)[0] for n in plots["name"]}
    labels = build_season_labels(plots, seasons, ts, t.windows, max_season_days=cap,
                                 exclude_flooded_overlong=rule.exclude_flooded_overlong,
                                 exclude_flooded_shortfall=rule.exclude_flooded_shortfall,
                                 same_track_amplitude=rule.same_track_amplitude,
                                 exclude_flooded_no_harvest=rule.exclude_flooded_no_harvest)
    missed = labels["criteria_flags"] == "missed_season"
    planted = np.array([v2_planted(ts[r.plot], r.window_start, r.window_end) if m else False
                        for r, m in zip(labels.itertuples(index=False), missed)], dtype=bool)
    counts = np.array([len(labels), int(missed.sum()), int(planted.sum())])
    labels = labels[~planted].reset_index(drop=True)
    tab = build_training_table(plots, seasons, ts, labels, t.windows, log=lambda *_: None, max_season_days=cap)
    R.add_label_history(tab, labels)
    return tab, counts


def field_table(t, sigma: float, seed: int, log=print, chunk: int = TABLE_CHUNK) -> tuple:
    """Training table for every extracted field, aligned to t (a
    VariantTables) like dense.dense_table, with the v2 missed-season check.
    Returns (table, jittered series, label counts).

    Built in chunks of fields to bound memory (the one-shot build peaked at
    10.7 GB). Exact, because every input the CNN uses is per field except
    calendar_synchrony_days, which pools all fields' planting dates at each
    cutoff: the chunks record those dates and synchrony is recomputed over
    all fields afterwards. Jitter is applied to all fields first so the noise
    draws match the one-shot build. The neighbour peer_* columns (not CNN
    inputs) are left NaN rather than computed within a chunk."""
    import gc
    from canopy.evaluation import robustness as R
    from canopy.features import credit_features as CF
    from canopy.labels import training as TR
    meta, ts = load_field_series()
    ts = R.jitter(ts, sigma, seed + FIELD_JITTER_OFFSET)
    rule = R.LabelRule()
    plots = meta[["name", "lat", "lon"]].assign(role="field", note="")

    events = {}                                       # cutoff -> {field: [transplant dates]}
    orig_trailing, orig_peers = TR.compute_trailing_features, CF.compute_peer_features

    def recording(plots_df, *a, **k):
        csv_df, per_plot, max_used = orig_trailing(plots_df, *a, **k)
        cutoff = pd.Timestamp(a[2] if len(a) > 2 else k["cutoff"])
        events.setdefault(cutoff, {}).update(
            {n: [{"transplant_date": pd.Timestamp(e["transplant_date"])} for e in v["events"]]
             for n, v in per_plot.items()})
        return csv_df, per_plot, max_used

    TR.compute_trailing_features = recording
    CF.compute_peer_features = lambda df, ev: {n: {f: np.nan for f in CF.PEER_FEATURES} for n in df["name"]}
    try:
        parts, total = [], np.zeros(3, dtype=int)
        for k in range(0, len(plots), chunk):
            part, c = _field_table_part(plots.iloc[k:k + chunk].reset_index(drop=True), ts, t, rule)
            parts.append(part)
            total += c
            gc.collect()
            log(f"    chunk {k // chunk + 1}/{-(-len(plots) // chunk)}")
        # a chunk with no eligible row in a window never recorded its fields' dates there
        for cutoff, ev in events.items():
            missing = plots[~plots["name"].isin(list(ev))]
            for k in range(0, len(missing), chunk):
                recording(missing.iloc[k:k + chunk].reset_index(drop=True), {}, ts, cutoff,
                          max_season_days=rule.max_season_days)
    finally:
        TR.compute_trailing_features, CF.compute_peer_features = orig_trailing, orig_peers
    tab = pd.concat(parts, ignore_index=True)

    names = plots["name"].tolist()
    sync = {}
    for cutoff, ev in events.items():
        assert len(ev) == len(names), f"cutoff {cutoff.date()}: dates for {len(ev)} of {len(names)} fields"
        sync[cutoff] = CF.compute_calendar_synchrony(ev, names, names)
    tab["calendar_synchrony_days"] = [sync[pd.Timestamp(w)][p] for p, w in zip(tab["plot"], tab["window_start"])]

    counts = dict(zip(["labels", "missed_detector", "missed_dropped_v2"], map(int, total)))
    R._rename_windows([tab], t.mapping)
    tab["box"] = tab["plot"].map(meta.set_index("name")["box"])
    tab["pool"] = tab["plot"].map(meta.set_index("name")["pool"])
    log(f"  fields: {counts}; table {len(tab)} rows, {int(tab['label'].sum())} bad")
    return tab, ts, counts


def _table_path(sigma: float, seed: int) -> Path:
    return TABLES / f"sigma{sigma}_seed{seed}.pkl"


def tables(runs: int):
    """Builds and caches the field table once per (sigma, seed), one at a time."""
    from canopy.evaluation import robustness as R
    TABLES.mkdir(exist_ok=True)
    for sigma, seed in [(0.0, 0)] + [(0.15, k) for k in range(1, runs + 1)]:
        if _table_path(sigma, seed).exists():
            print(f"  table sigma={sigma} seed={seed} cached", flush=True)
            continue
        t = R.variant_tables(R.Variant("fieldlevel", "data/timeseries"), sigma, seed)
        tab, _, counts = field_table(t, sigma, seed, log=lambda m: print(m, flush=True))
        pd.to_pickle((tab, counts), _table_path(sigma, seed))
        print(f"  table sigma={sigma} seed={seed} written", flush=True)


# ---------------------------------------------------------------------------
# cross-fitted field model (mirrors deep_holdout.one_run)
# ---------------------------------------------------------------------------

def one_run(sigma: float, seed: int, test_half: str) -> pd.DataFrame:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import deep_bakeoff as D
    from deep_holdout import tile_halves
    from canopy.evaluation import robustness as R
    from canopy.models import sequence as S
    lead = pd.Timedelta(days=LEAD_DAYS)
    split = tile_halves().set_index("plot")
    tab, counts = pd.read_pickle(_table_path(sigma, seed))
    tab = tab.copy()
    _, ts = load_field_series()
    ts = R.jitter(ts, sigma, seed + FIELD_JITTER_OFFSET)
    tab["half"] = tab["box"].map(split["half"])            # NaN for production boxes (always training)
    test = tab[tab["half"] == test_half].reset_index(drop=True)
    train = tab[tab["half"] != test_half].reset_index(drop=True)
    assert not set(train["box"]) & set(test["box"])

    D.CACHE.clear(); D.ROW_WINDOW.clear(); D.ENCODERS.clear()
    keys = pd.concat([train, test])[["plot", "window_id", "window_start"]].drop_duplicates(["plot", "window_id"])
    keys = keys.reset_index(drop=True)
    keys["row_id"] = np.arange(len(keys))
    for r in keys.itertuples(index=False):
        D.CACHE[r.row_id] = S.sequence(ts[r.plot], pd.Timestamp(r.window_start) - lead)
        D.ROW_WINDOW[r.row_id] = r.window_id
    idmap = keys.set_index(["plot", "window_id"])["row_id"]
    for x in (train, test):
        x["row_id"] = idmap.loc[list(zip(x["plot"], x["window_id"]))].to_numpy()
    pre_series = [ts[n] for n in train["plot"].unique()]
    for f in R.FOLDS:
        first_test = pd.to_datetime(test.loc[test["window_id"].isin(f.test), "window_start"]).min()
        D.ENCODERS[f.name] = S.pretrain_encoder(pre_series, first_test - lead, seed=S.SEED + seed)
    preds = []
    for r in R.evaluate_folds(train, D.SEQ_FEAT_FEATS, test_training=test, model="cnn_seq_feat", keep_predictions=True):
        if not r["valid"]:
            continue
        preds.append(r["_predictions"].assign(fold=str(r["fold"]), half=test_half, sigma_db=sigma, seed=seed))
    out = pd.concat(preds, ignore_index=True).rename(columns={"plot": "field", "prob": "prob_field",
                                                              "served": "served_field"})
    out["box"] = out["field"].map(tab.drop_duplicates("plot").set_index("plot")["box"])
    out["tile"] = out["box"].map(split["tile"])
    for k, v in counts.items():
        out[f"n_{k}"] = v
    return out


def run(runs: int, workers: int):
    from concurrent.futures import ProcessPoolExecutor, as_completed
    jobs = [(s, seed, h) for s, seed in [(0.0, 0)] + [(0.15, k) for k in range(1, runs + 1)] for h in ("A", "B")]
    # each finished job is checkpointed so a stopped run resumes where it left off
    ckpt = OUT / "runs"
    ckpt.mkdir(exist_ok=True)
    path = lambda j: ckpt / f"sigma{j[0]}_seed{j[1]}_{j[2]}.csv"
    todo = [j for j in jobs if not path(j).exists()]
    print(f"{len(jobs) - len(todo)} of {len(jobs)} jobs already done", flush=True)
    with ProcessPoolExecutor(workers) as pool:
        futs = {pool.submit(one_run, *j): j for j in todo}
        for fut in as_completed(futs):
            j = futs[fut]
            fut.result().to_csv(path(j), index=False)
            print(f"  done {j}", flush=True)
    pd.concat([pd.read_csv(path(j)) for j in jobs], ignore_index=True).to_csv(PREDS, index=False)
    print(f"wrote {PREDS}")


# ---------------------------------------------------------------------------
# independent check: Sentinel-2 standing water at planting
# ---------------------------------------------------------------------------

def s2_sample_fields() -> list:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from deep_holdout import tile_halves
    boxes = sorted(tile_halves()["plot"])
    pick = set(np.random.default_rng(S2_SEED).choice(boxes, S2_SAMPLE_BOXES, replace=False))
    f = json.loads(FIELDS.read_text())
    return [n for n, v in f.items() if v["box"] in pick]


def s2water():
    import ee
    from concurrent.futures import ThreadPoolExecutor
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from canopy.data import sentinel1 as s1
    from plot_level_planting import _windows
    from plot_level_planting_v2 import _water_window
    s1.init()
    f = json.loads(FIELDS.read_text())
    names = s2_sample_fields()
    wins = [w for w in _windows() if str(w.window_id) in TEST_WINDOWS]
    assert len(wins) == len(TEST_WINDOWS), [w.window_id for w in wins]
    chunks = [names[i:i + 400] for i in range(0, len(names), 400)]
    jobs = [(w, ee.FeatureCollection([ee.Feature(ee.Geometry(f[n]["geometry"]), {"field": n}) for n in c]))
            for w in wins for c in chunks]
    print(f"{len(names)} fields in {S2_SAMPLE_BOXES} boxes, {len(jobs)} Earth Engine calls", flush=True)
    with ThreadPoolExecutor(2) as ex:
        rows = [r for part in ex.map(lambda j: _water_window(*j), jobs) for r in part]
    pd.DataFrame(rows).to_csv(S2_WATER, index=False)
    print(f"wrote {len(rows)} rows to {S2_WATER}")


# ---------------------------------------------------------------------------
# analysis
# ---------------------------------------------------------------------------

BOOT = 1000
V2_FLOOD_MARGIN, V2_MIN_CLEAR = 0.05, 3


def _wauc(y, p, w, flags=None, kind=None):
    from canopy.evaluation import robustness as R
    return R._within(R._window_aucs(y, p, w, flags, kind), weighted=True)


def within_box_concordance(g: pd.DataFrame, col: str) -> float:
    """Share of (bad, normal) pairs of fields in the same box and season that
    the score orders correctly (ties count half)."""
    num = den = 0.0
    for _, b in g.groupby(["box", "window_id"]):
        y = b["y"].to_numpy()
        if 0 < y.sum() < len(y):
            p = b[col].to_numpy()
            pos, neg = p[y == 1], p[y == 0]
            d = pos[:, None] - neg[None, :]
            num += (d > 0).sum() + 0.5 * (d == 0).sum()
            den += d.size
    return num / den if den else np.nan


def test_rows() -> tuple:
    fp = pd.read_csv(PREDS)
    area = pd.read_csv(AREA_PREDS)
    area = area[area["variant"] == "cnn_seq_feat"].rename(columns={"plot": "box", "prob": "prob_area", "served": "served_box"})
    area = area[["box", "window_id", "sigma_db", "seed", "prob_area", "served_box"]]
    m = fp.merge(area, on=["box", "window_id", "sigma_db", "seed"], how="left")
    keep = m["prob_area"].notna() & m["served_box"].fillna(False).astype(bool)
    cov = m.groupby(["sigma_db", "seed", "fold"]).apply(lambda g: pd.Series(
        {"field_rows": len(g), "kept": int(keep[g.index].sum())})).reset_index()
    return m[keep].reset_index(drop=True), cov


def _metrics(g: pd.DataFrame) -> dict:
    from canopy.evaluation import robustness as R
    y, w, fl = g["y"].to_numpy(), g["window_id"].to_numpy(), g["flag"].to_numpy()
    out = {"rows": len(g), "bad": int(y.sum()), "fields": g["field"].nunique(), "boxes": g["box"].nunique()}
    for name, col in (("field", "prob_field"), ("area", "prob_area")):
        p = g[col].to_numpy()
        pol = R._policy_outcomes(y, p, w)
        out.update({f"auc_{name}": _wauc(y, p, w),
                    f"auc_missed_{name}": _wauc(y, p, w, fl, "missed_season"),
                    f"auc_shortfall_{name}": _wauc(y, p, w, fl, "amplitude_shortfall"),
                    f"caught5_{name}": pol.get("caught_5"), f"profit5_{name}": pol.get("profit_lift_5"),
                    f"within_box_{name}": within_box_concordance(g, col)})
    return out


def _tile_boot(g: pd.DataFrame, fn, reps: int = BOOT) -> tuple:
    tiles = g["tile"].to_numpy()
    idx_by = {t: np.where(tiles == t)[0] for t in np.unique(tiles)}
    keys = list(idx_by)
    rng = np.random.default_rng(0)
    d = []
    for _ in range(reps):
        idx = np.concatenate([idx_by[k] for k in rng.choice(keys, len(keys), replace=True)])
        d.append(fn(g.iloc[idx]))
    d = np.asarray(d, dtype=float)
    return float(np.nanquantile(d, 0.025)), float(np.nanquantile(d, 0.975)), float(np.nanmean(d > 0)), len(keys)


def analyse():
    rows, cov = test_rows()
    print("coverage (field test rows with a served area score):")
    print(cov.to_string(index=False))
    res = pd.DataFrame([{"sigma_db": s, "seed": k, "fold": f, **_metrics(g)}
                        for (s, k, f), g in rows.groupby(["sigma_db", "seed", "fold"])])
    res.to_csv("data/evaluation/field_level_runs.csv", index=False)
    det = rows[rows["sigma_db"] == 0]
    diff = lambda g: (_wauc(g["y"].to_numpy(), g["prob_field"].to_numpy(), g["window_id"].to_numpy())
                      - _wauc(g["y"].to_numpy(), g["prob_area"].to_numpy(), g["window_id"].to_numpy()))
    boot = []
    for fold, g in det.groupby("fold"):
        lo, hi, share, n = _tile_boot(g.reset_index(drop=True), diff)
        boot.append({"fold": fold, "diff": diff(g), "lo": lo, "hi": hi, "share_above_0": share, "tiles": n})
    boot = pd.DataFrame(boot)
    boot.to_csv("data/evaluation/field_level_paired.csv", index=False)
    verdict = "CONFIRMED" if len(boot) == 2 and (boot["lo"] > 0).all() else "NOT CONFIRMED"

    with pd.option_context("display.width", 230, "display.max_columns", 40, "display.float_format", "{:.3f}".format):
        print("\nun-jittered run:")
        print(res[res.sigma_db == 0].drop(columns=["sigma_db", "seed"]).to_string(index=False))
        jit = res[res.sigma_db > 0]
        if len(jit):
            print("\njittered runs (min / mean / max):")
            print(jit.groupby("fold")[["auc_field", "auc_area", "within_box_field", "caught5_field", "caught5_area"]]
                  .agg(["min", "mean", "max"]).to_string())
        print("\npaired tile bootstrap, field minus area (un-jittered):")
        print(boot.to_string(index=False))
    print(f"\nVERDICT (field model minus area score, both years, 95% interval above 0): {verdict}")

    if S2_WATER.exists():
        wat = pd.read_csv(S2_WATER)
        wat["window_id"] = wat["window_id"].astype(str)
        wat = wat[wat["clear_wet"].fillna(0) >= V2_MIN_CLEAR].dropna(subset=["wet"])
        wat["s2_not_planted"] = (wat["wet"] < -V2_FLOOD_MARGIN).astype(int)
        s2 = det.merge(wat[["field", "window_id", "s2_not_planted"]], on=["field", "window_id"])
        s2 = s2.assign(y=s2["s2_not_planted"])
        print(f"\nSentinel-2 check: {len(s2)} test field-seasons with a verdict, {int(s2['y'].sum())} not planted per S2")
        out = []
        for fold, g in list(s2.groupby("fold")) + [("both", s2)]:
            g = g.reset_index(drop=True)
            a_f = _wauc(g["y"].to_numpy(), g["prob_field"].to_numpy(), g["window_id"].to_numpy())
            a_a = _wauc(g["y"].to_numpy(), g["prob_area"].to_numpy(), g["window_id"].to_numpy())
            lo, hi, share, n = _tile_boot(g, diff)
            out.append({"fold": fold, "rows": len(g), "not_planted": int(g["y"].sum()), "auc_field": a_f,
                        "auc_area": a_a, "diff_lo": lo, "diff_hi": hi, "share_above_0": share, "tiles": n})
        out = pd.DataFrame(out)
        out.to_csv("data/evaluation/field_level_s2.csv", index=False)
        with pd.option_context("display.width", 200, "display.float_format", "{:.3f}".format):
            print(out.to_string(index=False))


if __name__ == "__main__":
    stage = sys.argv[1]
    if stage == "fields":
        fields()
    elif stage == "extract":
        extract(int(sys.argv[2]), int(sys.argv[3]))
    elif stage == "time":
        time_sample(int(sys.argv[2]))
    elif stage == "run":
        import argparse
        ap = argparse.ArgumentParser()
        ap.add_argument("stage")
        ap.add_argument("--runs", type=int, default=3)
        ap.add_argument("--workers", type=int, default=4)
        a = ap.parse_args()
        run(a.runs, a.workers)
    elif stage == "tables":
        tables(int(sys.argv[2]) if len(sys.argv) > 2 else 3)
    elif stage == "s2water":
        s2water()
    elif stage == "analyse":
        analyse()
    else:
        raise SystemExit(f"unknown stage {stage}")
