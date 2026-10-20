/* Project Canopy — lender view (dashboard v2).
 * Read-only. Two views: the portfolio, and a step-by-step case file per field
 * that walks from satellite observation to decision. Plain JS + inline SVG;
 * Leaflet only for the maps. */

const $app = document.getElementById("app");
const SVGNS = "http://www.w3.org/2000/svg";

/* ---------- plain-language vocabulary ---------- */
const FEATURES = {
  cycles_per_year:             {name:"Seasons per year",               unit:"",       dp:2, mean:"How often the field produces a harvest. MADA's target is 2."},
  season_length_mean_days:     {name:"Typical season length",          unit:"days",   dp:0, mean:"Flood-to-dry span of a season, as the radar sees it."},
  season_length_std_days:      {name:"Season length variation",        unit:"days",   dp:1, mean:"How much season length changes from one season to the next."},
  peak_amplitude_mean_db:      {name:"Typical peak growth",            unit:"dB",     dp:2, mean:"How far the radar signal climbs by peak growth. Stands in for crop vigour."},
  peak_amplitude_std_db:       {name:"Peak growth variation",          unit:"dB",     dp:2, mean:"Good-year / bad-year swings in crop vigour."},
  growth_rate_mean_db_per_day: {name:"Growth speed",                   unit:"dB/day", dp:3, mean:"How fast the crop establishes after planting."},
  consistency_score:           {name:"Overall regularity",             unit:"of 1",   dp:2, mean:"How regular the whole cropping pattern is, combined into one number."},
  flood_anomaly_count:         {name:"Unexpected floods",              unit:"",       dp:0, mean:"Flood signatures outside the normal planting window."},
  n_canonical_events:          {name:"Seasons on record",              unit:"",       dp:0, mean:"Total cropping seasons seen since 2021."},
  observed_years:              {name:"Length of satellite record",     unit:"years",  dp:1, mean:"Identical for every field in this batch, so it cannot tell fields apart."},
  calendar_synchrony_days:     {name:"Days off the irrigation schedule", unit:"days", dp:1, mean:"How far planting strays from the regional schedule."},
  prior_missed:                {name:"Earlier seasons left unplanted",  unit:"",       dp:0, mean:"How many earlier seasons the field showed no planting, from its own record."},
};
const REASONS = {
  amplitude_shortfall: "crop grew far less than usual",
  missed_season: "season not planted",
  flood_damage: "flood during growth",
};
/* CNN explanations name radar-curve stretches radar_<first day>_<last day>. */
const MONTHS = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"];
const monthYear = d => `${MONTHS[+d.slice(5, 7) - 1]} ${d.slice(0, 4)}`;
const fname = f => f.startsWith("radar_")
  ? `Radar, ${monthYear(f.split("_")[1])} – ${monthYear(f.split("_")[2])}`
  : (FEATURES[f] || {name:f}).name;
