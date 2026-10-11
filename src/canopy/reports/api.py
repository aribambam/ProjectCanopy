"""Task 9d: minimal FastAPI backend for the Layer 3 demo dashboard.

No GEE calls at serve time for anything that scores, explains or routes —
those endpoints read only local artifacts already produced by
notebooks/run_layer9.py (data/scores/*, cached VH figures under
data/figures/mada/). If those artifacts don't exist yet, run that script
first. The one exception is the optional Sentinel-2 time-lapse
(/api/plots/{name}/imagery), a manual-check aid that fetches from Earth
Engine on first request and caches under data/imagery/.
"""

import json
from pathlib import Path

import re

import numpy as np
import pandas as pd
from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles

SCORES_DIR = Path("data/scores")
FIGURES_MADA_DIR = Path("data/figures/mada")
WEB_DIR = Path(__file__).resolve().parent / "web"

app = FastAPI(title="Project Canopy — Layer 3 demo (thin, not a product)")


def _load_data():
    scores_path = SCORES_DIR / "scores.csv"
    narratives_path = SCORES_DIR / "narratives.json"
    shap_path = SCORES_DIR / "shap_full.csv"
    if not (scores_path.exists() and narratives_path.exists() and shap_path.exists()):
        raise HTTPException(503, "Scoring artifacts not found — run `.venv/bin/python notebooks/run_layer9.py` first.")
    scores = pd.read_csv(scores_path)
    narratives = json.loads(narratives_path.read_text())
    shap_full = pd.read_csv(shap_path).set_index("plot")

    excluded_path = SCORES_DIR / "excluded_drivers.json"
    excluded = json.loads(excluded_path.read_text())["excluded_features"] if excluded_path.exists() else []
    shap_full = shap_full.drop(columns=[c for c in excluded if c in shap_full.columns])
    return scores, narratives, shap_full


def _clean(value):
    return None if pd.isna(value) else value


@app.get("/api/plots")
def list_plots():
    scores, _narratives, _shap = _load_data()
    return [
        {
            "plot": row["plot"],
            "p_distress": _clean(round(row["p_distress"], 4)) if not pd.isna(row["p_distress"]) else None,
            "risk_level": _clean(row["risk_level"]),
            "route": row["route"],
            "top_driver": row["driver_1_feature"],
            "worked_example": _clean(row["worked_example"]),
        }
        for _, row in scores.iterrows()
    ]


@app.get("/api/plots/{name}")
def plot_detail(name: str):
    scores, narratives, shap_full = _load_data()
    if name not in narratives:
        raise HTTPException(404, f"plot {name} not found")
    row = scores[scores["plot"] == name].iloc[0]
    narrative = narratives[name]

    top5 = []
    if name in shap_full.index:
        shap_row = shap_full.loc[name]
        ranked = shap_row.abs().sort_values(ascending=False).head(5)
        top5 = [{"feature": f, "shap_value": float(shap_row[f])} for f in ranked.index]

    image_name = f"seasons_{name}.png"
    image_url = f"/figures/{image_name}" if (FIGURES_MADA_DIR / image_name).exists() else None

    return {
        "plot": name,
        "p_distress": _clean(round(row["p_distress"], 4)) if not pd.isna(row["p_distress"]) else None,
        "risk_level": narrative["risk_level"],
        "route": row["route"],
        "route_reasons": row["route_reasons"],
        "narrative_text": narrative["text"],
        "top5_shap": top5,
        "image_url": image_url,
        "worked_example": _clean(row["worked_example"]),
    }


# ---------------------------------------------------------------------------
# Portfolio + case-file endpoints (dashboard v2). Still read-only, still local
# artifacts only. Withheld (manual_review) plots never receive a score, a rank,
# or SHAP values from these endpoints -- shap_full.csv holds rows for them,
# so the filtering below is load-bearing, not cosmetic.
# ---------------------------------------------------------------------------

PLOTS_REGISTRY = Path("config/plots_mada.csv")
FEATURES_DIR = Path("data/features/mada")
TIMESERIES_DIR = Path("data/timeseries")
LABELS_PATH = Path("data/labels/season_labels.csv")
ECONOMICS_SUMMARY = Path("data/economics/summary.json")
MODEL_META = Path("data/models/xgboost_11feat.meta.json")

