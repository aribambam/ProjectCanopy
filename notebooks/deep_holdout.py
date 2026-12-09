"""Fresh hold-out for the deep-learning result (2026-10-11).

The deep bake-off (notebooks/deep_bakeoff.py) tested on the 584 production
boxes, whose 2024 / 2025 seasons had been examined many times, and its paired
bootstrap range for CNN minus logistic regression included zero (about 26
missed seasons per test year). This test re-scores the same models on the
4,756 training-only boxes, whose results nobody has looked at, by cross-fitting.
Everything below was fixed before any result was seen.

Split: the dense boxes are grouped into ~5 km map tiles (neighbouring boxes
share weather and irrigation schedules, so they must not be split apart);
tiles are shuffled with a fixed seed and dealt to halves A and B, balancing
box counts. For each half H: train on the 584 boxes' training rows + the other
half's rows, pre-train the CNN encoder on the 584 + other half's series only
(crops ending no later than the fold's first test window), and score H's
2024 / 2025 rows. Every dense box is scored once, by models that never saw
its labels or its radar. Folds and labels as production (standard labels,
served fields, regional windows from the 584 pool).

Contenders (settings unchanged from the deep bake-off):
  cnn_seq_feat   the adopted model: CNN + 9 measurements + prior_missed
  cnn_seq        CNN + prior_missed (for information)
  lr_hist_584    logistic + prior_missed, trained on the 584 only
  lr_hist_all    logistic + prior_missed, trained on 584 + the other half

Metric: bad-weighted within-season AUC on served fields, computed on the
pooled predictions (both halves) per fold.

Pass rule (chosen by the student before the run):
  CONFIRMED if the paired 95% interval of (cnn_seq_feat - LR) is entirely
  above zero for BOTH logistic contenders in BOTH test years, on the
  un-jittered run; otherwise NOT CONFIRMED ("likely better, not proven").
  Paired interval: 1,000 bootstrap resamples of whole tiles, both models
  scored on the same resampled rows. The adoption decision is already made;
  this result is what gets reported.

Also reported, not used for the rule: the jittered runs' ranges (0.15 dB),
missed-season / weak-harvest AUCs and the decline-5% outcomes.

Caveats written in advance: still only two test years; labels are radar
proxies; the 584 training boxes can sit next to a test tile (true of real use,
and the same for every model).

Serving-phase variant (added 2026-10-11, after the result above, before
running it): --lead-days 90 ends every CNN curve and pre-training crop 90 days
before the window start. Reason: the radar archive ends ~90 days before the
next planting window, so the served model should be trained on curves in the
same position. Same design, metric and rule; outputs get a _lead90 suffix.
Choice rule for production, fixed now: serve the 90-day model if its
un-jittered hold-out score (mean of the two years) is no more than 0.02 below
the lead-0 model's; otherwise serve lead 0.

Serving-consistent variant (A1 of docs/preregistration-2026-10-30.md, rules
committed in 4531d6c before this code was written): --serving cuts EVERYTHING
at the decision date d = window_start - 90 days, as at serving: the radar
curve and encoder (as --lead-days 90), the 9 measurements (complete seasons
before d), prior_missed and the last2_missed routing mask (windows ending
before d), and the training windows (only those ending before the fold's
first decision date). Same split, contenders, metric and verdict rule;
outputs get a _serving90 suffix and never overwrite the _lead90 files.

Run:  .venv/bin/python notebooks/deep_holdout.py [--runs 5] [--workers 6] [--lead-days 0] [--serving]
"""

import argparse
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import deep_bakeoff as D
from canopy.evaluation import robustness as R
from canopy.models import sequence as S

OUT = Path("data/evaluation")
TILE_M = 5000
SPLIT_SEED = 11
BOOT = 1000
ADOPTED = "cnn_seq_feat"
LINEAR = ["lr_hist_584", "lr_hist_all"]
METRIC = "auc_within_w_served"


