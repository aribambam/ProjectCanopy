/* Step 2 of a case, Mobile analytics (2026-11-17, option 4 of the mobile sampler).
 * Laid out the way telco-score vendors hand a score to a lender: the effect on this case first (places moved and the
 * decision), then the top three reasons in plain words, a few quick checks, and the detail one click down
 * (top-up history, every phone answer, how sure the decision is). SIMULATED: no farmer's phone data exists. */

/* One timeline for the radar (Step 1) and the top-ups (Step 2), so a season and the top-ups after it line up. */
const CASE_TL = {t0:"2021-01-01", t1:"2026-11-01", W:1000, l:76, r:16};
const caseX = d => CASE_TL.l + (new Date(d.length === 7 ? d + "-01" : d).getTime() - new Date(CASE_TL.t0).getTime())
  / (new Date(CASE_TL.t1).getTime() - new Date(CASE_TL.t0).getTime()) * (CASE_TL.W - CASE_TL.l - CASE_TL.r);

/* A year's label goes under the middle of that year (the last year ends where the timeline does). */
const yearMid = yr => (caseX(`${yr}-01-01`) + caseX(yr + 1 > +CASE_TL.t1.slice(0, 4) ? CASE_TL.t1 : `${yr + 1}-01-01`)) / 2;
const FREQ = ["never", "less than monthly", "monthly", "weekly", "daily"];
/* under two years in months, as the record shows them; after that, rounded down to the half year (pre-UAT 25 Nov:
 * 21 months read "2 years") */
