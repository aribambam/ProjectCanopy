/* "Phone data": one block's satellite score plus the farmer's phone answers,
 * turned into one decision (2026-10-30).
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
const PHONE_LEVELS = [["low", "Weak"], ["mid", "Middle"], ["high", "Strong"]];
const phone = {data:null, block:null, ans:{...PHONE_PRESETS.common.a}, level:"mid"};

async function renderPhone(name){
  $app.innerHTML = `<p class="loading">Loading phone data…</p>`;
  if (!phone.data) phone.data = await getJSON("/api/mobile");
  const P = state.portfolio;
  const scored = P.plots.filter(p => p.route === "auto").sort((a, b) => a.risk_rank - b.risk_rank);
  const held = name && P.plots.find(p => p.plot === name && p.route !== "auto");
  if (name && scored.some(p => p.plot === name)) phone.block = name;
  // Default: a block just inside the approved side, where phone answers can tip the decision.
  if (!phone.block) phone.block = scored[Math.min(nDeclined() + 2, scored.length - 1)].plot;

  $app.innerHTML = `
    <div class="intro">
      <span class="kicker">Phone data · what-if</span>
      <h1>What would phone answers change?</h1>
      <p>Pick a block, enter the farmer's phone answers, and see what the simulated weights would do to its rank.</p>
    </div>
    <p class="ph-banner"><b>Simulated, not for lending decisions.</b> No farmer's phone data has been measured. The weights show what a model would learn if phone data worked as it does in other countries.</p>
    ${held ? `<p class="callout">Block <span class="mono">${esc(name)}</span> is held back for a person, so it has no satellite score to add to. Showing <span class="mono">${esc(phone.block)}</span> instead.</p>` : ""}
    <div class="analogy-box">
      <b>In credit-scoring terms</b>
      <span>The satellite score is the main score. The phone answers are an <b>overlay</b>: each one adds or takes off points. The block is then re-ranked, and the same decline rule as the Portfolio applies.</span>
    </div>
    <div class="split phone-split">
      <section class="card phone-form">
        <h2>Applicant</h2>
        <label class="sub" for="ph-block">Block</label>
        <select id="ph-block" class="select">${scored.map(p => `<option value="${p.plot}"${p.plot === phone.block ? " selected" : ""}>${p.plot} · rank ${p.risk_rank}</option>`).join("")}</select>
        <div class="seg ph-presets" role="group" aria-label="Fill in answers">
          ${Object.entries(PHONE_PRESETS).map(([k, v]) => `<button type="button" class="chip" data-preset="${k}">${v.t}</button>`).join("")}
        </div>
        <div id="ph-qs"></div>
        <p class="note">% = share of rural, low-income Malaysian adults giving that answer (Global Findex 2024).</p>
      </section>
      <section class="card phone-result">
        <h2>Result</h2>
        <div id="ph-out"></div>
        <div class="ph-level">
          <span class="sub">How strong is phone data? <i>(assumed)</i></span>
          <div class="seg" role="group" aria-label="Assumed strength of phone data">
            ${PHONE_LEVELS.map(([k, t]) => `<button type="button" class="segb" data-level="${k}">${t}</button>`).join("")}
          </div>
          <p class="note">Weak, middle and strong match phone data's results in other countries' studies (AUC 0.60, 0.68, 0.76). Their tests on later time periods (0.59–0.64) point to the weak end. It has never been measured for Malaysian farmers.</p>
        </div>
      </section>
    </div>
    <section class="card">
      <h2>What phone data adds overall</h2>
      <p class="sub">How much better the score would rank bad seasons, simulated on the past block-seasons the product would score.</p>
      <div class="figures ph-gain" id="ph-gain"></div>
      <details class="more"><summary>How the two scores combine</summary>
        <ol class="steps-mini">
          <li><b>Satellite score.</b> The CNN scores the block from its radar history, as on the Portfolio.</li>
          <li><b>Phone overlay.</b> Each answer is compared with the typical answer. Each step away from it adds or takes off a fixed amount. More connected answers lower risk, which is an assumption.</li>
          <li><b>One score.</b> Satellite score + overlay. A farmer with typical answers keeps the satellite rank.</li>
          <li><b>One decision.</b> The block is re-ranked against the others and the decline rule is applied. Other blocks have no phone answers, so they count as typical.</li>
        </ol>
        <p class="note">The weights come from a logistic regression fitted to the satellite score plus simulated phone answers, drawn from real Findex answer patterns. This is the same fusion as the capacity study (notebooks/mobile_weights.py).</p>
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

  document.getElementById("ph-block").addEventListener("change", e => { phone.block = e.target.value; history.replaceState(null, "", "#/phone/" + phone.block); drawPhone(); });
  document.querySelectorAll("[data-preset]").forEach(b => b.addEventListener("click", () => { phone.ans = {...PHONE_PRESETS[b.dataset.preset].a}; drawPhoneQs(); drawPhone(); }));
  document.querySelectorAll("[data-level]").forEach(b => b.addEventListener("click", () => { phone.level = b.dataset.level; drawPhone(); }));
  drawPhoneQs();
  drawPhone();
}

function drawPhoneQs(){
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

/* Each answer's push on the block's log-odds, from the typical answer. */
function phoneParts(){
  const D = phone.data, w = D.levels[phone.level].weight_sd;
  return PHONE_Q.map(q => ({q, v: D.score_sd * w[q.f] * (phone.ans[q.f] - D.typical[q.f])}));
}

