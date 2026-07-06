# Farmer Mobile-Money Survey — instrument and calibration mapping

**Purpose.** This survey does one job for the project: it localizes the
Task 8 sensitivity study to Malaysia. Concretely, it provides
(1) **real marginal distributions** for the five synthetic mobile features
in `src/canopy/mobile/generator.py` (replacing the literature-guess
`TODO(user)` slots), (2) an **empirical anchor band** for the signal-strength
dial ρ, via the correlation between mobile behaviors and a real
credit-related outcome (formal-loan rejection), and (3) **primary
financial-exclusion statistics** about the target population, reportable
in the thesis as real data.

**What it is not.** Respondents are a calibration sample of the
*population*; they are NOT the 300 satellite plots and must never be
joined to them. The survey cannot prove mobile data predicts crop
distress — it narrows where on the Task 8 lift curve Malaysia plausibly
sits. Rejection ≠ default ≠ distress; the anchor is a *band*, not a point,
and every downstream artifact carries that caveat.

---

## Administration checklist (user)

- [ ] **Ethics clearance first.** File with the university research-ethics
  process before fielding. The design below is built to make that light:
  fully anonymous (no name, no IC, no phone number, no GPS), aggregate
  reporting only, voluntary, no sensitive-category questions.
- [ ] **Target n ≥ 50** (usable), ideally 80–100. The ρ-band bootstrap
  needs respondents who have *applied* for formal credit — aim for
  ≥ 25 applicants among respondents or the band will be wide (the
  pipeline handles this honestly, but wide bands make weak sentences).
- [ ] **Where**: MADA farmer gatherings, Pertubuhan Peladang meetings,
  supervisor contacts. Paper or Google Form — the data-entry CSV format
  below is the interface either way.
- [ ] **BM text is a draft** written for you to verify with a native
  check before printing — confirm register and any local terms
  (especially "e-dompet", "ceti", "Pertubuhan Peladang Kawasan").
- [ ] Read the consent script aloud (or print it at the top of the form).

**Consent script (print at top / read aloud):**

> EN: This is an anonymous 5-minute survey for a university research
> project on financial access for farmers. We do not record your name or
> any ID. You may skip any question or stop at any time. Results are
> reported only as group statistics.
>
> BM: Ini ialah kaji selidik tanpa nama selama 5 minit untuk projek
> penyelidikan universiti mengenai akses kewangan petani. Kami tidak
> merekod nama atau sebarang nombor pengenalan anda. Anda boleh melangkau
> mana-mana soalan atau berhenti pada bila-bila masa. Keputusan hanya
> dilaporkan sebagai statistik kumpulan.

---

## The instrument (16 questions, ~5 minutes)

### Section A — Background *(context & subgroup analysis)*

**A1. Age group / Umur:**
☐ below 30 / bawah 30 ☐ 30–44 ☐ 45–59 ☐ 60+

**A2. Farm size / Saiz tanah sawah (relong):**
☐ under 2 / bawah 2 ☐ 2–5 ☐ 6–10 ☐ more than 10 / lebih 10

**A3. Are you a MADA-area farmer? / Adakah anda pesawah kawasan MADA?**
☐ Yes / Ya ☐ No / Tidak

**A4. Do you use a smartphone? / Adakah anda menggunakan telefon pintar?**
☐ Yes / Ya ☐ No / Tidak *(if No → skip to Section D / jika Tidak → terus ke Bahagian D)*

### Section B — Mobile money habits *(maps to generator marginals)*

**B1. Do you use an e-wallet (Touch 'n Go eWallet, Boost, GrabPay,
ShopeePay, etc.)? / Adakah anda menggunakan e-dompet (Touch 'n Go
eWallet, Boost, GrabPay, ShopeePay, dll.)?**
☐ Yes / Ya ☐ No / Tidak *(if No → skip to B5 / jika Tidak → terus ke B5)*

**B2. In a typical month, how many times do you pay using an e-wallet? /
Dalam sebulan biasa, berapa kali anda membuat bayaran menggunakan
e-dompet?**
☐ 1–5 ☐ 6–10 ☐ 11–20 ☐ 21–40 ☐ more than 40 / lebih 40

**B3. How many times per month do you top up (phone credit or e-wallet)? /
Berapa kali sebulan anda menambah nilai (kredit telefon atau e-dompet)?**
☐ 0 ☐ 1 ☐ 2–3 ☐ 4–6 ☐ 7 or more / 7 atau lebih

**B4. When did you start using an e-wallet? / Bilakah anda mula
menggunakan e-dompet?**
☐ less than 6 months ago / kurang 6 bulan
☐ 6–12 months / 6–12 bulan
☐ 1–2 years / 1–2 tahun
☐ 2–5 years / 2–5 tahun
☐ more than 5 years / lebih 5 tahun

**B5. Is your monthly spending roughly the same from month to month, or
does it change a lot? / Adakah perbelanjaan bulanan anda lebih kurang
sama setiap bulan, atau banyak berubah?**
☐ very regular / sangat tetap
☐ mostly regular / kebanyakannya tetap
☐ half-half / separuh-separuh
☐ mostly irregular / kebanyakannya tidak tetap
☐ very irregular / sangat tidak tetap

**B6. How often do you make payments or money transfers late at night
(after 10 pm)? / Berapa kerap anda membuat bayaran atau pindahan wang
lewat malam (selepas 10 malam)?**
☐ never / tidak pernah ☐ rarely / jarang ☐ sometimes / kadang-kadang ☐ often / kerap

### Section C — Banking apps *(financial-inclusion statistics)*

