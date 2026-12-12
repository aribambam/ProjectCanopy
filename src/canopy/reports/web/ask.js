/* Second opinion (2026-11-19; replaced "Ask about this case", which read as too vague). Since 2026-11-20 the officer
 * decides first (Approve, Decline or Field visit, at the end of Step 2) and the second opinion then answers that call,
 * so the AI never speaks before the officer has looked at the evidence. It compares the call with the score's own. When the decision holds up it says so, with the reason; when something on the page deserves a second look
 * (a decision that rests on simulated phone data, a close call, a recent bad season under an approval, a decline with a
 * clean record) it says so in one sentence, with up to three evidence chips that take the officer to the evidence and
 * highlight it, one thing to check, and what it couldn't see. It never recommends a different decision.
 *
 * Built from the case facts the page already shows (askFacts). With an Anthropic API key on the server, POST /api/ask
 * has Claude write it from those same facts; while it works the section shows "Reading the case…" over shimmering
 * lines (10 Dec: no sample text flashing first). Without a key, or if the call fails, fixed rules over the data write
 * it, marked "Sample answer". */

const askState = {plot:null, facts:null, op:null, mode:"sample", lit:null};

/* Everything the answers may use: only what the officer can see on this case. */
function askFacts(c, p, d, app, parts, scored, call){
  const n = state.portfolio.n_scored, nd = nDeclined(), on = phoneOn() && scored && !!app;
  const top = scored ? [...c.contributions].filter(s => !isConstant(c, s.feature)).sort((a, b) => Math.abs(b.logodds) - Math.abs(a.logodds)).slice(0, 3) : [];
  const moving = on && !noPhoneData(app) ? parts.filter(x => !phoneTypical(x.v)).sort((a, b) => Math.abs(b.v) - Math.abs(a.v)).slice(0, 3) : [];
  return {
    plot:c.plot, new_applicant: isNewId(c.plot), decision: call === "visit" ? "field visit" : call, score_decision: scored ? d : "held back", scored, n, declined:nd,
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
    /* fields the officer saved to the case (saved.js): their own planting record and field rank */
    officer_fields: ((ownFields[c.plot] || {}).fields || []).map(f => ({ref:`officer:${f.no}`, field:f.no, ha:f.area_ha,
      planted:f.planting.planted, seasons_read:f.planting.decided, field_rank:f.score.field_rank ?? null, of_fields:f.score.n_fields ?? null,
      not_scored: f.score.p_distress == null ? heldShort(f.score.route_reasons) : null, outside_block: f.in_block === false})),
    outside_share: (() => { const F = (ownFields[c.plot] || {}).farm; return F && F.outside_n ? Math.round(F.outside_ha / F.ha * 100) / 100 : 0; })(),
    farmer: app ? {id:app.farmer_id, took_over: app.held_since || null, sim_other: !!app.sim_other,
      no_phone: app.phone_use_frequency === 0, days_since_topup: app.days_since_last_topup ?? null} : null,
  };
}

/* ---------- Sample: fixed rules over the facts ---------- */
const askCite = (ref, label) => ({ref, label});
const seasonName = s => `${monthYear(s.from)} season`;
function scoreOpinion(F){
  const counted = F.seasons.filter(s => s.outcome !== "excluded"), bad = counted.filter(s => s.outcome === "bad"), last = counted[counted.length - 1];
  const drv = F.drivers[0], drvCite = drv ? [askCite(drv.ref, drv.label)] : [], win = drv ? drv.label.replace(/^Radar, /, "") : "";
  if (!F.scored) return heldOpinion(F, counted);
  const out = (F.officer_fields || []).filter(f => f.outside_block);
  if (out.length && F.outside_share >= 0.25) return {agrees:false, 
    say:`${Math.round(F.outside_share * 100)}% of the farm lies outside the block the score reads, so the ${F.score_decision} rests on part of the land.`,
    cites: out.slice(0, 2).map(f => askCite(f.ref, `Field ${f.field}: planted ${f.planted} of ${f.seasons_read}`)),
    check:"Weigh those fields’ own planting records, or visit them."};
  const nd = F.declined, sat = F.sat_rank, fin = F.final_rank, inZone = fin <= nd, satZone = sat <= nd;
  const rank = askCite("rank", `Rank ${sat} → ${fin}`), near = Math.max(5, Math.round(F.n * 0.02));
  if (F.phone_used && !F.no_smartphone && inZone !== satZone) return {agrees:false,
    say:`${F.score_decision === "approve" ? "Approval" : "Decline"} rests on phone data: satellite alone would ${satZone ? "decline" : "approve"} at rank ${sat}.`,
    cites:[rank, ...F.phone_reasons.slice(0, 1).map(x => askCite(x.ref, x.label)), ...drvCite].slice(0, 3),
    check: drv ? `Phone data is simulated; look at ${win} on the radar too.` : "Phone data is simulated; weigh it with the season record."};
  if (Math.abs(fin - nd) <= near) return {agrees:false,
    say:`Close call: rank ${fin} is ${Math.abs(fin - nd) || "right on"}${fin === nd ? "" : ` place${Math.abs(fin - nd) === 1 ? "" : "s"} ${inZone ? "inside" : "outside"}`} the decline line (riskiest ${nd}).`,
    cites:[rank, ...drvCite], check: drv ? `Look at ${win} on the radar.` : "Look at the season record."};
  if (F.score_decision === "approve" && last && last.outcome === "bad") return {agrees:false,
    say:`Approved, but the latest season (${monthYear(last.from)}) was ${last.why.join(", ") || "bad"}.`,
    cites:[askCite(last.ref, `${seasonName(last)}: bad`), rank], check:"Ask the farmer what happened that season."};
  if (F.score_decision === "decline" && !bad.length) return {agrees:false,
    say:`Declined with no bad season on record; the risk comes from ${drv ? drv.label : "the radar pattern"}.`,
    cites:[...drvCite, rank], check: drv ? `Look at the ${win} photos in Step 1.` : "Look at the monthly photos in Step 1."};
  return {agrees:true,
    say: F.score_decision === "decline"
      ? `Decline is consistent: ${bad.length} bad season${bad.length === 1 ? "" : "s"} in ${counted.length}${drv ? `, and ${drv.label} raises risk most` : ""}.`
      : `Approval is consistent: ${counted.length - bad.length} of ${counted.length} seasons normal, and rank ${fin} is ${fin - nd} places clear of the decline line.`,
    cites: F.score_decision === "decline" ? [...bad.slice(-2).map(s => askCite(s.ref, `${seasonName(s)}: bad`)), ...drvCite].slice(0, 3) : [rank, ...(last ? [askCite(last.ref, `${seasonName(last)}: normal`)] : [])],
    check:""};
}

