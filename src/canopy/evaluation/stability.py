"""Model monitoring (2026-11-06): is the model still working?

Two checks, as a lender monitors a scorecard:

- Before outcomes are known: population stability. Each characteristic (a measurement the model reads, the radar level,
  the score itself) is binned on a frozen baseline, and this period's spread over the same bins is compared with it:
  PSI = sum over bins of (actual share - expected share) x ln(actual / expected). The usual credit-scoring reading is
  below 0.10 stable, 0.10 to 0.25 watch, above 0.25 shifted. PSI sees inputs that look unlike the training seasons; it
  cannot see a change in how inputs relate to outcomes when the inputs themselves look the same.
- After outcomes are known: a back-test. The scores live at a season's decision date are banded as on the dashboard
  (Elevated riskiest 10%, Moderate next 20%, Low the rest) and each band's realised bad-season rate is compared with
  the rate seen in testing.

The thresholds below are written here before any period was monitored; they are a design choice, not tuned.
"""

import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

PSI_WATCH, PSI_SHIFT = 0.10, 0.25
N_BINS = 10
EPS = 1e-4
BANDS = [(0.10, "Elevated"), (0.30, "Moderate"), (1.01, "Low")]     # as B2 (notebooks/b_fairness_calibration.py)
BACKTEST_MIN_AUC = 0.60      # below this the season's ranking failed
RADAR_DAYS = 365


def verdict(psi: float) -> str:
    return "shifted" if psi > PSI_SHIFT else "watch" if psi >= PSI_WATCH else "stable"


MIN_BIN_SHARE = 0.05         # each bin holds at least this share of the baseline (usual PSI practice)
# Which characteristics can raise the alarm. Decided after the first replay run (2026-11-06), so the replay does not
# validate this choice independently; see execution notes. Shown but not alarmed:
#   record length: counts grow, a spread measured over more seasons comes out wider, seasons per year rises as the
#     partial seasons at the record's edges weigh less (their median moves season by season in the training table);
#   radar level: shared by every block in a year, so it moves with each year's weather (it moved in 2024-25 with the
#     model still working); useful as a sign of a universal shock or a sensor change, not of a broken model;
#   score: its spread depends on the model's own scale (it gave false alarms for the tree model in the replay).
# Alarmed: the four averages the model reads (season length, peak growth, growth speed, days off the schedule).
RECORD_LENGTH = ("flood_anomaly_count", "cycles_per_year", "season_length_std_days", "peak_amplitude_std_db",
                 "consistency_score", "n_canonical_events", "observed_years")
CONTEXT = ("radar_median_vh", "radar_p5_vh", "score")
NOT_ALARMED = RECORD_LENGTH + CONTEXT


def bins_for(baseline) -> dict:
    """Bin edges from the baseline: deciles (or the midpoints between values when there are few), then neighbouring
    bins merged until each holds at least MIN_BIN_SHARE of the baseline. Tied values never split into slivers."""
    x = np.sort(pd.Series(baseline, dtype=float).dropna().to_numpy())
    values = np.unique(x)
    if len(values) <= N_BINS:
        edges = list((values[:-1] + values[1:]) / 2)
    else:
        edges = list(np.unique(np.quantile(x, np.linspace(0, 1, N_BINS + 1)[1:-1])))
    while edges:
        sh = np.bincount(np.searchsorted(np.asarray(edges), x, side="right"), minlength=len(edges) + 1) / len(x)
        i = int(np.argmin(sh))
        if sh[i] >= MIN_BIN_SHARE:
            break
        # merge bin i with its smaller neighbour by dropping the edge between them
        j = i - 1 if i == len(sh) - 1 or (i > 0 and sh[i - 1] <= sh[i + 1]) else i
        edges.pop(j)
    return {"kind": "edges", "edges": [float(e) for e in edges]}


def shares(x, bins: dict) -> np.ndarray:
    x = pd.Series(x, dtype=float).dropna().to_numpy()
    edges = np.asarray(bins["edges"])
    counts = np.bincount(np.searchsorted(edges, x, side="right"), minlength=len(edges) + 1)
    return counts / max(counts.sum(), 1)


