"""Weekly refresh of the served scores (2026-11-06). Scheduled for Sundays at 03:00 Malaysia time by
scripts/install_schedule.sh; see canopy.data.refresh for the rules.

One run:
  1. E4 hold. Until E4 settles (7 Dec 2026 at the latest), only checks that Earth Engine answers and records "on hold".
  2. Builds data/live/snapshots/<date>/: code linked, serving folders copied, other data linked (data/e4 never).
  3. Adds the new Sentinel-1 readings for the 584 served blocks (same box and averaging as the archive; existing
     readings are never changed).
  4. Runs the usual pipeline inside the snapshot: seasons and measurements (run_layer5), season labels (run_layer6),
     scores, routing, written reports and the faithfulness test (run_layer9), the dip rule's files (run_dip_serving's
     serving step, with its saved scale), and the this-season score (run_monitoring).
  5. Checks the result (all blocks scored, radar not older than before, nothing outside the snapshot changed), then
     points data/live/current at it, restarts the dashboard if it runs under launchd, and rebuilds data/site.

Monitoring (2026-11-06, canopy.evaluation.stability): each run compares today's measurements, radar level and scores
with a frozen baseline (PSI), saves today's scores, and back-tests any season whose outcomes have come in against the
scores that were live at its decision date. An input that has shifted, or a failed back-test, raises an alarm with
the pre-set response: send declines to a person until the model is retrained.

Not refreshed: the plot layer (plot outlines' own radar, step 7 of a case file, keeps its date), the models (no
retraining; a notice is written when a new season becomes labelable), the phone applicants and every evaluation file.

Run:  PYTHONPATH=src ~/.venvs/canopy/bin/python notebooks/refresh.py              the scheduled run
                                                         notebooks/refresh.py --dry-run    the whole pipeline on the
                                                           radar already held, compared with today's files; nothing goes live
                                                         notebooks/refresh.py --check-fetch  re-fetch readings already
                                                           held for a few blocks and compare (reads no newer date)
                                                         notebooks/refresh.py --rebuild-only   re-run the pipeline
                                                           on the radar already held and go live (no fetch; allowed on hold)
                                                         notebooks/refresh.py --baseline   freeze the monitoring
                                                           baseline, save today's scores, back-test the held-out seasons
                                                         notebooks/refresh.py --e4-settled "share passed on 24 Nov"
                                                         notebooks/refresh.py --status
"""

import argparse
import json
import os
import subprocess
import sys
import time
from datetime import date, datetime, timedelta
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
os.chdir(REPO)
sys.path.insert(0, str(REPO / "src"))

import pandas as pd

from canopy.data import refresh as RF
from canopy.evaluation import stability as ST

DASHBOARD_AGENT = "com.projectcanopy.dashboard"
PIPELINE = [
    ["notebooks/run_layer5.py"],
    ["notebooks/run_layer6.py"],
    ["notebooks/run_layer9.py"],
    ["-c", "import sys, json; sys.path[:0] = ['src', 'notebooks']; import run_dip_serving as D; "
           "m = json.load(open('data/models/dip_served.meta.json'))['logistic']; D.serving(m['intercept'], m['slope'])"],
    ["notebooks/run_monitoring.py"],
]


class Log:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path, self.f = path, open(path, "a")

    def __call__(self, *msg):
        line = f"[{datetime.now():%Y-%m-%d %H:%M:%S}] " + " ".join(str(m) for m in msg)
        print(line, flush=True)
        self.f.write(line + "\n"); self.f.flush()


def notify(title: str, text: str):
    """A macOS notification; harmless where there is none."""
    try:
        subprocess.run(["osascript", "-e", f'display notification {json.dumps(text)} with title {json.dumps(title)}'],
                       timeout=10, capture_output=True)
    except Exception:
        pass


def ee_ping(log) -> bool:
    try:
        import ee
        from canopy.data import sentinel1 as s1
        s1.init()
        ee.Number(1).getInfo()
        return True
    except Exception as e:
        log("Earth Engine did not answer:", repr(e)[:300])
        return False


def served_radar_to() -> str:
    cur = REPO / RF.LIVE / "current" / "data" / "timeseries"
    return RF.radar_to(cur if cur.exists() else REPO / "data" / "timeseries")