/* The officer's call against the score's. Same call: the opinion on the score stands. A different call: say where the
 * score sits and keep any point that supports the officer. Field visit on a scored block: fair when something deserves a
 * look; otherwise say the record looks clear. Held back: a visit agrees; any other call gets the concrete next step. */
function opinionSample(F){
  const O = scoreOpinion(F), call = F.decision, model = F.score_decision;
  if (!F.scored) return {...O, agrees: call === "field visit"};
  if (call === model) return O;
  if (call === "field visit") return O.agrees
    ? {agrees:false, say:`The record supports the score's ${model === "approve" ? "approval" : "decline"}, so a visit may not add much.`,
       cites:O.cites, check:"If you still visit, note why in the case notes."}
    : {...O, agrees:true};
  const fin = F.final_rank, nd = F.declined;
  return {agrees:false, 
    say:`The score would ${model} this ${F.new_applicant ? "applicant" : "block"}: rank ${fin} is ${fin <= nd ? "inside" : "outside"} the decline line (riskiest ${nd}).${O.agrees ? "" : ` ${O.say}`}`,
    cites:O.cites, check:"Write your reason in the case notes."};
}

/* Held back: a concrete next step from the plot's record and what is known about the applicant. */
function heldOpinion(F, counted){
  const ok = counted.filter(s => s.outcome === "normal").length, fm = F.farmer, who = fm ? whoShort(F.plot) : "The farmer";
  const cites = counted.slice(-2).map(s => askCite(s.ref, `${seasonName(s)}: ${s.outcome}`));
  const contact = !fm ? "" : fm.took_over ? ` ${who} took the block over in ${monthYear(fm.took_over)}; ask whether they have planted since.`
    : fm.sim_other ? ` ${who}'s SIM is in someone else's name, so confirm on site who farms it.`
    : fm.no_phone ? ` ${who} has no phone on record, so the visit has to be arranged in person.`
    : fm.days_since_topup != null && fm.days_since_topup <= 30 ? ` ${who}'s number is active, so call ahead to arrange it.` : "";
  const crop = F.cropland_pct != null && F.cropland_pct < 90 ? ` The land-cover map shows only ${Math.round(F.cropland_pct)}% cropland.` : "";
  const of = F.officer_fields || [], ofP = of.reduce((a, f) => a + f.planted, 0), ofN = of.reduce((a, f) => a + f.seasons_read, 0);
  const offLine = of.length ? ` The officer’s ${of.length} field${of.length === 1 ? "" : "s"} planted ${ofP} of ${ofN} seasons.` : "";
  if (of.length) cites.unshift(askCite(of[0].ref, `Field ${of[0].field}: planted ${of[0].planted} of ${of[0].seasons_read}`));
  if (F.held_reason && /^no planting flood/.test(F.held_reason)) return {agrees:null, 
    say:`Send someone to the field: no planting seen since ${F.last_planting ? monthYear(F.last_planting) : "the record began"}${ok ? `, after ${ok} normal season${ok === 1 ? "" : "s"} before that` : ""}, so it may no longer be farmed as paddy.${crop}${offLine}${contact}`,
    cites, check:"On site: planted, fallow, or no longer paddy?"};
  const m = F.held_reason && F.held_reason.match(/^only (\d+) completed/), k = m ? +m[1] : null;
  if (k != null) return {agrees:null, 
    say:`${k === 0 ? "No completed season on record yet" : `Only ${k} completed season${k === 1 ? "" : "s"} on record`}, too few to score. Decide on a field visit and the farmer's own records, or wait one more season.${contact}`,
    cites, check:"Ask for last season's harvest or sales records."};
  return {agrees:null, say:`${F.held_reason ? F.held_reason.split(";")[0].replace(/^./, c => c.toUpperCase()) : "Not scored"}.${contact}`,
    cites, check:"Visit the field before deciding."};
}

