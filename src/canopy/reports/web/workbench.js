/* The Portfolio as one page, in two phases: Decide, before planting, and Monitor, during the season (monitor.js).
 * Layout (chosen 2026-11-12): the rule strip on top, the overview or open case in the middle. The queue (left) and
 * the map (right) wait just off the screen edges and slide in when the pointer rests there; each has a pin that keeps
 * it in view as a column (keys: L the list, M the map). F is focus: it clears both sides, and pressed again brings back
 * the last layout the lender chose with L or M (list only, map only, or both). The address still changes
 * (#/field/<block>, #/plot), so a case can be linked, printed and reached with the browser's back button. The map,
 * the queue and the rule stay put between cases; only the middle is redrawn. */

const wb = {hero:null, view:/^((?!chrome|chromium|crios|fxios|edg|android).)*safari/i.test(navigator.userAgent) ? "2d" : "3d", phase:"decide", tranche:1, pin:{list:false, map:false}, lastPin:{list:true, map:false}, qtab:"todo", mtab:"watch", mfilter:"all", mq:"", mpage:0, morder:"worst", sel:null, kind:null};
function wbLoadPref(){ try {
  const s = JSON.parse(sessionStorage.getItem("canopy.wb")) || {};
  if (s.view === "2d" || s.view === "3d") wb.view = s.view;
  if (s.phase === "decide" || s.phase === "monitor") wb.phase = s.phase;
  if ([1, 2, 3].includes(s.tranche)) wb.tranche = s.tranche;
  if (s.qtab === "todo" || s.qtab === "all") wb.qtab = s.qtab;
  if (s.mtab === "watch" || s.mtab === "all") wb.mtab = s.mtab;
  if (s.morder === "best" || s.morder === "worst") wb.morder = s.morder;
} catch(e){}
  try {   /* pins are kept between visits */
    const p = JSON.parse(localStorage.getItem("canopy.pins.v2")) || {list:true, map:true};   /* 10 Dec: list and map pinned by default */
    wb.pin = {list:p.list === true, map:p.map === true};
    if (p.last && (p.last.list === true || p.last.map === true)) wb.lastPin = {list:p.last.list === true, map:p.last.map === true};
    else if (wb.pin.list || wb.pin.map) wb.lastPin = {...wb.pin};
  } catch(e){}
}
function wbSavePref(){ try { sessionStorage.setItem("canopy.wb", JSON.stringify({view:wb.view, phase:wb.phase, tranche:wb.tranche, qtab:wb.qtab, mtab:wb.mtab, morder:wb.morder})); } catch(e){} }
const monitoring = () => wb.phase === "monitor" && !!season.data;
const wbBuilt = () => !!document.getElementById("wb-main");

/* kind: "overview" | "case" | "plot" | "new" | "new-edit" | "done" */
async function workbench(kind, name){
  if (kind === "case" && !state.portfolio.plots.some(p => p.plot === name)){ wbTeardown(); notFound(`There is no block called ${esc(name)}. Search the list by name, village or block.`); return; }
  if (kind === "done" && !(state.portfolio.plots.some(p => p.plot === name) || person(name))){ wbTeardown(); notFound(`There is no case called ${esc(name)}.`); return; }
  /* the Monitor's season must be in before the loan check, or a first load or reload lets any block through (UAT 4 Dec) */
  if (kind === "case" && wb.phase === "monitor" && !season.data){ try { await loadSeason(); } catch(e){} }
  if (kind === "case" && !canOpenCase(name)){ wbTeardown(); notLoan(name); return; }
  if (!wbBuilt()) await wbShell();
  $app = document.getElementById("wb-main");
  wb.kind = kind; wb.sel = kind !== "overview" ? name || null : null;
  document.querySelector(".wb").classList.toggle("has-case", kind !== "overview");   /* narrow screens put the case above the list */
  if (wb.hero) wb.hero.select(wb.sel);
  wbQueue();
  if (kind === "case") await renderCase(name);
  else if (kind === "plot") await renderCheckPlot(name);
  else if (kind === "new") await (name ? renderApplicant(name) : renderNewForm());
  else if (kind === "new-edit") await renderNewForm(name);
  else if (kind === "done") renderDone(name);
  else if (monitoring()) monOverview();
  else wbOverview();
}

