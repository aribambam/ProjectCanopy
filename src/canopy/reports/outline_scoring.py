"""The field model's score for one outline an officer saved to a case (2026-11-22).

The field layer (canopy.reports.field_scoring) scores the Sentinel-2 outlines inside each production block. When an
officer saves their own outline to a case (dashboard plot check, "Use for this case"), the same model scores it, the
same way: the outline's own radar (canopy.data.drawn_plot.radar_series, ending where the block's radar ends),
measurements at the field layer's cutoff, its own label history, the same routing rules, the same networks.

One part is shared across fields rather than read from the outline: the regional planting calendar that
calendar_synchrony_days is measured against. The field layer pools it over all 24,098 field outlines; it is built
once here (build_calendar) and the new outline is measured against it. One more field would not move it. Likewise
the drivers: each curve stretch is compared with the typical curve of the production fields scored at the cutoff
(the batch the field layer explains against), saved by build_calendar.

Caveats, shown on the case:
  - the field model was tested on the Sentinel-2 outlines, not on hand-drawn ones;
  - the lending decision stays the block's, as for every field score;
  - an outline whose own record fails the routing rules, or whose block is held back, gets no figure.
"""

import json
import pickle

import numpy as np
import pandas as pd

from canopy.evaluation import fields as FL
from canopy.evaluation import robustness as R
from canopy.models import sequence as S
from canopy.reports.confidence import ROUTE_AUTO, assign_routes
from canopy.reports.field_scoring import FIELD_META_PATH, field_routing_inputs, load_field_cnn
from canopy.reports.scoring import N_CURVE_STRETCHES, N_TOP_DRIVERS, SCALAR_COLUMNS, SCORES_DIR, serving_inputs

CALENDAR_PATH = SCORES_DIR / "field_calendar.json"
WINDOWS_PATH = SCORES_DIR / "served_windows.pkl"
TYPICAL_PATH = SCORES_DIR / "field_typical_curve.npy"
NAME = "drawn"

_cache = {}


def _window_medians(events: dict) -> list:
    """The regional planting windows' median days, as in credit_features.compute_calendar_synchrony."""
    from canopy.features.credit_features import REGIONAL_WINDOW_TOLERANCE_DAYS
    pooled = sorted(e["transplant_date"] for ev in events.values() for e in ev)
    windows = []
    for d in pooled:
        for w in windows:
            if abs((w[0] - d).days) <= REGIONAL_WINDOW_TOLERANCE_DAYS:
                w.append(d)
                break
        else:
            windows.append([d])
    return [float(np.median([d.toordinal() for d in w])) for w in windows]


def build_calendar(log=print) -> dict:
    """Pools every field outline's planting dates at the field layer's cutoff (a few minutes, once per refit) and
    saves the calendar, plus the served season windows the label history needs."""
    from canopy.labels import training as TR
    cutoff = pd.Timestamp(json.loads(FIELD_META_PATH.read_text())["cutoff"])
    _, ts = FL.load_field_series()
    plots = pd.DataFrame({"name": sorted(ts)}).assign(role="field", note="")
    cap = R.LabelRule().max_season_days
    with FL._pooled_synchrony() as (events, _):
        for k in range(0, len(plots), FL.TABLE_CHUNK):
            TR.compute_trailing_features(plots.iloc[k:k + FL.TABLE_CHUNK].reset_index(drop=True), {}, ts, cutoff,
                                         max_season_days=cap)
            log(f"  chunk {k // FL.TABLE_CHUNK + 1}/{-(-len(plots) // FL.TABLE_CHUNK)}")
    cal = {"cutoff": str(cutoff.date()), "n_fields": len(plots), "medians": _window_medians(events[cutoff])}
    CALENDAR_PATH.write_text(json.dumps(cal, indent=1))
    build_typical(ts, cutoff)
    t = R.variant_tables(R.Variant("served", "data/timeseries"), 0.0, 0)
    WINDOWS_PATH.write_bytes(pickle.dumps(t.windows))
    return cal


def build_typical(ts: dict = None, cutoff=None) -> np.ndarray:
    """The typical curve of the production fields at the cutoff, as S.explain computes it for the field layer."""
    cat = FL.field_catalogue()
    if ts is None:
        _, ts = FL.load_field_series()
    if cutoff is None:
        cutoff = pd.Timestamp(json.loads(FIELD_META_PATH.read_text())["cutoff"])
    prod = sorted(n for n in ts if cat[n]["pool"] == "production")
    typical = S.typical_curve(np.stack([S.sequence(ts[n], cutoff) for n in prod]))
    np.save(TYPICAL_PATH, typical)
    return typical


def _setup():
    if not _cache:
        if not (CALENDAR_PATH.exists() and WINDOWS_PATH.exists() and TYPICAL_PATH.exists()):
            raise FileNotFoundError("Field calendar not built -- run notebooks/outline_calendar.py first.")
        ens, meta = load_field_cnn()
        fmeta = json.loads(FIELD_META_PATH.read_text())
        _cache.update(ens=ens, cal=json.loads(CALENDAR_PATH.read_text()), windows=pickle.loads(WINDOWS_PATH.read_bytes()),
                      excluded=fmeta.get("excluded_drivers", []), typical=np.load(TYPICAL_PATH))
    return _cache


def score_outline(ts: pd.DataFrame, block_route: str) -> dict:
    """{route, route_reasons, p_distress, drivers[(feature, log-odds)]} for one outline's radar series.
    block_route: the route of the block the outline sits in (a held-back block holds its fields back too)."""
    from canopy.labels import training as TR
    C = _setup()
    cutoff = pd.Timestamp(C["cal"]["cutoff"])
    series = {NAME: ts}
    plots = pd.DataFrame({"name": [NAME]}).assign(role="field", note="")
    with FL._pooled_synchrony() as (events, _):
        feats, _, max_used = TR.compute_trailing_features(plots, {}, series, cutoff,
                                                          max_season_days=R.LabelRule().max_season_days)
    TR.assert_no_leakage(max_used, cutoff, context="drawn outline features")
    devs = [min(abs(e["transplant_date"].toordinal() - m) for m in C["cal"]["medians"]) for e in events[cutoff][NAME]]
    feats["calendar_synchrony_days"] = float(np.mean(devs)) if devs else 0.0
    labels, _, _ = FL.field_labels(plots.assign(lat=np.nan, lon=np.nan), series, C["windows"], R.LabelRule())

    route = assign_routes(field_routing_inputs(feats, series, labels)).iloc[0]
    out = {"route": route["route"], "route_reasons": route["route_reasons"], "p_distress": None, "drivers": [],
           "cutoff": C["cal"]["cutoff"]}
    if block_route != ROUTE_AUTO:
        out.update(route="manual_review", route_reasons="its block is held back for review")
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
