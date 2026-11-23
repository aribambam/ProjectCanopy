"""The served block model's score for a new applicant's block (2026-11-22).

A new applicant has no block among the 584. Their block is the 250 m square centred on their main field (the largest
the officer saved), the same size as every served block. Its radar is pulled from Earth Engine (canopy.data.drawn_plot,
ending where the served archive ends) and scored the way run_layer9 scored the 584: trailing measurements at the
served cutoff, the block's own season labels (run_layer6's windows and rule) for prior_missed and routing, the same
routing rules, the served CNN, and the drivers against the same typical curve.

Two parts are shared across blocks rather than read from the new block: the regional planting calendar that
calendar_synchrony_days is measured against (pooled over every registry block at the cutoff) and the typical curve
the drivers compare with (the 584 scored at the cutoff). Both are built once (build_block_calendar, run by
notebooks/outline_calendar.py) and the new block is measured against them; one more block would not move them.

tests/test_new_applicant.py checks that scoring a served block's own series this way gives its served score.
The new applicant is NOT added to the 584: their rank is where their score would fall among them.
"""

import json
import pickle

import numpy as np
import pandas as pd

from canopy.models import sequence as S
from canopy.reports.confidence import ROUTE_AUTO, assign_routes
from canopy.reports.field_scoring import field_routing_inputs
from canopy.reports.outline_scoring import _window_medians
from canopy.reports.scoring import (N_CURVE_STRETCHES, N_TOP_DRIVERS, SCALAR_COLUMNS, SCORES_DIR, load_served_cnn,
                                     serving_inputs)

BLOCK_CALENDAR_PATH = SCORES_DIR / "block_calendar.json"
BLOCK_WINDOWS_PATH = SCORES_DIR / "block_windows.pkl"
BLOCK_TYPICAL_PATH = SCORES_DIR / "block_typical_curve.npy"
EXCLUDED_PATH = SCORES_DIR / "excluded_drivers.json"
FEATURES_PATH = "data/features/agricultural_features_mada.csv"
NAME = "new_block"

_cache = {}


def _served_pool():
    """The registry blocks with radar, their series and the served cutoff (as run_layer5 / run_layer9)."""
    from canopy.data.plots import load_mada_candidates
    from canopy.reports.api import TIMESERIES_DIR
    from canopy.reports.scoring import serving_cutoff
    plots = load_mada_candidates()
    ts = {n: pd.read_parquet(TIMESERIES_DIR / f"{n}.parquet") for n in plots["name"]
          if (TIMESERIES_DIR / f"{n}.parquet").exists()}
    return plots[plots["name"].isin(ts)].reset_index(drop=True), ts, serving_cutoff(ts)


def build_block_calendar(log=print) -> dict:
    """The served blocks' planting calendar at the cutoff, run_layer6's season windows and the 584's typical curve."""
    from canopy.evaluation import fields as FL
    from canopy.features.seasons import detect_plot_seasons
    from canopy.labels import training as TR
    from canopy.labels.windows import align_windows, detect_regional_windows
    import importlib.util
    import sys
    from pathlib import Path

    plots, ts, cutoff = _served_pool()
    log(f"  {len(plots)} blocks, cutoff {cutoff.date()}")
    with FL._pooled_synchrony() as (events, _):
        TR.compute_trailing_features(plots, {}, ts, cutoff)
    cal = {"cutoff": str(cutoff.date()), "n_blocks": len(plots), "medians": _window_medians(events[cutoff])}
    BLOCK_CALENDAR_PATH.write_text(json.dumps(cal, indent=1))

    # run_layer6's windows: pooled canonical events of every block, detected and aligned the same way
    spec = importlib.util.spec_from_file_location("run_layer6", Path("notebooks/run_layer6.py"))
    L6 = importlib.util.module_from_spec(spec)
    sys.path.insert(0, "src")
    spec.loader.exec_module(L6)
    seasons = {n: detect_plot_seasons(ts[n])[0] for n in plots["name"]}
    windows, _ = detect_regional_windows(L6.pooled_canonical_events(plots, seasons), L6.ARCHIVE_START)
    windows, _ = align_windows(windows)
    BLOCK_WINDOWS_PATH.write_bytes(pickle.dumps(windows))

    served = pd.read_csv(FEATURES_PATH)["plot"]
    typical = S.typical_curve(np.stack([S.sequence(ts[n], cutoff) for n in served]))
    np.save(BLOCK_TYPICAL_PATH, typical)
    log(f"  calendar: {len(cal['medians'])} windows; season windows: {len(windows)}; typical curve of {len(served)} blocks")
    return cal