/* ---------- the section ---------- */
function askSection(c, p, d, app, parts, scored, call){
  if (!aiOn() || !call) return "";   /* switched off in Options, or no call yet */
  const F = askFacts(c, p, d, app, parts, scored, call), key = JSON.stringify(F);
  if (askState.key !== key){ askState.key = key; askState.plot = c.plot; askState.lit = null; askState.mode = askWaits() ? "thinking" : "sample"; askState.op = opinionSample(F); askState.fresh = false; }
  askState.facts = F;
  return `<section class="ask${askState.mode === "thinking" ? " thinking" : ""}" id="ask" aria-label="AI opinion" aria-busy="${askState.mode === "thinking"}">${askInner()}</section>`;
}
/* Wait for Claude unless the server is known to have no key (or this is the static copy, which has no server). */
const askWaits = () => !window.CANOPY_STATIC && askState.live !== false;
/* A small spark marks the AI's section, so it never reads as part of the record. */
const ASK_SPARK = `<svg class="ask-spark" viewBox="0 0 16 16" width="15" height="15" aria-hidden="true"><path d="M8 1.2c.4 2.9 1.6 4.4 4.4 5.1-2.8.7-4 2.2-4.4 5.1-.4-2.9-1.6-4.4-4.4-5.1C6.4 5.6 7.6 4.1 8 1.2z" fill="currentColor"/><path d="M13 10.4c.2 1.2.7 1.8 1.8 2.1-1.1.3-1.6.9-1.8 2.1-.2-1.2-.7-1.8-1.8-2.1 1.1-.3 1.6-.9 1.8-2.1z" fill="currentColor" opacity=".6"/></svg>`;
const askCites = list => list.length ? `<div class="ask-cites">${list.map((x, i) =>
  `<button type="button" class="ask-cite" data-cite="${esc(x.ref)}" aria-pressed="${askState.lit === x.ref}"><i>${i + 1}</i>${esc(x.label)}</button>`).join("")}</div>` : "";
/* One layout for every case (2026-11-20): the verdict sits on the right of the heading, the reasoning always shows.
 * Officers who don't want it switch it off in Options. */
/* Two verdicts only (10 Dec): "Agrees with you" or "One thing to check"; the sentence below says what and why. */
function askInner(){
  if (askState.mode === "thinking") return `<div class="ask-h">${ASK_SPARK}<span>AI opinion</span><span class="ask-wait" role="status">Reading the case…</span></div>
    <div class="ask-a ask-skel" aria-hidden="true"><i></i><i></i><i></i></div>`;
  const O = askState.op, ok = O.agrees === true;
  const verdict = ok ? `<span class="ask-v ok"><b aria-hidden="true">✓</b> Agrees with you</span>`
    : `<span class="ask-v look">One thing to check</span>`;
  const note = askState.mode === "sample" ? `<span class="ask-note">Sample answer</span>` : "";
  return `<div class="ask-h">${ASK_SPARK}<span>AI opinion</span>${note}${verdict}</div>
    <div class="ask-a${askState.fresh ? " ask-in" : ""}"><p>${esc(O.say)}</p>${askCites(O.cites)}
      ${O.check ? `<span class="ask-check"><b>Check:</b> ${esc(O.check)}</span>` : ""}</div>`;
}
function askRedraw(){
  const el = document.getElementById("ask");
  if (!el) return;
  el.classList.toggle("thinking", askState.mode === "thinking");
  el.setAttribute("aria-busy", askState.mode === "thinking");
  el.innerHTML = askInner();
  askState.fresh = false;   /* the answer rises in once, not on every later redraw */
}

/* Live second opinion when the server has a key; otherwise the sample stays. Fetched once per case as it opens. */
async function askLive(){
  if (window.CANOPY_STATIC || askState.tried === askState.key) return;
  const key = askState.tried = askState.key;
  const toSample = () => { if (askState.key === key && askState.mode === "thinking"){ askState.mode = "sample"; askState.fresh = true; askRedraw(); } };
  try {
    if (askState.live == null) askState.live = !!(await getJSON("/api/ask/status")).live;
    if (!askState.live) return toSample();
    const r = await fetch("/api/ask", {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(askState.facts)});
    if (!r.ok) return toSample();
    const j = await r.json();
    if (askState.key !== key) return;
    if (j.plot !== askState.facts.plot || typeof j.say !== "string") return toSample();
    const F = askState.facts, refs = new Set(["rank", ...F.seasons.map(s => s.ref), ...F.drivers.map(x => x.ref), ...F.phone_reasons.map(x => x.ref)]);
    askState.op = {agrees:!!j.agrees, say:j.say, check:j.check || "",
      cites:(j.cites || []).filter(c => refs.has(c.ref)).slice(0, 3)};
    askState.mode = "ai"; askState.fresh = true; askRedraw();
  } catch(e){ toSample(); }   /* offline or an error: the sample answers instead */
}

