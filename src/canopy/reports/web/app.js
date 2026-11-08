/* Project Canopy — lender view (dashboard v2).
 * Read-only. Two pages: the Portfolio, one page with the map, the queue and each block's case file
 * (workbench.js), and How it's built, the experimental page. Plain JS + inline SVG; Leaflet and MapLibre for maps. */

const $root = document.getElementById("app");
/* Where a view draws: the Portfolio's right-hand column while it is open, otherwise the whole page. */
let $app = $root;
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
const TODO_GROUPS = [["held", "Held back", "Inspect. No decision yet."], ["record", "Declined, record incomplete", "Check before acting."], ["declined", "Declined", "An officer confirms before the farmer is told."]];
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
const state = {portfolio:null, approval:null, withPhone:true, filter:"all", sort:{key:"risk_rank", dir:1}, q:"", page:0};
const PAGE = 25;
function loadPref(){ try {
  const v = parseFloat(sessionStorage.getItem("canopy.approval")); if (v >= 0.5 && v <= 1) state.approval = v;
  if (sessionStorage.getItem("canopy.phone") === "0") state.withPhone = false;
} catch(e){} }
function savePref(){ try { sessionStorage.setItem("canopy.approval", String(state.approval)); sessionStorage.setItem("canopy.phone", state.withPhone ? "1" : "0"); } catch(e){} }

/* ---------- one decision from both parts (2026-11-05) ----------
 * Part 1, satellite: the served model's score (sat_rank). Part 2, phone: each block's simulated applicant's
 * answers push that score up or down (phone.js). risk_rank is the combined rank when phone data is on, and
 * every view that ranks, colours or decides reads risk_rank. Held-back blocks get no score from either part. */
const phoneOn = () => !!(state.withPhone && phone.data && phone.data.applicants);
function applyPhone(){
  const scored = state.portfolio.plots.filter(p => p.route === "auto");
  scored.forEach(p => {
    if (p.sat_rank == null) p.sat_rank = p.risk_rank;
    const a = applicant(p.plot);
    p.phone_shift = a && phone.data ? phoneShiftFor(a, PHONE_DECISION_LEVEL) : null;
    p.L = logit(p.p_distress) + (phoneOn() && p.phone_shift != null ? p.phone_shift : 0);
  });
  [...scored].sort((a, b) => (b.L - a.L) || (a.sat_rank - b.sat_rank)).forEach((p, i) => p.risk_rank = i + 1);
}
const phoneTag = v => v == null ? "–" : phoneTypical(v) ? `<span class="sub">About typical</span>`
  : `<span class="tag ${v > 0 ? "up" : "down"}">${v > 0 ? "Raises risk" : "Lowers risk"}</span>`;
