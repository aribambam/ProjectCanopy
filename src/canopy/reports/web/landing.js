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
  const P = state.portfolio, apps = Object.values(newApps.data);
  const f = {received: P.n_plots + apps.length, screened: 0, approve: 0, review: 0, decline: 0, held: 0, newWaiting: 0};
  const place = (k, scoreApproves) => f[k === "approve" || (!k && scoreApproves) ? "approve" : k === "decline" ? "decline" : "review"]++;
  P.plots.forEach(p => { p.route === "auto" ? f.screened++ : f.held++; place(officerCall(p.plot), decisionFor(p) === "approve"); });
  apps.forEach(a => {
    if (a.block && a.block.p_distress != null) f.screened++; else f.held++;
    if (!officerCall(a.id)) f.newWaiting++;
    place(officerCall(a.id), false);   /* a new applicant is never approved by the score alone */
  });
  return f;
}
const rmShort = v => v >= 1e6 ? `RM${(v / 1e6).toFixed(2)}m` : `RM${Math.round(v / 1e3)}k`;
const FUNNEL_TIP = {approve: "Approved by the score with no officer override, or by an officer",
  review: "Still waiting for an officer: score declines not yet confirmed, held-back cases, field visits and new applicants",
  decline: "Declines an officer confirmed; the score's own declines are not final until then"};
function funnelTile(f){
  const parts = [["approve", f.approve, "approved"], ["review", f.review, "in review"], ["decline", f.decline, "rejected"]];
  const bar = parts.filter(([, v]) => v).map(([k, v, t]) =>
    `<i class="fn-seg ${kindCls(k)}" style="flex-grow:${v}" title="${v.toLocaleString()} ${t}"></i>`).join("");
  return `<div class="w wide funnel"><span class="k">Applications</span>
    <div class="fn-steps"><span><b>${f.received.toLocaleString()}</b> received</span><span class="fn-arr" aria-hidden="true">›</span>
      <span title="${f.held} held back: the score could not read them, so they went straight to an officer"><b>${f.screened.toLocaleString()}</b> pre-screened by the score</span></div>
    <div class="fn-bar" role="img" aria-label="${parts.map(([, v, t]) => `${v} ${t}`).join(", ")}">${bar}</div>
    ${chips(parts.map(([k, v, t]) => [k, `<span title="${esc(FUNNEL_TIP[k])}">${v.toLocaleString()} ${t}</span>`]))}</div>`;
}

function landingUnderwriter(){
  const P = state.portfolio, q = todoQueue(), done = reviewed(), left = q.filter(p => !done.has(p.plot)), nd = nDeclined();
  const g = {}; left.forEach(p => { const k = todoGroup(p); g[k] = (g[k] || 0) + 1; });
  const F = applicationFunnel(), waiting = left.length + F.newWaiting;
  const principal = ((P.holdout_policy || {}).terms || {}).principal_rm ?? 3000;
  return {
    label:"Decide · Before planting",
    lead:`<div class="big">${waiting || "All"} <small>${waiting ? `farmer${waiting === 1 ? "" : "s"} to review` : "reviewed"}</small></div>
      <span class="sub">of ${F.received} applications</span>
      ${chips([["new", `${F.newWaiting} new applicant${F.newWaiting === 1 ? "" : "s"}`], ["review", `${g.held || 0} held back`], ["record", `${g.record || 0} record incomplete`], ["decline", `${g.declined || 0} declined`]].filter(([, t]) => !t.startsWith("0 ")))}
      <div class="land-acts">${startBtn(left, q)}${window.CANOPY_STATIC ? "" : `<a class="btn pill-btn" href="#/new">+ New applicant</a><a class="btn pill-btn outline-btn" href="#/plot">${PEN_SVG}Check a new plot</a>`}</div>`,
    tiles: tile(`<span title="An approved loan is taken as paid out at planting, at the illustrative loan size: the prototype has no disbursement records">Loans disbursed</span>`,
               `${rmShort(F.approve * principal)} <small>${F.approve.toLocaleString()} loans</small>`, null,
               `Average loan RM${principal.toLocaleString()}`)   /* every loan is the placeholder size until real amounts exist */
      + tile("Decline", esc(policyName()), null, `${nd} of ${P.n_scored} farmers`)
      + funnelTile(F),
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
