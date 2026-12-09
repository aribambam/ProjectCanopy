"""E4's rules in code (canopy.evaluation.e4_rules, notebooks/e4_final_test.py, notebooks/deep_holdout.py --fresh).

Synthetic tables only. Every test runs in a temporary folder, and an audit hook fails the test if any path under
data/e4 is opened or listed, so no 2026 label, flag, planting date, NDVI value or score can be read here.
"""

import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "notebooks"))

from canopy.evaluation import e4_rules as E4R  # noqa: E402

_E4_TOUCHED: list = []
_WATCH = {"on": False}


def _audit(event, args):
    if not _WATCH["on"] or event not in ("open", "os.listdir", "os.scandir", "os.stat", "glob.glob"):
        return
    path = args[0] if args else None
    if isinstance(path, (str, bytes, os.PathLike)):
        p = os.path.abspath(os.fsdecode(path)).replace("\\", "/") + "/"
        if "/data/e4/" in p:
            _E4_TOUCHED.append((event, p.rstrip("/")))


sys.addaudithook(_audit)


@pytest.fixture(autouse=True)
def sandbox(tmp_path, monkeypatch):
    """Run in an empty folder with data/e4 bait files present; fail if any of them is touched."""
    monkeypatch.chdir(tmp_path)
    (tmp_path / "data/evaluation").mkdir(parents=True)
    for sub in ("timeseries", "timeseries_dense", "tails"):
        (tmp_path / "data/e4" / sub).mkdir(parents=True)
        (tmp_path / "data/e4" / sub / "bait.parquet").write_text("bait")
    _E4_TOUCHED.clear()
    _WATCH["on"] = True
    yield tmp_path
    _WATCH["on"] = False
    assert not _E4_TOUCHED, f"a test touched data/e4: {_E4_TOUCHED}"


def _checks(share, window=E4R.TEST_WINDOW, extra=True):
    row = {"window": window, "share": share}
    if extra:
        row |= {"labelled": 999, "boxes": 1000}
    pd.DataFrame([row]).to_csv("data/evaluation/e4_checks.csv", index=False)


# ---------------------------------------------------------------- rule 3: the 30-row optical floor

def test_optical_floor_is_30_bad_rows():
    assert E4R.OPTICAL_FLOOR == 30
    assert not E4R.optical_counts(0)
    assert not E4R.optical_counts(29)
    assert E4R.optical_counts(30)
    assert E4R.optical_counts(31)


def test_reading_wording_is_the_preregistered_text():
    assert E4R.HOLDS_RADAR_ONLY == "holds on the radar label; no independent check on fresh data"
    assert E4R.NOT_HOLD == "does not hold on fresh data"
    assert E4R.TOO_FEW == "too few to test"
    assert E4R.RADAR_ONLY == "The served-model rule is unchanged and can then only be met on the radar label."
    # optical under its floor: radar alone, and never "holds up"
    assert E4R.reading(0.70, 0.55, None) == E4R.HOLDS_RADAR_ONLY
    assert E4R.reading(0.679, 0.55, None) == E4R.NOT_HOLD          # radar AUC under 0.68
    assert E4R.reading(0.75, 0.50, None) == E4R.NOT_HOLD           # interval not above 0.5
    assert E4R.reading(np.nan, np.nan, None) == E4R.NOT_HOLD
    # optical counts: both intervals above 0.5 and radar AUC >= 0.68
    assert E4R.reading(0.70, 0.55, 0.51) == E4R.HOLDS
    assert E4R.reading(0.70, 0.55, 0.49) == E4R.NOT_HOLD


def test_served_model_ignores_optical_interval_under_the_floor():
    lo = {"radar": -0.02, "optical": 0.05}
    assert E4R.served_model(lo, optical_ok=False) == (E4R.SERVE_DIP, [])
    assert E4R.served_model(lo, optical_ok=True) == (E4R.KEEP_CNN, ["optical"])
    assert E4R.served_model({"radar": 0.01}, optical_ok=False) == (E4R.KEEP_CNN, ["radar"])
    assert E4R.served_model({"radar": 0.0}, optical_ok=False) == (E4R.SERVE_DIP, [])   # "above 0", not at 0