/* Evidence chips: go to the evidence (switching step, opening its fold) and highlight it. */
function askTarget(ref){
  if (ref === "rank") return document.querySelector(".ranks") || document.querySelector('[data-ref="rank"]');
  if (ref.startsWith("season:")) return document.querySelector(`.seasons [data-season="${CSS.escape(ref)}"]`) || document.querySelector(`#radar [data-ref="${CSS.escape(ref)}"]`);
  if (ref.startsWith("window:")) return document.getElementById("radar");
  if (ref.startsWith("phone:")) return document.querySelector(`.rsn [data-ref="${CSS.escape(ref)}"]`) || document.querySelector(`.fr-tbl [data-ref="${CSS.escape(ref)}"]`) || document.querySelector(`.ph-case [data-ref="${CSS.escape(ref)}"]`);
  if (ref.startsWith("driver:")) return document.getElementById("wf");
  if (ref.startsWith("officer:")) return document.querySelector(`.own-tbl [data-ref="${CSS.escape(ref)}"]`);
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
  const pane = t.closest(".step-pane"), from = caseStep.n, away = !!pane && +pane.dataset.pane !== from;
  if (away){ setCaseStep(+pane.dataset.pane); askBack(from); }
  const fold = t.closest("details"); if (fold) fold.open = true;
  if (ref.startsWith("window:")){
    const [a, b] = ref.slice(7).split("_"), svg = t.querySelector("svg");
    if (svg){ const r = document.createElementNS(SVGNS, "rect");
      r.setAttribute("class", "ask-band"); r.setAttribute("x", caseX(a)); r.setAttribute("width", Math.max(4, caseX(b) - caseX(a)));
      r.setAttribute("y", 14); r.setAttribute("height", 220); svg.insertBefore(r, svg.firstChild.nextSibling); }
  } else t.classList.add("ask-lit");
  t.scrollIntoView({behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block:"center"});
  clearTimeout(askState.fade);
  if (away || document.getElementById("ask-back")) return;   /* visiting another step: the highlight stays until the officer goes back */
  askState.fade = setTimeout(() => { if (askState.lit === ref){ askClearLit(); askState.lit = null; askRedraw(); } }, 4000);
}
/* Evidence on the other step: a floating "Back to your decision" takes the officer back to the second opinion. */
function askBack(step){
  if (document.getElementById("ask-back")) return;
  const b = document.createElement("button");
  b.type = "button"; b.id = "ask-back"; b.className = "ask-back"; b.dataset.to = step;
  b.innerHTML = `${ASK_SPARK}Back to your decision`;
  b.addEventListener("click", () => {
    askClearLit(); askState.lit = null; b.remove(); setCaseStep(step); askRedraw();
    const a = document.getElementById("ask");
    if (a) a.scrollIntoView({behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block:"center"});
  });
  $app.appendChild(b);
}
function wireAsk(){
  const el = document.getElementById("ask");
  if (!el) return;
  el.addEventListener("click", e => {
    const c = e.target.closest("[data-cite]");
    if (c) askShow(c.dataset.cite);
  });
  askLive();
}

/* ---------- the officer's decision (2026-11-20) ---------- */
/* Kept on the server since 23 Nov (/api/officer-calls; the decisions table of data/notes/canopy.db), signed with the officer's name,
 * so every browser sees the same decision and it reaches the full table; a change is a new entry, the history stays.
 * Until then they lived in one browser: those are copied over once, on first load. The saved online copy has no
 * server and keeps them in the browser. A call also marks the case reviewed. Nothing is sent to the farmer. */
const CALL_KEY = "canopy.officerCall";
const CALLS = [["approve", "Approve"], ["decline", "Decline"], ["visit", "Field visit"]];
const CALL_DONE = {approve:"Approved", decline:"Declined", visit:"Field visit"};
const calls = {data:{}};
function browserCalls(){
  try {
    const m = JSON.parse(localStorage.getItem(CALL_KEY)) || {};
    return Object.fromEntries(Object.entries(m).map(([n, v]) => [n, typeof v === "string" ? {k:v, at:null} : v]));
  } catch(e){ return {}; }
}
async function loadOfficerCalls(){
  if (window.CANOPY_STATIC){ calls.data = browserCalls(); return; }
  try { calls.data = await getJSON("/api/officer-calls"); } catch(e){ calls.data = {}; return; }
  const local = browserCalls(), todo = Object.entries(local).filter(([n]) => !calls.data[n]);
  if (!Object.keys(local).length) return;
  for (const [n, v] of todo){
    try { await postJSON(`/api/plots/${encodeURIComponent(n)}/call`, {call:v.k, author:officer() || "Earlier, in this browser", browser_date:v.at}); }
    catch(e){ /* a case that no longer exists: dropped */ }
  }
  try { localStorage.removeItem(CALL_KEY); } catch(e){}
  try { calls.data = await getJSON("/api/officer-calls"); } catch(e){}
}
const officerEntry = name => calls.data[name] || null;
const officerCall = name => (officerEntry(name) || {}).k || null;
/* Saves the decision (or clears it with null), with the reason when it goes against the score. Sends the decision this
 * page last showed, so one changed meanwhile (another tab, another officer) is refused and shown, not overwritten.
 * Returns false if it couldn't be saved; the page stays as it was. */
