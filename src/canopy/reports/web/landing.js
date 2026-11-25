/* Each role's landing page (2026-11-18, layout 4 of the landing sampler): a wide NASA picture that says whose page it
 * is, a lead tile with the one number that matters and Start, and three model tiles. Same layout for every role;
 * only the picture and the figures change. Every figure is read from the data on load, never typed in.
 * Pictures: img/role-*.jpg, NASA public-domain images (img/CREDITS.md). */

const LANDING = {
  underwriter: {img:"img/role-underwriter.jpg", credit:"NASA · ISS iss073e1068530",
    alt:"An orbital sunrise over Earth's horizon, photographed from the International Space Station"},
  monitoring:  {img:"img/role-monitoring.jpg", credit:"NASA · ISS iss056e097867",
    alt:"The space station's solar arrays above Earth's glowing horizon"},
  admin:       {img:"img/role-admin.jpg", credit:"NASA Goddard · Blue Marble 2007",
    alt:"Earth from space over Southeast Asia, with the Malay Peninsula at the centre"},
};

const tile = (k, b, dot, foot, wide) => `<div class="w${wide ? " wide" : ""}"><span class="k">${k}</span>
  <b>${dot ? `<i class="wb-dot ${dot}" aria-hidden="true"></i>` : ""}${b}</b><span class="lfoot">${foot}</span></div>`;
const chips = list => `<div class="chips">${list.map(([kind, t]) => `<span>${kindDot(kind) || `<i class="kdot" aria-hidden="true"></i>`}${t}</span>`).join("")}</div>`;
const startBtn = (left, all) => left.length ? `<a class="btn primary pill-btn" href="${caseHref(left[0].plot)}">${left.length === all.length ? "Start" : "Continue"}: ${esc(whoName(left[0].plot))} ›</a>` : "";

/* The model figures every role can trust: back-tests and the hold-out AUC range, from /api/stability. */
function backtestFigures(){
  const S = state.stability, bts = (S && S.backtests) || [], live = bts.filter(b => b.kind === "live"), shown = live.length ? live : bts;
  if (!shown.length) return null;
  const aucs = shown.map(b => b.auc), passed = shown.filter(b => b.verdict === "passed").length;
  return {passed, n:shown.length, lo:Math.min(...aucs), hi:Math.max(...aucs), live:!!live.length};
}

/* Every application and where it stands (2026-11-23): the 584 on the book plus new applicants.
 * Pre-screened: the score could read them (held-back ones go straight to an officer). Then each lands in one place:
 * approved (by the score with no officer override, or by an officer), rejected (a decline an officer confirmed; a
 * score's decline is not final until then) or in review (everything still waiting, a field visit included). */
function applicationFunnel(){
  const P = state.portfolio, n = P.n_scored, apps = Object.values(newApps.data);
  const f = {received: P.n_plots + apps.length, screened: 0, approve: 0, review: 0, decline: 0, held: 0, unscoredNew: 0, newWaiting: 0,
             bands: {Low: 0, Moderate: 0, Elevated: 0}, unbanded: 0, calls: 0, overrides: 0, visits: 0};
  /* one application: k the officer's call, d the score's decision, rank its place among the scored (null if held back) */
  const place = (k, d, rank, scoreDecides) => {
    const out = k === "approve" || (!k && scoreDecides && d === "approve") ? "approve" : k === "decline" ? "decline" : "review";
    f[out]++;
    if (k){ f.calls++; if (k === "visit") f.visits++; else if (d !== "review" && (k === "approve") !== (d === "approve")) f.overrides++; }
    if (out === "approve"){ if (rank) f.bands[band(rank, n).t]++; else f.unbanded++; }
  };
  P.plots.forEach(p => { p.route === "auto" ? f.screened++ : f.held++;
    place(officerCall(p.plot), decisionFor(p), p.route === "auto" ? p.risk_rank : null, true); });
  apps.forEach(a => {
    const scored = a.block && a.block.p_distress != null;
    scored ? f.screened++ : a.block ? f.held++ : f.unscoredNew++;   /* not scored yet is not "held back" (pre-UAT 25 Nov) */
    if (!officerCall(a.id)) f.newWaiting++;
    const dec = a.block ? naDecision({block: {score: {p_distress: a.block.p_distress, route_reasons: a.block.route_reasons}},
                                      phone_data: a.phone_answers ? {answers: a.phone_answers} : null}) : null;
    place(officerCall(a.id), dec ? dec.d : "review", dec && dec.rank ? dec.rank : null, false);   /* never approved by the score alone */
  });
  return f;
}
const rmShort = v => v >= 1e6 ? `RM${(v / 1e6).toFixed(2)}m` : `RM${Math.round(v / 1e3)}k`;
const pctOf = (a, b) => b ? Math.round(a / b * 100) : 0;

