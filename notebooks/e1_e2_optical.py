"""E1 and E2 of docs/preregistration-2026-11-01.md (rules committed in 5f7d2f1).

E1: does the model rank seasons that look failed from Sentinel-2, a label that
uses no radar and no -21 dB line?
E2: is the radar/optical disagreement concentrated in mixed boxes?

Needs notebooks/e0_label_oddities.py (optical anomaly per row), the 3 C-stage
trainings (_serving90_d0), and the A2 baselines (_serving90_c2).

Run:  PYTHONPATH=src .venv/bin/python notebooks/e1_e2_optical.py
Out:  data/evaluation/e1_auc.csv, e1_paired.csv, e1_agreement.csv, e2_purity.csv, e2_terciles.csv
"""

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from canopy.evaluation import robustness as R

OUT = Path("data/evaluation")
CUT = -0.15
SENSITIVITY = (-0.10, -0.20)
SEEDS = (0, 1, 2)
BOOT = 1000
MIN_BAD = 30
BOX_HA = 6.25
Q = (0.025, 0.975)
SCORES = ["dip_depth", "persistence", "lr_hist_all"]


def auc(y, s, w):
    return R._within(R._window_aucs(y, s, w), weighted=True)


def load() -> pd.DataFrame:
    keys = ["fold", "plot", "window_id"]
    rows = pd.read_csv(OUT / "e0_rows.csv", dtype={"fold": str})
    d0 = pd.read_csv(OUT / "deep_holdout_predictions_serving90_d0.csv", dtype={"fold": str})
    d0 = d0[(d0["variant"] == "cnn_seq_feat") & (d0["sigma_db"] == 0) & d0["served"]]
    wide = d0.pivot_table(index=keys, columns="train_seed", values="prob")
    wide.columns = [f"cnn_{s}" for s in wide.columns]
    a2 = pd.read_csv(OUT / "a2_baselines_serving90_c2.csv", dtype={"fold": str})[keys + ["dip_depth", "persistence"]]
    c2 = pd.read_csv(OUT / "deep_holdout_predictions_serving90_c2.csv", dtype={"fold": str})
    lr = c2[(c2["variant"] == "lr_hist_all") & (c2["sigma_db"] == 0)][keys + ["prob"]].rename(columns={"prob": "lr_hist_all"})
    r = rows.merge(wide.reset_index(), on=keys, how="left").merge(a2, on=keys, how="left").merge(lr, on=keys, how="left")
    need = [f"cnn_{s}" for s in SEEDS] + SCORES
    assert not r[need].isna().any().any(), r[need].isna().sum().to_dict()
    return r


def sanity(r: pd.DataFrame):
    """Reproduce the recorded radar-label AUCs before using the merged table."""
    for f, want_dip, want_cnn in (("2024", 0.709, 0.735), ("2025", 0.695, 0.726)):
        g = r[r["fold"] == f]
        y, w = g["y"].to_numpy(), g["window_id"].to_numpy()
        dip = auc(y, g["dip_depth"].to_numpy(), w)
        cnn = np.mean([auc(y, g[f"cnn_{s}"].to_numpy(), w) for s in SEEDS])
        print(f"check {f}: radar-label AUC dip {dip:.3f} (recorded {want_dip}), CNN {cnn:.3f} (recorded {want_cnn})")
        assert abs(dip - want_dip) < 0.001 and abs(cnn - want_cnn) < 0.001


def score_all(y, cols, w):
    out = {m: auc(y, c, w) for m, c in cols.items() if m != "cnn"}
    out["cnn"] = float(np.nanmean([auc(y, c, w) for c in cols["cnn"]]))
    return out


def boot_aucs(g: pd.DataFrame, y: np.ndarray) -> tuple[dict, dict]:
    w = g["window_id"].to_numpy()
    cols = {m: g[m].to_numpy() for m in SCORES}
    cols["cnn"] = [g[f"cnn_{s}"].to_numpy() for s in SEEDS]
    point = score_all(y, cols, w)
    tiles = g["tile"].to_numpy()
    idx_by = {t: np.where(tiles == t)[0] for t in np.unique(tiles)}
    keys = list(idx_by)
    rng = np.random.default_rng(0)
    samples = {m: [] for m in point}
    for _ in range(BOOT):
        i = np.concatenate([idx_by[k] for k in rng.choice(keys, len(keys), replace=True)])
        res = score_all(y[i], {m: (c[i] if m != "cnn" else [x[i] for x in c]) for m, c in cols.items()}, w[i])
        for m, v in res.items():
            samples[m].append(v)
    return point, {m: np.asarray(v, dtype=float) for m, v in samples.items()}


