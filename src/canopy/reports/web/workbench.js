/* The Portfolio as one page (layout C, 2026-11-06), in two phases (layout A, same day): Decide, before planting,
 * and Monitor, during the season (monitor.js).
 * The map spans the top; the decline rule sits under it; below, the queue on the left and, on the right, either the
 * overview or the open case. Opening a case shrinks the map to a band and flies to the block. The address still
 * changes (#/field/<block>, #/plot), so a case can be linked, printed and reached with the browser's back button.
 * The map, the queue and the rule stay put between cases; only the right-hand side is redrawn. */

const wb = {hero:null, view:"2d", phase:"decide", tranche:1, tall:null, qtab:"todo", mtab:"watch", mfilter:"all", mq:"", mpage:0, sel:null, kind:null};
function wbLoadPref(){ try {
  const s = JSON.parse(sessionStorage.getItem("canopy.wb")) || {};
  if (s.view === "2d" || s.view === "3d") wb.view = s.view;
  if (s.phase === "decide" || s.phase === "monitor") wb.phase = s.phase;
  if ([1, 2, 3].includes(s.tranche)) wb.tranche = s.tranche;
  if (s.qtab === "todo" || s.qtab === "all") wb.qtab = s.qtab;
  if (s.mtab === "watch" || s.mtab === "all") wb.mtab = s.mtab;
} catch(e){} }
function wbSavePref(){ try { sessionStorage.setItem("canopy.wb", JSON.stringify({view:wb.view, phase:wb.phase, tranche:wb.tranche, qtab:wb.qtab, mtab:wb.mtab})); } catch(e){} }
const monitoring = () => wb.phase === "monitor" && !!season.data;
const wbBuilt = () => !!document.getElementById("wb-main");

/* kind: "overview" | "case" | "plot" */
async function workbench(kind, name){
  if (!wbBuilt()) await wbShell();
  $app = document.getElementById("wb-main");
  wb.kind = kind; wb.sel = kind === "case" ? name : null; wb.tall = null;
  document.querySelector(".wb").classList.toggle("has-case", kind !== "overview");   /* narrow screens put the case above the list */
  wbSize().then(() => { if (wb.hero) wb.hero.select(wb.sel); });
  wbQueue(); wbFigs();
  if (kind === "case") await renderCase(name);
  else if (kind === "plot") await renderCheckPlot();
  else if (monitoring()) monOverview();
  else wbOverview();
}

/* Decide before planting, or Monitor during the season. The credit decision never changes in Monitor. */
async function wbSetPhase(phase){
  if (phase === "monitor"){
    try { await loadSeason(); } catch(e){ return; }
  }
  wb.phase = phase; wbSavePref();
  wbControls(); wbLegend(); wbFigs(); wbQueue();
  if (wb.hero) wb.hero.restyle();
  if (wb.kind === "case" && wb.sel) renderCase(wb.sel);
  else if (wb.kind === "overview") monitoring() ? monOverview() : wbOverview();
}

function wbTeardown(){
  if (wb.hero){ wb.hero.destroy(); wb.hero = null; }
  document.body.classList.remove("wb-on");
  if (wbBuilt()) $root.innerHTML = "";
  $app = $root;
}

