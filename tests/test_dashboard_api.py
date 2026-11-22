"""Guards for the dashboard v2 endpoints (portfolio + case file).

Runs against the real scoring artifacts under data/ (gitignored), so it is
skipped when run_layer9.py has not been run. Asserts: (a) a manual_review
plot never receives a score, rank, band or contributions from any endpoint --
contributions.csv does hold rows for those plots, so this is a live risk, not
a formality; (b) the case file's contributions and drivers are faithful to the
scoring artifacts (since 2026-10-11 the CNN's contributions, which -- unlike
tree SHAP -- do not sum to the score, so the old base + sum check is replaced); (c) risk ranks are a complete 1..n ordering by
score; (d) the land check carries the sampling-time cropland share.
"""

import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

if not Path("data/scores/scores.csv").exists():
    pytest.skip("scoring artifacts not built (run notebooks/run_layer9.py)", allow_module_level=True)

from fastapi.testclient import TestClient

from canopy.reports.api import app

client = TestClient(app)
PORTFOLIO = client.get("/api/portfolio").json()
SCORED = [p for p in PORTFOLIO["plots"] if p["route"] == "auto"]
WITHHELD = [p for p in PORTFOLIO["plots"] if p["route"] != "auto"]

SCORE_KEYS = ("p_distress", "risk_level", "risk_rank", "top_driver", "top_driver_shap")


def test_portfolio_withholds_scores_for_manual_review():
    assert WITHHELD, "expected some manual_review plots in the demo batch"
    for p in WITHHELD:
        for k in SCORE_KEYS:
            assert p[k] is None, f"{p['plot']} leaks {k}"


def test_case_file_withholds_scores_for_manual_review():
    for p in WITHHELD:
        case = client.get(f"/api/plots/{p['plot']}/case").json()
        for k in ("p_distress", "risk_level", "risk_rank", "contributions"):
            assert k not in case, f"{p['plot']} case file leaks {k}"
        # "%" alone is legitimate here (the routing reason cites a rank cut,
        # e.g. "worst 9%"); what must never appear is a risk figure.
        assert "probability" not in case["narrative_text"]
        assert not any(lvl in case["narrative_text"] for lvl in ("Low risk", "Moderate risk", "Elevated risk"))


def test_case_contributions_match_scoring_artifacts():
    import pandas as pd
    contrib = pd.read_csv("data/scores/contributions.csv").set_index("plot")
    scores = pd.read_csv("data/scores/scores.csv").set_index("plot")
    for p in SCORED[::9]:
        case = client.get(f"/api/plots/{p['plot']}/case").json()
        assert math.isclose(case["p_distress"], round(float(scores.at[p["plot"], "p_distress"]), 4))
        got = {c["feature"]: c["logodds"] for c in case["contributions"]}
        assert set(got) == set(contrib.columns)
        for f, v in got.items():
            assert math.isclose(v, float(contrib.at[p["plot"], f]), rel_tol=1e-9, abs_tol=1e-12)
        # the portfolio's top driver is the case file's largest eligible contribution
        assert p["top_driver"] == scores.at[p["plot"], "driver_1_feature"]
        assert math.isclose(got[p["top_driver"]], p["top_driver_shap"], abs_tol=5e-5)


def test_risk_ranks_order_scores():
    ranked = sorted(SCORED, key=lambda p: p["risk_rank"])
    assert [p["risk_rank"] for p in ranked] == list(range(1, len(SCORED) + 1))
    scores = [p["p_distress"] for p in ranked]
    assert scores == sorted(scores, reverse=True)


def test_land_check_carries_cropland_share():
    case = client.get(f"/api/plots/{SCORED[0]['plot']}/case").json()
    assert case["cropland_pct"] is not None and case["cropland_pct"] >= 95


def test_monitoring_withholds_scores_for_held_back_fields():
    if not Path("data/scores/monitoring.csv").exists():
        pytest.skip("monitoring scores not built (run notebooks/run_monitoring.py)")
    d = client.get("/api/monitoring").json()
    held = [p for p in d["plots"] if p["route"] != "auto"]
    assert held, "expected held-back fields"
    for p in held:
        assert p["score"] is None and p["rank"] is None and p["status"] == "Held back"
    ranks = sorted(p["rank"] for p in d["plots"] if p["route"] == "auto")
    assert ranks == list(range(1, len(ranks) + 1))


# ---------------------------------------------------------------------------
# Plot layer (2026-10-16): plots inside a box, scored by the field CNN.
# ---------------------------------------------------------------------------

