/* The Monitor phase (layout A, 2026-11-06): managing loans while the crop grows.
 * Credit analogy: Decide is the application score, decided before planting. Monitor is the behavioural score, read
 * during the season from the season's own radar; it cannot enter the credit decision (it does not exist yet when the
 * loan is decided), so it drives what happens to loans already out: hold or release the second tranche, call the farmer.
 * Only approved blocks have a loan. The season shown is the archived day-100 example until E4 settles; until then the
 * per-block planting timing (flood day, crop rise) is held back, as the E4 amendment reads 2026 planting dates only
 * after E4 has settled (docs/preregistration-2026-11-01.md). Statuses, shown since 9 Oct, stay. */

const TRANCHE_RULES = [[1, "Falling behind"], [2, "+ No flood yet"], [3, "+ Watch"]];
const HOLD_FOR = {1:["Falling behind"], 2:["Falling behind", "No planting flood yet"], 3:["Falling behind", "No planting flood yet", "Watch"]};
const WATCHED = ["Falling behind", "No planting flood yet", "Watch"];
const ACTIONS = {hold:["Call, then hold tranche", "decline"], call:["Call the farmer", "review"], check:["Check by hand", "review"],
                 watch:["Keep watching", "review"], release:["Release", "approve"], none:["No loan", "review"]};
/* A loan with no reading this season: held back by the mid-season score, or a new applicant whose block isn't in the
 * season's scoring. Never released on its own (pre-UAT 25 Nov: it used to fall through to Release). */
const NOT_READ = "Not read this season";
const MON_KEY = "canopy.reviewed.monitor";

const seasonBy = () => season.data ? (season.by || (season.by = Object.fromEntries(season.data.plots.map(p => [p.plot, p])))) : {};
const seasonOf = name => seasonBy()[name] || null;
/* A loan is out when the score approved and no officer overrode it, or an officer approved (2026-11-24: an officer's
 * approval of a held-back farmer counts; a decline or a field visit keeps it out, as on the underwriter's page).
 * A new applicant has a loan only when an officer approved them. */
const hasLoan = p => { const k = officerCall(p.plot); return p.isNew ? k === "approve" : k ? k === "approve" : seasonDecision(p) === "approve"; };
/* Every loan out, one set for every desk (pre-UAT 25 Nov: the desks counted 545, 547 and 550): the book's blocks and the
 * new applicants an officer approved, the latter as plain records with no rank. */
const newLoan = a => ({plot:a.id, isNew:true, route:"new", risk_rank:null});
const loansOut = () => [...state.portfolio.plots.filter(hasLoan),
  ...Object.values(newApps.data || {}).filter(a => officerCall(a.id) === "approve").map(newLoan)];
/* A loan's reading this season, with the ones the season didn't read named as such. */
const seasonRow = p => { const s = seasonOf(p.plot); return s && s.status !== "Held back" ? s : {status:NOT_READ, rank:null, held:!!s}; };
/* The Monitor desk works loans only: a block with no loan can't be opened there (map, list or address). */
const canOpenCase = name => !monitoring() || loansOut().some(p => p.plot === name);
const timingHeld = () => !(state.refresh && state.refresh.on_hold === false);
function actionFor(p){
  if (!hasLoan(p)) return "none";
  const s = seasonOf(p.plot);
  if (!s || s.status === "Held back") return "check";
  /* Held by the rule; otherwise no planting flood yet is a call (worth asking why), and Watch is kept in view. */
  return HOLD_FOR[wb.tranche].includes(s.status) ? "hold" : s.status === "No planting flood yet" ? "call"
    : s.status === "Watch" ? "watch" : "release";
}
/* What each status means, said where it is shown (pre-UAT 25 Nov: "Falling behind" read as an absolute crop status). */
const STATUS_MEANS = {"Falling behind":"Falling behind = the riskiest 10% of read loans this season, a fixed share.",
  "Watch":"Watch = the next 20% by mid-season risk.", "On track":"On track = the rest of the read loans.",
  "No planting flood yet":"No planting flood seen on the radar yet.", [NOT_READ]:"Not read by the mid-season score this season."};