def psi(expected: np.ndarray, actual: np.ndarray) -> float:
    e, a = np.clip(np.asarray(expected, float), EPS, None), np.clip(np.asarray(actual, float), EPS, None)
    return float(np.sum((a - e) * np.log(a / e)))


def make_baseline(frames: dict, note: str) -> dict:
    """frames: {characteristic: baseline values}. Returns a JSON-able frozen baseline."""
    out = {"note": note, "psi_watch": PSI_WATCH, "psi_shift": PSI_SHIFT, "characteristics": {}}
    for name, x in frames.items():
        b = bins_for(x)
        out["characteristics"][name] = {**b, "expected": shares(x, b).tolist(), "n": int(pd.Series(x).notna().sum()),
                                        "median": float(pd.Series(x).median())}
    return out


def compare(baseline: dict, current: dict) -> pd.DataFrame:
    """current: {characteristic: this period's values}. One row per characteristic, worst first."""
    rows = []
    for name, b in baseline["characteristics"].items():
        if name not in current:
            continue
        x = pd.Series(current[name], dtype=float)
        p = psi(b["expected"], shares(x, b))
        rows.append({"characteristic": name, "psi": round(p, 4), "verdict": verdict(p), "n": int(x.notna().sum()),
                     "alarmed": name not in NOT_ALARMED,
                     "why_not_alarmed": "record length" if name in RECORD_LENGTH else "context" if name in CONTEXT else None,
                     "baseline_median": round(b["median"], 3), "current_median": round(float(x.median()), 3)})
    return pd.DataFrame(rows).sort_values("psi", ascending=False).reset_index(drop=True)


def overall(table: pd.DataFrame) -> dict:
    """The worst characteristic that can raise the alarm (NOT_ALARMED ones are shown but not counted)."""
    t = table[~table["characteristic"].isin(NOT_ALARMED)]
    worst = t.iloc[0] if len(t) else None
    return {"verdict": "shifted" if (t["verdict"] == "shifted").any() else "watch" if (t["verdict"] == "watch").any()
            else "stable", "worst": None if worst is None else worst["characteristic"],
            "worst_psi": None if worst is None else float(worst["psi"]),
            "n_watch": int((t["verdict"] == "watch").sum()), "n_shifted": int((t["verdict"] == "shifted").sum())}


def radar_level(ts: pd.DataFrame, at, days: int = RADAR_DAYS) -> tuple:
    """(median VH, 5th-percentile VH) over the ascending readings in the `days` before `at`: the radar's general level
    and how deep its flood dips go. A sensor or processing change moves both without anything changing on the ground."""
    at = pd.Timestamp(at)
    r = ts[(ts["orbit_pass"] == "ASCENDING") & (ts["date"] < at) & (ts["date"] >= at - pd.Timedelta(days=days))]["VH"]
    return (float(r.median()), float(r.quantile(0.05))) if len(r) >= 5 else (np.nan, np.nan)


def bands(prob) -> np.ndarray:
    q = pd.Series(prob).rank(ascending=False, method="first").to_numpy() / len(prob)
    return np.array([next(b for c, b in BANDS if x <= c) for x in q])


def _wilson(k: int, n: int, z: float = 1.96) -> tuple:
    if n == 0:
        return (np.nan, np.nan)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, c - h), min(1.0, c + h))


def _auc(y, s):
    return float(roc_auc_score(y, s)) if 0 < y.sum() < len(y) else None


