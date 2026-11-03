"""Stage H of docs/preregistration-2026-11-03-lateness.md.

  PYTHONPATH=src python notebooks/h_lateness.py freeze [--workers 6]   L for every plot and block, cut at 2025-12-20; C's frozen coefficients
  PYTHONPATH=src python notebooks/h_lateness.py test   [--workers 6]   refuses until E4 is settled; one use

Reads no 2026 value before the test. Changes no model, label or decision.
"""
import argparse
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from canopy.evaluation import fields as FL
from canopy.features.canonical import cluster_canonical_events
from canopy.features.credit_features import canonical_event_summary
from canopy.features.seasons import detect_plot_seasons
import g_greenness as G
import p_plot_retest as P

OUT = P.OUT
TEST_D = pd.Timestamp("2025-12-20")
START, NEXT = pd.Timestamp("2025-03-22"), pd.Timestamp("2025-10-03")
F_BOX, F_PLOT, F_COEF = OUT / "h_scores_box.csv", OUT / "h_scores_plot.csv", OUT / "h_coefficients.json"
SEEN_STARTS = {"2023-03-21": "2023-03-09", "2023-10-11": "2023-10-11", "2024-03-27": "2024-03-15", "2024-10-17": "2024-09-23",
               "2025-04-03": "2025-03-22", "2025-10-15": "2025-10-03"}
PREV = {"2024-03-27": "2023-03-21", "2024-10-17": "2023-10-11", "2025-04-03": "2024-03-27", "2025-10-15": "2024-10-17"}


def _box_path(b: str):
    for d in ("data/timeseries_dense", "data/timeseries"):
        p = Path(d) / f"{b}.parquet"
        if p.exists():
            return p
    return None


def _transplants(ts: pd.DataFrame, cut: pd.Timestamp) -> list:
    ts = ts[pd.to_datetime(ts["date"]) < cut]
    assert pd.to_datetime(ts["date"]).max() < cut
    return [canonical_event_summary(c)["transplant_date"] for c in cluster_canonical_events(detect_plot_seasons(ts)[0], tolerance_days=30)]


def _late_part(job) -> list:
    kind, names = job
    out = []
    for n in names:
        p = FL.S1_DIR / f"{n}.parquet" if kind == "plot" else _box_path(n)
        if p is None or not Path(p).exists():
            continue
        d = [t for t in _transplants(pd.read_parquet(p), TEST_D) if START <= t < NEXT]
        out.append((n, (min(d) - START).days if d else np.nan))
    return out


def _lateness(kind: str, names: list, workers: int) -> pd.DataFrame:
    ch = [names[i:i + 300] for i in range(0, len(names), 300)]
    with ProcessPoolExecutor(workers) as pool:
        res = list(pool.map(_late_part, [(kind, c) for c in ch]))
    d = pd.DataFrame([r for p in res for r in p], columns=[kind, "late_raw"])
    d["L"] = d["late_raw"].fillna(d["late_raw"].median())
    return d