/* Decide before planting, or Monitor during the season. The credit decision never changes in Monitor. */
async function wbSetPhase(phase){
  if (phase === "monitor"){
    try { await loadSeason(); } catch(e){ return; }
  }
  wb.phase = phase; wbSavePref();
  wbControls(); wbLegend(); wbQueue();
  if (wb.hero) wb.hero.restyle();
  if (wb.kind === "case" && wb.sel && !canOpenCase(wb.sel)){ location.hash = "#/"; return; }
  if (wb.kind === "case" && wb.sel) renderCase(wb.sel);
  else if (wb.kind === "overview") monitoring() ? monOverview() : wbOverview();
}

function wbTeardown(){
  if (wb.hero){ wb.hero.destroy(); wb.hero = null; }
  document.body.classList.remove("wb-on");
  if (wbBuilt()) $root.innerHTML = "";
  $app = $root;
  wb.kind = null; wb.sel = null;
}

/* ---------- the frame: map, rule strip, queue and main column ---------- */
async function wbShell(){
  document.body.classList.add("wb-on");
  const hasPhone = phone.data && phone.data.applicants;
  if (wb.phase === "monitor"){ try { await loadSeason(); } catch(e){ wb.phase = "decide"; } }
  $root.innerHTML = `
    <div class="wb-wrap">
      <div class="wb" data-list="${wb.pin.list ? "pin" : "peek"}" data-map="${wb.pin.map ? "pin" : "peek"}">
        <aside class="card wb-queue" id="wb-queue" aria-label="Blocks"></aside>
        <div class="wb-main" id="wb-main"></div>
        <section class="hero" id="hero" aria-label="Map of the blocks">
          <div class="hero-map" id="hero-map"></div>
          <div id="m3-problem" class="map3d-problem" role="alert" hidden>
            <b>The 3D map can't draw in this browser</b>
            <p>Its graphics stopped working. Try again, or restart the browser.</p>
            <div><button type="button" class="btn" id="m3-retry">Try again</button> <button type="button" class="btn" id="m3-to2d">Use the 2D map</button></div>
          </div>
          <div class="hero-ov hero-top">
            <div class="hero-ctl">
              <div class="hseg" role="group" aria-label="Map view"><button type="button" data-hv="2d">2D</button><button type="button" data-hv="3d">3D</button></div>
              <div class="hseg" role="group" aria-label="What to show" id="hc-layer"><button type="button" data-layer="blocks">Blocks</button><button type="button" data-layer="plots">Plots</button></div>
              <button type="button" class="hbtn" id="hero-reset">Reset</button>
              ${wbPinBtn("map", "hbtn")}
            </div>
            <div class="hero-legend" id="hero-legend"></div>
          </div>
        </section>
        <div class="wb-edge l" data-pin="list" aria-hidden="true"><span>List</span></div><div class="wb-edge r" data-pin="map" aria-hidden="true"><span>Map</span></div>
      </div>
    </div>`;

  document.querySelectorAll("[data-hv]").forEach(b => b.addEventListener("click", async () => {
    if (wb.view === b.dataset.hv) return;
    wb.view = b.dataset.hv; wbSavePref(); await wbHero();
  }));
  document.querySelectorAll("#hc-layer [data-layer]").forEach(b => b.addEventListener("click", () => setLayer(b.dataset.layer)));
  document.getElementById("hero-reset").addEventListener("click", () => wb.hero && wb.hero.fit());

  document.getElementById("m3-retry").addEventListener("click", wbHero);
  document.getElementById("m3-to2d").addEventListener("click", () => { wb.view = "2d"; wbSavePref(); wbHero(); });
  updatePolicyButtons();
  await wbHero();
}