# Window excluded from training by Mastermind ruling (sparse single-satellite
# coverage contaminated the label mechanism) -- shown, but marked as such.
EXCLUDED_WINDOWS = {"2022-10-04"}


def _logit(p):
    return float(np.log(p / (1 - p)))


def _portfolio_frame():
    scores, _narratives, _shap = _load_data()
    registry = pd.read_csv(PLOTS_REGISTRY, comment="#")[["name", "lat", "lon", "note"]]
    # Sampling recorded each box's ESA WorldCover (2021) cropland share in the
    # note; surfaced as the land check.
    registry["cropland_pct"] = registry["note"].map(
        lambda n: float(m.group(1)) if (m := re.search(r"cropland ([\d.]+)%", str(n))) else None
    )
    registry = registry.drop(columns="note")
    df = scores.merge(registry, left_on="plot", right_on="name", how="left").drop(columns="name")
    auto = df["route"] == "auto"
    # Rank 1 = highest risk among scored plots. Rank, not the raw score, is the
    # primary display: raw scores are uncalibrated (class-weighted training).
    df.loc[auto, "risk_rank"] = df.loc[auto, "p_distress"].rank(ascending=False, method="first")
    return df


HEADLINE_SUMMARY = Path("data/evaluation/robustness_headline_summary.csv")
HEADLINE_VARIANT = "production"
HEADLINE_DECLINE_SHARE = 0.05


@app.get("/api/portfolio")
def portfolio():
    df = _portfolio_frame()
    n_scored = int((df["route"] == "auto").sum())
    # Default = the pre-set "decline the riskiest 5%" policy, with its tested
    # outcome from the robustness harness on the fields production scores
    # (since 2026-10-09; previously a single-run, test-set-optimised share).
    default_rate, holdout_policy = 1 - HEADLINE_DECLINE_SHARE, None
    if HEADLINE_SUMMARY.exists():
        h = pd.read_csv(HEADLINE_SUMMARY)
        h = h[h["variant"] == HEADLINE_VARIANT].set_index("fold")
        holdout_policy = {"declined_share": HEADLINE_DECLINE_SHARE,
                          "caught": {f: float(h.at[f, "caught_5_served_mean"]) for f in h.index},
                          "profit_lift": {f: float(h.at[f, "profit_lift_5_served_mean"]) for f in h.index},
                          "runs": int(h["runs"].min())}
    plots = []
    for _, row in df.iterrows():
        scored = row["route"] == "auto"
        plots.append({
            "plot": row["plot"],
            "lat": _clean(row["lat"]),
            "lon": _clean(row["lon"]),
            "route": row["route"],
            "route_reasons": None if scored else row["route_reasons"],
            "p_distress": round(float(row["p_distress"]), 4) if scored else None,
            "risk_level": row["risk_level"] if scored else None,
            "risk_rank": int(row["risk_rank"]) if scored else None,
            "top_driver": row["driver_1_feature"] if scored else None,
            "top_driver_shap": round(float(row["driver_1_shap"]), 4) if scored else None,
            "worked_example": _clean(row["worked_example"]),
        })
    return {
        "n_plots": len(df),
        "n_scored": n_scored,
        "n_review": len(df) - n_scored,
        "default_approval_rate": default_rate,
        "holdout_policy": holdout_policy,
        "plots": plots,
    }


