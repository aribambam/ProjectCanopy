/* "This season": the mid-season monitoring score for the season under way.
 * Credit analogy: the pre-season score is an application score; this one is
 * a behavioural score -- it also sees how the current season is going. */

const SEASON_STATUS = {
  "Falling behind":        {color:"--r5", order:0, help:"Among the riskiest 10% of scored blocks this season."},
  "No planting flood yet": {color:"--ink", order:1, help:"The radar hasn't seen this block flood for planting this season."},
  "Watch":                 {color:"--r3", order:2, help:"The next 20% by risk."},
  "On track":              {color:"--accent", order:3, help:"The remaining 70%."},
  "Held back":             {color:"--faint", order:4, help:"Held back for a person (same as the credit score): no planting seen in the last two seasons, or too little history."},
};
const season = {data:null, filter:"all", q:"", page:0};

async function loadSeason(){
  if (!season.data) season.data = await getJSON("/api/monitoring");
  return season.data;
}

function seasonSignal(p){
  if (p.route !== "auto") return `<span class="sub">Not scored</span>`;
  if (!(p.flood_seen >= 0.5)) return "No planting flood seen yet";
  const parts = [];
  if (p.days_to_flood != null) parts.push(p.days_to_flood <= 0 ? "flooded as the season opened" : `flooded on day ${Math.round(p.days_to_flood)} of the season`);
  if (p.rise_since_min_db != null) parts.push(`crop signal has risen ${p.rise_since_min_db.toFixed(1)} dB since`);
  return parts.join("; ");
}

async function renderSeason(){
  $app.innerHTML = `<p class="loading">Loading this season's monitoring scores…</p>`;
  const d = await loadSeason(), M = d.meta;
  const counts = {}; d.plots.forEach(p => counts[p.status] = (counts[p.status] || 0) + 1);
  const statuses = Object.keys(SEASON_STATUS).filter(s => counts[s]);
  $app.innerHTML = `
    <div class="intro">
      <span class="kicker">This season · day ${M.days}</span>
      <h1>Which blocks are falling behind this season?</h1>
      <p>The season opened on <b>${esc(M.season_start)}</b>; the latest radar reading is from <b>${esc(M.archive_end)}</b>. This mid-season score also sees how <i>this</i> season is going: whether each block flooded for planting, when, and how fast the crop is growing.</p>
    </div>
    <div class="analogy-box">
      <b>In credit-scoring terms</b>
      <span>The Portfolio view is an <b>application score</b>: it only knows each block's history. This view is a <b>behavioural score</b>: it watches the loan while it's running. It's an early-warning tool, not a credit decision. <span class="sub">Experimental: an archived example season, scored by an earlier tree model (bagged XGBoost). Its accuracy has not been re-tested on the current hold-out, so no figure is shown.</span></span>
    </div>
    <div class="figures season-figs">
      ${statuses.map(s => `<button class="fig sfig" type="button" data-s="${esc(s)}" aria-pressed="false"><span class="v" style="color:var(${SEASON_STATUS[s].color})">${counts[s]}</span><span class="l">${esc(s)}</span></button>`).join("")}
    </div>
    <div class="split">
      <section class="card">
        <h2>Where they are</h2>
        <p class="sub">Click a block for its case file.</p>
        <div class="map" id="smap"></div>
        <div class="legend">${statuses.map(s => `<span><i style="background:var(${SEASON_STATUS[s].color})${s==="Held back"?";background:transparent;border:2px solid var(--faint)":""}"></i>${esc(s)}</span>`).join("")}</div>
      </section>
      <section class="card" style="display:flex;flex-direction:column;gap:10px">
        <h2>What each status means</h2>
        ${statuses.map(s => `<p><b style="color:var(${SEASON_STATUS[s].color})">${esc(s)}</b> <span class="sub">${esc(SEASON_STATUS[s].help)}</span></p>`).join("")}
        <p class="note">The 10% / 20% bands are a display choice, not tuned. The model was trained on ${M.trained_on_rows.toLocaleString()} past block-seasons scored at the same day ${M.days}.</p>
      </section>
    </div>
    <section class="card">
      <h2>Blocks by mid-season risk</h2>
      <div class="filters" role="group" aria-label="Filter by status">
        <button class="chip" data-sf="all">All ${d.plots.length}</button>
        ${statuses.map(s => `<button class="chip" data-sf="${esc(s)}">${esc(s)}</button>`).join("")}
        <input type="search" id="sq" class="search" placeholder="Search block, e.g. mada_0241" aria-label="Search blocks" autocomplete="off">
      </div>
      <div class="tbl-wrap"><table>
        <thead><tr><th>Rank</th><th>Block</th><th>Status</th><th>What the radar shows this season</th></tr></thead>
        <tbody id="srows"></tbody>
      </table></div>
      <div class="pager" id="spager"></div>
    </section>`;

  const setFilter = f => { season.filter = f; season.page = 0; drawSeasonRows(); };
  const sq = document.getElementById("sq");
  sq.value = season.q;
  sq.addEventListener("input", () => { season.q = sq.value; season.page = 0; drawSeasonRows(); });
  document.querySelectorAll("[data-sf]").forEach(b => b.addEventListener("click", () => setFilter(b.dataset.sf)));
  document.querySelectorAll(".sfig").forEach(b => b.addEventListener("click", () => setFilter(b.dataset.s)));
  drawSeasonRows();
  drawSeasonMap();
}

