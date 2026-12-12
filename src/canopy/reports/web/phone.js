/* Phone answers (Part 2 of a case), and the What if page under How it's built (2026-11-06), where a lender changes
 * one block's satellite reading or phone answers and sees where it would rank. Nothing there changes the Portfolio.
 * Since 2026-11-05 every block has a simulated applicant with six answers
 * (notebooks/mobile_applicants.py), and the Portfolio decision uses them.
 * This page lets the lender change one applicant's answers and see the
 * decision move (2026-10-30).
 * SIMULATED. No farmer's phone data exists. Each answer's weight comes from
 * notebooks/mobile_weights.py: the fusion model the capacity study fits on
 * the CNN's hold-out, at an assumed strength from other countries' studies.
 * Credit analogy: the satellite score is the champion score; the phone
 * answers are an overlay that adds or takes off points from it; the block is
 * then re-ranked and the Portfolio's decline rule applies unchanged. */

/* Findex 2024 questions (con9, con12, con30a-h, con28, account_mob,
 * anydigpayment), coded as in canopy.mobile.phone_features. */
const PHONE_Q = [
  {f:"smartphone",             q:"Phone",                 opts:["No smartphone", "Smartphone"]},
  {f:"phone_use_frequency",    q:"Uses the phone",        opts:["Never", "< Monthly", "Monthly", "Weekly", "Daily"]},
  {f:"phone_activity_breadth", q:"Things done on it",     opts:["0","1","2","3","4","5","6","7","8"],
   help:"Out of eight: voice messages, photos, social media, news, learning, earning money, government services, job search."},
  {f:"data_topup_frequency",   q:"Buys mobile data",      opts:["Never", "< Monthly", "Monthly", "Weekly", "Daily"]},
  {f:"mobile_money_account",   q:"Mobile money",          opts:["No", "Has an account"]},
  {f:"digital_payment",        q:"Digital payments",      opts:["None", "Made or received"], help:"In the past year."},
];
const PHONE_PRESETS = {
  common: {t:"Most common", a:{smartphone:1, phone_use_frequency:4, phone_activity_breadth:5, data_topup_frequency:2, mobile_money_account:0, digital_payment:1}},
  low:    {t:"Least connected", a:{smartphone:0, phone_use_frequency:0, phone_activity_breadth:0, data_topup_frequency:0, mobile_money_account:0, digital_payment:0}},
  high:   {t:"Most connected", a:{smartphone:1, phone_use_frequency:4, phone_activity_breadth:8, data_topup_frequency:4, mobile_money_account:1, digital_payment:1}},
};
/* Since 2026-11-07: eight prepaid features from the applicant's simulated last 12 months (canopy.mobile.telco).
 * Read-only: they come from the history, not from a question. */
