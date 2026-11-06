"""Guards for model monitoring (canopy.evaluation.stability): PSI, its bins, the alarm set and the back-test."""

import numpy as np

from canopy.evaluation import stability as ST


def test_psi_is_zero_for_the_same_spread_and_grows_with_a_shift():
    rng = np.random.default_rng(0)
    base = rng.normal(0, 1, 5000)
    b = ST.make_baseline({"x": base}, "test")
    same = ST.compare(b, {"x": rng.normal(0, 1, 5000)}).iloc[0]
    moved = ST.compare(b, {"x": rng.normal(1, 1, 5000)}).iloc[0]
    assert same["psi"] < 0.02 and same["verdict"] == "stable"
    assert moved["psi"] > ST.PSI_SHIFT and moved["verdict"] == "shifted"


def test_bins_never_hold_less_than_five_percent_even_with_ties():
    x = np.r_[np.full(900, 1.5), np.linspace(0, 3, 100)]          # heavy ties, as seasons per year has
    b = ST.bins_for(x)
    assert (ST.shares(x, b) >= ST.MIN_BIN_SHARE).all()


def test_record_length_and_context_inputs_do_not_raise_the_alarm():
    rng = np.random.default_rng(1)
    b = ST.make_baseline({"cycles_per_year": rng.normal(0, 1, 2000), "season_length_mean_days": rng.normal(0, 1, 2000)}, "t")
    t = ST.compare(b, {"cycles_per_year": rng.normal(3, 1, 2000), "season_length_mean_days": rng.normal(0, 1, 2000)})
    o = ST.overall(t)
    assert t.set_index("characteristic").loc["cycles_per_year", "verdict"] == "shifted"
    assert o["verdict"] == "stable" and o["worst"] == "season_length_mean_days"


def test_backtest_passes_a_working_ranking_and_fails_a_reversed_one():
    rng = np.random.default_rng(2)
    risk = rng.random(3000)
    y = (rng.random(3000) < 0.02 + 0.15 * risk ** 3).astype(int)
    assert ST.backtest(risk, y)["verdict"] == "passed"
    assert ST.backtest(1 - risk, y)["verdict"] == "failed"


def test_split_backtest_reports_each_kind_against_normal_seasons():
    rng = np.random.default_rng(3)
    risk = rng.random(4000)
    missed = rng.random(4000) < 0.15 * risk ** 3                 # the score ranks missed seasons...
    weak = ~missed & (rng.random(4000) < 0.03)                   # ...and weak harvests not at all
    y = (missed | weak).astype(int)
    flags = np.where(missed, "missed_season", np.where(weak, "amplitude_shortfall", "none"))
    bt = ST.backtest(risk, y, flags=flags)
    assert bt["kinds"]["missed"] == int(missed.sum()) and bt["kinds"]["weak"] == int(weak.sum())
    assert bt["kinds"]["auc_missed"] > 0.7 and abs(bt["kinds"]["auc_weak"] - 0.5) < 0.08
    assert bt["reading"] == "missed seasons ranked, weak harvests not"
