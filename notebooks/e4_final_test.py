"""E4 of docs/preregistration-2026-11-01.md (rules 5f7d2f1, frozen F 8b1971a): final test on untouched data.

Stages:
  windows   regional windows on the extended 584 pool: dates only, no label or score read.
  checks    labels on the extended series: how many earlier-window labels change, and
            the share of the test window's rows with a label.
  compare   F, the dip rule, persistence and lr_hist_all on the 2026 window, on the radar
            label and on optical-bad, plus the D1 (VV) retest. Needs the two runs:
              deep_holdout.py --serving --fresh --runs 0 --train-seeds 0 1 2 --variants cnn_seq_feat lr_hist_all --tag e4
              deep_holdout.py --serving --fresh --runs 0 --train-seeds 0 1 2 --variants cnn_seq_feat --extra vv --tag e4vv

Reading (fixed in the pre-registration):
  Holds up: F's 95% interval lies above 0.5 on both labels and its radar-label AUC is >= 0.68.
  Serve the CNN if E1's "adds to the rule" holds (it did not) or a paired 95% interval of
  (F - dip rule) lies above 0 in E4 on the radar label or on optical-bad. Otherwise serve the dip rule.

Enforced in code since 2026-11-20 (canopy.evaluation.e4_rules; code only, no rule change):
  compare refuses below the 80% labelled share and reads only the share before refusing (2 Nov rule 1);
  optical-bad counts only with >= 30 bad rows, else "too few to test" and the radar label decides alone
  (2 Nov rule 3); the latest planting quartile is removed beside the result (3 Nov); and the 19 Nov
  amendment's beside-reports (missed / weak split, lender figures at 5%, PR-AUC, phone not tested).

Run:  PYTHONPATH=src .venv/bin/python notebooks/e4_final_test.py windows|checks|compare
Out:  data/evaluation/e4_*.csv
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import deep_holdout as H
from canopy.evaluation import dense as DN
from canopy.evaluation import e4_rules as E4R
from canopy.evaluation import robustness as R
from canopy.features.seasons import detect_plot_seasons
from canopy.labels.proxy_labels import build_events_by_plot, build_season_labels, find_matched_event

OUT = Path("data/evaluation")
SEEDS = (0, 1, 2)
BOOT = 1000
Q = (0.025, 0.975)
LEAD = pd.Timedelta(days=90)
CUT = -0.15
GREEN_WEEKS = (16, 26)
MIN_LABELLED = E4R.MIN_LABELLED
HOLD_MIN_AUC = E4R.HOLD_MIN_AUC


def _seasons(plots, ts):
    cap = R.LabelRule().max_season_days
    return {n: detect_plot_seasons(ts[n], cap)[0] for n in plots["name"]}


def _labels(t, plots, ts, seasons=None):
    rule = R.LabelRule()
    seasons = seasons if seasons is not None else _seasons(plots, ts)
    return build_season_labels(plots, seasons, ts, t.windows, max_season_days=rule.max_season_days,
                               exclude_flooded_overlong=rule.exclude_flooded_overlong,
                               exclude_flooded_shortfall=rule.exclude_flooded_shortfall,
                               same_track_amplitude=rule.same_track_amplitude,
                               exclude_flooded_no_harvest=rule.exclude_flooded_no_harvest,
                               exclude_merged_season=rule.exclude_merged_season)


def windows():
    from canopy.features.canonical import cluster_canonical_events
    from canopy.features.credit_features import canonical_event_summary
    plots, ts = R.load_series(H.E4_TS)
    cap = R.LabelRule().max_season_days
    seasons = {n: detect_plot_seasons(ts[n], cap)[0] for n in plots["name"]}
    from canopy.labels.windows import detect_regional_windows
    pooled = [(n, canonical_event_summary(c)) for n in plots["name"]
              for c in cluster_canonical_events(seasons[n], tolerance_days=30)]
    w, _ = detect_regional_windows(pooled, pd.Timestamp(R.ARCHIVE_START))
    print(pd.DataFrame([(x.window_id, x.start.date(), x.end.date()) for x in w], columns=["id", "start", "end"]).to_string(index=False))
    print("latest reading", max(ts[n]["date"].max() for n in plots["name"]).date())


def checks():
    H.use_fresh_data()
    t = R.variant_tables(R.Variant("holdout", str(H.E4_TS)), 0.0, 0)
    plots, ts = DN.load_dense()
    lab = _labels(t, plots, ts).assign(pool="dense")
    lab["window_id"] = lab["window_id"].map(t.mapping)
    return lab, t


def main():
    {"windows": windows, "checks": run_checks, "compare": compare}[sys.argv[1]]()


def run_checks():
    lab, t = checks()
    plots, _ = DN.load_dense()
    print("detected windows (start, end, slot):", [(str(w.start.date()), str(w.end.date()), t.mapping[w.window_id]) for w in t.windows[-5:]])
    print("labelled rows per window, dense boxes (no flags read):")
    print((lab.groupby("window_id").size() / len(plots)).round(3).to_string())
    old = pd.read_csv(OUT / "e0_rows.csv", dtype={"fold": str})[["plot", "window_id", "y", "criteria_flags"]]
    m = old.merge(lab[["plot", "window_id", "label", "criteria_flags"]], on=["plot", "window_id"], how="left", suffixes=("", "_new"))
    m["changed"] = m["y"] != m["label"]
    print("earlier-window labels on hold-out rows that change on the longer series:")
    print(m.groupby("window_id")["changed"].agg(rows="size", changed="sum"))
    w = lab[lab["window_id"] == H.E4_TEST_WINDOW]
    share = len(w) / len(plots)
    assert H.E4_TEST_WINDOW == E4R.TEST_WINDOW
    print(f"test window {H.E4_TEST_WINDOW}: {len(w)} labelled rows of {len(plots)} dense boxes, share {share:.3f} "
          f"(needs >= {MIN_LABELLED}), flag counts withheld until compare")
    pd.DataFrame([{"window": H.E4_TEST_WINDOW, "labelled": len(w), "boxes": len(plots), "share": share}]).to_csv(OUT / "e4_checks.csv", index=False)
    m.groupby("window_id")["changed"].agg(rows="size", changed="sum").to_csv(OUT / "e4_label_changes.csv")


def optical(rows: pd.DataFrame, start: pd.Timestamp) -> pd.DataFrame:
    """Anomaly per test row: peak NDVI (>= 2 views) in the green period minus the median of the
    box's peaks in the earlier seasons of E0 (at least 2 with >= 2 views)."""
    import e0_label_oddities as E0
    daily = E0.box_ndvi_daily(rows)
    daily.to_parquet(OUT / "e4_box_ndvi_daily.parquet", index=False)
    a, b = GREEN_WEEKS
    x = daily[(daily["date"] >= start + pd.Timedelta(weeks=a)) & (daily["date"] < start + pd.Timedelta(weeks=b))]
    m = x.groupby("plot")["ndvi"].agg(peak_ndvi="max", peak_views="size")
    old = pd.read_csv(OUT / "e0_rows.csv", dtype={"fold": str})
    old = old[old["peak_views"] >= 2].groupby("plot")["peak_ndvi"].agg(ref="median", n_ref="size")
    r = rows.join(m, on="plot").join(old, on="plot")
    r["peak_views"] = r["peak_views"].fillna(0)
    r["anomaly"] = np.where((r["peak_views"] >= 2) & (r["n_ref"] >= 2), r["peak_ndvi"] - r["ref"], np.nan)
    return r