const TELCO_Q = [
  {f:"sim_tenure_months",    q:"SIM in use for",        fmt:v => `${Math.round(v)} month${Math.round(v) === 1 ? "" : "s"}`},
  {f:"topup_value_rm_month", q:"Top-up spend a month", fmt:v => `RM${v.toFixed(0)}`},
  {f:"topups_per_month",     q:"Top-ups a month",      fmt:v => v.toFixed(1)},
  {f:"topup_median_rm",      q:"Usual top-up",          fmt:v => `RM${v.toFixed(2)}`},
  {f:"harvest_topup_ratio",  q:"Top-ups after harvest", fmt:v => `${v.toFixed(2)}× the months before`},
  {f:"peak_month_topup_rm",  q:"Highest month",         fmt:v => `RM${v.toFixed(0)}`},
  {f:"low_balance_days_90d", q:"Low-balance days, last 90", fmt:v => `${Math.round(v)}`},
  {f:"days_since_last_topup",q:"Since the last top-up", fmt:v => `${Math.round(v)} day${Math.round(v) === 1 ? "" : "s"}`},
];
const telcoOn = () => !!(phone.data && phone.data.telco);
const telcoT = (f, x) => { const t = phone.data.telco.transform[f]; return t === "log1p" ? Math.log1p(Math.max(0, x)) : t === "cap3" ? Math.min(x, 3) : x; };
const PHONE_LEVELS = [["low", "Weak"], ["mid", "Middle"], ["high", "Strong"]];
/* Levels the simulation can reach (8 Nov: "strong" is out of reach with six coarse answers + prepaid history). */
const phoneLevels = () => PHONE_LEVELS.filter(([k]) => phone.data && phone.data.levels[k] && phone.data.levels[k].weight_sd);
/* No smartphone = no information (8 Nov, thin-file practice): such an applicant gets no phone push. */
const noPhoneData = ans => phone.data && phone.data.no_smartphone === "no_push" && Number(ans.smartphone) !== 1;
const phone = {data:null, block:null, ans:{...PHONE_PRESETS.common.a}, level:"mid", swap:null, case:null};
/* The applicants' answers were drawn at this assumed strength, so the Portfolio decision uses its weights. */
const PHONE_DECISION_LEVEL = "mid";
const applicant = name => phone.data && phone.data.applicants ? phone.data.applicants[name] || null : null;
/* Each answer's push on the log-odds, measured from the typical answer. */
function phonePartsFor(ans, level = PHONE_DECISION_LEVEL){
  const D = phone.data, w = D.levels[level].weight_sd, none = noPhoneData(ans);
  const survey = PHONE_Q.map(q => ({q, v: none ? 0 : D.score_sd * w[q.f] * (ans[q.f] - D.typical[q.f])}));
  /* A missing prepaid feature (no phone, or not set) counts as typical: no push. */
  const telco = telcoOn() ? TELCO_Q.map(q => ({q, v: none || ans[q.f] == null || w[q.f] == null ? 0 : D.score_sd * w[q.f] * (telcoT(q.f, ans[q.f]) - D.typical[q.f])})) : [];
  return survey.concat(telco);
}
const phoneShiftFor = (ans, level) => phonePartsFor(ans, level).reduce((s, x) => s + x.v, 0);
/* Where an applicant's phone data alone ranks among every applicant with phone data (UAT 30 Nov: a held-back farmer has
 * no satellite score for phone data to move, but the officer still wants to know what it says). share: the fraction of
 * applicants whose phone data points to more risk (small = among the riskiest). null when there is no phone data. */
function phoneOnlyRank(ans){
  if (!ans || noPhoneData(ans)) return null;
  if (!phone.shiftsAll) phone.shiftsAll = Object.values(phone.data.applicants || {}).filter(a => !noPhoneData(a)).map(a => phoneShiftFor(a));
  const all = phone.shiftsAll, me = phoneShiftFor(ans);
  if (!all.length) return null;
  const riskier = all.filter(v => v > me + 1e-12).length, safer = all.filter(v => v < me - 1e-12).length;
  return {share: Math.max(1, riskier + 1) / all.length, pct: Math.floor(safer / all.length * 100), shift: me};
}
/* Small pushes read as typical: under a tenth of the spread of satellite scores. */
const phoneTypical = v => Math.abs(v) < 0.1 * phone.data.score_sd;
/* How common each answer is among the current applicants: recomputed from the applicants on every load,
 * so it follows the lender's own book rather than a fixed survey. */
function applicantShares(){
  if (phone.sharesLive) return phone.sharesLive;
  const A = Object.values((phone.data && phone.data.applicants) || {}), out = {};
  PHONE_Q.forEach(q => { const has = A.filter(a => a[q.f] != null), c = {};
    has.forEach(a => c[a[q.f]] = (c[a[q.f]] || 0) + 1);
    out[q.f] = Object.fromEntries(Object.entries(c).map(([k, v]) => [k, v / has.length])); });
  return (phone.sharesLive = out);
}
const answerText = (q, ans) => q.fmt ? (ans[q.f] == null ? "No data" : q.fmt(ans[q.f])) : q.opts[ans[q.f]];

