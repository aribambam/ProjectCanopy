/* Insights for the Policy admin (2026-11-19): the whole book in nine cards, under the admin's landing tiles, so the
 * value of the system is visible to someone who never opens a case. Everything is worked out from the data on load:
 * /api/insights (season results 2021-2025, areas, field area, loan terms, a published yield) plus the Portfolio's own
 * decisions under the current policy, the Monitor season and the applicants. Each card says how solid its figure is. */

const ins = {data:null};
const rm = v => v >= 1e6 ? `RM${(v / 1e6).toFixed(2)}m` : v >= 1e3 ? `RM${Math.round(v / 1e3)}k` : `RM${Math.round(v)}`;
const pctf = (a, b) => b ? Math.round(a / b * 100) : 0;
const SRC = {real:["real", "Real data"], sim:["sim", "Simulated"], est:["est", "Estimate"], exp:["exp", "Experimental"]};
/* what each source chip means, on hover and focus (pre-UAT 25 Nov) */
const SRC_MEANS = {real:"Real data: Sentinel radar and imagery, and decisions recorded in this dashboard",
  sim:"Simulated: made-up phone data (and names); no farmer's phone record exists", est:"Estimate: illustrative loan terms or assumptions, not real figures",
  exp:"Experimental: from the mid-season score, not yet re-tested"};
/* 7 Dec: real data is the default and goes unlabelled; the rest is one quiet line, never a row of coloured tags */
const SRC_SAY = {sim:"Includes simulated phone data", est:"Estimate", exp:"Experimental"};
const srcChips = list => { const k = list.filter(x => x !== "real"); if (!k.length) return "";
  const say = k.length === 1 && k[0] === "sim" && list.length === 1 ? "Simulated" : k.map(x => SRC_SAY[x]).join(". ");
  return `<span class="ins-src" tabindex="0" data-tip="${esc(k.map(x => SRC_MEANS[x]).join(" "))}">${say}</span>`; };
const insCard = (k, big, sub, viz, foot, chips, wide) => `<section class="ins-card${wide ? " wide" : ""}"><span class="k">${k}</span>
  <div class="ins-big">${big}</div>${sub ? `<span class="sub">${sub}</span>` : ""}${viz || ""}
  <div class="ins-foot">${srcChips(chips)}${foot ? `<span>${foot}</span>` : ""}</div></section>`;
/* A thin stacked bar: [[value, colour, label], ...] */
const stackBar = parts => { const t = parts.reduce((s, x) => s + x[0], 0) || 1;
  return `<div class="ins-stack">${parts.map(([v, c, l]) => v ? `<i style="flex:${v / t}; background:${c}" title="${esc(l)}: ${v}"></i>` : "").join("")}</div>
    <div class="ins-keys">${parts.map(([v, c, l]) => `<span><i style="background:${c}"></i>${esc(l)} ${v}</span>`).join("")}</div>`; };

/* Data for Insights, the full table and the Season brief (book.js): /api/insights and the Monitor season. */
async function loadInsights(){
  if (!ins.data) ins.data = await getJSON("/api/insights");
  if (!season.data){ try { await loadSeason(); } catch(e){} }
  return ins.data;
}