def fetch_tails(plots: pd.DataFrame, start: str, end: str, out_dir: Path, log):
    """Sentinel-1 readings for plots between start and end, with bulk_extraction's box and averaging."""
    import ee
    from canopy.data import bulk_extraction as BE, sentinel1 as s1
    reduce_batch = BE._reduce_batch

    def retry(*a, **k):
        for attempt in range(10):
            try:
                return reduce_batch(*a, **k)
            except ee.EEException as e:
                if ("concurrent" not in str(e) and "429" not in str(e)) or attempt == 9:
                    raise
                time.sleep(15 * (attempt + 1))

    BE._reduce_batch = retry
    try:
        s1.init()
        BE.extract_plots_bulk(plots, start, end, out_dir=out_dir, log=log)
    finally:
        BE._reduce_batch = reduce_batch


def extend_radar(snap: Path, log) -> dict:
    from canopy.data.plots import load_mada_candidates
    plots = load_mada_candidates()
    ts_dir, tails = snap / "data" / "timeseries", snap / "refresh_tails"
    old = {n: pd.read_parquet(ts_dir / f"{n}.parquet") for n in plots["name"]}
    start = (max(d["date"].max() for d in old.values()) - pd.Timedelta(days=RF.TAIL_DAYS)).strftime("%Y-%m-%d")
    end = (date.today() + timedelta(days=1)).isoformat()
    log(f"fetching Sentinel-1 {start} .. {end} for {len(plots)} blocks")
    fetch_tails(plots[["name", "lat", "lon"]], start, end, tails, log)
    added = {}
    for n, d in old.items():
        merged, k = RF.merge_tail(d, pd.read_parquet(tails / f"{n}.parquet"))
        if k:
            merged.to_parquet(ts_dir / f"{n}.parquet", index=False)
        added[n] = k
    a = pd.Series(added)
    log(f"readings added: {int(a.sum())} over {int((a > 0).sum())} blocks (median {a.median():.0f}, max {a.max()})")
    return {"readings_added": int(a.sum()), "blocks_with_new": int((a > 0).sum())}


def run_pipeline(snap: Path, log, live: bool = True):
    env = {**os.environ, "PYTHONPATH": "src"}
    for step in PIPELINE:
        log("running", step[0] if step[0] != "-c" else "dip rule serving step")
        with open(log.path, "a") as out:
            r = subprocess.run([sys.executable, *step], cwd=snap, env=env, stdout=out, stderr=subprocess.STDOUT)
        if r.returncode != 0:
            raise RuntimeError(f"{step[0]} failed (exit {r.returncode}); see {log.path}")
    meta = snap / "data" / "scores" / "monitoring_meta.json"
    m = json.loads(meta.read_text())
    # live only when new radar came in (pre-UAT 2026-11-25: a rebuild on the radar already held marked the archived
    # day-100 season live, so the pages dropped "archived example")
    meta.write_text(json.dumps({**m, "live": bool(live), "refreshed": date.today().isoformat()}, indent=2))


def verify(snap: Path, log, dry: bool) -> dict:
    new = pd.read_csv(snap / "data" / "scores" / "scores.csv")
    old = pd.read_csv(REPO / "data" / "scores" / "scores.csv")
    auto = new["route"] == "auto"
    assert len(new) == len(old), f"{len(new)} blocks scored, expected {len(old)}"
    assert new.loc[auto, "p_distress"].notna().all(), "a scored block has no score"
    assert auto.sum() >= 0.8 * (old["route"] == "auto").sum(), f"only {auto.sum()} blocks scored"
    was, now = served_radar_to(), RF.radar_to(snap / "data" / "timeseries")
    assert now >= was, f"radar now ends {now}, before the served {was}"
    out = {"radar_to": now, "scored": int(auto.sum()), "held_back": int((~auto).sum())}
    old_w = set(pd.read_csv(REPO / "data" / "labels" / "season_labels.csv")["window_id"])
    new_w = set(pd.read_csv(snap / "data" / "labels" / "season_labels.csv")["window_id"])
    if new_w - old_w:
        out["notice"] = (f"New season window(s) can be labelled: {sorted(new_w - old_w)}. The model was not retrained; "
                         "consider extending the training pool and running run_layer9.py --refit.")
    if dry:
        m = new.merge(old, on="plot", suffixes=("", "_old"))
        out["same_routes"] = bool((m["route"] == m["route_old"]).all())
        out["max_score_change"] = float((m["p_distress"] - m["p_distress_old"]).abs().max())
        for rel in ("labels/season_labels.csv", "features/agricultural_features_mada.csv"):
            a, b = pd.read_csv(snap / "data" / rel), pd.read_csv(REPO / "data" / rel)
            out[f"same_{rel.split('/')[0]}"] = bool(a.shape == b.shape and a.equals(b))
    log("checks:", json.dumps(out))
    return out


