/* Step 2 of a case, Mobile analytics (2026-11-17, option 4 of the mobile sampler).
 * Laid out the way telco-score vendors hand a score to a lender: the effect on this case first (places moved and the
 * decision), then the top three reasons in plain words, a few quick checks, and the detail one click down
 * (top-up history, every phone answer, how sure the decision is). SIMULATED: no farmer's phone data exists. */

/* One timeline for the radar (Step 1) and the top-ups (Step 2), so a season and the top-ups after it line up. */
const CASE_TL = {t0:"2021-01-01", t1:"2026-11-01", W:1000, l:76, r:16};
const caseX = d => CASE_TL.l + (new Date(d.length === 7 ? d + "-01" : d).getTime() - new Date(CASE_TL.t0).getTime())
  / (new Date(CASE_TL.t1).getTime() - new Date(CASE_TL.t0).getTime()) * (CASE_TL.W - CASE_TL.l - CASE_TL.r);

const FREQ = ["never", "less than monthly", "monthly", "weekly", "daily"];
const yrsText = m => { if (m < 12) return `${Math.round(m)} month${Math.round(m) === 1 ? "" : "s"}`;
  const h = Math.round(m / 6) / 2; return `${Math.floor(h)}${h % 1 ? "½" : ""} year${h === 1 ? "" : "s"}`; };
const agoText = d => d <= 0 ? "today" : d === 1 ? "yesterday" : `${Math.round(d)} days ago`;
/* Each phone input as a plain sentence about this applicant. */
const PLAIN = {
  smartphone: a => a.smartphone === 1 ? "Has a smartphone" : "No smartphone",
  phone_use_frequency: a => a.phone_use_frequency === 0 ? "Never uses a phone" : `Uses the phone ${FREQ[a.phone_use_frequency]}`,
  phone_activity_breadth: a => `Does ${a.phone_activity_breadth} of 8 things on the phone`,
  data_topup_frequency: a => a.data_topup_frequency === 0 ? "Never buys mobile data" : `Buys mobile data ${FREQ[a.data_topup_frequency]}`,
  mobile_money_account: a => a.mobile_money_account === 1 ? "Has a mobile money account" : "No mobile money account",
  digital_payment: a => a.digital_payment === 1 ? "Made or received a digital payment in the past year" : "No digital payments in the past year",
  sim_tenure_months: a => `Same SIM for ${yrsText(a.sim_tenure_months)}`,
  topup_value_rm_month: a => `Tops up about RM${a.topup_value_rm_month.toFixed(0)} a month`,
  topups_per_month: a => `Tops up ${a.topups_per_month.toFixed(1)} times a month`,
  topup_median_rm: a => `Usual top-up RM${a.topup_median_rm.toFixed(2)}`,
  harvest_topup_ratio: a => `Tops up ${a.harvest_topup_ratio.toFixed(2)}× as much after harvest`,
  peak_month_topup_rm: a => `Highest month of top-ups: RM${a.peak_month_topup_rm.toFixed(0)}`,
  low_balance_days_90d: a => `${Math.round(a.low_balance_days_90d)} low-balance days in the last 90`,
  days_since_last_topup: a => `Last top-up ${agoText(a.days_since_last_topup)}`,
};
const plainReason = (q, a) => a[q.f] == null ? `${q.q}: no data` : (PLAIN[q.f] ? PLAIN[q.f](a) : `${q.q}: ${answerText(q, a)}`);
const placesText = m => m === 0 ? "Same rank" : `${Math.abs(m)} place${Math.abs(m) === 1 ? "" : "s"} ${m > 0 ? "lower risk" : "higher risk"}`;

/* 1. Phone score: the rank on satellite alone beside the rank with phone data, and one plain line under it. */
function phoneScoreCard(p, d, app){
  const n = state.portfolio.n_scored, nd = nDeclined(), on = phoneOn(), none = noPhoneData(app);
  const sat = p.sat_rank, fin = on ? p.risk_rank : p.sat_rank;
  const zone = r => r <= nd ? `<span class="zn">in the decline zone</span>` : "";
  if (!on) return `<div class="ranks"><div><span class="k">Satellite</span><b>Rank ${sat} <small>of ${n}</small></b>${zone(sat)}</div></div>
`;
  return `<div class="ranks">
      <div><span class="k">Satellite alone</span><b>Rank ${sat}</b>${zone(sat)}</div>
      <span class="to" aria-hidden="true">→</span>
      <div><span class="k">${none ? "No smartphone" : "With phone data"}</span><b>Rank ${fin} <small>of ${n}</small></b>${zone(fin)}</div></div>`;
}

