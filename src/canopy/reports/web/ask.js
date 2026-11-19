/* Second opinion (2026-11-19; replaced "Ask about this case", which read as too vague). One section under the step
 * buttons. When the decision holds up it says so in one quiet line; when something on the page deserves a second look
 * (a decision that rests on simulated phone data, a close call, a recent bad season under an approval, a decline with a
 * clean record) it says so in one sentence, with up to three evidence chips that take the officer to the evidence and
 * highlight it, one thing to check, and what it couldn't see. It never recommends a different decision.
 *
 * Built from the case facts the page already shows (askFacts). With an Anthropic API key on the server, POST /api/ask
 * has Claude write it from those same facts (labelled AI); without one, fixed rules over the data write it (Sample). */

const askState = {plot:null, facts:null, op:null, why:false, mode:"sample", lit:null};

/* Everything the answers may use: only what the officer can see on this case. */
function askFacts(c, p, d, app, parts, scored){
  const n = state.portfolio.n_scored, nd = nDeclined(), on = phoneOn() && scored && !!app;
  const top = scored ? [...c.contributions].filter(s => !isConstant(c, s.feature)).sort((a, b) => Math.abs(b.logodds) - Math.abs(a.logodds)).slice(0, 3) : [];
  const moving = on && !noPhoneData(app) ? parts.filter(x => !phoneTypical(x.v)).sort((a, b) => Math.abs(b.v) - Math.abs(a.v)).slice(0, 3) : [];
  return {
    plot:c.plot, decision:d, scored, n, declined:nd,
    sat_rank: scored ? p.sat_rank : null, final_rank: scored ? (on ? p.risk_rank : p.sat_rank) : null,
    phone_used:on, no_smartphone: !!(app && noPhoneData(app)), held_reason: scored ? null : (p.route_reasons || null),
    seasons: c.history.map(h => ({ref:`season:${h.window_start}`, from:h.window_start, to:h.window_end,
      outcome: h.excluded_from_training ? "excluded" : h.distress ? "bad" : "normal", why: h.distress ? h.reasons.map(r => REASONS[r] || r) : []})),
    drivers: top.map(s => ({ref:s.feature.startsWith("radar_") ? `window:${s.feature.split("_")[1]}_${s.feature.split("_")[2]}` : `driver:${s.feature}`,
      label:fname(s.feature), effect: s.logodds > 0 ? "raises risk" : "lowers risk"})),
    phone_reasons: moving.map(x => ({ref:`phone:${x.q.f}`, label:plainReason(x.q, app), effect: x.v > 0 ? "raises risk" : "lowers risk"})),
    /* the plot and the applicant, for a concrete next step on held-back blocks */
    last_planting: c.events.length ? c.events.map(e => e.transplant_date).sort().pop() : null,
    cropland_pct: c.cropland_pct ?? null,
    farmer: app ? {id:app.farmer_id, took_over: app.held_since || null, sim_other: !!app.sim_other,
      no_phone: app.phone_use_frequency === 0, days_since_topup: app.days_since_last_topup ?? null} : null,
  };
}

/* ---------- Sample: fixed rules over the facts ---------- */
const askCite = (ref, label) => ({ref, label});
const seasonName = s => `${monthYear(s.from)} season`;
function opinionSample(F){
  const counted = F.seasons.filter(s => s.outcome !== "excluded"), bad = counted.filter(s => s.outcome === "bad"), last = counted[counted.length - 1];
  const drv = F.drivers[0], drvCite = drv ? [askCite(drv.ref, drv.label)] : [], win = drv ? drv.label.replace(/^Radar, /, "") : "";
  if (!F.scored) return heldOpinion(F, counted);
  const nd = F.declined, sat = F.sat_rank, fin = F.final_rank, inZone = fin <= nd, satZone = sat <= nd;
  const rank = askCite("rank", `Rank ${sat} → ${fin}`), near = Math.max(5, Math.round(F.n * 0.02));
  if (F.phone_used && !F.no_smartphone && inZone !== satZone) return {agrees:false,
    say:`${F.decision === "approve" ? "Approval" : "Decline"} rests on phone data: satellite alone would ${satZone ? "decline" : "approve"} at rank ${sat}.`,
    cites:[rank, ...F.phone_reasons.slice(0, 1).map(x => askCite(x.ref, x.label)), ...drvCite].slice(0, 3),
    check: drv ? `Phone data is simulated; look at ${win} on the radar too.` : "Phone data is simulated; weigh it with the season record."};
  if (Math.abs(fin - nd) <= near) return {agrees:false,
    say:`Close call: rank ${fin} is ${Math.abs(fin - nd) || "right on"}${fin === nd ? "" : ` place${Math.abs(fin - nd) === 1 ? "" : "s"} ${inZone ? "inside" : "outside"}`} the decline line (riskiest ${nd}).`,
    cites:[rank, ...drvCite], check: drv ? `Look at ${win} on the radar.` : "Look at the season record."};
  if (F.decision === "approve" && last && last.outcome === "bad") return {agrees:false,
    say:`Approved, but the latest season (${monthYear(last.from)}) was ${last.why.join(", ") || "bad"}.`,
    cites:[askCite(last.ref, `${seasonName(last)}: bad`), rank], check:"Ask the farmer what happened that season."};
  if (F.decision === "decline" && !bad.length) return {agrees:false,
    say:`Declined with no bad season on record; the risk comes from ${drv ? drv.label : "the radar pattern"}.`,
    cites:[...drvCite, rank], check: drv ? `Look at the ${win} photos in Step 1.` : "Look at the monthly photos in Step 1."};
  return {agrees:true,
    say: F.decision === "decline"
      ? `Decline is consistent: ${bad.length} bad season${bad.length === 1 ? "" : "s"} in ${counted.length}${drv ? `, and ${drv.label} raises risk most` : ""}.`
      : `Approval is consistent: ${counted.length - bad.length} of ${counted.length} seasons normal, and rank ${fin} is ${fin - nd} places clear of the decline line.`,
    cites: F.decision === "decline" ? [...bad.slice(-2).map(s => askCite(s.ref, `${seasonName(s)}: bad`)), ...drvCite].slice(0, 3) : [rank, ...(last ? [askCite(last.ref, `${seasonName(last)}: normal`)] : [])],
    check:""};
}