@app.get("/api/plots/{name}/case")
def case_file(name: str):
    df = _portfolio_frame()
    match = df[df["plot"] == name]
    if match.empty:
        raise HTTPException(404, f"plot {name} not found")
    row = match.iloc[0]
    scored = row["route"] == "auto"
    _scores, narratives, _shap = _load_data()
    shap_all = pd.read_csv(SCORES_DIR / "shap_full.csv").set_index("plot")
    excluded = []
    excluded_path = SCORES_DIR / "excluded_drivers.json"
    if excluded_path.exists():
        excluded = json.loads(excluded_path.read_text())["excluded_features"]

    feats = json.loads((FEATURES_DIR / f"{name}.json").read_text())
    all_feats = pd.DataFrame(
        [json.loads(p.read_text()) for p in sorted(FEATURES_DIR.glob("*.json"))]
    ).set_index("plot")
    scored_ids = df.loc[df["route"] == "auto", "plot"]
    feature_columns = json.loads(MODEL_META.read_text())["feature_columns"]

    measurements = []
    for f in feature_columns:
        pool = all_feats.loc[scored_ids, f].astype(float)
        value = float(feats[f])
        measurements.append({
            "feature": f,
            "value": value,
            "pool_min": float(pool.min()),
            "pool_max": float(pool.max()),
            "pool_median": float(pool.median()),
            "percentile": float((pool < value).mean() * 100),
            "constant_in_batch": f in excluded,
        })

    ts = pd.read_parquet(TIMESERIES_DIR / f"{name}.parquet")
    radar = [
        {"date": d.strftime("%Y-%m-%d"), "vh": round(float(vh), 3), "orbit": f"{op}_{ro}"}
        for d, vh, op, ro in zip(ts["date"], ts["VH"], ts["orbit_pass"], ts["relative_orbit"])
    ]

    labels = pd.read_csv(LABELS_PATH)
    labels = labels[labels["plot"] == name]
    history = [
        {
            "window_start": r.window_start,
            "window_end": r.window_end,
            "distress": bool(r.label),
            "reasons": [] if r.criteria_flags == "none" else r.criteria_flags.split(","),
            "excluded_from_training": r.window_id in EXCLUDED_WINDOWS,
        }
        for r in labels.itertuples()
    ]

    out = {
        "plot": name,
        "lat": _clean(row["lat"]),
        "lon": _clean(row["lon"]),
        "route": row["route"],
        "route_reasons": row["route_reasons"],
        "cropland_pct": _clean(row["cropland_pct"]),
        "longest_gap_days": feats.get("longest_gap_days"),
        "n_canonical_events": feats.get("n_canonical_events"),
        "events": feats.get("events", []),
        "radar": radar,
        "history": history,
        "measurements": measurements,
        "narrative_text": narratives[name]["text"],
        "n_scored": int(len(scored_ids)),
        "worked_example": _clean(row["worked_example"]),
    }
    if scored:
        shap_row = shap_all.loc[name, feature_columns].astype(float)
        p = float(row["p_distress"])
        # TreeExplainer attributions are additive in log-odds:
        # logit(p) = base + sum(shap). Base is recovered rather than stored.
        base = _logit(p) - float(shap_row.sum())
        out.update({
            "p_distress": round(p, 4),
            "risk_level": row["risk_level"],
            "risk_rank": int(row["risk_rank"]),
            "shap_base_logodds": base,
            "shap": [{"feature": f, "logodds": float(shap_row[f])} for f in feature_columns],
        })
    return out


@app.get("/api/plots/{name}/pipeline")
def pipeline(name: str):
    from canopy.reports.pipeline_view import pipeline_for

    if not re.fullmatch(r"mada_\d{4}", name) or not (Path("data/timeseries") / f"{name}.parquet").exists():
        raise HTTPException(404, f"plot {name} not found")
    return pipeline_for(name)


@app.get("/api/monitoring")
def monitoring():
    """Mid-season monitoring score for the season under way (run_monitoring.py)."""
    path, meta_path = SCORES_DIR / "monitoring.csv", SCORES_DIR / "monitoring_meta.json"
    if not path.exists():
        raise HTTPException(503, "Monitoring scores not found -- run `notebooks/run_monitoring.py` first.")
    mon = pd.read_csv(path)
    reg = pd.read_csv(PLOTS_REGISTRY, comment="#")[["name", "lat", "lon"]].rename(columns={"name": "plot"})
    mon = mon.merge(reg, on="plot", how="left")
    rows = []
    for _, r in mon.iterrows():
        rows.append({k: _clean(r[k]) for k in ("plot", "lat", "lon", "route", "status", "days_to_flood",
                                                "rise_since_min_db", "flood_seen", "min_vh_db")}
                    | {"score": None if pd.isna(r["score"]) else round(float(r["score"]), 4),
                       "rank": None if pd.isna(r["rank"]) else int(r["rank"])})
    return {"meta": json.loads(meta_path.read_text()) if meta_path.exists() else {}, "plots": rows}