FIELD_SCORES = Path("data/scores/field_scores.csv")
needs_fields = pytest.mark.skipif(not FIELD_SCORES.exists(), reason="plot scores not built (run notebooks/run_field_layer.py)")
FIELD_KEYS = ("p_distress", "rank_in_square", "field_rank", "drivers")


@needs_fields
def test_plots_in_held_back_box_get_no_score():
    for p in WITHHELD[:15]:
        r = client.get(f"/api/plots/{p['plot']}/fields").json()
        assert r["square_route"] != "auto"
        for f in r["fields"]:
            assert not f["scored"], f"{f['field']} in held-back {p['plot']} is scored"
            for k in FIELD_KEYS:
                assert k not in f, f"{f['field']} leaks {k}"


@needs_fields
def test_plot_scores_match_artifacts_and_order_within_box():
    import pandas as pd
    fs = pd.read_csv(FIELD_SCORES).set_index("field")
    seen = 0
    for p in SCORED[::7]:
        r = client.get(f"/api/plots/{p['plot']}/fields").json()
        scored = [f for f in r["fields"] if f["scored"]]
        assert r["n_scored_in_square"] == len(scored)
        assert [f["rank_in_square"] for f in scored] == list(range(1, len(scored) + 1))
        ps = [f["p_distress"] for f in scored]
        assert ps == sorted(ps, reverse=True), f"{p['plot']}: order in box does not follow the score"
        for f in r["fields"]:
            row = fs.loc[f["field"]]
            if f["scored"]:
                assert row["route"] == "auto"
                assert math.isclose(f["p_distress"], round(float(row["p_distress"]), 4))
                assert f["field_rank"] == int(row["field_rank"])
            else:
                assert row["route"] != "auto" and pd.isna(row["p_distress"])
                for k in FIELD_KEYS:
                    assert k not in f
        seen += len(scored)
    assert seen, "expected some scored plots"


@needs_fields
def test_plot_ranks_are_a_complete_ordering():
    import pandas as pd
    fs = pd.read_csv(FIELD_SCORES)
    auto = fs[fs["route"] == "auto"].sort_values("field_rank")
    assert auto["field_rank"].tolist() == list(range(1, len(auto) + 1))
    assert auto["p_distress"].is_monotonic_decreasing
    assert fs.loc[fs["route"] != "auto", "p_distress"].isna().all()


def test_seed_average_matches_runs_and_headline():
    """The 3-run average is shown only for the configuration those runs trained,
    and the pre-registered headline (first training) is one of its runs."""
    from canopy.reports import pipeline_view as V
    assert V._seed_average("_serving90") is None
    if not V.SEED_RUNS.exists():
        pytest.skip("seed runs not built (run notebooks/d_compare.py)")
    avg = V._seed_average(V.SEED_RUNS_SUFFIX)
    holdout = V._holdout_summary(0, V.SEED_RUNS_SUFFIX)["cnn_seq_feat"]
    assert sorted(avg) == ["2024", "2025"]
    for f, a in avg.items():
        assert a["runs"] == 3
        assert a["lo"] <= a["mean"] <= a["hi"]
        assert a["lo"] - 1e-6 <= holdout[f]["auc"] <= a["hi"] + 1e-6


def test_phone_tab_weights_are_consistent():
    """Phone data tab (2026-10-30; prepaid inputs 2026-11-07): simulated overlay weights. Every weight
    runs in its assumed direction (more connected answers and steadier reloads lower risk; low-balance
    days and a long gap since the last reload raise it); stronger assumed phone data never adds less;
    each answer's Findex shares sum to 1; phone data alone hits each assumed level."""
    from canopy.mobile.telco import DIRECTION
    if not Path("data/mobile/fusion_weights.json").exists():
        pytest.skip("phone weights not built (run notebooks/mobile_weights.py)")
    d = client.get("/api/mobile").json()
    # one-world design (8 Nov): a level the simulation cannot reach is marked, not faked
    levels = [d["levels"][k] for k in ("low", "mid", "high") if d["levels"][k].get("reachable", True)]
    assert "mid" in d["levels"] and d["levels"]["mid"].get("reachable", True)
    assert d.get("no_smartphone") == "no_push"
    for lv in levels:
        for f, w in lv["weight_sd"].items():
            assert (w >= 0) if DIRECTION.get(f, -1) > 0 else (w <= 0), f
        if "phone_only_auc_achieved" in lv:
            assert abs(lv["phone_only_auc_achieved"] - lv["phone_only_auc"]) < 0.01
    for a, b in zip(levels, levels[1:]):
        assert all(b["gain"][y] >= a["gain"][y] for y in a["gain"])
    for f, shares in d["shares"].items():
        assert math.isclose(sum(shares.values()), 1, abs_tol=1e-3), f
    assert d["score_sd"] > 0


