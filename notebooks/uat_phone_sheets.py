"""Dummy phone sheets for testing the new-applicant upload (UAT), 2026-11-22.

Writes docs/uat/phone-sheets/: the blank sheet the dashboard hands out, and filled-in copies that cover the cases a
tester should see: a well-connected smartphone user, no smartphone, a light user, survey answers only, answers typed
as words, a sheet with mistakes (refused, every problem named) and one with contradicting answers (kept, with a
warning). Since 30 Nov the sheets carry the Applicant page (consent Yes; one sheet says No and is refused). Every value is MADE UP for testing; none describes a real person. docs/uat/phone-sheets/README.md lists
what the dashboard should do with each.

    PYTHONPATH=src ~/.venvs/canopy/bin/python notebooks/uat_phone_sheets.py
"""

import io
from pathlib import Path

from openpyxl import load_workbook

from canopy.reports.api import PHONE_LABELS
from canopy.reports.new_applicants import CONSENT_ROW, parse_phone_sheet, phone_template, PhoneSheetError

OUT = Path("docs/uat/phone-sheets")

TOPUPS_ACTIVE = [("2025-07", 3, 30), ("2025-08", 3, 28), ("2025-09", 4, 35), ("2025-10", 3, 30), ("2025-11", 3, 25),
                 ("2025-12", 2, 20), ("2026-01", 3, 30), ("2026-02", 5, 55, "yes"), ("2026-03", 4, 40),
                 ("2026-04", 3, 30), ("2026-05", 3, 28), ("2026-06", 3, 30)]
TOPUPS_LIGHT = [("2025-07", 1, 5), ("2025-08", 0, 0), ("2025-09", 1, 5), ("2025-10", 1, 10), ("2025-11", 0, 0),
                ("2025-12", 1, 5), ("2026-01", 0, 0), ("2026-02", 2, 15, "yes"), ("2026-03", 1, 5), ("2026-04", 0, 0),
                ("2026-05", 1, 5), ("2026-06", 1, 5)]

SHEETS = {
    "01-smartphone-active": ({"smartphone": 1, "phone_use_frequency": 4, "phone_activity_breadth": 6,
                              "data_topup_frequency": 3, "mobile_money_account": 1, "digital_payment": 1,
                              "sim_tenure_months": 96, "topup_value_rm_month": 31, "topups_per_month": 3.25,
                              "topup_median_rm": 10, "harvest_topup_ratio": 1.6, "peak_month_topup_rm": 55,
                              "low_balance_days_90d": 3, "days_since_last_topup": 6}, TOPUPS_ACTIVE),
    "02-no-smartphone": ({"smartphone": 0, "phone_use_frequency": 3, "phone_activity_breadth": 0,
                          "data_topup_frequency": 0, "mobile_money_account": 0, "digital_payment": 0}, []),
    "03-light-user": ({"smartphone": 1, "phone_use_frequency": 3, "phone_activity_breadth": 1,
                       "data_topup_frequency": 1, "mobile_money_account": 0, "digital_payment": 0,
                       "sim_tenure_months": 14, "topup_value_rm_month": 5, "topups_per_month": 0.75,
                       "topup_median_rm": 5, "harvest_topup_ratio": 2.8, "peak_month_topup_rm": 15,
                       "low_balance_days_90d": 41, "days_since_last_topup": 27}, TOPUPS_LIGHT),
    "04-survey-only": ({"smartphone": 1, "phone_use_frequency": 4, "phone_activity_breadth": 4,
                        "data_topup_frequency": 2, "mobile_money_account": 0, "digital_payment": 1}, []),
    "05-answers-in-words": ({"smartphone": "Smartphone", "phone_use_frequency": "Daily", "phone_activity_breadth": 3,
                             "data_topup_frequency": "Weekly", "mobile_money_account": "Has an account",
                             "digital_payment": "Made or received", "sim_tenure_months": 60,
                             "topup_value_rm_month": "RM 20", "topups_per_month": 2, "topup_median_rm": 10,
                             "harvest_topup_ratio": 1.2, "peak_month_topup_rm": 35, "low_balance_days_90d": 8,
                             "days_since_last_topup": 12}, []),
    "06-mistakes-refused": ({"smartphone": 2, "phone_use_frequency": "Sometimes", "phone_activity_breadth": 3.5,
                             "data_topup_frequency": None, "mobile_money_account": 0, "digital_payment": 1,
                             "low_balance_days_90d": 120}, []),
    "07-contradicting-answers": ({"smartphone": 0, "phone_use_frequency": 4, "phone_activity_breadth": 3,
                                  "data_topup_frequency": 2, "mobile_money_account": 1, "digital_payment": 1}, []),
    "08-no-consent": ({"smartphone": 1, "phone_use_frequency": 4, "phone_activity_breadth": 4,
                       "data_topup_frequency": 2, "mobile_money_account": 1, "digital_payment": 1}, [], "No"),
}


def filled(values: dict, months: list, consent: str = "Yes") -> bytes:
    wb = load_workbook(io.BytesIO(phone_template()))
    who = wb["Applicant"]   # name and Farmer ID left blank so a sheet fits any test applicant (30 Nov)
    for row in who.iter_rows(min_row=2):
        row[1].value = {"Officer": "UAT test", "Date": "2026-12-01", CONSENT_ROW: consent}.get(row[0].value, row[1].value)
    ws = wb["Factors"]
    label_to_f = {lab: f for f, (lab, _) in PHONE_LABELS.items()}
    for row in ws.iter_rows(min_row=2):
        row[2].value = values.get(label_to_f[row[0].value])
    tu = wb["Top-ups"]
    for m in months:
        tu.append([m[0], m[1], m[2], m[3] if len(m) > 3 else None])
    wb["Notes"].append(["Test data", "MADE UP for testing the upload; describes no real person."])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "00-blank-phone-sheet.xlsx").write_bytes(phone_template())
    for name, (values, months, *consent) in SHEETS.items():
        data = filled(values, months, *consent)
        (OUT / f"{name}.xlsx").write_bytes(data)
        try:
            r = parse_phone_sheet(data)
            print(f"{name}: read; {len(r['months'])} months; warnings: {r['warnings'] or 'none'}")
        except PhoneSheetError as exc:
            print(f"{name}: refused: {exc.problems}")