/* Pins: the list and the map each either wait off the edge (peek) or stay in view as a column (pin). */
const PIN_SVG = `<svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round"><path d="M6 1.8h4l-.6 4.4 2.4 2.3v1.2H4.2V8.5l2.4-2.3z"/><path d="M8 10v4.2" stroke-linecap="round"/></svg>`;
function wbPinBtn(which, cls = "pin-btn"){
  const on = wb.pin[which], what = which === "list" ? "list" : "map", key = which === "list" ? "L" : "M";
  return `<button type="button" class="${cls} pin" data-pin="${which}" aria-pressed="${on}" aria-label="Keep the ${what} in view"
    title="${on ? `Unpin the ${what}` : `Pin the ${what} in view`} (${key})">${PIN_SVG}</button>`;
}
function wbPin(which, on = !wb.pin[which]){ wbSetPins({...wb.pin, [which]:on}); }
/* Sets both pins at once. Any layout with something pinned becomes the one F brings back (remember=false only for
 * F's own clearing), so F always returns to what the lender last chose, kept between visits. */
function wbSetPins(next, remember = true){
  const mapWas = wb.pin.map;
  wb.pin = {list:!!next.list, map:!!next.map};
  if (remember && (wb.pin.list || wb.pin.map)) wb.lastPin = {...wb.pin};
  try { localStorage.setItem("canopy.pins.v2", JSON.stringify({...wb.pin, last:wb.lastPin})); } catch(e){}
  const el = document.querySelector(".wb");
  if (el){ el.dataset.list = wb.pin.list ? "pin" : "peek"; el.dataset.map = wb.pin.map ? "pin" : "peek"; }
  wbPinMarks();
  /* Once the columns have settled (0.3 s), every map on the page re-measures: the case's photo map as well as the
   * big one, since the middle column changed width. Leaflet and MapLibre both listen for window resize. */
  wb.mapNew = wb.mapNew || (wb.pin.map && !mapWas);   /* survives a quick second key press that resets the timer */
  clearTimeout(wb.settle);
  wb.settle = setTimeout(() => {
    window.dispatchEvent(new Event("resize"));
    if (wb.mapNew && wb.pin.map && wb.hero) wb.hero.select(wb.sel);
    wb.mapNew = false;
  }, 320);
}
function wbPinMarks(){
  document.querySelectorAll("button[data-pin]").forEach(b => {
    const on = wb.pin[b.dataset.pin], what = b.dataset.pin === "list" ? "list" : "map";
    b.setAttribute("aria-pressed", String(on));
    b.title = `${on ? `Unpin the ${what}` : `Pin the ${what} in view`} (${b.dataset.pin === "list" ? "L" : "M"})`;
  });
}
/* F: focus clears both sides for reading; pressed again, it brings back the last layout chosen with L or M. */
function wbFocus(){
  if (wb.pin.list || wb.pin.map) wbSetPins({list:false, map:false}, false);
  else wbSetPins(wb.lastPin);
}
document.addEventListener("click", e => {
  const b = e.target.closest && e.target.closest("[data-pin]");
  if (b && wbBuilt()) wbPin(b.dataset.pin);
});

async function wbHero(){
  if (wb.hero){ wb.hero.destroy(); wb.hero = null; }
  showDrawProblem(false);
  const holder = document.getElementById("hero-map");
  holder.innerHTML = `<div class="hero-canvas ${wb.view === "3d" ? "is-3d" : "map2d"}" role="application"
    aria-label="${wb.view === "3d" ? "3D map" : "Map"} of the rice blocks in Kedah and Perlis. The list below has the same blocks."></div>`;
  const el = holder.firstElementChild;
  try {
    if (!m3.data) m3.data = await getJSON("/api/map3d");
    syncBlockRanks(m3.data);
    if (wb.view === "3d"){
      await loadMapLibre();
      wb.hero = buildMap3D(el);
    } else {
      if (typeof L === "undefined") throw new Error("The map library did not load.");
      if (m2.outline == null){ try { m2.outline = await (await fetch("vendor/kedah_perlis.json")).json(); } catch(e){ m2.outline = false; } }
      wb.hero = buildMap2D(el);
    }
  } catch (e){
    el.innerHTML = `<div class="map-fallback">${esc(e.message)}</div>`;
  }
  wbControls(); wbLegend();
  if (wb.hero && wb.sel) wb.hero.select(wb.sel);
}