const yrsText = m => { if (m < 24) return `${Math.round(m)} month${Math.round(m) === 1 ? "" : "s"}`;
  const h = Math.floor(m / 6) / 2; return `${Math.floor(h)}${h % 1 ? "½" : ""} year${h === 1 ? "" : "s"}`; };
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
      <div><span class="k">${none ? "No smartphone" : "With phone data"}</span><b>Rank ${fin} <small>of ${n}</small></b>${zone(fin)}</div></div>
    ${none && fin !== sat ? `<p class="note">No phone data, so this farmer's score is unchanged. The rank moved because other farmers' phone data moved them.</p>` : ""}`;
}

/* 2. Top reasons: the three answers that moved the score most, in plain words. */
function phoneReasons(app, parts){
  if (noPhoneData(app)) return `<p>No smartphone, so no phone data is used.</p>`;
  const moving = parts.filter(x => !phoneTypical(x.v)).sort((a, b) => Math.abs(b.v) - Math.abs(a.v)), top = moving.slice(0, 3);
  if (!top.length) return `<p>Every answer is about typical, so phone data barely moves this case.</p>`;
  return `<div class="rsn">${top.map((x, i) => `<div data-ref="phone:${x.q.f}"><span class="ix">${i + 1}</span><span>${esc(plainReason(x.q, app))}</span>${phoneTag(x.v)}</div>`).join("")}</div>
    <p class="note">The ${top.length === 1 ? "largest effect" : `${top.length} largest effects`} in the full record below; smaller effects count as about typical.</p>`;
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
  </div>`;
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
  const {W, l, r} = CASE_TL, H = 262, top = 26, plotB = H - 54, x = caseX;
  /* the axis fits this farmer's top-ups (pre-UAT 25 Nov: a fixed RM150 floor hid RM0–5 bars) */
  const top0 = Math.max(...t.months.map(m => m.rm), 1), step = [5, 10, 25, 50, 100, 200].find(k => top0 / k <= 4) || 500;
  const max = Math.ceil(top0 / step) * step;
  const y = v => plotB - v / max * (plotB - top), mw = (x("2021-02") - x("2021-01")) * .7;
  const first = t.months[0].month, asOf = (t.as_of || CASE_TL.t1).slice(0, 7);
  const y12 = `${+asOf.slice(0, 4) - 1}${asOf.slice(4)}`;
  let s = `<svg class="chart" viewBox="0 0 ${W} ${H}" role="img" aria-label="Simulated monthly top-ups for ${esc(whoName(c.plot))}, with the block's detected seasons">`;
  c.events.forEach(e => { const a = x(e.transplant_date), b = x(new Date(new Date(e.transplant_date).getTime() + e.length_days * 864e5).toISOString().slice(0, 10));
    s += `<rect x="${a}" y="${top}" width="${Math.max(2, b - a)}" height="${plotB - top}" fill="var(--accent-soft)"/>`; });
  for (let v = 0; v <= max; v += step) s += `<line class="grid" x1="${l}" x2="${W - r}" y1="${y(v)}" y2="${y(v)}"/><text x="${l - 8}" y="${y(v) + 4}" text-anchor="end">${v}</text>`;
  s += `<text x="14" y="${(top + plotB) / 2}" transform="rotate(-90 14 ${(top + plotB) / 2})" text-anchor="middle">Top-ups (RM)</text>`;
  for (let yr = 2021; yr <= 2026; yr++){ const xx = x(`${yr}-01-01`);
    s += `<line class="axis" x1="${xx}" x2="${xx}" y1="${top}" y2="${plotB}" stroke-dasharray="2 4"/><text x="${yearMid(yr)}" y="${plotB + 18}" text-anchor="middle">${yr}</text>`; }
  if (x(first) - l > 60) s += `<rect x="${l}" y="${top}" width="${x(first) - l}" height="${plotB - top}" fill="url(#tu-hatch)"/>
    <text x="${(l + x(first)) / 2}" y="${(top + plotB) / 2}" text-anchor="middle">No SIM yet · started ${monthYear(first + "-01")}</text>`;
  s += `<defs><pattern id="tu-hatch" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><line x1="0" y1="0" x2="0" y2="6" stroke="var(--line)" stroke-width="2"/></pattern></defs>`;
  t.months.forEach(m => s += `<rect x="${(x(m.month) + mw * .2).toFixed(1)}" y="${y(m.rm).toFixed(1)}" width="${mw.toFixed(1)}" height="${(plotB - y(m.rm)).toFixed(1)}" rx="1.5" fill="${m.harvest ? "var(--accent)" : "var(--faint)"}"><title>${monthYear(m.month + "-01")}: RM${m.rm.toFixed(0)} in ${m.n} top-up${m.n === 1 ? "" : "s"}${m.harvest ? " (harvest month)" : ""}</title></rect>`);
  s += `<line class="axis" x1="${l}" x2="${W - r}" y1="${plotB}" y2="${plotB}"/>`;
  s += `<path d="M${x(y12)},${top - 4} V${top - 10} H${x(asOf)} V${top - 4}" fill="none" stroke="var(--soft)"/><text x="${x(y12) - 6}" y="${top - 4}" text-anchor="end">Scored: last 12 months</text>`;
  const ly = H - 12;
  s += `<rect x="${l}" y="${ly - 10}" width="12" height="10" rx="2" fill="var(--faint)"/><text x="${l + 18}" y="${ly}">top-ups that month</text>
    <rect x="${l + 160}" y="${ly - 10}" width="12" height="10" rx="2" fill="var(--accent)"/><text x="${l + 178}" y="${ly}">harvest month</text>
    <rect x="${l + 290}" y="${ly - 10}" width="14" height="10" fill="var(--accent-soft)" stroke="var(--accent)" stroke-width=".5"/><text x="${l + 310}" y="${ly}">planting detected</text></svg>`;
  const months = t.months.map(m => `<div${m.harvest ? ` class="hv"` : ""}><span class="sub">${monthYear(m.month + "-01")}${m.harvest ? ` <span class="hv-tag">Harvest</span>` : ""}</span><b class="num">RM${m.rm.toFixed(2)}</b><span class="sub">${m.n} top-up${m.n === 1 ? "" : "s"}</span></div>`).join("");
  el.innerHTML = `<div class="chart-wrap">${s}</div><div class="fr-months">${months}</div>`;
}

