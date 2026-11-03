"""Per-field series, answer key and training table (Fields of The World
outlines inside the 250 m squares).

Moved here from notebooks/field_level_test.py (2026-10-16) unchanged, so the
served field layer (canopy.reports.field_scoring) builds its inputs exactly as
the pre-registered field-level test did. See that script's header for the
design and docs/execution-notes.md (2026-10-14) for the result.

Answer key per field: the production label rule on the field's own radar,
except that a missed season counts as bad only if the plot-level planting
rule (v2, 2026-10-11) also finds no planting; otherwise the field-season is
unlabelled.

Outline set: CANOPY_FIELD_SET (see FIELD_SET). Default "s2" (served since 2026-10-20, the
set that passed the field-level test); the S2 set lives in data/fieldlevel_s2 and its
evaluation files carry the suffix _s2outlines. CANOPY_FIELD_SET=ftw reproduces the
2026-10-14 FTW run.

Memory: tables over all ~25,000 fields are built in chunks of TABLE_CHUNK
fields (the one-pass build peaked at 10.7 GB). Every CNN input is per field
except calendar_synchrony_days, which pools all fields' planting dates at
each cutoff; the chunks record those dates and synchrony is recomputed over
all fields afterwards, so the result equals the one-pass build. The
neighbour peer_* columns (not CNN inputs) are left NaN.
"""

import gc
import json
import os
from contextlib import contextmanager
from pathlib import Path

import numpy as np
import pandas as pd

# Which outlines: "ftw" (Fields of The World, the 2026-10-14 test) or "s2" (multi-date
# Sentinel-2 segments, notebooks/s2_outlines.py, 2026-10-19; served from 2026-10-20).
FIELD_SET = os.environ.get("CANOPY_FIELD_SET", "s2")
assert FIELD_SET in ("ftw", "s2"), FIELD_SET
OUT = Path({"ftw": "data/fieldlevel", "s2": "data/fieldlevel_s2"}[FIELD_SET])
EVAL_SUFFIX = {"ftw": "", "s2": "_s2outlines"}[FIELD_SET]
FIELDS = OUT / "fields.json"
S1_DIR = OUT / "s1"
TABLES = OUT / "tables"
TABLES_SERVING = OUT / "tables_serving90"      # stage P: inputs at the decision date, current labels
TABLE_CHUNK = 2000
FIELD_JITTER_OFFSET = 400_000
# plot_level_planting_v2 chosen rule (2026-10-11)
V2_DIP, V2_RISE, V2_LEAD, V2_REGROW = -22.0, 3.0, 30, 120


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


def field_catalogue() -> dict:
    """{field: {box, pool, area_ha, ftw_id, confidence, lon, lat, geometry}}."""
    return json.loads(FIELDS.read_text())


def load_field_series() -> tuple:
    f = field_catalogue()
    have = {p.stem for p in S1_DIR.glob("*.parquet")}
    names = [n for n in f if n in have]
    meta = pd.DataFrame([{"name": n, "lat": f[n]["lat"], "lon": f[n]["lon"], "box": f[n]["box"], "pool": f[n]["pool"]}
                         for n in names])
    return meta, {n: pd.read_parquet(S1_DIR / f"{n}.parquet") for n in names}


def field_labels(plots, ts, windows, rule) -> tuple:
    """(labels, seasons, counts): the per-field answer key for these fields."""
    from canopy.features.seasons import detect_plot_seasons
    from canopy.labels.proxy_labels import build_season_labels
    cap = rule.max_season_days
    seasons = {n: detect_plot_seasons(ts[n], cap)[0] for n in plots["name"]}
    labels = build_season_labels(plots, seasons, ts, windows, max_season_days=cap,
                                 exclude_flooded_overlong=rule.exclude_flooded_overlong,
                                 exclude_flooded_shortfall=rule.exclude_flooded_shortfall,
                                 same_track_amplitude=rule.same_track_amplitude,
                                 exclude_flooded_no_harvest=rule.exclude_flooded_no_harvest,
                                 exclude_merged_season=rule.exclude_merged_season)
    missed = labels["criteria_flags"] == "missed_season"
    planted = np.array([v2_planted(ts[r.plot], r.window_start, r.window_end) if m else False
                        for r, m in zip(labels.itertuples(index=False), missed)], dtype=bool)
    counts = np.array([len(labels), int(missed.sum()), int(planted.sum())])
    return labels[~planted].reset_index(drop=True), seasons, counts


def _features_at_decision_date(tab, plots, ts, lead, rule) -> None:
    """serving_consistent.features_at, for fields: it goes through the module attribute so the pooled-synchrony
    recorder sees every decision date. calendar_synchrony_days is overwritten afterwards, pooled over all fields."""
    from canopy.labels import training as TR
    from canopy.models.dataset import AGRONOMIC_FEATURES
    for start, idx in tab.groupby(pd.to_datetime(tab["window_start"])).groups.items():
        d = start - lead
        feat, _, max_used = TR.compute_trailing_features(plots, {}, ts, d, max_season_days=rule.max_season_days)
        TR.assert_no_leakage(max_used, d, context=f"field features at {d.date()}")
        feat = feat.set_index("plot")
        for col in AGRONOMIC_FEATURES:
            tab.loc[idx, col] = tab.loc[idx, "plot"].map(feat[col]).to_numpy()