@app.get("/api/plots/{name}/s1view")
def s1view(name: str):
    from canopy.data.s1_view import build_s1_view  # lazy: keeps ee optional

    df = _portfolio_frame()
    match = df[df["plot"] == name]
    if match.empty:
        raise HTTPException(404, f"plot {name} not found")
    row = match.iloc[0]
    try:
        return build_s1_view(name, float(row["lon"]), float(row["lat"]))
    except Exception as exc:  # network / auth / quota / mismatch
        raise HTTPException(502, f"Couldn't build the radar view: {exc}")


@app.get("/api/plots/{name}/imagery")
def imagery(name: str):
    from canopy.data.timelapse import build_timelapse  # lazy: keeps ee optional

    df = _portfolio_frame()
    match = df[df["plot"] == name]
    if match.empty:
        raise HTTPException(404, f"plot {name} not found")
    row = match.iloc[0]
    try:
        manifest = build_timelapse(name, float(row["lon"]), float(row["lat"]), log=lambda *_: None)
    except Exception as exc:  # network / auth / quota
        raise HTTPException(502, f"Couldn't fetch imagery from Earth Engine: {exc}")
    for f in manifest["frames"]:
        f["url"] = f"/imagery/{name}/{f['file']}" if f["file"] else None
    return manifest


@app.get("/imagery/{name}/{file}")
def imagery_file(name: str, file: str):
    from fastapi.responses import FileResponse
    from canopy.data.timelapse import IMAGERY_DIR

    if not re.fullmatch(r"mada_\d{4}", name) or not re.fullmatch(r"\d{4}-\d{2}\.png", file):
        raise HTTPException(404)
    path = IMAGERY_DIR / name / file
    if not path.exists():
        raise HTTPException(404)
    return FileResponse(path, media_type="image/png")


# ---------------------------------------------------------------------------
# "Check a plot" (boundary pathway D, 2026-10-11). The officer draws or picks
# a plot outline; the plot's own planting history comes from its own radar
# (canopy.features.planting, fields >= 0.2 ha only), and the block score comes
# from the scored 250 m box the plot sits in, if any. The block score is never
# re-labelled as the plot's score.
# ---------------------------------------------------------------------------

MAX_DRAWN_HA = 50.0
MIN_DRAWN_HA = 0.01
EXTENT_PAD_DEG = 0.05
MAX_FTW_VIEW_DEG = 0.04
BOX_HALF_M = 125


def _mada_extent():
    reg = pd.read_csv(PLOTS_REGISTRY, comment="#")
    return (reg["lon"].min() - EXTENT_PAD_DEG, reg["lat"].min() - EXTENT_PAD_DEG,
            reg["lon"].max() + EXTENT_PAD_DEG, reg["lat"].max() + EXTENT_PAD_DEG)


def _label_windows():
    lab = pd.read_csv(LABELS_PATH)
    w = lab.groupby("window_id")[["window_start", "window_end"]].first().sort_index()
    return [(i, r.window_start, r.window_end) for i, r in w.iterrows()]


def _box_square(lat, lon):
    import shapely

    dlat = BOX_HALF_M / 111_320
    dlon = BOX_HALF_M / (111_320 * np.cos(np.radians(lat)))
    return shapely.box(lon - dlon, lat - dlat, lon + dlon, lat + dlat)


def _block_for(geom):
    """The scored box containing the plot's centre, else the nearest box (as
    context only, flagged as not this plot's block)."""
    from canopy.data.drawn_plot import area_ha

    df = _portfolio_frame()
    c = geom.centroid
    k = np.cos(np.radians(c.y))
    dist = np.hypot((df["lon"] - c.x) * 111_320 * k, (df["lat"] - c.y) * 111_320)
    row = df.loc[dist.idxmin()]
    square = _box_square(row["lat"], row["lon"])
    inside = bool(square.contains(c))
    scored = row["route"] == "auto"
    return {
        "plot": row["plot"], "inside": inside, "distance_m": round(float(dist.min())),
        "overlap_share": round(area_ha(geom.intersection(square)) / area_ha(geom), 3) if inside else 0.0,
        "lat": float(row["lat"]), "lon": float(row["lon"]),
        "route": row["route"], "route_reasons": None if scored else row["route_reasons"],
        "risk_level": row["risk_level"] if scored else None,
        "risk_rank": int(row["risk_rank"]) if scored else None,
        "n_scored": int((df["route"] == "auto").sum()),
    }


