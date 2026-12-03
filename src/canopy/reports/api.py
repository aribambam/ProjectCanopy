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
import logging
from pathlib import Path

import re
import threading
import uuid
from datetime import datetime, timezone

import numpy as np
import pandas as pd
from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles

from canopy.data import refresh as RF
from canopy.reports.block_facts import BLOCK_FACTS
from canopy.reports.served import (E4_SEAL_FROM, MOBILE_DIR, SERVED_META_FILE, SERVED_MODEL, SERVED_SCORES_DIR, SERVED_VARIANT,
                                   before_seal)

SCORES_DIR = Path("data/scores")
FIGURES_MADA_DIR = Path("data/figures/mada")
WEB_DIR = Path(__file__).resolve().parent / "web"

app = FastAPI(title="Project Canopy — Layer 3 demo (thin, not a product)")


def _load_data():
    scores_path = SERVED_SCORES_DIR / "scores.csv"
    narratives_path = SERVED_SCORES_DIR / "narratives.json"
    # contributions.csv: every part's contribution to the served CNN's score
    # (log-odds change when that part is replaced by a typical field's; since
    # 2026-10-11 -- before that, shap_full.csv from the tree model).
    contrib_path = SERVED_SCORES_DIR / "contributions.csv"
    if not (scores_path.exists() and narratives_path.exists() and contrib_path.exists()):
        raise HTTPException(503, "Scoring artifacts not found — run `.venv/bin/python notebooks/run_layer9.py` first.")
    scores = pd.read_csv(scores_path)
    narratives = json.loads(narratives_path.read_text())
    contrib = pd.read_csv(contrib_path).set_index("plot")

    excluded_path = SERVED_SCORES_DIR / "excluded_drivers.json"
    excluded = json.loads(excluded_path.read_text())["excluded_features"] if excluded_path.exists() else []
    contrib = contrib.drop(columns=[c for c in excluded if c in contrib.columns])
    return scores, narratives, contrib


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
    scores, narratives, contrib = _load_data()
    if name not in narratives:
        raise HTTPException(404, f"plot {name} not found")
    row = scores[scores["plot"] == name].iloc[0]
    narrative = narratives[name]

    top5 = []
    if name in contrib.index and row["route"] == "auto":
        c_row = contrib.loc[name]
        ranked = c_row.abs().sort_values(ascending=False).head(5)
        top5 = [{"feature": f, "logodds": float(c_row[f])} for f in ranked.index]

    image_name = f"seasons_{name}.png"
    image_url = f"/figures/{image_name}" if (FIGURES_MADA_DIR / image_name).exists() else None

    return {
        "plot": name,
        "p_distress": _clean(round(row["p_distress"], 4)) if not pd.isna(row["p_distress"]) else None,
        "risk_level": narrative["risk_level"],
        "route": row["route"],
        "route_reasons": row["route_reasons"],
        "narrative_text": narrative["text"],
        "top5_drivers": top5,
        "image_url": image_url,
        "worked_example": _clean(row["worked_example"]),
    }


# ---------------------------------------------------------------------------
# Portfolio + case-file endpoints (dashboard v2). Still read-only, still local
# artifacts only. Withheld (manual_review) plots never receive a score, a rank,
# or contributions from these endpoints -- contributions.csv holds rows for them,
# so the filtering below is load-bearing, not cosmetic.
# ---------------------------------------------------------------------------

PLOTS_REGISTRY = Path("config/plots_mada.csv")
FEATURES_DIR = Path("data/features/mada")
TIMESERIES_DIR = Path("data/timeseries")
LABELS_PATH = Path("data/labels/season_labels.csv")
ECONOMICS_SUMMARY = Path("data/economics/summary.json")
MODEL_META = SERVED_META_FILE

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


# Tested outcome of the decline-5% policy for the SERVED model: the CNN on the
# fresh hold-out (notebooks/deep_holdout.py), the configuration production
# uses (lead days from the model's meta), mean of the jittered runs.
HEADLINE_RUNS = "data/evaluation/deep_holdout_runs{sfx}.csv"
HEADLINE_VARIANT = SERVED_VARIANT
HEADLINE_DECLINE_SHARE = 0.05


def _headline_policy():
    meta = json.loads(MODEL_META.read_text()) if MODEL_META.exists() else {}
    lead = meta.get("lead_days", 0)
    path = Path(HEADLINE_RUNS.format(sfx=meta.get("holdout_suffix") or (f"_lead{lead}" if lead else "")))
    if not path.exists():
        return None
    h = pd.read_csv(path, dtype={"fold": str})
    h = h[h["variant"] == HEADLINE_VARIANT]
    if (h["sigma_db"] > 0).any():          # the dip rule has no jittered runs
        h = h[h["sigma_db"] > 0]
    g = h.groupby("fold")
    out = {"declined_share": HEADLINE_DECLINE_SHARE,
           "caught": g["caught_5_served"].mean().to_dict(),
           "profit_lift": g["profit_lift_5_served"].mean().to_dict(),
           "runs": int(g.size().min()), "source": f"fresh hold-out, {path.name}"}
    out.update(_false_declines(path.name.replace("deep_holdout_runs", "deep_holdout_predictions")))
    return out


def _false_declines(pred_name: str) -> dict:
    """Of the blocks declined at the 5% cut on the fresh hold-out (first training, no jitter, within each season), the
    share that went on to have a NORMAL season, the base bad-season rate, and the loss in a bad season (share of the loan)
    above which declining pays under the placeholder loan terms (models.economics). Credit practice: show the cost of
    the cut beside the cut (Phoenix review, 8 Nov)."""
    from canopy.models.economics import LGD_DISTRESS, MARGIN, PRINCIPAL_RM
    path = Path("data/evaluation") / pred_name
    if not path.exists():
        return {}
    p = pd.read_csv(path, dtype={"fold": str})
    p = p[(p["variant"] == HEADLINE_VARIANT) & p["served"] & (p["seed"] == 0) & (p["sigma_db"] == 0)]
    fd, base, be = {}, {}, {}
    for fold, d in p.groupby("fold"):
        k_tot = bad_top = 0
        for _, w in d.groupby("window_id"):
            k = int(np.ceil(HEADLINE_DECLINE_SHARE * len(w)))
            k_tot += k
            bad_top += int(w.nlargest(k, "prob")["y"].sum())
        prec = bad_top / k_tot
        fd[fold], base[fold] = round(1 - prec, 3), round(float(d["y"].mean()), 3)
        be[fold] = round((1 - prec) * MARGIN / prec, 3) if prec else None
    return {"false_decline": fd, "base_bad": base, "breakeven_loss": be,
            "terms": {"principal_rm": PRINCIPAL_RM, "margin": MARGIN, "loss_in_bad_season": LGD_DISTRESS}}


def _band_bad_rates():
    """Observed bad-season rate per risk band on the fresh hold-out, per test
    year, with tile-bootstrap intervals (notebooks/b_fairness_calibration.py,
    B2 of docs/preregistration-2026-10-30.md, whose rule decided these are
    shown). Rates for the band, not a probability for one block."""
    meta = json.loads(MODEL_META.read_text()) if MODEL_META.exists() else {}
    path = Path(f"data/evaluation/b2_calibration{meta.get('holdout_suffix', '')}.csv")
    if not meta.get("holdout_suffix") or not path.exists():
        return None
    c = pd.read_csv(path, dtype={"fold": str}).set_index("fold")
    return {b: {f: {"rate": float(c.at[f, f"bad_rate_{b}"]), "lo": float(c.at[f, f"bad_rate_{b}_lo"]),
                    "hi": float(c.at[f, f"bad_rate_{b}_hi"])} for f in c.index}
            for b in ("Elevated", "Moderate", "Low")}


RECORD_GAP_DAYS = 730      # no season found for two years: tell the lender the record is incomplete
_FACTS = {}


def _block_facts(df) -> dict:
    """{plot: {dip_pct, record}} from data/scores/block_facts.csv (run_layer9.py). dip_pct: share of scored blocks whose
    radar dips are deeper than this one's, whole percent, kept within 1-99 (no block beats all others and itself). record: the season gap, when it is long enough to mention. Empty if not built."""
    if _FACTS or not BLOCK_FACTS.exists():
        return _FACTS
    f = pd.read_csv(BLOCK_FACTS).set_index("plot")
    scored = f.loc[df.loc[df["route"] == "auto", "plot"], "dip_depth"].dropna()
    for name, r in f.iterrows():
        long_gap = r["gap_days"] >= RECORD_GAP_DAYS
        _FACTS[name] = {
            "dip_pct": None if pd.isna(r["dip_depth"]) else int(np.clip((scored < r["dip_depth"]).mean() * 100, 1, 99)),
            "record": {"from": r["gap_from"], "to": r["gap_to"], "days": int(r["gap_days"]),
                       "dips": bool(r["dips_in_gap"])} if long_gap else None,
        }
    return _FACTS


@app.get("/api/portfolio")
def portfolio():
    df = _portfolio_frame()
    n_scored = int((df["route"] == "auto").sum())
    # Default = the pre-set "decline the riskiest 5%" policy, with its tested
    # outcome from the robustness harness on the fields production scores
    # (since 2026-10-09; previously a single-run, test-set-optimised share).
    default_rate, holdout_policy = 1 - HEADLINE_DECLINE_SHARE, _headline_policy()
    plots, facts = [], _block_facts(df)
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
            **facts.get(row["plot"], {"dip_pct": None, "record": None}),
        })
    return {
        "served_model": SERVED_MODEL,
        "n_plots": len(df),
        "n_scored": n_scored,
        "n_review": len(df) - n_scored,
        "default_approval_rate": default_rate,
        "holdout_policy": holdout_policy,
        "band_bad_rates": _band_bad_rates(),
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
    _scores, narratives, _contrib = _load_data()
    contrib_all = pd.read_csv(SERVED_SCORES_DIR / "contributions.csv").set_index("plot")
    excluded = []
    excluded_path = SERVED_SCORES_DIR / "excluded_drivers.json"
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
    labels = labels[(labels["plot"] == name) & labels["window_start"].map(before_seal)]   # E4 seal: no 2026 verdicts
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
        **_block_facts(df).get(name, {"dip_pct": None, "record": None}),
        "events": [e for e in feats.get("events", []) if before_seal(e.get("transplant_date"))],   # E4 seal
        "radar": radar,
        "history": history,
        "measurements": measurements,
        "narrative_text": narratives[name]["text"],
        "n_scored": int(len(scored_ids)),
        "worked_example": _clean(row["worked_example"]),
    }
    if scored:
        c_row = contrib_all.loc[name].astype(float)
        out.update({
            "p_distress": round(float(row["p_distress"]), 4),
            "risk_level": row["risk_level"],
            "risk_rank": int(row["risk_rank"]),
            # Not additive (unlike tree SHAP): each value is the change in
            # log-odds if only that part looked like a typical field's.
            "contributions": [{"feature": f, "logodds": float(c_row[f])} for f in contrib_all.columns],
        })
    return out