**C1. Which banking apps are on your phone? (tick all) / Aplikasi
perbankan yang ada dalam telefon anda? (tanda semua)**
☐ Maybank (MAE) ☐ CIMB ☐ Agrobank ☐ Bank Islam ☐ TNG GO+
☐ other / lain-lain: ______ ☐ none / tiada

**C2. How often do you use online banking? / Berapa kerap anda
menggunakan perbankan dalam talian?**
☐ never / tidak pernah ☐ a few times a year / beberapa kali setahun
☐ monthly / setiap bulan ☐ weekly or more / setiap minggu atau lebih

### Section D — Borrowing *(the ρ anchor)*

**D1. Have you ever applied for a loan from a bank, Agrobank, a
cooperative, or a microfinance institution (e.g. AIM/TEKUN)? / Pernahkah
anda memohon pinjaman daripada bank, Agrobank, koperasi, atau institusi
mikrokredit (cth. AIM/TEKUN)?**
☐ Yes / Ya ☐ No / Tidak *(if No → D3 / jika Tidak → D3)*

**D2. What happened with your most recent application? / Apakah keputusan
permohonan terbaru anda?**
☐ approved / diluluskan ☐ rejected / ditolak ☐ still waiting / masih menunggu

**D3. (If never applied) What is the main reason? / (Jika tidak pernah
memohon) Apakah sebab utama?**
☐ never needed one / tidak pernah perlu
☐ paperwork too difficult / urusan dokumen terlalu sukar
☐ expected to be rejected / menjangka akan ditolak
☐ religious/interest concerns / kebimbangan faedah (riba)
☐ other / lain-lain: ______

**D4. When you need money urgently, who do you usually turn to? (tick
all) / Apabila anda memerlukan wang segera, kepada siapa anda biasanya
merujuk? (tanda semua)**
☐ family/friends / keluarga/rakan ☐ bank/Agrobank ☐ cooperative / koperasi
☐ middleman or moneylender / orang tengah atau pemberi pinjam wang
☐ savings / simpanan sendiri ☐ other / lain-lain

---

## Data-entry format (the Task 10a interface)

One row per respondent in `data/survey/responses.csv` (real data —
**never committed**; `.gitignore` already excludes `/data/`). Fixture with
identical schema at `tests/fixtures/survey_fixture.csv`.

| column | values |
|---|---|
| `respondent_id` | r001, r002, … (assigned at entry, no link to identity) |
| `age_band` | `<30`, `30-44`, `45-59`, `60+` |
| `farm_size_band` | `<2`, `2-5`, `6-10`, `>10` |
| `mada` | `y` / `n` |
| `smartphone` | `y` / `n` |
| `ewallet_user` | `y` / `n` / `` (blank if A4=n) |
| `ewallet_txn_band` | `1-5`, `6-10`, `11-20`, `21-40`, `>40` |
| `topup_band` | `0`, `1`, `2-3`, `4-6`, `7+` |
| `tenure_band` | `<6m`, `6-12m`, `1-2y`, `2-5y`, `>5y` |
| `regularity_likert` | 1 (very regular) … 5 (very irregular) |
| `night_likert` | `never`, `rarely`, `sometimes`, `often` |
| `banking_apps` | semicolon list, e.g. `mae;agrobank`, or `none` |
| `onlinebank_freq` | `never`, `yearly`, `monthly`, `weekly` |
| `applied_loan` | `y` / `n` |
| `loan_outcome` | `approved`, `rejected`, `waiting`, `` (blank if D1=n) |
| `no_apply_reason` | `no_need`, `paperwork`, `expected_reject`, `riba`, `other`, `` |
| `urgent_sources` | semicolon list |

Skipped questions = blank cell. Blanks are legal everywhere; Task 10a
must handle them.

## Calibration mapping (question → generator parameter)

| Generator feature | Question | Fit |
|---|---|---|
| `ewallet_txn_per_month` | B1+B2 | lognormal MLE on bin midpoints (3, 8, 15.5, 30.5, 55) over users; non-user share reported separately (zero-inflation stat, not folded into the marginal) |
| `topup_frequency_per_month` | B3 | negative binomial, moment-matched on midpoints (0, 1, 2.5, 5, 8.5) |
| `mobile_money_tenure_months` | B4 | empirical quantiles on midpoints (3, 9, 18, 42, 72) replace the uniform(6, 60) |
| `txn_regularity_score` | B5 | beta, method of moments on (5 − likert)/4 ∈ {1, .75, .5, .25, 0} |
| `night_usage_fraction` | B6 | beta, method of moments on anchor fractions never=0.02, rarely=0.08, sometimes=0.20, often=0.40 (**anchors are declared assumptions** — document as such) |

**ρ anchor (Task 10a `estimate_rho_band`):** among respondents with
`applied_loan = y` and `loan_outcome ∈ {approved, rejected}`, compute the
point-biserial correlation of each mapped mobile feature against
`rejected`; pool (mean of |r| across the five features); bootstrap
(1,000 resamples) → 90% CI = the band shaded on the Task 8 lift curve.
Report `n_applied`; if `n_applied < 25`, widen the band to
[0, upper CI] and say so in every artifact. The band's caveat sentence,
verbatim, everywhere it appears: *"Anchor derived from loan-rejection
correlation in a survey sample; rejection is not default, and default is
not crop distress — the band locates a plausible region, not a measured
signal strength."*

**Bonus statistics (real primary data, thesis motivation chapter):**
banking-app penetration (C1), online-banking frequency (C2), rejection
rate among applicants (D1–D2), discouraged-borrower share
(D3 = `expected_reject`), informal-credit reliance (D4).