def backtest(prob, y, expected: dict = None, flags=None) -> dict:
    """One season: the scores live at its decision date (prob) against its outcomes (y, 1 = bad).
    expected: {band: (rate, lo, hi)} from testing. Verdict: 'failed' if the season's ranking is below
    BACKTEST_MIN_AUC or the Elevated band did no worse than the Low band; 'watch' if the bands are out of order or the
    Elevated band's rate fell below the tested interval; otherwise 'passed'.
    flags (the label's kind per row, "missed_season" or another bad kind): also reports the two kinds apart, each against
    normal seasons, and their mix (split back-test, 2026-11-06). The model is strong on missed seasons and weak on weak
    harvests, so a season of mostly weak harvests reads low without the model having broken; the split shows which."""
    prob, y = np.asarray(prob, float), np.asarray(y, int)
    b = bands(prob)
    out = {"n": int(len(y)), "bad": int(y.sum()), "bad_rate": float(y.mean()),
           "auc": float(roc_auc_score(y, prob)) if 0 < y.sum() < len(y) else None, "bands": {}}
    for name in ("Elevated", "Moderate", "Low"):
        m = b == name
        k, n = int(y[m].sum()), int(m.sum())
        lo, hi = _wilson(k, n)
        out["bands"][name] = {"n": n, "bad": k, "rate": k / n if n else None, "lo": lo, "hi": hi,
                              "expected": None if not expected else expected[name]}
    r = {k: v["rate"] for k, v in out["bands"].items()}
    in_order = r["Elevated"] > r["Moderate"] > r["Low"]
    below = bool(expected) and r["Elevated"] < expected["Elevated"][1]
    out["bands_in_order"] = bool(in_order)
    if flags is not None:
        f = np.asarray(flags, dtype=object)
        missed, normal = (y == 1) & (f == "missed_season"), y == 0
        weak = (y == 1) & ~missed
        out["kinds"] = {"missed": int(missed.sum()), "weak": int(weak.sum()),
                        "missed_share": float(missed.sum() / max(y.sum(), 1)),
                        "auc_missed": _auc(missed[missed | normal].astype(int), prob[missed | normal]),
                        "auc_weak": _auc(weak[weak | normal].astype(int), prob[weak | normal])}
        k = out["kinds"]
        out["reading"] = ("missed seasons ranked, weak harvests not" if (k["auc_missed"] or 0) >= BACKTEST_MIN_AUC
                          and (k["auc_weak"] or 0) < BACKTEST_MIN_AUC else
                          "both kinds ranked" if (k["auc_missed"] or 0) >= BACKTEST_MIN_AUC else "missed seasons not ranked")
    out["verdict"] = ("failed" if (out["auc"] is not None and out["auc"] < BACKTEST_MIN_AUC) or r["Elevated"] <= r["Low"]
                      else "watch" if not in_order or below else "passed")
    return out


def expected_band_rates(b2_csv: Path) -> dict:
    """{band: (rate, lo, hi)}: the two test years of B2 averaged, interval from the lower lo to the higher hi."""
    c = pd.read_csv(b2_csv, dtype={"fold": str})
    return {b: (float(c[f"bad_rate_{b}"].mean()), float(c[f"bad_rate_{b}_lo"].min()), float(c[f"bad_rate_{b}_hi"].max()))
            for b in ("Elevated", "Moderate", "Low")}


def _clean(o):
    if isinstance(o, dict):
        return {k: _clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_clean(v) for v in o]
    if isinstance(o, (np.floating, float)):
        return None if np.isnan(o) else float(o)
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, np.bool_):
        return bool(o)
    return o


def save_json(path: Path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(_clean(obj), indent=2))


# ---------- serving side: what the weekly refresh and the dashboard monitor ----------
BASELINE = Path("data/refresh/stability_baseline.json")
SCORE_HISTORY = Path("data/refresh/score_history")
BACKTESTS = Path("data/refresh/backtests")
LEAD_DAYS = 90
MIN_LABELLED_SHARE = 0.8     # a season is back-tested once this share of its scored blocks has a label


def radar_levels(ts_dir: Path, plots, at) -> tuple:
    lv = [radar_level(pd.read_parquet(Path(ts_dir) / f"{p}.parquet"), at) for p in plots]
    return pd.Series([x[0] for x in lv]), pd.Series([x[1] for x in lv])