/* The pipeline (sampler option C, 23 Nov): stages left to right, the outcomes stacked at the end, the one waiting for
 * an officer outlined; under it, what officers have done. */
const PIPE_TIP = {approve: "Approved by the score with no officer override, or by an officer",
  review: "Waiting for an officer: score declines to confirm, held-back cases, field visits and new applicants",
  decline: "Declines an officer confirmed; the score's own declines are not final until then"};
function pipelineTile(f){
  const out = (k, label, v, need) => `<div class="pl-out${need ? " need" : ""}" title="${esc(PIPE_TIP[k])}">${kindDot(k)}${label}<b>${v.toLocaleString()}</b></div>`;
  /* what officers have done, only when there is something to report */
  const notes = [f.visits ? `${f.visits} field visit${f.visits === 1 ? "" : "s"} pending` : "",
                 f.overrides ? `${f.overrides} decision${f.overrides === 1 ? "" : "s"} against the score` : ""].filter(Boolean);
  return `<div class="w wide pipeline"><span class="k" title="${f.calls} officer decision${f.calls === 1 ? "" : "s"} so far, ${f.overrides} against the score; ${f.visits} field visit${f.visits === 1 ? "" : "s"} pending">Applications</span>
    <div class="pl">
      <div class="pl-st" title="The farmers on the book plus new applicants"><b>${f.received.toLocaleString()}</b><span>received</span></div><span class="pl-arr" aria-hidden="true">›</span>
      <div class="pl-st" title="${esc(`${f.held} held back: the score could not read them, so they went straight to an officer${f.unscoredNew ? ` · ${f.unscoredNew} new applicant${f.unscoredNew === 1 ? "" : "s"} not scored yet` : ""}`)}"><b>${f.screened.toLocaleString()}</b><span>pre-screened</span></div><span class="pl-arr" aria-hidden="true">›</span>
      <div class="pl-outs">${out("review", "Needs an officer", f.review, true)}${out("approve", "Approved", f.approve)}${out("decline", "Declined", f.decline)}</div>
    </div>
    ${notes.length ? `<span class="lfoot">${notes.join(" · ")}</span>` : ""}</div>`;
}
/* Loans disbursed: the amount, with the count and approval rate under it; the average on hover. */
function loansTile(f, principal){
  return `<div class="w loans"><span class="k" title="An approved loan is taken as paid out at planting, at the illustrative loan size (average RM${principal.toLocaleString()}): the prototype has no disbursement records">Loans disbursed</span>
    <b>${rmShort(f.approve * principal)}</b>
    <span class="sub">${f.approve.toLocaleString()} loans · ${pctOf(f.approve, f.received)}% approved</span></div>`;
}
/* Risk on the book: the expected loss on the approved loans, and where they sit by band. The working on hover. */
const BANDS = [["Low", "var(--r1)"], ["Moderate", "var(--r3)"], ["Elevated", "var(--r5)"]];
/* Expected bad seasons among the approved loans: each band's bad-season rate in testing x its approved count. */
function riskFigures(f, P){
  const T = (P.holdout_policy || {}).terms || {}, principal = T.principal_rm ?? 3000, lgd = T.loss_in_bad_season ?? 0.4;
  const rated = BANDS.map(([t]) => t).filter(t => bandShare(t) != null);   /* unrounded rates: every desk shows the same loss */
  const expBad = rated.reduce((s, t) => s + f.bands[t] * bandShare(t), 0), banded = rated.reduce((s, t) => s + f.bands[t], 0);
  return {rated, expBad, banded, principal, lgd, loss: expBad * principal * lgd};
}
function riskTile(f, P){
  const {rated, expBad, banded, principal, lgd} = riskFigures(f, P), B = BANDS;
  if (!rated.length) return tile("Decline", esc(policyName()), null, `${nDeclined()} of ${P.n_scored} farmers`);
  const why = `About ${Math.round(expBad)} bad seasons expected among the approved loans (${(expBad / (banded || 1) * 100).toFixed(1)}%), from each band's rate in testing; `
    + `${Math.round(lgd * 100)}% of an RM${principal.toLocaleString()} loan lost in each (illustrative terms). Policy: ${policyName()}, ${nDeclined()} of ${P.n_scored} declined.`;
  const bar = B.filter(([t]) => f.bands[t]).map(([t, c]) => `<i style="flex-grow:${f.bands[t]};background:${c}" title="${f.bands[t]} approved in the ${t} band"></i>`).join("");
  return `<div class="w risk"><span class="k" title="${esc(why)}">Risk on the book</span>
    <b>≈ ${rmShort(expBad * principal * lgd)}</b>
    <span class="sub">expected loss</span>
    <div class="ln-bar" role="img" aria-label="Approved loans by band: ${B.map(([t]) => `${f.bands[t]} ${t}`).join(", ")}">${bar}</div></div>`;
}

