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
const ACTIONS = {hold:["Call, then hold tranche", "decline"], call:["Call the farmer", "review"], watch:["Keep watching", "review"],
                 release:["Release", "approve"], none:["No loan", "review"]};
const MON_KEY = "canopy.reviewed.monitor";

const seasonBy = () => season.data ? (season.by || (season.by = Object.fromEntries(season.data.plots.map(p => [p.plot, p])))) : {};
const seasonOf = name => seasonBy()[name] || null;
const hasLoan = p => decisionFor(p) === "approve";
const timingHeld = () => !(state.refresh && state.refresh.on_hold === false);
function actionFor(p){
  if (!hasLoan(p)) return "none";
  const s = seasonOf(p.plot);
  if (!s) return "release";
  /* Held by the rule; otherwise no planting flood yet is a call (worth asking why), and Watch is kept in view. */
  return HOLD_FOR[wb.tranche].includes(s.status) ? "hold" : s.status === "No planting flood yet" ? "call"
    : s.status === "Watch" ? "watch" : "release";
}
const actionPill = a => `<span class="pill ${ACTIONS[a][1]}">${ACTIONS[a][0]}</span>`;
const statusPill = st => `<span class="pill" style="background:color-mix(in srgb, var(${SEASON_STATUS[st].color}) 16%, transparent); color:var(${SEASON_STATUS[st].color})">${esc(st)}</span>`;
const seasonDayNote = () => {
  const M = season.data.meta;
  return `Day ${M.days} of the season opened ${wbDate(M.season_start)}${M.live ? "" : " · archived example"}`;
};
const monScored = () => season.data.plots.filter(p => p.rank != null).length;
function monReviewed(){ try { return new Set(JSON.parse(localStorage.getItem(MON_KEY)) || []); } catch(e){ return new Set(); } }
function setMonReviewed(name, on){
  const r = monReviewed(); on ? r.add(name) : r.delete(name);
  try { localStorage.setItem(MON_KEY, JSON.stringify([...r])); } catch(e){}
}
const STATUS_ORDER = s => (SEASON_STATUS[s] || {order:9}).order;

/* Approved loans that need a person: held tranches first, then calls; riskiest this season first within each. */
function monQueue(){
  return state.portfolio.plots.filter(p => ["hold", "call"].includes(actionFor(p))).sort((a, b) => {
    const A = actionFor(a), B = actionFor(b), sa = seasonOf(a.plot), sb = seasonOf(b.plot);
    return (A === B ? 0 : A === "hold" ? -1 : 1) || (STATUS_ORDER(sa.status) - STATUS_ORDER(sb.status)) || ((sa.rank ?? 1e9) - (sb.rank ?? 1e9));
  });
}

function monFigs(el){
  const loans = state.portfolio.plots.filter(hasLoan), count = st => loans.filter(p => (seasonOf(p.plot) || {}).status === st).length;
  el.innerHTML = `
    <button type="button" data-mgo="all"><b>${loans.length}</b><span>loans out</span></button>
    <button type="button" data-mgo="watch"><b>${loans.filter(p => actionFor(p) === "hold").length}</b><span>to call before holding</span></button>
    <button type="button" data-mgo="Falling behind"><b>${count("Falling behind")}</b><span>falling behind</span></button>
    <button type="button" data-mgo="No planting flood yet"><b>${count("No planting flood yet")}</b><span>no planting flood yet</span></button>`;
  el.querySelectorAll("[data-mgo]").forEach(b => b.addEventListener("click", () => {
    const g = b.dataset.mgo;
    if (g === "watch") wb.mtab = "watch"; else { wb.mtab = "all"; wb.mfilter = g; wb.mpage = 0; wb.mq = ""; }
    wbSavePref(); wbQueue();
  }));
}