def freeze(workers: int):
    plots = G._plot_rows()
    pl = _lateness("plot", plots["field"].tolist(), workers).merge(plots.rename(columns={"field": "plot"}), on="plot")
    pl.to_csv(F_PLOT, index=False)
    boxes = sorted({p.stem for d in ("data/timeseries_dense", "data/timeseries") for p in Path(d).glob("mada_*.parquet")})
    bx = _lateness("box", boxes, workers)
    bx.to_csv(F_BOX, index=False)
    print(f"L: {len(pl)} plots, {pl['late_raw'].notna().mean():.3f} with a planting; {len(bx)} blocks, {bx['late_raw'].notna().mean():.3f}", flush=True)
    # C's coefficients, from seen seasons only.
    d = pd.read_csv(OUT / "k7_box_planting.csv", parse_dates=["transplant"])
    assert d["transplant"].max() < pd.Timestamp("2026-03-07")
    ids = list(SEEN_STARTS)
    parts = []
    for i, w in enumerate(ids):
        s = pd.Timestamp(SEEN_STARTS[w])
        nx = pd.Timestamp(SEEN_STARTS[ids[i + 1]]) if i + 1 < len(ids) else pd.Timestamp("2026-03-07")
        x = d[(d["transplant"] >= s) & (d["transplant"] < nx)].groupby("box")["transplant"].min()
        parts.append((x - s).dt.days.rename(w))
    late = pd.concat(parts, axis=1)
    b = pd.read_csv(P.BLOCK, dtype={"fold": str})
    b = b[(b["variant"] == "cnn_seq_feat") & (b["sigma_db"] == 0) & (b["seed"] == 0) & b["window_id"].isin(PREV)].drop_duplicates(["plot", "window_id"])
    b["L"] = [late.at[p, PREV[w]] if p in late.index else np.nan for p, w in zip(b["plot"], b["window_id"])]
    b["L"] = b.groupby("window_id")["L"].transform(lambda s: s.fillna(s.median()))
    mu, sd = float(b["L"].mean()), float(b["L"].std())
    x = np.c_[np.log(b["prob"].clip(1e-4, 1 - 1e-4) / (1 - b["prob"].clip(1e-4, 1 - 1e-4))), (b["L"] - mu) / sd]
    lr = LogisticRegression().fit(x, b["y"])
    coef = {"b_logit": float(lr.coef_[0][0]), "b_late": float(lr.coef_[0][1]), "mean": mu, "sd": sd, "rows": int(len(b)), "bad": int(b["y"].sum())}
    F_COEF.write_text(json.dumps(coef, indent=1))
    print(coef, flush=True)


def _e4_settled() -> bool:
    return G._e4_settled()


def test(workers: int):
    if not _e4_settled():
        sys.exit(f"Refused: E4 is not settled. No 2026 value was read.")
    assert F_PLOT.exists() and F_COEF.exists(), "run freeze first"
    assert G.G_NDVI.exists(), "run stage G's test first; this stage reads the same 2026 peaks and label"
    m = pd.read_csv(G.G_NDVI)
    wide = G._peaks(m)
    sc = pd.read_csv(F_PLOT).rename(columns={"plot": "field"})
    gs = pd.read_csv(G.G_SCORES)[["field", "dip_block"]]
    rows = sc.merge(gs, on="field").assign(window_id=G.TEST).merge(G._label(wide, G.TEST, G.REFERENCE[G.TEST]), on="field").dropna(subset=["dip_block"]).reset_index(drop=True)
    y = (rows["anomaly"] <= P.CUT).astype(int).to_numpy()
    print(f"H2 rows {len(rows)}, optical-bad {int(y.sum())}, tiles {rows['tile'].nunique()}", flush=True)
    A, Q = [], []
    if y.sum() < P.MIN_BAD:
        print("H2: too few to test")
        h2 = False
    else:
        P.report(rows, y, {"L": "L", "dip_block": "dip_block"}, "H2", G.TEST, [("L", "dip_block")], A, Q)
        h2 = bool([a for a in A if a["score"] == "L"][0]["lo"] > 0.5 and Q[0]["lo"] > 0)
        for c in P.SENSITIVITY:
            yc = (rows["anomaly"] <= c).astype(int).to_numpy()
            if yc.sum() >= P.MIN_BAD:
                P.report(rows, yc, {"L": "L", "dip_block": "dip_block"}, f"cut_{c}", G.TEST, [("L", "dip_block")], A, Q)
    pd.DataFrame(A).to_csv(OUT / "h_auc.csv", index=False)
    pd.DataFrame(Q).to_csv(OUT / "h_paired.csv", index=False)
    print(pd.DataFrame(A).round(3).to_string(index=False))
    print(pd.DataFrame(Q).round(3).to_string(index=False))
    print(f"H2 greenness key: {h2}. H1 is added here when E4's rows exist, and C is built from its frozen coefficients.")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("stage", choices=["freeze", "test"])
    ap.add_argument("--workers", type=int, default=6)
    a = ap.parse_args()
    {"freeze": freeze, "test": test}[a.stage](a.workers)