async function setOfficerCall(name, v, reason){
  if (window.CANOPY_STATIC){
    v ? calls.data[name] = {k:v, at:new Date().toISOString().slice(0, 10)} : delete calls.data[name];
    try { localStorage.setItem(CALL_KEY, JSON.stringify(calls.data)); } catch(e){}
    if (v && window.decisionTick) decisionTick(v);
    return true;
  }
  const who = await officerName();
  if (!who) return false;
  try { await postJSON(`/api/plots/${encodeURIComponent(name)}/call`, {call:v, author:who, expect:officerCall(name), ...(reason ? {reason} : {})}); }
  catch(e){
    await loadOfficerCalls();   /* show what is there now (a decision made elsewhere) */
    sheetMsg(`Not saved: ${e.message}`);
    return false;
  }
  try { localStorage.setItem(OFFICER_KEY, who); } catch(e){}
  v ? calls.data[name] = {k:v, at:new Date().toISOString(), by:who, ...(reason ? {why:reason} : {})} : delete calls.data[name];
  if (v && window.decisionTick) decisionTick(v);   /* a check mark once the decision is saved (anim.js, 8 Dec) */
  return true;
}
/* A message on the decision sheet, read out by screen readers. */
function sheetMsg(t){ const m = document.getElementById("sh-msg"); if (m) m.textContent = t; }
/* A decision against the score needs a reason (pre-UAT 25 Nov): approving what the score declined or held back, or
 * declining what it approved. A field visit needs none. */
function againstScore(name, v){
  const d = askState.ctx ? askState.ctx[2] : null;
  return (v === "approve" && d !== "approve") || (v === "decline" && d === "approve");
}
/* The sign-off sheet (2026-11-20, sampler option C): reads like a credit memo. The officer picks a row, the second
 * opinion answers it, and the case notes sit on the same sheet. Replaced the "Officer" section. */
function decideRows(name){
  const call = officerCall(name), shown = pickedCall(name) || call;
  return CALLS.map(([k, t]) => `<button type="button" class="sh-row sh-${k}" data-call="${k}" role="radio" aria-checked="${shown === k}">
    <span class="sh-r" aria-hidden="true"></span><span class="sh-t">${t}</span>${call === k && shown !== k ? `<span class="sub sh-cur">current decision</span>` : ""}</button>`).join("");
}
/* Choose, then sign (25 Nov, from a UAT tester: a decision should look final). Choosing a row no longer saves it: the
 * officer chooses, reads the second opinion, writes the note, then signs once at the foot of the sheet. Signing saves
 * the note with the decision and opens a confirmation page (#/done/<case>). Withdrawing stays on the sheet. */
const pick = {name:null, v:null};
/* under the rows: withdraw a saved decision, or, after Override with nothing chosen, go back to the score's approval */
const clearLine = name => officerCall(name) && !pickedCall(name) ? `<button type="button" class="linkish" id="sh-withdraw">Withdraw this decision</button>`
  : !officerCall(name) && overrideOpen.has(name) && !pickedCall(name) ? `<button type="button" class="linkish" id="sh-unoverride">Keep the score's approval</button>` : "";
const pickedCall = name => pick.name === name && pick.v && pick.v !== officerCall(name) ? pick.v : null;
function signBar(name){
  const v = pickedCall(name);
  if (!v) return "";   /* nothing to sign yet: the foot stays out of the way until a row is chosen (12 Dec) */
  const was = officerCall(name);
  const label = CALLS.find(([k]) => k === v)[1];
  return `<div class="sh-sign-t"><span class="sh-sign-k">${was ? "Change to" : "Your decision"}</span>
      <span class="sh-t sh-${v}">${label}</span>
      <span class="sub sign-line" data-sign>${signLine()}</span></div>
    <div class="sh-sign-acts"><button type="button" class="btn primary" id="sh-go">Sign and finish</button>
      <button type="button" class="btn ghost" id="sh-undo">Cancel</button></div>`;
}
/* Who signed the decision, and when, and why when it went against the score. */
const decidedBy = name => { const E = officerEntry(name); return E && E.by ? `Decided by ${esc(E.by)}, ${noteTime(E.at)}${E.why ? `. Reason: ${esc(E.why)}` : ""}` : ""; };
/* The case header shows the officer's own decision. Without one: blocks the score approves go through without an officer
 * (they are not in the to-do list), so "Approved by score"; declined and held-back blocks wait for an officer, and say so
 * in the To do list's own words (UAT T3, 4 Dec: the list said "Declined, record incomplete" while the case said "No
 * decision"). Dashed = not final yet. */