def auc(y, s, w):
    return R._within(R._window_aucs(y, s, w), weighted=True)


def boot(g: pd.DataFrame, y: np.ndarray, cols: dict):
    """cols: {name: [score arrays]}; a model's AUC is the mean over its arrays."""
    w, tiles = g["window_id"].to_numpy(), g["tile"].to_numpy()
    score = lambda idx: {m: float(np.nanmean([auc(y[idx], c[idx], w[idx]) for c in cs])) for m, cs in cols.items()}
    point = score(np.arange(len(g)))
    idx_by = {t: np.where(tiles == t)[0] for t in np.unique(tiles)}
    keys = list(idx_by)
    rng = np.random.default_rng(0)
    res = {m: [] for m in cols}
    for _ in range(BOOT):
        s = score(np.concatenate([idx_by[k] for k in rng.choice(keys, len(keys), replace=True)]))
        for m, v in s.items():
            res[m].append(v)
    return point, {m: np.asarray(v, dtype=float) for m, v in res.items()}


def compare():
    # 2026-11-02 amendment, rule 1: "No E4 model run and no E4 flag or NDVI value is read while the share is below
    # 80%." First line on purpose: nothing beyond the share is read before this passes.
    share = E4R.require_share("e4_final_test.py compare", OUT / "e4_checks.csv")
    import a2_baselines as A2
    keys = ["plot", "window_id"]
    p = pd.read_csv(OUT / "deep_holdout_predictions_serving90_e4.csv", dtype={"fold": str})
    p = p[(p["sigma_db"] == 0) & p["served"]]
    vv = pd.read_csv(OUT / "deep_holdout_predictions_serving90_e4vv.csv", dtype={"fold": str})
    vv = vv[(vv["sigma_db"] == 0) & vv["served"]]
    cnn = p[p["variant"] == "cnn_seq_feat"].pivot_table(index=keys, columns="train_seed", values="prob")
    cnn.columns = [f"cnn_{s}" for s in cnn.columns]
    vvw = vv.pivot_table(index=keys, columns="train_seed", values="prob")
    vvw.columns = [f"vv_{s}" for s in vvw.columns]
    lr = p[(p["variant"] == "lr_hist_all") & (p["train_seed"] == 0)].set_index(keys)["prob"].rename("lr_hist_all")
    meta = p[p["variant"] == "cnn_seq_feat"].drop_duplicates(keys).set_index(keys)[["y", "flag", "tile", "fold"]]
    d = meta.join(cnn).join(vvw).join(lr).reset_index()
    assert not d.drop(columns=["flag"]).isna().any().any(), "contenders were scored on different rows"

    H.use_fresh_data()
    t = R.variant_tables(R.Variant("holdout", str(H.E4_TS)), 0.0, 0)
    window = {t.mapping[w.window_id]: w for w in t.windows}[H.E4_TEST_WINDOW]
    start = window.start
    plots, ts = DN.load_dense()
    d["window_start"] = start
    d["dip_depth"] = [A2.dip_depth(ts[n], start - LEAD) for n in d["plot"]]
    d["dip_depth"] = d["dip_depth"].fillna(d["dip_depth"].median())
    seasons = _seasons(plots, ts)
    labels = _labels(t, plots, ts, seasons)
    hist = d[["plot", "window_start"]].copy()
    H._history_at(hist, labels, LEAD)
    d["persistence"] = hist["prior_missed"].to_numpy()
    # 2026-11-03 note: "Planting dates for 2026 are read only after E4's labelled share has passed its check" (above).
    # Radar-detected planting of a row = the transplant date of the season its label matched (proxy_labels
    # find_matched_event); missed seasons have none.
    events = build_events_by_plot(plots[plots["name"].isin(set(d["plot"]))], seasons)
    planted = {n: (find_matched_event(ev, window) or {}).get("transplant_date") for n, ev in events.items()}
    d["late_days"] = (pd.to_datetime(d["plot"].map(planted)) - start).dt.days

    d["p_start"] = start
    d = optical(d, start)
    d.to_csv(OUT / "e4_rows.csv", index=False)
    # 2026-11-02 amendment, limit: "Unlabelled rows at the cut are the later planters ... The count of rows left out
    # is reported." Counts from the checks file, read in full only now that the share has passed.
    c = pd.read_csv(OUT / "e4_checks.csv", dtype={"window": str})
    c = c[c["window"] == H.E4_TEST_WINDOW].iloc[-1]
    return evaluate(d, share, left_out=(int(c["boxes"] - c["labelled"]), int(c["boxes"])))