function wbControls(){
  document.querySelectorAll("[data-hv]").forEach(b => b.setAttribute("aria-pressed", String(b.dataset.hv === wb.view)));
  document.querySelectorAll("[data-phase]").forEach(b => b.setAttribute("aria-pressed", String(b.dataset.phase === wb.phase)));
  document.querySelectorAll("[data-tr]").forEach(b => b.setAttribute("aria-pressed", String(+b.dataset.tr === wb.tranche)));
  document.querySelectorAll(".wb-mon-only").forEach(e => e.hidden = !monitoring());
  document.querySelectorAll(".wb-dec-only").forEach(e => e.hidden = monitoring());
  document.body.classList.toggle("phase-monitor", monitoring());
  const note = document.getElementById("wb-season-note");
  if (note && season.data) note.textContent = seasonDayNote();
  document.getElementById("hc-layer").hidden = wb.view !== "3d";
  optionsSync();
  document.querySelectorAll("#hc-layer [data-layer]").forEach(b => b.setAttribute("aria-pressed", String(b.dataset.layer === m3.layer)));
}

function wbLegend(){
  const el = document.getElementById("hero-legend");
  if (!el) return;
  const ramp = v => `<span class="ramp">${[1, 2, 3, 4, 5].map(k => `<b style="background:var(--${v}${k})"></b>`).join("")}</span>`;
  if (monitoring()){
    el.innerHTML = Object.entries(M2_SEASON).map(([s, [c]]) => `<span><i style="background:${c}"></i>${esc(statusName(s))}</span>`).join("")
      + `<span><i ${wb.view === "3d" ? `style="background:${M2_NONE}"` : `class="hollow"`}></i>no loan</span>${wb.view === "3d" ? `<span>${m3.layer === "plots" ? "plots show their block's status, " : ""}taller = riskier</span>` : ""}`;
    return;
  }
  if (wb.view === "3d"){
    el.innerHTML = `<span>${ramp("r")}risk</span><span>taller = riskier</span><span><i style="background:${M2_HELD}"></i>held back</span>${Object.keys((typeof newApps !== "undefined" && newApps.data) || {}).length ? `<span><i class="na-key"></i>new applicant</span>` : ""}`;
    return;
  }
  el.innerHTML = `<span>${ramp("d")}risk</span><span><i class="ringed"></i>declined</span><span><i style="background:${M2_HELD}"></i>held back</span>${Object.keys((typeof newApps !== "undefined" && newApps.data) || {}).length ? `<span><i class="na-key"></i>new applicant</span>` : ""}`;
}

/* The decline rule or the phone switch changed: everything that ranks, colours or decides follows. */
function wbPolicyChanged(){
  savePref();
  updatePolicy();
  optionsSync();
  if (wb.kind === "overview") landingPage();
  if (wb.kind === "case" && wb.sel){
    const y = window.scrollY;
    renderCase(wb.sel).then(() => window.scrollTo(0, y));
  }
  if (wb.kind === "new" && wb.sel){
    const y = window.scrollY;
    renderApplicant(wb.sel).then(() => window.scrollTo(0, y));
  }
}

