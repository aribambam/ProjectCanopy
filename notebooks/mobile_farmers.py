"""Simulated applicants: farmer register, land holdings, six Findex answers and prepaid history (2026-11-07).

SIMULATED. Since 7 Nov this builds every applicant the dashboard decides on (it supersedes
mobile_applicants.py, whose helpers it reuses):
  applicants.json    per block: its current holder's ID, six answers, SIM flag and eight prepaid features
  farmers.csv        one row per farmer: ID, status, the six answers, SIM
  holdings.csv       which farmer held which block, from when to when
  phone_monthly.csv  one row per farmer per month from the SIM's first month (2021-01 .. 2026-10)
  phone_features.csv one row per current application (as of 1 Nov 2026)
  telco_checks.json  simulated shapes against Delinquency Telecom; each feature's link to the record

Strength: as before, connectedness follows the block's season record at a strength r chosen so that phone
data ALONE (now all 14 inputs, through the fusion weights of mobile_weights.py) sorts past bad seasons at
the assumed middle level (AUC 0.68), averaged over 20 draws; of draws 0-99 the one closest is kept.
Every farmer is anchored on the seasons they held the land for (current holders who took a block over included,
since 7 Nov); the phone-only check uses only the current holder's seasons.

Run:  PYTHONPATH=src ~/.venvs/canopy/bin/python notebooks/mobile_weights.py    (first: the weights)
      PYTHONPATH=src ~/.venvs/canopy/bin/python notebooks/mobile_farmers.py [--calibrate [CSV]] [--excel XLSX]
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, "src")

import numpy as np
import pandas as pd

from canopy.mobile import farmers as FM
from canopy.mobile import telco as T
from canopy.reports import decide as D
from canopy.evaluation import robustness as R
from canopy.mobile.applicants import draw, record_anchor
from canopy.mobile.phone_features import FINDEX_FEATURES as F, FINDEX_MARGINALS, SIM_NOT_OWN_SHARE, load_profiles
from canopy.reports.served import MOBILE_DIR
from canopy.reports.api import EXCLUDED_WINDOWS, LABELS_PATH, _portfolio_frame

OUT = Path("data/mobile")
APPLICANTS = MOBILE_DIR / "applicants.json"
WEIGHTS = MOBILE_DIR / "fusion_weights.json"
LEVEL = "mid"
CAL_SEEDS = range(1, 21)
PICK_FROM = range(100)       # draws whose phone-only AUC is reported (5-95%); none is picked for it
DRAW_SEED = 1                # the applicants' draw, fixed in advance (8 Nov; until then the draw closest to the target was kept)
STABILITY_DRAWS = 100
DT_CSV = "data/external/delinquency_telecom/sample_data_intw.csv"
AS_OF = pd.Timestamp("2026-11-01")
MONTHS = pd.date_range(FM.RECORD_START, AS_OF - pd.DateOffset(months=1), freq="MS")
SEED = 23


def windows_table(labels):
    w = labels.groupby("window_id").agg(window_start=("window_start", "first"), window_end=("window_end", "first")).reset_index()
    # 2026 seasons: the 2025 regional calendar moved on one year. No 2026 label exists or is read.
    nxt = w[w["window_id"].str.startswith("2025")].copy()
    for c in ("window_id", "window_start", "window_end"):
        nxt[c] = (pd.to_datetime(nxt[c]) + pd.DateOffset(years=1)).dt.strftime("%Y-%m-%d")
    return pd.concat([w, nxt], ignore_index=True)


def main():
    from scipy.optimize import brentq
    ap = argparse.ArgumentParser()
    ap.add_argument("--calibrate", nargs="?", const=DT_CSV, help="re-derive telco_calibration.json from the Kaggle CSV")
    ap.add_argument("--excel", help="also write the records workbook here")
    a = ap.parse_args()
    if a.calibrate:
        T.write_calibration(pd.read_csv(a.calibrate))
        print("wrote", T.CAL_PATH)
    cal = T.load_calibration()
    W = json.loads(WEIGHTS.read_text())
    assert "telco" in W, "fusion_weights.json predates the prepaid inputs: run notebooks/mobile_weights.py first"
    lv = W["levels"][LEVEL]
    cols = F + T.FEATURES
    w = np.array([lv["weight_sd"][c] for c in cols])
    typical = np.array([W["typical"][c] for c in cols])
    df = _portfolio_frame()
    pr = df.loc[df["route"] == "auto", "p_distress"].astype(float)
    score_sd = float(np.log(pr / (1 - pr)).std())

    old = json.loads(APPLICANTS.read_text()) if APPLICANTS.exists() else {}
    if "loadings" in old:
        loadings, rmse = old["loadings"], old.get("loadings_fit_rmse")
    else:
        sys.path.insert(0, "notebooks")
        from mobile_applicants import fit_loadings, rank_corr
        prof = load_profiles()
        loadings, rmse = fit_loadings(rank_corr(prof, prof["wgt"].to_numpy()))

    blocks = df["plot"].tolist()
    auto_set = set(df.loc[df["route"] == "auto", "plot"])
    labels = pd.read_csv(LABELS_PATH)
    win = windows_table(labels)
    farmers, holdings = FM.build(blocks, win)
    cur_ids = [FM.farmer_id(i + 1) for i in range(len(blocks))]
    former = farmers.loc[farmers["status"] == "Former holder", "farmer_id"].tolist()
    ids = cur_ids + former
    # Each farmer is anchored on the seasons THEY held the block for (7 Nov fix: the 29 current holders who
    # took a block over were anchored on its whole record, previous holder's seasons included). Everyone is
    # put on the scale of the blocks' full records, so for the other blocks z is exactly record_anchor's.
    full = pd.DataFrame({"farmer_id": blocks, "block_id": blocks, "held_from": FM.RECORD_START, "held_to": pd.NaT})
    raw = FM.own_record_anchor(labels, full, blocks, EXCLUDED_WINDOWS, ref=(0.0, 1.0))
    ref = (raw.mean(), raw.std(ddof=1))
    z = FM.own_record_anchor(labels, holdings, cur_ids, EXCLUDED_WINDOWS, ref=ref)
    assert np.allclose(raw - raw.mean(), (raw.std(ddof=1)) * record_anchor(labels, blocks, EXCLUDED_WINDOWS))
    zf = FM.own_record_anchor(labels, holdings, former, EXCLUDED_WINDOWS, ref=ref) if former else np.zeros(0)

    # harvest months and lifts per farmer (seasons they held the land for; no 2026 outcome is read)
    lab = labels.set_index(["plot", "window_id"])["label"]
    p_bad = labels.loc[~labels["window_id"].isin(EXCLUDED_WINDOWS), "label"].mean()
    expected = (1 - p_bad) * T.HARVEST_LIFT + p_bad * T.HARVEST_LIFT_BAD
    row = {f: i for i, f in enumerate(ids)}
    H, Lf = np.zeros((len(ids), len(MONTHS)), bool), np.zeros((len(ids), len(MONTHS)))
    mi = {m: j for j, m in enumerate(MONTHS)}
    for h in holdings.itertuples(index=False):
        for wv in win.itertuples(index=False):
            end, start = pd.Timestamp(wv.window_end), pd.Timestamp(wv.window_start)
            if not (h.held_from <= end and (pd.isna(h.held_to) or end <= h.held_to)) or end >= AS_OF:
                continue
            known = (h.block_id, wv.window_id) in lab.index and wv.window_id not in EXCLUDED_WINDOWS and start.year < 2026
            L = (T.HARVEST_LIFT_BAD if lab[(h.block_id, wv.window_id)] == 1 else T.HARVEST_LIFT) if known else expected
            j = mi.get(end.to_period("M").to_timestamp())
            if j is None:
                continue
            H[row[h.farmer_id], j] = True
            Lf[row[h.farmer_id], j:j + 2] = L
    days = MONTHS.days_in_month.to_numpy()
    n_cur = len(blocks)

    def build_draw(r, seed):
        ans = draw(z, r, loadings, seed)
        if former:
            ans = pd.concat([ans, draw(zf, r, loadings, seed + 7)], ignore_index=True)
        ans.insert(0, "farmer_id", ids)
        tr = T.traits(ans["connectedness"].to_numpy(), cal, np.random.default_rng(seed + 50_000))
        sim_start = np.datetime64(AS_OF.date()) - tr["tenure_days"].astype(int).astype("timedelta64[D]")
        has = ans["phone_use_frequency"].to_numpy() > 0
        arr = T.simulate(tr, T.first_active(sim_start, MONTHS), days, Lf, np.random.default_rng(seed + 60_000), cal["month_sd"])
        arr["active"] &= has[:, None]
        feats = T.window_features(arr, MONTHS, len(MONTHS), H, sim_start, has)
        return ans, sim_start, arr, feats

    def shift(ans, feats):
        # the Portfolio's own rule (canopy.reports.decide): no smartphone = no push
        x = pd.concat([ans[F].reset_index(drop=True), feats[T.FEATURES].reset_index(drop=True)], axis=1)
        return D.phone_shift(x, W, score_sd, LEVEL).to_numpy()

    # The phone-only check pairs each season with the CURRENT holder's phone data, so it keeps only the seasons
    # they held the block for (drops the previous holder's seasons on the 29 taken-over blocks).
    since = holdings[holdings["held_to"].isna()].set_index("block_id")["held_from"]
    lab_ok = labels[~labels["window_id"].isin(EXCLUDED_WINDOWS) & labels["plot"].isin(blocks)]
    n_all = len(lab_ok)
    lab_ok = lab_ok[pd.to_datetime(lab_ok["window_start"]).to_numpy() >= lab_ok["plot"].map(since).to_numpy()]
    takeover = {"blocks": int((since > FM.RECORD_START).sum()), "seasons_dropped_from_check": int(n_all - len(lab_ok)),
                "anchor_shift_sd": round(float(np.std(z - record_anchor(labels, blocks, EXCLUDED_WINDOWS))), 4)}
    pos = {b: i for i, b in enumerate(blocks)}
    li = lab_ok["plot"].map(pos).to_numpy()

    def phone_auc(r, seed):
        ans, _, _, feats = build_draw(r, seed)
        sh = shift(ans.iloc[:n_cur], feats.iloc[:n_cur])
        return R._within(R._window_aucs(lab_ok["label"].to_numpy(), sh[li], lab_ok["window_id"].to_numpy()), weighted=True)

    # One world (8 Nov): the strength r is the one the weights were fitted at (mobile_weights.py, past seasons as
    # the anchor, as here). No draw is picked for its AUC any more: the draw is fixed (DRAW_SEED) and its
    # stability is reported over STABILITY_DRAWS draws instead.
    target = lv["phone_only_auc"]
    r = lv["r"]
    tries = {s: phone_auc(r, s) for s in PICK_FROM}
    seed = DRAW_SEED
    spread = np.quantile(list(tries.values()), [0.05, 0.95])
    print(f"r = {r:.3f} (from the weights); draws 0-99 phone-only AUC on past seasons 5-95% {spread[0]:.3f}-{spread[1]:.3f}; "
          f"kept draw {seed} ({tries[seed]:.3f})")

    # How much the decision depends on the luck of the draw: decline the riskiest 5% in each of 100 draws.
    port = df[["plot", "route", "p_distress"]].reset_index(drop=True)
    sat_dec = set(D.decide(port)["plot"][D.decide(port)["decision"] == "decline"])
    counts, overlaps, sat_overlaps, kept = pd.Series(0, index=blocks), [], [], None
    for s in range(1, STABILITY_DRAWS + 1):
        a_s, _, _, f_s = build_draw(r, s)
        d_s = D.decide(port, pd.Series(shift(a_s.iloc[:n_cur], f_s.iloc[:n_cur]), index=blocks))
        dec = set(d_s.loc[d_s["decision"] == "decline", "plot"])
        counts[list(dec)] += 1
        sat_overlaps.append(len(dec & sat_dec))
        if s == seed:
            kept = dec
        overlaps.append(dec)
    share_declined = counts / STABILITY_DRAWS
    n_dec = len(sat_dec)
    stability = {
        "draws": STABILITY_DRAWS, "declines_per_draw": n_dec,
        "kept_draw_vs_others_mean_overlap": round(float(np.mean([len(kept & o) for o in overlaps if o is not kept])), 2),
        "satellite_only_overlap_mean": round(float(np.mean(sat_overlaps)), 2),
        "blocks_ever_declined": int((counts > 0).sum()),
        "blocks_declined_in_half_or_more": int((share_declined >= 0.5).sum()),
        "blocks_declined_in_90pct_or_more": int((share_declined >= 0.9).sum()),
    }
    print("draw stability:", stability)
    ans, sim_start, arr, feats = build_draw(r, seed)

    farmers = farmers.merge(ans, on="farmer_id")
    farmers["sim_start"] = farmers["farmer_id"].map(dict(zip(ids, pd.to_datetime(sim_start))))
    farmers.loc[farmers["phone_use_frequency"] == 0, "sim_start"] = pd.NaT
    mo = T.panel(arr, ids, MONTHS)
    bl = {f: holdings[holdings["farmer_id"] == f] for f in ids}
    mo.insert(2, "block_id", [next((h.block_id for h in bl[f].itertuples(index=False)
                                    if h.held_from <= m + pd.offsets.MonthEnd(0) and (pd.isna(h.held_to) or m <= h.held_to)), "")
                              for f, m in zip(mo["farmer_id"], mo["month"])])

    cur = farmers.set_index("farmer_id").loc[cur_ids]
    fe = feats.iloc[:n_cur].reset_index(drop=True)
    apps = pd.concat([pd.DataFrame({"farmer_id": cur_ids, "block_id": blocks}), cur[F].reset_index(drop=True), fe], axis=1)
    apps.insert(0, "application_id", [f"APP-2611-{i:04d}" for i in range(1, len(apps) + 1)])
    apps.insert(3, "as_of", AS_OF.date())

    # --- checks against Delinquency Telecom, and each feature's link to the block's record
    last = arr["active"][:, -1] & (arr["topups"][:, -1] > 0)
    sp = lambda x, y: round(float(pd.Series(x).corr(pd.Series(y), method="spearman")), 3)
    a3 = np.nansum(arr["value"][:, -3:], 1)
    act = arr["active"][:, -1]
    chk = {
        "spearman_sim_vs_dt": {
            "value~count": [sp(arr["value"][last, -1], arr["topups"][last, -1]), round(cal["spearman"]["sum30~count30"], 3)],
            "value~median": [sp(arr["value"][last, -1], arr["median"][last, -1]), round(cal["spearman"]["sum30~median30"], 3)],
            "count~median": [sp(arr["topups"][last, -1], arr["median"][last, -1]), round(cal["spearman"]["count30~median30"], 3)],
            "month~3 months": [sp(arr["value"][act, -1], a3[act]), round(cal["spearman"]["sum30~sum90"], 3)],
        },
        "share_months_no_topup": [round(float((arr["topups"][arr["active"]] == 0).mean()), 3), round(cal["share_no_topup_30d"], 3)],
        "topups_per_month_quantiles_sim": {str(q): float(np.quantile(arr["topups"][act, -1], q)) for q in (0.25, 0.5, 0.75, 0.9)},
        "topups_per_month_quantiles_dt": {k: v for k, v in cal["count30_quantiles"].items() if k in ("0.25", "0.5", "0.75", "0.9")},
        "days_since_last_quantiles_sim": {str(q): float(apps["days_since_last_topup"].quantile(q)) for q in (0.25, 0.5, 0.75, 0.9)},
        "days_since_last_quantiles_dt": {k: v for k, v in cal["days_since_last_quantiles"].items() if k in ("0.25", "0.5", "0.75", "0.9")},
        "days_since_last_note": "Delinquency Telecom rows are loan events, taken soon after a top-up, so its gaps are shorter by selection (inference)",
        "tenure_note": "SIM tenure borrowed from Delinquency Telecom, whose longest tenure is 6.7 years (the network was probably young: inference)",
        "settings": {k: cal[k] for k in ("month_sd", "count_size_rho", "size_unit")},
        "mean_topup_value_rm": round(float(np.nanmean(arr["value"][arr["active"]])), 2),
        "median_topup_rm": round(float(np.nanmedian(arr["median"][arr["active"]])), 2),
        "feature_rank_corr_with_record": {k: round(float(pd.Series(apps[k]).corr(pd.Series(z), method="spearman")), 3) for k in T.FEATURES},
        "phone_only_auc": {"target": target, "this_draw": round(float(tries[seed]), 4), "r_record": round(float(r), 4),
                           "draws_5_95": [round(float(x), 4) for x in spread]},
        "takeovers": takeover,
        "draw_stability": stability,
        "rows": {"farmers": len(farmers), "holdings": len(holdings), "phone_monthly": len(mo), "applications": len(apps),
                 "farmers_without_phone": int((farmers["phone_use_frequency"] == 0).sum()),
                 "applications_under_12_months_history": int((apps["sim_tenure_months"] < 12).sum())},
        "assumed": {"LOADING": T.LOADING, "HARVEST_LIFT": T.HARVEST_LIFT, "HARVEST_LIFT_BAD": T.HARVEST_LIFT_BAD,
                    "LOW_BALANCE_SHARE": T.LOW_BALANCE_SHARE, "TRANSFER_SHARE": FM.TRANSFER_SHARE, "all prepaid": True},
    }
    print(json.dumps(chk, indent=1, default=str))

    cur_ans = ans.iloc[:n_cur].reset_index(drop=True)
    shares = {f: {str(k): round(float((cur_ans[f] == k).mean()), 4) for k in FINDEX_MARGINALS[f]} for f in F}
    gap = max(abs(shares[f][str(k)] - v) for f in F for k, v in FINDEX_MARGINALS[f].items())
    APPLICANTS.write_text(json.dumps({
        "note": "SIMULATED applicants, one per block (notebooks/mobile_farmers.py). No farmer's phone data exists.",
        "level": LEVEL, "phone_only_auc_target": target, "phone_only_auc_this_draw": round(float(tries[seed]), 4),
        "r_record": round(float(r), 4), "connectedness_vs_record": round(float(np.corrcoef(cur_ans["connectedness"], z)[0, 1]), 4),
        "seed": int(seed), "draw_stability": stability, "no_smartphone": W.get("no_smartphone"), "auc_5_95_over_draws": [round(float(x), 4) for x in spread], "inputs": len(cols),
        "loadings": loadings, "loadings_fit_rmse": rmse, "features": F, "telco_features": T.FEATURES,
        "sim_not_own_share": SIM_NOT_OWN_SHARE, "shares_this_draw": shares, "largest_share_gap": round(gap, 4), "as_of": str(AS_OF.date()),
        "applicants": {b: {"farmer_id": cur_ids[i], **{f: int(cur_ans.at[i, f]) for f in F}, "sim_other": bool(cur_ans.at[i, "sim_other"]),
                           "record_z": round(float(z[i]), 3), "has_phone_history": int(fe.at[i, "has_phone_history"]),
                           "held_since": (str(since[b].date()) if since[b] > FM.RECORD_START else None),
                           "declined_share_draws": (round(float(share_declined[b]), 2) if b in auto_set else None),
                           **{k: (None if pd.isna(fe.at[i, k]) else float(fe.at[i, k])) for k in T.FEATURES}}
                       for i, b in enumerate(blocks)},
    }, indent=1))

    farmers["sim_in_own_name"] = np.where(farmers["phone_use_frequency"] == 0, "", np.where(farmers["sim_other"], "No", "Yes"))
    farmers["line_type"] = np.where(farmers["phone_use_frequency"] == 0, "No phone", "Prepaid (assumed)")
    farmers = farmers.drop(columns=["sim_other"])
    farmers.to_csv(OUT / "farmers.csv", index=False)
    holdings.to_csv(OUT / "holdings.csv", index=False)
    mo.to_csv(OUT / "phone_monthly.csv", index=False)
    apps.to_csv(OUT / "phone_features.csv", index=False)
    (OUT / "telco_checks.json").write_text(json.dumps(chk, indent=1, default=str))
    print(f"wrote {APPLICANTS} and farmers, holdings, phone_monthly, phone_features, telco_checks")
    if a.excel:
        from canopy.mobile.records_excel import write
        write(a.excel, farmers, holdings, mo, apps, chk, cal)
        print("wrote", a.excel)


if __name__ == "__main__":
    main()