/* ---------- the frame: map, rule strip, queue and main column ---------- */
async function wbShell(){
  document.body.classList.add("wb-on");
  const hasPhone = phone.data && phone.data.applicants;
  if (wb.phase === "monitor"){ try { await loadSeason(); } catch(e){ wb.phase = "decide"; } }
  $root.innerHTML = `
    <div class="phase-band"><div class="phase-seg" role="group" aria-label="Phase of the loan">
      <button type="button" data-phase="decide"><b>Decide</b> before planting</button>
      <button type="button" data-phase="monitor"><b>Monitor</b> this season</button>
    </div></div>
    <section class="hero" id="hero" aria-label="Map of the blocks">
      <div class="hero-map" id="hero-map"></div>
      <div id="m3-problem" class="map3d-problem" role="alert" hidden>
        <b>The 3D map can't draw in this browser</b>
        <p>Its graphics stopped working. Try restarting the browser, or open this page in Chrome.</p>
        <div><button type="button" class="btn" id="m3-retry">Try again</button> <button type="button" class="btn" id="m3-to2d">Use the 2D map</button></div>
      </div>
      <div class="hero-ov hero-figs" id="hero-figs"></div>
      <div class="hero-ov hero-ctl">
        <div class="hseg" role="group" aria-label="Map view"><button type="button" data-hv="2d">2D</button><button type="button" data-hv="3d">3D</button></div>
        <div class="hseg" role="group" aria-label="What to show" id="hc-layer"><button type="button" data-layer="blocks">Blocks</button><button type="button" data-layer="plots">Plots</button></div>
        <button type="button" class="hbtn" id="hero-reset">Reset view</button>
        <button type="button" class="hbtn" id="hero-size" hidden></button>
      </div>
      <div class="hero-ov hero-legend" id="hero-legend"></div>
    </section>
    <div class="wb-wrap">
      <div class="wb-strip">
        <div class="wb-ctl wb-mon-only"><span class="wb-l">Hold second tranche for</span>
          <div class="seg" role="group" aria-label="Which loans have their second tranche held">
            ${TRANCHE_RULES.map(([v, t]) => `<button type="button" class="segb" data-tr="${v}">${t}</button>`).join("")}
          </div><span class="sub" id="wb-season-note"></span></div>
        <div class="wb-ctl wb-dec-only"><span class="wb-l">Decline</span>
          <div class="seg" role="group" aria-label="Which blocks to decline">
            ${POLICIES.map(([v, t]) => `<button type="button" class="segb" data-ap="${v}">${t}</button>`).join("")}
          </div></div>
        ${hasPhone ? `<div class="wb-ctl wb-dec-only"><span class="wb-l">Score with</span>
          <div class="seg" role="group" aria-label="What the score uses">
            <button type="button" class="segb" data-ph="1">Satellite + phone</button>
            <button type="button" class="segb" data-ph="0">Satellite only</button>
          </div><span class="tag sim">Simulated</span></div>` : ""}
        <span class="wb-data" id="wb-data">${wbDataShort()}${wbMonShort()}</span>
        ${window.CANOPY_STATIC ? "" : `<a class="btn wb-check" href="#/plot">Check a new plot</a>`}
      </div>
      <div class="wb">
        <aside class="card wb-queue" id="wb-queue" aria-label="Blocks"></aside>
        <div class="wb-main" id="wb-main"></div>
      </div>
    </div>`;

  document.querySelectorAll("[data-ap]").forEach(b => b.addEventListener("click", () => { state.approval = +b.dataset.ap; wbPolicyChanged(); }));
  document.querySelectorAll("[data-ph]").forEach(b => b.addEventListener("click", () => { state.withPhone = b.dataset.ph === "1"; applyPhone(); wbPolicyChanged(); }));
  document.querySelectorAll("[data-hv]").forEach(b => b.addEventListener("click", async () => {
    if (wb.view === b.dataset.hv) return;
    wb.view = b.dataset.hv; wbSavePref(); await wbHero();
  }));
  document.querySelectorAll("[data-phase]").forEach(b => b.addEventListener("click", () => { if (wb.phase !== b.dataset.phase) wbSetPhase(b.dataset.phase); }));
  document.querySelectorAll("[data-tr]").forEach(b => b.addEventListener("click", () => {
    wb.tranche = +b.dataset.tr; wbSavePref(); wbControls(); wbFigs(); wbQueue();
    if (wb.hero) wb.hero.restyle();
    if (wb.kind === "case" && wb.sel){ const y = window.scrollY; renderCase(wb.sel).then(() => window.scrollTo(0, y)); }
    else if (wb.kind === "overview") monOverview();
  }));
  document.querySelectorAll("#hc-layer [data-layer]").forEach(b => b.addEventListener("click", () => setLayer(b.dataset.layer)));
  document.getElementById("hero-reset").addEventListener("click", () => wb.hero && wb.hero.fit());
  document.getElementById("hero-size").addEventListener("click", () => {
    wb.tall = !document.getElementById("hero").classList.contains("tall");
    wbSize().then(() => wb.hero && wb.hero.fit());
  });
  document.getElementById("m3-retry").addEventListener("click", wbHero);
  document.getElementById("m3-to2d").addEventListener("click", () => { wb.view = "2d"; wbSavePref(); wbHero(); });
  updatePolicyButtons();
  await wbHero();
  wbFigs();
}

