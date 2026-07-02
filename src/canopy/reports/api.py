"""Task 9d: minimal FastAPI backend for the Layer 3 demo dashboard.

No GEE calls at serve time — every endpoint reads only local artifacts
already produced by notebooks/run_layer9.py (data/scores/*, cached VH
figures under data/figures/mada/). If those artifacts don't exist yet,
run that script first.
"""

import json
from pathlib import Path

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


if FIGURES_MADA_DIR.exists():
    app.mount("/figures", StaticFiles(directory=str(FIGURES_MADA_DIR)), name="figures")
# Catch-all static mount MUST be last: it matches "/" and everything under
# it, so any API route added after this point would be unreachable.
app.mount("/", StaticFiles(directory=str(WEB_DIR), html=True), name="web")