/* A block just inside the approved side, where a change can tip the decision. */
function defaultWhatIf(){
  const scored = state.portfolio.plots.filter(p => p.route === "auto").sort((a, b) => a.risk_rank - b.risk_rank);
  return scored[Math.min(nDeclined() + 2, scored.length - 1)].plot;
}
/* The pages under How it's built. */
const howTabs = (name, which) => `<nav class="how-tabs" aria-label="How it's built">
  <a href="#/how/${encodeURIComponent(name)}"${which === "pipeline" ? ' aria-current="page"' : ""}>Pipeline</a>
  <a href="#/how/${encodeURIComponent(name)}/whatif"${which === "whatif" ? ' aria-current="page"' : ""}>Scenario analysis</a></nav>`;
/* The parts of the satellite score that can be made typical one at a time: step 5 of the case file. */
const satParts = c => [...(c.contributions || [])].filter(s => !isConstant(c, s.feature))
  .sort((a, b) => Math.abs(b.logodds) - Math.abs(a.logodds)).slice(0, 8);

async function renderWhatIf(name){
  $app.innerHTML = `<p class="loading">Loading…</p>`;
  if (!phone.data) phone.data = await getJSON("/api/mobile");
  const P = state.portfolio, was = phone.block;
  const scored = P.plots.filter(p => p.route === "auto").sort((a, b) => a.risk_rank - b.risk_rank);
  const held = name && P.plots.find(p => p.plot === name && p.route !== "auto");
  phone.block = name && scored.some(p => p.plot === name) ? name : phone.block || defaultWhatIf();
  if (phone.block !== was){ phone.swap = null; if (applicant(phone.block)) phone.ans = {...applicant(phone.block)}; }
  phone.case = await getCase(phone.block);
  const parts = satParts(phone.case);
  /* 11 Dec: each Satellite option's tag says what choosing it does to the scenario. The scenario takes that part's push
   * away (drawPhone: L1 = L − logodds), so a part that raises risk as measured lowers it when set to typical. */

  $app.innerHTML = `
    ${howTabs(phone.block, "whatif")}
    <div class="intro">
      <h1>Scenario analysis <span class="mono">${esc(phone.block)}</span></h1>
    </div>
    ${held ? `<p class="callout">${esc(name)} is held back. Showing ${esc(phone.block)}.</p>` : ""}
    ${phoneOffBanner()}
    <p class="note">Phone answers and prepaid history here are <span class="tag sim">Simulated</span>: no real farmer's phone data exists.</p>
    <div class="split phone-split">
      <div class="wi-left">
      <section class="card phone-form">
        <label class="sub" for="ph-block">Block</label>
        <select id="ph-block" class="select">${scored.map(p => `<option value="${p.plot}"${p.plot === phone.block ? " selected" : ""}>${p.plot}, rank ${p.risk_rank}</option>`).join("")}</select>
        <p class="note"><a href="#/field/${esc(phone.block)}">Open case file</a></p>
      </section>
      <section class="card phone-form wi-sat">
        <h2>Satellite</h2>
        <div class="wi-opts" role="radiogroup" aria-label="Part of the satellite record to set to the median or average">
          <label><input type="radio" name="swap" value=""${phone.swap ? "" : " checked"}> <span>As measured</span></label>
          ${parts.map(s => `<label><input type="radio" name="swap" value="${esc(s.feature)}"${phone.swap === s.feature ? " checked" : ""}> <span>${esc(fname(s.feature))} at the ${s.feature.startsWith("radar_") ? "median" : "average"}</span> ${Math.abs(s.logodds) < 0.0005 ? "" : `<span class="tag ${s.logodds < 0 ? "up" : "down"}">${s.logodds < 0 ? "Raises risk" : "Lowers risk"}</span>`}</label>`).join("")}
        </div>
      </section>
      <section class="card phone-form">
        <h2>Mobile <span class="tag sim">simulated</span></h2>
        <div class="seg ph-presets" role="group" aria-label="Fill in answers">
          ${applicant(phone.block) ? `<button type="button" class="chip" data-preset="applicant">This applicant</button>` : ""}
          ${Object.entries(PHONE_PRESETS).map(([k, v]) => `<button type="button" class="chip" data-preset="${k}">${v.t}</button>`).join("")}
        </div>
        <div id="ph-qs"></div>
        <p class="note">% = share of current applicants with this answer.</p>
        <div id="ph-telco"></div>
      </section>
      </div>
      <section class="card phone-result">
        <h2>Result</h2>
        <div id="ph-out"></div>
        <div class="ph-level">
          <span class="sub">Mobile signal strength</span>
          <div class="seg" role="group" aria-label="Assumed strength of phone data">
            ${phoneLevels().map(([k, t]) => `<button type="button" class="segb" data-level="${k}">${t}</button>`).join("")}
          </div>
          <p class="note">How well phone data alone tells bad seasons apart, as set for the simulation. AUC: Weak 0.60, Middle 0.68 (0.5 is a coin toss, 1 is perfect).</p>
        </div>
      </section>
    </div>
    <section class="card">
      <h2>AUC gain from mobile data</h2>
      <div class="figures ph-gain" id="ph-gain"></div>
      <details class="more"><summary>Method</summary>
        <ol class="steps-mini">
          <li><b>Satellite score</b> from the block's radar history.</li>
          <li><b>Mobile adjustment:</b> each input's distance from the average applicant's value × its logistic-regression weight. No smartphone: no adjustment.</li>
          <li><b>Final score</b> = satellite score + adjustment; blocks are re-ranked and the decline rule applied.</li>
          <li><b>Phone data (simulated).</b> Six survey answers drawn in Global Findex 2024 shares for rural, low-income Malaysian adults; twelve months of prepaid top-ups following a telco's airtime-loan records (Kaggle, 2016), scaled to Malaysian prepaid spending (CelcomDigi, 2024).</li>
          <li><b>Link to the record.</b> Each simulated farmer's hidden reliability shapes both their seasons and their phone use, set so phone data alone reaches AUC ${(phone.data.applicant_draw || {}).phone_only_auc_target ?? "0.68"}, as in other countries' studies. SIMs in someone else's name (about 17%) have no link.</li>
          <li><b>Farmers (simulated).</b> One farmer per block, with a made-up name and age that never feed the score; about 5% took the block over from someone else. Villages are the real places nearest each block (GeoNames, CC BY 4.0). In reality several farmers can share a block and its satellite record; tying a person to their own fields needs land records.</li>
        </ol>
      </details>
    </section>`;

  document.getElementById("ph-block").addEventListener("change", e => { location.hash = `#/how/${encodeURIComponent(e.target.value)}/whatif`; });
  document.querySelectorAll('input[name="swap"]').forEach(r => r.addEventListener("change", () => { phone.swap = r.value || null; drawPhone(); }));
  document.querySelectorAll("[data-preset]").forEach(b => b.addEventListener("click", () => {
    phone.ans = {...(b.dataset.preset === "applicant" ? applicant(phone.block) : PHONE_PRESETS[b.dataset.preset].a)}; drawPhoneQs(); drawPhone();
  }));
  document.querySelectorAll("[data-level]").forEach(b => b.addEventListener("click", () => { phone.level = b.dataset.level; drawPhone(); }));
  drawPhoneQs();
  drawPhone();
}