/* Tall for the overview; a band once a case is open, unless the lender asks otherwise. */
function wbSize(){
  const el = document.getElementById("hero");
  if (!el) return Promise.resolve();
  const tall = wb.tall ?? (wb.kind === "overview"), was = el.classList.contains("tall");
  el.classList.toggle("tall", tall);
  const b = document.getElementById("hero-size");
  b.hidden = wb.kind === "overview";
  b.textContent = tall ? "Shrink map" : "Expand map";
  if (was === tall) return Promise.resolve();
  return new Promise(ok => setTimeout(() => { if (wb.hero) wb.hero.resize(); ok(); }, 380));
}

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
  document.querySelectorAll("#hc-layer [data-layer]").forEach(b => b.setAttribute("aria-pressed", String(b.dataset.layer === m3.layer)));
}

function wbLegend(){
  const el = document.getElementById("hero-legend");
  if (!el) return;
  const ramp = v => `<span class="ramp">${[1, 2, 3, 4, 5].map(k => `<b style="background:var(--${v}${k})"></b>`).join("")}</span>`;
  if (monitoring()){
    const counts = {};
    state.portfolio.plots.filter(hasLoan).forEach(p => { const s = seasonOf(p.plot); if (s) counts[s.status] = (counts[s.status] || 0) + 1; });
    el.innerHTML = Object.entries(M2_SEASON).map(([s, [c]]) => `<span><i style="background:${c}"></i>${esc(s)} ${counts[s] || 0}</span>`).join("")
      + `<span><i class="hollow"></i>no loan</span>${wb.view === "3d" ? "<span>Height shows this season's risk</span>" : ""}<span class="faint">${season.data.meta.live ? "Live" : "Archived example"}, day ${season.data.meta.days}</span>`;
    return;
  }
  if (wb.view === "3d"){
    el.innerHTML = `<span>${ramp("r")}lower → higher risk</span><span>Height shows risk</span><span><i style="background:#c9ced0"></i>held back</span>`;
    return;
  }
  el.innerHTML = `<span>${ramp("d")}lower → higher risk</span><span><i class="ringed"></i>declined</span><span><i class="hollow"></i>held back</span><span class="faint">Ctrl/⌘ + scroll to zoom · plots appear close in</span>`;
}

function wbFigs(){
  const el = document.getElementById("hero-figs");
  if (!el) return;
  if (monitoring()){ monFigs(el); return; }
  const P = state.portfolio, done = reviewed(), left = todoQueue().filter(p => !done.has(p.plot)).length;
  const held = P.plots.filter(p => p.route !== "auto").length;
  el.innerHTML = `
    <button type="button" data-go="todo"><b>${left}</b><span>to review</span></button>
    <button type="button" data-go="decline"><b>${nDeclined()}</b><span>declined</span></button>
    <button type="button" data-go="review"><b>${held}</b><span>held back</span></button>`;
  el.querySelectorAll("[data-go]").forEach(b => b.addEventListener("click", () => {
    if (b.dataset.go === "todo") wb.qtab = "todo";
    else { wb.qtab = "all"; state.filter = b.dataset.go; state.page = 0; state.q = ""; }
    wbSavePref(); wbQueue();
  }));
}

/* The decline rule or the phone switch changed: everything that ranks, colours or decides follows. */
function wbPolicyChanged(){
  savePref();
  updatePolicy();
  if (wb.kind === "case" && wb.sel){
    const y = window.scrollY;
    renderCase(wb.sel).then(() => window.scrollTo(0, y));
  }
}