/* The second-tranche outcome in words, with the rule in force (Options › Hold tranche for). */
const trancheWhy = a => ({hold:`held: the rule holds for ${trancheName()}`, call:`released unless the call says otherwise (the rule holds for ${trancheName()})`,
  check:"check by hand before releasing", watch:"released; keep in view", release:"nothing flagged", none:""})[a] || "";
const actionPill = a => `<span class="pill ${ACTIONS[a][1]}">${ACTIONS[a][0]}</span>`;
const statusPill = st => `<span class="pill" style="background:color-mix(in srgb, var(${SEASON_STATUS[st].color}) 22%, transparent); color:color-mix(in srgb, var(${SEASON_STATUS[st].color}) 45%, var(--ink))">${esc(st)}</span>`;
const seasonDayNote = () => {
  const M = season.data.meta;
  return `Day ${M.days} of the season opened ${wbDate(M.season_start)}${M.live ? "" : " · archived example"}`;
};
const monScored = () => season.data.plots.filter(p => p.rank != null).length;
/* The calls made this season, from the server (pre-UAT 25 Nov: a tick kept in one browser); a loan with a call
 * recorded is off the "to act on" count for everyone. The online copy, with no server, keeps the tick in the browser. */
const monCalls = {data:{}};
async function loadMonitorCalls(){ if (window.CANOPY_STATIC) return; try { monCalls.data = await getJSON("/api/monitor-calls"); } catch(e){ monCalls.data = {}; } }
const CALL_OUT = {reached:"Reached", no_answer:"No answer"}, TRANCHE_OUT = {hold:"tranche held", release:"tranche released"};
const monCallText = c => `${CALL_OUT[c.outcome]}${c.tranche ? ` · ${TRANCHE_OUT[c.tranche]}` : ""}`;
function monReviewed(){
  if (!window.CANOPY_STATIC) return new Set(Object.keys(monCalls.data));
  try { return new Set(JSON.parse(localStorage.getItem(MON_KEY)) || []); } catch(e){ return new Set(); } }
function setMonReviewed(name, on){
  const r = monReviewed(); on ? r.add(name) : r.delete(name);
  try { localStorage.setItem(MON_KEY, JSON.stringify([...r])); } catch(e){}
}
const STATUS_ORDER = s => (SEASON_STATUS[s] || {order:9}).order;

/* Approved loans that need a person: held tranches first, then calls, then loans the season didn't read; riskiest this
 * season first within each. */
const NEEDS_PERSON = ["hold", "call", "check"];
function monQueue(){
  return loansOut().filter(p => NEEDS_PERSON.includes(actionFor(p))).sort((a, b) => {
    const A = NEEDS_PERSON.indexOf(actionFor(a)), B = NEEDS_PERSON.indexOf(actionFor(b)), sa = seasonRow(a), sb = seasonRow(b);
    return (A - B) || (STATUS_ORDER(sa.status) - STATUS_ORDER(sb.status)) || ((sa.rank ?? 1e9) - (sb.rank ?? 1e9)) || a.plot.localeCompare(b.plot);
  });
}

