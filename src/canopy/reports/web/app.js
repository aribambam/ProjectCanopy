/* Project Canopy — lender view (dashboard v2).
 * Read-only. Two views: the portfolio, and a step-by-step case file per field
 * that walks from satellite observation to decision. Plain JS + inline SVG;
 * Leaflet only for the maps. */

const $app = document.getElementById("app");
const SVGNS = "http://www.w3.org/2000/svg";

/* ---------- plain-language vocabulary ---------- */
const FEATURES = {
  cycles_per_year:             {name:"Seasons per year",               unit:"",       dp:2, mean:"How often the block produces a harvest. MADA's target is 2."},
  season_length_mean_days:     {name:"Typical season length",          unit:"days",   dp:0, mean:"Flood-to-dry span of a season, as the radar sees it."},
  season_length_std_days:      {name:"Season length variation",        unit:"days",   dp:1, mean:"How much season length changes from one season to the next."},
  peak_amplitude_mean_db:      {name:"Typical peak growth",            unit:"dB",     dp:2, mean:"How far the radar signal climbs by peak growth. Stands in for crop vigour."},
  peak_amplitude_std_db:       {name:"Peak growth variation",          unit:"dB",     dp:2, mean:"Good-year / bad-year swings in crop vigour."},
  growth_rate_mean_db_per_day: {name:"Growth speed",                   unit:"dB/day", dp:3, mean:"How fast the crop establishes after planting."},
  consistency_score:           {name:"Overall regularity",             unit:"of 1",   dp:2, mean:"How regular the whole cropping pattern is, combined into one number."},
  flood_anomaly_count:         {name:"Unexpected floods",              unit:"",       dp:0, mean:"Flood signatures outside the normal planting window."},
  n_canonical_events:          {name:"Seasons on record",              unit:"",       dp:0, mean:"Total cropping seasons seen since 2021."},
  observed_years:              {name:"Length of satellite record",     unit:"years",  dp:1, mean:"Identical for every block in this batch, so it cannot tell blocks apart."},
  calendar_synchrony_days:     {name:"Days off the irrigation schedule", unit:"days", dp:1, mean:"How far planting strays from the regional schedule."},
  dip_depth:                   {name:"Radar dips",                     unit:"dB",     dp:1, mean:"The lowest radar reading in each half-year, over the last two years. Shallower dips mean more risk on this rule."},
  prior_missed:                {name:"Earlier seasons left unplanted",  unit:"",       dp:0, mean:"How many earlier seasons the block showed no planting, from its own record."},
};
const REASONS = {
  amplitude_shortfall: "crop grew far less than usual",
  missed_season: "season not planted",
  flood_damage: "flood during growth",
};
/* CNN explanations name radar-curve stretches radar_<first day>_<last day>. */
const MONTHS = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"];
const monthYear = d => `${MONTHS[+d.slice(5, 7) - 1]} ${d.slice(0, 4)}`;
const span = (a, b) => a.slice(0, 4) === b.slice(0, 4)
  ? `${MONTHS[+a.slice(5, 7) - 1]}–${MONTHS[+b.slice(5, 7) - 1]} ${a.slice(0, 4)}` : `${monthYear(a)} – ${monthYear(b)}`;
const fname = f => f.startsWith("radar_")
  ? `Radar, ${span(f.split("_")[1], f.split("_")[2])}`
  : (FEATURES[f] || {name:f}).name;
/* A reason for lenders: direction first, then what, with the radar window as a muted caption. */
const reasonHTML = (f, v) => `<span class="tag ${v > 0 ? "up" : "down"}">${v > 0 ? "Raises risk" : "Lowers risk"}</span> ${f.startsWith("radar_")
  ? `Radar pattern <span class="sub">${span(f.split("_")[1], f.split("_")[2])}</span>` : esc(fname(f))}`;
/* Plain measurements, not model output: the radar dips against other blocks, and gaps in the season record. */
const gapSpan = r => `${monthYear(r.from)} – ${monthYear(r.to)}`;
const dipFact = pc => pc == null ? {t:"Radar dips", d:""}
  : pc >= 80 ? {t:"Shallow radar dips", d:`shallower than ${pc}% of blocks`}
  : pc <= 20 ? {t:"Deep radar dips", d:`deeper than ${100 - pc}% of blocks`}
  : {t:"Typical radar dips", d:""};
const heldShort = why => why.startsWith("no planting flood") ? "No planting flood in the last two seasons"
  : /^only 0 /.test(why) ? "No completed seasons" : /^only 1 /.test(why) ? "Only 1 completed season" : why;
/* What a lender should notice first about this block. */
const standsOut = p => {
  if (p.route !== "auto") return {t:"Held back", d:heldShort(p.route_reasons)};
  if (p.record) return {t:"Season record incomplete", d:`no seasons found ${gapSpan(p.record)}`};
  return dipFact(p.dip_pct);
};
const factHTML = f => `${esc(f.t)}${f.d ? ` <span class="sub">${esc(f.d)}</span>` : ""}`;