/* ---------- the queue: to-do list, or every block ---------- */
function wbQueue(){
  const el = document.getElementById("wb-queue");
  if (!el) return;
  if (monitoring()){ el.innerHTML = monQueueHTML(); monQueueWire(); wbQueueScroll(); return; }
  const P = state.portfolio, q = todoQueue(), all = todoAll();
  el.innerHTML = `
    <div class="q-top"><div class="q-tabs" role="group" aria-label="Which list">
      <button type="button" data-qt="todo" aria-pressed="${wb.qtab === "todo"}">To do <span class="q-count">${all.length}</span></button>
      <button type="button" data-qt="all" aria-pressed="${wb.qtab === "all"}">All farmers <span class="q-count">${P.n_plots + Object.keys(newApps.data || {}).length}</span></button>
    </div>${wbPinBtn("list")}</div>
    ${wb.qtab === "todo" ? `
      <div class="q-head">
        <span class="sub">${all.length ? "" : "Nothing to review."}</span>
        <span class="q-acts">${canAddApplicant() ? `<a class="btn q-new" href="#/new">New applicant</a>` : ""}${all.length ? `<a class="btn primary" href="${caseHref(all[0].plot)}">Start</a>` : ""}</span>
      </div>
      <div class="q-list" id="q-list">${newQueueHTML()}${TODO_GROUPS.map(([g, title]) => {
        const rows = q.filter(p => todoGroup(p) === g), nv = g === "visit" ? newVisits() : [];
        if (!rows.length && !nv.length) return "";
        const k = {held:"review", record:"record", declined:"decline", visit:"review"}[g];
        return `<h3 class="todo-h">${kindDot(k)}${title} <span class="todo-n">${rows.length + nv.length}</span></h3>` + nv.map(a =>
          `<a class="todo-row ${kindCls(k)}" href="${caseHref(a.id)}" data-plot="${a.id}"${a.id === wb.sel ? ' aria-current="true"' : ""}>
            ${whoCell(a.id)}<span class="sub">New applicant</span></a>`).join("") + rows.map(p =>
          `<a class="todo-row ${kindCls(k)}" href="#/field/${p.plot}" data-plot="${p.plot}"${p.plot === wb.sel ? ' aria-current="true"' : ""}>
            ${whoCell(p.plot)}
            <span class="sub"${p.risk_rank != null ? ` title="Approval rank, 1 = riskiest of ${state.portfolio.n_scored}"` : ""}>${p.risk_rank != null ? `Rank ${p.risk_rank}` : ""}</span></a>`).join("");
      }).join("")}</div>` : `
      <div class="filters q-filters" role="group" aria-label="Filter farmers">
        ${["all", "decline", "approve", "review", ...(Object.keys(newApps.gone || {}).length ? ["gone"] : [])].map(f => `<button type="button" class="chip" data-f="${f}"></button>`).join("")}
      </div>
      <input type="search" id="q" class="search q-search" placeholder="Search name, village or block" aria-label="Search farmers" autocomplete="off">
      <div class="q-list" id="q-list"></div>
      <div class="pager" id="pager"></div>`}`;

  el.querySelectorAll("[data-qt]").forEach(b => b.addEventListener("click", () => { wb.qtab = b.dataset.qt; wbSavePref(); wbQueue(); }));
  if (wb.qtab === "all"){
    el.querySelectorAll(".chip[data-f]").forEach(b => b.addEventListener("click", () => { state.filter = b.dataset.f; state.page = 0; wbQueueList(); }));
    const s = document.getElementById("q");
    s.value = state.q;
    s.addEventListener("input", () => { state.q = s.value; state.page = 0; wbQueueList(); });
    wbQueueList(true);
  } else wbQueueHover();
  wbQueueScroll();
}

/* Where a case stands (pre-UAT 25 Nov: the list showed the score's call even after an officer decided): the officer's
 * decision when there is one (a field visit still counts as waiting), else the score's. New applicants always wait for
 * an officer. */
const finalOutcome = (p, d) => { const k = officerCall(p.plot); return k === "approve" || k === "decline" ? k : k === "visit" || p.isNew ? "review" : d; };
const listPill = (p, d) => { if (p.gone) return `<span class="pill">Withdrawn</span>`; const k = officerCall(p.plot);
  return k || p.isNew || d === "approve" ? callPill(k, d, p.plot) : `<span class="pill ${d}">Score: ${d === "decline" ? "Decline" : "Held back"}</span>`; };
