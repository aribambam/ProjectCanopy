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
const startBtn = (left, all) => left.length ? `<a class="btn primary pill-btn" href="#/field/${left[0].plot}">${left.length === all.length ? "Start" : "Continue"}: ${esc(whoName(left[0].plot))} ›</a>` : "";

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
  const f = {received: P.n_plots + apps.length, screened: 0, approve: 0, review: 0, decline: 0, held: 0, newWaiting: 0,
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
    scored ? f.screened++ : f.held++;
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
  return `<div class="w wide pipeline"><span class="k">Applications</span>
    <div class="pl">
      <div class="pl-st" title="The farmers on the book plus new applicants"><b>${f.received.toLocaleString()}</b><span>received</span></div><span class="pl-arr" aria-hidden="true">›</span>
      <div class="pl-st" title="${f.held} held back: the score could not read them, so they went straight to an officer"><b>${f.screened.toLocaleString()}</b><span>pre-screened</span></div><span class="pl-arr" aria-hidden="true">›</span>
      <div class="pl-outs">${out("review", "Needs an officer", f.review, true)}${out("approve", "Approved", f.approve)}${out("decline", "Rejected", f.decline)}</div>
    </div>
    <span class="lfoot">${f.calls} officer decision${f.calls === 1 ? "" : "s"} · <span title="Officer decisions that went the other way from the score">${f.overrides} against the score</span> · ${f.visits} field visit${f.visits === 1 ? "" : "s"} pending</span></div>`;
}
/* Loans disbursed: the amount, the count, the approval rate and where the approvals sit by risk band. */
function loansTile(f, principal){
  const B = [["Low", "var(--r1)"], ["Moderate", "var(--r3)"], ["Elevated", "var(--r5)"]];
  const bar = B.filter(([t]) => f.bands[t]).map(([t, c]) => `<i style="flex-grow:${f.bands[t]};background:${c}" title="${f.bands[t]} ${t}"></i>`).join("");
  return `<div class="w loans"><span class="k" title="An approved loan is taken as paid out at planting, at the illustrative loan size: the prototype has no disbursement records">Loans disbursed</span>
    <b>${rmShort(f.approve * principal)} <small>${f.approve.toLocaleString()} loans</small></b>
    <span class="sub ln-line">${pctOf(f.approve, f.received)}% approved · average RM${principal.toLocaleString()}</span>
    <div class="ln-bands"><div class="ln-bar" role="img" aria-label="${B.map(([t]) => `${f.bands[t]} ${t}`).join(", ")}">${bar}</div>
      <span class="lfoot">${B.map(([t]) => `${f.bands[t]} ${t}`).join(" · ")}</span></div></div>`;
}
/* Risk on the book: the bad seasons to expect among the approved loans (each band's rate in testing) and what they
 * would cost on the illustrative terms; the decline policy that produced the book. */
function riskTile(f, P){
  const T = (P.holdout_policy || {}).terms || {}, principal = T.principal_rm ?? 3000, lgd = T.loss_in_bad_season ?? 0.4;
  const rated = ["Low", "Moderate", "Elevated"].filter(t => bandRate(t) != null);
  const expBad = rated.reduce((s, t) => s + f.bands[t] * bandRate(t) / 100, 0), banded = rated.reduce((s, t) => s + f.bands[t], 0);
  if (!rated.length) return tile("Decline", esc(policyName()), null, `${nDeclined()} of ${P.n_scored} farmers`);
  return `<div class="w risk"><span class="k" title="From each band's bad-season rate in testing, applied to the approved loans; the loss uses the illustrative terms (${Math.round(lgd * 100)}% of the loan lost in a bad season)">Risk on the book</span>
    <b>≈ ${Math.round(expBad)} <small>bad seasons expected</small></b>
    <span class="sub ln-line">${(expBad / (banded || 1) * 100).toFixed(1)}% of loans · ≈ ${rmShort(expBad * principal * lgd)} loss</span>
    <span class="lfoot">${esc(policyName())} policy: ${nDeclined()} of ${P.n_scored} declined</span></div>`;
}

