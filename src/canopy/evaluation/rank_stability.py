"""Rank and explanation stability (IR section 3.6).

AUC says how well the model orders fields on average. A lender acts on a
list -- the riskiest 5% are declined -- and gives each field its reasons.
This test asks whether that list and those reasons survive small changes
that should not matter. Credit analogy: rebuilding a scorecard on a fresh
development sample, or re-running it after a small data-quality fix, and
checking that the decline list and the adverse-action reasons don't churn.

Two sources of disturbance, each run many times:
  jitter     -- Gaussian noise (0.15 dB, as the robustness harness) on every
                radar reading; seasons, labels, features and model all rebuilt.
                Measurement noise / small preprocessing changes.
  bootstrap  -- the served model refit on a resample of the training fields
                (drawn with replacement, all of a field's seasons together);
                inputs unchanged. Development-sample variation.

What is measured (criteria fixed before the first run, 2026-10-09):
  Today's decline list (production model, refit on all labelled seasons,
  scoring the fields the credit score routes to "auto"):
    - overlap of the top-5% list between runs, and with the un-disturbed list
      (two random 5% lists share ~5% on average)
    - per field: share of runs in which it is in the top 5%. "Core" = >= 80%.
    - Spearman correlation of all scores between runs
    - rank spread per field (5th-95th percentile of its rank)
    - explanations: share of fields whose #1 reason matches the un-disturbed
      #1 reason; overlap of the top-3 reason sets
  Past test seasons (jitter only, rolling folds as the harness): overlap of
  each season's within-season top-5% list between runs.

Routing (auto / held back) is taken from data/scores/scores.csv for every run:
it depends on how thin a field's record is, which 0.15 dB of noise does not
change.

The 2026-10-09 runs measured the XGBoost model of the time (one_run). Since
2026-10-12 the served model is the CNN; one_run_cnn rebuilds it exactly as
scoring.fit_served_cnn does (584 + training-only boxes, curves ending
SERVING_LEAD_DAYS before each window, fixed network seeds), so the same
summaries apply. Jitter also disturbs the training-only boxes; bootstrap
resamples all training boxes but leaves the unlabelled pre-training alone
(it uses no outcomes). Past test seasons: rolling folds as the harness, CNN
pre-trained only on readings before each fold's first test window.
"""

import contextlib
import io
from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

from canopy.evaluation.robustness import FOLDS, Variant, variant_tables
from canopy.labels.training import assert_no_leakage, compute_trailing_features
from canopy.models.dataset import EXCLUDED_WINDOW, X_y
from canopy.evaluation.robustness import PRODUCTION_MODEL, SELECTORS
from canopy.reports.scoring import N_TOP_DRIVERS, score_plots_tree as score_plots   # XGBoost run (IR 3.6, 2026-10-09)

DECLINE_SHARE = 0.05
CORE_SHARE = 0.80
SCORES_PATH = Path("data/scores/scores.csv")


def _fit(train: pd.DataFrame, features, model: str = None):
    X, y = X_y(train, features)
    return SELECTORS[model or PRODUCTION_MODEL](X, y, train["plot"].to_numpy())[0]


def _bootstrap_fields(train: pd.DataFrame, seed: int) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    fields = train["plot"].unique()
    pick = rng.choice(fields, size=len(fields), replace=True)
    by_field = {p: g for p, g in train.groupby("plot")}
    return pd.concat([by_field[p] for p in pick], ignore_index=True)


def one_run(source: str, seed: int, feature_ts: str = "data/timeseries", drop_features: tuple = (),
            model: str = None) -> dict:
    """source: 'none' (un-disturbed), 'jitter' or 'bootstrap'. Returns today's
    scores + reasons for auto-routed fields, and (jitter/none) test-season scores."""
    sigma = 0.15 if source == "jitter" else 0.0
    t = variant_tables(Variant("rank", feature_ts, drop_features=tuple(drop_features)), sigma, seed)
    train_all = t.train_tab[t.train_tab["window_id"] != EXCLUDED_WINDOW].reset_index(drop=True)
    if source == "bootstrap":
        train_all = _bootstrap_fields(train_all, seed)
    fitted = _fit(train_all, t.features, model)

    archive_end = max(ts["date"].max() for ts in t.feat_ts.values())
    cutoff = archive_end + pd.Timedelta(days=1)
    today, _, max_used = compute_trailing_features(t.plots, t.feat_seasons, t.feat_ts, cutoff)
    assert_no_leakage(max_used, cutoff, context="rank stability scoring")
    routes = pd.read_csv(SCORES_PATH).set_index("plot")["route"]
    today = today[today["plot"].map(routes).eq("auto")].reset_index(drop=True)
    with contextlib.redirect_stdout(io.StringIO()):
        scored, _ = score_plots(today, fitted, t.features)
    scored = scored.set_index("plot")

    tests = []
    if source != "bootstrap":
        for f in FOLDS:
            tr = train_all[train_all["window_id"] <= f.train_through].reset_index(drop=True)
            te = t.standard[t.standard["window_id"].isin(f.test)].reset_index(drop=True)
            m = _fit(tr, t.features, model)
            X_te, y_te = X_y(te, t.features)
            tests.append(te[["plot", "window_id"]].assign(fold=f.name, label=y_te,
                                                          prob=m.predict_proba(X_te)[:, 1]))
    return {"source": source, "seed": seed, "scored": scored,
            "tests": pd.concat(tests, ignore_index=True) if tests else None}