/* ---------- the queue: to-do list, or every block ---------- */
function wbQueue(){
  const el = document.getElementById("wb-queue");
  if (!el) return;
  if (monitoring()){ el.innerHTML = monQueueHTML(); monQueueWire(); wbQueueScroll(); return; }
  const P = state.portfolio, q = todoQueue(), done = reviewed(), left = q.filter(p => !done.has(p.plot));
  el.innerHTML = `
    <div class="q-tabs" role="group" aria-label="Which list">
      <button type="button" data-qt="todo" aria-pressed="${wb.qtab === "todo"}">To do <span class="q-count">${left.length}</span></button>
      <button type="button" data-qt="all" aria-pressed="${wb.qtab === "all"}">All blocks <span class="q-count">${P.n_plots}</span></button>
    </div>
    ${wb.qtab === "todo" ? `
      <div class="q-head">
        <span class="sub">${q.length === 0 ? "Nothing to review." : left.length ? "Blocks that need a person, most urgent first." : "All reviewed."}</span>
        ${left.length ? `<a class="btn primary" href="#/field/${left[0].plot}">${left.length === q.length ? "Start" : "Continue"} ›</a>` : ""}
      </div>
      <div class="q-list" id="q-list">${TODO_GROUPS.map(([g, title, what]) => {
        const rows = q.filter(p => todoGroup(p) === g);
        if (!rows.length) return "";
        const open = rows.filter(p => !done.has(p.plot)).length;
        return `<h3 class="todo-h">${title} <span class="todo-n">${open}</span> <span class="sub">${what}</span></h3>` + rows.map(p => {
          const f = standsOut(p), isDone = done.has(p.plot);
          return `<a class="todo-row${isDone ? " done" : ""}" href="#/field/${p.plot}" data-plot="${p.plot}"${p.plot === wb.sel ? ' aria-current="true"' : ""}>
            <span class="mono">${p.plot}</span>
            <span class="sub">${isDone ? "Reviewed" : p.risk_rank != null ? `Rank ${p.risk_rank}` : ""}</span>
            <span class="todo-why">${esc(g === "held" ? f.d : factHTMLPlain(f))}</span></a>`;
        }).join("");
      }).join("")}
      ${done.size ? `<button type="button" class="linkish" id="todo-clear">Clear reviewed</button>` : ""}</div>` : `
      <div class="filters q-filters" role="group" aria-label="Filter blocks">
        ${["all", "decline", "approve", "review"].map(f => `<button type="button" class="chip" data-f="${f}"></button>`).join("")}
      </div>
      <input type="search" id="q" class="search q-search" placeholder="Search, e.g. mada_0241" aria-label="Search blocks" autocomplete="off">
      <div class="q-list" id="q-list"></div>
      <div class="pager" id="pager"></div>`}`;

  el.querySelectorAll("[data-qt]").forEach(b => b.addEventListener("click", () => { wb.qtab = b.dataset.qt; wbSavePref(); wbQueue(); }));
  const clear = document.getElementById("todo-clear");
  if (clear) clear.addEventListener("click", () => { try { localStorage.removeItem(REVIEWED_KEY); } catch(e){} wbQueue(); wbFigs(); });
  if (wb.qtab === "all"){
    el.querySelectorAll(".chip[data-f]").forEach(b => b.addEventListener("click", () => { state.filter = b.dataset.f; state.page = 0; wbQueueList(); }));
    const s = document.getElementById("q");
    s.value = state.q;
    s.addEventListener("input", () => { state.q = s.value; state.page = 0; wbQueueList(); });
    wbQueueList(true);
  } else wbQueueHover();
  wbQueueScroll();
}