/* 2. Top reasons: the three answers that moved the score most, in plain words. */
function phoneReasons(app, parts){
  if (noPhoneData(app)) return `<p>No smartphone, so no phone data is used.</p>`;
  const moving = parts.filter(x => !phoneTypical(x.v)).sort((a, b) => Math.abs(b.v) - Math.abs(a.v)), top = moving.slice(0, 3);
  if (!top.length) return `<p>Every answer is about typical, so phone data barely moves this case.</p>`;
  return `<div class="rsn">${top.map((x, i) => `<div><span class="ix">${i + 1}</span><span>${esc(plainReason(x.q, app))}</span>${phoneTag(x.v)}</div>`).join("")}</div>`;
}

/* 3. Quick checks: shown for the officer, not part of the score. */
function phoneChecks(app){
  const c = (ok, t, d) => `<div class="check"><span class="ck ${ok ? "ok" : "warn"}"></span><div><b>${t}</b><span class="sub">${d}</span></div></div>`;
  const noPhone = app.phone_use_frequency === 0;
  return `<div class="qchecks">
    ${noPhone ? c(true, "No phone", "satellite score only")
      : c(!app.sim_other, app.sim_other ? "SIM in someone else's name" : "SIM in own name", app.sim_other ? "answers not linked to this record" : "matches the applicant")}
    ${app.sim_tenure_months == null ? "" : c(app.sim_tenure_months >= 12, `Same SIM for ${yrsText(app.sim_tenure_months)}`, app.sim_tenure_months >= 12 ? "not a new number" : "a new number")}
    ${app.days_since_last_topup == null ? "" : c(app.days_since_last_topup <= 30, `Topped up ${agoText(app.days_since_last_topup)}`, app.days_since_last_topup <= 30 ? "number is in use" : "number may be out of use")}
  </div><p class="note">For the officer only, not part of the score.</p>`;
}

/* 4. Top-up history on the radar's timeline, with the same detected seasons and season outcomes. */
async function drawTopups(c){
  const el = document.getElementById("topups");
  if (!el) return;
  let t;
  try { t = await getJSON(`/api/plots/${encodeURIComponent(c.plot)}/topups`); }
  catch (e){ el.innerHTML = `<p class="note">No top-up history for this block.</p>`; return; }
  if (!document.body.contains(el)) return;
  if (!t.months.length){ el.innerHTML = `<p class="note">No top-up history for this block.</p>`; return; }
  const {W, l, r} = CASE_TL, H = 300, top = 26, plotB = H - 92, x = caseX;
  const max = Math.max(150, Math.ceil(Math.max(...t.months.map(m => m.rm)) / 50) * 50);
  const y = v => plotB - v / max * (plotB - top), mw = (x("2021-02") - x("2021-01")) * .7;
  const first = t.months[0].month, asOf = (t.as_of || CASE_TL.t1).slice(0, 7);
  const y12 = `${+asOf.slice(0, 4) - 1}${asOf.slice(4)}`;
  let s = `<svg class="chart" viewBox="0 0 ${W} ${H}" role="img" aria-label="Simulated monthly top-ups for ${esc(t.farmer_id)}, with the block's detected seasons">`;
  c.events.forEach(e => { const a = x(e.transplant_date), b = x(new Date(new Date(e.transplant_date).getTime() + e.length_days * 864e5).toISOString().slice(0, 10));
    s += `<rect x="${a}" y="${top}" width="${Math.max(2, b - a)}" height="${plotB - top}" fill="var(--accent-soft)"/>`; });
  for (let v = 0; v <= max; v += 50) s += `<line class="grid" x1="${l}" x2="${W - r}" y1="${y(v)}" y2="${y(v)}"/><text x="${l - 8}" y="${y(v) + 4}" text-anchor="end">${v}</text>`;
  s += `<text x="14" y="${(top + plotB) / 2}" transform="rotate(-90 14 ${(top + plotB) / 2})" text-anchor="middle">Top-ups (RM)</text>`;
  for (let yr = 2021; yr <= 2026; yr++){ const xx = x(`${yr}-01-01`);
    s += `<line class="axis" x1="${xx}" x2="${xx}" y1="${top}" y2="${plotB}" stroke-dasharray="2 4"/><text x="${xx + 4}" y="${plotB + 16}">${yr}</text>`; }
  if (x(first) - l > 60) s += `<rect x="${l}" y="${top}" width="${x(first) - l}" height="${plotB - top}" fill="url(#tu-hatch)"/>
    <text x="${(l + x(first)) / 2}" y="${(top + plotB) / 2}" text-anchor="middle">No SIM yet · started ${monthYear(first + "-01")}</text>`;
  s += `<defs><pattern id="tu-hatch" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><line x1="0" y1="0" x2="0" y2="6" stroke="var(--line)" stroke-width="2"/></pattern></defs>`;
  t.months.forEach(m => s += `<rect x="${(x(m.month) + mw * .2).toFixed(1)}" y="${y(m.rm).toFixed(1)}" width="${mw.toFixed(1)}" height="${(plotB - y(m.rm)).toFixed(1)}" rx="1.5" fill="${m.harvest ? "var(--accent)" : "var(--faint)"}"><title>${monthYear(m.month + "-01")}: RM${m.rm.toFixed(0)} in ${m.n} top-up${m.n === 1 ? "" : "s"}${m.harvest ? " (harvest month)" : ""}</title></rect>`);
  s += `<line class="axis" x1="${l}" x2="${W - r}" y1="${plotB}" y2="${plotB}"/>`;
  s += `<path d="M${x(y12)},${top - 4} V${top - 10} H${x(asOf)} V${top - 4}" fill="none" stroke="var(--soft)"/><text x="${x(y12) - 6}" y="${top - 4}" text-anchor="end">Scored: last 12 months</text>`;
  const sy = plotB + 30, sh = 18;
  s += `<text x="${l - 8}" y="${sy + 13}" text-anchor="end">Outcome</text>`;
  c.history.forEach(h => { const a = x(h.window_start), b = x(h.window_end);
    const fill = h.excluded_from_training ? "var(--muted)" : h.distress ? "var(--bad)" : "var(--good)";
    s += `<rect x="${a}" y="${sy}" width="${Math.max(3, b - a)}" height="${sh}" rx="3" fill="${fill}"${h.excluded_from_training ? ' opacity=".6"' : ""}><title>${h.window_start} to ${h.window_end}: ${h.distress ? "bad season" : "normal season"}${h.excluded_from_training ? " (excluded)" : ""}</title></rect>`;
    if (h.distress) s += `<text x="${(a + b) / 2}" y="${sy + sh + 14}" text-anchor="middle"${h.excluded_from_training ? "" : ' style="fill:var(--bad)"'}>${h.excluded_from_training ? "excluded" : "bad"}</text>`; });
  const ly = H - 12;
  s += `<rect x="${l}" y="${ly - 10}" width="12" height="10" rx="2" fill="var(--faint)"/><text x="${l + 18}" y="${ly}">top-ups that month</text>
    <rect x="${l + 160}" y="${ly - 10}" width="12" height="10" rx="2" fill="var(--accent)"/><text x="${l + 178}" y="${ly}">harvest month</text>
    <rect x="${l + 290}" y="${ly - 10}" width="14" height="10" fill="var(--accent-soft)" stroke="var(--accent)" stroke-width=".5"/><text x="${l + 310}" y="${ly}">detected season (same as the radar)</text></svg>`;
  el.innerHTML = `<div class="chart-wrap">${s}</div><p class="note">Simulated for ${esc(t.farmer_id)}.</p>`;
}