def _cols(g):
    return {"F": [g[f"cnn_{s}"].to_numpy() for s in SEEDS], "F_vv": [g[f"vv_{s}"].to_numpy() for s in SEEDS],
            **{m: [g[m].to_numpy(dtype=float)] for m in ("dip_depth", "persistence", "lr_hist_all")}}


def _auc_rows(sets: dict, optical_n: tuple | None, paired_pairs=(("F", "dip_depth"), ("F_vv", "F"))):
    """Bootstrap AUC rows (and paired rows) for each label set. optical_n = (name, bad, rows) of an optical set that missed
    its floor: it is written as "too few to test" with no AUC and no paired interval (2026-11-02 rule 3)."""
    aucs, paired = [], []
    for name, (g, y) in sets.items():
        point, sam = boot(g, y, _cols(g))
        for m, v in point.items():
            aucs.append({"label": name, "model": m, "auc": v, "lo": np.nanquantile(sam[m], Q[0]),
                         "hi": np.nanquantile(sam[m], Q[1]), "bad": int(y.sum()), "rows": len(g),
                         "tiles": g["tile"].nunique(), "status": "tested"})
        for a, b in paired_pairs:
            dd = sam[a] - sam[b]
            paired.append({"label": name, "a": a, "b": b, "diff": point[a] - point[b], "lo": np.nanquantile(dd, Q[0]),
                           "hi": np.nanquantile(dd, Q[1]), "share_above_0": float(np.nanmean(dd > 0))})
    if optical_n is not None:
        name, bad, rows = optical_n
        aucs += [{"label": name, "model": m, "auc": np.nan, "lo": np.nan, "hi": np.nan, "bad": bad, "rows": rows,
                  "tiles": np.nan, "status": E4R.TOO_FEW} for m in ("F", "F_vv", "dip_depth", "persistence", "lr_hist_all")]
    return aucs, paired