# ---------------------------------------------------------------- rule 1: the 80% stop

def test_share_check_refuses_below_80_or_without_a_file():
    with pytest.raises(SystemExit, match="no labelled share on file"):
        E4R.require_share("compare")
    _checks(0.157)
    with pytest.raises(SystemExit, match=r"Refused: compare .* labelled share 0\.157, below 0\.80"):
        E4R.require_share("compare")
    _checks(0.7999)
    with pytest.raises(SystemExit):
        E4R.require_share("compare")
    _checks(0.95, window="2025-04-03")                 # a share for another window does not count
    with pytest.raises(SystemExit):
        E4R.require_share("compare")
    _checks(0.80)
    assert E4R.require_share("compare") == pytest.approx(0.80)


def test_share_check_reads_only_window_and_share(monkeypatch):
    calls = []
    real = pd.read_csv
    monkeypatch.setattr(pd, "read_csv", lambda p, *a, **k: calls.append((str(p), k.get("usecols"))) or real(p, *a, **k))
    _checks(0.5)
    with pytest.raises(SystemExit):
        E4R.require_share("compare")
    assert calls == [("data/evaluation/e4_checks.csv", ["window", "share"])]


def _record_reads(monkeypatch):
    calls = []
    for name in ("read_csv", "read_parquet"):
        real = getattr(pd, name)
        monkeypatch.setattr(pd, name, lambda p, *a, _r=real, **k: calls.append(str(p)) or _r(p, *a, **k))
    return calls


def test_compare_refuses_below_80_and_reads_nothing_beyond_the_share(monkeypatch):
    import e4_final_test as E4F
    pd.DataFrame({"bait": [1]}).to_csv("data/evaluation/deep_holdout_predictions_serving90_e4.csv", index=False)
    _checks(0.749)
    calls = _record_reads(monkeypatch)
    monkeypatch.setattr(E4F.H, "use_fresh_data", lambda: pytest.fail("fresh data switched on below 80%"))
    monkeypatch.setattr(sys, "argv", ["e4_final_test.py", "compare"])
    with pytest.raises(SystemExit, match="Refused: e4_final_test.py compare"):
        E4F.main()
    assert calls == ["data/evaluation/e4_checks.csv"]


def test_deep_holdout_fresh_refuses_below_80(monkeypatch):
    import deep_holdout as H
    _checks(0.30)
    calls = _record_reads(monkeypatch)
    monkeypatch.setattr(H, "tile_halves", lambda: pytest.fail("tile split read below 80%"))
    monkeypatch.setattr(H, "use_fresh_data", lambda: pytest.fail("fresh data switched on below 80%"))
    monkeypatch.setattr(sys, "argv", ["deep_holdout.py", "--serving", "--fresh", "--tag", "e4"])
    with pytest.raises(SystemExit, match=r"Refused: deep_holdout.py --fresh"):
        H.main()
    with pytest.raises(SystemExit, match=r"Refused: deep_holdout.py --fresh"):
        H.one_run(0.0, 0, serving=True, fresh=True)
    assert calls == ["data/evaluation/e4_checks.csv"] * 2


# ---------------------------------------------------------------- compare's reading on synthetic rows