/* Held back: a concrete next step from the plot's record and what is known about the applicant. */
function heldOpinion(F, counted){
  const ok = counted.filter(s => s.outcome === "normal").length, fm = F.farmer, who = fm ? fm.id : "The farmer";
  const cites = counted.slice(-2).map(s => askCite(s.ref, `${seasonName(s)}: ${s.outcome}`));
  const contact = !fm ? "" : fm.took_over ? ` ${who} took the block over in ${monthYear(fm.took_over)}; ask whether they have planted since.`
    : fm.sim_other ? ` ${who}'s SIM is in someone else's name, so confirm on site who farms it.`
    : fm.no_phone ? ` ${who} has no phone on record, so the visit has to be arranged in person.`
    : fm.days_since_topup != null && fm.days_since_topup <= 30 ? ` ${who}'s number is active, so call ahead to arrange it.` : "";
  const crop = F.cropland_pct != null && F.cropland_pct < 90 ? ` The land-cover map shows only ${Math.round(F.cropland_pct)}% cropland.` : "";
  if (F.held_reason && /^no planting flood/.test(F.held_reason)) return {agrees:null, head:"Field visit recommended",
    say:`Send someone to the field: no planting seen since ${F.last_planting ? monthYear(F.last_planting) : "the record began"}${ok ? `, after ${ok} normal season${ok === 1 ? "" : "s"} before that` : ""}, so it may no longer be farmed as paddy.${crop}${contact}`,
    cites, check:"On site: planted, fallow, or no longer paddy?"};
  const m = F.held_reason && F.held_reason.match(/^only (\d+) completed/), k = m ? +m[1] : null;
  if (k != null) return {agrees:null, head:"Too new to score",
    say:`${k === 0 ? "No completed season on record yet" : `Only ${k} completed season${k === 1 ? "" : "s"} on record`}, too few to score. Decide on a field visit and the farmer's own records, or wait one more season.${contact}`,
    cites, check:"Ask for last season's harvest or sales records."};
  return {agrees:null, head:"Needs a person", say:`${F.held_reason ? F.held_reason.split(";")[0].replace(/^./, c => c.toUpperCase()) : "Not scored"}.${contact}`,
    cites, check:"Visit the field before deciding."};
}

/* ---------- the section ---------- */
function askSection(c, p, d, app, parts, scored){
  if (!aiOn()) return "";   /* switched off in Options */
  const F = askFacts(c, p, d, app, parts, scored), key = JSON.stringify(F);
  if (askState.key !== key){ askState.key = key; askState.plot = c.plot; askState.why = false; askState.lit = null; askState.mode = "sample"; askState.op = opinionSample(F); }
  askState.facts = F;
  return `<section class="ask" id="ask" aria-label="Second opinion">${askInner()}</section>`;
}
/* A small spark marks the AI's section, so it never reads as part of the record. */
const ASK_SPARK = `<svg class="ask-spark" viewBox="0 0 16 16" width="15" height="15" aria-hidden="true"><path d="M8 1.2c.4 2.9 1.6 4.4 4.4 5.1-2.8.7-4 2.2-4.4 5.1-.4-2.9-1.6-4.4-4.4-5.1C6.4 5.6 7.6 4.1 8 1.2z" fill="currentColor"/><path d="M13 10.4c.2 1.2.7 1.8 1.8 2.1-1.1.3-1.6.9-1.8 2.1-.2-1.2-.7-1.8-1.8-2.1 1.1-.3 1.6-.9 1.8-2.1z" fill="currentColor" opacity=".6"/></svg>`;
const askBadge = () => `${ASK_SPARK}<span class="ask-badge">${askState.mode === "ai" ? "AI" : "Sample"}</span>`;
const askCites = list => list.length ? `<div class="ask-cites">${list.map((x, i) =>
  `<button type="button" class="ask-cite" data-cite="${esc(x.ref)}" aria-pressed="${askState.lit === x.ref}"><i>${i + 1}</i>${esc(x.label)}</button>`).join("")}</div>` : "";