function wbQueueList(follow){
  const P = state.portfolio, n = P.n_scored;
  let rows = P.plots.map(p => ({p, d:decisionFor(p)}));
  const count = f => f === "all" ? rows.length : rows.filter(r => r.d === f).length;
  document.querySelectorAll(".chip[data-f]").forEach(b => {
    b.setAttribute("aria-pressed", String(b.dataset.f === state.filter));
    b.textContent = `${{all:"All", decline:"Declined", approve:"Approved", review:"Held back"}[b.dataset.f]} ${count(b.dataset.f)}`;
  });
  if (state.filter !== "all") rows = rows.filter(r => r.d === state.filter);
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
  document.getElementById("q-list").innerHTML = shown.rows.map(({p, d}) => {
    const ph = phoneOn() && p.route === "auto" && p.phone_shift != null && !phoneTypical(p.phone_shift)
      ? ` · phone ${p.phone_shift > 0 ? "raises" : "lowers"} risk` : "";
    return `<a class="q-row" href="#/field/${p.plot}" data-plot="${p.plot}"${p.plot === wb.sel ? ' aria-current="true"' : ""}>
      <span class="q-rank num">${p.risk_rank != null ? `<span class="swatch" style="background:${rankColour(p.risk_rank, n)}"></span>${p.risk_rank}` : "–"}</span>
      <span class="mono">${p.plot}</span>${decisionPill(d)}
      <span class="q-why">${factHTML(standsOut(p))}${ph}</span></a>`;
  }).join("") || `<p class="sub">No blocks match.</p>`;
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
function wbOverview(){
  const P = state.portfolio, q = todoQueue(), done = reviewed(), left = q.filter(p => !done.has(p.plot));
  $app.innerHTML = `
    <section class="card wb-hello">
      <div>
        <h1>${q.length === 0 ? "Nothing to review" : left.length ? `${left.length} block${left.length === 1 ? "" : "s"} to review` : "All reviewed"}</h1>
        <p class="sub">Pick a block from the list or the map. Its case opens here: how the decision was made, then Part 1 (satellite) and Part 2 (phone, simulated).</p>
        ${wbDataLong()}
      </div>
      ${left.length ? `<a class="btn primary" href="#/field/${left[0].plot}">${left.length === q.length ? "Start" : "Continue"}: ${left[0].plot} ›</a>` : ""}
    </section>
    ${wbMonitorCard()}
    <section class="card policy">
      <h2>Decline</h2>
      ${P.holdout_policy && P.holdout_policy.false_decline ? (() => { const H = P.holdout_policy, f = Object.values(H.false_decline), b = Object.values(H.base_bad);
        const hit = f.map(v => Math.round((1 - v) * 100)), base = b.map(v => Math.round(v * 100));
        const rng = a => Math.min(...a) === Math.max(...a) ? `${a[0]}%` : `${Math.min(...a)}–${Math.max(...a)}%`;
        return `<p class="sub cut-cost">In testing, ${rng(hit)} of declined blocks had a bad season, against ${rng(base)} of all blocks. The rest would have farmed normally, so <b>an officer confirms every decline</b> before the farmer is told.</p>`; })() : ""}
      <div id="hist"></div>
      <details class="more"><summary>Custom cut-off</summary>
        <div class="slider-row">
          <label for="approval">Approve the safest <span class="val" id="approval-val"></span></label>
          <input type="range" id="approval" min="50" max="100" step="1">
        </div>
      </details>
      <details class="more"><summary>How this tested</summary><p class="note">${P.holdout_policy ? `Tested on past seasons${P.holdout_policy.runs > 1 ? ` (${P.holdout_policy.runs} runs each)` : ""}: declining the riskiest ${Math.round(P.holdout_policy.declined_share * 100)}% of scored blocks within a season caught about ${Object.values(P.holdout_policy.caught).map(v => Math.round(v * 100) + "%").join(" and ")} of bad seasons (2024 and 2025), against ${Math.round(P.holdout_policy.declined_share * 100)}% by chance. ${P.holdout_policy.terms ? `Under placeholder loan terms (RM${P.holdout_policy.terms.principal_rm.toLocaleString()} loan, ${Math.round(P.holdout_policy.terms.margin * 100)}% margin, ${Math.round(P.holdout_policy.terms.loss_in_bad_season * 100)}% of the loan lost in a bad season; not a real lender's), profit changed by ${Object.values(P.holdout_policy.profit_lift).map(v => (v > 0 ? "+" : "") + Math.round(v * 100) + "%").join(" and ")}. Declining pays only if a bad season costs more than about ${Object.values(P.holdout_policy.breakeven_loss).map(v => Math.round(v * 100) + "%").sort().join("–")} of the loan. ` : ""}` : ""}A risk band, not a precise ordering: individual ranks move between re-runs. ${dipServed() ? "This is a fixed rule with no training. It tied the neural network in testing." : "The model ties a simple rule and has no independent support yet."}${phoneOn() ? ` These test figures are for the satellite score alone; phone answers are simulated and have never been tested on farmers.` : ""} See <a href="#/how/mada_0086">How it's built</a>.</p></details>
    </section>`;
  const slider = document.getElementById("approval");
  slider.value = Math.round(state.approval * 100);
  slider.addEventListener("input", () => { state.approval = slider.value / 100; savePref(); updatePolicy(); });
  updatePolicy();
}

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
  const when = R.ran_at ? ` Last run ${wbDate(R.ran_at)}${R.state === "failed" ? ": <b>failed</b>, the scores shown are from the run before" : R.state === "held" ? ", on hold" : ""}.` : "";
  return `<p class="note wb-data-long">Radar to ${wbDate(R.radar_to)}. ${window.CANOPY_STATIC ? "A saved copy: it does not refresh."
    : `Refreshes every ${esc(R.schedule)}${R.on_hold ? `; ${esc(R.hold_reason)}` : ""}.${when}`}${R.notice ? ` ${esc(R.notice)}` : ""}</p>`;
}