@app.get("/api/plots/{name}/pipeline")
def pipeline(name: str):
    from canopy.reports.pipeline_view import pipeline_for

    if not re.fullmatch(r"mada_\d{4}", name) or not (Path("data/timeseries") / f"{name}.parquet").exists():
        raise HTTPException(404, f"plot {name} not found")
    return pipeline_for(name)


_RADAR_TO = {}


@app.get("/api/refresh")
def refresh_status():
    """How recent the served radar is and what the weekly refresh last did (notebooks/refresh.py). The server runs
    inside data/live/current after a refresh, so data/ here is that snapshot's."""
    if "v" not in _RADAR_TO:
        _RADAR_TO["v"] = RF.radar_to(Path("data/timeseries"))
    s = json.loads(RF.STATUS.read_text()) if RF.STATUS.exists() else {}
    allowed, why = RF.new_radar_allowed()
    return {"radar_to": _RADAR_TO["v"], "schedule": "Sunday at 3 am, Malaysia time",
            "next_run": RF.next_run().isoformat(timespec="minutes"), "on_hold": not allowed, "hold_reason": why,
            "state": s.get("state"), "ran_at": s.get("ran_at"), "message": s.get("message"), "notice": s.get("notice"),
            "alarm": s.get("alarm"),
            "live": Path.cwd().parent.name == "snapshots"}


_STABILITY = {}


@app.get("/api/stability")
def stability():
    """Is the model still working? Today's inputs against the frozen training baseline (PSI), the season back-tests
    done so far, and the regime-change replay (canopy.evaluation.stability, notebooks/refresh.py, drift_replay.py)."""
    from canopy.evaluation import stability as ST
    if "v" not in _STABILITY:
        out = {"inputs": None, "backtests": [], "replay": None}
        if ST.BASELINE.exists():
            cols = json.loads(SERVED_META_FILE.read_text()).get("feature_columns") or json.loads(
                Path("data/models/cnn_served.meta.json").read_text())["feature_columns"]
            out["inputs"] = ST.check(Path("."), cols, SERVED_SCORES_DIR / "scores.csv", json.loads(ST.BASELINE.read_text()))
        for f in sorted(ST.BACKTESTS.glob("*.json")):
            b = json.loads(f.read_text())
            out["backtests"].append({k: b.get(k) for k in ("window", "source", "auc", "verdict", "n", "bad", "bands_in_order",
                                                          "kinds", "reading")}
                                    | {"rates": {k: v["rate"] for k, v in b["bands"].items()}, "kind": f.stem.split("_")[0]})
        rp = Path("data/evaluation/drift_replay_summary.json")
        out["replay"] = json.loads(rp.read_text()) if rp.exists() else None
        _STABILITY["v"] = ST._clean(out)
    return _STABILITY["v"]


PLOT_WATCH_FILE = SCORES_DIR / "plot_watch.json"
_PLOT_WATCH = {"mtime": None, "v": None}


def _plot_watch():
    """data/scores/plot_watch.json (run_plot_watch.py), re-read when it changes; None when it isn't there."""
    try:
        m = PLOT_WATCH_FILE.stat().st_mtime
    except FileNotFoundError:
        return None
    if _PLOT_WATCH["mtime"] != m:
        _PLOT_WATCH.update(mtime=m, v=json.loads(PLOT_WATCH_FILE.read_text()))
    return _PLOT_WATCH["v"]


@app.get("/api/plot-watch")
def plot_watch():
    """Each plot's radar line this season and in its two past main seasons, for the Monitor desk's plot watch."""
    pw = _plot_watch()
    if pw is None:
        raise HTTPException(404, "Plot watch not built -- run `notebooks/run_plot_watch.py` first.")
    return {"meta": pw["meta"], "curves": pw["curves"]}


@app.get("/api/monitoring")
def monitoring():
    """Mid-season monitoring score for the season under way (run_monitoring.py). While the 2026 season is sealed for
    E4, the Monitor desk shows the plot-watch replay of the last unsealed season instead (run_plot_watch.py, 1 Dec):
    the same model and statuses, plus each loan's reading two weeks earlier."""
    pw = _plot_watch()
    if pw is not None:
        reg = pd.read_csv(PLOTS_REGISTRY, comment="#")[["name", "lat", "lon"]].set_index("name")
        rows = [{**r, "lat": _clean(reg.at[r["plot"], "lat"]) if r["plot"] in reg.index else None,
                 "lon": _clean(reg.at[r["plot"], "lon"]) if r["plot"] in reg.index else None} for r in pw["plots"]]
        return {"meta": pw["meta"], "plots": rows, "tested": _nowcast_tested()}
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
    # Re-test of 6 Nov (notebooks/weak_harvest_checks.py nowcast): the monitoring model's family on the 584 blocks,
    # within-season AUC on the radar labels, test seasons 2024 and 2025.
    tested = _nowcast_tested()
    meta = json.loads(meta_path.read_text()) if meta_path.exists() else {}
    # While the weekly refresh is on hold no new radar arrives, so the season shown is the archived reading, whatever
    # the last rebuild wrote (pre-UAT 2026-11-25).
    try:
        if refresh_status().get("on_hold"):
            meta["live"] = False
    except Exception:
        pass
    return {"meta": meta, "plots": rows, "tested": tested}


def _nowcast_tested():
    """The monitoring model family's within-season AUC on the radar labels (re-test of 6 Nov), or None."""
    tested_path = Path("data/evaluation/weak_nowcast.csv")
    if not tested_path.exists():
        return None
    t = pd.read_csv(tested_path, dtype={"fold": str})
    t = t[t["model"] == "xgb_bagged"]
    return [{"days": int(r["days"]), "fold": str(r["fold"]), "all": float(r["all"]), "missed": float(r["missed"]),
             "weak": float(r["weak"]), "weak_bad": int(r["weak_bad"])} for _, r in t.iterrows()]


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
MAX_PICK_VIEW_DEG = 0.04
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


_PICK = {}


def _pick_index():
    """Every Sentinel-2 field outline (canopy.evaluation.fields, both pools), indexed once: the same outlines the
    case's Field scores and farm area use. (Fields of The World outlines were shown here until 2026-11-22; they
    overlap and step at 10 m, and the field layer left them on 2026-10-20.)"""
    if not _PICK:
        import shapely
        from shapely.geometry import shape
        from canopy.evaluation.fields import field_catalogue
        cat = field_catalogue()
        names = sorted(cat)
        geoms = [shape(cat[n]["geometry"]) for n in names]
        _PICK.update(names=names, meta=[(cat[n]["box"] if cat[n]["pool"] == "production" else None, cat[n]["area_ha"])
                                        for n in names], geoms=geoms, tree=shapely.STRtree(geoms))
    return _PICK


@app.get("/api/outlines")
def pick_outlines(w: float, s: float, e: float, n: float):
    """Field outlines in view, for the plot check to pick from. box: the production block the field belongs to."""
    import shapely
    from shapely.geometry import mapping

    if e - w > MAX_PICK_VIEW_DEG or n - s > MAX_PICK_VIEW_DEG:
        return {"too_wide": True, "features": []}
    X = _pick_index()
    idx = X["tree"].query(shapely.box(w, s, e, n), predicate="intersects")[:800]
    return {"too_wide": False, "features": [
        {"type": "Feature", "geometry": mapping(X["geoms"][i]),
         "properties": {"field": X["names"][i], "box": X["meta"][i][0], "area_ha": round(float(X["meta"][i][1]), 2)}}
        for i in sorted(idx)]}


SAME_FIELD_IOU = 0.7    # a found field this similar to a stored outline is that outline: not shown twice


@app.get("/api/find-fields")
def find_fields_api(lat: float, lon: float):
    """Paddy fields around a point, found by the outline method on imagery already on disk (canopy.reports.find_fields;
    images before the E4 seal only). Those that repeat a stored outline are left out: it is on the map already."""
    import shapely
    from shapely.geometry import shape
    from canopy.reports.find_fields import RADIUS_M, find_fields

    x0, y0, x1, y1 = _mada_extent()
    if not (x0 <= lon <= x1 and y0 <= lat <= y1):
        raise HTTPException(422, "That point is outside the MADA area this prototype covers.")
    r = find_fields(lat, lon)
    X, kept = _pick_index(), []
    for f in r["features"]:
        g = shape(f["geometry"])
        same = any(shapely.area(shapely.intersection(g, X["geoms"][i])) / shapely.area(shapely.union(g, X["geoms"][i]))
                   >= SAME_FIELD_IOU for i in X["tree"].query(g, predicate="intersects"))
        if not same:
            kept.append(f)
    return {**r, "radius_m": RADIUS_M, "repeats_stored": len(r["features"]) - len(kept), "features": kept}


def _ha_text(ha: float) -> str:
    return "under 0.01 ha" if ha < 0.01 else f"{ha:.2f} ha"


@app.post("/api/drawn-plot")
def drawn_plot(body: dict):
    from canopy.data.drawn_plot import area_ha, parse_outline, radar_series
    from canopy.features import planting

    try:
        geom = parse_outline(body)
    except ValueError as exc:   # plain messages only; anything else is logged, not shown (pre-UAT 2026-11-25)
        raise HTTPException(422, str(exc))
    except Exception:
        logging.getLogger("canopy").exception("reading an outline")
        raise HTTPException(422, "Couldn't read the outline. Redraw it.")
    ha = area_ha(geom)
    if ha < MIN_DRAWN_HA or ha > MAX_DRAWN_HA:
        raise HTTPException(422, f"The outline covers {_ha_text(ha)}; draw a single plot between {MIN_DRAWN_HA} and {MAX_DRAWN_HA:.0f} ha.")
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


# ---------------------------------------------------------------------------
# Plot layer (2026-10-16): the plot outlines inside a square (Sentinel-2 since 2026-10-20),
# each scored by the field CNN (canopy.reports.field_scoring, written by
# notebooks/run_field_layer.py). Shown under the square score; the decision
# stays the square's. A held-back square or plot gets outlines only, no figure.
# ---------------------------------------------------------------------------

FIELD_SCORES = SCORES_DIR / "field_scores.csv"
FIELD_CONTRIB = SCORES_DIR / "field_contributions.csv"
FIELD_META = SCORES_DIR / "field_meta.json"
_OUTLINES = {}


def _outlines(box: str) -> dict:
    """{field: (geometry, area_ha)} for every catalogued outline in a production square (read once)."""
    if not _OUTLINES:
        from canopy.evaluation.fields import field_catalogue
        for n, v in field_catalogue().items():
            if v["pool"] == "production":
                _OUTLINES.setdefault(v["box"], {})[n] = (v["geometry"], v["area_ha"])
    return _OUTLINES.get(box, {})