function drawPhone(){
  const P = state.portfolio, D = phone.data, n = P.n_scored, nd = nDeclined();
  const scored = P.plots.filter(p => p.route === "auto");
  const b = scored.find(p => p.plot === phone.block);
  const parts = phoneParts(), shift = parts.reduce((s, x) => s + x.v, 0);
  const L0 = logit(b.p_distress), L1 = L0 + shift;
  const rank1 = 1 + scored.filter(p => p.plot !== b.plot && logit(p.p_distress) > L1).length;
  const dec = r => r <= nd ? "decline" : "approve";
  const moved = b.risk_rank - rank1;
  document.querySelectorAll("[data-level]").forEach(x => x.setAttribute("aria-pressed", String(x.dataset.level === phone.level)));

  const box = (q, r, extra) => `<div class="answer"><span class="q">${q}</span>
    <span class="a">Rank ${r} <span class="sub">of ${n}</span></span>
    <span class="d">${band(r, n).t} · ${decisionPill(dec(r))}</span>${extra || ""}</div>`;
  const change = moved === 0 ? "No change in rank"
    : `${Math.abs(moved)} place${Math.abs(moved) === 1 ? "" : "s"} ${moved > 0 ? "safer" : "riskier"}`;
  const flipped = dec(rank1) !== dec(b.risk_rank);
  const maxV = Math.max(...parts.map(x => Math.abs(x.v)), 1e-9);

  document.getElementById("ph-out").innerHTML = `
    <div class="answers ph-two">
      ${box("Satellite only", b.risk_rank)}
      ${box("With phone (simulated)", rank1, `<span class="d ${flipped ? "ph-flip" : ""}">${flipped ? "The simulated weights would change the decision. " : ""}${change}.</span>`)}
    </div>
    <div id="ph-strip"></div>
    <h3 class="draw-h3">What moved it</h3>
    <div class="ph-parts">${parts.map(({q, v}) => `
      <span class="ph-pn">${q.q}: <b>${q.opts[phone.ans[q.f]]}</b></span>
      ${Math.abs(v) < 0.01 ? `<span class="sub">About typical</span><span class="ph-bar ph-none"></span>`
        : `<span>${`<span class="tag ${v > 0 ? "up" : "down"}">${v > 0 ? "Raises risk" : "Lowers risk"}</span>`}</span>
           <span class="ph-bar"><i style="width:${Math.abs(v) / maxV * 100}%;background:var(${v > 0 ? "--up" : "--down"})"></i></span>`}`).join("")}
    </div>
    <p class="note">Decline rule: the riskiest ${Math.round((1 - state.approval) * 100)}% (${nd} blocks), as set on the <a href="#/">Portfolio</a>. <a href="#/field/${b.plot}">Open the block's case file</a>.</p>`;
  drawPhoneStrip(scored, L0, L1, nd);
  drawPhoneGain();
}

/* Every scored block as a tick on one risk line (riskiest left, as on the
 * Portfolio bar), the decline cut-off, and this block before and after. */
function drawPhoneStrip(scored, L0, L1, nd){
  const Ls = scored.map(p => logit(p.p_distress)).sort((a, b) => b - a);
  const hi = Math.max(Ls[0], L0, L1), lo = Math.min(Ls[Ls.length - 1], L0, L1);
  const W = 520, H = 78, l = 6, r = 6, x = v => l + (hi - v) / (hi - lo) * (W - l - r);
  const cut = nd > 0 ? (Ls[nd - 1] + Ls[Math.min(nd, Ls.length - 1)]) / 2 : null;
  let s = `<svg class="chart" viewBox="0 0 ${W} ${H}" role="img" aria-label="Risk line: this block moves from the satellite-only score to the combined score">`;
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
    <text x="${W / 2}" y="${H - 6}" text-anchor="middle">○ satellite only · ● with phone</text></svg>`;
  document.getElementById("ph-strip").innerHTML = s;
}

function drawPhoneGain(){
  const D = phone.data, base = D.cnn_auc, yrs = Object.keys(base);
  document.getElementById("ph-gain").innerHTML = PHONE_LEVELS.map(([k, t]) => {
    const g = D.levels[k].gain, lo = Math.min(...yrs.map(y => g[y])), hi = Math.max(...yrs.map(y => g[y]));
    return `<div class="fig${k === phone.level ? " ph-on" : ""}"><span class="v">+${lo.toFixed(2)}${hi.toFixed(2) !== lo.toFixed(2) ? `–${hi.toFixed(2)}` : ""}</span>
      <span class="l">${t} phone data</span></div>`;
  }).join("") + `<div class="fig"><span class="v">${Math.min(...yrs.map(y => base[y])).toFixed(2)}–${Math.max(...yrs.map(y => base[y])).toFixed(2)}</span><span class="l">Satellite alone (headline AUC)</span></div>`;
}