/* 4. Full record (2026-11-20, sampler option C): every factor with its arithmetic, every month of top-ups, and the same
 * table as a download (/api/plots/{name}/phone.xlsx). The Top reasons are the top rows of this table by size of push,
 * so nothing is picked or worded by hand. SIMULATED. */
function fullRecord(c, p, app, parts){
  const D = phone.data, w = D.levels[PHONE_DECISION_LEVEL].weight_sd, S = applicantShares(), none = noPhoneData(app);
  const maxV = Math.max(...parts.map(x => Math.abs(x.v)), 1e-9), total = parts.reduce((s, x) => s + x.v, 0);
  const sg = v => `${v > 0.0005 ? "+" : v < -0.0005 ? "−" : ""}${Math.abs(v).toFixed(3)}`;
  /* Ringgit to the sen here (the summary rounds), so the table matches the download. */
  const exact = (q, v) => /_rm/.test(q.f) ? `RM${v.toFixed(2)}` : q.fmt(v);
  const typ = q => { const t = D.typical[q.f]; if (!q.fmt) return `${q.opts[Math.max(0, Math.min(q.opts.length - 1, Math.round(t)))]}`;   /* the nearest answer, not "avg 3.87" (pre-UAT 25 Nov) */
    return exact(q, D.telco.transform[q.f] === "log1p" ? Math.expm1(t) : t); };
  const val = q => { if (q.fmt) return app[q.f] == null ? "No data" : exact(q, app[q.f]);
    const a = answerText(q, app); return a === String(app[q.f]) ? a : `${a} (${app[q.f]})`; };
  const bar = v => `<span class="fr-bar">${v ? `<i style="${v > 0 ? "left" : "right"}:50%;width:${Math.abs(v) / maxV * 50}%;background:var(${v > 0 ? "--up" : "--down"})"></i>` : ""}</span>`;
  const rows = parts.map(({q, v}, i) => {
    const head = i === 0 ? "Survey answers" : q.fmt && !parts[i - 1].q.fmt ? "Prepaid history, last 12 months" : "";
    const wt = w[q.f] ?? 0;
    return `${head ? `<tr class="fr-grp"><td colspan="7">${head}</td></tr>` : ""}<tr data-ref="phone:${q.f}"${wt === 0 ? ' class="fr-zero"' : ""}>
      <td>${esc(q.q)}</td><td class="num">${esc(val(q))}</td><td class="num">${esc(typ(q))}</td>
      <td class="num r">${q.fmt ? "" : `${Math.round((S[q.f][app[q.f]] || 0) * 100)}%`}</td><td class="num r">${wt.toFixed(3)}</td>
      <td class="num r">${sg(v)}</td><td>${bar(v)}</td></tr>`; }).join("");
  const moved = p.risk_rank - p.sat_rank;
  return `<div class="fr-h"><h2>Full record <span class="sub">simulated</span></h2>
      ${window.CANOPY_STATIC ? "" : `<a class="btn" href="/api/plots/${encodeURIComponent(c.plot)}/phone.xlsx${namesOn() ? "" : "?names=0"}" download>Download phone record (.xlsx)</a>`}</div>
    ${none ? `<p class="note">No smartphone, so no phone data is used: every push is 0.</p>` : ""}
    <div class="tbl-wrap"><table class="fr-tbl"><thead><tr><th>Factor</th><th>Applicant</th><th>Typical</th><th class="r" title="How many of this season's applicants gave the same answer">Applicants with same answer</th><th class="r">Weight</th><th class="r">Push</th><th></th></tr></thead>
      <tbody>${rows}<tr class="fr-tot"><td colspan="5">Phone data in total${phoneOn() ? ` · rank ${p.sat_rank} → ${p.risk_rank}${moved ? "" : " (same)"}` : ""}</td><td class="num r">${sg(total)}</td><td>${bar(Math.max(-maxV, Math.min(maxV, total)))}</td></tr></tbody></table></div>
    <p class="note">Typical = the nearest answer to the average applicant’s. Push = how far this answer moves the score from typical (+ raises risk, − lowers it); Weight = how strongly that factor counts. Prepaid values are compared on a log scale. Weight 0: no signal found at this strength. <a href="#/how/${encodeURIComponent(c.plot)}/whatif">Try other answers</a></p>
    <h3 class="fr-sub">Top-ups, month by month</h3>
    <div id="topups"><p class="loading">Loading top-ups…</p></div>`;
}