function monQueueHTML(){
  const q = monQueue(), done = monReviewed(), left = q.filter(p => !done.has(p.plot)), loans = loansOut();
  const tabs = `<div class="q-top"><div class="q-tabs" role="group" aria-label="Which list">
      <button type="button" data-mt="watch" aria-pressed="${wb.mtab === "watch"}">To call <span class="q-count">${left.length}</span></button>
      <button type="button" data-mt="all" aria-pressed="${wb.mtab === "all"}">All loans <span class="q-count">${loans.length}</span></button></div>${wbPinBtn("list")}</div>`;
  if (wb.mtab === "all") return tabs + `
    <div class="filters q-filters" role="group" aria-label="Filter loans">
      ${["all", ...WATCHED, "On track", NOT_READ].map(f => `<button type="button" class="chip" data-mf="${esc(f)}"></button>`).join("")}
    </div>
    <input type="search" id="mq" class="search q-search" placeholder="Search name, village or block" aria-label="Search loans" autocomplete="off">
    <div class="q-list" id="q-list"></div><div class="pager" id="pager"></div>`;
  const groups = [["hold", "Call, then hold tranche"], ["call", "Call the farmer"], ["check", "Check by hand"]];
  return tabs + `
    <div class="q-head"><span class="sub">${q.length ? left.length ? `${left.length} left of ${q.length}` : "All called." : "Nothing to act on."}</span>
      ${q.length && !window.CANOPY_STATIC ? `<button type="button" class="linkish" id="mon-sheet" title="The loans to call, with name, village, district, phone, action and status (.csv)">Call sheet</button>` : ""}
      ${left.length ? `<a class="btn primary" href="${caseHref(left[0].plot)}">${left.length === q.length ? "Start" : "Continue"} ›</a>` : ""}</div>
    <div class="q-list" id="q-list">${groups.map(([a, title]) => {
      const rows = q.filter(p => actionFor(p) === a);
      if (!rows.length) return "";
      return `<h3 class="todo-h">${title} <span class="todo-n">${rows.filter(p => !done.has(p.plot)).length}</span></h3>` + rows.map(p => {
        const s = seasonRow(p), isDone = done.has(p.plot);
        return `<a class="todo-row ${kindCls(s.status)}${isDone ? " done" : ""}" href="${caseHref(p.plot)}" data-plot="${p.plot}"${p.plot === wb.sel ? ' aria-current="true"' : ""}>
          ${whoCell(p.plot)}<span class="sub"${!isDone && s.rank != null ? ` title="Mid-season rank this season, 1 = riskiest of ${monScored()}"` : ""}>${isDone ? (monCalls.data[p.plot] ? esc(CALL_OUT[monCalls.data[p.plot].outcome]) : "Reviewed") : s.rank != null ? `Season rank ${s.rank}` : p.isNew ? "New applicant" : "Not read"}</span>
</a>`;
      }).join("");
    }).join("")}
    ${done.size && !isAdmin() && window.CANOPY_STATIC ? `<button type="button" class="linkish" id="mon-clear">Clear reviewed</button>` : ""}</div>`;
}

function monQueueWire(){
  document.querySelectorAll("[data-mt]").forEach(b => b.addEventListener("click", () => { wb.mtab = b.dataset.mt; wbSavePref(); wbQueue(); }));
  const clear = document.getElementById("mon-clear");
  if (clear) clear.addEventListener("click", () => { try { localStorage.removeItem(MON_KEY); } catch(e){} wbQueue(); });
  if (wb.mtab === "all"){
    document.querySelectorAll(".chip[data-mf]").forEach(b => b.addEventListener("click", () => { wb.mfilter = b.dataset.mf; wb.mpage = 0; monQueueList(); }));
    const s = document.getElementById("mq");
    s.value = wb.mq;
    s.addEventListener("input", () => { wb.mq = s.value; wb.mpage = 0; monQueueList(); });
    monQueueList(true);
  } else wbQueueHover();
}