def e1(r: pd.DataFrame):
    aucs, paired, agree = [], [], []
    for fold, g0 in r.groupby("fold"):
        has = g0[g0["anomaly"].notna()]
        agree.append({"fold": fold, "rows": len(g0), "with_value": len(has), "optical_bad": int((has["anomaly"] <= CUT).sum()),
                      "radar_missed": int((has["criteria_flags"] == "missed_season").sum()),
                      "radar_bad": int(has["y"].sum()),
                      "both_missed": int(((has["anomaly"] <= CUT) & (has["criteria_flags"] == "missed_season")).sum()),
                      "both_bad": int(((has["anomaly"] <= CUT) & (has["y"] == 1)).sum())})
        runs = [("optical", CUT, has), ("optical_radar_normal_rows", CUT, has[has["y"] == 0])]
        runs += [(f"optical_cut_{c}", c, has) for c in SENSITIVITY]
        for name, cut, g in runs:
            y = (g["anomaly"] <= cut).astype(int).to_numpy()
            if y.sum() < MIN_BAD:
                aucs.append({"fold": fold, "set": name, "bad": int(y.sum()), "rows": len(g), "too_few": True})
                continue
            point, samples = boot_aucs(g, y)
            for m, v in point.items():
                aucs.append({"fold": fold, "set": name, "model": m, "auc": v, "lo": np.nanquantile(samples[m], Q[0]),
                             "hi": np.nanquantile(samples[m], Q[1]), "bad": int(y.sum()), "rows": len(g), "too_few": False})
            d = samples["cnn"] - samples["dip_depth"]
            paired.append({"fold": fold, "set": name, "diff": point["cnn"] - point["dip_depth"],
                           "lo": np.nanquantile(d, Q[0]), "hi": np.nanquantile(d, Q[1]),
                           "share_above_0": float(np.nanmean(d > 0))})
    A, P, G = pd.DataFrame(aucs), pd.DataFrame(paired), pd.DataFrame(agree)
    A.to_csv(OUT / "e1_auc.csv", index=False)
    P.to_csv(OUT / "e1_paired.csv", index=False)
    G.to_csv(OUT / "e1_agreement.csv", index=False)
    with pd.option_context("display.width", 200, "display.float_format", "{:.3f}".format, "display.max_rows", 100):
        print("\nE1 agreement between the labels\n", G.to_string(index=False))
        print("\nE1 AUC\n", A.to_string(index=False))
        print("\nE1 CNN minus dip rule\n", P.to_string(index=False))
    a = A[(A["set"] == "optical") & (A["model"] == "cnn")]
    p = P[P["set"] == "optical"]
    real = len(a) == 2 and bool((a["lo"] > 0.5).all())
    clear = p[p["lo"] > 0]
    adds = len(clear) >= 1 and bool((p["diff"] >= 0).all())
    print(f"\nE1 reading: signal real: {real}; CNN adds to the rule: {adds}")


def e2(r: pd.DataFrame):
    fields = json.loads(Path("data/fieldlevel_s2/fields.json").read_text())
    largest = pd.DataFrame([(v["box"], v["area_ha"]) for v in fields.values()], columns=["plot", "ha"]).groupby("plot")["ha"].max()
    purity = (largest / BOX_HA).clip(upper=1.0).rename("purity")
    r = r.join(purity, on="plot")
    boxes = r.drop_duplicates("plot").dropna(subset=["purity"])
    edges = boxes["purity"].quantile([1 / 3, 2 / 3]).to_numpy()
    r["tercile"] = np.select([r["purity"].isna(), r["purity"] <= edges[0], r["purity"] <= edges[1]],
                             ["no_outline", "mixed", "middle"], "pure")
    print(f"\nE2 purity tercile edges {edges.round(3)}; boxes per group", r.drop_duplicates("plot")["tercile"].value_counts().to_dict())
    m = r[(r["criteria_flags"] == "missed_season") & r["anomaly"].notna()].copy()
    m["usual"] = (m["anomaly"] > CUT).astype(float)
    tab = m.groupby("tercile")["usual"].agg(rows="size", share_usual="mean").reset_index()
    pm = m[m["tercile"].isin(["mixed", "pure"])]
    point = pm[pm["tercile"] == "mixed"]["usual"].mean() - pm[pm["tercile"] == "pure"]["usual"].mean()
    keys = pm["tile"].unique()
    by = {t: g for t, g in pm.groupby("tile")}
    rng = np.random.default_rng(0)
    ds = []
    for _ in range(BOOT):
        s = pd.concat([by[t] for t in rng.choice(keys, len(keys), replace=True)])
        a, b = s[s["tercile"] == "mixed"]["usual"], s[s["tercile"] == "pure"]["usual"]
        ds.append(a.mean() - b.mean() if len(a) and len(b) else np.nan)
    lo, hi = np.nanquantile(ds, Q[0]), np.nanquantile(ds, Q[1])
    tab.to_csv(OUT / "e2_purity.csv", index=False)
    print("\nE2 radar-missed rows that look like the box's usual seasons\n", tab.round(3).to_string(index=False))
    print(f"mixed minus pure {point:+.3f} (95% {lo:+.3f} to {hi:+.3f}); mixing supported: {bool(lo > 0)}")
    rows = []
    for (fold, t), g in r.groupby(["fold", "tercile"]):
        w = g["window_id"].to_numpy()
        row = {"fold": fold, "tercile": t, "rows": len(g), "radar_bad": int(g["y"].sum()),
               "cnn_radar": float(np.mean([auc(g["y"].to_numpy(), g[f"cnn_{s}"].to_numpy(), w) for s in SEEDS])),
               "dip_radar": auc(g["y"].to_numpy(), g["dip_depth"].to_numpy(), w)}
        h = g[g["anomaly"].notna()]
        y = (h["anomaly"] <= CUT).astype(int).to_numpy()
        row["optical_bad"] = int(y.sum())
        if y.sum() >= 10:
            wh = h["window_id"].to_numpy()
            row["cnn_optical"] = float(np.mean([auc(y, h[f"cnn_{s}"].to_numpy(), wh) for s in SEEDS]))
            row["dip_optical"] = auc(y, h["dip_depth"].to_numpy(), wh)
        rows.append(row)
    t = pd.DataFrame(rows)
    t.to_csv(OUT / "e2_terciles.csv", index=False)
    with pd.option_context("display.width", 200, "display.float_format", "{:.3f}".format):
        print("\nE2 per purity tercile (reported, not in a rule)\n", t.to_string(index=False))


def main():
    r = load()
    sanity(r)
    e1(r)
    e2(r)


if __name__ == "__main__":
    main()