def served_files():
    """(feature columns, scores file, hold-out suffix, variant) of the served model."""
    from canopy.reports.served import HOLDOUT_SUFFIX, SERVED_META_FILE, SERVED_SCORES_DIR, SERVED_VARIANT
    cols = json.loads((REPO / "data/models/cnn_served.meta.json").read_text())["feature_columns"]
    return cols, SERVED_SCORES_DIR / "scores.csv", HOLDOUT_SUFFIX, SERVED_VARIANT


def expected_rates():
    _, _, sfx, _ = served_files()
    return ST.expected_band_rates(REPO / f"data/evaluation/b2_calibration{sfx}.csv")


def baseline(log, force: bool = False) -> dict:
    """The frozen monitoring baseline; built from the repository's research files the first time."""
    from canopy.models.dataset import EXCLUDED_WINDOW
    path = REPO / ST.BASELINE
    if path.exists() and not force:
        return json.loads(path.read_text())
    cols, scores, _, _ = served_files()
    b = ST.build_baseline(REPO, cols, scores, EXCLUDED_WINDOW)
    ST.save_json(path, b)
    log("monitoring baseline written:", b["note"])
    return b


def save_scores(root: Path, radar_to: str, log):
    _, scores, _, _ = served_files()
    out = REPO / ST.SCORE_HISTORY / f"{radar_to}.csv"
    if not out.exists():
        out.parent.mkdir(parents=True, exist_ok=True)
        pd.read_csv(root / scores)[["plot", "route", "p_distress"]].to_csv(out, index=False)
        log("scores saved for later back-tests:", out.name)


def holdout_backtests(log):
    """The held-out seasons of 2024 and 2025, back-tested with the served model's fold scores at each decision date.
    No expected rates: they come from these same seasons."""
    _, _, sfx, variant = served_files()
    p = pd.read_csv(REPO / f"data/evaluation/deep_holdout_predictions{sfx}.csv", dtype={"fold": str})
    p = p[(p["variant"] == variant) & (p["sigma_db"] == 0) & (p["seed"] == 0) & p["served"]]
    for w, g in p.groupby("window_id"):
        bt = ST.backtest(g["prob"], g["y"], flags=g["flag"])
        ST.save_json(REPO / ST.BACKTESTS / f"holdout_{w}.json",
                     {"window": w, "source": f"held-out test, {variant}{sfx}", **bt})
        k = bt["kinds"]
        log(f"back-test {w}: AUC {bt['auc']:.3f} (missed {k['auc_missed']:.3f}, weak {k['auc_weak']:.3f}; "
            f"{k['missed']} missed, {k['weak']} weak), {bt['verdict']}: {bt['reading']}")


def monitor(root: Path, log) -> dict:
    """Stability against the baseline, and back-tests now due. Returns status fields."""
    cols, scores, _, _ = served_files()
    st = ST.check(root, cols, scores, baseline(log))
    log(f"stability: {st['verdict']} (largest PSI {st['worst_psi']:.3f}, {st['worst']})")
    out = {"stability": {k: st[k] for k in ("verdict", "worst", "worst_psi", "n_watch", "n_shifted")}}
    labels = pd.read_csv(root / "data/labels/season_labels.csv")
    sc = pd.read_csv(root / scores)
    done = []
    for w, f in ST.due_backtests(labels, REPO / ST.SCORE_HISTORY, REPO / ST.BACKTESTS,
                                 set(sc.loc[sc["route"] == "auto", "plot"]), RF.radar_to(root / "data/timeseries")):
        bt = ST.run_backtest(w, labels, f, expected_rates())
        ST.save_json(REPO / ST.BACKTESTS / f"live_{w}.json", bt)
        log(f"back-test {w} on {f.stem}: {bt['verdict']}")
        done.append((w, bt["verdict"]))
    alarms = []
    if st["verdict"] == "shifted":
        alarms.append(f"{st['n_shifted']} input(s) have shifted from training (largest PSI {st['worst_psi']:.2f}, {st['worst']})")
    alarms += [f"the back-test of season {w} failed" for w, v in done if v == "failed"]
    out["alarm"] = ("; ".join(alarms) + ". Pre-set response: send declines to a person until the model is retrained.") if alarms else None
    if done:
        out["backtested"] = [w for w, _ in done]
    return out