function monQueueHTML(){
  const q = monQueue(), done = monReviewed(), left = q.filter(p => !done.has(p.plot)), loans = state.portfolio.plots.filter(hasLoan);
  const tabs = `<div class="q-tabs" role="group" aria-label="Which list">
      <button type="button" data-mt="watch" aria-pressed="${wb.mtab === "watch"}">Watch list <span class="q-count">${left.length}</span></button>
      <button type="button" data-mt="all" aria-pressed="${wb.mtab === "all"}">All loans <span class="q-count">${loans.length}</span></button></div>`;
  if (wb.mtab === "all") return tabs + `
    <div class="filters q-filters" role="group" aria-label="Filter loans">
      ${["all", ...WATCHED, "On track"].map(f => `<button type="button" class="chip" data-mf="${esc(f)}"></button>`).join("")}
    </div>
    <input type="search" id="mq" class="search q-search" placeholder="Search, e.g. mada_0241" aria-label="Search loans" autocomplete="off">
    <div class="q-list" id="q-list"></div><div class="pager" id="pager"></div>`;
  const groups = [["hold", "Call, then hold tranche", "The rule above flags it. An officer calls first; the second tranche is held only if the call confirms trouble."], ["call", "Call the farmer", "No planting flood yet, not held."]];
  return tabs + `
    <div class="q-head"><span class="sub">${q.length ? left.length ? "Approved loans that need a person this season." : "All reviewed." : "Nothing to act on."}</span>
      ${left.length ? `<a class="btn primary" href="#/field/${left[0].plot}">${left.length === q.length ? "Start" : "Continue"} ›</a>` : ""}</div>
    <div class="q-list" id="q-list">${groups.map(([a, title, what]) => {
      const rows = q.filter(p => actionFor(p) === a);
      if (!rows.length) return "";
      return `<h3 class="todo-h">${title} <span class="todo-n">${rows.filter(p => !done.has(p.plot)).length}</span> <span class="sub">${what}</span></h3>` + rows.map(p => {
        const s = seasonOf(p.plot), isDone = done.has(p.plot);
        return `<a class="todo-row${isDone ? " done" : ""}" href="#/field/${p.plot}" data-plot="${p.plot}"${p.plot === wb.sel ? ' aria-current="true"' : ""}>
          <span class="mono">${p.plot}</span><span class="sub">${isDone ? "Reviewed" : s.rank != null ? `Rank ${s.rank}` : ""}</span>
          <span class="todo-why">${esc(s.status)}</span></a>`;
      }).join("");
    }).join("")}
    ${done.size ? `<button type="button" class="linkish" id="mon-clear">Clear reviewed</button>` : ""}</div>`;
}

function monQueueWire(){
  document.querySelectorAll("[data-mt]").forEach(b => b.addEventListener("click", () => { wb.mtab = b.dataset.mt; wbSavePref(); wbQueue(); }));
  const clear = document.getElementById("mon-clear");
  if (clear) clear.addEventListener("click", () => { try { localStorage.removeItem(MON_KEY); } catch(e){} wbQueue(); wbFigs(); });
  if (wb.mtab === "all"){
    document.querySelectorAll(".chip[data-mf]").forEach(b => b.addEventListener("click", () => { wb.mfilter = b.dataset.mf; wb.mpage = 0; monQueueList(); }));
    const s = document.getElementById("mq");
    s.value = wb.mq;
    s.addEventListener("input", () => { wb.mq = s.value; wb.mpage = 0; monQueueList(); });
    monQueueList(true);
  } else wbQueueHover();
}

function monQueueList(follow){
  let rows = state.portfolio.plots.filter(hasLoan).map(p => ({p, s:seasonOf(p.plot) || {status:"On track"}}));
  const count = f => f === "all" ? rows.length : rows.filter(r => r.s.status === f).length;
  document.querySelectorAll(".chip[data-mf]").forEach(b => {
    b.setAttribute("aria-pressed", String(b.dataset.mf === wb.mfilter));
    b.textContent = `${b.dataset.mf === "all" ? "All" : b.dataset.mf === "No planting flood yet" ? "No flood yet" : b.dataset.mf} ${count(b.dataset.mf)}`;
  });
  if (wb.mfilter !== "all") rows = rows.filter(r => r.s.status === wb.mfilter);
  rows = rows.filter(r => matchesQuery(r.p.plot, wb.mq)).sort((a, b) => ((a.s.rank ?? 1e9) - (b.s.rank ?? 1e9)) || a.p.plot.localeCompare(b.p.plot));
  if (follow && wb.sel){ const i = rows.findIndex(r => r.p.plot === wb.sel); if (i >= 0) wb.mpage = Math.floor(i / PAGE); }
  const shown = pageSlice(rows, wb.mpage);
  wb.mpage = shown.page;
  drawPager("pager", rows.length, shown.page, pg => { wb.mpage = pg; monQueueList(); });
  document.getElementById("q-list").innerHTML = shown.rows.map(({p, s}) => `<a class="q-row" href="#/field/${p.plot}" data-plot="${p.plot}"${p.plot === wb.sel ? ' aria-current="true"' : ""}>
      <span class="q-rank num">${s.rank != null ? s.rank : "–"}</span><span class="mono">${p.plot}</span>${actionPill(actionFor(p))}
      <span class="q-why">${esc(s.status)}</span></a>`).join("") || `<p class="sub">No loans match.</p>`;
  wbQueueHover();
}