/* ---------- is the model still working? (canopy.evaluation.stability, 2026-11-06) ---------- */
const MON_NAMES = {radar_median_vh:"Radar level, last 12 months", radar_p5_vh:"Flood dips, last 12 months", score:"Score (against launch)"};
const monName = c => MON_NAMES[c] || (FEATURES[c] || {name:c}).name;
const MON_WORD = {stable:"Stable", watch:"Watch", shifted:"Shifted", passed:"Passed", failed:"Failed"};
const monDot = v => v === "shifted" || v === "failed" ? "bad" : v === "watch" ? "hold" : "ok";
function wbMonShort(){
  const S = state.stability, I = S && S.inputs;
  if (!I) return "";
  const alarm = state.refresh && state.refresh.alarm;
  return `<span class="wb-sep" aria-hidden="true"></span><i class="wb-dot ${alarm ? "bad" : monDot(I.verdict)}" aria-hidden="true"></i>${alarm ? "Model alarm" : `Inputs: ${MON_WORD[I.verdict].toLowerCase()}`}`;
}
function wbMonitorCard(){
  const S = state.stability;
  if (!S || !S.inputs) return "";
  const I = S.inputs, alarm = state.refresh && state.refresh.alarm;
  const bts = S.backtests || [], live = bts.filter(b => b.kind === "live"), shown = live.length ? live : bts;
  const passed = shown.filter(b => b.verdict === "passed").length;
  const rows = I.table.map(r => `<tr><td>${esc(monName(r.characteristic))}</td><td class="num">${r.psi.toFixed(2)}</td>
    <td><i class="wb-dot ${monDot(r.verdict)}"></i> ${MON_WORD[r.verdict]}</td>
    <td class="sub">${r.alarmed ? "Raises the alarm" : r.why_not_alarmed === "record length" ? "Moves with record length" : "Context"}</td>
    <td class="num">${r.baseline_median}</td><td class="num">${r.current_median}</td></tr>`).join("");
  const R = S.replay, M = R && R.models;
  const pct = (a, b) => `${a} of ${a + b}`;
  return `<section class="card wb-mon">
    <h2>Is the model still working?</h2>
    ${alarm ? `<div class="alert"><b>Alarm.</b> ${esc(alarm)}</div>` : ""}
    <div class="mon-rows">
      <div class="mon-row"><span class="q">Before outcomes</span><span class="a"><i class="wb-dot ${monDot(I.verdict)}"></i>Inputs ${MON_WORD[I.verdict].toLowerCase()}</span>
        <span class="d">Today's blocks against the training seasons. Largest change: ${esc(monName(I.worst))} (PSI ${I.worst_psi.toFixed(2)}).</span></div>
      <div class="mon-row"><span class="q">After outcomes</span><span class="a"><i class="wb-dot ${passed === shown.length ? "ok" : "bad"}"></i>Back-tests: ${passed} of ${shown.length} passed</span>
        <span class="d">${live.length ? "Seasons scored live, once their outcomes came in." : "The held-out seasons of 2024 and 2025. A live season is added once its outcomes are in."}</span></div>
    </div>
    <details class="more"><summary>All inputs</summary>
      <div class="tbl-wrap"><table class="mon-tbl"><thead><tr><th>Input</th><th>PSI</th><th>Reading</th><th>Role</th><th>Training</th><th>Today</th></tr></thead><tbody>${rows}</tbody></table></div>
      <p class="note">PSI below 0.10 is stable, 0.10–0.25 watch, above 0.25 shifted (the usual credit-scoring reading). Only the four averages raise the alarm. Five inputs move as the record gets longer, with nothing changing on the ground, so they are shown, not counted; the model now sees seasons per year above most of its training values. Radar level is shared by every block in a year and moves with the weather. The score is compared with launch. The alarm's pre-set response: send declines to a person until the model is retrained.</p>
    </details>
    ${bts.length ? `<details class="more"><summary>Back-test details</summary>
      <div class="tbl-wrap"><table class="mon-tbl"><thead><tr><th>Season</th><th>AUC, all</th><th>Unplanted</th><th>Weak harvests</th><th>Mix</th><th>Bad rate: Elevated</th><th>Low</th><th>Result</th></tr></thead><tbody>
      ${bts.map(b => { const k = b.kinds || {}, f2 = v => v != null ? v.toFixed(2) : "–", p1 = v => v != null ? Math.round(v * 1000) / 10 + "%" : "–";
        return `<tr><td class="mono">${esc(b.window)}</td><td class="num">${f2(b.auc)}</td><td class="num">${f2(k.auc_missed)}</td><td class="num">${f2(k.auc_weak)}</td>
        <td class="sub">${k.missed != null ? `${k.missed} unplanted, ${k.weak} weak` : "–"}</td>
        <td class="num">${p1(b.rates.Elevated)}</td><td class="num">${p1(b.rates.Low)}</td>
        <td><i class="wb-dot ${monDot(b.verdict)}"></i> ${MON_WORD[b.verdict] || esc(b.verdict)}</td></tr>`; }).join("")}</tbody></table></div>
      <p class="note">A season passes if its ranking holds (AUC at least 0.60) and the Elevated band does worse than the Low band. The two kinds are shown apart, each against normal seasons: the model ranks unplanted seasons well and weak harvests barely, so a season of mostly weak harvests can read low without the model having broken.</p></details>` : ""}
    ${M ? `<details class="more"><summary>What a regime change looks like (replay)</summary>
      <p class="note">On past seasons only: a model trained on 2018–2020 and scored on 2024–2025, against one trained on 2021 onwards. It lost ${Math.abs(M.xgb_bagged.difference).toFixed(2)} AUC as a tree model (${M.xgb_bagged.in_regime_auc.toFixed(2)} → ${M.xgb_bagged.old_regime_auc.toFixed(2)}) and ${Math.abs(M.logreg_fixed.difference).toFixed(2)} as a logistic model (${M.logreg_fixed.in_regime_auc.toFixed(2)} → ${M.logreg_fixed.old_regime_auc.toFixed(2)}).
      The input check read "shifted" in ${R.psi_old_regime.logreg_fixed.shifted} of ${Object.values(R.psi_old_regime.logreg_fixed).reduce((a, b) => a + b, 0)} later seasons, starting with the first, before any outcome was known; in normal years it never did. The back-test failed ${R.backtest_old_regime.xgb_bagged.failed} and ${R.backtest_old_regime.logreg_fixed.failed} of 9 seasons. The choice of which inputs raise the alarm was made after this replay, so the replay does not test that choice independently.</p></details>` : ""}
  </section>`;
}