function monQueueList(follow){
  let rows = loansOut().map(p => ({p, s:seasonRow(p)}));
  const count = f => f === "all" ? rows.length : rows.filter(r => r.s.status === f).length;
  document.querySelectorAll(".chip[data-mf]").forEach(b => {
    b.setAttribute("aria-pressed", String(b.dataset.mf === wb.mfilter));
    b.innerHTML = `${kindDot(b.dataset.mf)}${b.dataset.mf === "all" ? "All" : b.dataset.mf === "No planting flood yet" ? "No flood yet" : b.dataset.mf === NOT_READ ? "Not read" : esc(b.dataset.mf)} ${count(b.dataset.mf)}`;
  });
  if (wb.mfilter !== "all") rows = rows.filter(r => r.s.status === wb.mfilter);
  rows = rows.filter(r => matchesQuery(r.p.plot, wb.mq)).sort((a, b) => ((a.s.rank ?? 1e9) - (b.s.rank ?? 1e9)) || a.p.plot.localeCompare(b.p.plot));
  if (follow && wb.sel){ const i = rows.findIndex(r => r.p.plot === wb.sel); if (i >= 0) wb.mpage = Math.floor(i / PAGE); }
  const shown = pageSlice(rows, wb.mpage);
  wb.mpage = shown.page;
  drawPager("pager", rows.length, shown.page, pg => { wb.mpage = pg; monQueueList(); });
  document.getElementById("q-list").innerHTML = shown.rows.map(({p, s}) => `<a class="q-row ${kindCls(s.status)}" href="${caseHref(p.plot)}" data-plot="${p.plot}"${p.plot === wb.sel ? ' aria-current="true"' : ""}>
      <span class="q-rank num" title="Mid-season rank this season, 1 = riskiest">${s.rank != null ? s.rank : "–"}</span>${whoCell(p.plot)}${actionPill(actionFor(p))}
      <span class="q-why">${esc(s.status)}</span></a>`).join("") || `<p class="sub">No loans match.</p>`;
  wbQueueHover();
}

/* Previous / next through the watch list, on the case of a loan in it. */
function monQueueBar(name){
  const q = monQueue(), i = q.findIndex(p => p.plot === name);
  if (i < 0) return "";
  const prev = q[i - 1], next = q[i + 1], done = monReviewed().has(name), a = actionFor(q[i]);
  const staticTick = window.CANOPY_STATIC && !isAdmin()
    ? `<button type="button" class="btn${done ? "" : " primary"}" id="q-done" data-next="${next ? next.plot : ""}">${done ? "Undo reviewed" : next ? "Mark reviewed, next" : "Mark reviewed, finish"}</button>` : "";
  const left = q.filter(p => !monReviewed().has(p.plot)).length;
  return `<nav class="queue-bar" aria-label="To call">
    <span><b>To call ${i + 1} of ${q.length}</b> <span class="sub">${left} left · ${ACTIONS[a][0]}</span></span>
    <span class="queue-acts">
      ${prev ? `<a class="btn" href="${caseHref(prev.plot)}">‹ Previous</a>` : ""}
      ${next ? `<a class="btn" href="${caseHref(next.plot)}">Next ›</a>` : ""}
      ${staticTick}
    </span></nav>`;
}
/* Record the call (pre-UAT 25 Nov): whether the farmer was reached, the second tranche held or released, and a note,
 * signed and saved on the server; then on to the next loan on the watch list. On every loan, on both steps. */
