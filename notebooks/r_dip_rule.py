"""Stage R of docs/preregistration-2026-11-03-dip.md (rules committed in d2f9ecd): is the dip rule reading the detector or the crop?

  PYTHONPATH=src python notebooks/r_dip_rule.py

Seen seasons only (2024 and 2025 test years). Reads no 2026 value. Changes no model, label or decision.
Out: data/evaluation/r_auc.csv, r_paired.csv, r_top5.csv
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from canopy.evaluation import robustness as R

EV = Path("data/evaluation")
KEYS = ["plot", "window_id"]
SCORES = {"dip_rule": "dip_depth", "cnn": "prob"}
BOOT, MIN_BAD, CUT = 1000, 30, -0.15


def auc(y, s, w):
    return R._within(R._window_aucs(y, s, w), weighted=True)


def load() -> pd.DataFrame:
    a = pd.read_csv(EV / "a2_baselines_serving90_c2.csv")
    c = pd.read_csv(EV / "c1_threshold_labels.csv").pivot_table(index=KEYS, columns="threshold", values="label").reset_index()
    c.columns = KEYS + [f"l{t}" for t in c.columns[2:]]
    e = pd.read_csv(EV / "e0_rows.csv")[KEYS + ["anomaly"]]
    d = a.merge(c, on=KEYS, how="left").merge(e, on=KEYS, how="left")
    assert len(d) == len(a) == 18038 and not d.duplicated(KEYS).any()
    assert (d["l-21.0"] == d["y"]).all(), "C1's -21.0 labels must match the served labels"
    d["sensitive"] = (d["l-20.5"] != d["l-21.0"]) | (d["l-21.5"] != d["l-21.0"]) | d["l-20.5"].isna() | d["l-21.5"].isna()
    d["fold"] = d["fold"].astype(str)
    return d


def sanity(d):
    for f, dip, cnn in (("2024", 0.709, 0.737), ("2025", 0.695, 0.694)):
        g = d[d["fold"] == f]
        got = [auc(g["y"].to_numpy(), g[c].to_numpy(), g["window_id"].to_numpy()) for c in ("dip_depth", "prob")]
        print(f"check {f}: dip {got[0]:.3f} (recorded {dip}), CNN {got[1]:.3f} (recorded {cnn})", flush=True)
        assert abs(got[0] - dip) < 0.001 and abs(got[1] - cnn) < 0.001


def boot(g: pd.DataFrame, fn) -> tuple:
    """fn(sub DataFrame) -> {name: value}. Whole-tile resamples."""
    point = fn(g)
    tiles = g["tile"].to_numpy()
    idx_by = {t: np.where(tiles == t)[0] for t in np.unique(tiles)}
    keys = list(idx_by)
    rng = np.random.default_rng(0)
    samples = {k: [] for k in point}
    for _ in range(BOOT):
        sub = g.iloc[np.concatenate([idx_by[k] for k in rng.choice(keys, len(keys), replace=True)])]
        for k, v in fn(sub).items():
            samples[k].append(v)
    return point, {k: np.asarray(v, dtype=float) for k, v in samples.items()}


def ci(v):
    return float(np.nanquantile(v, 0.025)), float(np.nanquantile(v, 0.975))


def scores_on(sub, ycol="y"):
    y, w = sub[ycol].to_numpy(), sub["window_id"].to_numpy()
    return {m: auc(y, sub[c].to_numpy(), w) for m, c in SCORES.items()}


def record(A, Q, part, year, point, samples, n_rows, n_bad, aucs, pairs):
    for k in aucs:
        lo, hi = ci(samples[k])
        A.append({"part": part, "year": year, "score": k, "auc": point[k], "lo": lo, "hi": hi, "rows": n_rows, "bad": n_bad})
    for name, (a, b) in pairs.items():
        diff = samples[a] - samples[b]
        lo, hi = ci(diff)
        Q.append({"part": part, "year": year, "comparison": name, "diff": point[a] - point[b], "lo": lo, "hi": hi})


def r1(d, A, Q, C):
    for f, g in d.groupby("fold"):
        rob = ~g["sensitive"]
        C.append({"year": f, "rows": len(g), "sensitive": int(g["sensitive"].sum()), "sensitive_bad": int((g["sensitive"] & (g["y"] == 1)).sum()),
                  "sensitive_normal": int((g["sensitive"] & (g["y"] == 0)).sum()), "bad": int(g["y"].sum()),
                  "robust_bad": int((rob & (g["y"] == 1)).sum())})
        print(f"R1 {f}: {C[-1]}", flush=True)
        if C[-1]["robust_bad"] < MIN_BAD:
            A.append({"part": "R1_robust", "year": f, "score": "too few to test"})
            continue

        def fn(s):
            r = s[~s["sensitive"]]
            out = {f"{m}_robust": v for m, v in scores_on(r).items()}
            out.update({f"{m}_all": v for m, v in scores_on(s).items()})
            return out
        p, sm = boot(g, fn)
        record(A, Q, "R1", f, p, sm, int(rob.sum()), C[-1]["robust_bad"], list(p),
               {"dip_all_minus_robust": ("dip_rule_all", "dip_rule_robust"), "cnn_all_minus_robust": ("cnn_all", "cnn_robust"),
                "dip_minus_cnn_robust": ("dip_rule_robust", "cnn_robust")})


def r2(d, A, Q):
    for f, g in d.groupby("fold"):
        g = g[g["flag"].isin(["amplitude_shortfall", "none"])]
        n_bad = int((g["flag"] == "amplitude_shortfall").sum())
        if n_bad < MIN_BAD:
            A.append({"part": "R2_weak", "year": f, "score": "too few to test", "bad": n_bad})
            continue
        p, sm = boot(g, scores_on)
        record(A, Q, "R2_weak", f, p, sm, len(g), n_bad, list(p), {"dip_minus_cnn": ("dip_rule", "cnn")})


def r3(d, A, Q):
    g = d[d["anomaly"].notna() & d["flag"].isin(["missed_season", "none"])].copy()
    missed = g["flag"] == "missed_season"
    g["planted_look"] = missed & (g["anomaly"] > CUT)
    g["not_green"] = missed & (g["anomaly"] <= CUT)
    n1, n2 = int(g["planted_look"].sum()), int(g["not_green"].sum())
    print(f"R3 pooled: missed with a value {int(missed.sum())}: looks planted {n1}, not green {n2}; normal {int((~missed).sum())}", flush=True)
    for f, h in g.groupby("fold"):
        print(f"  {f}: looks planted {int(h['planted_look'].sum())}, not green {int(h['not_green'].sum())}", flush=True)
    if min(n1, n2) < MIN_BAD:
        A.append({"part": "R3", "year": "pooled", "score": "too few to test", "rows": n1, "bad": n2})
        return

    def fn(s):
        out = {}
        for grp in ("planted_look", "not_green"):
            sub = s[s[grp] | (s["flag"] == "none")]
            for m, v in scores_on(sub, grp).items():
                out[f"{m}_{grp}"] = v
        return out
    p, sm = boot(g, fn)
    record(A, Q, "R3", "pooled", p, sm, len(g), n1 + n2, list(p),
           {f"{m}_planted_minus_not_green": (f"{m}_planted_look", f"{m}_not_green") for m in SCORES})


def shifted(d, A):
    for t in ("-20.5", "-21.5"):
        col = f"l{t}"
        for f, g in d.groupby("fold"):
            g = g[g[col].notna()].assign(**{"y_t": lambda x: x[col].astype(int)})
            p, sm = boot(g, lambda s: scores_on(s, "y_t"))
            for k in p:
                lo, hi = ci(sm[k])
                A.append({"part": f"label_{t}", "year": f, "score": k, "auc": p[k], "lo": lo, "hi": hi, "rows": len(g), "bad": int(g["y_t"].sum())})


def top5(d) -> pd.DataFrame:
    out = []
    for m, c in SCORES.items():
        for (f, w), g in d.groupby(["fold", "window_id"]):
            top = g.nlargest(int(np.ceil(0.05 * len(g))), c)
            mis = top[top["flag"] == "missed_season"]
            mv = mis[mis["anomaly"].notna()]
            out.append({"score": m, "year": f, "window": w, "rows": len(top), "sensitive": top["sensitive"].mean(),
                        "bad": top["y"].mean(), "missed": (top["flag"] == "missed_season").mean(),
                        "missed_with_value": len(mv), "missed_looks_planted": (mv["anomaly"] > CUT).mean() if len(mv) else np.nan,
                        "base_sensitive": g["sensitive"].mean(), "base_bad": g["y"].mean()})
    return pd.DataFrame(out)


def main():
    d = load()
    sanity(d)
    A, Q, C = [], [], []
    r1(d, A, Q, C)
    r2(d, A, Q)
    r3(d, A, Q)
    shifted(d, A)
    a, q, t = pd.DataFrame(A), pd.DataFrame(Q), top5(d)
    a.to_csv(EV / "r_auc.csv", index=False)
    q.to_csv(EV / "r_paired.csv", index=False)
    t.to_csv(EV / "r_top5.csv", index=False)
    pd.DataFrame(C).to_csv(EV / "r_counts.csv", index=False)
    with pd.option_context("display.width", 220, "display.max_rows", 200, "display.float_format", "{:.3f}".format):
        print(a.to_string(index=False)); print(q.to_string(index=False)); print(t.to_string(index=False))

    def get(part, year, score):
        x = a[(a["part"] == part) & (a["year"] == year) & (a["score"] == score)]
        return None if x.empty else x.iloc[0]
    passes = {}
    for part, score in (("R1", "dip_rule_robust"), ("R2_weak", "dip_rule")):
        rows = [get(part, y, score) for y in ("2024", "2025")]
        passes[part] = all(r is not None and r["lo"] > 0.5 for r in rows)
    verdict = "reads more than the line" if passes["R1"] and passes["R2_weak"] else ("mostly the line" if not passes["R1"] else "mixed")
    r3q = q[(q["part"] == "R3") & (q["comparison"] == "dip_rule_planted_minus_not_green")]
    if r3q.empty:
        r3r = "too few to test"
    else:
        lo, hi = r3q.iloc[0]["lo"], r3q.iloc[0]["hi"]
        r3r = "points to the detector" if lo > 0 else ("points to real non-planting" if hi < 0 else "cannot tell")
    print(f"\nR1 passes: {passes['R1']}. R2 passes: {passes['R2_weak']}. Reading: {verdict}. R3: {r3r}.")


if __name__ == "__main__":
    main()