const fmt = (v, dp) => v == null ? "–" : Number(v).toFixed(dp);
const pct = (p, dp=1) => (p * 100).toFixed(dp) + "%";
const sigmoid = x => 1 / (1 + Math.exp(-x));
const logit = p => Math.log(p / (1 - p));
const esc = s => String(s).replace(/[&<>"]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));

/* ---------- state ---------- */
const state = {portfolio:null, approval:null, filter:"all", sort:{key:"risk_rank", dir:1}};
function loadPref(){ try { const v = parseFloat(sessionStorage.getItem("canopy.approval")); if (v >= 0.5 && v <= 1) state.approval = v; } catch(e){} }
function savePref(){ try { sessionStorage.setItem("canopy.approval", String(state.approval)); } catch(e){} }

async function getJSON(url){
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
  const t = {approve:"Approve", decline:"Decline", review:"Held back for review"}[d];
  return `<span class="pill ${d}">${t}</span>`;
}

/* risk colour by rank quintile among scored fields (rank, not raw score) */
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
  document.querySelectorAll(".tabs a").forEach(a => a.removeAttribute("aria-current"));
  try {
    if (!state.portfolio){
      state.portfolio = await getJSON("/api/portfolio");
      if (state.approval == null) state.approval = state.portfolio.default_approval_rate ?? 0.97;
    }
    if (h === "#/plot"){
      document.querySelector('[data-view="plot"]').setAttribute("aria-current", "page");
      await renderCheckPlot();
    } else if (h === "#/season"){
      document.querySelector('[data-view="season"]').setAttribute("aria-current", "page");
      await renderSeason();
    } else if (hw){
      document.querySelector('[data-view="how"]').setAttribute("aria-current", "page");
      await renderHow(decodeURIComponent(hw[1]));
    } else if (m){
      const tab = document.getElementById("tab-field");
      tab.hidden = false; tab.href = h; tab.textContent = "Field " + decodeURIComponent(m[1]);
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

/* ---------- portfolio ---------- */
function renderPortfolio(){
  const P = state.portfolio;
  $app.innerHTML = `
    <div class="intro">
      <span class="kicker">Portfolio</span>
      <h1>${P.n_plots} rice fields in the MADA scheme, ranked by risk of a bad next season</h1>
      <p>Each dot is a field. The model ranks the fields it can see clearly enough; the rest are held back for a person to review. Set an approval policy on the right to see which fields it would decline. Click any field for its full case file.</p>
    </div>
    <div class="figures">
      <div class="fig"><span class="v">${P.n_plots}</span><span class="l">Fields assessed</span></div>
      <div class="fig"><span class="v">${P.n_scored}</span><span class="l">Scored automatically</span></div>
      <div class="fig"><span class="v">${P.n_review}</span><span class="l">Held back for a person</span></div>
      <div class="fig warn"><span class="v" id="fig-declined">–</span><span class="l">Declined under current policy</span></div>
    </div>
    <div class="split">
      <section class="card">
        <h2>Where the fields are</h2>
        <p class="sub">Colour shows each field's risk rank among the ${P.n_scored} scored fields. A dark outline means the current policy declines it.</p>
        <div class="map" id="pmap"></div>
        <div class="legend">
          <span><span class="ramp"><b style="background:var(--r1)"></b><b style="background:var(--r2)"></b><b style="background:var(--r3)"></b><b style="background:var(--r4)"></b><b style="background:var(--r5)"></b></span>lower → higher risk rank</span>
          <span><i class="ring"></i>held back for review</span>
        </div>
      </section>
      <section class="card policy">
        <div>
          <h2>Approval policy</h2>
          <p class="sub">A lender decides how much of the book to approve. The model decides the order.</p>
        </div>
        <div class="slider-row">
          <label for="approval">Approve the safest <span class="val" id="approval-val"></span> of scored fields</label>
          <input type="range" id="approval" min="50" max="100" step="1">
        </div>
        <div id="hist"></div>
        <div class="policy-out" id="policy-out"></div>
        <p class="note">${P.holdout_policy ? `Tested on past seasons (${P.holdout_policy.runs} runs each): declining the riskiest ${Math.round(P.holdout_policy.declined_share * 100)}% of scored fields within a season caught about ${Object.values(P.holdout_policy.caught).map(v => Math.round(v * 100) + "%").join(" and ")} of bad seasons (2024 and 2025), against ${Math.round(P.holdout_policy.declined_share * 100)}% by chance. Under the placeholder loan economics that was ${Object.values(P.holdout_policy.profit_lift).every(v => v > 0) ? "profitable" : "not reliably profitable"}. ` : ""}A risk band, not a precise ordering: individual ranks move between re-runs.</p>
      </section>
    </div>
    <section class="card">
      <h2>All fields</h2>
      <p class="sub">"Main reason" is the measurement that moved this field's score the most, and which way it pushed.</p>
      <div class="filters" role="group" aria-label="Filter fields">
        <button class="chip" data-f="all">All ${P.n_plots}</button>
        <button class="chip" data-f="decline">Declined</button>
        <button class="chip" data-f="approve">Approved</button>
        <button class="chip" data-f="review">Held back</button>
      </div>
      <div class="tbl-wrap"><table>
        <thead><tr>
          <th><button data-k="risk_rank">Risk rank</button></th>
          <th><button data-k="plot">Field</button></th>
          <th>Decision</th>
          <th>Main reason</th>
          <th><button data-k="p_distress">Model score</button></th>
        </tr></thead>
        <tbody id="rows"></tbody>
      </table></div>
    </section>`;

  const slider = document.getElementById("approval");
  slider.value = Math.round(state.approval * 100);  // slider steps are whole percents
  slider.addEventListener("input", () => { state.approval = slider.value / 100; savePref(); updatePolicy(); });
  document.querySelectorAll(".chip").forEach(b => b.addEventListener("click", () => { state.filter = b.dataset.f; renderRows(); }));
  document.querySelectorAll("th button").forEach(b => b.addEventListener("click", () => {
    const k = b.dataset.k;
    state.sort = {key:k, dir: state.sort.key === k ? -state.sort.dir : 1};
    renderRows();
  }));
  drawPortfolioMap();
  updatePolicy();
}

function updatePolicy(){
  const P = state.portfolio, nd = nDeclined();
  document.getElementById("approval-val").textContent = Math.round(state.approval * 100) + "%";
  document.getElementById("fig-declined").textContent = nd;
  const scored = P.plots.filter(p => p.route === "auto");
  const cut = nd > 0 ? Math.min(...scored.filter(p => p.risk_rank <= nd).map(p => p.p_distress)) : null;
  document.getElementById("policy-out").innerHTML = nd === 0
    ? `<span>Every scored field is approved. The model is not being used to screen.</span>`
    : `<span><strong>${nd} field${nd>1?"s":""} declined</strong>, ${scored.length - nd} approved, ${P.n_review} held back for a person.</span>
       <span class="sub">Declined fields all have a model score of ${pct(cut)} or more.</span>`;
  drawHistogram(scored, cut);
  renderRows();
  restyleMap();
}

function drawHistogram(scored, cut){
  const W = 520, H = 150, pad = {l:8, r:8, t:8, b:26}, bw = 0.05;
  const bins = Array.from({length: 16}, (_, i) => ({lo:i*bw, hi:(i+1)*bw, n:0, dec:0}));
  scored.forEach(p => { const b = bins[Math.min(15, Math.floor(p.p_distress / bw))]; b.n++; if (cut != null && p.p_distress >= cut) b.dec++; });
  const max = Math.max(...bins.map(b => b.n));
  const x = v => pad.l + v / 0.8 * (W - pad.l - pad.r), y = n => H - pad.b - n / max * (H - pad.t - pad.b);
  let s = `<svg class="chart" viewBox="0 0 ${W} ${H}" role="img" aria-label="Histogram of model scores for scored fields, with declined fields highlighted">`;
  bins.forEach(b => {
    const bx = x(b.lo) + 1, bwid = x(b.hi) - x(b.lo) - 2;
    if (b.n - b.dec > 0) s += `<rect x="${bx}" y="${y(b.n - b.dec)}" width="${bwid}" height="${H - pad.b - y(b.n - b.dec)}" fill="var(--muted)" rx="2"><title>${b.n - b.dec} approved fields scoring ${pct(b.lo,0)}–${pct(b.hi,0)}</title></rect>`;
    if (b.dec > 0) s += `<rect x="${bx}" y="${y(b.n)}" width="${bwid}" height="${y(b.n - b.dec) - y(b.n)}" fill="var(--bad)" rx="2"><title>${b.dec} declined fields scoring ${pct(b.lo,0)}–${pct(b.hi,0)}</title></rect>`;
  });
  s += `<line class="axis" x1="${pad.l}" x2="${W-pad.r}" y1="${H-pad.b}" y2="${H-pad.b}"/>`;
  [0, .2, .4, .6, .8].forEach(v => s += `<text x="${x(v)}" y="${H-8}" text-anchor="${v===0?"start":v===.8?"end":"middle"}">${pct(v,0)}</text>`);
  s += `</svg><p class="note">Model scores of the ${scored.length} scored fields. Red = declined under the current policy.</p>`;
  document.getElementById("hist").innerHTML = s;
}

function renderRows(){
  const P = state.portfolio;
  document.querySelectorAll(".chip").forEach(b => b.setAttribute("aria-pressed", String(b.dataset.f === state.filter)));
  let rows = P.plots.map(p => ({...p, decision: decisionFor(p)}));
  if (state.filter !== "all") rows = rows.filter(p => p.decision === state.filter);
  const {key, dir} = state.sort;
  rows.sort((a, b) => {
    const av = a[key], bv = b[key];
    if (av == null && bv == null) return a.plot.localeCompare(b.plot);
    if (av == null) return 1; if (bv == null) return -1;
    return (av > bv ? 1 : av < bv ? -1 : 0) * (key === "p_distress" ? -dir : dir);
  });
  document.getElementById("rows").innerHTML = rows.map(p => {
    const reason = p.route === "auto"
      ? `${esc(fname(p.top_driver))} <span class="${p.top_driver_shap > 0 ? "dir-up" : "dir-down"}">${p.top_driver_shap > 0 ? "↑ raises risk" : "↓ lowers risk"}</span>`
      : `<span class="sub">Held back for a person</span>`;
    const sw = p.route === "auto" ? `<span class="swatch" style="background:${rankColour(p.risk_rank, P.n_scored)}"></span> ` : "";
    return `<tr tabindex="0" data-plot="${p.plot}">
      <td class="num">${p.risk_rank != null ? sw + p.risk_rank + " <span class='sub'>of " + P.n_scored + "</span>" : "–"}</td>
      <td class="mono">${p.plot}${p.worked_example ? ' <span class="sub">· worked example</span>' : ""}</td>
      <td>${decisionPill(p.decision)}</td>
      <td>${reason}</td>
      <td class="num">${p.p_distress != null ? pct(p.p_distress) : "–"}</td></tr>`;
  }).join("") || `<tr><td colspan="5" class="sub">No fields match this filter.</td></tr>`;
  document.querySelectorAll("#rows tr[data-plot]").forEach(tr => {
    const go = () => location.hash = "#/field/" + tr.dataset.plot;
    tr.addEventListener("click", go);
    tr.addEventListener("keydown", e => { if (e.key === "Enter") go(); });
  });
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
        ? `<b>${p.plot}</b><br>Risk rank ${p.risk_rank} of ${P.n_scored}<br>${{approve:"Approve",decline:"Decline"}[d]}`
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
      <span class="sub">Share of the box that ESA WorldCover (2021) classes as cropland. Fields needed at least 95% to be sampled. This map says "cropland", not "rice", and can miss small roads or houses.</span></div></div>
    <div class="check"><span class="ck ${rice ? "ok" : "warn"}"></span><div>
      <b>Radar: ${seasons} rice season${seasons === 1 ? "" : "s"} detected since 2021</b>
      <span class="sub">${rice ? "The flood, grow, harvest pattern that only flooded paddy produces. Houses, roads and orchards never show it." : "Too few flood, grow, harvest cycles to be confident this box is active paddy. Fields like this are never scored."}</span></div></div>
    <div class="check"><span class="ck warn"></span><div>
      <b>Parcel boundary: not available</b>
      <span class="sub">The box is a 250 m square around a sampled point, not the farmer's actual field. It may take in part of a neighbour's field, a road or a house, and nothing links it to a specific farmer. Official parcel boundaries aren't available, so the project tests its own field outlines instead.</span></div></div>
  </div>`;
}

async function loadTimelapse(c){
  const el = document.getElementById("tl");
  el.innerHTML = `<p class="loading">Fetching monthly photos for ${esc(c.plot)} from Earth Engine… this can take a few minutes the first time.</p>`;
  let m;
  try { m = await getJSON(`/api/plots/${encodeURIComponent(c.plot)}/imagery`); }
  catch (e){ el.innerHTML = `<p class="error">Couldn't load the photos: ${esc(e.message)}</p><p class="note">This feature needs an internet connection and a working Earth Engine login (<code>earthengine authenticate</code>).</p>`; return; }
  const frames = m.frames.filter(f => f.url);
  const total = m.frames.length;
  if (!frames.length){ el.innerHTML = `<p class="sub">No month between 2021 and 2026 had a clear view of this field. That is the cloud problem the radar exists to solve.</p>`; return; }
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
          <span><i style="background:#9a9a9a"></i>Roofs, roads or trees inside the box: the box is not all rice</span>
        </div>
        <p class="note">The black line on the radar chart above marks the photo's date. Months with no clear view (under ${Math.round(m.clear_min*100)}% cloud-free over the box) are skipped.</p>
      </div>
    </div>
    <div class="tl-strip" id="tl-strip">${frames.map((f, i) => `<button type="button" data-i="${i}" aria-label="${f.date}"><img src="${f.url}" alt="" loading="lazy" width="56" height="56"><span>${f.month}</span></button>`).join("")}</div>`;
  let i = 0, timer = null;
  const range = document.getElementById("tl-range"), img = document.getElementById("tl-img");
  const show = k => {
    i = (k + frames.length) % frames.length; const f = frames[i];
    img.src = f.url; img.alt = `Sentinel-2 photo of field ${c.plot} on ${f.date}`;
    document.getElementById("tl-cap").innerHTML = `<b>${f.date}</b> · ${Math.round(f.clear * 100)}% cloud-free over the box${seasonNote(c, f.date)}`;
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
  $app.innerHTML = `<p class="loading">Loading field ${esc(name)}…</p>`;
  const c = await getJSON(`/api/plots/${encodeURIComponent(name)}/case`);
  const P = state.portfolio;
  const scored = c.route === "auto";
  const d = decisionFor(P.plots.find(p => p.plot === name));
  const lastObs = c.radar.length ? c.radar.map(r => r.date).sort().pop() : null;
  const topShap = scored ? [...c.contributions].filter(s => !isConstant(c, s.feature)).sort((a,b) => Math.abs(b.logodds) - Math.abs(a.logodds)).slice(0, 2) : [];

  const answers = scored ? `
    <div class="answers">
      <div class="answer"><span class="q">What is the score?</span>
        <span class="a">Risk rank ${c.risk_rank} of ${c.n_scored}</span>
        <span class="d">Riskier than ${Math.floor((c.n_scored - c.risk_rank) / c.n_scored * 100)}% of scored fields. Model score ${pct(c.p_distress)} (uncalibrated, see step 5).</span></div>
      <div class="answer"><span class="q">What drove it?</span>
        <span class="a">${topShap.map(s => esc(fname(s.feature))).join(", ")}</span>
        <span class="d">${topShap.map(s => `${esc(fname(s.feature))} ${s.logodds > 0 ? "raises" : "lowers"} risk`).join("; ")}.</span></div>
      <div class="answer"><span class="q">How confident?</span>
        <span class="a">Enough satellite history to score</span>
        <span class="d">${c.n_canonical_events} seasons on record; longest gap between readings ${c.longest_gap_days} days.</span></div>
    </div>` : `
    <div class="answers">
      <div class="answer"><span class="q">What is the score?</span><span class="a">No score</span>
        <span class="d">The system does not score fields with too little history, or fields showing no planting in their last two seasons.</span></div>
      <div class="answer"><span class="q">Why?</span><span class="a">Held back for a person</span>
        <span class="d">${esc(c.route_reasons)}.</span></div>
      <div class="answer"><span class="q">What happens next?</span><span class="a">A person reviews it</span>
        <span class="d">No risk figure is produced for this field anywhere, by design.</span></div>
    </div>`;

  $app.innerHTML = `
    <a class="back" href="#/">← Back to portfolio</a>
    <div class="case-head">
      <div class="intro">
        <span class="kicker">Case file${c.worked_example ? " · worked example" : ""}</span>
        <h1>Field <span class="mono">${esc(c.plot)}</span></h1>
        <p>How this field went from satellite readings to a lending decision, one step at a time. Readings run to ${lastObs || "–"}.</p>
      </div>
      ${decisionPill(d)}
    </div>
    ${answers}
    ${await seasonBanner(name)}
    <section class="card step"><span class="n">1</span><div class="body">
      <h2>Where the field is</h2>
      <p class="lede">The square marks the 250 m box the radar readings are averaged over.</p>
      <div class="minimap" id="cmap"></div>
      <p class="coords mono">${fmt(c.lat,5)}° N, ${fmt(c.lon,5)}° E</p>
      ${landCheck(c)}
    </div></section>
    <section class="card step"><span class="n">2</span><div class="body">
      <h2>What the satellite saw</h2>
      <p class="lede">Every dot is one Sentinel-1 radar reading. When the field is flooded for planting, the signal drops (water reflects radar away). As the rice grows, it climbs. Shaded spans are the seasons the system detected. The strip underneath shows how each regional season turned out for this field: these outcomes are what the model learned to predict.</p>
      <div class="chart-wrap" id="radar"></div>
    </div></section>
    <section class="card step"><span class="n">3</span><div class="body">
      <h2>Look at the field yourself</h2>
      <p class="lede">One satellite photo per month (Sentinel-2), so you can check the radar against what the field actually looked like. Use it to confirm the box is rice, and to see whether a "bad season" looks bad on the ground.</p>
      <div id="tl"><button class="btn" id="tl-load" type="button">Load monthly photos</button>
        <p class="note">Fetched from Google Earth Engine the first time (can take a few minutes), then saved on this computer.</p></div>
    </div></section>
    <section class="card step"><span class="n">4</span><div class="body">
      <h2>What was measured</h2>
      <p class="lede">The seasons above are turned into ${c.measurements.length} measurements. The bar shows the range across all ${c.n_scored} scored fields; the tick is the middle field; the dot is this one.</p>
      <div class="meas" id="meas"></div>
    </div></section>
    <section class="card step"><span class="n">5</span><div class="body">
      ${scored ? `<h2>How the model weighed it</h2>
      <p class="lede">The model is a neural network that reads this field's last two years of radar (step 2) directly, together with the measurements (step 4) and the number of earlier seasons left unplanted. To see what drove the score, each part is swapped in turn for a typical field's and the score worked out again. Each bar is how far the score would move if only that part were typical: orange parts raise this field's risk, teal parts lower it. Radar stretches are about three months each.</p>
      <div class="chart-wrap" id="wf"></div>
      <p class="note">Unlike points on a scorecard, these bars do not add up to the score: each one answers "what if only this part were typical?". The ten largest are shown. Raw scores run high because bad seasons were weighted up in training, which is why fields are compared by rank, not by the raw percentage.</p>`
      : `<h2>Why the model did not score it</h2>
      <div class="held"><p>${esc(c.route_reasons)}.</p>
      <p class="sub">Scoring would mean judging this farmer on thin evidence. A farmer should not get a worse score just because the satellite saw their field less often, so the case goes to a person instead.</p></div>`}
    </div></section>
    <section class="card step"><span class="n">6</span><div class="body">
      <h2>The written report</h2>
      <p class="lede">Generated from fixed templates, not a language model. Every number and direction in it is checked against the model output by automated tests.</p>
      <div class="report">${esc(c.narrative_text)}</div>
    </div></section>
    <section class="card step"><span class="n">7</span><div class="body" id="plots">
      <h2>The plots inside this box</h2>
      <p class="loading">Loading plots…</p>
    </div></section>`;

  drawCaseMap(c);
  drawRadar(c);
  document.getElementById("tl-load").addEventListener("click", () => loadTimelapse(c));
  drawMeasurements(c);
  if (scored) drawContributions(c);
  renderPlots(c);
}

/* ---------- step 7: plots inside the box (field layer, 2026-10-16) ---------- */
const plotNo = f => f.split("__")[1].slice(1);
async function renderPlots(c){
  const el = document.getElementById("plots");
  let r;
  try { r = await getJSON(`/api/plots/${encodeURIComponent(c.plot)}/fields`); }
  catch (e){ el.querySelector(".loading").outerHTML = `<p class="note">Plot scores are not available: ${esc(e.message)}</p>`; return; }
  const ev = r.evidence || {};
  const evText = ev["2024"] && ev["2025"]
    ? `Tested on the 2024 and 2025 seasons: given a bad and a good plot in the same box and season, the plot score put the bad one first ${pct(ev["2024"].within_box_field, 0)} / ${pct(ev["2025"].within_box_field, 0)} of the time (50% is a coin toss, and the box score cannot tell them apart). Over all plots it also beat the box score in both years, ${ev["2024"].diff_lo > 0 && ev["2025"].diff_lo > 0 ? "by enough to rule out chance in both" : ev["2024"].diff_lo > 0 ? "by enough to rule out chance in 2024 but not in 2025" : "though not by enough to rule out chance"}.`
    : "";
  const lede = `<p class="lede">Each outline is a patch of paddy that was planted and harvested as one unit, traced automatically from two and a half years of Sentinel-2 satellite images; it is not a land survey, and neighbouring lots farmed on the same days can show as one (outlines of at least 0.2 ha). A second network scores each plot from its own radar, the same way the box is scored. <b>The decision above stays the box's</b>; this shows which plots inside the box look riskier.</p>`;
  if (!r.fields.length){
    el.innerHTML = `<h2>The plots inside this box</h2>${lede}<p class="note">No plot outlines of at least 0.2 ha fall inside this box.</p>`;
    return;
  }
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
  el.innerHTML = `<h2>The plots inside this box</h2>${lede}
    ${held ? `<div class="held"><p>This box is held back for a person, so its plots get no score either.</p></div>` : ""}
    <div class="minimap" id="pmap2"></div>
    <div class="legend"><span><span class="ramp"><b style="background:var(--r1)"></b><b style="background:var(--r2)"></b><b style="background:var(--r3)"></b><b style="background:var(--r4)"></b><b style="background:var(--r5)"></b></span>plot risk rank among all ${r.n_scored_total} scored plots, lower to higher</span><span><i class="ring"></i>no score</span><span>Numbers: order within this box, 1 = riskiest</span></div>
    <div class="tbl-wrap"><table>
      <thead><tr><th>Order in box</th><th>Plot</th><th>Size</th><th>Rank among all plots</th><th>What drove it</th></tr></thead>
      <tbody>${rows}</tbody></table></div>
    <p class="note">${evText} Plot scores, like box scores, are compared by rank; scores are from radar to ${esc(r.cutoff)}.</p>`;
  drawPlotsMap(c, r);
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
      ? `<b>Plot ${esc(plotNo(f.field))}</b><br>${fmt(f.area_ha, 2)} ha<br>Order in box ${f.rank_in_square} of ${r.n_scored_in_square}<br>Rank ${f.field_rank} of ${r.n_scored_total} plots`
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
  L.rectangle(box, {color:"#ffffff", weight:2, fill:false}).addTo(m);
  m.fitBounds(box, {padding:[90, 90], maxZoom:16});
}

function drawRadar(c){
  const W = 1000, H = 330, pad = {l:76, r:16, t:14, b:96};
  const t0 = new Date("2021-01-01").getTime(), t1 = new Date("2026-07-01").getTime();
  const x = d => pad.l + (new Date(d).getTime() - t0) / (t1 - t0) * (W - pad.l - pad.r);
  const vals = c.radar.map(r => r.vh);
  const lo = Math.floor(Math.min(...vals)) - 1, hi = Math.ceil(Math.max(...vals)) + 1;
  const plotB = H - pad.b;
  const y = v => pad.t + (hi - v) / (hi - lo) * (plotB - pad.t);
  let s = `<svg class="chart" viewBox="0 0 ${W} ${H}" role="img" aria-label="Radar signal over time for field ${c.plot}, with detected seasons and season outcomes">`;
  for (let v = Math.ceil(lo); v <= hi; v += 2){
    s += `<line class="grid" x1="${pad.l}" x2="${W-pad.r}" y1="${y(v)}" y2="${y(v)}"/><text x="${pad.l-8}" y="${y(v)+4}" text-anchor="end">${v}</text>`;
  }
  s += `<text x="14" y="${(pad.t+plotB)/2}" transform="rotate(-90 14 ${(pad.t+plotB)/2})" text-anchor="middle">radar signal (dB)</text>`;
  for (let yr = 2021; yr <= 2026; yr++){
    const xx = x(`${yr}-01-01`);
    s += `<line class="axis" x1="${xx}" x2="${xx}" y1="${pad.t}" y2="${plotB}" stroke-dasharray="2 4"/><text x="${xx+4}" y="${plotB+16}">${yr}</text>`;
  }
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
  s += `</svg><p class="note">The two passes view the field from different angles, so they are kept as separate lines and never averaged. Hover over any dot, span or outcome for details.</p>`;
  document.getElementById("radar").innerHTML = s;
}

function drawMeasurements(c){
  const W = 200, H = 22;
  let s = `<span class="hd">Measurement</span><span class="hd">This field</span><span class="hd">Compared with all fields</span><span class="hd">What it means</span>`;
  c.measurements.forEach((m, i) => {
    const f = FEATURES[m.feature] || {name:m.feature, unit:"", dp:2, mean:""};
    let strip;
    if (m.constant_in_batch || m.pool_max === m.pool_min){
      strip = `<span class="flag">Same for every field</span>`;
    } else {
      const sx = v => 8 + (v - m.pool_min) / (m.pool_max - m.pool_min) * (W - 16);
      const vx = Math.max(8, Math.min(W - 8, sx(m.value)));
      strip = `<svg width="${W}" height="${H}" viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(f.name)}: this field ${fmt(m.value,f.dp)}, range ${fmt(m.pool_min,f.dp)} to ${fmt(m.pool_max,f.dp)}">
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
  let s = `<svg class="chart" viewBox="0 0 ${W} ${H}" role="img" aria-label="How far this field's score of ${pct(c.p_distress)} would move if each part were typical">`;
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
  if (rows.some(r => isConstant(c, r.feature))) s += `<p class="note">* Same value for every field today, so it cannot explain why one field differs from another.</p>`;
  document.getElementById("wf").innerHTML = s;
}

/* ---------- boot ---------- */
loadPref();
route();