def tile_halves() -> pd.DataFrame:
    """plot -> tile, half. Tiles are ~TILE_M squares; dealt to the half with
    fewer boxes so far, in a fixed-seed random order."""
    plots, _ = D._dense()
    lat0 = np.radians(plots["lat"].mean())
    ty = np.floor(plots["lat"] * 111_320 / TILE_M).astype(int)
    tx = np.floor(plots["lon"] * 111_320 * np.cos(lat0) / TILE_M).astype(int)
    out = pd.DataFrame({"plot": plots["name"], "tile": tx.astype(str) + "_" + ty.astype(str)})
    sizes = out["tile"].value_counts()
    order = np.random.default_rng(SPLIT_SEED).permutation(sizes.index.to_numpy())
    count, half_of = {"A": 0, "B": 0}, {}
    for t in order:
        h = min(count, key=count.get)
        half_of[t] = h
        count[h] += int(sizes[t])
    out["half"] = out["tile"].map(half_of)
    return out


from canopy.evaluation import e4_rules as E4R
from canopy.evaluation import serving_consistent as SC

SERVING_LEAD_DAYS = SC.SERVING_LEAD_DAYS
E4_TS, E4_DENSE_TS = Path("data/e4/timeseries"), Path("data/e4/timeseries_dense")
E4_SLOTS, E4_TEST_WINDOW = ("2026-03-20",), "2026-03-20"      # read from notebooks/e4_final_test.py windows
_history_at = SC.history_at          # names kept for notebooks/a2_baselines.py


def _serving_folds(t, lead: pd.Timedelta) -> tuple:
    """R.FOLDS with train_through moved back to the last window that ENDED
    before the fold's first decision date (pre-registered rule 3)."""
    ref = {t.mapping[w.window_id]: w for w in t.windows}
    folds = []
    for f in R.FOLDS:
        if any(w not in ref for w in f.test):      # a jittered run merged a test window away:
            folds.append(f)                        # evaluate_folds marks the fold invalid, as before
            continue
        d_first = min(ref[w].start for w in f.test) - lead
        done = sorted(wid for wid, w in ref.items() if w.end < d_first and wid != R.EXCLUDED_WINDOW)
        folds.append(R.Fold(f.name, done[-1], f.test))
    return tuple(folds)


def e4_windows(windows: list, latest) -> list:
    """2026-11-02 amendment, rule 4: "The detector holds back the latest wave as unresolved. Runs with --fresh keep
    it, for E4 only." The held-back wave is added back only while it is the 2026 test wave, i.e. when no resolved
    window already maps to the E4 slot. Once the series runs past the 2026 off-season (the 7 Dec pull), the detector
    resolves that window itself and the held-back wave is the next season (2026-10-08), which has no slot and is left
    out as in every other run. Fix of 2026-12-08, approved by the student before any share or result was seen."""
    slot = pd.Timestamp(E4_TEST_WINDOW)
    from canopy.labels.windows import WINDOW_MATCH_DAYS
    resolved = any(abs((w.start - slot).days) <= WINDOW_MATCH_DAYS for w in windows)
    return list(windows) if (resolved or latest is None) else list(windows) + [latest]


def use_fresh_data():
    """E4 of docs/preregistration-2026-11-01.md: the extended series and the 2026 test
    fold, in this worker process only. Labels, inputs and training are unchanged."""
    from canopy.evaluation import dense as DN
    DN.DENSE_TS = E4_DENSE_TS
    DN._cache = None
    if E4_SLOTS[0] not in R.EXTENDED_REFERENCE_WINDOW_IDS:
        R.EXTENDED_REFERENCE_WINDOW_IDS = R.EXTENDED_REFERENCE_WINDOW_IDS + list(E4_SLOTS)
        # The detector holds back the latest wave as unresolved. E4 keeps the 2026 wave (2 Nov rule 4); rows still
        # in progress stay unlabelled, and the 80% check decides if it can be read. See e4_windows (fix of 8 Dec).
        detect = R.detect_regional_windows
        def keep_latest(*a, **k):
            return e4_windows(*detect(*a, **k)), None
        R.detect_regional_windows = keep_latest
    R.FOLDS = (R.Fold("2026", "2025-04-03", (E4_TEST_WINDOW,)),)