@app.get("/api/ftw")
def ftw(w: float, s: float, e: float, n: float):
    from canopy.data.drawn_plot import ftw_outlines

    if e - w > MAX_FTW_VIEW_DEG or n - s > MAX_FTW_VIEW_DEG:
        return {"too_wide": True, "features": []}
    return {"too_wide": False, "features": ftw_outlines((w, s, e, n), _mada_extent())}


@app.post("/api/drawn-plot")
def drawn_plot(body: dict):
    from canopy.data.drawn_plot import area_ha, parse_outline, radar_series
    from canopy.features import planting

    try:
        geom = parse_outline(body)
    except Exception as exc:
        raise HTTPException(422, f"Couldn't read the outline: {exc}")
    ha = area_ha(geom)
    if ha < MIN_DRAWN_HA or ha > MAX_DRAWN_HA:
        raise HTTPException(422, f"The outline covers {ha:.2f} ha; draw a single plot between {MIN_DRAWN_HA} and {MAX_DRAWN_HA:.0f} ha.")
    x0, y0, x1, y1 = _mada_extent()
    c = geom.centroid
    if not (x0 <= c.x <= x1 and y0 <= c.y <= y1):
        raise HTTPException(422, "That outline is outside the MADA area this prototype covers.")

    windows = _label_windows()
    block = _block_for(geom)
    box_ts = pd.read_parquet(TIMESERIES_DIR / f"{block['plot']}.parquet")
    archive_end = (box_ts["date"].max() + pd.Timedelta(days=1)).date().isoformat()
    box_hist = planting.planting_history(box_ts, windows)
    block.update(history=box_hist, summary=planting.summarise(box_hist))

    out = {"area_ha": round(ha, 3), "centroid": [c.y, c.x], "min_plot_ha": planting.MIN_PLOT_HA,
           "too_small": ha < planting.MIN_PLOT_HA, "archive_start": "2021-01-01", "archive_end": archive_end,
           "rule": {"dip_db": planting.PLANT_DIP_DB, "rise_db": planting.PLANT_RISE_DB,
                    "regrow_days": planting.REGROW_DAYS},
           "block": block, "history": None, "summary": None, "series": None, "from_cache": None}
    if out["too_small"]:
        return out
    try:
        ts, cached = radar_series(geom, archive_end)
    except Exception as exc:  # network / auth / quota
        raise HTTPException(502, f"Couldn't fetch radar from Earth Engine: {exc}")
    if ts.empty:
        raise HTTPException(502, "Earth Engine returned no radar readings for this outline.")
    hist = planting.planting_history(ts, windows)
    out.update(history=hist, summary=planting.summarise(hist), from_cache=cached,
               series=[{"date": d.date().isoformat(), "vh": round(float(v), 2), "orbit": f"{o}_{r}"}
                       for d, v, o, r in zip(ts["date"], ts["VH"], ts["orbit_pass"], ts["relative_orbit"])],
               box_series=[{"date": d.date().isoformat(), "vh": round(float(v), 2), "orbit": f"{o}_{r}"}
                           for d, v, o, r in zip(box_ts["date"], box_ts["VH"], box_ts["orbit_pass"], box_ts["relative_orbit"])])
    return out


if FIGURES_MADA_DIR.exists():
    app.mount("/figures", StaticFiles(directory=str(FIGURES_MADA_DIR)), name="figures")
# Catch-all static mount MUST be last: it matches "/" and everything under
# it, so any API route added after this point would be unreachable.
app.mount("/", StaticFiles(directory=str(WEB_DIR), html=True), name="web")