/* The whole of Step 2. */
/* Under the Satellite only policy, phone data plays no part in any decision (pre-UAT 25 Nov: the case still read as if it
 * did): the record is shown for reference, under a banner. */
const phoneOffBanner = () => phoneOn() ? "" : `<div class="alert"><b>Phone data is not used under the current policy (satellite only).</b> The record below is shown for reference; it moves no rank and no decision.</div>`;
function mobileStep(c, p, d, app, parts, scored){
  /* Held back (UAT 30 Nov: "without phone data the officer has nothing to go on"): no satellite score for phone data to
   * move, so the phone data is rated on its own, beside the same reasons and checks as a scored case. */
  if (!scored){
    if (!app) return `<section class="card"><p class="note">No mobile data for this block.</p></section>`;
    const ph = phoneOnlyRank(app);
    return `${phoneOffBanner()}
    <section class="card step"><span class="n">1</span><div class="body"><h2>Phone data alone <span class="sub">simulated</span></h2>
      ${ph ? phoneDistChart(ph) : `<p>No smartphone, so there is no phone data to rate.</p>`}
      <p class="lead">The block is held back, so there is no satellite score for phone data to move. This rates the phone data on its own
        against every applicant's, to help you decide; it does not decide by itself.</p></div></section>
    <section class="card step"><span class="n">2</span><div class="body"><h2>Top reasons</h2>${phoneReasons(app, parts)}</div></section>
    <section class="card step"><span class="n">3</span><div class="body"><h2>Quick checks</h2>${phoneChecks(app)}</div></section>
    <section class="card step"><span class="n">4</span><div class="body"><h2>Answers <span class="sub">simulated</span></h2>${phonePart(c, app, parts, scored, true)}</div></section>`;
  }
  if (!app) return `<section class="card"><p class="note">No mobile data for this block.</p></section>`;
  return `${phoneOffBanner()}
    <section class="card step"><span class="n">1</span><div class="body"><h2>Phone score <span class="sub">simulated</span></h2>${phoneScoreCard(p, d, app)}</div></section>
    <section class="card step"><span class="n">2</span><div class="body"><h2>Top reasons</h2>${phoneReasons(app, parts)}</div></section>
    <section class="card step"><span class="n">3</span><div class="body"><h2>Quick checks</h2>${phoneChecks(app)}</div></section>
    <section class="card step full-rec"><span class="n">4</span><div class="body">${fullRecord(c, p, app, parts)}</div></section>`;
}

/* Where a held-back farmer's phone data alone falls among every applicant with phone data (UAT 1 Dec: a chart, in Mobile
 * analytics only). Columns count applicants by how far their phone data points toward risk, stacked by band, ranked on
 * phone data the way the book's bands are (Elevated = riskiest 10%, Moderate = the next 20%, Low = the rest); the line
 * is this farmer. A table under it gives the same counts. */