/* Previous / next through the watch list, on the case of a loan in it. */
function monQueueBar(name){
  const q = monQueue(), i = q.findIndex(p => p.plot === name);
  if (i < 0) return "";
  const prev = q[i - 1], next = q[i + 1], done = monReviewed().has(name), a = actionFor(q[i]);
  return `<nav class="queue-bar" aria-label="Watch list">
    <span><b>Watch list ${i + 1} of ${q.length}</b> <span class="sub">${ACTIONS[a][0]}.</span></span>
    <span class="queue-acts">
      ${prev ? `<a class="btn" href="#/field/${prev.plot}">‹ Previous</a>` : ""}
      ${next ? `<a class="btn" href="#/field/${next.plot}">Next ›</a>` : ""}
      <button type="button" class="btn${done ? "" : " primary"}" id="q-done" data-next="${next ? next.plot : ""}">${done ? "Undo reviewed" : next ? "Mark reviewed, next" : "Mark reviewed, finish"}</button>
    </span></nav>`;
}
function wireMonQueueBar(name){
  const b = document.getElementById("q-done");
  if (!b) return;
  b.addEventListener("click", () => {
    const was = monReviewed().has(name);
    setMonReviewed(name, !was);
    if (was){ b.textContent = b.dataset.next ? "Mark reviewed, next" : "Mark reviewed, finish"; b.classList.add("primary"); wbQueue(); wbFigs(); return; }
    location.hash = b.dataset.next ? "#/field/" + b.dataset.next : "#/";
  });
}

/* The case's opening chain in Monitor: at approval, this season, its rank, the second tranche. */
function monitorChain(p){
  const s = seasonOf(p.plot), d = decisionFor(p), n = state.portfolio.n_scored, step = (q, a, dd) => `<li><span class="q">${q}</span><span class="a">${a}</span><span class="d">${dd}</span></li>`;
  const jump = `<button type="button" class="linkish jump" data-jump="part3">Part 3 ↓</button>`;
  if (!hasLoan(p)) return `<section class="card chain"><h2>This season</h2><ol class="chain-steps">
    ${step("At approval", decisionPill(d), d === "decline" ? `Rank ${p.risk_rank} of ${n}: declined before planting.` : "Held back for a person: no decision yet.")}
    ${step("Loan", "None", "Nothing to monitor. The season's reading is shown for reference.")}
  </ol></section>`;
  const a = actionFor(p);
  return `<section class="card chain"><h2>How the season decision was made</h2><ol class="chain-steps">
    ${step("At approval", `Rank ${p.risk_rank} <span class="sub">of ${n}</span>`, `${decisionPill(d)} before planting.`)}
    ${step(`This season, day ${season.data.meta.days}`, s ? statusPill(s.status) : "–", s ? `${esc(SEASON_STATUS[s.status].help)} ${jump}` : "")}
    ${step("Mid-season rank", s && s.rank != null ? `${s.rank} <span class="sub">of ${monScored()}</span>` : "–", "Riskiest first, this season's own radar.")}
    ${step("Second tranche", actionPill(a), `Rule: hold for ${HOLD_FOR[wb.tranche].map(x => x.toLowerCase()).join(", ")}.`)}
  </ol></section>`;
}