/* This season's book (2026-11-23, Arielle: a longer page with room for more numbers), under the tiles, in the Policy
 * admin's Insights cards: one figure each, tagged by how solid it is. */
function underwriterBook(f, P){
  const R = riskFigures(f, P), n = P.n_scored;
  const hk = (k, why) => `<span title="${esc(why)}" style="cursor:help">${k}</span>`;   /* the explanation on hover */
  const cards = [
    insCard(hk("Approval rate", "Approved by the score with no officer override, or by an officer"), `${pctOf(f.approve, f.received)}%`,
      `${f.approve.toLocaleString()} of ${f.received.toLocaleString()} applications`, "", "", phoneOn() ? ["real", "sim"] : ["real"]),
    insCard(hk("Average loan", "The placeholder loan size: every loan is the same until real amounts exist"), `RM${R.principal.toLocaleString()}`,
      `${rmShort(f.approve * R.principal)} across ${f.approve.toLocaleString()} loans`, "", "", ["est"]),
    R.rated.length ? insCard(hk("Expected bad seasons", `Each band's bad-season rate in testing, applied to its approved loans; ${Math.round(R.lgd * 100)}% of a loan lost in a bad season (illustrative terms)`),
      `≈ ${Math.round(R.expBad)}`, `${(R.expBad / (R.banded || 1) * 100).toFixed(1)}% of approved loans · ≈ ${rmShort(R.loss)} lost`, "", "", ["est"]) : "",
    insCard(hk("Approved by band", `Bands by rank among the ${n} scored: Low = safest 70%, Moderate = next 20%, Elevated = riskiest 10%${f.unbanded ? `. ${f.unbanded} approved after being held back ${f.unbanded === 1 ? "has" : "have"} no band` : ""}`),
      `${pctOf(f.bands.Low, f.approve)}% <small>Low</small>`, "", stackBar(BANDS.map(([t, c]) => [f.bands[t], c, t])), "", phoneOn() ? ["real", "sim"] : ["real"]),
    insCard(hk("Officer decisions", "Approve, decline or field visit, signed by an officer"), `${f.calls}`, `${f.overrides} against the score`, "", "", ["real"]),
    insCard("Field visits pending", `${f.visits}`, f.visits ? "asked for, not closed yet" : "none waiting", "", "", ["real"])];
  return `<div class="insights"><div class="ins-h"><h2>This season's book</h2><span class="sub">${nDeclined() ? `Under the ${esc(policyName())} policy` : "No declines by score"}</span></div>
    <div class="ins-wrap">${cards.join("")}</div></div>`;
}

function landingUnderwriter(){
  const P = state.portfolio, all = todoAll(), nNew = newUndecided().length;
  const g = {}; todoQueue().forEach(p => { const k = todoGroup(p); g[k] = (g[k] || 0) + 1; });
  const F = applicationFunnel(), waiting = all.length;   /* = the pipeline's "Needs an officer" */
  const principal = ((P.holdout_policy || {}).terms || {}).principal_rm ?? 3000;
  return {
    label:"Decide · Before planting",
    lead:`<div class="big">${waiting || "All"} <small>${waiting ? `farmer${waiting === 1 ? "" : "s"} to review` : "reviewed"}</small></div>
      <span class="sub">of ${F.received} applications</span>
      ${chips([["new", `${nNew} new applicant${nNew === 1 ? "" : "s"}`], ["review", `${g.held || 0} held back`], ["record", `${g.record || 0} record incomplete`], ["decline", `${g.declined || 0} declined`], ["review", `${g.visit || 0} field visit${g.visit === 1 ? "" : "s"}`]].filter(([, t]) => !t.startsWith("0 ")))}
      <div class="land-acts">${startBtn(all, all)}${window.CANOPY_STATIC ? "" : `<a class="btn pill-btn" href="#/new">+ New applicant</a><a class="btn pill-btn outline-btn" href="#/plot">${PEN_SVG}Check a new plot</a>`}</div>`,
    tiles: loansTile(F, principal) + riskTile(F, P) + pipelineTile(F),
    book: underwriterBook(F, P),
  };
}

