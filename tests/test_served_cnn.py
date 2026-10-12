"""The served CNN's plumbing (2026-10-11): persistence, the serving inputs and
the occlusion explanation. Uses a tiny untrained ensemble -- what is tested
is the wiring, not the model's accuracy (that is notebooks/deep_holdout.py)."""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from canopy.models import sequence as S
from canopy.reports.narrative import driver_phrase


def _tiny_ensemble(n_scalars=3, seed=0):
    import torch
    torch.manual_seed(seed)
    nets = [S._Net(n_scalars).net.eval() for _ in range(2)]
    return S.SequenceEnsemble(nets, {}, np.arange(n_scalars, dtype=float), np.ones(n_scalars))


def _seqs(n=6, seed=1):
    rng = np.random.default_rng(seed)
    x = np.zeros((n, S.CHANNELS, S.N_STEPS), dtype=np.float32)
    x[:, 0] = rng.normal(0, 1, (n, S.N_STEPS)); x[:, 1] = 1
    x[:, 2] = rng.normal(0, 1, (n, S.N_STEPS)); x[:, 3] = 1
    return x


def test_save_load_round_trip(tmp_path):
    ens = _tiny_ensemble()
    seqs, sc = _seqs(), np.random.default_rng(2).normal(size=(6, 3))
    S.save_ensemble(ens, tmp_path / "m.pt")
    back = S.load_ensemble(tmp_path / "m.pt")
    assert np.allclose(ens.margin(seqs, sc), back.margin(seqs, sc), atol=1e-6)


def test_margin_matches_predict_proba():
    ens = _tiny_ensemble()
    seqs, sc = _seqs(), np.random.default_rng(2).normal(size=(6, 3))
    ens.cache = {i: seqs[i] for i in range(6)}
    p = ens.predict_proba(np.column_stack([np.arange(6), sc]))[:, 1]
    assert np.allclose(p, 1 / (1 + np.exp(-ens.margin(seqs, sc))), atol=1e-6)


def test_explanation_columns_and_signs():
    ens = _tiny_ensemble()
    seqs, sc = _seqs(), np.random.default_rng(2).normal(size=(6, 3))
    out = S.explain(ens, seqs, sc, ["a", "b", "c"], "2026-06-29", n_stretches=8)
    radar = [c for c in out.columns if c.startswith("radar_")]
    assert len(radar) == 8 and list(out.columns[-3:]) == ["a", "b", "c"]
    # each contribution = score now - score with that part made typical
    x = sc.copy(); x[:, 1] = ens.mean[1]
    assert np.allclose(out["b"], ens.margin(seqs, sc) - ens.margin(seqs, x), atol=1e-6)
    # stretches cover the two years before the cutoff, in order, none after it
    days = [pd.Timestamp(c.split("_")[2]) for c in radar]
    assert days == sorted(days) and days[-1] < pd.Timestamp("2026-06-29")
    assert pd.Timestamp(radar[0].split("_")[1]) == pd.Timestamp("2026-06-29") - pd.Timedelta(days=S.SEQ_DAYS)


def test_a_field_identical_to_typical_has_no_curve_contribution():
    ens = _tiny_ensemble()
    seqs = np.repeat(_seqs(1), 5, axis=0)            # every field the same -> it IS the typical curve
    out = S.explain(ens, seqs, np.zeros((5, 3)), ["a", "b", "c"], "2026-06-29")
    assert np.allclose(out[[c for c in out.columns if c.startswith("radar_")]], 0, atol=1e-6)


def test_serving_prior_missed_counts_only_finished_windows():
    from canopy.reports.scoring import serving_inputs
    feats = pd.DataFrame({"plot": ["p1"], **{f: [1.0] for f in __import__("canopy.models.dataset", fromlist=["x"]).AGRONOMIC_FEATURES}})
    labels = pd.DataFrame({"plot": ["p1"] * 3, "window_end": ["2025-01-01", "2025-08-01", "2026-09-01"],
                           "criteria_flags": ["missed_season", "missed_season", "missed_season"]})
    ts = pd.DataFrame({"date": pd.date_range("2024-01-01", "2026-06-28", freq="12D"), "VH": -18.0,
                       "orbit_pass": "ASCENDING", "relative_orbit": 70})
    seqs, sc = serving_inputs(feats, {"p1": ts}, labels, pd.Timestamp("2026-06-29"))
    assert sc[0, 0] == 2                                  # the window ending after the cutoff is not counted
    assert seqs.shape == (1, S.CHANNELS, S.N_STEPS)


def test_radar_driver_wording_follows_sign():
    assert "contributing risk factor" in driver_phrase("radar_2025-01-01_2025-03-31", 0.2)
    assert "lower risk" in driver_phrase("radar_2025-01-01_2025-03-31", -0.2)