def serving_characteristics(root: Path, feature_columns, scores_csv: Path) -> dict:
    """This period's values: the measurements of today's scored blocks, their radar level over the last year, and
    today's scores. root: a folder laid out like the repository (the repository or a refresh snapshot)."""
    root = Path(root)
    sc = pd.read_csv(root / scores_csv)
    auto = sc[sc["route"] == "auto"]
    feats = pd.read_csv(root / "data/features/agricultural_features_mada.csv").set_index("plot").reindex(auto["plot"])
    ts_dir = root / "data/timeseries"
    cutoff = max(pd.read_parquet(ts_dir / f"{p}.parquet", columns=["date"])["date"].max() for p in auto["plot"]) + pd.Timedelta(days=1)
    med, p5 = radar_levels(ts_dir, auto["plot"], cutoff)
    return {**{c: feats[c].reset_index(drop=True) for c in feature_columns}, "radar_median_vh": med, "radar_p5_vh": p5,
            "score": auto["p_distress"].reset_index(drop=True)}


def build_baseline(root: Path, feature_columns, scores_csv: Path, excluded_window: str) -> dict:
    """Frozen once: measurements and radar level of the training rows (the 584 blocks' past seasons, 2021-2025, at
    each season's decision date) and the scores at launch."""
    root = Path(root)
    tr = pd.read_csv(root / "data/training/training_table.csv")
    tr = tr[tr["window_id"] != excluded_window]
    dec = pd.to_datetime(tr["window_start"]) - pd.Timedelta(days=LEAD_DAYS)
    ts = {p: pd.read_parquet(root / "data/timeseries" / f"{p}.parquet") for p in tr["plot"].unique()}
    lv = [radar_level(ts[p], d) for p, d in zip(tr["plot"], dec)]
    sc = pd.read_csv(root / scores_csv)
    frames = {**{c: tr[c] for c in feature_columns}, "radar_median_vh": pd.Series([x[0] for x in lv]),
              "radar_p5_vh": pd.Series([x[1] for x in lv]), "score": sc.loc[sc["route"] == "auto", "p_distress"]}
    b = make_baseline(frames, f"training rows: {len(tr)} block-seasons, windows {tr['window_id'].min()} to "
                              f"{tr['window_id'].max()} (excluding {excluded_window}); score: the scores at launch")
    b["built"] = pd.Timestamp.today().date().isoformat()
    return b


def check(root: Path, feature_columns, scores_csv: Path, baseline: dict) -> dict:
    table = compare(baseline, serving_characteristics(root, feature_columns, scores_csv))
    return {**overall(table), "table": table.to_dict("records"), "baseline": baseline["note"],
            "baseline_built": baseline.get("built")}


def due_backtests(labels: pd.DataFrame, history_dir: Path, done_dir: Path, scored_plots, radar_to: str) -> list:
    """Seasons that can be back-tested now: finished before radar_to, labelled for most scored blocks, not done yet,
    and with a saved score from on or before their decision date. Returns [(window_id, score file)]."""
    hist = sorted(Path(history_dir).glob("*.csv"))
    out = []
    for w, g in labels.groupby("window_id"):
        if (Path(done_dir) / f"live_{w}.json").exists() or str(g["window_end"].max()) >= radar_to:
            continue
        decision = (pd.Timestamp(g["window_start"].min()) - pd.Timedelta(days=LEAD_DAYS)).date().isoformat()
        before = [h for h in hist if h.stem <= decision]
        if before and g["plot"].isin(scored_plots).sum() >= MIN_LABELLED_SHARE * len(scored_plots):
            out.append((w, before[-1]))
    return out


def run_backtest(window: str, labels: pd.DataFrame, score_file: Path, expected: dict) -> dict:
    s = pd.read_csv(score_file)
    s = s[s["route"] == "auto"].set_index("plot")["p_distress"]
    lab = labels[(labels["window_id"] == window) & labels["plot"].isin(s.index)]
    bt = backtest(s.reindex(lab["plot"]).to_numpy(), lab["label"].to_numpy(), expected, lab["criteria_flags"].to_numpy())
    return {"window": window, "source": f"live scores of {score_file.stem}", **bt}