function drawPhoneTelco(){
  const el = document.getElementById("ph-telco");
  if (!el || !telcoOn()) return;
  const set = TELCO_Q.some(q => phone.ans[q.f] != null);
  el.innerHTML = `<h3 class="draw-h3">Prepaid history, last 12 months <span class="tag sim">simulated</span></h3>
    ${set ? `<dl class="ph-telco">${TELCO_Q.map(q => `<dt>${q.q}</dt><dd>${esc(answerText(q, phone.ans))}</dd>`).join("")}</dl>`
      : `<p class="sub">Average values. Select "This applicant" for their history.</p>`}`;
}

function drawPhoneQs(){
  drawPhoneTelco();
  const S = applicantShares();
  document.getElementById("ph-qs").innerHTML = PHONE_Q.map(q => `
    <div class="ph-q"><span class="ph-qn">${q.q}</span>
      <div class="ph-opts${q.opts.length > 5 ? " many" : ""}" role="group" aria-label="${q.q}">
        ${q.opts.map((t, k) => `<button type="button" class="ph-opt" data-f="${q.f}" data-k="${k}" aria-pressed="${phone.ans[q.f] === k}">
          <span>${t}</span><span class="ph-sh">${Math.round((S[q.f][k] || 0) * 100)}%</span></button>`).join("")}
      </div>${q.help ? `<span class="note">${q.help}</span>` : ""}</div>`).join("");
  document.querySelectorAll(".ph-opt").forEach(b => b.addEventListener("click", () => {
    phone.ans[b.dataset.f] = +b.dataset.k;
    document.querySelectorAll(`.ph-opt[data-f="${b.dataset.f}"]`).forEach(x => x.setAttribute("aria-pressed", String(x === b)));
    drawPhone();
  }));
}

