# Phone sheets for testing the new-applicant upload

Made up for testing (`notebooks/uat_phone_sheets.py`). They describe no real person.

To use one: open a new applicant's page (Portfolio → **+ New applicant**), go to step 2 **Phone record**, choose
**Upload phone sheet** and pick a file. Every sheet has the layout of the blank sheet the page hands out. A phone
record downloaded from an existing case (Step 2 → Full record) has the same layout and can be uploaded too.

| File | What it is | What the page should do |
|---|---|---|
| `00-blank-phone-sheet.xlsx` | The blank sheet, as handed out | Refuse it: "Missing survey answers: …" (all six) |
| `01-smartphone-active.xlsx` | Smartphone, daily use, mobile money, 8 years on the same SIM, steady top-ups | Read it, no warnings; 12 months of top-ups; the phone part lowers risk |
| `02-no-smartphone.xlsx` | Basic phone, no prepaid history | Read it, warning "No prepaid history"; **No smartphone: satellite score only** |
| `03-light-user.xlsx` | Smartphone, little use, small irregular top-ups, many low-balance days | Read it, no warnings; the phone part raises risk |
| `04-survey-only.xlsx` | The six survey answers, prepaid rows blank | Read it, warning "No prepaid history: those factors count as typical" |
| `05-answers-in-words.xlsx` | Answers typed as words ("Daily", "Has an account", "RM 20") | Read it as numbers, no warnings |
| `06-mistakes-refused.xlsx` | Out-of-range and unreadable answers, one survey answer missing | Refuse it and name every problem, row by row; the earlier record stays |
| `07-contradicting-answers.xlsx` | No smartphone, but smartphone-only answers filled in | Read it with a warning that the answers are kept and do not change the score |
| `08-no-consent.xlsx` | Applicant page says consent: No | Refuse it: "The sheet says the applicant did not give written consent, so it can't be used." |

The six survey answers are required; prepaid history is optional (a blank counts as typical, no push). The Top-ups
sheet is optional and only shown on the page.

Every filled sheet has the **Applicant** page the dashboard's blank sheet carries (since 30 Nov): officer, date and
consent filled in, name and Farmer ID left blank so a sheet fits any test applicant.