function monCallCard(name){
  if (window.CANOPY_STATIC) return "";
  const last = monCalls.data[name], p = loansOut().find(x => x.plot === name);
  if (!p) return "";
  const lastLine = last ? `<p class="sub mc-last">Last call: <b>${esc(monCallText(last))}</b> · ${esc(last.author)}, ${noteTime(last.at)}${last.note ? ` · “${esc(last.note)}”` : ""}</p>` : "";
  if (isAdmin()) return last ? `<section class="card mon-call" aria-label="Calls"><h2>Calls this season</h2>${lastLine}</section>` : "";
  const a = actionFor(p), pre = a === "hold" ? "hold" : a === "release" ? "release" : "";
  const opt = (g, v, t, on) => `<button type="button" class="chip" data-${g}="${v}" aria-pressed="${on}">${t}</button>`;
  return `<section class="card mon-call" aria-label="Record the call"><h2>Record the call</h2>
    <p class="mc-phone"><span class="q">Phone</span> ${phoneLine(name)}</p>${lastLine}
    <div class="mc-row"><span class="q" id="mc-o-l">Farmer</span><div class="mc-opts" role="group" aria-labelledby="mc-o-l">${opt("mo", "reached", "Reached", false)}${opt("mo", "no_answer", "No answer", false)}</div></div>
    <div class="mc-row"><span class="q" id="mc-t-l">Second tranche</span><div class="mc-opts" role="group" aria-labelledby="mc-t-l">${opt("mt", "hold", "Hold", pre === "hold")}${opt("mt", "release", "Release", pre === "release")}${opt("mt", "", "Not decided yet", !pre)}</div></div>
    <label class="sr" for="mc-note">Note</label><input type="text" id="mc-note" maxlength="500" placeholder="What the farmer said (optional)">
    <div class="mc-acts"><button type="button" class="btn primary" id="mc-save">Save the call</button><span class="sub" id="mc-msg" role="status"></span></div></section>`;
}
function wireMonQueueBar(name){
  const b = document.getElementById("q-done");
  if (b) b.addEventListener("click", () => {
    const was = monReviewed().has(name);
    setMonReviewed(name, !was);
    if (was){ b.textContent = b.dataset.next ? "Mark reviewed, next" : "Mark reviewed, finish"; b.classList.add("primary"); wbQueue(); return; }
    location.hash = b.dataset.next ? caseHref(b.dataset.next) : "#/";
  });
  const card = document.querySelector(".mon-call");
  if (!card || !document.getElementById("mc-save")) return;
  const pick = g => { const x = card.querySelector(`[data-${g}][aria-pressed="true"]`); return x ? x.dataset[g] : null; };
  card.addEventListener("click", e => {
    const c = e.target.closest("[data-mo], [data-mt]");
    if (!c) return;
    const g = c.dataset.mo != null ? "mo" : "mt";
    card.querySelectorAll(`[data-${g}]`).forEach(x => x.setAttribute("aria-pressed", String(x === c)));
  });
  const save = document.getElementById("mc-save"), msg = document.getElementById("mc-msg");
  save.addEventListener("click", async () => {
    if (save.disabled) return;
    const outcome = pick("mo");
    if (!outcome){ msg.textContent = "Say whether the farmer was reached."; card.querySelector("[data-mo]").focus(); return; }
    const who = await officerName();
    if (!who) return;
    save.disabled = true; msg.textContent = "Saving…";
    try {
      const entry = await postJSON(`/api/plots/${encodeURIComponent(name)}/monitor`, {author:who, outcome, tranche:pick("mt") || null, note:document.getElementById("mc-note").value});
      try { localStorage.setItem(OFFICER_KEY, who); } catch(e){}
      monCalls.data[name] = entry;
      announce(`Call saved: ${monCallText(entry)}.`);
      wbQueue();
      const q = monQueue(), done = monReviewed(), next = q.find(p => !done.has(p.plot) && p.plot !== name);
      location.hash = next ? caseHref(next.plot) : "#/";
    } catch(e){ save.disabled = false; msg.textContent = `Not saved: ${e.message}`; }
  });
}

/* The case's opening chain in Monitor: at approval, this season, its rank, the second tranche. */
function monitorChain(p){
  const s = seasonOf(p.plot), d = decisionFor(p), n = state.portfolio.n_scored, step = (q, a, dd) => `<li><span class="q">${q}</span><span class="a">${a}</span><span class="d">${dd}</span></li>`;
  if (!hasLoan(p)) return `<section class="card chain"><h2>This season</h2><ol class="chain-steps">
    ${step("At approval", decisionPill(d), "")}
    ${step("Loan", "None", "")}
  </ol></section>`;
  const a = actionFor(p);
  const st = seasonRow(p).status;
  return `<section class="card chain"><h2>Season decision <span class="tag exp" title="The mid-season score is experimental: it was not re-tested at this checkpoint">Experimental</span></h2><ol class="chain-steps">
    ${step("Approval rank", p.risk_rank != null ? `${p.risk_rank} <span class="sub">of ${n}</span>` : `Held back <span class="sub">approved by an officer</span>`, "")}
    ${step(`<span data-tip="${esc(`Mid-season score on radar to ${wbDate(season.data.meta.archive_end)}; experimental, not re-tested at this checkpoint. ${STATUS_MEANS[st] || ""}`)}" tabindex="0">Status, day ${season.data.meta.days}</span>`, statusPill(st), "")}
    ${step("Mid-season rank", s && s.rank != null ? `${s.rank} <span class="sub">of ${monScored()}</span>` : "–", "")}
    ${step("Second tranche", `${actionPill(a)} <span class="sub">${trancheWhy(a)}</span>`, "")}
  </ol></section>`;
}