const phoneParts = () => phonePartsFor(phone.ans, phone.level);
/* Another block's score as the Portfolio sees it: with its own applicant's answers when phone data is on, at the
 * strength the Portfolio uses (pre-UAT 25 Nov: the scenario's strength toggle also moved the CURRENT rank). */
function otherL(p){
  const a = phoneOn() && applicant(p.plot);
  return logit(p.p_distress) + (a ? phoneShiftFor(a, PHONE_DECISION_LEVEL) : 0);
}

function drawPhone(){
  const P = state.portfolio, D = phone.data, n = P.n_scored, nd = nDeclined();
  const scored = P.plots.filter(p => p.route === "auto");
  const b = scored.find(p => p.plot === phone.block);
  const parts = phoneParts(), shift = parts.reduce((s, x) => s + x.v, 0);
  const swap = phone.swap && phone.case ? (phone.case.contributions || []).find(x => x.feature === phone.swap) : null;
  /* CURRENT is the case as the Portfolio has it; the SCENARIO changes only this farmer's answers (and the strength, if
   * picked), and uses no phone data under the Satellite only policy */
  const own = phoneOn() && applicant(b.plot) ? phoneShiftFor(applicant(b.plot), PHONE_DECISION_LEVEL) : 0;
  const L0 = logit(b.p_distress) + own, L1 = logit(b.p_distress) - (swap ? swap.logodds : 0) + (phoneOn() ? shift : 0);
  const rankOf = L => 1 + scored.filter(p => p.plot !== b.plot && otherL(p) > L).length;
  const rank0 = rankOf(L0), rank1 = rankOf(L1);
  const dec = r => r <= nd ? "decline" : "approve";
  const moved = rank0 - rank1;
  document.querySelectorAll("[data-level]").forEach(x => x.setAttribute("aria-pressed", String(x.dataset.level === phone.level)));

  const box = (q, r, extra) => `<div class="answer"><span class="q">${q}</span>
    <span class="a">Rank ${r} <span class="sub">of ${n}</span></span>
    <span class="d">${band(r, n).t} ${decisionPill(dec(r))}</span>${extra || ""}</div>`;
  const change = moved === 0 ? "No change in rank"
    : `${Math.abs(moved)} place${Math.abs(moved) === 1 ? "" : "s"} ${moved > 0 ? "riskier" : "safer"}`;
  const flipped = dec(rank1) !== dec(rank0);
  const maxV = Math.max(...parts.map(x => Math.abs(x.v)), 1e-9);

  document.getElementById("ph-out").innerHTML = `
    <div class="answers ph-two">
      ${box("Current", rank0)}
      ${box("Scenario", rank1, `<span class="d ${flipped ? "ph-flip" : ""}">${flipped ? "Decision changes. " : ""}${change}</span>`)}
    </div>
    <div id="ph-strip"></div>
    <h3 class="draw-h3">Drivers</h3>
    ${swap ? `<p class="sub">Satellite: ${esc(fname(swap.feature))} set to the ${swap.feature.startsWith("radar_") ? "median" : "average"}</p>` : ""}
    <div class="ph-parts">${parts.map(({q, v}) => `
      <span class="ph-pn">${q.q}: <b>${answerText(q, phone.ans)}</b></span>
      ${Math.abs(v) < 0.01 ? `<span class="sub">Little effect</span><span class="ph-bar ph-none"></span>`
        : `<span>${`<span class="tag ${v > 0 ? "up" : "down"}">${v > 0 ? "Raises risk" : "Lowers risk"}</span>`}</span>
           <span class="ph-bar"><i style="width:${Math.abs(v) / maxV * 100}%;background:var(${v > 0 ? "--up" : "--down"})"></i></span>`}`).join("")}
    </div>
    <p class="note">Decline rule: riskiest ${Math.round((1 - state.approval) * 100)}% (${nd} blocks)</p>`;
  drawPhoneStrip(scored.filter(p => p.plot !== b.plot), L0, L1, nd);
  drawPhoneGain();
}