def _cnn_cache(table: pd.DataFrame, series: dict, lead) -> dict:
    from canopy.models import sequence as S
    return {i: S.sequence(series[p], pd.Timestamp(ws) - lead)
            for i, (p, ws) in enumerate(zip(table["plot"], table["window_start"]))}


def _fit_cnn(table: pd.DataFrame, series: dict, encoder_cutoff, lead):
    from canopy.models import sequence as S
    from canopy.reports.scoring import SCALAR_COLUMNS
    cache = _cnn_cache(table, series, lead)
    X = np.column_stack([np.arange(len(table)), table[SCALAR_COLUMNS].to_numpy(dtype=float)])
    encoder = S.pretrain_encoder(list(series.values()), encoder_cutoff, seed=S.SEED)
    return S.fit_sequence_model(X, table["label"].to_numpy(dtype=int), table["plot"].to_numpy(), cache,
                                encoder_state=encoder)[0]


def one_run_cnn(source: str, seed: int, with_tests: bool = True) -> dict:
    """one_run for the served CNN (see module docstring). Same return shape."""
    from canopy.evaluation import dense as DENSE
    from canopy.models import sequence as S
    from canopy.reports.scoring import SCALAR_COLUMNS, SERVING_LEAD_DAYS, serving_cutoff, serving_inputs
    from canopy.reports.scoring import score_plots as score_cnn
    sigma = 0.15 if source == "jitter" else 0.0
    lead = pd.Timedelta(days=SERVING_LEAD_DAYS)
    t = variant_tables(Variant("served", "data/timeseries"), sigma, seed)
    dtab, dts = DENSE.dense_table(t, sigma, seed)
    table = pd.concat([t.train_tab, dtab], ignore_index=True)
    table = table[table["window_id"] != EXCLUDED_WINDOW].reset_index(drop=True)
    if source == "bootstrap":
        table = _bootstrap_fields(table, seed)
    series = {**t.feat_ts, **dts}
    cutoff = serving_cutoff(t.feat_ts)
    with contextlib.redirect_stdout(io.StringIO()):
        ens = _fit_cnn(table, series, cutoff, lead)

    today, _, max_used = compute_trailing_features(t.plots, t.feat_seasons, t.feat_ts, cutoff)
    assert_no_leakage(max_used, cutoff, context="rank stability scoring (CNN)")
    routes = pd.read_csv(SCORES_PATH).set_index("plot")["route"]
    today = today[today["plot"].map(routes).eq("auto")].reset_index(drop=True)
    seqs, scalars = serving_inputs(today, t.feat_ts, t.labels, cutoff)
    scored = score_cnn(today, ens, seqs, scalars, cutoff)[0].set_index("plot")

    tests = []
    if source != "bootstrap" and with_tests:
        for f in FOLDS:
            tr = table[table["window_id"] <= f.train_through].reset_index(drop=True)
            te = t.standard[t.standard["window_id"].isin(f.test)].reset_index(drop=True)
            first_test = pd.to_datetime(te["window_start"]).min()
            with contextlib.redirect_stdout(io.StringIO()):
                m = _fit_cnn(tr, series, first_test - lead, lead)
            seq_te = np.stack(list(_cnn_cache(te, series, lead).values()))
            margin = m.margin(seq_te, te[SCALAR_COLUMNS].to_numpy(dtype=float))
            tests.append(te[["plot", "window_id"]].assign(fold=f.name, label=te["label"].to_numpy(dtype=int),
                                                          prob=1.0 / (1.0 + np.exp(-margin))))
    return {"source": source, "seed": seed, "scored": scored,
            "tests": pd.concat(tests, ignore_index=True) if tests else None}


def _top(scores: pd.Series, share=DECLINE_SHARE) -> set:
    k = max(1, int(round(share * len(scores))))
    return set(scores.sort_values(ascending=False).index[:k])


def _reasons(scored: pd.DataFrame, plot) -> list:
    return [scored.at[plot, f"driver_{i}_feature"] for i in range(1, N_TOP_DRIVERS + 1)
            if isinstance(scored.at[plot, f"driver_{i}_feature"], str)]