def one_run(sigma: float, seed: int, lead_days: int = 0, serving: bool = False, train_seed: int = 0,
            extra: tuple = (), variants: tuple = (), fresh: bool = False) -> pd.DataFrame:
    # Pre-registered D (amendment 2026-10-31): training seed t offsets every CNN seed by 1000*t
    # (t = 0 = the original runs); extra = CNN input channels (sequence.EXTRA). Set per job,
    # since pool workers are reused.
    if fresh:   # 2026-11-02 amendment, rule 1: "No E4 model run ... while the share is below 80%."
        E4R.require_share("deep_holdout.py --fresh")
    S.SEED = 42 + 1000 * train_seed
    S.EXTRA = tuple(extra)
    if "rain" in S.EXTRA and not S.RAIN:
        from canopy.data import chirps
        S.RAIN = chirps.load()
    if serving:
        lead_days = SERVING_LEAD_DAYS
    lead = pd.Timedelta(days=lead_days)
    split = tile_halves()
    half = split.set_index("plot")["half"]
    if fresh:
        use_fresh_data()
    t = R.variant_tables(R.Variant("holdout", str(E4_TS) if fresh else "data/timeseries"), sigma, seed)
    if serving:
        dtab, dts = SC.lag_tables(t, lead, sigma, seed)
        R.FOLDS = _serving_folds(t, lead)      # this worker process only
        print(f"serving-consistent run sigma={sigma} seed={seed}: folds "
              f"{[(f.name, f.train_through) for f in R.FOLDS]}", flush=True)
    else:
        dtab, dts = D.dense_table(t, sigma, seed)
    dtab["half"] = dtab["plot"].map(half)

    D.CACHE.clear(); D.ROW_WINDOW.clear()
    series = {**t.feat_ts, **dts}
    for name, ts in series.items():
        ts.attrs["plot"] = name                      # sequence.EXTRA "rain" looks the box up by name
    keys = pd.concat([t.train_tab[["plot", "window_id", "window_start"]], dtab[["plot", "window_id", "window_start"]]])
    keys = keys.drop_duplicates(["plot", "window_id"]).reset_index(drop=True)
    keys["row_id"] = np.arange(len(keys))
    for r in keys.itertuples(index=False):
        D.CACHE[r.row_id] = S.sequence(series[r.plot], pd.Timestamp(r.window_start) - lead)
        D.ROW_WINDOW[r.row_id] = r.window_id
    idmap = keys.set_index(["plot", "window_id"])["row_id"]
    train_584 = t.train_tab.copy()
    for tab in (train_584, dtab):
        tab["row_id"] = idmap.loc[list(zip(tab["plot"], tab["window_id"]))].to_numpy()

    preds = []
    for test_half in ("A", "B"):
        train_dense = dtab[dtab["half"] != test_half]
        test = dtab[dtab["half"] == test_half].reset_index(drop=True)
        assert not set(train_dense["plot"]) & set(test["plot"])
        assert not set(train_584["plot"]) & set(test["plot"])
        combined = pd.concat([train_584, train_dense], ignore_index=True)
        pre_series = [t.feat_ts[n] for n in t.feat_ts] + [dts[n] for n in train_dense["plot"].unique()]
        D.ENCODERS.clear()
        for f in R.FOLDS:
            first_test = pd.to_datetime(test.loc[test["window_id"].isin(f.test), "window_start"]).min()
            D.ENCODERS[f.name] = S.pretrain_encoder(pre_series, first_test - lead, seed=S.SEED + seed)
        runs = {
            "lr_hist_584": (train_584, D.LR_FEATS, "logreg_fixed"),
            "lr_hist_all": (combined, D.LR_FEATS, "logreg_fixed"),
            "cnn_seq": (combined, D.SEQ_FEATS, "cnn_seq"),
            "cnn_seq_feat": (combined, D.SEQ_FEAT_FEATS, "cnn_seq_feat"),
        }
        for name, (train, feats, model) in runs.items():
            if variants and name not in variants:
                continue
            for r in R.evaluate_folds(train, feats, test_training=test, model=model, keep_predictions=True):
                if not r["valid"]:
                    continue
                p = r["_predictions"].assign(variant=name, fold=str(r["fold"]), half=test_half,
                                             sigma_db=sigma, seed=seed, train_seed=train_seed,
                                             extra="+".join(extra) or "none")
                preds.append(p)
    out = pd.concat(preds, ignore_index=True)
    return out.merge(split[["plot", "tile"]], on="plot", how="left")