/* Every figure of Insights and the Season brief, worked out once under the current policy. */
function insFigures(){
  const D = ins.data, P = state.portfolio, n = P.n_scored, T = D.terms;
  /* the loans and their risk come from the same helpers as the underwriter's and the Monitor desk's pages (pre-UAT
   * 25 Nov: the three desks read 545, 547 and 550 loans at the same moment) */
  const scored = P.plots.filter(p => p.route === "auto"), fun = applicationFunnel(), R = riskFigures(fun, P);
  const approved = P.plots.filter(hasLoan), rate = bandShare;
  const bands = ["Elevated", "Moderate", "Low"], byBand = fun.bands, expBad = R.expBad;
  const H = P.holdout_policy || {}, yrs = Object.keys(H.caught || {});
  /* this season: loans by Monitor status; the hold count follows the second-tranche rule */
  const loans = loansOut(), st = s => loans.filter(p => seasonRow(p).status === s).length;
  const now = season.data ? {days:season.data.meta.days, start:season.data.meta.season_start, live:!!season.data.meta.live,
    on:st("On track"), watch:st("Watch"), behind:st("Falling behind"), noflood:st("No planting flood yet"), notread:st(NOT_READ),
    hold:loans.filter(p => actionFor(p) === "hold").length} : null;
  /* where help is needed most: districts, ranked by loans falling behind plus blocks with 2+ bad seasons */
  const zones = D.zones.map(z => {
    const blocks = scored.filter(p => (D.blocks[p.plot] || {}).zone === z), zl = blocks.filter(hasLoan);
    const fb = season.data ? zl.filter(p => (seasonOf(p.plot) || {}).status === "Falling behind").length : 0;
    const rep = blocks.filter(p => (D.blocks[p.plot] || {}).repeat_bad >= 2).length;
    return {z, n:blocks.length, fbShare: zl.length ? fb / zl.length : 0, repShare: blocks.length ? rep / blocks.length : 0};
  });
  const ranked = zones.filter(x => x.n >= 20).sort((a, b) => (b.fbShare + b.repShare) - (a.fbShare + a.repShare));
  const S = D.seasons;
  const fieldsN = Object.values(D.blocks).reduce((s, b) => s + b.fields, 0), ha = Object.values(D.blocks).reduce((s, b) => s + b.area_ha, 0);
  const farmers = phone.data && phone.data.applicants ? Object.keys(phone.data.applicants).length : null;
  const out = fun.approve * R.principal, loss = R.loss;
  const base = H.base_bad ? Object.values(H.base_bad).reduce((s, x) => s + x, 0) / Object.values(H.base_bad).length : null;
  const area = approved.reduce((s, p) => s + ((D.blocks[p.plot] || {}).area_ha || 0), 0), tph = D.yield.t_per_ha;
  const expected = area * tph * (1 - expBad / (fun.approve || 1));
  return {D, P, T, n, scored, approved, fun, loans, bands, byBand, rate, expBad, H, yrs, now, zones, ranked, S, last:S[S.length - 1], first:S[0],
    fieldsN, ha, farmers, out, loss, base, area, tph, expected};
}