def restart_dashboard(log) -> bool:
    target = f"gui/{os.getuid()}/{DASHBOARD_AGENT}"
    if subprocess.run(["launchctl", "print", target], capture_output=True).returncode != 0:
        log("dashboard is not running under launchd; restart it by hand to see the new scores")
        return False
    subprocess.run(["launchctl", "kickstart", "-k", target], check=True)
    log("dashboard restarted")
    return True


def export_site(snap: Path, log):
    with open(log.path, "a") as out:
        r = subprocess.run([sys.executable, "-m", "canopy.reports.export_site"], cwd=snap,
                           env={**os.environ, "PYTHONPATH": "src"}, stdout=out, stderr=subprocess.STDOUT)
    log("static site rebuilt (data/site), not deployed" if r.returncode == 0 else f"static site failed (exit {r.returncode})")


def run(dry: bool = False, rebuild_only: bool = False) -> int:
    stamp = datetime.now()
    log = Log(REPO / RF.REFRESH / "logs" / f"{stamp:%Y-%m-%d_%H%M}{'_dry' if dry else ''}.log")
    allowed, why = RF.new_radar_allowed()
    log(f"refresh {'(dry run) ' if dry else '(rebuild only) ' if rebuild_only else ''}started; "
        f"new radar {'allowed: ' if allowed else ''}{why}")
    if not allowed and not dry and not rebuild_only:
        ok = ee_ping(log)
        RF.write_status(REPO, state="held", ran_at=stamp.isoformat(timespec="minutes"), message=why,
                        radar_to=served_radar_to(), ee_ok=ok)
        log("on hold; nothing fetched" + ("" if ok else ", and Earth Engine did not answer"))
        if not ok:
            notify("Canopy refresh", "On hold for E4, and Earth Engine did not answer. Run earthengine authenticate.")
        return 0

    if not dry:
        RF.write_status(REPO, state="running", ran_at=stamp.isoformat(timespec="minutes"), message="running")
    before = RF.tree_state(REPO)
    try:
        snap = RF.build_snapshot(REPO, f"{stamp:%Y-%m-%d_%H%M}{'_dry' if dry else ''}")
        log("snapshot", snap)
        fetched = {"readings_added": 0} if dry or rebuild_only else extend_radar(snap, log)
        run_pipeline(snap, log, live=fetched["readings_added"] > 0)
        checks = verify(snap, log, dry)
        checks.update(monitor(snap, log))
        changed = sorted(k for k, v in RF.tree_state(REPO).items() if before.get(k) != v)
        changed += sorted(k for k in before if not (REPO / k).exists())
        if changed:
            raise RuntimeError(f"files outside the snapshot changed: {changed[:10]}")
    except Exception as e:
        log("FAILED:", repr(e)[:500])
        if not dry:
            RF.write_status(REPO, state="failed", message=str(e)[:300], radar_to=served_radar_to())
            notify("Canopy refresh failed", str(e)[:150])
        return 1

    if dry:
        log("dry run finished; nothing went live")
        return 0
    save_scores(snap, checks["radar_to"], log)
    RF.point_current(REPO, snap)
    restart_dashboard(log)
    export_site(snap, log)
    RF.prune(REPO)
    RF.write_status(REPO, state="ok", message="rebuilt on the radar already held" if rebuild_only else "refreshed",
                    snapshot=snap.name, ran_at=stamp.isoformat(timespec="minutes"), notice=checks.pop("notice", None),
                    **checks, **fetched)
    notify("Canopy refreshed", f"Radar to {checks['radar_to']}; {fetched['readings_added']} new readings."
           + (f" ALARM: {checks['alarm']}" if checks.get("alarm") else ""))
    log("done")
    return 0