function wbQueueList(follow){
  const P = state.portfolio;
  let rows = [...Object.values(newApps.data || {}).map(a => ({plot:a.id, isNew:true, risk_rank:null})), ...P.plots]
    .map(p => { const d = p.isNew ? "review" : decisionFor(p); return {p, d, f:finalOutcome(p, d)}; })
    /* withdrawn applicants: only under their own chip, so they can still be found (pre-UAT 25 Nov) */
    .concat(Object.values(newApps.gone || {}).map(a => ({p:{plot:a.id, isNew:true, gone:true, risk_rank:null}, d:"gone", f:"gone"})));
  const count = f => f === "all" ? rows.filter(r => r.f !== "gone").length : rows.filter(r => r.f === f).length;
  document.querySelectorAll(".chip[data-f]").forEach(b => {
    b.setAttribute("aria-pressed", String(b.dataset.f === state.filter));
    b.innerHTML = `${kindDot(b.dataset.f)}${{all:"All", decline:"Declined", approve:"Approved", review:"Waiting", gone:"Withdrawn"}[b.dataset.f]} ${count(b.dataset.f)}`;
    b.title = {all:"", decline:"Declined by an officer, or by the score with no officer decision yet", approve:"Approved by an officer, or by the score with no override",
      review:"Held back, a field visit pending, or a new applicant awaiting an officer", gone:"New applicants whose application was withdrawn"}[b.dataset.f];
  });
  rows = state.filter === "all" ? rows.filter(r => r.f !== "gone") : rows.filter(r => r.f === state.filter);
  rows = rows.filter(r => matchesQuery(r.p.plot, state.q))
    .sort((a, b) => ((a.p.risk_rank ?? 1e9) - (b.p.risk_rank ?? 1e9)) || a.p.plot.localeCompare(b.p.plot));
  /* Open the page that holds the open case, so it is visible in the list. */
  if (follow && wb.sel){
    const i = rows.findIndex(r => r.p.plot === wb.sel);
    if (i >= 0) state.page = Math.floor(i / PAGE);
  }
  const shown = pageSlice(rows, state.page);
  state.page = shown.page;
  drawPager("pager", rows.length, shown.page, pg => { state.page = pg; wbQueueList(); });
  document.getElementById("q-list").innerHTML = shown.rows.map(({p, d, f}) => `<a class="q-row ${kindCls(p.isNew ? "new" : f === "decline" && p.record ? "record" : f)}" href="${caseHref(p.plot)}" data-plot="${p.plot}"${p.plot === wb.sel ? ' aria-current="true"' : ""}>
      <span class="q-rank num" title="Approval rank, 1 = riskiest">${p.risk_rank != null ? p.risk_rank : "–"}</span>
      ${whoCell(p.plot)}${listPill(p, d)}</a>`).join("") || `<p class="sub">No farmers match.</p>`;
  wbQueueHover();
}

function wbQueueHover(){
  document.querySelectorAll("#q-list [data-plot]").forEach(a => {
    a.addEventListener("mouseenter", () => wb.hero && wb.hero.focus(a.dataset.plot));
    a.addEventListener("mouseleave", () => wb.hero && wb.hero.focus(null));
  });
}
/* Keep the open case's row in view inside the list, without moving the page. */
function wbQueueScroll(){
  const list = document.getElementById("q-list"), row = list && list.querySelector('[aria-current="true"]');
  if (!row) return;
  const top = row.offsetTop - list.offsetTop;
  if (top < list.scrollTop || top + row.offsetHeight > list.scrollTop + list.clientHeight) list.scrollTop = top - list.clientHeight / 3;
}

/* ---------- the right-hand side with no case open ---------- */
/* The right-hand side with no case open: the role's landing page (landing.js). */
function wbOverview(){ landingPage(); }

/* How recent the radar is, and the weekly refresh (notebooks/refresh.py). */
const wbDate = iso => { const d = new Date(iso); return `${d.getDate()} ${MONTHS[d.getMonth()]} ${d.getFullYear()}`; };
function wbDataShort(){
  const R = state.refresh;
  if (!R) return "";
  const dot = R.state === "failed" ? "bad" : R.on_hold ? "hold" : "ok";
  return `<i class="wb-dot ${dot}" aria-hidden="true"></i>Radar to ${wbDate(R.radar_to)}`;
}
function wbDataLong(){
  const R = state.refresh;
  if (!R) return "";
  return `<p class="note wb-data-long">Radar to ${wbDate(R.radar_to)}${R.ran_at && !window.CANOPY_STATIC ? `. Last refresh ${wbDate(R.ran_at)}${R.state === "failed" ? " (failed)" : ""}` : ""}</p>`;
}