/* The whole of Step 2. phonePart (app.js) is reused as the "All phone answers" fold. */
function mobileStep(c, p, d, app, parts, scored){
  if (!scored) return `<section class="card"><p class="note">This block is held back, so it has no score for phone data to move.</p></section>
    ${phonePart(c, app, parts, scored)}`;
  if (!app) return `<section class="card"><p class="note">No mobile data for this block.</p></section>`;
  const moving = parts.filter(x => !phoneTypical(x.v)).length;
  return `
    <section class="card step"><span class="n">1</span><div class="body"><h2>Phone score <span class="sub">simulated</span></h2>${phoneScoreCard(p, d, app)}</div></section>
    <section class="card step"><span class="n">2</span><div class="body"><h2>Top reasons</h2>${phoneReasons(app, parts)}</div></section>
    <section class="card step"><span class="n">3</span><div class="body"><h2>Quick checks</h2>${phoneChecks(app)}</div></section>
    <details class="card fold" id="m-topups"><summary><span class="n">4</span><span class="fold-t"><h2>Top-up history</h2><span class="sub">simulated, month by month</span></span></summary><div class="body" id="topups">
      <p class="loading">Loading top-ups…</p></div></details>
    <details class="card fold"><summary><span class="n">5</span><span class="fold-t"><h2>All phone answers</h2><span class="sub">${noPhoneData(app) ? "not used: no smartphone" : `${moving} of ${parts.length} moved the score`}</span></span></summary><div class="body">
      ${phonePart(c, app, parts, scored, true)}</div></details>`;
}

/* Under Step 2: the outcome as a chain, styled like the Monitor chain. */
function outcomeChain(p, d, app, scored){
  const n = state.portfolio.n_scored, on = phoneOn() && !!app && scored, none = app && noPhoneData(app);
  const step = (q, a) => `<li><span class="q">${q}</span><span class="a">${a}</span></li>`;
  return `<section class="card chain"><h2>Outcome <span class="sub">Satellite + Mobile</span></h2><ol class="chain-steps">
    ${scored ? step("Satellite rank", `${p.sat_rank} <span class="sub">of ${n}</span>`) : step("Satellite rank", "–")}
    ${on ? step("Mobile", none ? "No smartphone" : placesText(p.risk_rank - p.sat_rank)) : ""}
    ${on ? step("Final rank", `${p.risk_rank} <span class="sub">of ${n}</span>`) : ""}
    ${step("Decision", decisionPill(d))}
  </ol></section>`;
}