function landingUnderwriter(){
  const P = state.portfolio, q = todoQueue(), done = reviewed(), left = q.filter(p => !done.has(p.plot));
  const g = {}; left.forEach(p => { const k = todoGroup(p); g[k] = (g[k] || 0) + 1; });
  const F = applicationFunnel(), waiting = left.length + F.newWaiting;
  const principal = ((P.holdout_policy || {}).terms || {}).principal_rm ?? 3000;
  return {
    label:"Decide · Before planting",
    lead:`<div class="big">${waiting || "All"} <small>${waiting ? `farmer${waiting === 1 ? "" : "s"} to review` : "reviewed"}</small></div>
      <span class="sub">of ${F.received} applications</span>
      ${chips([["new", `${F.newWaiting} new applicant${F.newWaiting === 1 ? "" : "s"}`], ["review", `${g.held || 0} held back`], ["record", `${g.record || 0} record incomplete`], ["decline", `${g.declined || 0} declined`]].filter(([, t]) => !t.startsWith("0 ")))}
      <div class="land-acts">${startBtn(left, q)}${window.CANOPY_STATIC ? "" : `<a class="btn pill-btn" href="#/new">+ New applicant</a><a class="btn pill-btn outline-btn" href="#/plot">${PEN_SVG}Check a new plot</a>`}</div>`,
    tiles: loansTile(F, principal) + riskTile(F, P) + pipelineTile(F),
  };
}

function landingMonitoring(){
  const q = monQueue(), done = monReviewed(), left = q.filter(p => !done.has(p.plot));
  const loans = state.portfolio.plots.filter(hasLoan), by = a => left.filter(p => actionFor(p) === a).length;
  const onTrack = loans.filter(p => (seasonOf(p.plot) || {}).status === "On track").length;
  const T = (season.data && season.data.tested) || [], at90 = T.filter(x => x.days === 90).sort((a, b) => a.fold.localeCompare(b.fold));
  return {
    label:`Monitor · This season <button type="button" class="info" title="${esc(seasonDayNote())}" aria-label="${esc(seasonDayNote())}">i</button>`,
    lead:`<div class="big">${left.length || "All"} <small>${left.length ? `loan${left.length === 1 ? "" : "s"} to act on` : "reviewed"}</small></div>
      <span class="sub">of ${loans.length} loans</span>
      ${chips([["decline", `${by("hold")} call, then hold tranche`], ["review", `${by("call")} call the farmer`]].filter(([, t]) => !t.startsWith("0 ")))}
      <div>${startBtn(left, q)}</div>`,
    tiles: (at90.length ? tile("Mid-season AUC", at90.map(x => x.all.toFixed(2)).join(" / "), null, `at day 90, ${at90.map(x => x.fold).join(" / ")}`) : "")
      + tile("On track", `${onTrack}`, "ok", `of ${loans.length} loans`)
      + tile("Second tranche", esc(trancheName()), null, "held for", true),
  };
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
      + (I ? tile("Inputs", MON_WORD[I.verdict], monDot(I.verdict), `largest shift: ${esc(monName(I.worst).toLowerCase())}, PSI ${I.worst_psi.toFixed(2)}`) : "")
      + (H ? tile("Caught", Object.values(H.caught).map(v => `${Math.round(v * 100)}%`).join(" / "), null,
          `of bad seasons, declining the riskiest ${Math.round(H.declined_share * 100)}% (${Object.keys(H.caught).join(" / ")})`, true) : ""),
  };
}

function landingPage(){
  const role = ROLES[state.role] ? state.role : "underwriter", L = LANDING[role];
  const v = role === "monitoring" ? landingMonitoring() : role === "admin" ? landingAdmin() : landingUnderwriter();
  const alarm = state.refresh && state.refresh.alarm;
  $app.innerHTML = `<div class="landing">
    <figure class="bn"><img src="${L.img}" alt="${L.alt}" width="1600" height="416"><figcaption class="credit">${L.credit}</figcaption></figure>
    ${alarm ? `<div class="alert"><b>Model alarm.</b> ${esc(alarm)}</div>` : ""}
    <div class="lgrid">
      <section class="w lead"><span class="k">${v.label}</span>${v.lead}</section>
      ${v.tiles}
    </div>
    ${role === "admin" ? `<div class="insights" id="insights"><p class="loading">Loading insights…</p></div>` : ""}</div>`;
  if (role === "admin") drawInsights();
  const o = document.getElementById("land-opt");
  if (o) o.addEventListener("click", e => { e.stopPropagation(); optionsOpen(true); });
}