/* ---------- to-do list: what needs a person, most urgent first; follows the decline cut-off ---------- */
const TODO_GROUPS = [["held", "Held back", "Inspect. No decision yet."], ["record", "Declined, record incomplete", "Check before acting."], ["declined", "Declined", "Confirm."]];
function todoGroup(p){
  const d = decisionFor(p);
  return d === "review" ? "held" : d !== "decline" ? null : p.record ? "record" : "declined";
}
function todoQueue(){
  const byRank = state.portfolio.plots.filter(todoGroup).sort((a, b) => (a.risk_rank ?? 0) - (b.risk_rank ?? 0));
  return TODO_GROUPS.flatMap(([g]) => byRank.filter(p => todoGroup(p) === g));
}
/* Kept in this browser only. It tracks the lender's place in the list and changes no decision. */
const REVIEWED_KEY = "canopy.reviewed";
function reviewed(){ try { return new Set(JSON.parse(localStorage.getItem(REVIEWED_KEY)) || []); } catch(e){ return new Set(); } }
function setReviewed(name, on){
  const r = reviewed();
  on ? r.add(name) : r.delete(name);
  try { localStorage.setItem(REVIEWED_KEY, JSON.stringify([...r])); } catch(e){}
}
function renderTodo(){
  const q = todoQueue(), done = reviewed(), left = q.filter(p => !done.has(p.plot));
  document.getElementById("todo-title").textContent = q.length === 0 ? "Nothing to review" : left.length ? `${left.length} block${left.length === 1 ? "" : "s"} to review` : "All reviewed";
  document.getElementById("todo-go").innerHTML = left.length
    ? `<a class="btn primary" href="#/field/${left[0].plot}">${left.length === q.length ? "Start" : "Continue"}: ${left[0].plot} ›</a>` : "";
  document.getElementById("todo-list").innerHTML = TODO_GROUPS.map(([g, title, what]) => {
    const rows = q.filter(p => todoGroup(p) === g);
    if (!rows.length) return "";
    const open = rows.filter(p => !done.has(p.plot)).length;
    return `<h3 class="todo-h">${title} <span class="todo-n">${open}</span> <span class="sub">${what}</span></h3>` + rows.map(p => {
      const f = standsOut(p), isDone = done.has(p.plot);
      return `<a class="todo-row${isDone ? " done" : ""}" href="#/field/${p.plot}" data-plot="${p.plot}">
        <span class="mono">${p.plot}</span>
        <span class="todo-why">${esc(g === "held" ? f.d : factHTMLPlain(f))}</span>
        <span class="sub">${isDone ? "Reviewed" : p.risk_rank != null ? `Rank ${p.risk_rank}` : ""}</span></a>`;
    }).join("");
  }).join("") + (done.size ? `<button type="button" class="linkish" id="todo-clear">Clear reviewed</button>` : "");
  const clear = document.getElementById("todo-clear");
  if (clear) clear.addEventListener("click", () => { try { localStorage.removeItem(REVIEWED_KEY); } catch(e){} renderTodo(); });
  document.querySelectorAll(".todo-row").forEach(a => {
    a.addEventListener("mouseenter", () => { const m = markerById[a.dataset.plot]; if (m) m.mk.openTooltip(); });
    a.addEventListener("mouseleave", () => { const m = markerById[a.dataset.plot]; if (m) m.mk.closeTooltip(); });
  });
}
const factHTMLPlain = f => f.t === "Season record incomplete" ? f.d[0].toUpperCase() + f.d.slice(1) : f.d ? `${f.t}, ${f.d}` : f.t;
/* Previous / next through the to-do list, on the case file of a block that is in it. */
function queueBar(name){
  const q = todoQueue(), i = q.findIndex(p => p.plot === name);
  if (i < 0) return "";
  const group = TODO_GROUPS.find(([g]) => g === todoGroup(q[i])), prev = q[i - 1], next = q[i + 1], done = reviewed().has(name);
  return `<nav class="queue-bar" aria-label="To-do list">
    <span><b>To do ${i + 1} of ${q.length}</b> <span class="sub">${group[1]}. ${group[2]}</span></span>
    <span class="queue-acts">
      ${prev ? `<a class="btn" href="#/field/${prev.plot}">‹ Previous</a>` : ""}
      ${next ? `<a class="btn" href="#/field/${next.plot}">Next ›</a>` : ""}
      <button type="button" class="btn${done ? "" : " primary"}" id="q-done" data-next="${next ? next.plot : ""}">${done ? "Undo reviewed" : next ? "Mark reviewed, next" : "Mark reviewed, finish"}</button>
    </span></nav>`;
}
function wireQueueBar(name){
  const b = document.getElementById("q-done");
  if (!b) return;
  b.addEventListener("click", () => {
    const was = reviewed().has(name);
    setReviewed(name, !was);
    if (was) { b.textContent = b.dataset.next ? "Mark reviewed, next" : "Mark reviewed, finish"; b.classList.add("primary"); return; }
    location.hash = b.dataset.next ? "#/field/" + b.dataset.next : "#/";
  });
}
const dipServed = () => state.portfolio && state.portfolio.served_model === "dip";
const fmt = (v, dp) => v == null ? "–" : Number(v).toFixed(dp);
const pct = (p, dp=1) => (p * 100).toFixed(dp) + "%";
const sigmoid = x => 1 / (1 + Math.exp(-x));
const logit = p => Math.log(p / (1 - p));
const esc = s => String(s).replace(/[&<>"]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));

/* ---------- state ---------- */
/* Decline presets: approval share and label. Top 5% is the share the hold-out test used. */
const POLICIES = [[1, "None"], [0.95, "Top 5%"], [0.90, "Elevated"], [0.70, "Elevated + Moderate"]];
const state = {portfolio:null, approval:null, filter:"all", sort:{key:"risk_rank", dir:1}, q:"", page:0};
const PAGE = 25;
function loadPref(){ try { const v = parseFloat(sessionStorage.getItem("canopy.approval")); if (v >= 0.5 && v <= 1) state.approval = v; } catch(e){} }
function savePref(){ try { sessionStorage.setItem("canopy.approval", String(state.approval)); } catch(e){} }

/* The online version has no server: each answer was saved as a file by reports/export_site.py. */
async function getJSON(url){
  if (window.CANOPY_STATIC){
    const saved = await fetch(url.replace(/^\/api\//, "/data/") + ".json");
    if (!saved.ok) throw new Error("not included in the online version");
    return saved.json();
  }
  const r = await fetch(url);
  if (!r.ok) throw new Error((await r.text()) || r.statusText);
  return r.json();
}

/* rank 1 = riskiest. Declined = the riskiest (1 - approval) share of scored fields. */
function nDeclined(){ const n = state.portfolio.n_scored; return n - Math.round(n * state.approval); }
function decisionFor(p){
  if (p.route !== "auto") return "review";
  return p.risk_rank <= nDeclined() ? "decline" : "approve";
}
function decisionPill(d){
  const t = {approve:"Approve", decline:"Decline", review:"Held back"}[d];
  return `<span class="pill ${d}">${t}</span>`;
}

/* Risk band by rank share, the same cut-offs as the written report (narrative.RANK_BANDS). */
function band(rank, n){
  const q = rank / n;
  return q <= .10 ? {t:"Elevated", d:"riskiest 10%"} : q <= .30 ? {t:"Moderate", d:"next 20%"} : {t:"Low", d:"safest 70%"};
}
const bandText = (rank, n) => { const b = band(rank, n); return `${b.t} <span class="sub">· ${b.d}</span>`; };
/* "About k in 100 blocks in this band had a bad season" on the hold-out (B2, 30 Oct): band rates, not a block's probability. */
function bandRate(t){
  const r = state.portfolio && state.portfolio.band_bad_rates && state.portfolio.band_bad_rates[t];
  if (!r) return null;
  const v = Object.values(r).map(x => x.rate);
  return Math.round(v.reduce((a, b) => a + b, 0) / v.length * 100);
}
const bandRateText = t => { const k = bandRate(t); return k == null ? "" : ` In testing, about ${k} in 100 ${t} blocks had a bad season.`; };

/* risk colour by rank quintile among scored blocks (rank, not raw score) */
function rankColour(rank, n){
  const q = rank / n;
  const v = q <= .05 ? "--r5" : q <= .2 ? "--r4" : q <= .5 ? "--r3" : q <= .8 ? "--r2" : "--r1";
  return getComputedStyle(document.documentElement).getPropertyValue(v).trim();
}

/* ---------- router ---------- */
let maps = [];
function clearMaps(){ maps.forEach(m => m.remove()); maps = []; if (typeof draw !== "undefined") draw = null; }
async function route(){
  clearMaps();
  const h = location.hash || "#/";
  const m = h.match(/^#\/field\/(.+)$/);
  const hw = h.match(/^#\/how\/(.+)$/);
  const hp = h.match(/^#\/phone(?:\/(.+))?$/);
  document.querySelectorAll(".tabs a").forEach(a => a.removeAttribute("aria-current"));
  try {
    if (!state.portfolio){
      state.portfolio = await getJSON("/api/portfolio");
      if (state.approval == null) state.approval = state.portfolio.default_approval_rate ?? 0.97;
    }
    if (h === "#/map3d"){
      document.querySelector('[data-view="map3d"]').setAttribute("aria-current", "page");
      await renderMap3D();
    } else if (h === "#/plot"){
      document.querySelector('[data-view="plot"]').setAttribute("aria-current", "page");
      await renderCheckPlot();
    } else if (hp){
      document.querySelector('[data-view="phone"]').setAttribute("aria-current", "page");
      await renderPhone(hp[1] ? decodeURIComponent(hp[1]) : null);
    } else if (h === "#/season"){
      document.querySelector('[data-view="season"]').setAttribute("aria-current", "page");
      await renderSeason();
    } else if (hw){
      document.querySelector('[data-view="how"]').setAttribute("aria-current", "page");
      await renderHow(decodeURIComponent(hw[1]));
    } else if (m){
      const tab = document.getElementById("tab-field");
      tab.hidden = false; tab.href = h; tab.textContent = "Block " + decodeURIComponent(m[1]);
      tab.setAttribute("aria-current", "page");
      await renderCase(decodeURIComponent(m[1]));
    } else {
      document.querySelector('[data-view="portfolio"]').setAttribute("aria-current", "page");
      renderPortfolio();
    }
    window.scrollTo(0, 0);
  } catch (e){
    $app.innerHTML = `<p class="error">Couldn't load the data: ${esc(e.message)}. If the scoring files are missing, run <code>notebooks/run_layer9.py</code> first.</p>`;
  }
}
window.addEventListener("hashchange", route);
/* Printing shows the whole case file: closed sections open for paper and close again afterwards. */
window.addEventListener("beforeprint", () => document.querySelectorAll("details:not([open])").forEach(d => { d.dataset.printOpened = "1"; d.open = true; }));
window.addEventListener("afterprint", () => document.querySelectorAll("details[data-print-opened]").forEach(d => { delete d.dataset.printOpened; d.open = false; }));
if (window.CANOPY_STATIC) document.querySelector('[data-view="plot"]').hidden = true;

/* ---------- portfolio ---------- */
function renderPortfolio(){
  const P = state.portfolio;
  $app.innerHTML = `
    <div class="intro">
      <h1 id="todo-title"></h1>
    </div>
    <div class="split todo-split">
      <section class="card todo">
        <div class="todo-top"><h2>To do</h2><span id="todo-go"></span></div>
        <div class="todo-list" id="todo-list"></div>
      </section>
      <section class="card">
        <h2>Where the blocks are</h2>
        <p class="sub">Darker = riskier. Outlined = declined.</p>
        <div class="map" id="pmap"></div>
        <div class="legend">
          <span><span class="ramp"><b style="background:var(--r1)"></b><b style="background:var(--r2)"></b><b style="background:var(--r3)"></b><b style="background:var(--r4)"></b><b style="background:var(--r5)"></b></span>lower → higher risk rank</span>
          <span><i class="ring"></i>held back</span>
        </div>
      </section>
    </div>
    <section class="card policy">
        <h2>Decline</h2>
        <div class="seg" role="group" aria-label="Which blocks to decline">
          ${POLICIES.map(([v, t]) => `<button type="button" class="segb" data-ap="${v}">${t}</button>`).join("")}
        </div>
        <div id="hist"></div>
        <details class="more"><summary>Custom cut-off</summary>
          <div class="slider-row">
            <label for="approval">Approve the safest <span class="val" id="approval-val"></span></label>
            <input type="range" id="approval" min="50" max="100" step="1">
          </div>
        </details>
        <details class="more"><summary>How this tested</summary><p class="note">${P.holdout_policy ? `Tested on past seasons${P.holdout_policy.runs > 1 ? ` (${P.holdout_policy.runs} runs each)` : ""}: declining the riskiest ${Math.round(P.holdout_policy.declined_share * 100)}% of scored blocks within a season caught about ${Object.values(P.holdout_policy.caught).map(v => Math.round(v * 100) + "%").join(" and ")} of bad seasons (2024 and 2025), against ${Math.round(P.holdout_policy.declined_share * 100)}% by chance. Under the placeholder loan economics that was ${Object.values(P.holdout_policy.profit_lift).every(v => v > 0) ? "profitable" : "not reliably profitable"}. ` : ""}A risk band, not a precise ordering: individual ranks move between re-runs. ${dipServed() ? "This is a fixed rule with no training. It tied the neural network in testing." : "The model ties a simple rule and has no independent support yet."} See <a href="#/how/mada_0086">How it's built</a>.</p></details>
    </section>
    <section class="card">
      <h2>All blocks</h2>
      <div class="filters" role="group" aria-label="Filter blocks">
        <button class="chip" data-f="all">All ${P.n_plots}</button>
        <button class="chip" data-f="decline">Declined</button>
        <button class="chip" data-f="approve">Approved</button>
        <button class="chip" data-f="review">Held back</button>
        <input type="search" id="q" class="search" placeholder="Search block, e.g. mada_0241" aria-label="Search blocks" autocomplete="off">
      </div>
      <div class="tbl-wrap"><table>
        <thead><tr>
          <th><button data-k="risk_rank">Risk rank</button></th>
          <th><button data-k="plot">Block</button></th>
          <th>Decision</th>
          <th>What stands out</th>
          <th><button data-k="risk_rank">Risk band</button></th>
        </tr></thead>
        <tbody id="rows"></tbody>
      </table></div>
      <div class="pager" id="pager"></div>
    </section>`;

  const slider = document.getElementById("approval");
  slider.value = Math.round(state.approval * 100);  // slider steps are whole percents
  slider.addEventListener("input", () => { state.approval = slider.value / 100; savePref(); updatePolicy(); });
  document.querySelectorAll("[data-ap]").forEach(b => b.addEventListener("click", () => {
    state.approval = +b.dataset.ap; slider.value = Math.round(state.approval * 100); savePref(); updatePolicy();
  }));
  document.querySelectorAll(".chip[data-f]").forEach(b => b.addEventListener("click", () => { state.filter = b.dataset.f; state.page = 0; renderRows(); }));
  const q = document.getElementById("q");
  q.value = state.q;
  q.addEventListener("input", () => { state.q = q.value; state.page = 0; renderRows(); });
  document.querySelectorAll("th button").forEach(b => b.addEventListener("click", () => {
    const k = b.dataset.k;
    state.sort = {key:k, dir: state.sort.key === k ? -state.sort.dir : 1};
    state.page = 0;
    renderRows();
  }));
  drawPortfolioMap();
  updatePolicy();
}

function updatePolicy(){
  const P = state.portfolio, nd = nDeclined();
  document.getElementById("approval-val").textContent = Math.round(state.approval * 100) + "%";
  const scored = P.plots.filter(p => p.route === "auto");
  document.querySelectorAll("[data-ap]").forEach(b => b.setAttribute("aria-pressed", String(Math.abs(+b.dataset.ap - state.approval) < 1e-9)));
  drawPolicyBar(scored.length, nd);
  renderRows();
  restyleMap();
  renderTodo();
}

function drawPolicyBar(n, nd){
  const W = 520, H = 64, l = 4, r = 4, x = k => l + k / n * (W - l - r);
  let s = `<svg class="chart" viewBox="0 0 ${W} ${H}" role="img" aria-label="${nd} of ${n} scored blocks declined, by risk rank">`;
  s += `<rect x="${x(0)}" y="8" width="${x(nd) - x(0)}" height="18" fill="var(--bad)" rx="2"/>`;
  s += `<rect x="${x(nd)}" y="8" width="${x(n) - x(nd)}" height="18" fill="var(--muted)" opacity=".45" rx="2"/>`;
  [0.10, 0.30].forEach(q => s += `<line x1="${x(q * n)}" x2="${x(q * n)}" y1="4" y2="30" stroke="var(--ink)" stroke-width="1"/>`);
  [[0, 0.10, "Elevated"], [0.10, 0.30, "Moderate"], [0.30, 1, "Low"]].forEach(([a, b, t]) =>
    s += `<text x="${x((a + b) / 2 * n)}" y="44" text-anchor="middle">${t}</text>`);
  s += `<text x="${l}" y="60">rank 1 (riskiest)</text><text x="${W - r}" y="60" text-anchor="end">rank ${n}</text></svg>`;
  const rates = ["Elevated", "Moderate", "Low"].map(t => [t, bandRate(t)]).filter(([, k]) => k != null);
  s += `<p class="note">Blocks in risk order; red is declined.${rates.length ? ` Bad-season rate in testing: ${rates.map(([t, k]) => `${t} ~${k}%`).join(", ")}.` : ""}</p>`;
  document.getElementById("hist").innerHTML = s;
}

function renderRows(){
  const P = state.portfolio;
  let rows = P.plots.map(p => ({...p, decision: decisionFor(p)}));
  const count = f => f === "all" ? rows.length : rows.filter(p => p.decision === f).length;
  document.querySelectorAll(".chip[data-f]").forEach(b => {
    b.setAttribute("aria-pressed", String(b.dataset.f === state.filter));
    b.textContent = `${{all:"All", decline:"Declined", approve:"Approved", review:"Held back"}[b.dataset.f]} ${count(b.dataset.f)}`;
  });
  if (state.filter !== "all") rows = rows.filter(p => p.decision === state.filter);
  rows = rows.filter(p => matchesQuery(p.plot, state.q));
  const {key, dir} = state.sort;
  rows.sort((a, b) => {
    const av = a[key], bv = b[key];
    if (av == null && bv == null) return a.plot.localeCompare(b.plot);
    if (av == null) return 1; if (bv == null) return -1;
    return (av > bv ? 1 : av < bv ? -1 : 0) * (key === "p_distress" ? -dir : dir);
  });
  const shown = pageSlice(rows, state.page);
  state.page = shown.page;
  drawPager("pager", rows.length, shown.page, pg => { state.page = pg; renderRows(); });
  document.getElementById("rows").innerHTML = shown.rows.map(p => {
    const reason = factHTML(standsOut(p));
    const sw = p.route === "auto" ? `<span class="swatch" style="background:${rankColour(p.risk_rank, P.n_scored)}"></span> ` : "";
    return `<tr tabindex="0" data-plot="${p.plot}">
      <td class="num">${p.risk_rank != null ? sw + p.risk_rank + " <span class='sub'>of " + P.n_scored + "</span>" : "–"}</td>
      <td class="mono">${p.plot}${p.worked_example ? ' <span class="sub">· worked example</span>' : ""}</td>
      <td>${decisionPill(p.decision)}</td>
      <td>${reason}</td>
      <td>${p.risk_rank != null ? band(p.risk_rank, P.n_scored).t : "–"}</td></tr>`;
  }).join("") || `<tr><td colspan="5" class="sub">No blocks match this filter.</td></tr>`;
  document.querySelectorAll("#rows tr[data-plot]").forEach(tr => {
    const go = () => location.hash = "#/field/" + tr.dataset.plot;
    tr.addEventListener("click", go);
    tr.addEventListener("keydown", e => { if (e.key === "Enter") go(); });
  });
}

/* ---------- table search and paging (portfolio and this-season lists) ---------- */
const matchesQuery = (name, q) => !q.trim() || name.toLowerCase().includes(q.trim().toLowerCase());
function pageSlice(rows, page){
  const last = Math.max(0, Math.ceil(rows.length / PAGE) - 1), pg = Math.min(Math.max(page, 0), last);
  return {page: pg, rows: rows.slice(pg * PAGE, pg * PAGE + PAGE)};
}
function drawPager(id, n, page, go){
  const el = document.getElementById(id), pages = Math.ceil(n / PAGE);
  if (pages <= 1){ el.innerHTML = n ? `<span class="sub">${n} block${n > 1 ? "s" : ""}</span>` : ""; return; }
  el.innerHTML = `<span class="sub">${page * PAGE + 1}–${Math.min(n, page * PAGE + PAGE)} of ${n}</span>
    <button class="chip" data-pg="${page - 1}" ${page === 0 ? "disabled" : ""}>‹ Previous</button>
    <span class="sub">Page ${page + 1} of ${pages}</span>
    <button class="chip" data-pg="${page + 1}" ${page === pages - 1 ? "disabled" : ""}>Next ›</button>`;
  el.querySelectorAll("[data-pg]").forEach(b => b.addEventListener("click", () => go(+b.dataset.pg)));
}

/* ---------- maps ---------- */
const TILE_URL = "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}";
const TILE_ATTR = "Imagery © Esri, Maxar, Earthstar Geographics";
let markerById = {};
function newMap(id, opts){
  if (typeof L === "undefined"){
    document.getElementById(id).innerHTML = `<div class="map-fallback">The map needs an internet connection to load. Everything else on this page works offline.</div>`;
    return null;
  }
  const m = L.map(id, {scrollWheelZoom:false, ...opts});
  L.tileLayer(TILE_URL, {maxZoom:18, attribution:TILE_ATTR}).addTo(m);
  maps.push(m);
  return m;
}
function drawPortfolioMap(){
  const P = state.portfolio;
  const m = newMap("pmap");
  if (!m) return;
  markerById = {};
  const pts = P.plots.filter(p => p.lat != null);
  pts.forEach(p => {
    const mk = L.circleMarker([p.lat, p.lon], {radius:6, weight:1.5}).addTo(m);
    mk.bindTooltip(() => {
      const d = decisionFor(p);
      return p.route === "auto"
        ? `<b>${p.plot}</b><br>Risk rank ${p.risk_rank} of ${P.n_scored} · ${band(p.risk_rank, P.n_scored).t}<br>${{approve:"Approve",decline:"Decline"}[d]}`
        : `<b>${p.plot}</b><br>Held back for review`;
    });
    mk.on("click", () => location.hash = "#/field/" + p.plot);
    markerById[p.plot] = {mk, p};
  });
  m.fitBounds(L.latLngBounds(pts.map(p => [p.lat, p.lon])), {padding:[16,16]});
  restyleMap();
}
function restyleMap(){
  const P = state.portfolio;
  Object.values(markerById).forEach(({mk, p}) => {
    if (p.route !== "auto"){ mk.setStyle({color:"#ffffff", fillOpacity:0, opacity:.9, weight:1.5, radius:5}); return; }
    const d = decisionFor(p);
    mk.setStyle({fillColor:rankColour(p.risk_rank, P.n_scored), fillOpacity:.95,
      color: d === "decline" ? "#111" : "#ffffff", weight: d === "decline" ? 3 : 1, opacity:1, radius: d === "decline" ? 8 : 6});
    if (d === "decline") mk.bringToFront();
  });
}

/* ---------- case file ---------- */
let radarX = null;

function landCheck(c){
  const seasons = c.events.length;
  const rice = seasons >= 3;
  const crop = c.cropland_pct != null ? `${fmt(c.cropland_pct, 1)}%` : "–";
  return `<div class="checks">
    <div class="check"><span class="ck ${c.cropland_pct >= 95 ? "ok" : "warn"}"></span><div>
      <b>Land-cover map: ${crop} cropland</b>
      <span class="sub">Share of the block that ESA WorldCover (2021) classes as cropland. Blocks needed at least 95% to be sampled. This map says "cropland", not "rice", and can miss small roads or houses.</span></div></div>
    <div class="check"><span class="ck ${rice ? "ok" : "warn"}"></span><div>
      <b>Radar: ${seasons} rice season${seasons === 1 ? "" : "s"} detected since 2021</b>
      <span class="sub">${rice ? "The flood, grow, harvest pattern that only flooded paddy produces. Houses, roads and orchards never show it." : "Too few flood, grow, harvest cycles to be confident this block is active paddy. Blocks like this are never scored."}</span></div></div>
    <div class="check"><span class="ck warn"></span><div>
      <b>Parcel boundary: not available</b>
      <span class="sub">The block is a 250 m square around a sampled point, not one farmer's plot. It may take in parts of several farms, a road or a house, and nothing links it to a specific farmer. Official parcel boundaries aren't available, so the project traces its own plot outlines (step 7).</span></div></div>
  </div>`;
}

async function loadTimelapse(c){
  const el = document.getElementById("tl");
  el.innerHTML = `<p class="loading">Fetching monthly photos for ${esc(c.plot)} from Earth Engine… this can take a few minutes the first time.</p>`;
  let m;
  try { m = await getJSON(`/api/plots/${encodeURIComponent(c.plot)}/imagery`); }
  catch (e){
    if (window.CANOPY_STATIC){ el.innerHTML = `<p class="note">Monthly photos for this block run only in the local version.</p>`; return; }
    el.innerHTML = `<p class="error">Couldn't load the photos: ${esc(e.message)}</p><p class="note">This feature needs an internet connection and a working Earth Engine login (<code>earthengine authenticate</code>).</p>`; return; }
  const frames = m.frames.filter(f => f.url);
  const total = m.frames.length;
  if (!frames.length){ el.innerHTML = `<p class="sub">No month between 2021 and 2026 had a clear view of this block. That is the cloud problem the radar exists to solve.</p>`; return; }
  el.innerHTML = `
    <div class="tl">
      <figure class="tl-frame"><img id="tl-img" alt="" width="320" height="320"><figcaption id="tl-cap"></figcaption></figure>
      <div class="tl-side">
        <div class="tl-controls">
          <button class="btn" id="tl-prev" type="button" aria-label="Previous photo">‹</button>
          <button class="btn" id="tl-play" type="button">Play</button>
          <button class="btn" id="tl-next" type="button" aria-label="Next photo">›</button>
        </div>
        <label class="sub" for="tl-range">Clear photos: ${frames.length} of ${total} months</label>
        <input type="range" id="tl-range" min="0" max="${frames.length - 1}" value="0">
        <div class="tl-guide">
          <b>What to look for</b>
          <span><i style="background:#3b4a5a"></i>Dark, blue-grey or shiny: flooded for planting (radar dip)</span>
          <span><i style="background:#5f8f3e"></i>Green: rice growing (radar climbing)</span>
          <span><i style="background:#a08a5e"></i>Yellow-brown: ripe, harvested or fallow (radar falling)</span>
          <span><i style="background:#9a9a9a"></i>Roofs, roads or trees inside the block: the block is not all rice</span>
        </div>
        <p class="note">The black line on the radar chart above marks the photo's date. Months with no clear view (under ${Math.round(m.clear_min*100)}% cloud-free over the block) are skipped.</p>
      </div>
    </div>
    <div class="tl-strip" id="tl-strip">${frames.map((f, i) => `<button type="button" data-i="${i}" aria-label="${f.date}"><img src="${f.url}" alt="" loading="lazy" width="56" height="56"><span>${f.month}</span></button>`).join("")}</div>`;
  let i = 0, timer = null;
  const range = document.getElementById("tl-range"), img = document.getElementById("tl-img");
  const show = k => {
    i = (k + frames.length) % frames.length; const f = frames[i];
    img.src = f.url; img.alt = `Sentinel-2 photo of block ${c.plot} on ${f.date}`;
    document.getElementById("tl-cap").innerHTML = `<b>${f.date}</b> · ${Math.round(f.clear * 100)}% cloud-free over the block${seasonNote(c, f.date)}`;
    range.value = i;
    document.querySelectorAll("#tl-strip button").forEach(b => b.setAttribute("aria-current", String(+b.dataset.i === i)));
    const cur = document.getElementById("radar-cursor");
    if (cur && radarX){ const xx = radarX(f.date); cur.setAttribute("x1", xx); cur.setAttribute("x2", xx); cur.setAttribute("visibility", "visible"); }
  };
  range.addEventListener("input", () => show(+range.value));
  document.getElementById("tl-prev").addEventListener("click", () => show(i - 1));
  document.getElementById("tl-next").addEventListener("click", () => show(i + 1));
  document.querySelectorAll("#tl-strip button").forEach(b => b.addEventListener("click", () => show(+b.dataset.i)));
  const play = document.getElementById("tl-play");
  play.addEventListener("click", () => {
    if (timer){ clearInterval(timer); timer = null; play.textContent = "Play"; return; }
    play.textContent = "Pause"; timer = setInterval(() => show(i + 1), 900);
  });
  show(0);
}

function seasonNote(c, date){
  const h = c.history.find(w => date >= w.window_start && date <= w.window_end);
  if (!h) return "";
  if (h.excluded_from_training) return " · in a season left out of training";
  return h.distress ? ` · <span style="color:var(--bad)">recorded as a bad season (${h.reasons.map(r => REASONS[r] || r).join(", ")})</span>` : " · recorded as a normal season";
}
async function renderCase(name){
  $app.innerHTML = `<p class="loading">Loading block ${esc(name)}…</p>`;
  const c = await getJSON(`/api/plots/${encodeURIComponent(name)}/case`);
  const P = state.portfolio;
  const scored = c.route === "auto";
  const d = decisionFor(P.plots.find(p => p.plot === name));
  const lastObs = c.radar.length ? c.radar.map(r => r.date).sort().pop() : null;
  const topShap = scored ? [...c.contributions].filter(s => !isConstant(c, s.feature)).sort((a,b) => Math.abs(b.logodds) - Math.abs(a.logodds)).slice(0, 2) : [];

  const answers = scored ? `
    <div class="answers">
      <div class="answer"><span class="q">Score</span>
        <span class="a">Rank ${c.risk_rank} of ${c.n_scored}</span>
        <span class="d">${bandText(c.risk_rank, c.n_scored)}.${bandRateText(band(c.risk_rank, c.n_scored).t)}</span></div>
      <div class="answer"><span class="q">Why</span>
        <span class="reasons">${topShap.map(s => `<span>${reasonHTML(s.feature, s.logodds)}</span>`).join("")}${dipServed() ? "" : `<span><span class="tag">Measured</span> ${factHTML(dipFact(c.dip_pct))}</span>`}</span></div>
      <div class="answer"><span class="q">How far to trust it</span>
        <span class="a">Best at unplanted seasons</span>
        <span class="d">Weak on poor harvests. Not checked against repayment. ${c.n_canonical_events} seasons on record.</span></div>
    </div>` : `
    <div class="answers">
      <div class="answer"><span class="q">Score</span><span class="a">No score</span>
        <span class="d">Too little history, or no planting in the last two seasons.</span></div>
      <div class="answer"><span class="q">Why</span><span class="a">Held back</span>
        <span class="d">${esc(c.route_reasons)}.</span></div>
      <div class="answer"><span class="q">Next</span><span class="a">A person reviews it</span>
        <span class="d">No risk figure is produced for this block.</span></div>
    </div>`;

  const record = scored && c.record ? `
    <div class="alert"><b>Season record incomplete.</b> No seasons found ${gapSpan(c.record)}. ${c.record.dips
      ? "The radar still dips in that stretch, so seasons may have been missed."
      : "The radar shows no dips there either, so it may not have been planted."}${d === "decline" ? " Check step 2 before acting on this decline." : ""}</div>` : "";

  $app.innerHTML = `
    <a class="back" href="#/">← Back to portfolio</a>
    ${queueBar(name)}
    <div class="case-head">
      <div class="intro">
        <h1>Block <span class="mono">${esc(c.plot)}</span></h1>
      </div>
      <div class="case-act">${decisionPill(d)}${scored ? `<a class="chip" href="#/phone/${encodeURIComponent(c.plot)}">Add phone answers</a>` : ""}</div>
    </div>
    ${record}
    ${answers}
    ${await seasonBanner(name)}
    <section class="card step"><span class="n">1</span><div class="body">
      <h2>Where the block is</h2>
            <div class="minimap" id="cmap"></div>
      <p class="note" id="cmap-key" hidden>Outlined: traced plots, not every plot. Dashed: the block, which gets the approve or decline.</p>
      <p class="coords mono">${fmt(c.lat,5)}° N, ${fmt(c.lon,5)}° E</p>
      <details class="more"><summary>Is it rice?</summary>${landCheck(c)}</details>
    </div></section>
    <section class="card step"><span class="n">2</span><div class="body">
      <h2>What the satellite saw <span class="sub">To ${lastObs || "–"}</span></h2>
      <div class="chart-wrap" id="radar"></div>
    </div></section>
    <details class="card fold" id="step3"><summary><span class="n">3</span><span class="fold-t"><h2>Look at the block yourself</h2><span class="sub">Monthly satellite photos</span></span></summary><div class="body">
      <div id="tl"><button class="btn" id="tl-load" type="button">Load monthly photos</button>
        <p class="note">${window.CANOPY_STATIC ? "Saved for a few blocks in the online version." : "The first load can take a few minutes."}</p></div>
    </div></details>
    <details class="card fold" id="step4"><summary><span class="n">4</span><span class="fold-t"><h2>What was measured</h2><span class="sub">${c.measurements.length} measurements against all blocks</span></span></summary><div class="body">
      <p class="note">Bar: all ${c.n_scored} scored blocks. Tick: the middle block. Dot: this one.</p>
      <div class="meas" id="meas"></div>
    </div></details>
    <details class="card fold" id="step5"><summary><span class="n">5</span><span class="fold-t"><h2>${scored ? "How the model weighed it" : "Why it was not scored"}</h2><span class="sub">${scored ? "What moved this score" : "The rule that held it back"}</span></span></summary><div class="body">
      ${scored && dipServed() ? `<p class="lede">The score is a fixed rule with no training: the lowest radar reading in each of the last four half-years, per viewing angle, averaged. Shallower dips rank as riskier. This block: ${esc(factHTMLPlain(dipFact(c.dip_pct)).toLowerCase())}.</p>
      <p class="note">The bar is how far this block's dips sit from a typical block's. The other measurements in step 4 are shown for context; the rule does not use them.</p>
      <div class="chart-wrap" id="wf"></div>`
      : scored ? `<p class="lede">The model is a neural network that reads this block's last two years of radar (step 2) directly, together with the measurements (step 4) and the number of earlier seasons left unplanted. To see what drove the score, each part is swapped in turn for a typical block's and the score worked out again. Each bar is how far the score would move if only that part were typical: orange parts raise this block's risk, teal parts lower it. Radar stretches are about three months each.</p>
      <div class="chart-wrap" id="wf"></div>
      <p class="note">Unlike points on a scorecard, these bars do not add up to the score: each one answers "what if only this part were typical?". The ten largest are shown. Raw scores run high because bad seasons were weighted up in training, which is why blocks are compared by rank, not by the raw percentage. This block's raw score: ${pct(c.p_distress)} (uncalibrated).</p>`
      : `<div class="held"><p>${esc(c.route_reasons)}.</p>
      <p class="sub">Scoring would mean judging this farmer on thin evidence. A farmer should not get a worse score just because the satellite saw their field less often, so the case goes to a person instead.</p></div>`}
    </div></details>
    <details class="card fold" id="step6"><summary><span class="n">6</span><span class="fold-t"><h2>The written report</h2><span class="sub">Generated from fixed templates</span></span></summary><div class="body">
      <div class="report">${esc(c.narrative_text)}</div>
    </div></details>
    <details class="card fold" id="step7"><summary><span class="n">7</span><span class="fold-t"><h2>The plots inside this block</h2><span class="sub">Field outlines and plot scores</span></span></summary><div class="body" id="plots">
      <p class="loading">Loading plots…</p>
    </div></details>`;

  wireQueueBar(name);
  const caseMap = drawCaseMap(c);
  drawRadar(c);
  document.getElementById("tl-load").addEventListener("click", () => loadTimelapse(c));
  drawMeasurements(c);
  if (scored) drawContributions(c);
  renderPlots(c, caseMap);
}

/* ---------- step 7: plots inside the box (field layer, 2026-10-16) ---------- */
const plotNo = f => f.split("__")[1].slice(1);
async function renderPlots(c, caseMap){
  const el = document.getElementById("plots");
  let r;
  try { r = await getJSON(`/api/plots/${encodeURIComponent(c.plot)}/fields`); }
  catch (e){ el.querySelector(".loading").outerHTML = `<p class="note">Plot scores are not available: ${esc(e.message)}</p>`; return; }
  const ev = r.evidence || {};
  const evText = ev["2024"] && ev["2025"]
    ? `Tested on the 2024 and 2025 seasons, against radar-based labels: within a block, given a bad and a good plot, the plot score put the bad one first ${pct(ev["2024"].within_box_field, 0)} / ${pct(ev["2025"].within_box_field, 0)} of the time (50% is a coin toss, and the block score cannot tell them apart). Over all plots it ${ev.radar_beats_block ? "beat the block score in both years, by enough to rule out chance" : "did not clearly beat the block score in both years"} (${fmt(ev["2024"].auc_field, 2)} against ${fmt(ev["2024"].auc_area, 2)}, ${fmt(ev["2025"].auc_field, 2)} against ${fmt(ev["2025"].auc_area, 2)}). <b>Against labels from satellite greenness, which use no radar, ${ev.optical_signal_real ? "the signal held" : "it was no better than a coin toss"}</b> (${fmt(ev["2024"].optical_auc, 2)}, ${fmt(ev["2025"].optical_auc, 2)})${ev.optical_beats_block ? "" : " and did not beat the block score"}. So these scores show where the radar differs inside a block; they are not confirmed crop failures.`
    : "";
  const lede = `<p class="note"><b>The decision stays the block's.</b> Outlines are traced from satellite images, not a land survey, and neighbours farmed on the same days can show as one.</p>`;
  if (!r.fields.length){
    const none = "No plot outlines here: tracing found no paddy patch of at least 0.2 ha centred in this block.";
    el.innerHTML = `${lede}<p class="note">${none}</p>`;
    if (caseMap){
      const key = document.getElementById("cmap-key");
      key.textContent = none;
      key.hidden = false;
    }
    return;
  }
  if (caseMap) addPlotsToCaseMap(caseMap, r);
  const held = r.square_route !== "auto";
  const rows = r.fields.map(f => f.scored ? `<tr>
      <td class="num">${f.rank_in_square}</td>
      <td>Plot ${esc(plotNo(f.field))}</td>
      <td class="num">${fmt(f.area_ha, 2)} ha</td>
      <td class="num">${f.field_rank} of ${r.n_scored_total}</td>
      <td>${f.drivers.map(d => `${esc(fname(d.feature))} <span class="${d.logodds > 0 ? "dir-up" : "dir-down"}">${d.logodds > 0 ? "raises" : "lowers"}</span>`).join("; ")}</td>
    </tr>` : `<tr class="muted-row">
      <td class="num">–</td><td>Plot ${esc(plotNo(f.field))}</td><td class="num">${fmt(f.area_ha, 2)} ha</td>
      <td colspan="2">No score: ${esc(f.reason)}</td></tr>`).join("");
  el.innerHTML = `${lede}
    ${held ? `<div class="held"><p>This block is held back for a person, so its plots get no score either.</p></div>` : ""}
    <div class="minimap" id="pmap2"></div>
    <div class="legend"><span><span class="ramp"><b style="background:var(--r1)"></b><b style="background:var(--r2)"></b><b style="background:var(--r3)"></b><b style="background:var(--r4)"></b><b style="background:var(--r5)"></b></span>plot risk rank among all ${r.n_scored_total} scored plots, lower to higher</span><span><i class="ring"></i>no score</span><span>Numbers: order within this block, 1 = riskiest</span></div>
    <div class="tbl-wrap"><table>
      <thead><tr><th>Order in block</th><th>Plot</th><th>Size</th><th>Rank among all plots</th><th>What drove it</th></tr></thead>
      <tbody>${rows}</tbody></table></div>
    <p class="note">${evText} Plot scores, like block scores, are compared by rank; scores are from radar to ${esc(r.cutoff)}.</p>`;
  /* Leaflet needs a visible container, so the map is drawn when the fold first opens. */
  const fold = el.closest("details");
  if (fold.open) drawPlotsMap(c, r);
  else fold.addEventListener("toggle", () => drawPlotsMap(c, r), {once:true});
}
function drawPlotsMap(c, r){
  const m = newMap("pmap2", {zoomControl:true});
  if (!m || c.lat == null) return;
  const dLat = 125 / 111320, dLon = 125 / (111320 * Math.cos(c.lat * Math.PI / 180));
  const box = [[c.lat - dLat, c.lon - dLon], [c.lat + dLat, c.lon + dLon]];
  L.rectangle(box, {color:"#ffffff", weight:2, fill:false, dashArray:"4 4"}).addTo(m);
  r.fields.forEach(f => {
    const style = f.scored
      ? {color:"#111", weight:1, fillColor:rankColour(f.field_rank, r.n_scored_total), fillOpacity:.75}
      : {color:"#ffffff", weight:1.5, fillOpacity:0};
    const lyr = L.geoJSON(f.geometry, {style}).addTo(m);
    if (f.scored) lyr.bindTooltip(String(f.rank_in_square), {permanent:true, direction:"center", className:"plot-num"});
    lyr.bindPopup(f.scored
      ? `<b>Plot ${esc(plotNo(f.field))}</b><br>${fmt(f.area_ha, 2)} ha<br>Order in block ${f.rank_in_square} of ${r.n_scored_in_square}<br>Rank ${f.field_rank} of ${r.n_scored_total} plots`
      : `<b>Plot ${esc(plotNo(f.field))}</b><br>No score: ${esc(f.reason)}`);
  });
  m.fitBounds(box, {padding:[40, 40], maxZoom:17});
}

function isConstant(c, f){ const m = c.measurements.find(x => x.feature === f); return m && m.constant_in_batch; }

function drawCaseMap(c){
  if (c.lat == null) return;
  const m = newMap("cmap", {zoomControl:true});
  if (!m) return;
  const dLat = 125 / 111320, dLon = 125 / (111320 * Math.cos(c.lat * Math.PI / 180));
  const box = [[c.lat - dLat, c.lon - dLon], [c.lat + dLat, c.lon + dLon]];
  const square = L.rectangle(box, {color:"#ffffff", weight:2, fill:false}).addTo(m);
  m.fitBounds(box, {padding:[90, 90], maxZoom:16});
  return {map:m, square};
}
/* The plot outlines arrive after the map is drawn; the page may have moved on by then. */
function addPlotsToCaseMap({map, square}, r){
  if (!maps.includes(map)) return;
  square.setStyle({weight:1.5, dashArray:"4 4"});
  const outlines = r.fields.map(f => L.geoJSON(f.geometry, {style:{color:"#f6d28b", weight:1.5, fillOpacity:0}})
    .bindTooltip(`Plot ${esc(plotNo(f.field))} · ${fmt(f.area_ha, 2)} ha`)
    .on("click", () => {
      const fold = document.getElementById("step7");
      fold.open = true;
      fold.scrollIntoView({behavior:"smooth"});
    })
    .addTo(map));
  map.fitBounds(L.featureGroup([square, ...outlines]).getBounds(), {padding:[20, 20], maxZoom:17});
  document.getElementById("cmap-key").hidden = false;
}

function drawRadar(c){
  const W = 1000, H = 330, pad = {l:76, r:16, t:14, b:96};
  const t0 = new Date("2021-01-01").getTime(), t1 = new Date("2026-07-01").getTime();
  const x = d => pad.l + (new Date(d).getTime() - t0) / (t1 - t0) * (W - pad.l - pad.r);
  const vals = c.radar.map(r => r.vh);
  const lo = Math.floor(Math.min(...vals)) - 1, hi = Math.ceil(Math.max(...vals)) + 1;
  const plotB = H - pad.b;
  const y = v => pad.t + (hi - v) / (hi - lo) * (plotB - pad.t);
  let s = `<svg class="chart" viewBox="0 0 ${W} ${H}" role="img" aria-label="Radar signal over time for block ${c.plot}, with detected seasons and season outcomes">`;
  for (let v = Math.ceil(lo); v <= hi; v += 2){
    s += `<line class="grid" x1="${pad.l}" x2="${W-pad.r}" y1="${y(v)}" y2="${y(v)}"/><text x="${pad.l-8}" y="${y(v)+4}" text-anchor="end">${v}</text>`;
  }
  s += `<text x="14" y="${(pad.t+plotB)/2}" transform="rotate(-90 14 ${(pad.t+plotB)/2})" text-anchor="middle">radar signal (dB)</text>`;
  for (let yr = 2021; yr <= 2026; yr++){
    const xx = x(`${yr}-01-01`);
    s += `<line class="axis" x1="${xx}" x2="${xx}" y1="${pad.t}" y2="${plotB}" stroke-dasharray="2 4"/><text x="${xx+4}" y="${plotB+16}">${yr}</text>`;
  }
  if (c.record) s += `<rect class="gap-band" x="${x(c.record.from)}" y="${pad.t}" width="${x(c.record.to) - x(c.record.from)}" height="${plotB - pad.t}"><title>No seasons found ${gapSpan(c.record)}</title></rect>`;
  c.events.forEach((e, i) => {
    const a = x(e.transplant_date), b = x(new Date(new Date(e.transplant_date).getTime() + e.length_days * 864e5));
    s += `<rect x="${a}" y="${pad.t}" width="${Math.max(2, b - a)}" height="${plotB - pad.t}" fill="var(--accent-soft)"><title>Detected season ${i+1}: planted ${e.transplant_date}, ${Math.round(e.length_days)} days, ${e.status}</title></rect>`;
    s += `<line x1="${a}" x2="${a}" y1="${pad.t}" y2="${plotB}" stroke="var(--accent)" stroke-width="1" opacity=".5"/>`;
  });
  const orbits = [...new Set(c.radar.map(r => r.orbit))];
  const shades = ["var(--ink)", "var(--faint)"];
  orbits.forEach((o, i) => {
    const pts = c.radar.filter(r => r.orbit === o);
    s += `<polyline fill="none" stroke="${shades[i % 2]}" stroke-width="1" opacity=".35" points="${pts.map(r => `${x(r.date).toFixed(1)},${y(r.vh).toFixed(1)}`).join(" ")}"/>`;
    pts.forEach(r => s += `<circle cx="${x(r.date).toFixed(1)}" cy="${y(r.vh).toFixed(1)}" r="2.3" fill="${shades[i % 2]}"><title>${r.date}: ${r.vh.toFixed(1)} dB (${o.replace("_", " pass, orbit ")})</title></circle>`);
  });
  s += `<line class="axis" x1="${pad.l}" x2="${W-pad.r}" y1="${plotB}" y2="${plotB}"/>`;
  s += `<line id="radar-cursor" x1="0" x2="0" y1="${pad.t}" y2="${plotB + 52}" stroke="var(--ink)" stroke-width="1.5" visibility="hidden"/>`;
  radarX = x;
  // outcome strip
  const sy = plotB + 30, sh = 18;
  s += `<text x="${pad.l-8}" y="${sy+13}" text-anchor="end">outcome</text>`;
  c.history.forEach(h => {
    const a = x(h.window_start), b = x(h.window_end);
    const fill = h.excluded_from_training ? "var(--muted)" : h.distress ? "var(--bad)" : "var(--good)";
    const what = h.distress ? "Bad season: " + h.reasons.map(r => REASONS[r] || r).join(", ") : "Normal season";
    s += `<rect x="${a}" y="${sy}" width="${Math.max(3, b - a)}" height="${sh}" rx="3" fill="${fill}" ${h.excluded_from_training ? 'opacity=".6"' : ""}><title>${h.window_start} to ${h.window_end}: ${what}${h.excluded_from_training ? " (window left out of training: sparse satellite coverage)" : ""}</title></rect>`;
    if (h.distress) s += h.excluded_from_training
      ? `<text x="${(a+b)/2}" y="${sy+sh+14}" text-anchor="middle">bad, unused</text>`
      : `<text x="${(a+b)/2}" y="${sy+sh+14}" text-anchor="middle" style="fill:var(--bad)">bad</text>`;
  });
  // legend
  const ly = H - 12;
  s += `<circle cx="${pad.l+4}" cy="${ly-4}" r="3" fill="var(--ink)"/><text x="${pad.l+12}" y="${ly}">${orbits[0] ? orbits[0].split("_")[0].toLowerCase() + " pass" : ""}</text>`;
  if (orbits[1]) s += `<circle cx="${pad.l+124}" cy="${ly-4}" r="3" fill="var(--faint)"/><text x="${pad.l+132}" y="${ly}">${orbits[1].split("_")[0].toLowerCase()} pass</text>`;
  s += `<rect x="${pad.l+250}" y="${ly-10}" width="14" height="10" fill="var(--accent-soft)" stroke="var(--accent)" stroke-width=".5"/><text x="${pad.l+270}" y="${ly}">detected season</text>`;
  s += `<rect x="${pad.l+390}" y="${ly-10}" width="14" height="10" rx="2" fill="var(--good)"/><text x="${pad.l+410}" y="${ly}">normal season</text>`;
  s += `<rect x="${pad.l+520}" y="${ly-10}" width="14" height="10" rx="2" fill="var(--bad)"/><text x="${pad.l+540}" y="${ly}">bad season</text>`;
  s += `<rect x="${pad.l+630}" y="${ly-10}" width="14" height="10" rx="2" fill="var(--muted)"/><text x="${pad.l+650}" y="${ly}">not used in training</text>`;
  s += `</svg><p class="note">The two passes view the block from different angles, so they are kept as separate lines and never averaged. Hover over any dot, span or outcome for details.</p>`;
  document.getElementById("radar").innerHTML = s;
}

function drawMeasurements(c){
  const W = 200, H = 22;
  let s = `<span class="hd">Measurement</span><span class="hd">This block</span><span class="hd">Compared with all blocks</span><span class="hd">What it means</span>`;
  c.measurements.forEach((m, i) => {
    const f = FEATURES[m.feature] || {name:m.feature, unit:"", dp:2, mean:""};
    let strip;
    if (m.constant_in_batch || m.pool_max === m.pool_min){
      strip = `<span class="flag">Same for every block</span>`;
    } else {
      const sx = v => 8 + (v - m.pool_min) / (m.pool_max - m.pool_min) * (W - 16);
      const vx = Math.max(8, Math.min(W - 8, sx(m.value)));
      strip = `<svg width="${W}" height="${H}" viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(f.name)}: this block ${fmt(m.value,f.dp)}, range ${fmt(m.pool_min,f.dp)} to ${fmt(m.pool_max,f.dp)}">
        <line x1="8" x2="${W-8}" y1="11" y2="11" stroke="var(--line)" stroke-width="5" stroke-linecap="round"/>
        <line x1="${sx(m.pool_median)}" x2="${sx(m.pool_median)}" y1="4" y2="18" stroke="var(--faint)" stroke-width="1.5"/>
        <circle cx="${vx}" cy="11" r="5.5" fill="var(--accent)" stroke="var(--surface)" stroke-width="1.5"/>
        <title>Range ${fmt(m.pool_min,f.dp)} to ${fmt(m.pool_max,f.dp)}, middle ${fmt(m.pool_median,f.dp)}</title></svg>`;
    }
    if (i) s += `<span class="row-sep"></span>`;
    s += `<span class="nm">${esc(f.name)}</span><span class="vl">${fmt(m.value, f.dp)}${f.unit ? " " + f.unit : ""}</span><span>${strip}</span><span class="mn">${esc(f.mean)}</span>`;
  });
  document.getElementById("meas").innerHTML = s;
}

function drawContributions(c){
  const lp = logit(c.p_distress);
  const rows = [...c.contributions]
    .map(r => ({...r, pts: (c.p_distress - sigmoid(lp - r.logodds)) * 100}))
    .sort((a, b) => Math.abs(b.pts) - Math.abs(a.pts)).slice(0, 10);
  const rowH = 30, labelW = 290, W = 1000, padR = 84, top = 30;
  const H = top + rows.length * rowH + 12;
  const m = Math.max(0.5, ...rows.map(r => Math.abs(r.pts))) * 1.08;
  const half = (W - labelW - padR) / 2, x0 = labelW + half;
  const x = v => x0 + v / m * half;
  const step = [0.5, 1, 2, 5, 10, 20, 50].find(t => m / t <= 3) || 50;
  let s = `<svg class="chart" viewBox="0 0 ${W} ${H}" role="img" aria-label="How far this block's score of ${pct(c.p_distress)} would move if each part were typical">`;
  for (let v = -Math.floor(m / step) * step; v <= m; v += step) {
    s += `<line class="grid" x1="${x(v)}" x2="${x(v)}" y1="${top-6}" y2="${H-8}"/><text x="${x(v)}" y="${top-12}" text-anchor="middle">${v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(v)}${v ? " pts" : ""}</text>`;
  }
  rows.forEach((r, i) => {
    const yy = top + i * rowH, constant = isConstant(c, r.feature);
    const fill = constant ? "var(--muted)" : r.pts > 0 ? "var(--up)" : "var(--down)";
    const x1 = Math.min(x(0), x(r.pts)), w = Math.max(2, Math.abs(x(r.pts) - x(0)));
    s += `<text x="${labelW-12}" y="${yy+19}" text-anchor="end" style="fill:var(--ink)">${esc(fname(r.feature))}${constant ? " *" : ""}</text>
      <rect x="${x1}" y="${yy+6}" width="${w}" height="${rowH-12}" rx="3" fill="${fill}"><title>If this part were typical, the score would be ${pct(sigmoid(lp - r.logodds))} instead of ${pct(c.p_distress)}</title></rect>
      <text x="${x(Math.max(0, r.pts)) + 6}" y="${yy+19}">${r.pts >= 0 ? "+" : "−"}${Math.abs(r.pts).toFixed(1)} pts</text>`;
  });
  s += `<line x1="${x0}" x2="${x0}" y1="${top-6}" y2="${H-8}" stroke="var(--faint)"/></svg>`;
  if (rows.some(r => isConstant(c, r.feature))) s += `<p class="note">* Same value for every block today, so it cannot explain why one block differs from another.</p>`;
  document.getElementById("wf").innerHTML = s;
}

/* ---------- boot ---------- */
loadPref();
route();
