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
const srcChips = list => list.map(k => `<span class="ins-src ins-${SRC[k][0]}" tabindex="0" data-tip="${esc(SRC_MEANS[k])}">${SRC[k][1]}</span>`).join("");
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
    cards.push(insCard("This season", `${pctf(now.on, F.loans.length)}% <small>of loans on track</small>`, `Day ${now.days} · ${F.loans.length} loans`,
      stackBar([[now.on, "var(--accent)", "On track"], [now.watch, "var(--watch)", "Watch"], [now.behind, "var(--bad)", "Falling behind"], [now.noflood, "var(--faint)", "No flood yet"], [now.notread, "color-mix(in srgb, var(--faint) 50%, transparent)", "Not read"]]),
      now.live ? "" : "archived example", ["exp"]));
  }

  /* 2. where help is needed most: districts, ranked (2026-11-24: by name, where a 3 x 3 grid once said "South-east") */
  const maxS = Math.max(...ranked.map(x => x.fbShare + x.repShare), .01), few = zones.filter(x => x.n < 20);
  cards.push(insCard("Districts to watch", esc(ranked[0] ? ranked[0].z : "–"), "scored blocks falling behind this season, plus those with 2+ bad seasons before",
    distList(ranked.map(x => [x.z, (x.fbShare + x.repShare) / maxS, zoneLine(x)])),
    few.length ? `${few.map(x => esc(x.z)).join(", ")}: under 20 blocks, not ranked` : "", ["real", "exp"], true));

  /* 3. better or worse than past years */
  const maxR = Math.max(...S.map(s => s.bad / s.n), .01);
  cards.push(insCard("Season by season", `${pctf(last.bad, last.n)}% <small>bad in the ${monthYear(last.start)} season</small>`,
    `${S.length} seasons, ${monthYear(first.start)} to ${monthYear(last.start)} · every block with a season verdict`,
    `<div class="ins-bars">${S.map(s => `<i style="height:${Math.max(3, s.bad / s.n / maxR * 100)}%" title="${monthYear(s.start)} season: ${s.bad} of ${s.n} bad (${s.missed} missed, ${s.weak} weak)"></i>`).join("")}</div>
     <div class="ins-axis"><span>${first.start.slice(0, 4)}</span><span>${last.start.slice(0, 4)}</span></div>`,
    "2026 stays sealed", ["real"], true));

  /* 4. reach */
  cards.push(insCard("Reach", `${P.n_plots} <small>blocks</small>`, `${F.fieldsN.toLocaleString()} field plots · ${Math.round(F.ha).toLocaleString()} ha${F.farmers ? ` · ${F.farmers} farmers` : ""}`,
    "", "field area inside the blocks, as on each case", F.farmers ? ["real", "sim"] : ["real"]));

  /* 5. money at risk */
  cards.push(insCard("Money at risk", `${rm(F.out)} <small>lent</small>`, `${F.fun.approve} loans of RM${T.principal_rm.toLocaleString()} · expected loss about ${rm(F.loss)}`,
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
      `${sh("mobile_money_account")}% mobile money · ${sh("digital_payment")}% paid digitally in the past year`,
      "", "who an app could reach", ["sim"]));
  }

  el.innerHTML = `<div class="ins-h"><h2>Insights</h2><span class="sub">The whole book under the current policy</span></div><div class="ins-wrap">${cards.join("")}</div>
    <div class="ins-links"><a class="btn pill-btn" href="#/book">Open the full table ›</a><a class="btn pill-btn" href="#/brief">Season brief ›</a></div>`;
}
/* Districts ranked, each with a bar on one scale (s, 0 to 1) and a line under its name. */
const distList = (rows, link) => `<ol class="ins-dist">${rows.map(([z, s, line]) => `<li><b>${link ? `<button type="button" class="linkish" data-${link}="${esc(z)}" title="List this district's loans">${esc(z)}</button>` : esc(z)}</b><i style="--s:${s.toFixed(3)}" aria-hidden="true"></i><span>${line}</span></li>`).join("")}</ol>`;
/* Wording shared with the Season brief. */
const zoneLine = x => `of ${x.n} scored blocks: ${pctf(x.fbShare * 1000, 1000)}% falling behind · ${pctf(x.repShare * 1000, 1000)}% with 2+ bad seasons`;
const caughtText = H => Object.keys(H.caught).map(y => Math.round(H.caught[y] * 100) + "%").join(" / ");
const liftText = H => Object.keys(H.caught).map(y => (H.profit_lift[y] > 0 ? "+" : "") + Math.round(H.profit_lift[y] * 100) + "%").join(" / ");
const tonnes = t => (Math.round(t / 100) * 100).toLocaleString();