def test_simulated_applicants_follow_findex_and_its_nesting():
    """Each block's simulated applicant (2026-11-05; notebooks/mobile_farmers.py since 2026-11-07):
    answers in range, Findex shares kept, nesting as in Findex (no smartphone ->
    no activities, data or mobile money; never uses a phone -> no smartphone),
    a SIM flag only for phone users, and no Findex column or record score served."""
    from canopy.mobile.applicants import draw
    from canopy.mobile.phone_features import FINDEX_FEATURES, FINDEX_MARGINALS
    lam = dict.fromkeys(FINDEX_FEATURES, 0.6)
    a = draw(np.linspace(-2, 2, 5000), 0.4, lam, seed=1)
    for f in FINDEX_FEATURES:
        for k, v in FINDEX_MARGINALS[f].items():
            assert abs((a[f] == k).mean() - v) < 0.01, (f, k)
    no_sp = a[a.smartphone == 0]
    assert (no_sp[["phone_activity_breadth", "data_topup_frequency", "mobile_money_account"]] == 0).all().all()
    assert (a.loc[a.phone_use_frequency == 0, "smartphone"] == 0).all()
    assert not a.loc[a.phone_use_frequency == 0, "sim_other"].any()
    # a worse record makes less connected answers more likely
    assert np.corrcoef(a["connectedness"], np.linspace(-2, 2, 5000))[0, 1] < 0
    if not Path("data/mobile/applicants.json").exists():
        pytest.skip("applicants not built (run notebooks/mobile_applicants.py)")
    d = client.get("/api/mobile").json()
    P = client.get("/api/portfolio").json()
    assert set(d["applicants"]) == {p["plot"] for p in P["plots"]}
    from canopy.mobile.telco import FEATURES as TELCO
    for v in d["applicants"].values():
        assert set(v) == set(FINDEX_FEATURES) | set(TELCO) | {"sim_other", "farmer_id", "has_phone_history", "held_since",
                                                                      "declined_share_draws"}
        assert all(v[f] in FINDEX_MARGINALS[f] for f in FINDEX_FEATURES)
        if not v["has_phone_history"]:
            assert all(v[f] is None for f in TELCO)
        if v["phone_use_frequency"] == 0:
            assert not v["has_phone_history"]
    assert len({v["farmer_id"] for v in d["applicants"].values()}) == len(d["applicants"])
    # draw stability: a share for every scored block, none for held-back blocks
    auto = {p["plot"] for p in P["plots"] if p["route"] == "auto"}
    for n, v in d["applicants"].items():
        assert (v["declined_share_draws"] is not None) == (n in auto)
        assert v["declined_share_draws"] is None or 0 <= v["declined_share_draws"] <= 1


def test_block_facts_describe_the_radar_and_the_detected_seasons():
    from canopy.reports import api as A
    from canopy.reports.block_facts import season_gap
    if not A.BLOCK_FACTS.exists():
        pytest.skip("block facts not built")
    P = A.portfolio()
    assert all(p["dip_pct"] is None or 0 <= p["dip_pct"] <= 100 for p in P["plots"])
    for p in [x for x in P["plots"] if x["record"]]:
        assert p["record"]["days"] >= A.RECORD_GAP_DAYS and p["record"]["from"] < p["record"]["to"]
    ts = pd.DataFrame({"date": pd.date_range("2021-01-01", "2024-01-01", freq="30D"), "VH": -15.0, "orbit_pass": "A", "relative_orbit": 1})
    gap = season_gap(ts, ["2021-02-01", "2023-06-01"])
    assert (gap["gap_from"], gap["gap_to"], gap["dips_in_gap"]) == ("2021-02-01", "2023-06-01", False)
    ts.loc[12, "VH"] = ts.loc[11, "VH"] = ts.loc[13, "VH"] = -24.0
    assert season_gap(ts, ["2021-02-01", "2023-06-01"])["dips_in_gap"] is True