function askInner(){
  const O = askState.op;
  if (O.agrees) return `<div class="ask-h">${askBadge()}<span>Second opinion</span>
      <span class="ask-ok"><b>✓</b> Agrees with the decision</span><button type="button" class="ask-why" data-why aria-expanded="${askState.why}">${askState.why ? "Hide" : "Why"}</button>
</div>
    ${askState.why ? `<div class="ask-a"><p>${esc(O.say)}</p>${askCites(O.cites)}</div>` : ""}`;
  return `<div class="ask-h">${askBadge()}<span>Second opinion · ${O.head || "One thing to check"}</span></div>
    <div class="ask-a"><p>${esc(O.say)}</p>${askCites(O.cites)}
      ${O.check ? `<span class="ask-check"><b>Check:</b> ${esc(O.check)}</span>` : ""}</div>`;
}
function askRedraw(){ const el = document.getElementById("ask"); if (el) el.innerHTML = askInner(); }

/* Live second opinion when the server has a key; otherwise the sample stays. Fetched once per case as it opens. */
async function askLive(){
  if (window.CANOPY_STATIC || askState.tried === askState.key) return;
  const key = askState.tried = askState.key;
  try {
    const r = await fetch("/api/ask", {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(askState.facts)});
    if (!r.ok) return;
    const j = await r.json();
    if (askState.key !== key || j.plot !== askState.facts.plot || typeof j.say !== "string") return;
    const F = askState.facts, refs = new Set(["rank", ...F.seasons.map(s => s.ref), ...F.drivers.map(x => x.ref), ...F.phone_reasons.map(x => x.ref)]);
    askState.op = {agrees: F.scored ? !!j.agrees : null, head: F.scored ? "" : "Needs a person", say:j.say, check:j.check || "",
      cites:(j.cites || []).filter(c => refs.has(c.ref)).slice(0, 3)};
    askState.mode = "ai"; askRedraw();
  } catch(e){ /* no key or offline: keep the sample */ }
}

/* Evidence chips: go to the evidence (switching step, opening its fold) and highlight it. */
function askTarget(ref){
  if (ref === "rank") return document.querySelector(".ranks");
  if (ref.startsWith("season:")) return document.querySelector(`.seasons [data-season="${CSS.escape(ref)}"]`) || document.querySelector(`#radar [data-ref="${CSS.escape(ref)}"]`);
  if (ref.startsWith("window:")) return document.getElementById("radar");
  if (ref.startsWith("phone:")) return document.querySelector(`.rsn [data-ref="${CSS.escape(ref)}"]`) || document.querySelector(`.ph-case [data-ref="${CSS.escape(ref)}"]`);
  if (ref.startsWith("driver:")) return document.getElementById("wf");
  return null;
}
function askClearLit(){
  document.querySelectorAll(".ask-lit").forEach(e => e.classList.remove("ask-lit"));
  document.querySelectorAll(".ask-band").forEach(e => e.remove());
}
function askShow(ref){
  askClearLit();
  if (askState.lit === ref){ askState.lit = null; askRedraw(); return; }
  askState.lit = ref; askRedraw();
  const t = askTarget(ref);
  if (!t) return;
  const pane = t.closest(".step-pane");
  if (pane) setCaseStep(+pane.dataset.pane);
  const fold = t.closest("details"); if (fold) fold.open = true;
  if (ref.startsWith("window:")){
    const [a, b] = ref.slice(7).split("_"), svg = t.querySelector("svg");
    if (svg){ const r = document.createElementNS(SVGNS, "rect");
      r.setAttribute("class", "ask-band"); r.setAttribute("x", caseX(a)); r.setAttribute("width", Math.max(4, caseX(b) - caseX(a)));
      r.setAttribute("y", 14); r.setAttribute("height", 220); svg.insertBefore(r, svg.firstChild.nextSibling); }
  } else t.classList.add("ask-lit");
  t.scrollIntoView({behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block:"center"});
  clearTimeout(askState.fade);
  askState.fade = setTimeout(() => { if (askState.lit === ref){ askClearLit(); askState.lit = null; askRedraw(); } }, 4000);
}
function wireAsk(){
  const el = document.getElementById("ask");
  if (!el) return;
  el.addEventListener("click", e => {
    const w = e.target.closest("[data-why]"), c = e.target.closest("[data-cite]");
    if (w){ askState.why = !askState.why; askClearLit(); askState.lit = null; askRedraw(); }
    else if (c) askShow(c.dataset.cite);
  });
  askLive();
}