/* Every scored block as a tick on one risk line (riskiest left, as on the
 * Portfolio bar), the decline cut-off, and this block before and after. */
function drawPhoneStrip(scored, L0, L1, nd){
  const Ls = [...scored.map(otherL), L0].sort((a, b) => b - a);
  const hi = Math.max(Ls[0], L0, L1), lo = Math.min(Ls[Ls.length - 1], L0, L1);
  const W = 520, H = 78, l = 6, r = 6, x = v => l + (hi - v) / (hi - lo) * (W - l - r);
  const cut = nd > 0 ? (Ls[nd - 1] + Ls[Math.min(nd, Ls.length - 1)]) / 2 : null;
  let s = `<svg class="chart" viewBox="0 0 ${W} ${H}" role="img" aria-label="Risk line: this block moves from today's score to the score with these changes">`;
  if (cut != null) s += `<rect x="${l}" y="18" width="${x(cut) - l}" height="26" fill="var(--bad)" opacity=".12"/>
    <line x1="${x(cut)}" x2="${x(cut)}" y1="14" y2="48" stroke="var(--ink)" stroke-width="1"/>
    <text x="${x(cut) - 4}" y="12" text-anchor="end">declined</text><text x="${x(cut) + 4}" y="12">approved</text>`;
  Ls.forEach(v => s += `<line x1="${x(v)}" x2="${x(v)}" y1="24" y2="38" stroke="var(--muted)" stroke-width="1"/>`);
  const a = x(L0), b = x(L1);
  if (Math.abs(b - a) > 10) s += `<line x1="${a}" x2="${b + (b > a ? -9 : 9)}" y1="31" y2="31" stroke="var(--ink)" stroke-width="2"/>
    <path d="M${b + (b > a ? -9 : 9)},26 L${b + (b > a ? -3 : 3)},31 L${b + (b > a ? -9 : 9)},36 Z" fill="var(--ink)"/>`;
  s += `<circle cx="${a}" cy="31" r="6" fill="var(--surface)" stroke="var(--ink)" stroke-width="2"/>
    <circle cx="${b}" cy="31" r="6" fill="var(--accent)" stroke="var(--surface)" stroke-width="2"/>
    <text x="${l}" y="${H - 6}">riskiest</text><text x="${W - r}" y="${H - 6}" text-anchor="end">safest</text>
    <text x="${W / 2}" y="${H - 6}" text-anchor="middle">○ current, ● scenario</text></svg>`;
  document.getElementById("ph-strip").innerHTML = s;
}

function drawPhoneGain(){
  const D = phone.data, base = D.cnn_auc, yrs = Object.keys(base);
  document.getElementById("ph-gain").innerHTML = phoneLevels().map(([k, t]) => {
    const g = D.levels[k].gain, lo = Math.min(...yrs.map(y => g[y])), hi = Math.max(...yrs.map(y => g[y]));
    return `<div class="fig${k === phone.level ? " ph-on" : ""}"><span class="v">+${lo.toFixed(2)}${hi.toFixed(2) !== lo.toFixed(2) ? `–${hi.toFixed(2)}` : ""}</span>
      <span class="l">${t} mobile signal</span></div>`;
  }).join("") + `<div class="fig"><span class="v">${Math.min(...yrs.map(y => base[y])).toFixed(2)}–${Math.max(...yrs.map(y => base[y])).toFixed(2)}</span><span class="l">Satellite only (AUC)</span></div>`;
}
