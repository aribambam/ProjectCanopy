"""The simulated farmer records as a plain workbook, laid out like a lender's customer file (2026-11-07).
Written by notebooks/mobile_farmers.py --excel. Everything in it is SIMULATED."""

import numpy as np
import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from canopy.mobile.telco import FEATURES

WORDS = {
    "smartphone": ("Phone", ["Basic phone or none", "Smartphone"]),
    "phone_use_frequency": ("Uses the phone", ["Never", "Less than monthly", "Monthly", "Weekly", "Daily"]),
    "phone_activity_breadth": ("Things done on it (of 8)", None),
    "data_topup_frequency": ("Buys mobile data", ["Never", "Less than monthly", "Monthly", "Weekly", "Daily"]),
    "mobile_money_account": ("Mobile money", ["No", "Yes"]),
    "digital_payment": ("Digital payment, past year", ["No", "Yes"]),
}
FEAT_NAMES = {
    "sim_tenure_months": "SIM tenure (months)", "topup_value_rm_month": "Top-up value per month (RM)",
    "topups_per_month": "Top-ups per month", "topup_median_rm": "Median top-up (RM)",
    "harvest_topup_ratio": "Harvest top-up ratio", "peak_month_topup_rm": "Highest month's top-ups (RM)",
    "low_balance_days_90d": "Low-balance days, last 90", "days_since_last_topup": "Days since last top-up",
}
HEAD = Font(bold=True)
FILL = PatternFill("solid", fgColor="D9E2DC")


def _word(f, v):
    if pd.isna(v):
        return ""
    name, opts = WORDS[f]
    return int(v) if opts is None else opts[int(v)]


def _sheet(wb, title, df, widths=None):
    ws = wb.create_sheet(title)
    ws.append(list(df.columns))
    for c in ws[1]:
        c.font, c.fill, c.alignment = HEAD, FILL, Alignment(wrap_text=True, vertical="top")
    for row in df.itertuples(index=False):
        ws.append([None if (isinstance(v, float) and np.isnan(v)) else v for v in row])
    for col in ws.iter_cols(min_row=2):
        for c in col:
            if c.is_date:
                c.number_format = "yyyy-mm-dd"
    for i, col in enumerate(df.columns, 1):
        w = (widths or {}).get(col) or min(max(len(str(col)), *(len(str(v)) for v in df[col].head(200)), 8) + 2, 40)
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = "B2"
    ws.auto_filter.ref = ws.dimensions
    return ws


def _date(s):
    return pd.to_datetime(s).dt.date


