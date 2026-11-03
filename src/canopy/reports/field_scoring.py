"""Field layer (2026-10-16, Arielle's option 2 after the field-level test).

The square's area score stays the headline and the only input to the lending
decision. Underneath it, each plot outline inside a production square (the
Sentinel-2 outlines since 2026-10-20, canopy.evaluation.fields.FIELD_SET) gets its own score from a CNN with the served settings, trained on
field series and the per-field answer key (canopy.evaluation.fields). The
dashboard shows how the fields inside one square compare.

Evidence (docs/preregistration-2026-11-02.md, stage P, written up in
docs/execution-notes.md): on the plot's own radar answer key the plot model beat
the block score in both years, and within a block it orders neighbours where the
block score cannot. On the independent optical key it did neither: no better than
chance, and no better than the block score. So the block keeps the decision and
this layer only shows where the radar differs inside a block. Credit analogy: an
individual score shown under the postcode score, not replacing it.

A field gets a score only if its square is scored (route auto) AND the field
itself passes the same routing rules on its own record; otherwise no field
figure is produced, as for held-back squares.
"""

import json
from pathlib import Path

import numpy as np
import pandas as pd

from canopy.evaluation import fields as FL
from canopy.evaluation import robustness as R
from canopy.models import sequence as S
from canopy.reports.confidence import ROUTE_AUTO, assign_routes
from canopy.reports.scoring import (MODELS_DIR, SCALAR_COLUMNS, SCORES_DIR, SERVING_LEAD_DAYS, score_plots,
                                     serving_cutoff, serving_inputs)

FIELD_CNN_PATH = MODELS_DIR / "cnn_field.pt"
FIELD_CNN_META_PATH = MODELS_DIR / "cnn_field.meta.json"
FIELD_SCORES_PATH = SCORES_DIR / "field_scores.csv"
FIELD_CONTRIB_PATH = SCORES_DIR / "field_contributions.csv"
FIELD_META_PATH = SCORES_DIR / "field_meta.json"
STAGE_P_PAIRED = Path("data/evaluation/p_paired.csv")
STAGE_P_AUC = Path("data/evaluation/p_auc.csv")
STAGE_P_RUNS = Path("data/evaluation/p_runs.csv")


def _field_table(log=print, sigma: float = 0.0, seed: int = 0) -> pd.DataFrame:
    """The serving-consistent field training table of stage P: measurements, label history
    and calendar pooled at each window's decision date, on the current label rule."""
    path = FL.table_path(sigma, seed, FL.TABLES_SERVING)
    if not path.exists():
        raise FileNotFoundError(f"{path} not found -- run notebooks/p_plot_retest.py tables first.")
    tab = pd.read_pickle(path)[0]
    log(f"  field table from {path} ({len(tab)} rows)")
    return tab


def _series(sigma: float, seed: int) -> dict:
    _, ts = FL.load_field_series()
    return R.jitter(ts, sigma, seed + FL.FIELD_JITTER_OFFSET)