def evaluate(d: pd.DataFrame, share: float, left_out: tuple | None = None) -> dict:
    """Everything E4 reports, from the row table of compare (one row per served hold-out row: y, flag, tile,
    window_id, cnn_0..2, vv_0..2, lr_hist_all, dip_depth, persistence, anomaly, late_days). Called only by compare,
    after the share check; tests call it on synthetic tables."""
    has = d[d["anomaly"].notna()]
    y_opt = (has["anomaly"] <= CUT).astype(int).to_numpy()
    # 2026-11-02 rule 3: "with fewer than 30 optical-bad rows, the optical label is reported as 'too few to test'
    # and its paired interval is not used."
    optical_ok = E4R.optical_counts(y_opt.sum())
    sets = {"radar": (d, d["y"].to_numpy())}
    if optical_ok:
        sets["optical"] = (has, y_opt)
    aucs, paired = _auc_rows(sets, None if optical_ok else ("optical", int(y_opt.sum()), len(has)))

    # 2026-11-03 note: "the optical and radar AUCs with the latest quartile of radar-detected planting removed."
    # Reported beside, no rule. The optical floor applies to the reduced set too.
    latest = E4R.latest_quartile(d["late_days"])
    nl = d[~latest.to_numpy()]
    nl_has = nl[nl["anomaly"].notna()]
    y_nl = (nl_has["anomaly"] <= CUT).astype(int).to_numpy()
    nl_ok = optical_ok and E4R.optical_counts(y_nl.sum())
    late_sets = {"radar_no_latest": (nl, nl["y"].to_numpy()), **({"optical_no_latest": (nl_has, y_nl)} if nl_ok else {})}
    late_aucs, _ = _auc_rows(late_sets, None if nl_ok else ("optical_no_latest", int(y_nl.sum()), len(nl_has)), ())
    late_aucs = [{**r, "removed_rows": int(latest.sum())} for r in late_aucs]

    # 2026-11-19 amendment, "Reported beside the primary result (secondary, no rule)", items 1-3, radar label,
    # F (mean over trainings t = 0, 1, 2, as F's AUC) and the dip rule.
    y, w, fl = d["y"].to_numpy(), d["window_id"].to_numpy(), d["flag"].fillna("none").to_numpy()
    sec = []
    for m, cs in {k: v for k, v in _cols(d).items() if k in ("F", "dip_depth")}.items():
        per = [{"auc_missed": R._within(R._window_aucs(y, c, w, fl, "missed_season"), weighted=True),
                "auc_weak": R._within(R._window_aucs(y, c, w, fl, "amplitude_shortfall"), weighted=True),
                **{f"{k}_5": v for k, v in E4R.lender_figures(y, c, w).items()},
                "pr_auc": E4R.pr_auc(y, c, w)} for c in cs]
        sec.append({"model": m, **pd.DataFrame(per).mean().to_dict()})
    sec = pd.DataFrame(sec)

    seedrows = [{"label": n, "train_seed": s, "auc": auc(yy, g[f"cnn_{s}"].to_numpy(), g["window_id"].to_numpy())}
                for n, (g, yy) in sets.items() for s in SEEDS]
    A, P, S, L = pd.DataFrame(aucs), pd.DataFrame(paired), pd.DataFrame(seedrows), pd.DataFrame(late_aucs)
    A.to_csv(OUT / "e4_auc.csv", index=False)
    P.to_csv(OUT / "e4_paired.csv", index=False)
    S.to_csv(OUT / "e4_seeds.csv", index=False)
    L.to_csv(OUT / "e4_auc_no_latest.csv", index=False)
    sec.to_csv(OUT / "e4_secondary.csv", index=False)
    flags = d["flag"].fillna("none").value_counts().to_dict()
    both = int(((d["anomaly"] <= CUT) & (d["y"] == 1)).sum())

    f = A[(A["model"] == "F") & (A["status"] == "tested")].set_index("label")
    verdict = E4R.reading(f.at["radar", "auc"], f.at["radar", "lo"], f.at["optical", "lo"] if optical_ok else None)
    plo = P[(P["a"] == "F") & (P["b"] == "dip_depth")].set_index("label")["lo"].to_dict()
    served, won = E4R.served_model(plo, optical_ok)
    lines = [f"labelled share {share:.3f} (needs >= {MIN_LABELLED:.2f}): passed"]
    if left_out:
        lines += [f"left out, unlabelled at the cut (the later planters): {left_out[0]} of {left_out[1]} dense boxes"]
    if not optical_ok:
        lines += [f"optical-bad: {int(y_opt.sum())} rows, under the floor of {E4R.OPTICAL_FLOOR}: {E4R.TOO_FEW}; "
                  f"its paired interval is not used (2026-11-02 rule 3).", E4R.RADAR_ONLY]
    lines += [f"E4 primary question: {E4R.PRIMARY_QUESTION} "
              f"{'yes, on: ' + ', '.join(won) if won else 'no'}{' (radar label alone)' if not optical_ok else ''}",
              f"E4 reading: {verdict}",
              f"SERVED MODEL: {served} (F beats the rule on: {won or 'nothing'}; E1 did not)",
              f"Latest planting quartile removed ({int(latest.sum())} rows), reported beside, no rule: e4_auc_no_latest.csv",
              "Secondary, no verdicts (2026-11-19 amendment): e4_secondary.csv", E4R.PHONE_NOT_TESTED, E4R.ONE_TEST]
    with pd.option_context("display.width", 200, "display.float_format", "{:.3f}".format):
        print("flags", flags, "| optical-bad with a radar-bad label:", both)
        print(A.to_string(index=False))
        print(P.to_string(index=False))
        print(S.to_string(index=False))
        print(L.to_string(index=False))
        print(sec.to_string(index=False))
    print("\n" + "\n".join(lines))
    return {"auc": A, "paired": P, "seeds": S, "no_latest": L, "secondary": sec, "reading": verdict,
            "served": served, "won": won, "optical_ok": optical_ok, "lines": lines}


if __name__ == "__main__":
    main()