function drawSeasonRows(){
  const d = season.data;
  document.querySelectorAll("[data-sf]").forEach(b => b.setAttribute("aria-pressed", String(b.dataset.sf === season.filter)));
  document.querySelectorAll(".sfig").forEach(b => b.setAttribute("aria-pressed", String(b.dataset.s === season.filter)));
  let rows = d.plots.filter(p => (season.filter === "all" || p.status === season.filter) && matchesQuery(p.plot, season.q));
  rows.sort((a, b) => ((a.rank ?? 1e9) - (b.rank ?? 1e9)) || (SEASON_STATUS[a.status].order - SEASON_STATUS[b.status].order));
  const n = d.plots.filter(p => p.route === "auto").length;
  const shown = pageSlice(rows, season.page);
  season.page = shown.page;
  drawPager("spager", rows.length, shown.page, pg => { season.page = pg; drawSeasonRows(); });
  document.getElementById("srows").innerHTML = shown.rows.map(p => `<tr tabindex="0" data-plot="${p.plot}">
      <td class="num">${p.rank != null ? p.rank + ` <span class="sub">of ${n}</span>` : "–"}</td>
      <td class="mono">${p.plot}</td>
      <td><span class="pill" style="background:color-mix(in srgb, var(${SEASON_STATUS[p.status].color}) 16%, transparent); color:var(${SEASON_STATUS[p.status].color})">${esc(p.status)}</span></td>
      <td>${seasonSignal(p)}</td></tr>`).join("") || `<tr><td colspan="4" class="sub">No blocks match this filter.</td></tr>`;
  document.querySelectorAll("#srows tr[data-plot]").forEach(tr => {
    const go = () => location.hash = "#/field/" + tr.dataset.plot;
    tr.addEventListener("click", go); tr.addEventListener("keydown", e => { if (e.key === "Enter") go(); });
  });
}

function drawSeasonMap(){
  const m = newMap("smap");
  if (!m) return;
  const pts = season.data.plots.filter(p => p.lat != null);
  const cv = n => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
  pts.sort((a, b) => SEASON_STATUS[b.status].order - SEASON_STATUS[a.status].order).forEach(p => {
    const st = SEASON_STATUS[p.status], held = p.status === "Held back";
    const mk = L.circleMarker([p.lat, p.lon], held
      ? {radius:5, color:"#ffffff", weight:1.5, fillOpacity:0, opacity:.9}
      : {radius: st.order === 0 ? 8 : 6, fillColor: cv(st.color), fillOpacity:.95, color:"#ffffff", weight:1}).addTo(m);
    mk.bindTooltip(`<b>${p.plot}</b><br>${p.status}${p.rank != null ? `<br>rank ${p.rank}` : ""}`);
    mk.on("click", () => location.hash = "#/field/" + p.plot);
  });
  m.fitBounds(L.latLngBounds(pts.map(p => [p.lat, p.lon])), {padding:[16, 16]});
}

/* small banner for the case file */
async function seasonBanner(name){
  try {
    const d = await loadSeason();
    const p = d.plots.find(x => x.plot === name);
    if (!p) return "";
    const st = SEASON_STATUS[p.status];
    return `<div class="analogy-box"><b>This season so far (day ${d.meta.days})</b><span><span class="pill" style="background:color-mix(in srgb, var(${st.color}) 16%, transparent); color:var(${st.color})">${esc(p.status)}</span> ${p.rank != null ? `This-season watch rank ${p.rank} of ${d.plots.filter(x => x.rank != null).length} (a separate score that also sees this season so far; the risk rank above uses past seasons only). ` : ""}${seasonSignal(p)}. <a href="#/season">See this season</a></span></div>`;
  } catch (e) { return ""; }
}