/* ---------- is the model still working? (canopy.evaluation.stability, 2026-11-06) ---------- */
const MON_NAMES = {radar_median_vh:"Radar level, last 12 months", radar_p5_vh:"Flood dips, last 12 months", score:"Score (against launch)"};
const monName = c => MON_NAMES[c] || (FEATURES[c] || {name:c}).name;
const MON_WORD = {stable:"Steady", watch:"Slight change", shifted:"Large change", passed:"Passed", failed:"Failed"};   /* 7 Dec: plain words for PSI bands */
const monDot = v => v === "shifted" || v === "failed" ? "bad" : v === "watch" ? "hold" : "ok";
function wbMonShort(){
  const S = state.stability, I = S && S.inputs;
  if (!I) return "";
  const alarm = state.refresh && state.refresh.alarm;
  return `<span class="wb-sep" aria-hidden="true"></span><i class="wb-dot ${alarm ? "bad" : monDot(I.verdict)}" aria-hidden="true"></i>${alarm ? "Model alarm" : `Incoming data: ${MON_WORD[I.verdict].toLowerCase()}`}`;
}
function wbMonitorCard(){
  const S = state.stability;
  if (!S || !S.inputs) return "";
  const I = S.inputs, alarm = state.refresh && state.refresh.alarm;
  const bts = S.backtests || [], live = bts.filter(b => b.kind === "live"), shown = live.length ? live : bts;
  const passed = shown.filter(b => b.verdict === "passed").length;
  const rows = I.table.map(r => `<tr><td>${esc(monName(r.characteristic))}</td><td class="num">${r.psi.toFixed(2)}</td>
    <td><i class="wb-dot ${monDot(r.verdict)}"></i> ${MON_WORD[r.verdict]}</td>
    <td class="sub">${r.alarmed ? "Alarm" : "Context"}</td>
    <td class="num">${r.baseline_median}</td><td class="num">${r.current_median}</td></tr>`).join("");
  const R = S.replay, M = R && R.models;
  const pct = (a, b) => `${a} of ${a + b}`;
  return `<section class="card wb-mon">
    <h2>Model monitoring</h2>
    ${alarm ? `<div class="alert"><b>Alarm.</b> ${esc(alarm)}</div>` : ""}
    <div class="mon-rows">
      <div class="mon-row"><span class="q">Input stability</span><span class="a"><i class="wb-dot ${monDot(I.verdict)}"></i>Incoming data: ${MON_WORD[I.verdict].toLowerCase()}</span>
        <span class="d">Largest shift among the inputs that can raise an alarm: ${esc(monName(I.worst))} (PSI ${I.worst_psi.toFixed(2)})${unalarmedNote(I)}</span></div>
      <div class="mon-row"><span class="q">Performance</span><span class="a"><i class="wb-dot ${passed === shown.length ? "ok" : "bad"}"></i>Back-tests: ${passed} of ${shown.length} passed</span>
        <span class="d">${live.length ? "Live seasons" : "2024 and 2025 hold-out seasons"}</span></div>
    </div>
    <details class="more"><summary>All inputs</summary>
      <div class="tbl-wrap"><table class="mon-tbl"><thead><tr><th>Input</th><th>PSI</th><th>Reading</th><th>Role</th><th>Training</th><th>Today</th></tr></thead><tbody>${rows}</tbody></table></div>
      <p class="note">PSI: below 0.10 steady, 0.10–0.25 slight change, above 0.25 large change.</p>
    </details>
    ${bts.length ? `<details class="more"><summary>Back-test details</summary>
      <div class="tbl-wrap"><table class="mon-tbl"><thead><tr><th>Season</th><th>AUC, all</th><th>Unplanted</th><th>Weak harvests</th><th>Mix</th><th>Bad rate: Elevated</th><th>Low</th><th>Result</th></tr></thead><tbody>
      ${bts.map(b => { const k = b.kinds || {}, f2 = v => v != null ? v.toFixed(2) : "–", p1 = v => v != null ? Math.round(v * 1000) / 10 + "%" : "–";
        return `<tr><td class="mono">${esc(b.window)}</td><td class="num">${f2(b.auc)}</td><td class="num">${f2(k.auc_missed)}</td><td class="num">${f2(k.auc_weak)}</td>
        <td class="sub">${k.missed != null ? `${k.missed} unplanted, ${k.weak} weak` : "–"}</td>
        <td class="num">${p1(b.rates.Elevated)}</td><td class="num">${p1(b.rates.Low)}</td>
        <td><i class="wb-dot ${monDot(b.verdict)}"></i> ${MON_WORD[b.verdict] || esc(b.verdict)}</td></tr>`; }).join("")}</tbody></table></div>
      <p class="note">Pass: AUC ≥ 0.60 and the Elevated band has a higher bad rate than Low.</p></details>` : ""}
    ${M ? `<details class="more"><summary>Regime-change replay</summary>
      <p class="note">On past seasons only, with an older radar extract (2017–2020) of the same blocks and two simpler models than the served CNN: a model trained on 2018–2020 and scored on 2024–2025, against one trained on 2021 onwards. It lost ${Math.abs(M.xgb_bagged.difference).toFixed(2)} AUC as a tree model (${M.xgb_bagged.in_regime_auc.toFixed(2)} → ${M.xgb_bagged.old_regime_auc.toFixed(2)}) and ${Math.abs(M.logreg_fixed.difference).toFixed(2)} as a logistic model (${M.logreg_fixed.in_regime_auc.toFixed(2)} → ${M.logreg_fixed.old_regime_auc.toFixed(2)}).
      The input check read "shifted" in ${R.psi_old_regime.logreg_fixed.shifted} of ${Object.values(R.psi_old_regime.logreg_fixed).reduce((a, b) => a + b, 0)} later seasons, starting with the first, before any outcome was known; in normal years it never did. The back-test failed ${R.backtest_old_regime.xgb_bagged.failed} of 9 seasons (tree model) and ${R.backtest_old_regime.logreg_fixed.failed} of 9 (logistic).</p></details>` : ""}
  </section>`;
}