def _setup():
    if not _cache:
        if not (BLOCK_CALENDAR_PATH.exists() and BLOCK_WINDOWS_PATH.exists() and BLOCK_TYPICAL_PATH.exists()):
            raise FileNotFoundError("Block calendar not built -- run notebooks/outline_calendar.py first.")
        ens, meta = load_served_cnn()
        excluded = json.loads(EXCLUDED_PATH.read_text()).get("excluded_features", []) if EXCLUDED_PATH.exists() else []
        _cache.update(ens=ens, meta=meta, cal=json.loads(BLOCK_CALENDAR_PATH.read_text()),
                      windows=pickle.loads(BLOCK_WINDOWS_PATH.read_bytes()), typical=np.load(BLOCK_TYPICAL_PATH),
                      excluded=excluded)
    return _cache


def block_labels(ts: pd.DataFrame, name: str = NAME) -> pd.DataFrame:
    """One block's season labels, as run_layer6 labels the served blocks."""
    from canopy.features.seasons import detect_plot_seasons
    from canopy.labels.proxy_labels import build_season_labels
    C = _setup()
    plots = pd.DataFrame({"name": [name], "role": ["paddy_candidate"], "note": [""], "lat": [np.nan], "lon": [np.nan]})
    return build_season_labels(plots, {name: detect_plot_seasons(ts)[0]}, {name: ts}, C["windows"])


def season_history(labels: pd.DataFrame) -> list:
    """The block's season verdicts as a case shows them (api.case_file): windows from 20 Mar 2026 stay sealed (E4)."""
    from canopy.reports.api import EXCLUDED_WINDOWS
    from canopy.reports.served import before_seal
    lab = labels[labels["window_start"].astype(str).map(before_seal)]
    return [{"window_start": str(r.window_start)[:10], "window_end": str(r.window_end)[:10], "distress": bool(r.label),
             "reasons": [] if r.criteria_flags in ("none", None) else str(r.criteria_flags).split(","),
             "excluded_from_training": r.window_id in EXCLUDED_WINDOWS} for r in lab.itertuples()]


def planting_events(events: list) -> list:
    """The plantings detected on the block, as a case's radar chart draws them; those from 2026 stay sealed (E4)."""
    from canopy.reports.served import before_seal
    out = []
    for e in events:
        d = str(e.get("transplant_date"))[:10]
        if before_seal(d):
            out.append({"transplant_date": d, "length_days": float(e.get("length_days") or 0), "status": e.get("status")})
    return out


def block_events(ts: pd.DataFrame) -> list:
    """The detected plantings alone (for a block scored before they were kept with the score, 2026-11-23)."""
    from canopy.labels import training as TR
    C = _setup()
    plots = pd.DataFrame({"name": [NAME], "role": ["paddy_candidate"], "note": [""]})
    _, per_plot, _ = TR.compute_trailing_features(plots, {}, {NAME: ts}, pd.Timestamp(C["cal"]["cutoff"]))
    return planting_events(per_plot[NAME].get("events", []))


def score_block(ts: pd.DataFrame) -> dict:
    """{route, route_reasons, p_distress, drivers[(feature, log-odds)], cutoff} for one block's radar series."""
    from canopy.evaluation import fields as FL
    from canopy.labels import training as TR
    C = _setup()
    cutoff = pd.Timestamp(C["cal"]["cutoff"])
    series = {NAME: ts}
    plots = pd.DataFrame({"name": [NAME], "role": ["paddy_candidate"], "note": [""]})
    with FL._pooled_synchrony() as (events, _):
        feats, per_plot, max_used = TR.compute_trailing_features(plots, {}, series, cutoff)
    TR.assert_no_leakage(max_used, cutoff, context="new applicant block features")
    devs = [min(abs(e["transplant_date"].toordinal() - m) for m in C["cal"]["medians"]) for e in events[cutoff][NAME]]
    feats["calendar_synchrony_days"] = float(np.mean(devs)) if devs else 0.0
    labels = block_labels(ts)

    route = assign_routes(field_routing_inputs(feats, series, labels)).iloc[0]
    plantings = sorted(e["transplant_date"] for e in events[cutoff][NAME])
    out = {"route": route["route"], "route_reasons": route["route_reasons"], "p_distress": None, "drivers": [],
           "cutoff": C["cal"]["cutoff"], "seasons": int(feats["n_canonical_events"].iloc[0]),
           "history": season_history(labels), "events": planting_events(per_plot[NAME].get("events", [])),
           "last_planting": plantings[-1].date().isoformat() if plantings else None}
    if out["route"] != ROUTE_AUTO:
        return out
    seqs, scalars = serving_inputs(feats, series, labels, cutoff)
    contrib = S.explain(C["ens"], seqs, scalars, SCALAR_COLUMNS, cutoff, n_stretches=N_CURVE_STRETCHES,
                        typical=C["typical"])
    margin = float(contrib.pop("margin").iloc[0])
    r = contrib.iloc[0].drop(labels=[c for c in C["excluded"] if c in contrib.columns])
    top = r.abs().sort_values(ascending=False).index[:N_TOP_DRIVERS]
    out.update(p_distress=1.0 / (1.0 + np.exp(-margin)), drivers=[(f, float(r[f])) for f in top])
    return out