const callPill = (k, d, name) => {
  if (k) return `<span class="pill ${k === "visit" ? "visit" : k}">${CALL_DONE[k]}</span>`;
  if (isNewId(name)) return `<span class="pill none">Awaiting officer decision</span>`;   /* a new applicant always needs an officer */
  if (d === "approve") return `<span class="pill approve">Approved by score</span>`;
  if (d === "review") return `<span class="pill review">Held back, awaiting officer</span>`;
  const p = state.portfolio.plots.find(x => x.plot === name);
  return `<span class="pill decline wait">Declined by score, ${p && p.record ? "record incomplete" : "awaiting officer"}</span>`;
};
/* Straight through (2026-11-23): one of the 584 the score approves needs no officer, so its sheet is one line with
 * Override; overriding opens the full choice and the second opinion. Declined and held-back cases, and every new
 * applicant (entered by an officer, on hand-drawn fields and an uploaded or simulated phone record), get the full
 * sheet. Kept open for the visit once overridden. */
const overrideOpen = new Set();
const straightThrough = (name, d) => d === "approve" && !isNewId(name) && !officerCall(name) && !overrideOpen.has(name);
function decideSection(c, p, d, app, parts, scored){
  askState.ctx = [c, p, d, app, parts, scored];
  /* Policy admin (2026-11-20): segregation of duties. Whoever sets the rules sees every decision but signs none. */
  if (isAdmin()){
    const E = officerEntry(c.plot);
    return `<section class="card sheet" id="decide" aria-label="Officer decision"><h2>Officer decision</h2>
      <div class="sh-ro">${E ? `<span class="sh-t sh-${E.k}">${CALL_DONE[E.k]}</span>${E.at ? `<span class="sub">${esc(wbDate(E.at))}</span>` : ""}`
        : `<span class="sh-t">${d === "approve" && !isNewId(c.plot) ? "Approved by score" : "Not decided yet"}</span>`}
        ${E && E.by ? `<span class="sub">by ${esc(E.by)}</span>` : ""}
        <span class="sub sh-why">Read only: decisions are signed by an underwriter.</span></div>
      <div class="sh-notes"><h3>Case notes</h3><div id="notes"><p class="loading">Loading notes…</p></div></div></section>`;
  }
  if (straightThrough(c.plot, d)) return `<section class="card sheet" id="decide" aria-label="Officer decision">
    <h2>Officer decision</h2>
    <div class="sh-auto"><span class="pill approve">Approved by score</span><span class="sub">No officer decision needed.</span>
      <button type="button" class="btn ghost" id="decide-override">Override</button></div>
    <div class="sh-notes"><h3>Case notes</h3><div id="notes"><p class="loading">Loading notes…</p></div></div>
  </section>`;
  return `<section class="card sheet" id="decide" aria-label="Officer decision">
    <h2>Officer decision</h2>
    <div class="sh-rows" id="decide-rows" role="radiogroup" aria-label="Your decision">${decideRows(c.plot)}</div>
    <div class="sh-why-box" id="sh-why" hidden></div>
    <p class="sub sh-by" id="sh-by">${decidedBy(c.plot)}</p>
    <p class="sh-msg" id="sh-msg" role="status"></p>
    <div class="sh-clear" id="sh-clear">${clearLine(c.plot)}</div>
    <div id="ask-slot">${askSection(c, p, d, app, parts, scored, pickedCall(c.plot) || officerCall(c.plot))}</div>
    <div class="sh-notes"><h3>Case notes</h3><div id="notes"><p class="loading">Loading notes…</p></div></div>
    <div class="sh-sign" id="sh-sign">${signBar(c.plot)}</div>
  </section>`;
}
function wireDecide(name){
  if (pick.name !== name){ pick.name = name; pick.v = null; }
  const ov = document.getElementById("decide-override");
  if (ov) ov.addEventListener("click", () => {
    overrideOpen.add(name);
    document.getElementById("decide").outerHTML = decideSection(...askState.ctx);
    wireDecide(name); renderNotes(name);
    const r = document.getElementById("decide-rows"); if (r) r.scrollIntoView({behavior: "smooth", block: "nearest"});
  });
  const rows = document.getElementById("decide-rows");
  if (!rows) return;
  let busy = false;
  const why = document.getElementById("sh-why"), sign = document.getElementById("sh-sign");
  const noteText = () => { const t = document.getElementById("note-text"); return t ? t.value.trim() : ""; };
  /* an unsigned choice or an unsaved note: leaving the case asks first */
  leaveGuard = {get hash(){ return caseHref(name) + (caseStep.n === 2 ? "/2" : ""); }, msg:"Leave this case? Your decision isn't signed yet, or your note isn't saved.",
    dirty: () => !!document.getElementById("decide-rows") && (!!pickedCall(name) || !!noteText()), drop: () => { if (pick.name === name) pick.v = null; }};
  /* the reason box, for a choice that goes against the score */
  const showWhy = v => {
    if (!v || !againstScore(name, v)){ why.hidden = true; why.innerHTML = ""; return; }
    const keep = document.getElementById("sh-reason"), text = keep ? keep.value : "";
    why.hidden = false;
    const held = askState.ctx && askState.ctx[2] === "review";   /* held back: there is no score to go against */
    why.innerHTML = `<label for="sh-reason">${held ? "Approving a held-back block, with no score behind it" : `${v === "approve" ? "Approving" : "Declining"} goes against the score`}. Say why, in at least 3 words (required):</label>
      <textarea id="sh-reason" rows="2" maxlength="300" placeholder="e.g. Visited: field replanted after the flood, crop looks normal"></textarea>
      <p class="note">The reason is signed and saved with the decision. Case notes, below, stay open for anything else.</p>`;
    document.getElementById("sh-reason").value = text;
  };
  /* redraw the sheet's parts after a choice, a cancel or a withdrawal, keeping keyboard focus on the chosen row */
  const redraw = (focusRow = true) => {
    const call = officerCall(name), shown = pickedCall(name) || call;
    rows.innerHTML = decideRows(name);
    const by = document.getElementById("sh-by"); if (by) by.innerHTML = decidedBy(name);
    document.getElementById("sh-clear").innerHTML = clearLine(name);
    sign.innerHTML = signBar(name);
    showWhy(pickedCall(name));
    wbQueue();
    const hp = document.getElementById("case-call"); if (hp) hp.innerHTML = callPill(call, askState.ctx[2], name);
    const qb = document.querySelector(".queue-bar"); if (qb && !monitoring()) qb.outerHTML = queueBar(name) || "<span></span>";
    document.getElementById("ask-slot").innerHTML = askSection(...askState.ctx, shown);
    wireAsk();
    if (focusRow){ const f = rows.querySelector(`[data-call="${shown}"]`) || rows.querySelector("[data-call]"); if (f) f.focus({preventScroll:true}); }
  };
  rows.addEventListener("click", e => {
    const b = e.target.closest("[data-call]");
    if (!b || busy) return;
    pick.v = b.dataset.call === officerCall(name) ? null : b.dataset.call;   /* the current decision again: nothing to sign */
    sheetMsg("");
    redraw();
    const r = document.getElementById("sh-reason"); if (r) r.focus({preventScroll:true});
  });
  /* arrow keys move between the rows, as in any radio group */
  rows.addEventListener("keydown", e => {
    if (!["ArrowDown", "ArrowUp", "ArrowRight", "ArrowLeft"].includes(e.key)) return;
    const all = [...rows.querySelectorAll("[data-call]")], i = all.indexOf(document.activeElement);
    if (i < 0) return;
    e.preventDefault();
    all[(i + (e.key === "ArrowDown" || e.key === "ArrowRight" ? 1 : all.length - 1)) % all.length].focus();
  });
  sign.addEventListener("click", async e => {
    if (e.target.closest("#sh-undo")){ pick.v = null; sheetMsg(""); redraw(); return; }
    const go = e.target.closest("#sh-go");
    if (!go || busy) return;
    const v = pickedCall(name);
    if (!v) return;
    const ta = document.getElementById("sh-reason"), reason = ta ? ta.value.trim() : "";
    /* 11 Dec: the rule is 3 words, said on the label, instead of an unstated 5 characters */
    const words = reason.split(/\s+/).filter(w => /[\p{L}\p{N}]/u.test(w)).length;
    if (ta && words < 3){ sheetMsg(`Write at least 3 words for the reason (${words} so far).`); ta.focus(); return; }
    if (!(await officerName())) return;
    busy = true; go.disabled = true; go.textContent = "Signing…"; rows.setAttribute("aria-busy", "true"); sheetMsg("Saving…");
    const note = noteText();
    if (note){
      try { await notesApi.add(name, officer(), note); }
      catch(err){
        busy = false; go.disabled = false; go.textContent = "Sign and finish"; rows.removeAttribute("aria-busy");
        sheetMsg(`Not signed: the note couldn't be saved (${err.message === "Failed to fetch" ? "no connection" : err.message}). Nothing was saved; try again.`);
        return;
      }
    }
    const ok = await setOfficerCall(name, v, againstScore(name, v) ? reason : undefined);
    busy = false; rows.removeAttribute("aria-busy");
    if (!ok){
      if (note){ const t = document.getElementById("note-text"); if (t) t.value = ""; renderNotes(name); }
      pick.v = null; redraw(false);
      const m = document.getElementById("sh-msg"); if (m && note) m.textContent += " Your note was saved.";
      return;
    }
    pick.v = null; leaveGuard = null;
    doneInfo = {name, note};
    location.hash = `#/done/${encodeURIComponent(name)}`;
  });
  document.getElementById("sh-clear").addEventListener("click", e => {
    if (e.target.closest("#sh-unoverride")){
      overrideOpen.delete(name); pick.v = null; leaveGuard = null;
      document.getElementById("decide").outerHTML = decideSection(...askState.ctx);
      wireDecide(name); renderNotes(name);
      const o = document.getElementById("decide-override"); if (o) o.focus();
      return;
    }
    if (!e.target.closest("#sh-withdraw")) return;
    const box = document.getElementById("sh-clear");
    box.innerHTML = `<span>Withdraw this decision (${CALL_DONE[officerCall(name)]})? It stays in the history.</span>
      <button type="button" class="btn" id="sh-wd-yes">Withdraw</button><button type="button" class="btn ghost" id="sh-wd-no">Keep it</button>`;
    document.getElementById("sh-wd-yes").addEventListener("click", async () => {
      if (busy) return;
      busy = true; sheetMsg("Saving…");
      const ok = await setOfficerCall(name, null);
      busy = false;
      if (ok) sheetMsg("Decision withdrawn.");
      redraw();
    });
    document.getElementById("sh-wd-no").addEventListener("click", () => redraw());
    document.getElementById("sh-wd-no").focus();
  });
  wireAsk();
}