async function drawInsights(){
  const el = document.getElementById("insights");
  if (!el) return;
  try { await loadInsights(); } catch(e){ el.innerHTML = `<p class="note">Insights are not available: ${esc(e.message)}</p>`; return; }
  if (!document.body.contains(el)) return;
  const F = insFigures(), {D, P, T, approved, bands, byBand, expBad, H, yrs, now, zones, ranked, S, last, first} = F;
  const cards = [];

  /* 1. how the season is going */
  if (now){
    cards.push(insCard("This season", `${pctf(now.on, F.loans.length)}% <small>of loans on track</small>`, `Day ${now.days}, ${F.loans.length} loans`,
      stackBar([[now.on, "var(--accent)", "On track"], [now.watch, "var(--watch)", "Slow"], [now.behind, "var(--bad)", "At risk"], [now.noflood, "var(--faint)", "Not planted"], [now.notread, "color-mix(in srgb, var(--faint) 50%, transparent)", "Not read"]]),
      now.live ? "" : "archived example", ["exp"]));
  }

  /* 2. where help is needed most: districts, ranked (2026-11-24: by name, where a 3 x 3 grid once said "South-east") */
  const maxS = Math.max(...ranked.map(x => x.fbShare + x.repShare), .01), few = zones.filter(x => x.n < 20);
  cards.push(insCard("Districts to watch", esc(ranked[0] ? ranked[0].z : "–"), "scored blocks at risk this season, plus those with 2+ bad seasons before",
    distList(ranked.map(x => [x.z, (x.fbShare + x.repShare) / maxS, zoneLine(x)])),
    few.length ? `${few.map(x => esc(x.z)).join(", ")}: under 20 blocks, not ranked` : "", ["real", "exp"], true));

  /* 3. better or worse than past years */
  const maxR = Math.max(...S.map(s => s.bad / s.n), .01);
  cards.push(insCard("Season by season", `${pctf(last.bad, last.n)}% <small>bad in the ${monthYear(last.start)} season</small>`,
    `${S.length} seasons, ${monthYear(first.start)} to ${monthYear(last.start)}, across every block with a verdict`,
    `<div class="ins-bars">${S.map(s => `<i style="height:${Math.max(3, s.bad / s.n / maxR * 100)}%" title="${monthYear(s.start)} season: ${s.bad} of ${s.n} bad (${s.missed} missed, ${s.weak} weak)"></i>`).join("")}</div>
     <div class="ins-axis"><span>${first.start.slice(0, 4)}</span><span>${last.start.slice(0, 4)}</span></div>`,
    "2026 stays sealed", ["real"], true));

  /* 4. reach */
  cards.push(insCard("Reach", `${P.n_plots} <small>blocks</small>`, `${F.fieldsN.toLocaleString()} field plots, ${Math.round(F.ha).toLocaleString()} ha${F.farmers ? `, ${F.farmers} farmers` : ""}`,
    "", "field area inside the blocks, as on each case", F.farmers ? ["real", "sim"] : ["real"]));

  /* 5. money at risk */
  cards.push(insCard("Money at risk", `${rm(F.out)} <small>lent</small>`, `${F.fun.approve} loans of RM${T.principal_rm.toLocaleString()}. Expected loss about ${rm(F.loss)}`,
    stackBar(bands.map(b => [byBand[b], BANDS.find(([t]) => t === b)[1], b])),   /* the landing's band colours (pre-UAT 25 Nov) */
    `${Math.round(T.lgd * 100)}% lost in a bad season`, ["est"], true));

  /* 6. what the model saves */
  if (yrs.length) cards.push(insCard("What the model saves", `${caughtText(H)} <small>of bad seasons caught</small>`,
    `declining the riskiest ${Math.round(H.declined_share * 100)}% (${yrs.join(" / ")} back-tests)`,
    H.profit_lift ? `<p class="ins-line">Profit ${liftText(H)} against lending to every block</p>` : "",
    "illustrative loan terms", ["real", "est"]));

  /* 7. seasons at risk this season */
  cards.push(insCard("Seasons at risk", `about ${Math.round(expBad)} <small>of ${F.fun.approve} loans</small>`,
    `${(expBad / (F.fun.approve || 1) * 100).toFixed(1)}% expected to have a bad season${F.base != null ? `, against ${(F.base * 100).toFixed(1)}% across all blocks` : ""}`,
    "", "from each band's bad-season rate in testing", ["est"]));

  /* 8. expected production */
  cards.push(insCard("Expected production", `about ${tonnes(F.expected)} <small>tonnes of padi</small>`,
    `${Math.round(F.area).toLocaleString()} ha under loan × ${F.tph} t/ha, less the seasons at risk (counted as lost)`,
    "", `<span title="${esc(D.yield.source)}">yield: MADA, about ${F.tph} t/ha ⓘ</span>`, ["est"]));

  /* 9. how connected the farmers are */
  if (phone.data && phone.data.applicants){
    const A = Object.values(phone.data.applicants), sh = f => pctf(A.filter(a => +a[f] === 1).length, A.length);
    cards.push(insCard("Connected farmers", `${sh("smartphone")}% <small>have a smartphone</small>`,
      `${sh("mobile_money_account")}% mobile money, ${sh("digital_payment")}% paid digitally in the past year`,
      "", "who an app could reach", ["sim"]));
  }

  el.innerHTML = `<div class="ins-h"><h2>Insights</h2></div>
    <div class="ov" id="ov"></div><div class="ins-wrap">${cards.join("")}</div>
    <div class="ins-links"><a class="btn pill-btn" href="#/book">Open the full table</a><a class="btn pill-btn" href="#/brief">Season brief</a></div>`;
  drawOverview();
}
/* Districts ranked, each with a bar on one scale (s, 0 to 1) and a line under its name. */
const distList = (rows, link) => `<ol class="ins-dist">${rows.map(([z, s, line]) => `<li><b>${link ? `<button type="button" class="linkish" data-${link}="${esc(z)}" title="List this district's loans">${esc(z)}</button>` : esc(z)}</b><i style="--s:${s.toFixed(3)}" aria-hidden="true"></i><span>${line}</span></li>`).join("")}</ol>`;
/* Wording shared with the Season brief. */
const zoneLine = x => `of ${x.n} scored blocks: ${pctf(x.fbShare * 1000, 1000)}% at risk, ${pctf(x.repShare * 1000, 1000)}% with 2+ bad seasons`;
const caughtText = H => Object.keys(H.caught).map(y => Math.round(H.caught[y] * 100) + "%").join(" / ");
const liftText = H => Object.keys(H.caught).map(y => (H.profit_lift[y] > 0 ? "+" : "") + Math.round(H.profit_lift[y] * 100) + "%").join(" / ");
const tonnes = t => (Math.round(t / 100) * 100).toLocaleString();