def fit_field_cnn(lead_days: int = SERVING_LEAD_DAYS, log=print, sigma: float = 0.0, seed: int = 0,
                  save: bool = True):
    """Fits the field CNN on every labelled field-season (all 25,494 fields,
    2022-10-04 window left out) and, if save, writes it as the served field
    model. sigma/seed: radar noise, for the stability check. Returns (ensemble, meta)."""
    tab = _field_table(log, sigma, seed)
    table = tab[tab["window_id"] != R.EXCLUDED_WINDOW].reset_index(drop=True)
    ts = _series(sigma, seed)
    lead = pd.Timedelta(days=lead_days)
    cache = {i: S.sequence(ts[p], pd.Timestamp(ws) - lead)
             for i, (p, ws) in enumerate(zip(table["plot"], table["window_start"]))}
    X = np.column_stack([np.arange(len(table)), table[SCALAR_COLUMNS].to_numpy(dtype=float)])
    y = table["label"].to_numpy(dtype=int)
    cutoff = serving_cutoff(ts)
    log(f"  pre-training the curve reader on {len(ts)} fields (readings before {cutoff.date()}, no labels)")
    encoder = S.pretrain_encoder(list(ts.values()), cutoff, seed=S.SEED)
    log(f"  fine-tuning {S.N_ENSEMBLE} networks on {len(table)} labelled field-seasons ({int(y.sum())} bad), "
        f"{table['plot'].nunique()} fields")
    ens, _, _ = S.fit_sequence_model(X, y, table["plot"].to_numpy(), cache, encoder_state=encoder)
    meta = {
        "model": "cnn_seq_feat (field layer)",
        "scalar_columns": SCALAR_COLUMNS,
        "n_training_rows": int(len(table)), "n_bad": int(y.sum()), "n_fields": int(table["plot"].nunique()),
        "training_windows": sorted(table["window_id"].astype(str).unique().tolist()),
        "lead_days": int(lead_days), "serving_cutoff": str(cutoff.date()),
        "ensemble": S.N_ENSEMBLE,
        "outlines": FL.FIELD_SET,
        "serving_consistent": True,
        "note": "Field layer under the square score. Same settings as the served CNN; field series and "
                "per-field answer key (canopy.evaluation.fields). Curve, measurements and label history all "
                "end lead_days before each window. Evaluation: notebooks/p_plot_retest.py (stage P).",
    }
    if save:
        MODELS_DIR.mkdir(parents=True, exist_ok=True)
        S.save_ensemble(ens, FIELD_CNN_PATH)
        FIELD_CNN_META_PATH.write_text(json.dumps(meta, indent=2))
    return ens, meta


def load_field_cnn():
    if not FIELD_CNN_PATH.exists():
        raise FileNotFoundError(f"{FIELD_CNN_PATH} not found -- run fit_field_cnn() first.")
    return S.load_ensemble(FIELD_CNN_PATH), json.loads(FIELD_CNN_META_PATH.read_text())


def field_routing_inputs(features: pd.DataFrame, ts: dict, labels: pd.DataFrame) -> pd.DataFrame:
    """The square routing inputs (run_layer9.routing_inputs), from each field's own record."""
    out = features[["plot", "n_canonical_events"]].copy()
    out["asc_readings_12m"] = [
        int(((s["date"] > s["date"].max() - pd.Timedelta(days=365)) & (s["orbit_pass"] == "ASCENDING")).sum())
        for s in (ts[p] for p in out["plot"])]
    lab = labels.sort_values("window_end")
    last2 = lab.groupby("plot")["criteria_flags"].apply(lambda f: len(f) >= 2 and (f.iloc[-2:] == "missed_season").all())
    out["last2_missed"] = out["plot"].map(last2).fillna(False).astype(bool)
    return out


def _evidence() -> dict:
    """Stage P numbers shown beside the layer (read from its outputs)."""
    if not (STAGE_P_PAIRED.exists() and STAGE_P_AUC.exists() and STAGE_P_RUNS.exists()):
        return {}
    r3 = lambda v: round(float(v), 3)
    paired = pd.read_csv(STAGE_P_PAIRED, dtype={"fold": str})
    paired = paired[(paired["score"] == "plot") & (paired["minus"] == "block")]
    auc = pd.read_csv(STAGE_P_AUC, dtype={"fold": str})
    runs = pd.read_csv(STAGE_P_RUNS, dtype={"fold": str})
    base = runs[runs["sigma_db"] == 0].set_index("fold")

    def year(f: str) -> dict:
        diff = lambda key: paired[(paired["set"] == key) & (paired["fold"] == f)].iloc[0]
        score = lambda who: auc[(auc["set"] == "P2_optical") & (auc["fold"] == f) & (auc["score"] == who)].iloc[0]
        radar, optical = diff("P1_radar"), diff("P2_optical")
        return {"within_box_field": r3(base.at[f, "within_box_field"]),
                "auc_field": r3(base.at[f, "auc_field"]), "auc_area": r3(base.at[f, "auc_area"]),
                "diff_lo": r3(radar["lo"]), "diff_hi": r3(radar["hi"]),
                "optical_auc": r3(score("plot")["auc"]), "optical_lo": r3(score("plot")["lo"]),
                "optical_hi": r3(score("plot")["hi"]), "optical_block_auc": r3(score("block")["auc"]),
                "optical_diff_lo": r3(optical["lo"]), "optical_diff_hi": r3(optical["hi"])}

    years = {f: year(f) for f in base.index}
    return {**years,
            "radar_beats_block": all(y["diff_lo"] > 0 for y in years.values()),
            "optical_signal_real": all(y["optical_lo"] > 0.5 for y in years.values()),
            "optical_beats_block": all(y["optical_diff_lo"] > 0 for y in years.values())}