@app.get("/api/plots/{name}/fields")
def square_fields(name: str):
    if not (FIELD_SCORES.exists() and FIELD_META.exists()):
        raise HTTPException(503, "Plot scores not found -- run `notebooks/run_field_layer.py` first.")
    df = _portfolio_frame()
    match = df[df["plot"] == name]
    if match.empty:
        raise HTTPException(404, f"plot {name} not found")
    meta = json.loads(FIELD_META.read_text())
    fs = pd.read_csv(FIELD_SCORES)
    fs = fs[fs["box"] == name].set_index("field")
    contrib = pd.read_csv(FIELD_CONTRIB).set_index("field") if FIELD_CONTRIB.exists() else pd.DataFrame()
    excluded = set(meta.get("excluded_drivers", []))
    out = []
    for f, (geom, ha) in sorted(_outlines(name).items()):
        rec = {"field": f, "area_ha": round(float(ha), 2), "geometry": geom, "scored": False,
               "reason": "no radar series for this outline"}
        if f in fs.index:
            r = fs.loc[f]
            rec["reason"] = r["route_reasons"]
            if r["route"] == "auto":
                c = contrib.loc[f].drop(labels=[k for k in excluded if k in contrib.columns]).astype(float)
                top = c.abs().sort_values(ascending=False).index[:2]
                rec.update(scored=True, reason=None,
                           p_distress=round(float(r["p_distress"]), 4),
                           rank_in_square=int(r["rank_in_square"]), field_rank=int(r["field_rank"]),
                           drivers=[{"feature": k, "logodds": round(float(c[k]), 4)} for k in top])
        out.append(rec)
    out.sort(key=lambda x: (not x["scored"], x.get("rank_in_square", 0), x["field"]))
    return {"square": name, "square_route": match.iloc[0]["route"], "cutoff": meta["cutoff"],
            "n_scored_total": meta["n_scored"], "n_in_square": len(out),
            "n_scored_in_square": sum(x["scored"] for x in out),
            "evidence": meta.get("evidence", {}),
            "fields": out}


_MAP3D = {}
MAP3D_MARGIN_DEG = 0.012      # about 1.3 km of context kept around the blocks
MAP3D_PLOT_GAP_DEG = 5 / 111320   # each outline drawn 5 m inside its edge, or touching plots merge into one 3D lump


def _with_gap(geom: dict) -> dict:
    """The outline as drawn on the 3D map: pulled in slightly. Its stored geometry and area are unchanged."""
    from shapely.geometry import JOIN_STYLE, mapping, shape
    inner = shape(geom).buffer(-MAP3D_PLOT_GAP_DEG, join_style=JOIN_STYLE.mitre)
    return geom if inner.is_empty else mapping(inner)


@app.get("/api/map3d")
def map3d():
    """Blocks and plots as GeoJSON for the 3D tab, plus the area outside the rice blocks, which it dims."""
    if _MAP3D:
        return _MAP3D
    from shapely.geometry import Point, box, mapping
    from shapely.ops import unary_union
    feature = lambda geom, **props: {"type": "Feature", "geometry": geom, "properties": props}
    collection = lambda fs: {"type": "FeatureCollection", "features": fs}
    df = _portfolio_frame()
    blocks, plots = [], []
    field_ranks = {}
    if FIELD_SCORES.exists():
        fs = pd.read_csv(FIELD_SCORES)
        field_ranks = fs[fs["route"] == "auto"].set_index("field")["field_rank"].astype(int).to_dict()
    for _, r in df.iterrows():
        lat, lon = float(r["lat"]), float(r["lon"])
        d_lat, d_lon = 125 / 111320, 125 / (111320 * np.cos(np.radians(lat)))
        rank = int(r["risk_rank"]) if r["route"] == "auto" else None
        blocks.append(feature(mapping(box(lon - d_lon, lat - d_lat, lon + d_lon, lat + d_lat)), plot=r["plot"], rank=rank))
        for f, (geom, ha) in _outlines(r["plot"]).items():
            plots.append(feature(_with_gap(geom), box=r["plot"], field=f, rank=field_ranks.get(f), ha=round(float(ha), 2)))
    area = unary_union([Point(float(a), float(b)).buffer(MAP3D_MARGIN_DEG, 8) for a, b in zip(df["lon"], df["lat"])]).simplify(0.001)
    w, s, e, n = area.bounds
    _MAP3D.update(blocks=collection(blocks), plots=collection(plots), n_scored_plots=len(field_ranks),
                  outside=mapping(box(w - 3, s - 3, e + 3, n + 3).difference(area)),
                  bounds=[round(x, 4) for x in (w - .12, s - .12, e + .12, n + .12)])
    return _MAP3D


MOBILE_WEIGHTS = MOBILE_DIR / "fusion_weights.json"
MOBILE_APPLICANTS = MOBILE_DIR / "applicants.json"


@app.get("/api/mobile")
def mobile():
    """Phone data tab: simulated weights for the six phone answers and, since
    2026-11-07, the eight prepaid features (notebooks/mobile_weights.py), the Findex share of each answer, and the
    spread of the served CNN log-odds, so the page can move one block's score
    by its answers and re-rank it. No farmer's phone data exists; every
    number here comes from the simulation."""
    from canopy.mobile.phone_features import FINDEX_MARGINALS

    if not MOBILE_WEIGHTS.exists():
        raise HTTPException(503, "Phone weights not found -- run `notebooks/mobile_weights.py` first.")
    df = _portfolio_frame()
    p = df.loc[df["route"] == "auto", "p_distress"].astype(float)
    out = {
        **json.loads(MOBILE_WEIGHTS.read_text()),
        "shares": {f: {str(int(k)): v for k, v in m.items()} for f, m in FINDEX_MARGINALS.items()},
        "score_sd": round(float(np.log(p / (1 - p)).std()), 4),
        "applicants": None,
    }
    # Each block's simulated applicant (notebooks/mobile_farmers.py): farmer ID, answers, SIM flag, prepaid features.
    if MOBILE_APPLICANTS.exists():
        a = json.loads(MOBILE_APPLICANTS.read_text())
        keep = a["features"] + a.get("telco_features", []) + ["sim_other", "farmer_id", "has_phone_history", "held_since",
                                                                            "declined_share_draws"]
        out["applicants"] = {n: {k: v[k] for k in keep if k in v} for n, v in a["applicants"].items()}
        out["applicant_draw"] = {k: a.get(k) for k in ("level", "phone_only_auc_target", "phone_only_auc_this_draw", "r_record",
                                                       "connectedness_vs_record", "auc_5_95_over_draws", "loadings", "sim_not_own_share",
                                                       "inputs", "as_of", "draw_stability", "no_smartphone")}
    return out


MOBILE_MONTHLY = MOBILE_DIR / "phone_monthly.csv"
_MONTHLY = {}


@app.get("/api/plots/{name}/topups")
def topups(name: str):
    """Step 2 of a case (2026-11-17): the block's current applicant's simulated prepaid top-ups, month by month
    (notebooks/mobile_farmers.py, canopy.mobile.telco). SIMULATED. A block taken over has two farmers; only the
    current holder's months are returned, as only they are scored."""
    if not MOBILE_MONTHLY.exists() or not MOBILE_APPLICANTS.exists():
        raise HTTPException(404, "No simulated top-up history.")
    if "df" not in _MONTHLY:
        _MONTHLY["df"] = pd.read_csv(MOBILE_MONTHLY)
        _MONTHLY["app"] = json.loads(MOBILE_APPLICANTS.read_text())
    a = _MONTHLY["app"]["applicants"].get(name)
    if not a:
        raise HTTPException(404, f"No applicant for {name}.")
    df = _MONTHLY["df"]
    rows = df[(df.block_id == name) & (df.farmer_id == a["farmer_id"])].sort_values("month")
    return {"farmer_id": a["farmer_id"], "as_of": _MONTHLY["app"].get("as_of"),
            "months": [{"month": r.month[:7], "n": int(r.topups), "rm": round(float(r.topup_value_rm), 2),
                        "harvest": bool(r.harvest_month)} for r in rows.itertuples()]}


# ---------- Who each case is (2026-11-21) ----------
# Cases are people: each block's current holder gets a made-up name and age (canopy.mobile.people), drawn from the
# farmer ID alone, and is shown near the real village closest to the block (GeoNames, CC BY 4.0). SIMULATED. Nothing
# here feeds the score or the decision; the page can hide names and ages.
MOBILE_HOLDINGS = MOBILE_DIR / "holdings.csv"
VILLAGES = Path("config/villages_mada.csv")
_PEOPLE = {}


@app.get("/api/people")
def people_api():
    from canopy.mobile import people as PE

    if not MOBILE_HOLDINGS.exists() or not VILLAGES.exists():
        raise HTTPException(404, "No farmer register.")
    if "out" not in _PEOPLE:
        reg = pd.read_csv(PLOTS_REGISTRY, comment="#")[["name", "lat", "lon"]]
        by_block = PE.people(pd.read_csv(MOBILE_HOLDINGS), reg, PE.read_villages(VILLAGES))
        area, nfield = _farm_land()
        for b, p in by_block.items():
            p["ha"], p["fields"] = round(area.get(b, 0), 2), nfield.get(b, 0)
        _PEOPLE["out"] = {"note": "SIMULATED farmers: names and ages are made up; any match to a real person is chance. "
                                  "Village names and positions are real (GeoNames). Names and ages never feed the score.",
                          "credit": "Village names: GeoNames (geonames.org), CC BY 4.0", "as_of_year": PE.AS_OF_YEAR,
                          "blocks": by_block}
    return _PEOPLE["out"]


def person(name: str, names: bool = True) -> dict:
    """One block's farmer for a download: ID, and name and age unless names are hidden."""
    try:
        p = people_api()["blocks"].get(name)
    except HTTPException:
        p = None
    if not p:
        return {}
    return {"id": p["id"], "village": p.get("village"), **({"name": p["name"], "age": p["age"]} if names else {})}


# ---------- One case's phone record as a spreadsheet (2026-11-20) ----------
# The Full record on Step 2 of a case, for the officer's file: every factor, its weight, the typical applicant and its
# push on the score, then every month of top-ups. Same arithmetic as the page (web/phone.js phonePartsFor): push =
# score spread x weight x (applicant - typical), in log-odds, prepaid values on their transformed (log) scale; a
# missing value or an applicant with no smartphone pushes 0. The labels repeat web/phone.js PHONE_Q / TELCO_Q. SIMULATED.
PHONE_DECISION_LEVEL = "mid"
PHONE_LABELS = {
    "smartphone": ("Phone", ["No smartphone", "Smartphone"]),
    "phone_use_frequency": ("Uses the phone", ["Never", "< Monthly", "Monthly", "Weekly", "Daily"]),
    "phone_activity_breadth": ("Things done on it (of 8)", None),
    "data_topup_frequency": ("Buys mobile data", ["Never", "< Monthly", "Monthly", "Weekly", "Daily"]),
    "mobile_money_account": ("Mobile money", ["No", "Has an account"]),
    "digital_payment": ("Digital payments, past year", ["None", "Made or received"]),
    "sim_tenure_months": ("SIM in use for (months)", None), "topup_value_rm_month": ("Top-up spend a month (RM)", None),
    "topups_per_month": ("Top-ups a month", None), "topup_median_rm": ("Usual top-up (RM)", None),
    "harvest_topup_ratio": ("Top-ups after harvest (x the months before)", None),
    "peak_month_topup_rm": ("Highest month (RM)", None), "low_balance_days_90d": ("Low-balance days, last 90", None),
    "days_since_last_topup": ("Since the last top-up (days)", None),
}