/* Overview at the top of Insights (UAT 1 Dec, T1 sent a Power BI credit-risk page as the model; Arielle chose filters
 * down the side). Tiles, the book by risk band, a breakdown with a "by" switch and a district table, all driven by one
 * set of filters. Worked out from the same data and helpers as the rest of the page, under the current policy. */
const ov = {f:{}, by:"zone"};
const OV_BANDS = ["Low", "Moderate", "Elevated", "Held back"];
const OV_COL = {"Low":"var(--p1)", "Moderate":"var(--p2)", "Elevated":"var(--p3)", "Held back":"var(--muted)"};
const OV_FILTERS = [
  ["zone", "District"], ["band", "Risk band", OV_BANDS], ["decision", "Decision", ["Approve", "Decline", "Held back", "Field visit"]],
  ["by", "Decided by", ["Score", "Officer", "Waiting for officer"]],
  ["season", "This season", ["On track", "Slow", "At risk", "Not planted", "Not read", "No loan"]],
  ["past", "Bad seasons before", ["None", "1", "2 or more"]], ["size", "Field size", ["Under 2 ha", "2–4 ha", "4–5 ha", "5 ha or more"]],
  ["phone", "Smartphone", ["Yes", "No"]], ["momo", "Mobile money", ["Yes", "No"]]];