/* The mid-season score, shown when the map is coloured by it: an archived example, or live once a refresh has run. */
const seasonLabel = () => season.data && season.data.meta.live ? "Live, experimental" : "Archived example, experimental";
function wbSeasonCard(){
  const d = season.data;
  if (!d) return "";
  const M = d.meta, counts = {};
  d.plots.forEach(p => counts[p.status] = (counts[p.status] || 0) + 1);
  return `<section class="card wb-season">
    <h2>This season <span class="tag sim">${seasonLabel()}</span></h2>
    <p class="sub">${seasonDayNote()}. The mid-season score: a behavioural score, read from the season's own radar.</p>
    <div class="wb-season-list">${Object.keys(SEASON_STATUS).filter(s => counts[s]).map(s =>
      `<p><b>${esc(s)}</b> <span class="num">${counts[s]}</span> <span class="sub">${esc(SEASON_STATUS[s].help)}</span></p>`).join("")}</div>
    <details class="more"><summary>What is this?</summary><p class="note">In credit terms, Decide is an application score: it only knows a block's history. This is a behavioural score: it also sees how the season is going, so it manages loans already out and never enters the credit decision. Bagged XGBoost, trained on ${M.trained_on_rows.toLocaleString()} past block-seasons scored at day ${M.days}. How far to trust it is in each case's Part 3. The 10% / 20% bands are a display choice, not tuned.</p></details>
  </section>`;
}

/* Escape closes the open case. */
document.addEventListener("keydown", e => {
  if (e.key !== "Escape" || !wbBuilt() || wb.kind === "overview") return;
  if (e.target.closest && e.target.closest("input, select, textarea")) return;
  location.hash = "#/";
});