def pooled_metrics(p: pd.DataFrame) -> dict:
    p = p[p["served"]]
    y, prob, w, fl = p["y"].to_numpy(), p["prob"].to_numpy(), p["window_id"].to_numpy(), p["flag"].to_numpy()
    return {
        METRIC: R._within(R._window_aucs(y, prob, w), weighted=True),
        "auc_missed_served": R._within(R._window_aucs(y, prob, w, fl, "missed_season"), weighted=True),
        "auc_shortfall_served": R._within(R._window_aucs(y, prob, w, fl, "amplitude_shortfall"), weighted=True),
        **{f"{k}_served": v for k, v in R._policy_outcomes(y, prob, w).items()},
        "test_n_served": len(p), "test_pos_served": int(y.sum()),
        "missed_n": int((fl == "missed_season").sum()),
    }


def paired_bootstrap(p: pd.DataFrame, fold: str) -> pd.DataFrame:
    """Tile-cluster bootstrap of (other - baseline) for every pair we report."""
    p = p[(p["fold"] == fold) & p["served"]]
    wide = p.pivot_table(index=["plot", "window_id"], columns="variant", values="prob").reset_index()
    meta = p.drop_duplicates(["plot", "window_id"]).set_index(["plot", "window_id"])
    wide = wide.join(meta[["y", "tile"]], on=["plot", "window_id"])
    tiles = wide["tile"].to_numpy()
    idx_by = {t: np.where(tiles == t)[0] for t in np.unique(tiles)}
    keys = list(idx_by)
    y, w = wide["y"].to_numpy(), wide["window_id"].to_numpy()
    pairs = [(a, b) for a in ("cnn_seq_feat", "cnn_seq") for b in LINEAR] + [("lr_hist_all", "lr_hist_584")]
    rng = np.random.default_rng(0)
    diffs = {pr: [] for pr in pairs}
    for _ in range(BOOT):
        idx = np.concatenate([idx_by[k] for k in rng.choice(keys, len(keys), replace=True)])
        auc = {v: R._within(R._window_aucs(y[idx], wide[v].to_numpy()[idx], w[idx]), weighted=True)
               for v in D.CONTENDERS}
        for a, b in pairs:
            diffs[(a, b)].append(auc[a] - auc[b])
    rows = []
    for (a, b), d in diffs.items():
        d = np.asarray(d, dtype=float)
        rows.append({"fold": fold, "model": a, "minus": b, "lo": np.nanquantile(d, 0.025),
                     "hi": np.nanquantile(d, 0.975), "share_above_0": float(np.nanmean(d > 0)),
                     "tiles": len(keys), "rows": len(wide)})
    return pd.DataFrame(rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=5)
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--lead-days", type=int, default=0)
    ap.add_argument("--serving", action="store_true", help="pre-registered A1: cut everything at window_start - 90 d")
    ap.add_argument("--tag", default="", help="appended to the output suffix, e.g. c2 -> _serving90_c2")
    ap.add_argument("--train-seeds", type=int, nargs="+", default=[0], help="D amendment: e.g. 0 1 2")
    ap.add_argument("--extra", nargs="*", default=[], choices=["vv", "rain"], help="D1 vv, D2 rain")
    ap.add_argument("--variants", nargs="*", default=[], help="fit only these (D: cnn_seq_feat)")
    ap.add_argument("--fresh", action="store_true", help="E4: extended series, 2026 test fold (needs --serving)")
    args = ap.parse_args()
    assert args.serving or not args.fresh
    if args.fresh:   # 2026-11-02 amendment, rule 1: "No E4 model run ... while the share is below 80%." Before any read.
        E4R.require_share("deep_holdout.py --fresh")
    sfx = "_serving90" if args.serving else (f"_lead{args.lead_days}" if args.lead_days else "")
    sfx += f"_{args.tag}" if args.tag else ""

    split = tile_halves()
    print("tiles:", split.groupby("half")["tile"].nunique().to_dict(), "boxes:", split["half"].value_counts().to_dict(),
          flush=True)

    jobs = [(0.0, 0, t) for t in args.train_seeds] + [(0.15, s, 0) for s in range(1, args.runs + 1)]
    n = len(jobs)
    with ProcessPoolExecutor(args.workers) as pool:
        preds = pd.concat(list(pool.map(one_run, [j[0] for j in jobs], [j[1] for j in jobs], [args.lead_days] * n,
                                         [args.serving] * n, [j[2] for j in jobs], [tuple(args.extra)] * n,
                                         [tuple(args.variants)] * n, [args.fresh] * n)), ignore_index=True)
    OUT.mkdir(parents=True, exist_ok=True)
    preds.to_csv(OUT / f"deep_holdout_predictions{sfx}.csv", index=False)

    rows = []
    for (sigma, seed, ts, v, fold), g in preds.groupby(["sigma_db", "seed", "train_seed", "variant", "fold"]):
        rows.append({"sigma_db": sigma, "seed": seed, "train_seed": ts, "variant": v, "fold": fold, **pooled_metrics(g)})
    runs = pd.DataFrame(rows)
    runs.to_csv(OUT / f"deep_holdout_runs{sfx}.csv", index=False)
    if args.variants or args.train_seeds != [0]:
        print(runs.drop(columns=["sigma_db", "seed"]).to_string(index=False))
        print("restricted run (D): paired comparison in notebooks/d_compare.py")
        return

    det = preds[preds["sigma_db"] == 0]
    boot = pd.concat([paired_bootstrap(det, f) for f in ("2024", "2025")], ignore_index=True)
    boot.to_csv(OUT / f"deep_holdout_paired{sfx}.csv", index=False)
    rule = boot[(boot["model"] == ADOPTED) & boot["minus"].isin(LINEAR)]
    verdict = "CONFIRMED" if (rule["lo"] > 0).all() and len(rule) == 4 else "NOT CONFIRMED"

    with pd.option_context("display.width", 220, "display.max_columns", 30, "display.float_format", "{:.3f}".format):
        print("\nun-jittered run, pooled hold-out:")
        print(runs[runs.sigma_db == 0].drop(columns=["sigma_db", "seed"]).to_string(index=False))
        jit = runs[runs.sigma_db > 0]
        if len(jit):
            print("\njittered runs (min / mean / max):")
            print(jit.groupby(["variant", "fold"])[[METRIC, "auc_missed_served", "caught_5_served",
                                                     "profit_lift_5_served"]].agg(["min", "mean", "max"]).to_string())
        print("\npaired tile bootstrap (un-jittered):")
        print(boot.to_string(index=False))
    print(f"\nVERDICT ({ADOPTED} minus both logistic models, both years, 95% interval above 0): {verdict}")


if __name__ == "__main__":
    main()