def phone_factor_rows(name: str) -> tuple[list[dict], dict]:
    """Every phone factor for one block's current applicant, with the arithmetic behind its push."""
    M = mobile()
    a = (M.get("applicants") or {}).get(name)
    if not a:
        raise HTTPException(404, f"No applicant for {name}.")
    w, typ, sd = M["levels"][PHONE_DECISION_LEVEL]["weight_sd"], M["typical"], M["score_sd"]
    tr = M["telco"]["transform"]
    survey, telco = [f for f in PHONE_LABELS if f not in tr], [f for f in PHONE_LABELS if f in tr]
    no_push = M.get("no_smartphone") == "no_push" and a.get("smartphone") != 1
    people = list(M["applicants"].values())
    rows = []
    for f in survey + telco:
        label, opts = PHONE_LABELS[f]
        x, wt = a.get(f), w.get(f) or 0.0
        if f in tr:
            xt = None if x is None else np.log1p(max(0.0, x)) if tr[f] == "log1p" else min(x, 3.0) if tr[f] == "cap3" else x
            typical = float(np.expm1(typ[f])) if tr[f] == "log1p" else float(typ[f])
            share = None
        else:
            xt, typical = x, float(typ[f])
            has = [p[f] for p in people if p.get(f) is not None]
            share = sum(v == x for v in has) / len(has) if has else None
        push = 0.0 if (no_push or xt is None) else float(sd * wt * (xt - typ[f]))
        rows.append({"factor": label, "source": "Prepaid history, last 12 months" if f in tr else "Survey (Findex 2024 shares)",
                     "value": x, "meaning": opts[int(x)] if opts and x is not None else None, "typical": typical,
                     "share": share, "weight": float(wt), "push": push})
    return rows, {"farmer": a.get("farmer_id"), "score_sd": sd, "no_push": no_push, "total": sum(r["push"] for r in rows)}