function phoneDistChart(ph){
  const all = phone.shiftsAll, n = all.length, NB = 28, K = ["low", "mod", "elev"];
  const lo = Math.min(...all), hi = Math.max(...all), w = (hi - lo) / NB || 1, b = bandOf(ph.share);
  const bins = Array.from({length: NB}, () => ({low: 0, mod: 0, elev: 0})), tot = {low: 0, mod: 0, elev: 0};
  all.slice().sort((x, y) => y - x).forEach((v, i) => {   /* riskiest first: rank i + 1 sets the band */
    const k = bandOf((i + 1) / n).k; bins[Math.min(NB - 1, Math.floor((v - lo) / w))][k]++; tot[k]++; });
  const top = Math.max(...bins.map(c => c.low + c.mod + c.elev)), name = k => RISK_BANDS.find(r => r.k === k).t;
  const x = Math.max(0.5, Math.min(99.5, (ph.shift - lo) / (hi - lo) * 100));
  const cols = bins.map(c => { const s = c.low + c.mod + c.elev;
    const tip = s ? `${s} applicant${s === 1 ? "" : "s"}: ${K.filter(k => c[k]).map(k => `${c[k]} ${name(k)}`).join(", ")}` : "No applicants";
    return `<span class="pd-c" data-tip="${tip}">${K.filter(k => c[k]).map(k => `<i class="pd-${k}" style="height:${c[k] / top * 100}%"></i>`).join("")}</span>`; }).join("");
  return `<div class="rg-top"><b class="rg-b">${b.t} risk</b><span class="sub">riskier than ${ph.pct}% of applicants on phone data</span></div>
    <figure class="pd" aria-label="Applicants by phone data, from lower to higher risk: ${tot.low} Low, ${tot.mod} Moderate, ${tot.elev} Elevated. This farmer is ${b.t}, riskier than ${ph.pct}% of applicants.">
      <div class="pd-key" aria-hidden="true">${K.map(k => `<span><i class="pd-${k}"></i>${name(k)} <span class="sub">${tot[k]}</span></span>`).join("")}</div>
      <div class="pd-plot"><span class="pd-y" aria-hidden="true">${top} applicants</span>
        <div class="pd-cols">${cols}</div>
        <span class="pd-me${x > 70 ? " end" : ""}" style="left:${x}%"><span>This farmer</span></span></div>
      <div class="pd-x" aria-hidden="true"><span>← Lower risk</span><span>Higher risk →</span></div>
      <details class="pd-tab"><summary>As a table</summary><table><thead><tr><th>Band</th><th>Applicants</th><th>Share</th></tr></thead><tbody>
        ${K.slice().reverse().map(k => `<tr${k === b.k ? ' class="me"' : ""}><td>${name(k)}${k === b.k ? " (this farmer)" : ""}</td><td>${tot[k]}</td><td>${Math.round(tot[k] / n * 100)}%</td></tr>`).join("")}
      </tbody></table></details></figure>`;
}

/* Under Step 2: the outcome as a dial on the book's risk bands (UAT 1 Dec, T1: "show the score in a range like the FICO
 * credit score ranges"; Arielle chose the dial from the outcome sampler). Low = safest 70%, Moderate = next 20%,
 * Elevated = riskiest 10%; the hatched end is the decline zone under the current policy. The solid needle is the rank the
 * decision uses; with phone data in the policy, the dashed needle is the satellite rank alone. Held back: grey, not rated. */