def _field_table_part(plots, ts, t, rule, lead=None) -> tuple:
    from canopy.evaluation import robustness as R
    from canopy.evaluation import serving_consistent as SC
    from canopy.labels.training import build_training_table
    labels, seasons, counts = field_labels(plots, ts, t.windows, rule)
    tab = build_training_table(plots, seasons, ts, labels, t.windows, log=lambda *_: None,
                               max_season_days=rule.max_season_days)
    if lead is None:
        R.add_label_history(tab, labels)
    else:
        _features_at_decision_date(tab, plots, ts, lead, rule)
        SC.history_at(tab, labels, lead)
    return tab, counts


@contextmanager
def _pooled_synchrony():
    """While active, trailing-feature builds record every field's planting
    dates per cutoff (yielded dict cutoff -> {field: events}) and skip the
    neighbour peer features."""
    from canopy.features import credit_features as CF
    from canopy.labels import training as TR
    events = {}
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
        yield events, recording
    finally:
        TR.compute_trailing_features, CF.compute_peer_features = orig_trailing, orig_peers


def _synchrony(events: dict, names: list) -> dict:
    from canopy.features import credit_features as CF
    out = {}
    for cutoff, ev in events.items():
        assert len(ev) == len(names), f"cutoff {cutoff.date()}: dates for {len(ev)} of {len(names)} fields"
        out[cutoff] = CF.compute_calendar_synchrony(ev, names, names)
    return out


def field_table(t, sigma: float, seed: int, log=print, chunk: int = TABLE_CHUNK, lead: pd.Timedelta = None) -> tuple:
    """Training table for every extracted field, aligned to t (a
    VariantTables) like dense.dense_table, with the v2 missed-season check.
    Returns (table, jittered series, label counts). Jitter is applied to all
    fields first so the noise draws match the one-pass build.
    lead (stage P): measurements, synchrony and label history taken at
    window_start - lead instead of at the window start."""
    from canopy.evaluation import robustness as R
    meta, ts = load_field_series()
    ts = R.jitter(ts, sigma, seed + FIELD_JITTER_OFFSET)
    rule = R.LabelRule()
    plots = meta[["name", "lat", "lon"]].assign(role="field", note="")
    with _pooled_synchrony() as (events, recording):
        parts, total = [], np.zeros(3, dtype=int)
        for k in range(0, len(plots), chunk):
            part, c = _field_table_part(plots.iloc[k:k + chunk].reset_index(drop=True), ts, t, rule, lead)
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
    tab = pd.concat(parts, ignore_index=True)
    at = lambda w: pd.Timestamp(w) - (lead if lead is not None else pd.Timedelta(0))
    needed = {at(w) for w in tab["window_start"].unique()}
    sync = _synchrony({k: v for k, v in events.items() if k in needed}, plots["name"].tolist())
    tab["calendar_synchrony_days"] = [sync[at(w)][p] for p, w in zip(tab["plot"], tab["window_start"])]

    counts = dict(zip(["labels", "missed_detector", "missed_dropped_v2"], map(int, total)))
    R._rename_windows([tab], t.mapping)
    tab["box"] = tab["plot"].map(meta.set_index("name")["box"])
    tab["pool"] = tab["plot"].map(meta.set_index("name")["pool"])
    log(f"  fields: {counts}; table {len(tab)} rows, {int(tab['label'].sum())} bad")
    return tab, ts, counts


def table_path(sigma: float, seed: int, tables: Path = TABLES) -> Path:
    return tables / f"sigma{sigma}_seed{seed}.pkl"


def serving_field_features(ts: dict, names: list, cutoff, chunk: int = TABLE_CHUNK, log=print) -> pd.DataFrame:
    """Today's measurements for `names`, defined as every training row: trailing
    features at `cutoff`, with calendar synchrony pooled over ALL fields in
    `ts` (as in training)."""
    from canopy.evaluation import robustness as R
    from canopy.labels import training as TR
    cap = R.LabelRule().max_season_days
    plots = pd.DataFrame({"name": list(ts)}).assign(role="field", note="")
    want = set(names)
    cutoff = pd.Timestamp(cutoff)
    with _pooled_synchrony() as (events, _):
        parts = []
        for k in range(0, len(plots), chunk):
            csv_df, _, max_used = TR.compute_trailing_features(plots.iloc[k:k + chunk].reset_index(drop=True),
                                                               {}, ts, cutoff, max_season_days=cap)
            TR.assert_no_leakage(max_used, cutoff, context="field serving features")
            parts.append(csv_df[csv_df["plot"].isin(want)])
            gc.collect()
            log(f"    chunk {k // chunk + 1}/{-(-len(plots) // chunk)}")
    feats = pd.concat(parts, ignore_index=True)
    sync = _synchrony(events, plots["name"].tolist())[cutoff]
    feats["calendar_synchrony_days"] = feats["plot"].map(sync)
    return feats.set_index("plot").loc[names].reset_index()