const OV_GROUPS = [["zone", "district"], ["size", "field size"], ["past", "bad seasons before"], ["season", "this season"], ["phone", "smartphone"], ["decision", "decision"]];
function ovRows(){
  const D = ins.data, P = state.portfolio, n = P.n_scored, yn = v => v === 1 ? "Yes" : v === 0 ? "No" : "–";
  return P.plots.map(p => {
    const B = D.blocks[p.plot] || {}, A = applicant(p.plot) || {}, k = officerCall(p.plot), s = decisionFor(p), loan = hasLoan(p), ha = B.area_ha || 0;
    return {zone: B.zone || "–", band: p.route !== "auto" ? "Held back" : band(p.risk_rank, n).t,
      decision: k === "approve" ? "Approve" : k === "decline" ? "Decline" : k === "visit" ? "Field visit" : {approve:"Approve", decline:"Decline", review:"Held back"}[s],
      by: k ? "Officer" : s === "review" ? "Waiting for officer" : "Score",
      season: loan ? statusName(seasonRow(p).status) : "No loan",
      past: B.repeat_bad == null ? "–" : B.repeat_bad === 0 ? "None" : B.repeat_bad === 1 ? "1" : "2 or more",
      size: ha < 2 ? "Under 2 ha" : ha < 4 ? "2–4 ha" : ha < 5 ? "4–5 ha" : "5 ha or more",
      phone: yn(A.smartphone), momo: yn(A.mobile_money_account)};
  });
}
function drawOverview(){
  const el = document.getElementById("ov");
  if (!el || !ins.data) return;
  const all = ovRows(), R = all.filter(r => OV_FILTERS.every(([k]) => !ov.f[k] || r[k] === ov.f[k]));
  const vals = (k, order) => { const v = [...new Set(all.map(r => r[k]))]; return order ? order.filter(x => v.includes(x)) : v.filter(x => x !== "–").sort(); };
  const on = OV_FILTERS.filter(([k]) => ov.f[k]), T = ins.data.terms, cnt = (G, k, v) => G.filter(r => r[k] === v).length;
  /* tiles */
  const ap = R.filter(r => r.decision === "Approve"), dec = cnt(R, "decision", "Decline"), held = cnt(R, "decision", "Held back");
  const rated = ap.filter(r => bandShare(r.band) != null), exp = rated.reduce((s, r) => s + bandShare(r.band), 0);
  const tile = (v, k, s) => `<div class="ov-tile"><div class="ov-v">${v}</div><div class="ov-k">${k}</div><div class="ov-s">${s}</div></div>`;
  const tiles = tile(`${pctf(ap.length, R.length)}%`, "Approved", `${ap.length} of ${R.length} farmers`) + tile(`${pctf(dec, R.length)}%`, "Declined", `${dec} farmers`)
    + tile(held, "Held back", "waiting for an officer") + tile(rm(ap.length * T.principal_rm), "Lent", `${ap.length} loans of RM${T.principal_rm.toLocaleString()}`)
    + tile(`${rated.length ? (exp / rated.length * 100).toFixed(1) : "0.0"}%`, "Expected bad seasons", "of loans, from band rates in testing");
  /* the book by risk band, as a donut */
  const bc = OV_BANDS.map(b => [b, cnt(R, "band", b)]), live = bc.filter(x => x[1]);
  const pt = (r, a) => `${(100 + r * Math.sin(a)).toFixed(2)} ${(100 - r * Math.cos(a)).toFixed(2)}`;
  let a0 = 0, ring = "";
  if (live.length === 1) ring = `<circle cx="100" cy="100" r="76" fill="none" stroke="${OV_COL[live[0][0]]}" stroke-width="32" data-tip="${live[0][0]}: ${live[0][1]} farmers (100%)"/>`;
  else live.forEach(([b, v]) => { const d = v / R.length * Math.PI * 2, g = .012, a = a0 + g, z = a0 + d - g, L = z - a > Math.PI ? 1 : 0;
    ring += `<path d="M${pt(92, a)}A92 92 0 ${L} 1 ${pt(92, z)}L${pt(60, z)}A60 60 0 ${L} 0 ${pt(60, a)}Z" fill="${OV_COL[b]}" data-tip="${b}: ${v} farmers (${pctf(v, R.length)}%)"/>`; a0 += d; });
  const donut = R.length ? `<div class="ov-donut"><div class="ov-fig"><svg viewBox="0 0 200 200" role="img" aria-label="Farmers by risk band: ${bc.map(([b, v]) => `${b} ${v}`).join(", ")}">${ring}</svg>
      <div class="ov-mid"><b>${R.length}</b><span>farmers</span></div></div>
      <ul class="ov-leg">${bc.map(([b, v]) => `<li><i style="background:${OV_COL[b]}"></i><span>${b}</span><b>${v}</b><span class="p">${pctf(v, R.length)}%</span></li>`).join("")}</ul></div>` : `<p class="note">No farmers match these filters.</p>`;
  /* the breakdown, by the chosen field, each bar split by band */
  const [gk, gname] = OV_GROUPS.find(g => g[0] === ov.by), gf = OV_FILTERS.find(f => f[0] === gk);
  const cats = vals(gk, gf[2]).map(v => [v, R.filter(r => r[gk] === v)]).filter(x => x[1].length);
  if (gk === "zone") cats.sort((x, y) => y[1].length - x[1].length);
  const top = Math.max(1, ...cats.map(x => x[1].length));
  const bars = cats.length ? cats.map(([v, G]) => `<div class="ov-bar"><span class="lab">${esc(v)}</span><span class="trk" style="width:${G.length / top * 100}%">${OV_BANDS.map(b => { const m = cnt(G, "band", b);
      return m ? `<i style="flex:${m}; background:${OV_COL[b]}" data-tip="${esc(v)}, ${b}: ${m} of ${G.length} (${pctf(m, G.length)}%)"></i>` : ""; }).join("")}</span><span class="n">${G.length}</span></div>`).join("") : `<p class="note">No farmers match these filters.</p>`;
  /* districts */
  const Z = vals("zone").map(z => [z, R.filter(r => r.zone === z)]).filter(x => x[1].length).sort((x, y) => y[1].length - x[1].length);
  const line = (z, G) => { const L = G.filter(r => r.season !== "No loan"), fb = cnt(L, "season", "At risk"), A = cnt(G, "decision", "Approve");
    return `<td>${esc(z)}</td><td>${G.length}</td><td>${cnt(G, "band", "Elevated")}</td><td>${A}</td><td>${cnt(G, "decision", "Decline")}</td><td>${cnt(G, "decision", "Held back")}</td><td>${rm(A * T.principal_rm)}</td><td>${fb} <span class="sub">(${pctf(fb, L.length)}%)</span></td>`; };
  const table = Z.length ? `<div class="ov-tbl"><table><thead><tr><th>District</th><th>Farmers</th><th>Elevated</th><th>Approved</th><th>Declined</th><th>Held back</th><th>Lent</th><th>At risk</th></tr></thead>
    <tbody>${Z.map(([z, G]) => `<tr>${line(z, G)}</tr>`).join("")}</tbody><tfoot><tr>${line("Total", R)}</tr></tfoot></table></div>` : `<p class="note">No farmers match these filters.</p>`;
  const sel = (id, label, opts, cur) => `<label>${label}<select data-ov="${id}"><option value="">All</option>${opts.map(v => `<option${cur === v ? " selected" : ""}>${esc(v)}</option>`).join("")}</select></label>`;
  el.innerHTML = `<div class="ov-main">
      <p class="ov-showing">${on.length ? `Showing ${R.length} of ${all.length} farmers (${on.map(([k, t]) => `${t}: ${esc(ov.f[k])}`).join(", ")})` : `All ${all.length} farmers, ${esc(policyName())} policy`}</p>
      <div class="ov-tiles">${tiles}</div>
      <div class="ov-row">
        <section class="ov-panel"><h3>Farmers by risk band</h3><p class="sub"><a href="#/book">See them in the table</a></p>${donut}</section>
        <section class="ov-panel"><div class="ov-ph"><div><h3>Farmers by ${gname}</h3></div>
          <select data-ovby aria-label="Group by">${OV_GROUPS.map(([g, t]) => `<option value="${g}"${g === ov.by ? " selected" : ""}>By ${t}</option>`).join("")}</select></div>
          <div class="ins-keys">${OV_BANDS.map(b => `<span><i style="background:${OV_COL[b]}"></i>${b}</span>`).join("")}</div><div class="ov-bars">${bars}</div></section>
      </div>
      <section class="ov-panel"><h3>Districts</h3>${table}</section>
      <div class="ins-foot">${srcChips(["real", "sim", "est", "exp"])}<span>Smartphone and mobile money are simulated. This season is the Monitor's. Lent and expected bad seasons are estimates.</span></div>
    </div>
    <aside class="ov-filt" aria-label="Filters"><div class="ov-fh"><b>Filters</b><button type="button" class="linkish" data-ovclear${on.length ? "" : " disabled"}>Clear all</button></div>
      ${OV_FILTERS.map(([k, t, order]) => sel(k, t, vals(k, order), ov.f[k])).join("")}</aside>`;
}
document.addEventListener("change", e => {
  const t = e.target;
  if (t.dataset && t.dataset.ov !== undefined){ ov.f[t.dataset.ov] = t.value; drawOverview(); const s = document.querySelector(`[data-ov="${t.dataset.ov}"]`); if (s) s.focus(); }
  else if (t.dataset && t.dataset.ovby !== undefined){ ov.by = t.value; drawOverview(); const s = document.querySelector("[data-ovby]"); if (s) s.focus(); }
});
document.addEventListener("click", e => { if (e.target.closest && e.target.closest("[data-ovclear]")){ ov.f = {}; drawOverview(); } });