def summarise_today(base: dict, runs: list) -> tuple:
    """Returns (summary dict, per-field table)."""
    b = base["scored"]
    base_top = _top(b["p_distress"])
    k = len(base_top)
    S = pd.DataFrame({r["seed"]: r["scored"]["p_distress"] for r in runs})
    tops = {s: _top(S[s]) for s in S.columns}
    pair_overlap = [len(tops[a] & tops[c]) / k for a, c in combinations(S.columns, 2)]
    base_overlap = [len(tops[s] & base_top) / k for s in S.columns]
    rho = [spearmanr(S[a], S[c]).statistic for a, c in combinations(S.columns, 2)]
    ranks = S.rank(ascending=False)
    in_top = pd.Series({p: np.mean([p in tops[s] for s in S.columns]) for p in S.index})

    first_match, top3_jacc = [], []
    for r in runs:
        sc = r["scored"]
        first_match.append(np.mean([sc.at[p, "driver_1_feature"] == b.at[p, "driver_1_feature"] for p in b.index]))
        top3_jacc.append(np.mean([len(set(_reasons(sc, p)) & set(_reasons(b, p))) /
                                  max(1, len(set(_reasons(sc, p)) | set(_reasons(b, p)))) for p in b.index]))
    # reasons for the fields a lender would actually decline
    first_match_declined = [np.mean([r["scored"].at[p, "driver_1_feature"] == b.at[p, "driver_1_feature"]
                                     for p in base_top]) for r in runs]

    per_field = pd.DataFrame({
        "base_score": b["p_distress"], "base_rank": b["p_distress"].rank(ascending=False),
        "in_base_top": [p in base_top for p in b.index], "share_runs_in_top": in_top,
        "rank_p05": ranks.quantile(0.05, axis=1), "rank_median": ranks.median(axis=1),
        "rank_p95": ranks.quantile(0.95, axis=1), "base_reason_1": b["driver_1_feature"],
    }).sort_values("base_rank")
    summary = {
        "fields_scored": len(b), "decline_list_size": k, "runs": len(runs),
        "overlap_between_runs_mean": float(np.mean(pair_overlap)),
        "overlap_between_runs_lo": float(np.quantile(pair_overlap, 0.025)),
        "overlap_between_runs_hi": float(np.quantile(pair_overlap, 0.975)),
        "overlap_with_base_mean": float(np.mean(base_overlap)),
        "random_list_overlap": k / len(b),
        "core_fields": int((in_top >= CORE_SHARE).sum()),
        "base_list_core": int(sum(in_top[p] >= CORE_SHARE for p in base_top)),
        "fields_ever_in_top": int((in_top > 0).sum()),
        "spearman_mean": float(np.mean(rho)), "spearman_min": float(np.min(rho)),
        "rank_spread_median_all": float((per_field.rank_p95 - per_field.rank_p05).median()),
        "rank_spread_median_base_top": float((per_field.rank_p95 - per_field.rank_p05)[per_field.in_base_top].median()),
        "reason1_match_mean": float(np.mean(first_match)),
        "reason1_match_declined_mean": float(np.mean(first_match_declined)),
        "reason_top3_jaccard_mean": float(np.mean(top3_jacc)),
    }
    return summary, per_field


def summarise_tests(base: dict, runs: list) -> pd.DataFrame:
    """Within-season top-5% overlap on past test seasons, on the (field,
    season) rows present in both runs being compared."""
    rows = []
    allr = [base] + runs
    for fold in [f.name for f in FOLDS]:
        bt = base["tests"]
        for w in bt.loc[bt["fold"] == fold, "window_id"].unique():
            series = {r["seed"]: r["tests"][(r["tests"]["fold"] == fold) & (r["tests"]["window_id"] == w)].set_index("plot")
                      for r in allr}
            b = series[base["seed"]]
            ov_base, ov_pair, caught_kept = [], [], []
            base_top = _top(b["prob"])
            base_caught = {p for p in base_top if b.at[p, "label"] == 1}
            tops = {}
            for r in runs:
                s = series[r["seed"]]
                common = b.index.intersection(s.index)
                if len(common) == 0:   # season missing from this run's table: nothing to compare
                    continue
                tops[r["seed"]] = (_top(s["prob"]), s)
                ov_base.append(len(_top(s.loc[common, "prob"]) & _top(b.loc[common, "prob"])) / len(_top(b.loc[common, "prob"])))
                if base_caught:
                    caught_kept.append(len(base_caught & tops[r["seed"]][0]) / len(base_caught))
            for a, c in combinations(tops, 2):
                sa, sc = tops[a][1], tops[c][1]
                common = sa.index.intersection(sc.index)
                if len(common) == 0:
                    continue
                ta, tc = _top(sa.loc[common, "prob"]), _top(sc.loc[common, "prob"])
                ov_pair.append(len(ta & tc) / len(ta))
            rows.append({"fold": fold, "window_id": w, "fields": len(b), "bad": int(b["label"].sum()),
                         "decline_list_size": len(base_top), "random_list_overlap": len(base_top) / len(b),
                         "runs_compared": len(tops), "overlap_between_runs_mean": np.mean(ov_pair), "overlap_with_base_mean": np.mean(ov_base),
                         "base_caught": len(base_caught),
                         "base_caught_still_declined_mean": np.mean(caught_kept) if caught_kept else np.nan})
    return pd.DataFrame(rows)