def check_fetch(n: int = 5, days: int = 60) -> int:
    """Re-fetches the last `days` of readings already held for n blocks and compares them. Reads no newer date."""
    import tempfile
    from canopy.data.plots import load_mada_candidates
    log = Log(REPO / RF.REFRESH / "logs" / f"{datetime.now():%Y-%m-%d_%H%M}_check_fetch.log")
    plots = load_mada_candidates().sample(n, random_state=7)[["name", "lat", "lon"]].reset_index(drop=True)
    held = {p: pd.read_parquet(REPO / "data" / "timeseries" / f"{p}.parquet") for p in plots["name"]}
    last = min(d["date"].max() for d in held.values())
    start, end = (last - pd.Timedelta(days=days)).strftime("%Y-%m-%d"), last.strftime("%Y-%m-%d")
    with tempfile.TemporaryDirectory() as tmp:
        fetch_tails(plots, start, end, Path(tmp), log)
        worst, n_cmp, missing, extra, rebuilt_ok = 0.0, 0, 0, 0, True
        for p, d in held.items():
            t = pd.read_parquet(Path(tmp) / f"{p}.parquet")
            window = d[(d["date"] >= start) & (d["date"] < end)]
            m = window.merge(t, on=RF.KEY, how="outer", suffixes=("", "_new"), indicator=True)
            missing += int((m["_merge"] == "left_only").sum()); extra += int((m["_merge"] == "right_only").sum())
            both = m[m["_merge"] == "both"]
            n_cmp += len(both)
            if len(both):
                worst = max(worst, float((both[["VV", "VH"]].to_numpy() - both[["VV_new", "VH_new"]].to_numpy()).__abs__().max()))
            # The merge used by the weekly run: cut the last 30 days, merge the re-fetched tail back, get the series back.
            upto = d[d["date"] < end].reset_index(drop=True)
            cut = upto[upto["date"] < upto["date"].max() - pd.Timedelta(days=30)].reset_index(drop=True)
            merged, _ = RF.merge_tail(cut, t[t["date"] < end])
            merged, upto = (x.sort_values(RF.KEY).reset_index(drop=True) for x in (merged, upto))
            rebuilt_ok &= len(merged) == len(upto) and bool((merged[RF.KEY].astype(str).to_numpy() == upto[RF.KEY].astype(str).to_numpy()).all()) \
                and float(abs(merged[["VV", "VH"]].to_numpy() - upto[["VV", "VH"]].to_numpy()).max()) < 1e-6
    log(f"check-fetch {start}..{end}, {n} blocks: {n_cmp} readings compared, largest difference {worst:.2e} dB, "
        f"{missing} held but not re-fetched, {extra} re-fetched but not held; "
        f"cut-and-merge {'rebuilt every series exactly' if rebuilt_ok else 'DID NOT rebuild the series'}")
    return 0 if n_cmp and worst < 1e-6 and rebuilt_ok else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--check-fetch", action="store_true")
    ap.add_argument("--rebuild-only", action="store_true")
    ap.add_argument("--baseline", action="store_true")
    ap.add_argument("--force", action="store_true", help="with --baseline: rebuild it")
    ap.add_argument("--e4-settled", metavar="NOTE")
    ap.add_argument("--status", action="store_true")
    a = ap.parse_args()
    if a.e4_settled:
        RF.E4_SETTLED.parent.mkdir(parents=True, exist_ok=True)
        RF.E4_SETTLED.write_text(json.dumps({"date": date.today().isoformat(), "note": a.e4_settled}, indent=2))
        print(f"wrote {RF.E4_SETTLED}; the next scheduled run fetches new radar")
        return 0
    if a.status:
        print((REPO / RF.STATUS).read_text() if (REPO / RF.STATUS).exists() else "no refresh has run yet")
        return 0
    if a.baseline:
        log = Log(REPO / RF.REFRESH / "logs" / f"{datetime.now():%Y-%m-%d_%H%M}_baseline.log")
        baseline(log, force=a.force)
        save_scores(REPO, served_radar_to(), log)
        holdout_backtests(log)
        RF.write_status(REPO, **monitor(REPO, log))
        return 0
    if a.check_fetch:
        return check_fetch()
    return run(dry=a.dry_run, rebuild_only=a.rebuild_only)


if __name__ == "__main__":
    sys.exit(main())