def test_dip_rule_files_rank_by_dip_depth_and_keep_the_routing():
    """The switch's files: same routing as the CNN, ranks in dip order, shallower = riskier."""
    from canopy.reports.block_facts import BLOCK_FACTS
    path = Path("data/scores_dip/scores.csv")
    if not path.exists():
        pytest.skip("dip rule files not built")
    dip, cnn = pd.read_csv(path).set_index("plot"), pd.read_csv("data/scores/scores.csv").set_index("plot")
    assert dip["route"].equals(cnn["route"].loc[dip.index])
    auto = dip[dip["route"] == "auto"].join(pd.read_csv(BLOCK_FACTS).set_index("plot")["dip_depth"])
    assert auto["p_distress"].rank().equals(auto["dip_depth"].rank())
    assert dip.loc[dip["route"] != "auto", "p_distress"].isna().all()


def test_cnn_is_served_by_default(monkeypatch):
    monkeypatch.delenv("CANOPY_SERVED_MODEL", raising=False)
    import importlib
    from canopy.reports import served
    assert importlib.reload(served).SERVED_MODEL == "cnn"


def test_results_card_matches_saved_results():
    """The How tab's verdicts follow the saved stage A and E outputs, and are None without them."""
    from canopy.reports import pipeline_view as V
    assert V._test_results("_serving90") is None
    r = V._test_results(V.SEED_RUNS_SUFFIX)
    if r is None:
        pytest.skip("stage E results not built (run notebooks/e1_e2_optical.py)")
    assert r["years"] == ["2024", "2025"]
    avg = V._seed_average(V.SEED_RUNS_SUFFIX)
    for y in r["years"]:
        assert r["radar"][y]["model"]["auc"] == avg[y]["mean"]
        o = r["optical"][y]["model"]
        assert o["lo"] <= o["auc"] <= o["hi"]
    assert r["signal_real"] == all(r["optical"][y]["model"]["lo"] > 0.5 for y in r["years"])


def test_map3d_blocks_and_plots_match_the_portfolio():
    """Every block is on the 3D map with its Portfolio rank, and no plot sits outside the production blocks."""
    from canopy.reports import api as A
    if not A.FIELD_SCORES.exists():
        pytest.skip("plot scores not built")
    P, M = A.portfolio(), A.map3d()
    ranks = {p["plot"]: p["risk_rank"] for p in P["plots"]}
    assert {f["properties"]["plot"]: f["properties"]["rank"] for f in M["blocks"]["features"]} == ranks
    assert {f["properties"]["box"] for f in M["plots"]["features"]} <= set(ranks)
    assert sum(f["properties"]["rank"] is not None for f in M["plots"]["features"]) <= M["n_scored_plots"]


def test_insights_season_verdicts_stay_behind_the_e4_seal(monkeypatch, tmp_path):
    """Per-block season verdicts (the full table, 19 Nov) cover windows before 20 Mar 2026 only, one letter per window,
    and agree with the season totals. A labels file holding 2026 windows must not leak them."""
    from canopy.reports import api as A
    from canopy.reports.served import E4_SEAL_FROM
    I = A.insights()
    wins = [w["start"] for w in I["windows"]]
    assert wins and all(w < E4_SEAL_FROM for w in wins)
    assert wins == [s["start"] for s in I["seasons"]]
    for b in I["blocks"].values():
        assert len(b["grid"]) == len(wins) and set(b["grid"]) <= set("oxw-")
    for i, s in enumerate(I["seasons"]):
        col = [b["grid"][i] for b in I["blocks"].values()]
        assert (col.count("x"), col.count("x") + col.count("w"), len(col) - col.count("-")) == (s["missed"], s["bad"], s["n"])
    lab = pd.read_csv(A.LABELS_PATH)
    late = lab[lab["window_start"] == wins[-1]].assign(window_start=E4_SEAL_FROM, window_id="2026-04-01", label=1,
                                                       criteria_flags="missed_season")
    fake = tmp_path / "labels.csv"
    pd.concat([lab, late]).to_csv(fake, index=False)
    monkeypatch.setattr(A, "LABELS_PATH", fake)
    J = A.insights()
    assert [w["start"] for w in J["windows"]] == wins
    assert all(s["start"] < E4_SEAL_FROM for s in J["seasons"])