@app.get("/api/plots/{name}/phone.xlsx")
def phone_xlsx(name: str, names: int = 1):
    from io import BytesIO

    from fastapi.responses import Response
    from openpyxl import Workbook
    from openpyxl.styles import Font

    rows, info = phone_factor_rows(name)
    who = person(name, bool(names))
    wb = Workbook()
    ws = wb.active
    ws.title = "Factors"
    ws.append(["Factor", "Source", "Applicant", "Meaning", "Typical", "Same answer", "Weight", "Push (log-odds)"])
    for r in rows:
        ws.append([r["factor"], r["source"], r["value"], r["meaning"], round(r["typical"], 4),
                   None if r["share"] is None else round(r["share"], 4), round(r["weight"], 4), round(r["push"], 4)])
    ws.append(["Phone data in total", None, None, None, None, None, None, round(info["total"], 4)])
    ws.cell(ws.max_row, 1).font = ws.cell(ws.max_row, 8).font = Font(bold=True)
    tu = wb.create_sheet("Top-ups")
    tu.append(["Month", "Top-ups", "RM", "Harvest month"])
    try:
        for m in topups(name)["months"]:
            tu.append([m["month"], m["n"], m["rm"], "yes" if m["harvest"] else ""])
    except HTTPException:
        tu.append(["No top-up history"])
    notes = wb.create_sheet("Notes")
    for line in (
        [f"Project Canopy: phone record for {who.get('name', info['farmer'])}"],
        ["Made", datetime.now().strftime("%d %b %Y %H:%M")],
        ["Applicant", f"{info['farmer']}" + (f", {who['name']}, {who['age']}" if names and who.get("name") else "")
         + " (simulated: no farmer's phone data exists)"],
        ["Land", f"block {name}" + (f", near {who['village']}" if who.get("village") else "")
         + ("; officer's fields: {n}, {ha} ha".format(**officer_fields(name)["farm"]) if officer_fields(name)["farm"] else "")],
        [],
        ["Push", "score spread x weight x (applicant - typical), in log-odds; + raises risk"],
        ["Score spread", f"{info['score_sd']} (spread of the served satellite score's log-odds)"],
        ["Typical", "the average applicant; answers coded 0, 1, 2... as in Meaning"],
        ["Prepaid values", "compared on a log scale (top-ups after harvest capped at 3x)"],
        ["Weight 0", "the model found no signal in that factor at this strength"],
        ["Same answer", "share of current applicants who gave the same answer"],
        ["No smartphone", "phone data not used: every push is 0" if info["no_push"] else "not applicable"],
        ["Top reasons", "on the case page: the largest 3 pushes, ignoring those under 0.1 x score spread"],
    ):
        notes.append(line)
    for sheet in (ws, tu, notes):
        sheet.cell(1, 1).font = Font(bold=True)
        for col in sheet.columns:
            sheet.column_dimensions[col[0].column_letter].width = min(48, max(10, max(len(str(c.value or "")) for c in col) + 2))
    ws.freeze_panes = "B2"
    buf = BytesIO()
    wb.save(buf)
    return Response(buf.getvalue(), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="canopy-{name}-phone.xlsx"'})


# ---------- Insights for the Policy admin (2026-11-19) ----------
# The figures that don't depend on the decline policy: season results by season (2021-2025 only: 2026 stays sealed,
# E4), each block's district, repeat bad seasons, field area, the illustrative loan terms
# and a published yield. Everything that depends on the policy (who is approved) is worked out on the page.
INSIGHT_YIELD = {"t_per_ha": 5.0, "source": "MADA: about 5 t/ha a season (4.9 in 2023, 5.1 in 2024; The Star, 27 Apr 2025). "
                                            "MADA used 5 t/ha to estimate flood losses (Malay Mail, 6 Oct 2025)."}


def _districts() -> dict:
    """Each block's district (2026-11-24): the district of the village nearest the block (GeoNames admin2), so the
    pages name places an officer knows (Kubang Pasu, Pendang) where they once said "South-east". Empty without the
    farmer register."""
    try:
        return {b: p.get("district") or None for b, p in people_api()["blocks"].items()}
    except HTTPException:
        return {}


_LAND = {}


def _farm_land():
    """(field area inside the block in ha, number of fields) per block (2026-11-21): a farmer's land on the case page
    and in the full table. Outlines can run past the 250 m block; only the part the block's radar sees is counted."""
    if "in" in _LAND:
        return _LAND["in"]
    import ast

    from shapely.geometry import shape

    from canopy.data.drawn_plot import area_ha
    reg = pd.read_csv(PLOTS_REGISTRY, comment="#").set_index("name")
    area, nfield = {}, {}
    for f in json.loads(Path("data/fieldlevel_s2/fields.json").read_text()).values():
        b = f["box"]
        if f.get("pool") != "production" or b not in reg.index:
            continue
        g = f["geometry"]
        g = shape(g if isinstance(g, dict) else ast.literal_eval(g))
        area[b] = area.get(b, 0) + area_ha(g.intersection(_box_square(reg.at[b, "lat"], reg.at[b, "lon"])))
        nfield[b] = nfield.get(b, 0) + 1
    _LAND["in"] = area, nfield
    return _LAND["in"]


@app.get("/api/insights")
def insights():
    from canopy.models import economics as E
    lab = pd.read_csv(LABELS_PATH)
    lab = lab[lab.window_start.map(before_seal)]   # E4 seal, as on the case page: no verdict for a window from 20 Mar 2026
    lab["bad"] = lab.label.astype(int)
    by_win = lab.groupby("window_start").agg(n=("bad", "size"), bad=("bad", "sum"),
                                             missed=("criteria_flags", lambda s: int(s.str.contains("missed_season").sum())),
                                             weak=("criteria_flags", lambda s: int(s.str.contains("amplitude_shortfall").sum())))
    seasons = [{"start": w, "n": int(r.n), "bad": int(r.bad), "missed": int(r.missed), "weak": int(r.weak)} for w, r in by_win.iterrows()]
    # Each block's verdict per season window, one letter per window in date order (2026-11-19, for the full table):
    # o normal, x missed (not planted), w weak crop, - no season found. Same rows as the case page's season chips.
    wins = sorted(lab.window_start.unique())
    excluded = set(lab.loc[lab.window_id.isin(EXCLUDED_WINDOWS), "window_start"])
    code = np.where(lab.criteria_flags.str.contains("missed_season"), "x", np.where(lab.bad == 1, "w", "o"))
    verdict = dict(zip(zip(lab["plot"], lab["window_start"]), code))
    repeat = lab.groupby("plot").bad.sum().to_dict()
    counted = lab.groupby("plot").size().to_dict()
    df = _portfolio_frame()
    district = _districts()
    # field area inside each block, as on the case page and in the full table (the part the block's radar sees);
    # whole outlines until 2026-11-23, which counted land past the block's edge (3,486 ha then)
    area, nfield = _farm_land()
    blocks = {}
    for r in df.itertuples():
        blocks[r.plot] = {"zone": district.get(r.plot), "repeat_bad": int(repeat.get(r.plot, 0)), "seasons": int(counted.get(r.plot, 0)),
                          "area_ha": round(area.get(r.plot, 0), 2), "fields": nfield.get(r.plot, 0),
                          "grid": "".join(verdict.get((r.plot, w), "-") for w in wins)}
    zones = pd.Series([b["zone"] for b in blocks.values() if b["zone"]]).value_counts()   # most blocks first
    return {"seasons": seasons, "blocks": blocks, "zones": list(zones.index),
            "windows": [{"start": w, "excluded": w in excluded} for w in wins],
            "terms": {"principal_rm": E.PRINCIPAL_RM, "margin": E.MARGIN, "lgd": E.LGD_DISTRESS},
            "yield": INSIGHT_YIELD, "sealed_from": E4_SEAL_FROM}


# ---------- The full table as Excel (2026-11-19) ----------
# The Policy admin's table (web/book.js) as a workbook: Blocks, Seasons and Notes. The decision follows the policy the
# page passes (approval share, phone switch) and is worked out by canopy.reports.decide, the dashboard's rule in Python,
# from the same rounded scores and score spread the page reads (/api/portfolio, /api/mobile), with ties broken by the
# satellite rank as on the page.
BOOK_DECISION = {"approve": "Approve", "decline": "Decline", "held back": "Held back"}
BOOK_VERDICT = {"o": "normal", "x": "missed", "w": "weak crop", "-": ""}


def _book_band(rank, n):
    from canopy.reports.narrative import RANK_BANDS
    return next(label for cut, label in RANK_BANDS if rank / n <= cut)


def book_rows(approval: float, phone: bool):
    """(rows, windows, notes): one dict per block under the given policy, the season windows, and the policy used."""
    from canopy.reports import decide as D
    P, I = portfolio(), insights()
    port = pd.DataFrame(P["plots"]).sort_values("risk_rank", na_position="last", kind="stable")
    apps, shift = None, None
    if MOBILE_WEIGHTS.exists() and MOBILE_APPLICANTS.exists():
        M = mobile()
        apps = pd.DataFrame.from_dict(M["applicants"], orient="index")
        if phone:
            shift = D.phone_shift(apps, M, M["score_sd"])
    d = D.decide(port, shift, approval).set_index("plot")
    mon_path = SCORES_DIR / "monitoring.csv"
    status = pd.read_csv(mon_path).set_index("plot")["status"].to_dict() if mon_path.exists() else {}
    n = P["n_scored"]
    rows, land, off = [], _farm_land(), officer_fields_all()
    for plot in [p["plot"] for p in P["plots"]]:
        b, r = I["blocks"].get(plot, {}), d.loc[plot]
        a = apps.loc[plot] if apps is not None and plot in apps.index else None
        g = b.get("grid", "")
        rank = None if pd.isna(r["rank"]) else int(r["rank"])
        topup = None if a is None or pd.isna(a.get("topup_value_rm_month")) else round(float(a["topup_value_rm_month"]), 2)
        rows.append({"block": plot, "area": b.get("zone"), "ha": round(land[0].get(plot, 0), 2), "fields": b.get("fields"), "rank": rank,
                     "band": _book_band(rank, n) if rank else "Held back", "decision": BOOK_DECISION[r["decision"]],
                     "grid": g, "missed": g.count("x"), "weak": g.count("w"), "status": status.get(plot),
                     "farmer": None if a is None else a["farmer_id"],
                     "smartphone": None if a is None else ("Yes" if int(a["smartphone"]) == 1 else "No"), "topup": topup,
                     "off_n": off[plot]["n"] if plot in off else None, "off_ha": off[plot]["ha"] if plot in off else None})
    return rows, I["windows"], {"approval": approval, "phone": shift is not None, "n_scored": n}


@app.get("/api/book.xlsx")
def book_xlsx(approval: float = 1 - HEADLINE_DECLINE_SHARE, phone: int = 1, names: int = 1, tranche: str = ""):
    from io import BytesIO

    from fastapi.responses import Response
    from openpyxl import Workbook
    from openpyxl.styles import Font

    if not 0.5 <= approval <= 1:
        raise HTTPException(422, "approval must be between 0.5 and 1")
    rows, windows, pol = book_rows(approval, bool(phone))
    meta_path = SCORES_DIR / "monitoring_meta.json"
    mon = json.loads(meta_path.read_text()) if meta_path.exists() else {}
    month = lambda w: pd.Timestamp(w).strftime("%b %Y")
    wb = Workbook()
    ws = wb.active
    ws.title = "Blocks"
    # The farmer first (2026-11-21): cases are people. Name and Age are left out when the page hides names.
    who = ["Farmer ID"] + (["Name", "Age"] if names else []) + ["Village"]
    head = who + ["Block", "District", "Field area (ha)", "Fields", "Officer's fields", "Officer's area (ha)", "Rank", "Band",
                  "Decision", "Officer's decision", "Decided by", "Missed", "Weak", "This season", "Smartphone",
                  "Top-ups per month (RM)"]
    calls = officer_calls_current()
    call_word = lambda p: {"approve": "Approve", "decline": "Decline", "visit": "Field visit"}.get((calls.get(p) or {}).get("k"))
    head[head.index("Field area (ha)")] = "Field area in block (ha)"
    ws.append(head)
    for r in rows:
        f = person(r["block"], bool(names))
        ws.append([r["farmer"]] + ([f.get("name"), f.get("age")] if names else []) + [f.get("village")]
                  + [r["block"], r["area"], r["ha"], r["fields"], r["off_n"], r["off_ha"], r["rank"], r["band"], r["decision"],
                     call_word(r["block"]), (calls.get(r["block"]) or {}).get("by"),
                     r["missed"], r["weak"], r["status"], r["smartphone"], r["topup"]])
    of = wb.create_sheet("Officer's fields")
    of.append(["Farmer ID", "Block", "Field", "Area (ha)", "Seasons planted", "Seasons read", "Field rank", "Of fields",
               "Not scored because", "Started from", "In block", "Saved by", "Saved"])
    for r in rows:
        if not r["off_n"]:
            continue
        for f in officer_fields(r["block"])["fields"]:
            sc = f["score"]
            of.append([r["farmer"], r["block"], f["no"], f["area_ha"], f["planting"]["planted"], f["planting"]["decided"],
                       sc.get("field_rank"), sc.get("n_fields"), None if sc["p_distress"] is not None else sc["route_reasons"],
                       f["source"], "yes" if f["in_block"] else "no", f["author"], f["saved_at"][:16].replace("T", " ")])
    # new applicants' fields after the 584's (their block is their own, not one of the 584)
    from canopy.reports import new_applicants as NA
    new_rows = NA.book_rows(approval, bool(phone))
    for nr in new_rows:
        for f in officer_fields(nr["rec"]["id"])["fields"]:
            sc = f["score"]
            of.append([nr["rec"]["farmer_id"], "(new applicant)", f["no"], f["area_ha"], f["planting"]["planted"],
                       f["planting"]["decided"], sc.get("field_rank"), sc.get("n_fields"),
                       None if sc["p_distress"] is not None else sc["route_reasons"], f["source"],
                       "" if f["in_block"] is None else "yes" if f["in_block"] else "no", f["author"],
                       f["saved_at"][:16].replace("T", " ")])
    na = wb.create_sheet("New applicants")
    na_head = ["Applicant ID"] + (["Name", "Age", "Phone number", "Address"] if names else []) + [
        "Village", "Land title", "Fields", "Area (ha)", "Phone record", "Ranking", "Of", "Band", "Score's decision", "Officer's decision", "Decided by", "Scoring note", "Added by",
        "Added"]
    na.append(na_head)
    for nr in new_rows:
        r, F = nr["rec"], nr["farm"] or {}
        pdata = r.get("phone_data") or {}
        na.append([r["farmer_id"]] + ([r["name"], r["age"], r["phone"], r.get("address")] if names else []) + [
            f"{r['village']['village']}, {r['village']['state']}".strip(", "), r.get("lot"), F.get("n"), F.get("ha"),
            {"upload": "Uploaded", "simulated": "Simulated"}.get(pdata.get("source"), "None"),
            nr["rank"], nr.get("n"), nr["band"], nr["decision"], call_word(r["id"]) or "Awaiting decision",
            (calls.get(r["id"]) or {}).get("by"),
            "fields changed since scoring" if nr["stale"] else
            (r["block"]["score"]["route_reasons"] if nr["decision"] == "Held back" else None),
            r["created_by"], r["created_at"][:16].replace("T", " ")])
    if not new_rows:
        na.append(["None open"])
    ss = wb.create_sheet("Seasons")
    ss.append(["Block", "District"] + [month(w["start"]) + (" (left out of training)" if w["excluded"] else "") for w in windows]
              + ["Missed", "Weak"])
    for r in rows:
        ss.append([r["block"], r["area"]] + [BOOK_VERDICT[c] for c in r["grid"].ljust(len(windows), "-")]
                  + [r["missed"], r["weak"]])
    wb.move_sheet(ss, -2)       # Blocks, Seasons, Officer's fields, New applicants
    nd = sum(r["decision"] == "Decline" for r in rows)
    days = mon.get("days")
    notes = wb.create_sheet("Notes")
    for line in [
        ["Project Canopy: the full table"],
        ["Made", datetime.now().strftime("%d %b %Y %H:%M")],
        [],
        ["Policy"],
        ["Decline", f"the riskiest {1 - approval:.0%} of scored blocks ({nd} of {pol['n_scored']})" if nd else "no one on the score alone (policy: None)"],
        *([["Hold second tranche for", tranche[:120]]] if tranche else []),
        ["Score with", "Satellite + mobile (mobile simulated)" if pol["phone"] else "Satellite only"],
        ["Rank", "1 = riskiest scored block, under the policy above"],
        ["Band", "Elevated = riskiest 10% by rank, Moderate = next 20%, Low = safest 70%"],
        [],
        ["Columns"],
        ["Real data", "Block, Area, Field area in block (ha), Fields, Rank, Band, Decision, Missed, Weak, the Seasons sheet"],
        ["", "Rank, Band and Decision also use the simulated phone data" if pol["phone"] else "Rank, Band and Decision use the satellite score only"],
        ["Simulated", "Farmer ID, " + ("Name, Age, " if names else "") + "Smartphone, Top-ups per month (RM): no farmer's "
         "phone data exists; names and ages are made up and never feed the score"],
        ["", "Village: the real village nearest the block (GeoNames, geonames.org, CC BY 4.0); one simulated farmer per block"],
        ["Officer's decision", "Approve, Decline or Field visit signed by a loan officer, and who; blank: none (a block "
         "the score approves needs none)"],
        ["Officer's", "Officer's fields, Officer's area (ha) and the Officer's fields sheet: fields loan officers saved to the "
         "case; planting record and field rank from each field's own radar; not used in Rank, Band or Decision"],
        ["New applicants", "farmers not among the scored blocks, added by an officer: their own block (250 m around "
         "their largest field) scored by the same model; Ranking = where they would fall among the scored blocks under "
         "the policy above (the blocks' ranks do not move); phone record uploaded by the officer or simulated for testing; "
         "Score's decision is the score's alone: an officer decides every new applicant"],
        ["Experimental", "This season: the mid-season score at day " + str(days)
         + ("" if mon.get("live") else ", an archived example")],
        [],
        ["Seasons", "normal, missed (not planted) or weak crop, from satellite radar; blank = no season found"],
        ["", f"Season windows starting before {pd.Timestamp(E4_SEAL_FROM):%d %b %Y} only (later seasons stay sealed)"],
        ["", f"{month(next(w['start'] for w in windows if w['excluded']))} is left out of training"]
        if any(w["excluded"] for w in windows) else [],
    ]:
        notes.append(line)
    for sheet in (ws, ss, of, na):
        sheet.freeze_panes = "B2"
        for c in sheet[1]:
            c.font = Font(bold=True)
    for c in ("A1", "A4", "A10"):   # title, Policy, Columns
        notes[c].font = Font(bold=True)
    width = {"Farmer ID": 11, "Name": 28, "Age": 6, "Village": 30, "Field area in block (ha)": 22, "Fields": 8, "Rank": 8,
             "Decision": 11, "Officer's decision": 18, "Decided by": 16, "Missed": 8, "Weak": 8, "This season": 22, "Top-ups per month (RM)": 22,
             "Officer's fields": 15, "Officer's area (ha)": 18}
    for sheet, widths in ((ws, [width.get(h, 12) for h in head]), (notes, [14, 90]),
                          (of, [11, 16, 6, 10, 16, 13, 11, 10, 34, 26, 9, 16, 17]),
                          (na, [14] + ([26, 6, 16, 40] if names else []) + [30, 24, 8, 10, 14, 9, 6, 10, 16, 18, 16, 30, 16, 17])):
        for i, w in enumerate(widths):
            sheet.column_dimensions[chr(65 + i)].width = w
    buf = BytesIO()
    wb.save(buf)
    name = f"canopy-full-table-{datetime.now():%Y-%m-%d}.xlsx"
    return Response(buf.getvalue(), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


# ---------- Second opinion (2026-11-19; was "Ask about this case", 2026-11-18) ----------
# The case page sends the facts it already shows; Claude says in one sentence whether the decision holds up or names the
# one thing worth a second look, citing only evidence ids present in those facts. It never recommends a different
# decision. Without a key this returns 503 and the page keeps its own sample (ask.js). The key lives outside the
# project (never in git); answers are cached by the facts they came from.
ASK_KEY_FILE = Path.home() / ".config" / "canopy" / "anthropic_key"
ASK_CACHE_FILE = Path("data/ask/second_opinion_cache.json")
ASK_MODEL = "claude-opus-5-5"
_ASK_LOCK = threading.Lock()
ASK_SYSTEM = """You give a second opinion on one farm-loan decision for a loan officer at a rice lender in Malaysia.
You receive JSON facts that are already on the officer's screen: the officer's own decision ("decision": approve,
decline or field visit), the score's decision ("score_decision"), ranks (1 = riskiest), the decline zone, the season
record from satellite radar, the inputs that moved the score most, and phone-data reasons.

If the officer's decision holds up, set agrees to true and say why in one sentence. If something in the facts deserves a
second look (for example a decision that differs from the score's, rests on phone data, sits close to the decline line,
approves after a recent bad season, or declines with no bad season on record), set agrees to false and name that one
thing in one sentence. A field visit agrees when something deserves a look on site. If the block is held back (not
scored), a field visit agrees; for any other decision set agrees to false. Either way give one concrete next step from
the plot's record and the applicant facts (for example a field visit, and how to arrange it).
Never tell the officer to change their decision. Use only the facts given: never invent farm events, causes or numbers.
When "new_applicant" is true the farmer is not among the lender's scored blocks: their block was scored the same way on
radar pulled for it, and the ranks say where they would fall among the scored blocks; treat them like any other case.
An officer's field with "outside_block": true lies outside the 250 m block the score reads: the decision does not see it;
when much of the farm is outside, say so.
"officer_fields" are fields a loan officer outlined for this farmer, each with its own planting record from its own radar
and a field rank (1 = riskiest) from a field model tested on automatic outlines, not hand-drawn ones; the decision stays
the block's. Keep "say" under 30 words and "check" (one concrete thing the officer can look at on the page; empty when agrees is
true) under 15 words. If phone data was used, it is simulated.
Cite one to three pieces of evidence using only "ref" values that appear in the facts (or "rank" for the ranks),
each with a label under six words. Write plain English for a lender."""
ASK_SCHEMA = {
    "type": "object",
    "properties": {
        "agrees": {"type": "boolean"}, "say": {"type": "string"}, "check": {"type": "string"},
        "cites": {"type": "array", "items": {"type": "object",
                  "properties": {"ref": {"type": "string"}, "label": {"type": "string"}},
                  "required": ["ref", "label"], "additionalProperties": False}},
    },
    "required": ["agrees", "say", "check", "cites"], "additionalProperties": False,
}


def _ask_key():
    import os
    key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    if not key and ASK_KEY_FILE.exists():
        key = ASK_KEY_FILE.read_text().strip()
    return key or None


def _ask_refs(facts: dict) -> set:
    refs = {"rank"}
    for k in ("seasons", "drivers", "phone_reasons", "officer_fields"):
        refs |= {str(x.get("ref")) for x in facts.get(k) or [] if isinstance(x, dict)}
    return refs


@app.get("/api/ask/status")
def ask_status():
    """Whether a key is set up, so the page doesn't POST /api/ask only to get a 503 (pre-UAT 2026-11-25)."""
    return {"live": bool(_ask_key())}


@app.post("/api/ask")
def ask(facts: dict):
    """A second opinion on one case's decision, from Claude. 503 when no key is set up."""
    import hashlib
    raw = json.dumps(facts, sort_keys=True)
    if len(raw) > 20_000 or not _NAME_RE.match(str(facts.get("plot", ""))):
        raise HTTPException(400, "Not a case.")
    key = _ask_key()
    if not key:
        raise HTTPException(503, "No Anthropic API key set up; the page shows its sample answers.")
    try:
        import anthropic
    except ImportError:
        raise HTTPException(503, "The anthropic package is not installed.")
    h = hashlib.sha256((ASK_MODEL + ASK_SYSTEM + raw).encode()).hexdigest()
    with _ASK_LOCK:
        cache = json.loads(ASK_CACHE_FILE.read_text()) if ASK_CACHE_FILE.exists() else {}
    if h in cache:
        return cache[h]
    client = anthropic.Anthropic(api_key=key)
    try:
        r = client.beta.messages.create(
            model=ASK_MODEL, max_tokens=16000, system=ASK_SYSTEM,
            messages=[{"role": "user", "content": raw}],
            output_config={"effort": "medium", "format": {"type": "json_schema", "schema": ASK_SCHEMA}},
            betas=["server-side-fallback-2026-07-01"], fallbacks="default",
        )
    except anthropic.AuthenticationError:
        raise HTTPException(503, "The Anthropic API key was rejected.")
    except anthropic.RateLimitError:
        raise HTTPException(429, "Busy; try again in a moment.")
    except anthropic.APIStatusError as e:
        raise HTTPException(502, f"Claude API error {e.status_code}.")
    except anthropic.APIConnectionError:
        raise HTTPException(503, "Could not reach the Claude API.")
    if r.stop_reason in ("refusal", "max_tokens"):
        raise HTTPException(502, f"No answer ({r.stop_reason}).")
    text = next((b.text for b in r.content if b.type == "text"), "")
    refs = _ask_refs(facts)
    o = json.loads(text)
    out = {"plot": facts["plot"], "mode": "ai", "model": ASK_MODEL, "agrees": bool(o.get("agrees")),
           "say": str(o.get("say", ""))[:300], "check": str(o.get("check", ""))[:160],
           "cites": [{"ref": c["ref"], "label": str(c["label"])[:60]} for c in o.get("cites", []) if c.get("ref") in refs][:3]}
    with _ASK_LOCK:
        cache = json.loads(ASK_CACHE_FILE.read_text()) if ASK_CACHE_FILE.exists() else {}
        cache[h] = out
        ASK_CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
        ASK_CACHE_FILE.write_text(json.dumps(cache))
    return out


# ---------- case notes (2026-11-10) ----------
# Officers write their own note on a case. Notes are append-only: a changed note is saved as a new entry, so the
# earlier ones stay as the archive. Kept under data/ (git-ignored); there are no logins in this prototype, so the
# officer's name is typed in.
NOTES_FILE = Path("data/notes/case_notes.json")
_NOTES_LOCK = threading.Lock()
_NAME_RE = re.compile(r"^[A-Za-z0-9_-]{1,40}$")


def _notes_read() -> list:
    return json.loads(NOTES_FILE.read_text()) if NOTES_FILE.exists() else []


def _notes_write(notes: list) -> None:
    NOTES_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = NOTES_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(notes, indent=1, ensure_ascii=False))
    tmp.replace(NOTES_FILE)


def _officer(value) -> str:
    name = " ".join(value.split()) if isinstance(value, str) else ""
    if not 1 <= len(name) <= 60:
        raise HTTPException(422, "Enter your name (up to 60 characters).")
    return name


@app.get("/api/plots/{name}/notes")
def case_notes(name: str):
    if not _NAME_RE.match(name):
        raise HTTPException(404, "Unknown block.")
    return {"notes": sorted((n for n in _notes_read() if n["plot"] == name), key=lambda n: n["saved_at"], reverse=True)}


def _open_case(name: str):
    """A case that can take a decision or a note: one of the book's blocks, or a new applicant still open."""
    from canopy.reports import new_applicants as NA
    if NA.is_new(name):
        if NA._find(NA._read(), name)["status"] != "open":
            raise HTTPException(409, "This application was withdrawn, so it can't be changed.")
    else:
        _case_row(name)


@app.post("/api/plots/{name}/notes")
def add_case_note(name: str, body: dict):
    _open_case(name)   # pre-UAT 2026-11-25: notes were accepted for cases that don't exist, and on withdrawn ones
    author, text = _officer(body.get("author")), str(body.get("text") or "").strip()
    if not 1 <= len(text) <= 5000:
        raise HTTPException(422, "Write a note (up to 5,000 characters).")
    note = {"id": uuid.uuid4().hex[:12], "plot": name, "author": author, "text": text,
            "saved_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    with _NOTES_LOCK:
        notes = _notes_read()
        last = next((n for n in reversed(notes) if n["plot"] == name), None)
        if last and last["author"] == author and last["text"] == text and \
                (datetime.fromisoformat(note["saved_at"]) - datetime.fromisoformat(last["saved_at"])).total_seconds() < 30:
            return last   # the same note sent twice (a double-click): kept once
        notes.append(note)
        _notes_write(notes)
    return note



# ---------- officer decisions (2026-11-23) ----------
# Approve, Decline or Field visit on a case or a new applicant, signed with the officer's name. Kept on the server
# beside the case notes, so every browser sees the same decision and it reaches the full table; until 23 Nov they
# were kept in one browser only. Append-only: a changed or cleared decision is a new entry, so the history stays.
CALLS_FILE = Path("data/notes/officer_calls.json")
_CALLS_LOCK = threading.Lock()
CALL_KINDS = ("approve", "decline", "visit")


def _calls_read() -> list:
    return json.loads(CALLS_FILE.read_text()) if CALLS_FILE.exists() else []


def officer_calls_current() -> dict:
    """{case: {k, at, by}} for every case whose latest entry is a decision (not a clearing)."""
    cur = {}
    for c in _calls_read():          # append-only, so the file's order is the order they were made
        cur[c["plot"]] = c
    return {p: {"k": c["call"], "at": c["at"], "by": c["author"], **({"why": c["reason"]} if c.get("reason") else {})}
            for p, c in cur.items() if c["call"]}


CALL_WORD = {"approve": "approved", "decline": "declined", "visit": "field visit", None: "no decision"}


# ---------- the Monitor desk's calls (pre-UAT 2026-11-25) ----------
# What came of a call about a loan this season: reached or not, the second tranche held or released, and a note, signed
# by the monitoring officer. Kept on the server like the decisions (it was a tick in one browser until 25 Nov), so the
# desk's "to act on" count is the same for everyone. Append-only: a later call adds an entry.
MONITOR_FILE = Path("data/notes/monitor_calls.json")
_MONITOR_LOCK = threading.Lock()


def _monitor_read() -> list:
    try:
        return json.loads(MONITOR_FILE.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return []


@app.get("/api/monitor-calls")
def monitor_calls():
    """{case: its latest call this season}."""
    cur = {}
    for c in _monitor_read():
        cur[c["plot"]] = c
    return cur


@app.get("/api/plots/{name}/monitor")
def case_monitor_calls(name: str):
    return {"calls": [c for c in reversed(_monitor_read()) if c["plot"] == name]}


@app.post("/api/plots/{name}/monitor")
def add_monitor_call(name: str, body: dict):
    """body: author, outcome (reached | no_answer), tranche (hold | release, or null if not decided yet), note."""
    _open_case(name)
    author = _officer(body.get("author"))
    outcome, tranche = body.get("outcome"), body.get("tranche")
    if outcome not in ("reached", "no_answer"):
        raise HTTPException(422, "Say whether the farmer was reached.")
    if tranche not in ("hold", "release", None):
        raise HTTPException(422, "The second tranche is held or released.")
    note = " ".join(str(body.get("note") or "").split())[:500]
    entry = {"id": uuid.uuid4().hex[:12], "plot": name, "author": author, "outcome": outcome, "tranche": tranche,
             "note": note, "at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    with _MONITOR_LOCK:
        rows = _monitor_read()
        last = next((c for c in reversed(rows) if c["plot"] == name), None)
        if last and all(last[k] == entry[k] for k in ("author", "outcome", "tranche", "note")):
            return last   # the same call sent twice (a double-click): kept once
        rows.append(entry)
        MONITOR_FILE.parent.mkdir(parents=True, exist_ok=True)
        tmp = MONITOR_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(rows, indent=1, ensure_ascii=False))
        tmp.replace(MONITOR_FILE)
    return entry


# ---------- plot watch: flagged for review (1 Dec 2026) ----------
# The Monitor desk only watches plots; "Flag for review" hands a plot to the lender's own follow-up. Kept on the server
# so every officer sees the same flags; each flag is signed and dated, and unflagging removes it.
WATCH_FLAGS_FILE = Path("data/notes/watch_flags.json")
_FLAGS_LOCK = threading.Lock()


def _flags_read() -> dict:
    try:
        return json.loads(WATCH_FLAGS_FILE.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


@app.get("/api/watch-flags")
def watch_flags():
    """{case: {by, at}} for every plot flagged for review."""
    return _flags_read()


@app.post("/api/plots/{name}/watch-flag")
def set_watch_flag(name: str, body: dict):
    """body: author, on (true to flag, false to clear)."""
    _open_case(name)
    author = _officer(body.get("author"))
    with _FLAGS_LOCK:
        flags = _flags_read()
        if body.get("on"):
            flags[name] = {"by": author, "at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
        else:
            flags.pop(name, None)
        WATCH_FLAGS_FILE.parent.mkdir(parents=True, exist_ok=True)
        tmp = WATCH_FLAGS_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(flags, indent=1, ensure_ascii=False))
        tmp.replace(WATCH_FLAGS_FILE)
    return flags.get(name) or {}


# ---------- the lending policy (pre-UAT 2026-11-25) ----------
# The decline share, scoring with or without phone data, and the second-tranche rule, set by the Policy admin. Kept on
# the server so every officer works to the same policy (it lived in one browser tab until 25 Nov), with a log of who
# changed what and when. A change applies to decisions from then on: the loans already out this season keep the policy
# they were made under ("season_book"), so the Monitor desk's book doesn't change when the intake policy does.
# A demo: anyone can pick the Policy admin role; a real deployment would check the login.
POLICY_FILE = Path("data/notes/policy.json")
_POLICY_LOCK = threading.Lock()
POLICY_SHARES = (1.0, 0.95, 0.90, 0.70)     # web/app.js POLICIES: None, Top 5%, Elevated, Elevated + Moderate


def _policy_default() -> dict:
    base = {"approval": 1 - HEADLINE_DECLINE_SHARE, "phone": True}
    return {**base, "tranche": 1, "at": None, "by": None, "season_book": {**base, "from": "2026-03-20"}, "log": []}


def _policy_read() -> dict:
    try:
        return {**_policy_default(), **json.loads(POLICY_FILE.read_text())}
    except (FileNotFoundError, json.JSONDecodeError):
        return _policy_default()


@app.get("/api/policy")
def policy_get():
    P = _policy_read()
    return {**P, "log": P["log"][-20:][::-1]}


@app.put("/api/policy")
def policy_put(body: dict):
    """body: author, and any of approval (one of POLICY_SHARES), phone (true/false), tranche (1-3)."""
    author = _officer(body.get("author"))
    with _POLICY_LOCK:
        P, what = _policy_read(), []
        if "approval" in body:
            v = body["approval"]
            if not isinstance(v, (int, float)) or not any(abs(v - s) < 1e-9 for s in POLICY_SHARES):
                raise HTTPException(422, "Pick one of the decline policies.")
            if abs(v - P["approval"]) > 1e-9:
                what.append(f"decline share {round((1 - P['approval']) * 100)}% to {round((1 - v) * 100)}%")
                P["approval"] = float(v)
        if "phone" in body:
            if not isinstance(body["phone"], bool):
                raise HTTPException(422, "Phone data is on or off.")
            if body["phone"] != P["phone"]:
                what.append("phone data " + ("on" if body["phone"] else "off"))
                P["phone"] = body["phone"]
        if "tranche" in body:
            if body["tranche"] not in (1, 2, 3):
                raise HTTPException(422, "Pick one of the second-tranche rules.")
            if body["tranche"] != P["tranche"]:
                what.append(f"second-tranche rule {P['tranche']} to {body['tranche']}")
                P["tranche"] = body["tranche"]
        if what:
            P["at"], P["by"] = datetime.now(timezone.utc).isoformat(timespec="seconds"), author
            P["log"].append({"at": P["at"], "by": author, "what": "; ".join(what)})
            POLICY_FILE.parent.mkdir(parents=True, exist_ok=True)
            tmp = POLICY_FILE.with_suffix(".tmp")
            tmp.write_text(json.dumps(P, indent=1, ensure_ascii=False))
            tmp.replace(POLICY_FILE)
    return policy_get()


@app.get("/api/officer-calls")
def officer_calls():
    return officer_calls_current()


@app.get("/api/plots/{name}/calls")
def case_calls(name: str):
    if not _NAME_RE.match(name):
        raise HTTPException(404, "Unknown case.")
    return {"calls": [c for c in reversed(_calls_read()) if c["plot"] == name]}


@app.post("/api/plots/{name}/call")
def set_officer_call(name: str, body: dict):
    """body: call (approve | decline | visit, or null to clear), author; reason: why, when the decision goes against the
    score (the page asks for one); expect: the decision the officer's page last showed, so a decision changed meanwhile
    in another tab or by another officer is refused (409) rather than silently replaced (pre-UAT 2026-11-25);
    browser_date: the date a decision copied over from a browser was first made there (one-off, 23 Nov).
    The same decision sent twice (a double-click) is kept once."""
    _open_case(name)
    author, call = _officer(body.get("author")), body.get("call")
    if call is not None and call not in CALL_KINDS:
        raise HTTPException(422, "The decision must be approve, decline or visit.")
    entry = {"id": uuid.uuid4().hex[:12], "plot": name, "call": call, "author": author,
             "at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    reason = " ".join(str(body.get("reason") or "").split())[:300]
    if reason:
        entry["reason"] = reason
    if body.get("browser_date"):
        entry["browser_date"] = str(body["browser_date"])[:10]
    with _CALLS_LOCK:
        rows = _calls_read()
        prev = next((c for c in reversed(rows) if c["plot"] == name), None)
        was = prev["call"] if prev else None
        if prev and was == call:
            return prev   # a repeat (double-click, or a second tab sending the same): nothing new to record
        if "expect" in body and body["expect"] != was:
            at = (datetime.fromisoformat(prev["at"]) + pd.Timedelta(hours=8)).strftime("%H:%M") if prev else ""
            who = f"{prev['author']} at {at} (Malaysia time)" if prev else "someone"
            raise HTTPException(409, f"This case was changed by {who} while you had it open "
                                     f"(now: {CALL_WORD.get(was, 'no decision')}). Look again before deciding.")
        entry["was"] = was
        rows.append(entry)
        CALLS_FILE.parent.mkdir(parents=True, exist_ok=True)
        tmp = CALLS_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(rows, indent=1, ensure_ascii=False))
        tmp.replace(CALLS_FILE)
    return entry


# ---------- the officer's fields for a case (2026-11-22) ----------
# From the plot check, an officer saves the farmer's fields to the case: one of the project's outlines as it is, one
# adjusted, or one drawn. A case can hold several fields. Each save pulls the outline's own radar (cached), reads its
# planting record and scores it with the field model (canopy.reports.outline_scoring). Nothing is overwritten: an
# adjusted or removed field stays in the case's history with who and when. The officer's fields are part of the
# case's file (case page, the full table and its download) and are labelled as the officer's; the lending decision
# stays the block's. Kept beside the case notes (data/notes, git-ignored).
OUTLINES_FILE = Path("data/notes/case_outlines.json")
_OUTLINES_LOCK = threading.Lock()
MAX_FIELD_OVERLAP = 0.2       # a new field may share at most this much of its area with a field already saved


OLD_STATUS = {"replaced": "adjusted", "deleted": "removed"}   # one outline per case, 2026-11-22 morning


def _saved_read() -> list:
    rows = json.loads(OUTLINES_FILE.read_text()) if OUTLINES_FILE.exists() else []
    for r in rows:      # outlines saved before a case could hold several fields read as field 1
        r.setdefault("first_saved_at", r["saved_at"])
        r.setdefault("replaces", None)
        r.setdefault("base", None)
        r["status"] = OLD_STATUS.get(r["status"], r["status"])
    return rows


def _saved_write(rows: list) -> None:
    OUTLINES_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = OUTLINES_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(rows, indent=1, ensure_ascii=False, default=lambda o: o.item() if hasattr(o, "item") else str(o)))
    tmp.replace(OUTLINES_FILE)


def _case_label(name: str) -> str:
    """A case named for a message: the farmer and their block, or the applicant and their ID."""
    from canopy.reports import new_applicants as NA
    if NA.is_new(name):
        try:
            return f"{NA._find(NA._read(), name)['name']}'s application ({name})"
        except HTTPException:
            return name
    try:
        return f"{people_api()['blocks'][name]['name']}'s case (block {name})"
    except (HTTPException, KeyError):
        return f"block {name}"


def _case_row(name: str):
    df = _portfolio_frame()
    match = df[df["plot"] == name]
    if not _NAME_RE.match(name) or match.empty:
        raise HTTPException(404, "Unknown block.")
    return match.iloc[0]


def _case_ctx(name: str) -> dict:
    """What saving a field needs from its case: the route of its block (a held-back block holds its fields back),
    where the radar archive ends and the block's square. A case is a served block or a new applicant
    (canopy.reports.new_applicants), whose square is the one they were scored on, if any."""
    from canopy.reports import new_applicants as NA
    if NA.is_new(name):
        return NA.applicant_ctx(name)
    row = _case_row(name)
    box_ts = pd.read_parquet(TIMESERIES_DIR / f"{name}.parquet")
    return {"route": row["route"], "archive_end": (box_ts["date"].max() + pd.Timedelta(days=1)).date().isoformat(),
            "square": _box_square(row["lat"], row["lon"])}


def _field_context(p: float) -> dict:
    """Where a field score sits among today's scored field outlines."""
    fs = pd.read_csv(FIELD_SCORES)
    fs = fs[fs["route"] == "auto"]
    return {"field_rank": int((fs["p_distress"] > p).sum()) + 1, "n_fields": int(len(fs))}


def _case_square(name: str):
    """The 250 m square whose radar a case's decision reads: a served block's, or a new applicant's once scored."""
    from canopy.reports import new_applicants as NA
    if NA.is_new(name):
        rec = next((r for r in NA._read() if r["id"] == name), None)
        if not rec or not rec.get("block"):
            return None
        from shapely.geometry import shape
        return shape(rec["block"]["geometry"])
    df = _portfolio_frame()
    m = df[df["plot"] == name]
    return None if m.empty else _box_square(m.iloc[0]["lat"], m.iloc[0]["lon"])


def officer_fields(name: str) -> dict:
    """{fields: the case's current fields in save order, numbered, past: replaced or removed, farm: totals}."""
    rows = [r for r in _saved_read() if r["plot"] == name]
    # numbered in the order first saved; two saved in the same second keep the order their first versions were written
    pos, by_id = {r["id"]: i for i, r in enumerate(rows)}, {r["id"]: r for r in rows}

    def first(r):
        while r.get("replaces") in by_id:
            r = by_id[r["replaces"]]
        return pos[r["id"]]
    cur = sorted((r for r in rows if r["status"] == "current"), key=lambda r: (r["first_saved_at"], first(r)))
    # Numbers that never clash with the project's own outlines (pre-UAT 2026-11-25: both were "Hamzah's field 2"): a
    # field saved from one of this block's outlines keeps that outline's number (mada_0224__s2 is field 2); any other
    # field (drawn, found, someone else's outline) takes the next number after the block's outlines, in save order.
    top = _outline_top(name)
    own = lambda r: str(r.get("base") or "").startswith(f"{name}__s")
    nxt = top
    sq = _case_square(name)
    for r in cur:
        if own(r):
            r["no"] = int(str(r["base"]).split("__s")[1])
        else:
            nxt += 1
            r["no"] = nxt
        if sq is not None:
            from shapely.geometry import shape
            r["in_block"] = bool(sq.contains(shape(r["geometry"]).centroid))
    pl = [r["planting"] for r in cur]
    out = [r for r in cur if r.get("in_block") is False]
    farm = {"n": len(cur), "ha": round(sum(r["area_ha"] for r in cur), 2),
            "planted": sum(p["planted"] for p in pl), "decided": sum(p["decided"] for p in pl),
            "outside_n": len(out), "outside_ha": round(sum(r["area_ha"] for r in out), 2)} if cur else None
    past = sorted((r for r in rows if r["status"] != "current"), key=lambda r: r["ended_at"], reverse=True)
    return {"fields": cur, "past": past, "farm": farm, "next_no": nxt + 1}


_TOP = {}


def _outline_top(name: str) -> int:
    """The highest number among a block's own project outlines (0 for a new applicant, who has none)."""
    if "by" not in _TOP:
        from canopy.evaluation.fields import field_catalogue
        by = {}
        for f in field_catalogue():
            b, _, k = f.partition("__s")
            if k.isdigit():
                by[b] = max(by.get(b, 0), int(k))
        _TOP["by"] = by
    return _TOP["by"].get(name, 0)


@app.get("/api/officer-fields")
def officer_fields_all():
    """Every case's officer's farm totals, for the lists and the full table. Not in the saved online copy."""
    out = {}
    for b in sorted({r["plot"] for r in _saved_read() if r["status"] == "current"}):
        out[b] = officer_fields(b)["farm"]
    return out


@app.get("/api/plots/{name}/outlines")
def case_outlines(name: str):
    _case_ctx(name)
    return officer_fields(name)


@app.post("/api/plots/{name}/outlines")
def save_case_outline(name: str, body: dict):
    """body: geometry, author, source; replaces: the id of the field this one adjusts (omit for a new field);
    base: the project outline it started from, if any."""
    import shapely
    from shapely.geometry import mapping, shape

    from canopy.data.drawn_plot import area_ha, parse_outline, radar_series
    from canopy.features import planting
    from canopy.reports.outline_scoring import score_outline

    ctx = _case_ctx(name)
    author = _officer(body.get("author"))
    try:
        geom = parse_outline(body)
    except ValueError as exc:   # plain messages only; anything else is logged, not shown (pre-UAT 2026-11-25)
        raise HTTPException(422, str(exc))
    except Exception:
        logging.getLogger("canopy").exception("reading an outline")
        raise HTTPException(422, "Couldn't read the outline. Redraw it.")
    ha = area_ha(geom)
    if ha < planting.MIN_PLOT_HA or ha > MAX_DRAWN_HA:
        raise HTTPException(422, f"The outline covers {_ha_text(ha)}; save a single field between {planting.MIN_PLOT_HA} "
                                 f"and {MAX_DRAWN_HA:.0f} ha.")
    replaces = body.get("replaces")
    current = officer_fields(name)["fields"]
    if replaces and not any(r["id"] == replaces for r in current):
        raise HTTPException(409, "That field was changed or removed meanwhile. Reload the case.")
    for r in current:
        if r["id"] == replaces:
            continue
        g = shape(r["geometry"])
        shared = area_ha(shapely.intersection(geom, g)) if geom.intersects(g) else 0.0
        if shared > MAX_FIELD_OVERLAP * min(ha, r["area_ha"]):
            raise HTTPException(409, f"This outline overlaps field {r['no']}, already saved. Adjust that field instead.")
    # the same land saved to another case (pre-UAT 2026-11-25: one field could be pledged on two applications)
    for r in _saved_read():
        if r["status"] != "current" or r["plot"] == name:
            continue
        g = shape(r["geometry"])
        if not geom.intersects(g):
            continue
        if area_ha(shapely.intersection(geom, g)) > MAX_FIELD_OVERLAP * min(ha, r["area_ha"]):
            who = _case_label(r["plot"])
            raise HTTPException(409, f"This land is already saved to {who}, by {r['author']} on {r['saved_at'][:10]}. "
                                     "If it changed hands, remove it from that case first.")
    try:
        ts, _ = radar_series(geom, ctx["archive_end"])
    except Exception as exc:
        raise HTTPException(502, f"Couldn't fetch radar from Earth Engine: {exc}")
    if ts.empty:
        raise HTTPException(502, "Earth Engine returned no radar readings for this outline.")
    hist = planting.planting_history(ts, _label_windows())
    try:
        sc = score_outline(ts, ctx["route"])
    except FileNotFoundError as exc:
        raise HTTPException(503, str(exc))
    except Exception:   # a plain message, never a raw 500 (pre-UAT 2026-11-25); the traceback stays in the server log
        import logging
        logging.getLogger("canopy").exception("scoring an outline for %s", name)
        raise HTTPException(422, "This outline couldn't be scored from its radar record. Check it covers one paddy field.")
    if sc["p_distress"] is not None:
        sc.update(_field_context(sc["p_distress"]))
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    old = next((r for r in current if r["id"] == replaces), None)
    rec = {"id": uuid.uuid4().hex[:12], "plot": name, "status": "current", "author": author, "saved_at": now,
           "first_saved_at": old["first_saved_at"] if old else now, "replaces": replaces,
           "source": str(body.get("source") or "Drawn outline")[:60], "base": body.get("base") or (old or {}).get("base"),
           "geometry": mapping(geom), "area_ha": round(ha, 2),
           "in_block": None if ctx["square"] is None else bool(ctx["square"].contains(geom.centroid)),
           "planting": planting.summarise(hist), "history": hist, "score": sc}
    with _OUTLINES_LOCK:
        rows = _saved_read()
        for r in rows:
            if r["id"] == replaces:
                r.update(status="adjusted", ended_at=now, ended_by=author)
        rows.append(rec)
        _saved_write(rows)
    return rec


@app.delete("/api/plots/{name}/outlines/{fid}")
def remove_case_outline(name: str, fid: str, author: str):
    _case_ctx(name)
    author = _officer(author)
    with _OUTLINES_LOCK:
        rows = _saved_read()
        cur = next((r for r in rows if r["plot"] == name and r["id"] == fid and r["status"] == "current"), None)
        if cur is None:
            raise HTTPException(404, "No such field on this case.")
        cur.update(status="removed", ended_at=datetime.now(timezone.utc).isoformat(timespec="seconds"), ended_by=author)
        _saved_write(rows)
    return {"removed": fid}

# New applicants (2026-11-22): farmers who are not among the 584 (canopy.reports.new_applicants).
from canopy.reports.new_applicants import router as _new_applicants  # noqa: E402

app.include_router(_new_applicants)

if FIGURES_MADA_DIR.exists():
    app.mount("/figures", StaticFiles(directory=str(FIGURES_MADA_DIR)), name="figures")
# Catch-all static mount MUST be last: it matches "/" and everything under
# it, so any API route added after this point would be unreachable.
class _FreshStatic(StaticFiles):
    """The dashboard's own files are always checked with the server before use (25 Nov 2026: with no Cache-Control a
    browser kept an old ask.js after an update, so a changed page ran the previous code). Unchanged files still come
    back as a quick 304, so nothing is downloaded twice."""
    async def get_response(self, path, scope):
        r = await super().get_response(path, scope)
        r.headers["Cache-Control"] = "no-cache"
        return r


app.mount("/", _FreshStatic(directory=str(WEB_DIR), html=True), name="web")