function dialSVG(t, tSat, held, zone){
  const cx = 150, cy = 150, r = 118, w = 22, ang = u => Math.PI * (1 + u), g = .006;
  const P = (rr, a) => [cx + rr * Math.cos(a), cy + rr * Math.sin(a)];
  const arc = (u0, u1) => { const [x0, y0] = P(r, ang(u0)), [x1, y1] = P(r, ang(u1));
    return `M${x0.toFixed(2)} ${y0.toFixed(2)}A${r} ${r} 0 0 1 ${x1.toFixed(2)} ${y1.toFixed(2)}`; };
  const seg = (u0, u1, c) => `<path d="${arc(u0, u1)}" stroke="${held ? "var(--muted)" : c}" stroke-width="${w}" fill="none"/>`;
  let s = `<defs><pattern id="dial-hatch" width="5" height="5" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width="2" height="5" fill="var(--surface)"/></pattern></defs>
    ${seg(0, .7 - g, "var(--p1)")}${seg(.7 + g, .9 - g, "var(--p2)")}${seg(.9 + g, 1, "var(--p3)")}`;
  if (!held){
    if (zone > 0) s += `<path d="${arc(1 - zone, 1)}" stroke="url(#dial-hatch)" stroke-width="${w}" fill="none"/>`;
    const needle = (u, ghost) => { const [x, y] = P(r - 30, ang(u));
      return `<line x1="${cx}" y1="${cy}" x2="${x.toFixed(2)}" y2="${y.toFixed(2)}" stroke="var(--ink)" stroke-width="${ghost ? 2 : 4}" stroke-linecap="round"${ghost ? ' stroke-dasharray="3 5" opacity=".55"' : ""}/>`; };
    if (tSat != null) s += needle(tSat, true);
    s += needle(t) + `<circle cx="${cx}" cy="${cy}" r="8" fill="var(--ink)"/>`;
  }
  return s + `<text x="${cx - r}" y="${cy + 24}" text-anchor="middle">Lower risk</text><text x="${cx + r}" y="${cy + 24}" text-anchor="middle">Higher risk</text>`;
}
function outcomeChain(p, d, app, scored){
  const n = state.portfolio.n_scored, nd = nDeclined(), on = phoneOn() && !!app && scored, none = app && noPhoneData(app);
  const T = r => Math.min(.995, Math.max(.005, 1 - r / n));
  const rank = scored ? (phoneOn() ? p.risk_rank : p.sat_rank) : null, b = scored ? bandOf(rank / n) : null;
  const ghost = on && Math.abs(T(p.sat_rank) - T(rank)) > .006;
  const fact = (k, v) => `<div><dt>${k}</dt><dd>${v}</dd></div>`, of = r => `${r} <span class="sub">of ${n}</span>`;
  const ph = !scored && app ? phoneOnlyRank(app) : null;
  const facts = scored ? fact("Satellite rank", of(p.sat_rank))
      + fact("Phone data", !phoneOn() ? "Not used" : !app ? "No record" : none ? (p.risk_rank !== p.sat_rank ? "None · moved by others" : "None") : placesText(p.risk_rank - p.sat_rank))
      + fact("Final rank", of(rank)) + fact("Recommended", decisionPill(d))
    : fact("Satellite rank", "Held back") + fact("Phone data", ph ? `${bandOf(ph.share).t} <span class="sub">on its own</span>` : "None")
      + fact("Final rank", "–") + fact("Recommended", decisionPill(d));
  const label = scored ? `${b.t} risk, rank ${rank} of ${n}${rank <= nd ? ", in the decline zone" : ""}` : "Not rated: held back";
  return `<section class="card chain dial-card"><h2>Outcome <span class="sub">${phoneOn() ? "Satellite + Mobile" : "Satellite only"}</span></h2>
    <div class="dial-wrap"><div class="dial"><svg viewBox="0 0 300 186" role="img" aria-label="${label}">${dialSVG(scored ? T(rank) : 0, ghost ? T(p.sat_rank) : null, !scored, nd / n)}</svg>
      <div class="dial-mid">${scored ? `<b>${b.t} risk</b><span>rank ${rank} of ${n}</span>${rank <= nd ? `<span class="zn">In the decline zone</span>` : ""}` : `<b>Not rated</b><span>held back</span>`}</div></div>
    <div><dl class="dial-facts">${facts}</dl>
      ${scored ? `<div class="rg-key" aria-hidden="true">${ghost ? `<span><i class="k-ghost"></i>Dashed: satellite alone</span><span><i class="k-fin"></i>Solid: ${on ? "with phone data" : "satellite"}</span>` : ""}${nd ? `<span><i class="k-zone"></i>Decline zone (current policy)</span>` : ""}</div>` : ""}</div></div>
  </section>`;
}