def score_fields(square_scores: pd.DataFrame, ens, meta, log=print, sigma: float = 0.0, seed: int = 0,
                 write: bool = True) -> pd.DataFrame:
    """Scores today's fields in production squares. square_scores is
    data/scores/scores.csv (plot, route). If write, writes field_scores.csv,
    field_contributions.csv and field_meta.json; returns the scores."""
    cat = FL.field_catalogue()
    ts = _series(sigma, seed)
    cutoff = serving_cutoff(ts)
    if str(cutoff.date()) != meta["serving_cutoff"]:
        log(f"  WARNING: field radar now ends {cutoff.date()}, field model trained for {meta['serving_cutoff']}; refit")
    prod = sorted(n for n in ts if cat[n]["pool"] == "production")
    log(f"  {len(prod)} fields in production squares; measurements at {cutoff.date()} "
        f"(calendar pooled over all {len(ts)} fields)")
    feats = FL.serving_field_features(ts, prod, cutoff, log=lambda *_: None)
    t = R.variant_tables(R.Variant("served", "data/timeseries"), sigma, seed)
    plots = pd.DataFrame({"name": prod}).assign(lat=[cat[n]["lat"] for n in prod], lon=[cat[n]["lon"] for n in prod],
                                                role="field", note="")
    labels, _, _ = FL.field_labels(plots, ts, t.windows, R.LabelRule())

    routes = assign_routes(field_routing_inputs(feats, ts, labels))
    box_route = square_scores.set_index("plot")["route"]
    routes["box"] = routes["plot"].map(lambda n: cat[n]["box"])
    routes["box_route"] = routes["box"].map(box_route)
    routes.loc[routes["box_route"] != ROUTE_AUTO, ["route", "route_reasons"]] = [
        "manual_review", "its square is held back for review"]

    seqs, scalars = serving_inputs(feats, ts, labels, cutoff)
    scored, contrib, excluded = score_plots(feats, ens, seqs, scalars, cutoff)
    out = routes[["plot", "box", "route", "route_reasons"]].merge(scored, on="plot")
    out["area_ha"] = out["plot"].map(lambda n: round(cat[n]["area_ha"], 3))
    auto = out["route"] == ROUTE_AUTO
    score_cols = ["p_distress"] + [c for c in out.columns if c.startswith("driver_")]
    out.loc[~auto, score_cols] = np.nan              # no figure for a held-back field, anywhere
    out.loc[auto, "field_rank"] = out.loc[auto, "p_distress"].rank(ascending=False, method="first")
    out.loc[auto, "rank_in_square"] = out[auto].groupby("box")["p_distress"].rank(ascending=False, method="first")
    out["scored_in_square"] = out["box"].map(out[auto].groupby("box").size()).fillna(0).astype(int)
    out = out.rename(columns={"plot": "field"})
    if not write:
        return out
    out.to_csv(FIELD_SCORES_PATH, index=False)

    contrib = contrib.rename(columns={"plot": "field"})
    contrib[contrib["field"].isin(out.loc[auto, "field"])].to_csv(FIELD_CONTRIB_PATH, index=False)
    FIELD_META_PATH.write_text(json.dumps({
        "cutoff": str(cutoff.date()), "n_fields": int(len(out)), "n_scored": int(auto.sum()),
        "excluded_drivers": excluded, "model": meta, "evidence": _evidence(),
    }, indent=2, default=str))
    log(f"  scored {int(auto.sum())} of {len(out)} fields; held back {int((~auto).sum())} "
        f"({int((out['route_reasons'] == 'its square is held back for review').sum())} because their square is)")
    return out