/* The Monitoring landing (2026-11-24, sampler option A, Arielle's pick): the same shape as the underwriter's page.
 * Everything here is about loans already out this season, read by the mid-season score (experimental). */
const TRANCHE_SHARE = 0.5;   /* placeholder: the second tranche taken as half the loan until real terms exist */
const NEEDS_HELP = ["Falling behind", "No planting flood yet"];
const ACTION_STATUS = {hold:"Falling behind", call:"No planting flood yet", check:NOT_READ, watch:"Watch", release:"On track"};

function monitorFigures(){
  const P = state.portfolio, M = season.data.meta, loans = loansOut();
  const by = {hold:0, call:0, check:0, watch:0, release:0}; loans.forEach(p => by[actionFor(p)]++);
  const st = s => loans.filter(p => seasonRow(p).status === s).length;
  const help = loans.filter(p => NEEDS_HELP.includes(seasonRow(p).status));
  const principal = ((P.holdout_policy || {}).terms || {}).principal_rm ?? 3000;
  const T = (season.data.tested || []).filter(x => x.days === 90).sort((a, b) => a.fold.localeCompare(b.fold));
  return {loans, by, help, principal, T, days:M.days, start:M.season_start, radarTo:M.archive_end, live:!!M.live,
    on:st("On track"), watch:st("Watch"), behind:st("Falling behind"), noflood:st("No planting flood yet"), notread:st(NOT_READ)};
}
const MON_TIP = {get hold(){ return `Held by the rule (now: ${trancheName()}): call the farmer, then hold the second tranche. Falling behind = the riskiest 10% of read loans this season, a fixed share`; },
  call:"No planting flood seen yet: worth asking why", check:"Not read this season (held back by the mid-season score, or a new applicant): check by hand before releasing anything",
  watch:"Slower than most: keep in view", release:"On track: release the second tranche"};
function monPipelineTile(m){
  /* each outcome opens the list filtered to it (pre-UAT 25 Nov: they looked like buttons and weren't) */
  const out = (a, need) => `<button type="button" class="pl-out${need ? " need" : ""}" data-mshow="${esc(ACTION_STATUS[a])}" title="${esc(MON_TIP[a])}. Click to list them">${kindDot(ACTION_STATUS[a])}${ACTIONS[a][0]}<b>${m.by[a].toLocaleString()}</b></button>`;
  return `<div class="w wide pipeline"><span class="k" title="What to do with each loan, from its status at day ${m.days}. Statuses come from the mid-season score: experimental.">Loans this season</span>
    <div class="pl">
      <div class="pl-st" title="Approved by the score with no officer override, or by an officer"><b>${m.loans.length.toLocaleString()}</b><span>loans out</span></div><span class="pl-arr" aria-hidden="true">›</span>
      <div class="pl-st" title="Read by the mid-season score on radar to ${esc(wbDate(m.radarTo))}"><b>Day ${m.days}</b><span>read</span></div><span class="pl-arr" aria-hidden="true">›</span>
      <div class="pl-outs">${out("hold", true)}${m.by.call ? out("call", true) : ""}${m.by.check ? out("check", true) : ""}${out("watch")}${out("release")}</div>
    </div></div>`;
}
function landingMonitoring(){
  const q = monQueue(), done = monReviewed(), left = q.filter(p => !done.has(p.plot)), m = monitorFigures();
  const by = a => left.filter(p => actionFor(p) === a).length, calls = m.by.hold + m.by.call + m.by.check;
  return {
    label:`Monitor · This season <button type="button" class="info" title="${esc(seasonDayNote())}" aria-label="${esc(seasonDayNote())}">i</button>`,
    lead:`<div class="big">${left.length || "All"} <small>${left.length ? `loan${left.length === 1 ? "" : "s"} to act on` : "reviewed"}</small></div>
      <span class="sub">of ${m.loans.length} loans</span>
      ${chips([["decline", `${by("hold")} call, then hold tranche`], ["review", `${by("call")} call the farmer`], ["record", `${by("check")} to check by hand`]].filter(([, t]) => !t.startsWith("0 ")))}
      <div>${startBtn(left, q)}</div>`,
    tiles: `<div class="w loans"><span class="k" title="The season opened ${esc(wbDate(m.start))}; today's reading rests on radar to ${esc(wbDate(m.radarTo))}${m.live ? "" : " (archived example)"}">Season</span>
        <b>Day ${m.days}</b><span class="sub">radar to ${esc(wbDate(m.radarTo))}${m.live ? "" : " · archived example"}</span></div>`
      + `<div class="w loans"><span class="k" title="The full loan (RM${m.principal.toLocaleString()}, illustrative) on every loan to call: ${m.by.hold} to hold, ${m.by.call} to ask about planting, ${m.by.check} not read this season">Exposure at risk</span>
        <b>${rmShort(calls * m.principal)}</b><span class="sub">${calls} loan${calls === 1 ? "" : "s"} to call</span></div>`
      + monPipelineTile(m),
    book: `<div class="insights" id="mon-book"><p class="loading">Loading this season's loans…</p></div>`,
  };
}