/* Part 3 of every case file: this season. */
/* The right-hand side in Monitor with no case open. */
function monOverview(){ landingPage(); }

/* The farmer's phone number for a call (pre-UAT 25 Nov: "Call the farmer" with no number anywhere). The 584 farmers
 * are simulated people, so their numbers are made up from the block id and labelled simulated; a new applicant's is the
 * one the officer entered. */
function farmerPhone(plot){
  if (isNewId(plot)){ const a = newApps.data[plot] || newApps.gone[plot]; return a ? {no:a.phone, sim:false} : null; }
  let h = 2166136261; for (const ch of plot) h = Math.imul(h ^ ch.charCodeAt(0), 16777619) >>> 0;
  const pre = ["012", "013", "014", "017", "019"][h % 5], d = String(1000000 + (h >>> 3) % 9000000).slice(-7);
  return {no:`${pre}-${d.slice(0, 3)} ${d.slice(3)}`, sim:true};
}
const phoneLine = plot => { const f = farmerPhone(plot); return f ? `<a href="tel:${f.no.replace(/[^\d+]/g, "")}">${esc(f.no)}</a>${f.sim ? ` <span class="tag sim">simulated</span>` : ""}` : ""; };

/* Drill-down from the landing (pre-UAT 25 Nov): an outcome or a district opens the list, filtered. */
function monShowList(filter, q){
  wb.mtab = "all"; wb.mfilter = filter || "all"; wb.mq = q || ""; wb.mpage = 0; wbSavePref();
  if (!wb.pin.list) wbPin("list", true);
  wbQueue();
  const first = document.querySelector("#q-list a"); if (first) first.focus();
}
/* The call sheet: the loans to call, as a .csv for printing or a phone round. */
function monCallSheet(){
  const done = monReviewed(), q = monQueue();
  const cell = v => `"${String(v ?? "").replace(/"/g, '""')}"`;
  const rows = [["Name", "Farmer ID", "Village", "District", "Phone", "Phone is", "Action", "Status", "Season rank", "Called"]].concat(q.map(p => {
    const who = person(p.plot) || {}, s = seasonRow(p), f = farmerPhone(p.plot) || {}, c = monCalls.data[p.plot];
    return [namesOn() ? who.name : "", who.id || p.plot, who.village, who.district, f.no, f.sim ? "simulated" : "entered by the officer",
      ACTIONS[actionFor(p)][0], s.status, s.rank ?? "", done.has(p.plot) ? (c ? monCallText(c) : "yes") : ""];
  }));
  const blob = new Blob(["﻿" + rows.map(r => r.map(cell).join(",")).join("\r\n")], {type:"text/csv"});
  const a = Object.assign(document.createElement("a"), {href:URL.createObjectURL(blob), download:`canopy-call-sheet-day-${season.data.meta.days}.csv`});
  document.body.appendChild(a); a.click(); setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 0);
}
document.addEventListener("click", e => {
  const b = e.target.closest("[data-mshow], [data-mshowq], #mon-sheet");
  if (!b) return;
  if (b.id === "mon-sheet") return monCallSheet();
  monShowList(b.dataset.mshow || "all", b.dataset.mshowq || "");
});