def _rows(n_optical_bad: int, seed: int = 0) -> pd.DataFrame:
    """A made-up 2026 window: 16 tiles x 25 rows, about 12% radar-bad, F scores strongly related to y."""
    rng = np.random.default_rng(seed)
    n = 400
    y = (rng.random(n) < 0.12).astype(int)
    flag = np.where(y == 1, np.where(rng.random(n) < 0.5, "missed_season", "amplitude_shortfall"), "none")
    d = pd.DataFrame({"plot": [f"b{i}" for i in range(n)], "window_id": E4R.TEST_WINDOW, "y": y, "flag": flag,
                      "tile": [f"t{i % 16}" for i in range(n)], "fold": "2026"})
    for s in (0, 1, 2):
        d[f"cnn_{s}"] = y * 1.5 + rng.normal(0, 0.6, n)
        d[f"vv_{s}"] = y * 1.5 + rng.normal(0, 0.6, n)
    d["lr_hist_all"] = rng.random(n)
    d["dip_depth"] = rng.random(n)
    d["persistence"] = rng.integers(0, 2, n)
    d["anomaly"] = np.where(rng.random(n) < 0.6, rng.normal(0.0, 0.03, n), np.nan)
    has = np.flatnonzero(d["anomaly"].notna().to_numpy())
    bad = has[np.argsort(-d["cnn_0"].to_numpy()[has])][:n_optical_bad]    # optical-bad on the riskiest rows
    d.loc[bad, "anomaly"] = -0.3
    d["late_days"] = np.where(y == 1, np.nan, rng.integers(0, 120, n)).astype(float)
    return d


@pytest.fixture
def e4f(monkeypatch, sandbox):
    import e4_final_test as E4F
    monkeypatch.setattr(E4F, "BOOT", 60)
    monkeypatch.setattr(E4F, "OUT", sandbox / "data/evaluation")
    return E4F


def test_radar_only_branch_when_optical_misses_its_floor(e4f):
    d = _rows(n_optical_bad=18)
    out = e4f.evaluate(d, share=0.83, left_out=(150, 1000))
    assert "left out, unlabelled at the cut (the later planters): 150 of 1000 dense boxes" in out["lines"]
    assert not out["optical_ok"]
    opt = out["auc"][out["auc"]["label"] == "optical"]
    assert (opt["status"] == "too few to test").all() and opt["auc"].isna().all() and (opt["bad"] == 18).all()
    assert set(out["paired"]["label"]) == {"radar"}                    # no optical paired interval
    assert out["reading"] == "holds on the radar label; no independent check on fresh data"
    assert out["served"] == E4R.KEEP_CNN and out["won"] == ["radar"]
    text = "\n".join(out["lines"])
    assert "too few to test" in text and E4R.RADAR_ONLY in text and "(radar label alone)" in text
    assert "E4 reading: holds on the radar label; no independent check on fresh data" in text
    assert "holds up" not in text


def test_radar_only_branch_serves_dip_when_radar_interval_fails(e4f):
    d = _rows(n_optical_bad=10)
    for s in (0, 1, 2):
        d[f"cnn_{s}"] = d["dip_depth"] + np.random.default_rng(s).normal(0, 1e-3, len(d))   # F = the dip rule
    out = e4f.evaluate(d, share=0.9)
    assert not out["optical_ok"]
    assert out["reading"] == "does not hold on fresh data"
    assert out["served"] == E4R.SERVE_DIP and out["won"] == []


def test_both_labels_when_optical_clears_its_floor(e4f):
    out = e4f.evaluate(_rows(n_optical_bad=40), share=0.9)
    assert out["optical_ok"]
    assert set(out["paired"]["label"]) == {"radar", "optical"}
    assert (out["auc"]["status"] == "tested").all()
    assert out["reading"] == "holds up"
    assert E4R.RADAR_ONLY not in "\n".join(out["lines"])


def test_latest_quartile_and_secondary_reports_are_written(e4f, sandbox):
    d = _rows(n_optical_bad=18)
    out = e4f.evaluate(d, share=0.9)
    latest = E4R.latest_quartile(d["late_days"])
    nl = out["no_latest"]
    assert nl.loc[(nl["label"] == "radar_no_latest") & (nl["model"] == "F"), "rows"].item() == len(d) - latest.sum()
    assert (nl.loc[nl["label"] == "optical_no_latest", "status"] == "too few to test").all()
    assert set(out["secondary"]["model"]) == {"F", "dip_depth"}
    for c in ("auc_missed", "auc_weak", "caught_5", "false_decline_5", "base_bad_5", "breakeven_loss_share_5", "pr_auc"):
        assert out["secondary"][c].notna().all(), c
    for f in ("e4_auc", "e4_paired", "e4_seeds", "e4_auc_no_latest", "e4_secondary"):
        assert (sandbox / "data/evaluation" / f"{f}.csv").exists()
    assert E4R.PHONE_NOT_TESTED in out["lines"]