def write(path, farmers, holdings, monthly, apps, chk, cal):
    wb = Workbook()
    ws = wb.active
    ws.title = "Read me"
    lines = [
        ("Canopy farmer records (SIMULATED)", True),
        ("Every row in this workbook is simulated. No farmer's identity, land record or phone data exists. "
         "Made by ProjectCanopy/notebooks/mobile_farmers.py; re-running it rebuilds this file.", False),
        ("", False),
        ("How the sheets link", True),
        ("Farmers: one row per person. Farmer ID is the key used everywhere else.", False),
        ("Land holdings: which farmer held which 250 m block, from when to when. Held to is blank while they still hold it.", False),
        ("Phone monthly: one row per farmer per month, from the month their SIM started (records run Jan 2021 to Oct 2026).", False),
        ("Applications: one row per current application (the block's current holder), as of 1 Nov 2026. "
         "The phone features are worked out from that farmer's last 12 months in Phone monthly.", False),
        ("Data dictionary: what each column means and where its numbers come from. Plan: feature and row counts by phase.", False),
        ("", False),
        ("How it is used", True),
        ("Since 7 Nov the Portfolio decision reads all 14 phone inputs (six answers + eight prepaid features) through "
         "simulated weights, at a strength set so phone data alone sorts past bad seasons at AUC 0.68 (assumed; other "
         "countries' studies of phone data and default). See ProjectCanopy/notebooks/mobile_weights.py.", False),
    ]
    for t, b in lines:
        ws.append([t])
        ws.cell(ws.max_row, 1).font = Font(bold=b, size=14 if ws.max_row == 1 else 11)
        ws.cell(ws.max_row, 1).alignment = Alignment(wrap_text=True)
    ws.column_dimensions["A"].width = 120

    f = farmers.copy()
    fx = pd.DataFrame({"Farmer ID": f["farmer_id"], "Status": f["status"], "First held land": _date(f["first_held"])})
    for k in WORDS:
        fx[WORDS[k][0]] = [_word(k, v) for v in f[k]]
    fx["Line type"] = f["line_type"]
    fx["SIM in own name"] = f["sim_in_own_name"]
    fx["SIM active since"] = [d.date() if pd.notna(d) else None for d in pd.to_datetime(f["sim_start"])]
    _sheet(wb, "Farmers", fx)

    h = holdings.copy()
    _sheet(wb, "Land holdings", pd.DataFrame({
        "Holding ID": h["holding_id"], "Farmer ID": h["farmer_id"], "Block ID": h["block_id"],
        "Held from": _date(h["held_from"]), "Held to": [d.date() if pd.notna(d) else None for d in pd.to_datetime(h["held_to"])],
        "Basis": h["basis"]}))

    m = monthly.sort_values(["farmer_id", "month"])
    _sheet(wb, "Phone monthly", pd.DataFrame({
        "Farmer ID": m["farmer_id"], "Month": pd.to_datetime(m["month"]).dt.strftime("%Y-%m"), "Block held": m["block_id"],
        "Top-ups": m["topups"], "Top-up value (RM)": m["topup_value_rm"].round(2), "Median top-up (RM)": m["median_topup_rm"].round(2),
        "Last top-up (day of month)": m["last_topup_day"], "Low-balance days": m["low_balance_days"],
        "Harvest month": np.where(m["harvest_month"], "Yes", "")}))

    a = apps.copy()
    ax = pd.DataFrame({"Application ID": a["application_id"], "Farmer ID": a["farmer_id"], "Block ID": a["block_id"], "As of": a["as_of"]})
    for k in WORDS:
        ax[WORDS[k][0]] = [_word(k, v) for v in a[k]]
    ax["Phone history"] = np.where(a["has_phone_history"] == 1, "Yes", "No")
    for k in FEATURES:
        ax[FEAT_NAMES[k]] = a[k]
    _sheet(wb, "Applications", ax)

    S = "Simulated"
    dic = [
        ("Farmers", "Farmer ID", "Person's ID (FMR-0001...). FMR-0001 to FMR-0584 hold the blocks today, in block order.", "", "Assigned"),
        ("Farmers", "Status", "Current holder of a block, or former holder.", "", "From Land holdings"),
        ("Farmers", "Phone ... Digital payment", "The six Findex 2024 survey answers (the current phone layer).", "category",
         "Shares from Findex 2024, rural, bottom 40% income, Malaysia; linked to the block's past bad seasons at the assumed middle strength"),
        ("Farmers", "Line type", "Prepaid for everyone who uses a phone.", "", "ASSUMED"),
        ("Farmers", "SIM in own name", "No for 17% of phone users: their phone data may describe another person.", "", "Findex 2024 (con11)"),
        ("Farmers", "SIM active since", "Start of the current SIM. No phone: blank.", "date",
         "SIM ages from Kaggle Delinquency Telecom (Indonesia, 2016); its longest is 6.7 years, so long tenures are missing"),
        ("Land holdings", "Holding ID / Held from / Held to", "One row per farmer per block per period.", "date",
         f"{int(round(100 * chk['assumed']['TRANSFER_SHARE']))}% of blocks changed holder once in 2022-2025 (ASSUMED; no source)"),
        ("Phone monthly", "Top-ups", "Number of prepaid reloads that month.", "count", "Spread and link to size from Delinquency Telecom"),
        ("Phone monthly", "Top-up value (RM)", "Total reloaded that month.", "RM", "Average set to RM28 a month: CelcomDigi prepaid revenue per SIM, Q4 2024 (national)"),
        ("Phone monthly", "Median top-up (RM)", "Middle reload size that month.", "RM", "Shape from Delinquency Telecom; level follows from RM28"),
        ("Phone monthly", "Last top-up (day of month)", "Day of the month of the last reload.", "day", S),
        ("Phone monthly", "Low-balance days", "Days with almost no airtime left.", "days",
         "ASSUMED 15% of days on average, three times more in a month with no reload; Kenya's M-Shwari poor sample ~58% is an upper reference"),
        ("Phone monthly", "Harvest month", "Harvest month or the month after, while the farmer held land. Reloads rise "
         f"{int(100 * chk['assumed']['HARVEST_LIFT'])}% after a normal season, {int(100 * chk['assumed']['HARVEST_LIFT_BAD'])}% after a bad one.",
         "", "Two lump-sum harvest incomes a year: KRI 2019 (MADA). Sizes ASSUMED. 2026 seasons use the average, no 2026 outcome is read"),
    ]
    feat_basis = {
        "sim_tenure_months": "Longer is lower risk (Grow Asia, Indonesia); Myanmar pilot needed 6+ months",
        "topup_value_rm_month": "Higher is lower risk (Grow Asia)",
        "topups_per_month": "Follows top-up value",
        "topup_median_rm": "Larger, less frequent reloads are lower risk (Grow Asia)",
        "harvest_topup_ratio": "Reloads in the 2 harvest months over the 2 months before; lower after a bad season (mechanism ASSUMED)",
        "peak_month_topup_rm": "Highest single month in the last 12",
        "low_balance_days_90d": "More is higher risk (M-Shwari 'low days'; Juvo/Tune Talk 'zero balance days', Malaysia 2017)",
        "days_since_last_topup": "From the last reload's date",
    }
    for k in FEATURES:
        dic.append(("Applications", FEAT_NAMES[k], "Worked out from the 12 months before the application.", "", feat_basis[k]))
    dic.append(("Applications", "Phone history", "No: the farmer never uses a phone (Findex: 7.5%), so every phone feature is blank.", "", "Findex 2024"))
    _sheet(wb, "Data dictionary", pd.DataFrame(dic, columns=["Sheet", "Column", "Meaning", "Unit", "Source or basis"]),
           widths={"Meaning": 70, "Source or basis": 80, "Column": 30})

    r = chk["rows"]
    n_mm = int((farmers["mobile_money_account"] == 1).sum())
    plan = pd.DataFrame([
        ("Now", "Six survey answers", 6, 6, "Built; used by the Portfolio", "Farmers: %d; Land holdings: %d" % (r["farmers"], r["holdings"])),
        ("P1", "Prepaid top-ups: SIM tenure, top-up value, count, median size, harvest ratio, peak month, low-balance days, days since last top-up",
         8, 14, "Built 7 Nov; in the Portfolio decision", "Phone monthly: %d; Applications: %d" % (r["phone_monthly"], r["applications"])),
        ("P2", "E-wallet: active months, money in (count, value), money out, people paid, bills, airtime advances taken and repaid",
         8, 22, "Planned", f"Wallet monthly: about {n_mm} farmers with mobile money x their months (planned)"),
        ("P3", "Calls: active days, outgoing calls, night share, working-hours share, device tier", 5, 27, "Planned",
         "Added as columns to Phone monthly (no new rows)"),
    ], columns=["Phase", "Features", "Adds", "Total features", "Status", "Rows"])
    ws = _sheet(wb, "Plan", plan, widths={"Features": 80, "Rows": 55, "Status": 34})
    ws.append([])
    ws.append(["Also kept: a 'Phone history' yes/no flag (P1) and a 'Has mobile money' flag (P2) so missing data is recorded, not "
               "filled with zeros. SIM changes (P3) are a fraud flag only, not a score input."])

    chkrows = [(k, *v) for k, v in chk["spearman_sim_vs_dt"].items()] + [("months with no top-up (share)", *chk["share_months_no_topup"])]
    _sheet(wb, "Checks", pd.DataFrame(chkrows, columns=["Check (Spearman unless stated)", "Simulated", "Delinquency Telecom"]),
           widths={"Check (Spearman unless stated)": 40})
    wb.save(path)