/* This season's loans (2026-11-24): six cards under the tiles, as on the underwriter's page. The repeat record needs
 * each block's past seasons (/api/insights), so the cards are drawn once that has loaded. */
async function drawMonitorBook(){
  const el = document.getElementById("mon-book");
  if (!el) return;
  try { await loadInsights(); } catch(e){ el.innerHTML = `<p class="note">This season's loans are not available: ${esc(e.message)}</p>`; return; }
  if (!document.body.contains(el)) return;
  const m = monitorFigures(), D = ins.data, hk = (k, why) => `<span title="${esc(why)}" style="cursor:help">${k}</span>`;
  /* where help is needed: each district's share of its loans falling behind or not yet flooded; then its villages */
  const dist = {};
  m.loans.forEach(p => { const z = (person(p.plot) || {}).district; if (!z) return;
    const d = dist[z] || (dist[z] = {z, n:0, help:[]}); d.n++; if (m.help.includes(p)) d.help.push(p); });
  const ranked = Object.values(dist).filter(d => d.n >= 20).sort((a, b) => b.help.length / b.n - a.help.length / a.n || b.n - a.n);
  const few = Object.values(dist).filter(d => d.n < 20), top = ranked[0];
  const villages = top ? Object.entries(top.help.reduce((o, p) => { const v = (person(p.plot) || {}).village; if (v) o[v] = (o[v] || 0) + 1; return o; }, {}))
    .sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])) : [];
  const maxS = Math.max(...ranked.map(d => d.help.length / d.n), .01);
  const repeat = m.help.filter(p => ((D.blocks[p.plot] || {}).repeat_bad || 0) >= 2).length;
  const tranche = m.by.hold * m.principal * TRANCHE_SHARE;
  const cards = [
    insCard(hk("On track", "Planted and growing as expected, by the mid-season score"), `${pctOf(m.on, m.loans.length)}%`, `${m.on.toLocaleString()} of ${m.loans.length.toLocaleString()} loans at day ${m.days}`,
      stackBar([[m.on, "var(--accent)", "On track"], [m.watch, "var(--watch)", "Watch"], [m.behind, "var(--bad)", "Falling behind"], [m.noflood, "var(--faint)", "No flood yet"], [m.notread, "color-mix(in srgb, var(--faint) 50%, transparent)", "Not read"]]),
      "", ["exp"], true),
    insCard(hk("Calls to make", `Loans held by the rule (now: ${trancheName()}), with no planting flood yet, or not read this season, split by why`), `${m.by.hold + m.by.call + m.by.check}`,
      `${m.by.hold} before holding a tranche${m.by.call ? ` · ${m.by.call} to ask about planting` : ""}${m.by.check ? ` · ${m.by.check} not read` : ""}`, "", "", ["exp"]),
    top ? insCard(hk("Where calls are needed", `Each district's loans falling behind or with no planting flood yet, as a share of its loans. Districts with under 20 loans are not ranked${few.length ? ` (${few.map(d => `${d.z}, ${d.n}`).join("; ")})` : ""}.`),
      esc(top.z), `${top.help.length} of ${top.n} loans falling behind or not flooded${villages.length ? ` · most near ${villages.slice(0, 2).map(([v, k]) => `${esc(v)} (${k})`).join(", ")}` : ""}`,
      distList(ranked.map(d => [d.z, d.help.length / d.n / maxS, `${d.help.length} of ${d.n} loans · ${pctOf(d.help.length, d.n)}%`]), "mshowq"), "", ["exp"], true) : "",
    insCard(hk("Tranche held", `Loans whose second tranche waits on a call; the rule is set in Options (now: ${trancheName()}). The tranche is taken as ${Math.round(TRANCHE_SHARE * 100)}% of an RM${m.principal.toLocaleString()} loan until real terms exist`),
      `${m.by.hold}`, `≈ ${rmShort(tranche)} waiting`, "", "", ["est"]),
    insCard(hk("Repeat record", "Loans falling behind or not yet flooded this season that also had 2 or more bad seasons from 2021 to 2025: the calls to make first"),
      `${repeat}`, "struggling now, with 2+ bad seasons before", "", "", ["real", "exp"]),
    m.T.length ? insCard(hk("How early the warning is", "How well the mid-season score at day 90 told bad seasons apart in testing (AUC: 0.5 is a coin toss, 1 is perfect). This model was not re-tested at today's checkpoint."),
      m.T.map(x => x.all.toFixed(2)).join(" / "), `mid-season score at day 90, ${m.T.map(x => x.fold).join(" / ")}`, "", "", ["exp"], true) : ""];
  el.innerHTML = `<div class="ins-h"><h2>This season's loans</h2><span class="sub">Day ${m.days}${m.live ? "" : " · archived example"}</span></div>
    <div class="ins-wrap">${cards.join("")}</div>`;
}