/* ---------- the confirmation page after signing (#/done/<case>, 25 Nov) ----------
 * What was decided, by whom and when, what happens next, and the way on: the next case still to do. Read from the
 * saved decision, so a reload or a shared link shows what is on record; the note shows only right after signing. */
let doneInfo = null;
/* 11 Dec: telling the farmer. A new applicant gave a phone number, so the demo shows an SMS as sent (nothing is sent, and
 * the number is never shown); the book's farmers have no contact details on file, so the officer is asked to tell them. */
function doneTell(hasPhone, k){
  const what = k === "visit" ? "the field visit" : "this decision";
  return hasPhone ? `An SMS about ${what} was sent to the farmer's phone number on file. <span class="tag sim">Demo: no message is really sent</span>`
    : `There is no phone number on file for this farmer. Please inform them of ${what} in person.`;
}
function renderDone(name){
  const E = officerEntry(name), note = doneInfo && doneInfo.name === name ? doneInfo.note : "";
  const q = todoAll().filter(p => p.plot !== name), next = q[0], who = whoName(name), P = person(name);
  if (!E){
    $app.innerHTML = `<article class="card done-card"><h1><span>No decision on record</span></h1>
      <p>${esc(who)} has no officer decision${isNewId(name) ? "" : " (it may have been withdrawn)"}.</p>
      <div class="done-acts"><a class="btn primary" href="${caseHref(name)}/2">Open the case</a><a class="btn" href="#/">Back to the Portfolio</a></div></article>`;
    afterRoute(); return;
  }
  const mark = {approve:"✓", decline:"✕", visit:"→"}[E.k];
  $app.innerHTML = `<article class="card done-card sh-${E.k}" aria-labelledby="done-h">
    <div class="done-top"><span class="done-mark" aria-hidden="true">${mark}</span>
      <div><p class="done-kicker">Decision recorded</p>
      <h1 id="done-h"><span>${CALL_DONE[E.k]}: ${esc(who)}</span></h1>
      <p class="sub">${P && P.isNew ? "New applicant" : `Block ${esc(name)}`}</p></div></div>
    <dl class="done-dl">
      <dt>Signed by</dt><dd>${E.by ? esc(E.by) : "–"}</dd>
      <dt>When</dt><dd>${E.at ? noteTime(E.at) : "–"}</dd>
      ${E.why ? `<dt>Reason</dt><dd>${esc(E.why)}</dd>` : ""}
      ${note ? `<dt>Note</dt><dd class="done-note">${esc(note.length > 280 ? note.slice(0, 280) + "…" : note)}</dd>` : ""}
    </dl>
    <p class="done-next" id="done-tell">${isNewId(name) ? "" : doneTell(false, E.k)}</p>
    <div class="done-acts">
      ${next ? `<a class="btn primary" href="${caseHref(next.plot)}" id="done-next">Next to do</a><span class="sub">${todoAll().length} still to do</span>`
        : `<span class="sub">Nothing left on the To do list.</span><a class="btn primary" href="#/">Back to the Portfolio</a>`}
    </div>
    <p class="sub done-fine">To change or withdraw this decision, re-view the case <a href="${caseHref(name)}/2">here</a>.</p>
  </article>`;
  /* 12 Dec: whether a new applicant has a number is only on their full record, not in the list kept in the page */
  if (isNewId(name)) naApi.get(name).then(a => !!a.phone).catch(() => false).then(has => {
    const el = document.getElementById("done-tell");
    if (el && location.hash.startsWith("#/done/" + name)) el.innerHTML = doneTell(has, E.k);
  });
  afterRoute();
}