@pytest.mark.parametrize("approval,phone", [(0.95, 0), (0.9, 1), (0.7, 0)])
def test_book_xlsx_has_three_sheets_and_the_dashboard_decision(approval, phone):
    """Download Excel: Blocks, Seasons, Officer's fields, New applicants and Notes; the decline count follows canopy.reports.decide for the policy passed
    (and, scoring with the satellite only, the very same blocks)."""
    import io
    import json

    from openpyxl import load_workbook

    from canopy.reports import decide as D
    from canopy.reports.api import _portfolio_frame
    r = client.get(f"/api/book.xlsx?approval={approval}&phone={phone}")
    assert r.status_code == 200 and r.headers["content-type"].startswith("application/vnd.openxmlformats")
    wb = load_workbook(io.BytesIO(r.content))
    assert wb.sheetnames == ["Blocks", "Seasons", "Officer's fields", "New applicants", "Notes"]
    head = [c.value for c in wb["Blocks"][1]]
    rows = [dict(zip(head, v)) for v in wb["Blocks"].iter_rows(min_row=2, values_only=True)]
    assert len(rows) == PORTFOLIO["n_plots"]
    port = _portfolio_frame()
    shift = None
    if phone:
        W, A = Path("data/mobile/fusion_weights.json"), Path("data/mobile/applicants.json")
        if not (W.exists() and A.exists()):
            pytest.skip("phone files not built")
        shift = D.phone_shift(D.applicants_frame(A), json.loads(W.read_text()), D.score_sd(port))
    d = D.decide(port, shift, approval)
    declined = {x["Block"] for x in rows if x["Decision"] == "Decline"}
    assert len(declined) == int((d["decision"] == "decline").sum())
    assert {x["Block"] for x in rows if x["Decision"] == "Held back"} == {p["plot"] for p in WITHHELD}
    if not phone:
        assert declined == set(d.loc[d["decision"] == "decline", "plot"])
    notes = " ".join(str(c) for row in wb["Notes"].iter_rows(values_only=True) for c in row if c)
    assert f"{len(declined)} of {PORTFOLIO['n_scored']}" in notes and "Simulated" in notes and "Experimental" in notes
    seasons_head = [c.value for c in wb["Seasons"][1]]
    assert not any(str(h).startswith("2026") or " 2026" in str(h) for h in seasons_head)


def test_book_xlsx_rejects_an_impossible_policy():
    assert client.get("/api/book.xlsx?approval=0.2").status_code == 422


def test_phone_xlsx_shows_every_factor_and_its_arithmetic():
    """Step 2's Full record download (2026-11-20): every phone factor, each push = score spread x weight x
    (applicant - typical) on the transformed scale, a total that is their sum, and the top-ups sheet."""
    import io

    from openpyxl import load_workbook

    from canopy.reports.api import PHONE_LABELS, mobile, phone_factor_rows
    M = mobile()
    name = next(n for n, a in M["applicants"].items() if a.get("smartphone") == 1)
    r = client.get(f"/api/plots/{name}/phone.xlsx")
    assert r.status_code == 200 and r.headers["content-type"].startswith("application/vnd.openxmlformats")
    wb = load_workbook(io.BytesIO(r.content))
    assert wb.sheetnames == ["Factors", "Top-ups", "Notes"]
    rows = list(wb["Factors"].iter_rows(min_row=2, values_only=True))
    factors, total = rows[:-1], rows[-1]
    assert len(factors) == len(PHONE_LABELS) and total[0] == "Phone data in total"
    assert total[7] == pytest.approx(sum(f[7] for f in factors), abs=1e-3)
    rows_, _ = phone_factor_rows(name)
    w, typ, sd, tr = M["levels"]["mid"]["weight_sd"], M["typical"], M["score_sd"], M["telco"]["transform"]
    for f, row in zip(PHONE_LABELS, rows_):
        x = M["applicants"][name].get(f)
        if x is None:
            assert row["push"] == 0
            continue
        xt = math.log1p(max(0, x)) if tr.get(f) == "log1p" else min(x, 3) if tr.get(f) == "cap3" else x
        assert row["push"] == pytest.approx(sd * (w.get(f) or 0) * (xt - typ[f]))


def test_phone_xlsx_no_smartphone_pushes_nothing_and_unknown_block_is_404():
    from canopy.reports.api import mobile, phone_factor_rows
    M = mobile()
    none = next((n for n, a in M["applicants"].items() if a.get("smartphone") != 1), None)
    if none and M.get("no_smartphone") == "no_push":
        rows, info = phone_factor_rows(none)
        assert info["no_push"] and all(r["push"] == 0 for r in rows)
    assert client.get("/api/plots/not_a_block/phone.xlsx").status_code == 404