function landingAdmin(){
  const P = state.portfolio, nd = nDeclined(), B = backtestFigures(), I = state.stability && state.stability.inputs, H = P.holdout_policy;
  return {
    label:"Policy · The whole book",
    lead:`<div class="big">${Math.round(nd / P.n_scored * 100)}% <small>declined</small></div>
      <span class="sub">${nd} of ${P.n_scored} farmers</span>
      ${chips([["approve", phoneOn() ? "Satellite + mobile" : "Satellite only"], ["decline", `Hold tranche: ${esc(trancheName())}`]])}
      <div><button type="button" class="btn pill-btn" id="land-opt">Change in Options</button></div>`,
    tiles: (B ? tile("Back-tests", `${B.passed} of ${B.n} passed`, B.passed === B.n ? "ok" : "bad", B.live ? "live seasons" : "2024 and 2025 hold-out seasons") : "")
      + (I ? tile("Inputs", MON_WORD[I.verdict], monDot(I.verdict), `largest shift among the inputs that can raise an alarm: ${esc(monName(I.worst).toLowerCase())}, PSI ${I.worst_psi.toFixed(2)}${unalarmedNote(I)}`) : "")
      + (H ? tile("Caught", Object.values(H.caught).map(v => `${Math.round(v * 100)}%`).join(" / "), null,
          `of bad seasons, declining the riskiest ${Math.round(H.declined_share * 100)}% (${Object.keys(H.caught).join(" / ")})`, true) : ""),
  };
}

function landingPage(){
  const role = ROLES[state.role] ? state.role : "underwriter", L = LANDING[role];
  const v = role === "monitoring" ? landingMonitoring() : role === "admin" ? landingAdmin() : landingUnderwriter();
  const alarm = state.refresh && state.refresh.alarm;
  const H1 = {underwriter:"Decide before planting", monitoring:"This season's loans", admin:"The whole book"}[role];
  $app.innerHTML = `<div class="landing">
    <h1 class="sr">${H1}</h1>
    <figure class="bn"><img src="${L.img}" alt="${L.alt}" width="1600" height="416"><figcaption class="credit">${L.credit}</figcaption></figure>
    ${alarm ? `<div class="alert"><b>Model alarm.</b> ${esc(alarm)}</div>` : ""}
    <div class="lgrid">
      <section class="w lead"><span class="k">${v.label}</span>${v.lead}</section>
      ${v.tiles}
    </div>
    ${v.book || ""}
    ${role === "admin" ? `<div class="insights" id="insights"><p class="loading">Loading insights…</p></div>` : ""}</div>`;
  if (role === "admin") drawInsights();
  if (role === "monitoring") drawMonitorBook();
  const o = document.getElementById("land-opt");
  if (o) o.addEventListener("click", e => { e.stopPropagation(); optionsOpen(true); });
}