const movedText = m => m === 0 ? "Same rank" : `${Math.abs(m)} place${Math.abs(m) === 1 ? "" : "s"} ${m > 0 ? "riskier" : "safer"}`;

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
let maps = [];   /* maps inside a case or page; the Portfolio's big map is kept separately (wb.hero) */
let routeTok = 0;
function clearMaps(){ maps.forEach(m => m.remove()); maps = []; if (typeof draw !== "undefined") draw = null; }
function setNav(view){
  document.querySelectorAll(".tabs a").forEach(a => a.dataset.view === view ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current"));
}
async function route(){
  routeTok++;
  clearMaps();
  const h = location.hash || "#/";
  const m = h.match(/^#\/field\/(.+)$/);
  const hw = h.match(/^#\/how\/([^/]+)(\/whatif)?$/);
  const hp = h.match(/^#\/phone(?:\/(.+))?$/);
  try {
    if (!state.portfolio){
      state.portfolio = await getJSON("/api/portfolio");
      if (state.approval == null) state.approval = state.portfolio.default_approval_rate ?? 0.97;
      try { phone.data = await getJSON("/api/mobile"); } catch(e){ phone.data = null; }
      try { state.refresh = await getJSON("/api/refresh"); } catch(e){ state.refresh = null; }
      try { state.stability = await getJSON("/api/stability"); } catch(e){ state.stability = null; }
      applyPhone();
    }
    /* Older addresses: the Map, Mid-season and Phone data tabs are now part of the two pages. */
    if (h === "#/map" || h === "#/map3d" || h === "#/season"){
      if (h === "#/season") wb.phase = "monitor"; else wb.view = h === "#/map" ? "2d" : "3d";
      wbSavePref(); wbTeardown(); location.replace("#/"); return;
    }
    if (hp){ location.replace(`#/how/${encodeURIComponent(hp[1] || defaultWhatIf())}/whatif`); return; }
    if (hw){
      wbTeardown(); setNav("how");
      const name = decodeURIComponent(hw[1]);
      await (hw[2] ? renderWhatIf(name) : renderHow(name));
    } else {
      setNav("portfolio");
      if (m) await workbench("case", decodeURIComponent(m[1]));
      else if (h === "#/plot") await workbench("plot");
      else await workbench("overview");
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

/* ---------- decline rule ---------- */
function updatePolicyButtons(){
  document.querySelectorAll("[data-ap]").forEach(b => b.setAttribute("aria-pressed", String(Math.abs(+b.dataset.ap - state.approval) < 1e-9)));
  document.querySelectorAll("[data-ph]").forEach(b => b.setAttribute("aria-pressed", String((b.dataset.ph === "1") === phoneOn())));
}
function updatePolicy(){
  const P = state.portfolio, nd = nDeclined();
  updatePolicyButtons();
  const val = document.getElementById("approval-val"), slider = document.getElementById("approval");
  if (val) val.textContent = Math.round(state.approval * 100) + "%";
  if (slider) slider.value = Math.round(state.approval * 100);
  if (document.getElementById("hist")) drawPolicyBar(P.plots.filter(p => p.route === "auto").length, nd);
  wbFigs();
  wbQueue();
  if (wb.hero) wb.hero.restyle();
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
  s += `<p class="note">Blocks in risk order; red is declined.${rates.length ? ` Bad-season rate in testing${phoneOn() ? " (satellite alone)" : ""}: ${rates.map(([t, k]) => `${t} ~${k}%`).join(", ")}.` : ""}</p>`;
  document.getElementById("hist").innerHTML = s;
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
/* The decision as a chain: satellite rank, the phone answers' push, the combined rank, the rule. */
function decisionChain(p, d){
  const n = state.portfolio.n_scored, nd = nDeclined(), on = phoneOn();
  const jump = (id, t) => `<button type="button" class="linkish jump" data-jump="${id}">${t} ↓</button>`;
  const step = (q, a, dd) => `<li><span class="q">${q}</span><span class="a">${a}</span><span class="d">${dd}</span></li>`;
  if (p.route !== "auto") return `<section class="card chain"><h2>How the decision was made</h2><ol class="chain-steps">
    ${step("Satellite", "No score", `${esc(heldShort(p.route_reasons))}. ${jump("part1", "Part 1")}`)}
    ${step("Phone <i>(simulated)</i>", "Not scored", `Answers shown for the reviewer. ${jump("part2", "Part 2")}`)}
    ${step("Rule", decisionPill(d), "Held-back blocks go to a person. No risk figure is produced.")}
  </ol></section>`;
  return `<section class="card chain"><h2>How the decision was made</h2><ol class="chain-steps">
    ${step("Satellite", `Rank ${p.sat_rank} <span class="sub">of ${n}</span>`, `${band(p.sat_rank, n).t}. ${jump("part1", "Part 1")}`)}
    ${step("Phone <i>(simulated)</i>", on ? phoneTag(p.phone_shift) : `<span class="sub">Not used</span>`, `${on ? movedText(p.sat_rank - p.risk_rank) : "Switched off above"}. ${jump("part2", "Part 2")}`)}
    ${on ? step("Combined", `Rank ${p.risk_rank} <span class="sub">of ${n}</span>`, band(p.risk_rank, n).t) : ""}
    ${step("Rule", decisionPill(d), `Decline the riskiest ${Math.round((1 - state.approval) * 100)}% (${nd} blocks).`)}
    ${d === "decline" ? step("Review", `<span class="sub">Officer</span>`, "Confirmed by an officer before the farmer is told. The farmer can ask for a review within 14 days.") : ""}
  </ol></section>`;
}
const phoneEffectLine = p => phoneTypical(p.phone_shift) ? `About typical answers: ${movedText(p.sat_rank - p.risk_rank).toLowerCase()}`
  : `Together the answers ${p.phone_shift > 0 ? "raise" : "lower"} risk: ${movedText(p.sat_rank - p.risk_rank).toLowerCase()}`;

/* Part 2: this applicant's six answers and prepaid history, what each did, and why they came out this way. */
function phonePart(c, app, parts, scored){
  if (!app) return `<section class="card"><p class="note">No simulated answers for this block. Run <code>notebooks/mobile_farmers.py</code>.</p></section>`;
  const S = phone.data.shares, A = phone.data.applicant_draw || {}, used = phoneOn() && scored;
  const maxV = Math.max(...parts.map(x => Math.abs(x.v)), 1e-9);
  /* A farmer who took the block over is linked only to the seasons they farmed (held_since). */
  const seasons = c.history.filter(h => !h.excluded_from_training && (!app.held_since || h.window_start >= app.held_since)),
        bad = seasons.filter(h => h.distress).length;
  const rows = parts.map(({q, v}, i) => `${q.fmt && !(parts[i - 1] || {}).q?.fmt ? `<span class="ph-sep">Prepaid history, last 12 months <span class="sub">simulated</span></span>` : ""}
    <span class="ph-pn">${esc(q.q)}: <b>${esc(answerText(q, app))}</b></span>
    <span class="sub">${q.fmt ? "" : `${Math.round((S[q.f][app[q.f]] || 0) * 100)}% give this`}</span>
    ${!used ? "<span></span><span></span>" : phoneTypical(v) ? `<span class="sub">About typical</span><span class="ph-bar ph-none"></span>`
      : `<span>${phoneTag(v)}</span><span class="ph-bar"><i style="width:${Math.abs(v) / maxV * 100}%;background:var(${v > 0 ? "--up" : "--down"})"></i></span>`}`).join("");
  return `<section class="card phone-part">
    <div class="ph-case${used ? "" : " no-effect"}">${rows}</div>
    <div class="check"><span class="ck ${app.sim_other ? "warn" : "ok"}"></span><div>
      <b>SIM ${app.sim_other ? "registered to someone else" : app.phone_use_frequency === 0 ? "none: no phone" : "in the applicant's own name"}</b>
      ${app.sim_other ? `<span class="sub">The answers may describe another person. 17% of rural, low-income phone owners in Malaysia are in this position (Findex 2024). Worth asking about in a review; it does not change the decision.</span>` : ""}</div></div>
    ${noPhoneData(app) ? `<div class="check"><span class="ck ok"></span><div><b>No smartphone: no phone data used</b>
      <span class="sub">Treated like a thin credit file. The decision rests on the satellite score alone; not owning a smartphone does not count against the farmer.</span></div></div>` : ""}
    ${scored && app.declined_share_draws != null && phoneOn() ? `<div class="check"><span class="ck ${app.declined_share_draws >= 0.9 || app.declined_share_draws <= 0.1 ? "ok" : "warn"}"></span><div>
      <b>Declined in ${Math.round(app.declined_share_draws * 100)}% of ${(A.draw_stability || {}).draws || 100} simulated phone histories</b>
      <span class="sub">The same block with other made-up phone data for its farmer. ${app.declined_share_draws >= 0.9 ? "The decision holds whatever the phone data says." : app.declined_share_draws <= 0.1 ? "Rarely declined: the satellite score keeps it clear of the cut." : "Close to the cut: the phone data tips it. Worth an officer's look."}</span></div></div>` : ""}
    <p class="note">% = share of rural, low-income Malaysian adults giving that answer (Global Findex 2024).${scored ? ` <a href="#/how/${encodeURIComponent(c.plot)}/whatif">Try other answers</a>` : ""}</p>
    <details class="more"><summary>Why these answers</summary><ol class="steps-mini">
      <li><b>How common each answer is.</b> Answers are drawn in the shares that rural, low-income Malaysian adults gave in Global Findex 2024 (the % above). Across all ${Object.keys(phone.data.applicants).length} applicants the shares match Findex to within a percentage point.</li>
      <li><b>Which answers go together.</b> One connectedness score drives all six answers, fitted so they go together as they do among Findex respondents. As in Findex, no smartphone means no phone activities, no data purchases and no mobile money.</li>
      <li><b>The link to this block's record.</b> ${app.held_since ? `${esc(app.farmer_id)} took this block over on ${app.held_since}, so only the seasons since then count: ${bad} bad out of ${seasons.length}. The earlier seasons belong to the previous holder.` : seasons.length ? `This block had ${bad} bad season${bad === 1 ? "" : "s"} out of ${seasons.length} on record (Part 1, step 2).` : ""} Each simulated farmer has a hidden reliability that shapes both their seasons and their phone use; the connectedness score is its best guess from the seasons known by ${A.as_of || "the decision date"}. The link is set so that phone data alone sorts known bad seasons about as well as phone data predicted loan default in other countries' studies (AUC ${A.phone_only_auc_target ?? "0.68"}). A worse record makes less connected answers more likely, not certain.</li>
      ${telcoOn() ? `<li><b>The prepaid history.</b> Twelve months of reloads, simulated for the same person: how spread out they are and how they go together follow a real telco's records (a Kaggle dataset of 209,593 Indonesian airtime loans, 2016), scaled to Malaysian prepaid spending of about RM28 a month (CelcomDigi, 2024). Reloads rise in the two harvest months, less after a bad season. The same connectedness score moves them a little.</li>` : ""}
      <li><b>SIMs in someone else's name.</b> About 17% of rural, low-income phone owners (Findex 2024). Their answers are drawn with no link to the record.</li>
      <li><b>Assumed:</b> that less connected answers go with more bad seasons. No Malaysian farmer data confirms it.</li>
    </ol></details>
    <details class="more"><summary>What this does not show</summary><ul class="steps-mini">
      <li>No farmer's phone data has been scored. These answers are made up, in realistic proportions, to show how the system would decide.</li>
      <li>Other countries' studies predicted loan default, not missed seasons, and none were of farmers.</li>
      <li>Because the answers lean on the block's own record, they partly repeat what the satellite already saw.</li>
      <li>Less connected answers raise risk. In Findex those come more often from older and less-schooled adults, so this would weigh more heavily on them.</li>
    </ul></details>
  </section>`;
}

/* Case files are read-only for a run, so each is fetched once. */
const caseCache = {};
async function getCase(name){
  return caseCache[name] || (caseCache[name] = await getJSON(`/api/plots/${encodeURIComponent(name)}/case`));
}
async function renderCase(name){
  const tok = routeTok;
  if (!caseCache[name]) $app.innerHTML = `<p class="loading">Loading block ${esc(name)}…</p>`;
  const c = await getCase(name);
  if (tok !== routeTok) return;   /* the lender has already moved on */
  const P = state.portfolio;
  const scored = c.route === "auto";
  const pp = P.plots.find(p => p.plot === name);
  const d = decisionFor(pp);
  const app = applicant(name), parts = app ? phonePartsFor(app) : [];
  const topPhone = phoneOn() && scored ? [...parts].filter(x => !phoneTypical(x.v)).sort((a, b) => Math.abs(b.v) - Math.abs(a.v))[0] : null;
  const lastObs = c.radar.length ? c.radar.map(r => r.date).sort().pop() : null;
  const topShap = scored ? [...c.contributions].filter(s => !isConstant(c, s.feature)).sort((a,b) => Math.abs(b.logodds) - Math.abs(a.logodds)).slice(0, 2) : [];

  const answers = scored ? `
    ${decisionChain(pp, d)}
    <div class="answers two">
      <div class="answer"><span class="q">Why</span>
        <span class="reasons">${topShap.map(s => `<span>${reasonHTML(s.feature, s.logodds)}</span>`).join("")}${dipServed() ? "" : `<span><span class="tag">Measured</span> ${factHTML(dipFact(c.dip_pct))}</span>`}${topPhone ? `<span>${phoneTag(topPhone.v)} ${esc(topPhone.q.q)}: ${esc(answerText(topPhone.q, app))} <span class="sub">phone, simulated</span></span>` : ""}</span></div>
      <div class="answer"><span class="q">How far to trust it</span>
        <span class="a">Best at unplanted seasons</span>
        <span class="d">Weak on poor harvests. Not checked against repayment. ${c.n_canonical_events} seasons on record.${phoneOn() ? " Phone answers are simulated." : ""}</span></div>
    </div>` : `
    ${decisionChain(pp, d)}`;

  const record = scored && c.record ? `
    <div class="alert"><b>Season record incomplete.</b> No seasons found ${gapSpan(c.record)}. ${c.record.dips
      ? "The radar still dips in that stretch, so seasons may have been missed."
      : "The radar shows no dips there either, so it may not have been planted."}${d === "decline" ? " Check step 2 before acting on this decline." : ""}</div>` : "";

  if (!season.data){ try { await loadSeason(); } catch(e){} }
  if (tok !== routeTok) return;
  const mon = monitoring();
  $app.innerHTML = `
    <div class="case-head">
      <div class="intro">
        <h1>Block <span class="mono">${esc(c.plot)}</span> ${mon ? actionPill(actionFor(pp)) : decisionPill(d)}</h1>
      </div>
      <div class="case-act"><a class="btn" href="#/" title="Close (Esc)">✕ Close</a></div>
    </div>
    ${mon ? monQueueBar(name) + monitorChain(pp) + part3(pp) + `<div class="part-h at-approval"><h2>At approval</h2><span class="sub">How the loan was decided before planting. Unchanged by this season.</span></div>` : queueBar(name)}
    ${record}
    ${answers}
    <div class="part-h" id="part1"><h2><span class="part-n">Part 1</span> Satellite</h2>
      <span class="sub">${scored ? `Rank ${c.risk_rank} of ${c.n_scored} on satellite alone · ${band(c.risk_rank, c.n_scored).t}.${bandRateText(band(c.risk_rank, c.n_scored).t)}` : "No satellite score: held back."}</span></div>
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
    </div></details>
    <div class="part-h" id="part2"><h2><span class="part-n">Part 2</span> Phone <span class="tag sim">Simulated</span></h2>
      <span class="sub">${!app ? "No answers." : !scored ? "Shown for the reviewer. Not scored, because the block is held back." : phoneOn() ? `${phoneEffectLine(pp)}.` : "Not used: switched off above (Score with)."}</span></div>
    ${phonePart(c, app, parts, scored)}
    ${mon ? "" : part3(pp)}`;

  mon ? wireMonQueueBar(name) : wireQueueBar(name);
  document.querySelectorAll("[data-jump]").forEach(b => b.addEventListener("click", () => document.getElementById(b.dataset.jump).scrollIntoView({behavior:"smooth"})));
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
wbLoadPref();
route();