def test_latest_quartile_matches_stage_k():
    late = pd.Series([1, 2, 3, 4, 5, 6, 7, 8, np.nan])
    assert E4R.latest_quartile(late).tolist() == [False] * 6 + [True, True, False]
    assert not E4R.latest_quartile(pd.Series([np.nan, 3.0])).any()


def test_lender_figures():
    y = np.zeros(40, dtype=int)
    y[[0, 5, 9]] = 1
    prob = np.zeros(40)
    prob[[0, 1]] = [0.9, 0.8]            # 5% of 40 = 2 declined: one bad, one normal
    f = E4R.lender_figures(y, prob, np.array(["w"] * 40))
    assert f["caught"] == pytest.approx(1 / 3)
    assert f["false_decline"] == pytest.approx(0.5)
    assert f["base_bad"] == pytest.approx(3 / 40)
    assert f["breakeven_loss_share"] == pytest.approx(0.5 * 0.06 / 0.5)
    assert f["breakeven_loss_rm"] == pytest.approx(0.06 * 3000)


def test_the_data_e4_watch_itself_works(sandbox):
    """Control for the sandbox check: opening a bait file under data/e4 is seen (then forgiven, here only)."""
    open("data/e4/timeseries_dense/bait.parquet").close()
    pd.read_csv("data/evaluation/../e4/tails/bait.parquet", header=None)
    seen = [p for _, p in _E4_TOUCHED]
    _E4_TOUCHED.clear()
    assert any(p.endswith("data/e4/timeseries_dense/bait.parquet") for p in seen)
    assert len(seen) >= 2


# ---------------------------------------------------------------- 2 Nov rule 4: which held-back wave --fresh keeps (fix 8 Dec)
def _w(wid, start, end):
    from canopy.labels.windows import Window
    return Window(wid, pd.Timestamp(start), pd.Timestamp(end))


def test_fresh_keeps_the_held_back_2026_wave_while_it_is_the_latest():
    """1 Nov pull: the 2026 off-season is the held-back wave, so --fresh adds it back as the test window."""
    import deep_holdout as H
    resolved = [_w("2025-03-22", "2025-03-22", "2025-08-10"), _w("2025-10-03", "2025-10-03", "2026-01-28")]
    out = H.e4_windows(resolved, _w("2026-03-20", "2026-03-20", "2026-08-30"))
    assert [w.window_id for w in out] == ["2025-03-22", "2025-10-03", "2026-03-20"]


def test_fresh_drops_the_next_season_once_the_2026_wave_is_resolved():
    """7 Dec pull: the detector resolves 2026-03-20 itself and holds back the 2026-10-08 main season, which has no slot
    (it raised WindowAlignmentError before the fix). It is left out, as in every run without --fresh."""
    import deep_holdout as H
    from canopy.evaluation import robustness as R
    from canopy.labels.windows import reference_mapping
    resolved = [_w("2025-10-03", "2025-10-03", "2026-01-28"), _w("2026-03-20", "2026-03-20", "2026-08-30")]
    out = H.e4_windows(resolved, _w("2026-10-08", "2026-10-08", "2026-11-19"))
    assert [w.window_id for w in out] == ["2025-10-03", "2026-03-20"]
    mapping, _ = reference_mapping(out, reference=R.EXTENDED_REFERENCE_WINDOW_IDS + R.REFERENCE_WINDOW_IDS
                                   + [H.E4_TEST_WINDOW])
    assert mapping["2026-03-20"] == H.E4_TEST_WINDOW
    assert H.e4_windows(resolved, None) == resolved