/* Part 3 of every case file: this season. */
function part3(p){
  if (!season.data) return "";
  const s = seasonOf(p.plot), M = season.data.meta, T = season.data.tested || [];
  if (!s) return "";
  const t = (days, k) => T.filter(x => x.days === days).map(x => x[k].toFixed(2)).join(" / ");
  const a = actionFor(p);
  return `<div class="part-h" id="part3"><h2><span class="part-n">Part 3</span> This season <span class="tag sim">${seasonLabel()}</span></h2>
      <span class="sub">${seasonDayNote()}. It watches the loan; it never changes the credit decision.</span></div>
    <section class="card part3">
      <div class="answers">
        <div class="answer"><span class="q">Status</span><span class="a">${statusPill(s.status)}</span><span class="d">${esc(SEASON_STATUS[s.status].help)}</span></div>
        <div class="answer"><span class="q">Mid-season rank</span><span class="a">${s.rank != null ? `${s.rank} <span class="sub">of ${monScored()}</span>` : "–"}</span><span class="d">From this season's radar so far and the block's history.</span></div>
        <div class="answer"><span class="q">Second tranche</span><span class="a">${actionPill(a)}</span><span class="d">${a === "none" ? "No loan: declined or held back before planting." : `Rule: hold for ${HOLD_FOR[wb.tranche].map(x => x.toLowerCase()).join(", ")}.`}</span></div>
      </div>
      <p class="note">${timingHeld() ? "Planting timing for this 2026 season (flood day, crop rise) is held back until E4 settles, 7 Dec at the latest, as the pre-registration requires." : esc(seasonSignal(s).replace(/<[^>]+>/g, "")) || "No planting flood seen yet."}</p>
      <details class="more"><summary>How far to trust it</summary><p class="note">${T.length ? `Re-tested on the 2024 and 2025 seasons (584 blocks, radar labels, within-season AUC 2024 / 2025): at day 90, all bad seasons ${t(90, "all")}, unplanted ${t(90, "missed")}, weak harvests ${t(90, "weak")}; at day 120, weak harvests ${t(120, "weak")}. Before planting the score reaches about 0.56 on weak harvests. ` : ""}Part of this is observation rather than prediction: by mid-season the radar already shows whether the crop is rising, which is what the labels are made of. Only ${T.length ? Math.min(...T.map(x => x.weak_bad)) : "about 20"} weak harvests per test season, so the figures are rough, and they have not been checked against greenness. Bagged XGBoost trained on ${M.trained_on_rows.toLocaleString()} past block-seasons scored at day ${M.days}. The 10% / 20% status bands are a display choice, not tuned.</p></details>
      <details class="more"><summary>Why it cannot change the credit decision</summary><p class="note">The loan is decided about 90 days before planting. This score reads the season's own radar, which does not exist yet at that point, so using it in the credit decision would use information from after the decision. It manages loans already out: the second tranche, a call to the farmer, early restructuring or an insurance claim. A bad season it flags becomes part of the block's record for its next application.</p></details>
    </section>`;
}

/* The right-hand side in Monitor with no case open. */
function monOverview(){
  const q = monQueue(), done = monReviewed(), left = q.filter(p => !done.has(p.plot));
  const loans = state.portfolio.plots.filter(hasLoan), by = a => loans.filter(p => actionFor(p) === a).length;
  $app.innerHTML = `
    <section class="card wb-hello">
      <div>
        <h1>${by("hold")} farmer${by("hold") === 1 ? "" : "s"} to call before holding</h1>
        <p class="sub">${loans.length} approved loans during the season. The credit decision is fixed; this decides the second tranche and who to call. ${seasonDayNote()}.</p>
        ${wbDataLong()}
      </div>
      ${left.length ? `<a class="btn primary" href="#/field/${left[0].plot}">${left.length === q.length ? "Start" : "Continue"}: ${left[0].plot} ›</a>` : ""}
    </section>
    <section class="card wb-season">
      <h2>Second tranche</h2>
      <div class="mon-rows mon-rows3">
        ${["hold", "call", "watch", "release"].map(a => `<div class="mon-row"><span class="q">${ACTIONS[a][0]}</span><span class="a">${by(a)}</span><span class="d">${a === "hold" ? `Status: ${HOLD_FOR[wb.tranche].map(x => x.toLowerCase()).join(", ")}.` : a === "call" ? "No planting flood yet, not held: ask why." : a === "watch" ? "Watch status, not held: released, kept in view." : "On track: released."}</span></div>`).join("")}
      </div>
      <p class="note">Change the rule in the strip under the map. The rule is a display choice: it has not been tested against repayment.</p>
    </section>
    ${wbSeasonCard()}`;
}
