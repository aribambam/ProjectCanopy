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
  {f:"topup_value_rm_month", q:"Reloads a month",       fmt:v => `RM${v.toFixed(0)}`},
  {f:"topups_per_month",     q:"Reloads, count a month", fmt:v => v.toFixed(1)},
  {f:"topup_median_rm",      q:"Usual reload",          fmt:v => `RM${v.toFixed(2)}`},
  {f:"harvest_topup_ratio",  q:"Reloads after harvest", fmt:v => `${v.toFixed(2)}× the months before`},
  {f:"peak_month_topup_rm",  q:"Highest month",         fmt:v => `RM${v.toFixed(0)}`},
  {f:"low_balance_days_90d", q:"Low-balance days, last 90", fmt:v => `${Math.round(v)}`},
  {f:"days_since_last_topup",q:"Since the last reload", fmt:v => `${Math.round(v)} day${Math.round(v) === 1 ? "" : "s"}`},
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
/* Small pushes read as typical: under a tenth of the spread of satellite scores. */
const phoneTypical = v => Math.abs(v) < 0.1 * phone.data.score_sd;
const answerText = (q, ans) => q.fmt ? (ans[q.f] == null ? "No data" : q.fmt(ans[q.f])) : q.opts[ans[q.f]];

/* A block just inside the approved side, where a change can tip the decision. */
function defaultWhatIf(){
  const scored = state.portfolio.plots.filter(p => p.route === "auto").sort((a, b) => a.risk_rank - b.risk_rank);
  return scored[Math.min(nDeclined() + 2, scored.length - 1)].plot;
}
/* The pages under How it's built. */
const howTabs = (name, which) => `<nav class="how-tabs" aria-label="How it's built">
  <a href="#/how/${encodeURIComponent(name)}"${which === "pipeline" ? ' aria-current="page"' : ""}>The pipeline</a>
  <a href="#/how/${encodeURIComponent(name)}/whatif"${which === "whatif" ? ' aria-current="page"' : ""}>What if…</a>
  <span class="tag sim">Experimental</span></nav>`;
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

  $app.innerHTML = `
    ${howTabs(phone.block, "whatif")}
    <div class="intro">
      <h1>What if… <span class="mono">${esc(phone.block)}</span></h1>
      <p>Change this block's satellite reading or its phone answers and see where it would rank. Nothing here changes the Portfolio.</p>
    </div>
    <p class="ph-banner"><b>Experimental.</b> Phone answers are simulated: no farmer's phone data has been measured.</p>
    ${held ? `<p class="callout">Block <span class="mono">${esc(name)}</span> is held back for a person, so it has no score to change. Showing <span class="mono">${esc(phone.block)}</span> instead.</p>` : ""}
    <div class="split phone-split">
      <div class="wi-left">
      <section class="card phone-form">
        <label class="sub" for="ph-block">Block</label>
        <select id="ph-block" class="select">${scored.map(p => `<option value="${p.plot}"${p.plot === phone.block ? " selected" : ""}>${p.plot} · rank ${p.risk_rank}</option>`).join("")}</select>
        <p class="note"><a href="#/field/${esc(phone.block)}">Open this block's case file</a></p>
      </section>
      <section class="card phone-form wi-sat">
        <h2>Satellite <span class="sub">Part 1</span></h2>
        <p class="sub">Make one part of the radar record typical, as if this block had an ordinary reading there.</p>
        <div class="wi-opts" role="radiogroup" aria-label="Part of the satellite record to make typical">
          <label><input type="radio" name="swap" value=""${phone.swap ? "" : " checked"}> <span>As measured</span></label>
          ${parts.map(s => `<label><input type="radio" name="swap" value="${esc(s.feature)}"${phone.swap === s.feature ? " checked" : ""}> <span>${esc(fname(s.feature))} typical</span> <span class="tag ${s.logodds > 0 ? "up" : "down"}">${s.logodds > 0 ? "raises risk today" : "lowers risk today"}</span></label>`).join("")}
        </div>
        <p class="note">Real model output, the same test as the case file's step 5. One part at a time: the parts do not add up, so two changes cannot be combined from these figures.</p>
      </section>
      <section class="card phone-form">
        <h2>Phone answers <span class="sub">Part 2 · simulated</span></h2>
        <div class="seg ph-presets" role="group" aria-label="Fill in answers">
          ${applicant(phone.block) ? `<button type="button" class="chip" data-preset="applicant">This applicant</button>` : ""}
          ${Object.entries(PHONE_PRESETS).map(([k, v]) => `<button type="button" class="chip" data-preset="${k}">${v.t}</button>`).join("")}
        </div>
        <div id="ph-qs"></div>
        <p class="note">% = share of rural, low-income Malaysian adults giving that answer (Global Findex 2024).</p>
        <div id="ph-telco"></div>
      </section>
      </div>
      <section class="card phone-result">
        <h2>Result</h2>
        <div id="ph-out"></div>
        <div class="ph-level">
          <span class="sub">How strong is phone data? <i>(assumed)</i></span>
          <div class="seg" role="group" aria-label="Assumed strength of phone data">
            ${phoneLevels().map(([k, t]) => `<button type="button" class="segb" data-level="${k}">${t}</button>`).join("")}
          </div>
          <p class="note">Weak and middle match phone data's results in other countries' studies (AUC 0.60 and 0.68). Strong (0.76) is out of reach here: six survey answers and a prepaid history top out near 0.69. Other studies' tests on later time periods (0.59–0.64) point to the weak end. It has never been measured for Malaysian farmers.</p>
        </div>
      </section>
    </div>
    <section class="card">
      <h2>What phone data adds overall</h2>
      <p class="sub">How much better the score would rank bad seasons, simulated on the past block-seasons the product would score.</p>
      <div class="figures ph-gain" id="ph-gain"></div>
      <details class="more"><summary>How the two scores combine</summary>
        <ol class="steps-mini">
          <li><b>Satellite score.</b> The block is scored from its radar history, as on the Portfolio.</li>
          <li><b>Phone overlay.</b> Each answer, and each part of the prepaid history, is compared with the typical smartphone user's value. Each step away from it adds or takes off a fixed amount. More connected answers and steadier reloads lower risk, which is an assumption. No smartphone means no phone information: the satellite score decides alone, as for a thin credit file.</li>
          <li><b>One score.</b> Satellite score + overlay. A farmer with exactly typical (average) answers keeps the satellite rank; "Most common" is the likeliest set of answers, not the average, so it can move the rank.</li>
          <li><b>One decision.</b> The block is re-ranked against the others and the decline rule is applied. ${phoneOn() ? "Other blocks keep their own simulated applicants' answers." : "Phone data is switched off on the Portfolio, so other blocks count as typical."}</li>
        </ol>
        <p class="note">The weights come from a logistic regression fitted to the satellite score plus simulated phone data, made the same way as the applicants: each simulated farmer has a hidden reliability that shapes their seasons and their phone use. Answers follow real Findex answer patterns; the 12-month prepaid history is shaped on a real telco's records (notebooks/mobile_weights.py).</p>
      </details>
      <details class="more"><summary>What this does not show</summary>
        <ul class="steps-mini">
          <li>No farmer's phone data has been scored. The weights are what a model <i>would</i> learn if phone data worked as well as it does elsewhere.</li>
          <li>Other countries' studies predicted loan default, not missed seasons, and none were of farmers.</li>
          <li>The answer patterns are rural, low-income Malaysian adults, not padi farmers.</li>
          <li>17% of rural, low-income phone owners have a SIM in someone else's name, so the answers may describe another person.</li>
          <li>The simulation assumes the phone answers tell the model something the satellite score doesn't already. If they overlap, the real gain would be smaller.</li>
          <li>Less connected answers raise risk. In Findex those come more often from older and less-schooled adults, so an overlay like this would weigh more heavily on them.</li>
        </ul>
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
  el.innerHTML = `<h3 class="draw-h3">Prepaid history, last 12 months <span class="sub">simulated</span></h3>
    ${set ? `<dl class="ph-telco">${TELCO_Q.map(q => `<dt>${q.q}</dt><dd>${esc(answerText(q, phone.ans))}</dd>`).join("")}</dl>`
      : `<p class="sub">Typical: the presets set only the six answers. Choose "This applicant" for their history.</p>`}`;
}

function drawPhoneQs(){
  drawPhoneTelco();
  const S = phone.data.shares;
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
/* Another block's score as the Portfolio sees it: with its own applicant's answers when phone data is on. */
function otherL(p){
  const a = phoneOn() && applicant(p.plot);
  return logit(p.p_distress) + (a ? phoneShiftFor(a, phone.level) : 0);
}

function drawPhone(){
  const P = state.portfolio, D = phone.data, n = P.n_scored, nd = nDeclined();
  const scored = P.plots.filter(p => p.route === "auto");
  const b = scored.find(p => p.plot === phone.block);
  const parts = phoneParts(), shift = parts.reduce((s, x) => s + x.v, 0);
  const swap = phone.swap && phone.case ? (phone.case.contributions || []).find(x => x.feature === phone.swap) : null;
  const own = phoneOn() && applicant(b.plot) ? phoneShiftFor(applicant(b.plot), phone.level) : 0;
  const L0 = logit(b.p_distress) + own, L1 = logit(b.p_distress) - (swap ? swap.logodds : 0) + shift;
  const rankOf = L => 1 + scored.filter(p => p.plot !== b.plot && otherL(p) > L).length;
  const rank0 = rankOf(L0), rank1 = rankOf(L1);
  const dec = r => r <= nd ? "decline" : "approve";
  const moved = rank0 - rank1;
  document.querySelectorAll("[data-level]").forEach(x => x.setAttribute("aria-pressed", String(x.dataset.level === phone.level)));

  const box = (q, r, extra) => `<div class="answer"><span class="q">${q}</span>
    <span class="a">Rank ${r} <span class="sub">of ${n}</span></span>
    <span class="d">${band(r, n).t} · ${decisionPill(dec(r))}</span>${extra || ""}</div>`;
  const change = moved === 0 ? "No change in rank"
    : `${Math.abs(moved)} place${Math.abs(moved) === 1 ? "" : "s"} ${moved > 0 ? "riskier" : "safer"}`;
  const flipped = dec(rank1) !== dec(rank0);
  const maxV = Math.max(...parts.map(x => Math.abs(x.v)), 1e-9);

  document.getElementById("ph-out").innerHTML = `
    <div class="answers ph-two">
      ${box("Today", rank0, `<span class="d">${phoneOn() ? "Satellite + this applicant's answers" : "Satellite only"}</span>`)}
      ${box("With these changes", rank1, `<span class="d ${flipped ? "ph-flip" : ""}">${flipped ? "The decision would change. " : ""}${change}.</span>`)}
    </div>
    <div id="ph-strip"></div>
    <h3 class="draw-h3">What moved it</h3>
    <p class="sub">${swap ? `Satellite: ${esc(fname(swap.feature))} made typical ${swap.logodds > 0 ? "lowers" : "raises"} the satellite score.` : "Satellite: as measured."}</p>
    <div class="ph-parts">${parts.map(({q, v}) => `
      <span class="ph-pn">${q.q}: <b>${answerText(q, phone.ans)}</b></span>
      ${Math.abs(v) < 0.01 ? `<span class="sub">About typical</span><span class="ph-bar ph-none"></span>`
        : `<span>${`<span class="tag ${v > 0 ? "up" : "down"}">${v > 0 ? "Raises risk" : "Lowers risk"}</span>`}</span>
           <span class="ph-bar"><i style="width:${Math.abs(v) / maxV * 100}%;background:var(${v > 0 ? "--up" : "--down"})"></i></span>`}`).join("")}
    </div>
    <p class="note">Decline rule: the riskiest ${Math.round((1 - state.approval) * 100)}% (${nd} blocks), as set on the <a href="#/">Portfolio</a>. Other blocks keep ${phoneOn() ? "their own simulated answers" : "satellite-only scores"}.</p>`;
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
    <text x="${W / 2}" y="${H - 6}" text-anchor="middle">○ today · ● with these changes</text></svg>`;
  document.getElementById("ph-strip").innerHTML = s;
}

function drawPhoneGain(){
  const D = phone.data, base = D.cnn_auc, yrs = Object.keys(base);
  document.getElementById("ph-gain").innerHTML = phoneLevels().map(([k, t]) => {
    const g = D.levels[k].gain, lo = Math.min(...yrs.map(y => g[y])), hi = Math.max(...yrs.map(y => g[y]));
    return `<div class="fig${k === phone.level ? " ph-on" : ""}"><span class="v">+${lo.toFixed(2)}${hi.toFixed(2) !== lo.toFixed(2) ? `–${hi.toFixed(2)}` : ""}</span>
      <span class="l">${t} phone data</span></div>`;
  }).join("") + `<div class="fig"><span class="v">${Math.min(...yrs.map(y => base[y])).toFixed(2)}–${Math.max(...yrs.map(y => base[y])).toFixed(2)}</span><span class="l">Satellite alone (headline AUC)</span></div>`;
}