/* The mid-season score, shown when the map is coloured by it: an archived example, or live once a refresh has run. */
/* Inputs that drift but can't raise the alarm (pre-UAT 25 Nov: "largest shift 0.11" sat above inputs at PSI 3.88). */
const unalarmedNote = I => { const n = (I.table || []).filter(r => !r.alarmed && r.verdict === "shifted").length;
  return n ? `. ${n} other input${n === 1 ? "" : "s"} read shifted; they drift as the radar record grows longer, so they don't raise the alarm` : ""; };
const seasonLabel = () => season.data && season.data.meta.live ? "Live" : "Archived";
function wbSeasonCard(){
  const d = season.data;
  if (!d) return "";
  const M = d.meta, counts = {};
  d.plots.forEach(p => counts[p.status] = (counts[p.status] || 0) + 1);
  return `<section class="card wb-season">
    <h2>This season <span class="tag sim">${seasonLabel()}</span></h2>
    <p class="sub">${seasonDayNote()}. All ${d.plots.length} blocks, loans or not.</p>
    <div class="wb-season-list">${Object.keys(SEASON_STATUS).filter(s => counts[s]).map(s =>
      `<p><b>${esc(statusName(s))}</b> <span class="num">${counts[s]}</span> <span class="sub">${esc(SEASON_STATUS[s].help)}</span></p>`).join("")}</div>
      </section>`;
}

/* Keys: L pins the list, M pins the map, F focus (clears both; again, brings back the last L/M layout). Escape closes the open case. */
document.addEventListener("keydown", e => {
  if (!wbBuilt() || e.defaultPrevented || e.repeat || e.metaKey || e.ctrlKey || e.altKey) return;
  if (e.target.closest && e.target.closest("input, select, textarea, [contenteditable]")) return;
  const k = e.key.toLowerCase();
  if (k === "l") wbPin("list");
  else if (k === "m") wbPin("map");
  else if (k === "f") wbFocus();
  else if (k === "escape"){
    if (typeof draw !== "undefined" && draw && draw.mode === "drawing") return;   /* plot.js: Esc cancels the outline */
    const opt = document.getElementById("opt-panel"); if (opt && !opt.hidden) return;   /* options.js: Esc closes the menu first */
    if (wb.kind !== "overview") location.hash = "#/";
  }
});
