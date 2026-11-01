/* "Check a plot" view (boundary pathway D, 2026-10-11).
 * The officer draws the farmer's plot, or picks a Fields of The World outline.
 * Shown: the plot's own planting history (its own radar, plots >= 0.2 ha) and,
 * separately, the score of the scored 250 m block it sits in. The block score
 * is never presented as the plot's score. Uses helpers from app.js. */

const EXAMPLE = {lat: 5.949385, lon: 100.367943, ftw_id: "3101915", label: "a field outline in block mada_0002"};
const STATUS = {
  planted:     {t: "Planted",          c: "var(--good)"},
  not_planted: {t: "Not planted",      c: "var(--bad)"},
  pending:     {t: "Too early to say", c: "var(--muted)"},
  no_data:     {t: "Too few readings", c: "var(--muted)"},
};

let draw = null;   // {map, mode, pts, line, poly, ftwLayer, boxLayer, picked}

async function postJSON(url, body){
  const r = await fetch(url, {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)});
  if (!r.ok){
    let msg = r.statusText;
    try { msg = (await r.json()).detail || msg; } catch(e){}
    throw new Error(msg);
  }
  return r.json();
}

async function renderCheckPlot(){
  $app.innerHTML = `
  <section class="intro">
    <span class="kicker">Check a plot</span>
    <h1>One farmer's plot, read from its own radar</h1>
    <p>Outline the farmer's plot on the map, or zoom in and click a field outline. You get two separate answers: whether <b>this plot</b> was planted each season, from its own radar, and the risk score of the <b>250 m block</b> it sits in.</p>
  </section>
  <section class="split draw-split">
    <div class="card">
      <h2>Outline the plot</h2>
      <p class="sub">Coloured squares are the scored blocks. Field outlines (Fields of The World) appear once you zoom in close.</p>
      <div class="draw-tools" role="toolbar" aria-label="Drawing tools">
        <button class="btn" id="d-draw">Draw outline</button>
        <button class="btn" id="d-finish" disabled>Finish</button>
        <button class="btn ghost" id="d-clear" disabled>Clear</button>
        <button class="btn ghost" id="d-example">Try an example</button>
      </div>
      <p class="note" id="d-hint">Click "Draw outline", then click each corner of the plot. Click the first corner again, or "Finish", to close it.</p>
      <div id="dmap" class="map draw-map"></div>
    </div>
    <div class="card" id="d-result" aria-live="polite">${emptyResult()}</div>
  </section>`;
  setupDrawMap();
  document.getElementById("d-draw").addEventListener("click", startDrawing);
  document.getElementById("d-finish").addEventListener("click", finishDrawing);
  document.getElementById("d-clear").addEventListener("click", clearDrawing);
  document.getElementById("d-example").addEventListener("click", loadExample);
}

function emptyResult(){
  return `<h2>What you'll see</h2>
    <ol class="steps-mini">
      <li><b>Planting history:</b> for each season since 2021, did this plot flood for planting and then grow back? Read from the plot's own radar.</li>
      <li><b>Block score:</b> the model's risk score for the 250 m block the plot sits in. It describes the neighbourhood (several farms), not this farmer.</li>
      <li><b>Plots under 0.2 ha</b> are too small to read on their own, so they only get the block score.</li>
    </ol>
    <p class="note">Nothing is drawn yet. Try the example to see a finished check.</p>`;
}

/* ---------- map ---------- */
function setupDrawMap(){
  const m = newMap("dmap", {scrollWheelZoom: true, doubleClickZoom: false});
  if (!m) return;
  draw = {map: m, mode: "idle", pts: [], line: null, poly: null, ftwLayer: L.layerGroup().addTo(m),
          boxLayer: L.layerGroup().addTo(m), picked: null};
  const P = state.portfolio;
  const pts = P.plots.filter(p => p.lat != null);
  pts.forEach(p => {
    const dLat = 125 / 111320, dLon = 125 / (111320 * Math.cos(p.lat * Math.PI / 180));
    const scored = p.route === "auto";
    L.rectangle([[p.lat - dLat, p.lon - dLon], [p.lat + dLat, p.lon + dLon]], {
      color: scored ? rankColour(p.risk_rank, P.n_scored) : "#ffffff", weight: 2, fillOpacity: scored ? .18 : 0,
      interactive: false}).addTo(draw.boxLayer);
  });
  m.fitBounds(L.latLngBounds(pts.map(p => [p.lat, p.lon])), {padding: [16, 16]});
  m.on("moveend", loadFtw);
  m.on("click", e => { if (draw.mode === "drawing") addVertex(e.latlng); });
}

let ftwSeq = 0;
async function loadFtw(){
  if (!draw) return;
  const b = draw.map.getBounds();
  const seq = ++ftwSeq;
  draw.ftwLayer.clearLayers();
  if (draw.map.getZoom() < 15) return;
  let res;
  try { res = await getJSON(`/api/ftw?w=${b.getWest()}&s=${b.getSouth()}&e=${b.getEast()}&n=${b.getNorth()}`); }
  catch(e){ return; }
  if (seq !== ftwSeq || res.too_wide) return;
  res.features.forEach(f => {
    const lyr = L.geoJSON(f, {style: {color: "#f6d28b", weight: 1, fillOpacity: .06}});
    lyr.bindTooltip(`Field outline · ${f.properties.area_ha.toFixed(2)} ha<br>Click to check this plot`, {sticky: true});
    lyr.on("click", ev => {
      if (draw.mode === "drawing") return;
      L.DomEvent.stopPropagation(ev);
      useOutline(f.geometry, "Fields of The World outline");
    });
    lyr.addTo(draw.ftwLayer);
  });
}

/* ---------- drawing ---------- */
function setTools(){
  const n = draw ? draw.pts.length : 0;
  document.getElementById("d-finish").disabled = !(draw && draw.mode === "drawing" && n >= 3);
  document.getElementById("d-clear").disabled = !(draw && (n || draw.poly));
  document.getElementById("d-draw").setAttribute("aria-pressed", draw && draw.mode === "drawing" ? "true" : "false");
}
function startDrawing(){
  if (!draw) return;
  clearDrawing();
  draw.mode = "drawing";
  draw.map.getContainer().classList.add("drawing");
  document.getElementById("d-hint").textContent = "Click each corner of the plot. Click the first corner again, or Finish, to close it. Esc cancels.";
  setTools();
}
function addVertex(ll){
  const first = draw.pts[0];
  if (first && draw.pts.length >= 3 && draw.map.latLngToContainerPoint(first).distanceTo(draw.map.latLngToContainerPoint(ll)) < 12){
    finishDrawing(); return;
  }
  draw.pts.push(ll);
  if (draw.line) draw.line.remove();
  draw.line = L.polyline(draw.pts, {color: "#3DB3A1", weight: 2, dashArray: "4 4"}).addTo(draw.map);
  setTools();
}
function finishDrawing(){
  if (!draw || draw.pts.length < 3) return;
  const ring = draw.pts.map(p => [p.lng, p.lat]);
  ring.push(ring[0]);
  draw.pts = [];
  useOutline({type: "Polygon", coordinates: [ring]}, "Drawn outline");
}
function clearDrawing(){
  if (!draw) return;
  draw.mode = "idle";
  draw.pts = [];
  draw.map.getContainer().classList.remove("drawing");
  if (draw.line){ draw.line.remove(); draw.line = null; }
  if (draw.poly){ draw.poly.remove(); draw.poly = null; }
  draw.picked = null;
  document.getElementById("d-hint").textContent = 'Click "Draw outline", then click each corner of the plot. Click the first corner again, or "Finish", to close it.';
  document.getElementById("d-result").innerHTML = emptyResult();
  setTools();
}
document.addEventListener("keydown", e => { if (e.key === "Escape" && draw && draw.mode === "drawing") clearDrawing(); });

async function loadExample(){
  if (!draw) return;
  clearDrawing();
  draw.map.setView([EXAMPLE.lat, EXAMPLE.lon], 17);
  const d = .002;
  const res = await getJSON(`/api/ftw?w=${EXAMPLE.lon - d}&s=${EXAMPLE.lat - d}&e=${EXAMPLE.lon + d}&n=${EXAMPLE.lat + d}`);
  const hit = res.features.find(f => f.properties.ftw_id === EXAMPLE.ftw_id)
    || res.features.find(f => pointInRing([EXAMPLE.lon, EXAMPLE.lat], f.geometry.coordinates[0]));
  if (hit) useOutline(hit.geometry, "Example: " + EXAMPLE.label);
}
function pointInRing(pt, ring){
  let inside = false;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++){
    const [xi, yi] = ring[i], [xj, yj] = ring[j];
    if ((yi > pt[1]) !== (yj > pt[1]) && pt[0] < (xj - xi) * (pt[1] - yi) / (yj - yi) + xi) inside = !inside;
  }
  return inside;
}

/* ---------- checking ---------- */
async function useOutline(geometry, source){
  draw.mode = "idle";
  draw.map.getContainer().classList.remove("drawing");
  if (draw.line){ draw.line.remove(); draw.line = null; }
  if (draw.poly) draw.poly.remove();
  draw.poly = L.geoJSON(geometry, {style: {color: "#3DB3A1", weight: 3, fillOpacity: .15}}).addTo(draw.map);
  draw.picked = geometry;
  setTools();
  const $r = document.getElementById("d-result");
  $r.innerHTML = `<h2>Checking the plot…</h2><p class="sub">${esc(source)}. Pulling this plot's own radar record from Earth Engine. The first check of a plot takes about 10 seconds; after that it's instant.</p>`;
  let res;
  try { res = await postJSON("/api/drawn-plot", {geometry}); }
  catch(e){ $r.innerHTML = `<h2>Couldn't check this plot</h2><p class="error">${esc(e.message)}</p>`; return; }
  if (draw.picked !== geometry) return;   // superseded by a newer outline
  renderResult(res, source);
}

function blockAnswer(b){
  if (!b.inside) return {a: "No scored block here", d: `The nearest scored block (${esc(b.plot)}) is ${b.distance_m.toLocaleString()} m away, so it says nothing about this plot's neighbourhood.`};
  if (b.route !== "auto") return {a: "Block held back", d: `Block ${esc(b.plot)} isn't scored: ${esc(b.route_reasons || "thin record")}.`};
  return {a: `${esc(b.risk_level)} · rank ${b.risk_rank} of ${b.n_scored}`,
          d: `Block ${esc(b.plot)}, the 250 m square this plot sits in (${Math.round(b.overlap_share * 100)}% of the plot is inside it). It describes the neighbourhood, not this farmer.`};
}

function strip(hist, label){
  return `<div class="hist"><span class="hist-l">${label}</span><div class="hist-row" style="grid-template-columns:repeat(${hist.length},minmax(0,1fr))">${hist.map(h => {
    const s = STATUS[h.status];
    const tip = `${h.start} to ${h.end}: ${s.t}${h.deepest_db != null ? ` (deepest reading ${h.deepest_db} dB)` : ""}`;
    return `<span class="hist-c" style="background:${s.c}" title="${esc(tip)}"><span class="sr">${esc(tip)}</span></span>`;
  }).join("")}</div></div>`;
}

function renderResult(res, source){
  const b = res.block, ba = blockAnswer(b);
  const s = res.summary;
  const plantAns = res.too_small
    ? {a: "Too small to read", d: `At ${res.area_ha.toFixed(2)} ha the plot's radar is too noisy to call on its own (needs ${res.min_plot_ha} ha).${b.inside ? " Only the block reading is available." : ""}`}
    : {a: `Planted ${s.planted} of ${s.decided} seasons`,
       d: `From this plot's own radar since 2021${s.pending ? `; ${s.pending} recent season${s.pending > 1 ? "s" : ""} too early to say` : ""}${s.no_data ? `; ${s.no_data} with too few readings` : ""}.`};
  const blockHist = b.inside ? strip(b.history, "Its block") : "";
  const MON = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"];
  const wins = res.history || b.history;
  const ticks = wins.map(h => `${MON[+h.window_id.slice(5, 7) - 1]}<br>’${h.window_id.slice(2, 4)}`);
  document.getElementById("d-result").innerHTML = `
    <h2>Result</h2>
    <p class="sub">${esc(source)} · ${res.area_ha.toFixed(2)} ha</p>
    <div class="answers draw-answers">
      <div class="answer"><span class="q">This plot</span><span class="a">${plantAns.a}</span><span class="d">${plantAns.d}</span></div>
      <div class="answer"><span class="q">Its block</span><span class="a">${ba.a}</span><span class="d">${ba.d}</span></div>
    </div>
    ${res.history || b.inside ? `<h3 class="draw-h3">Season by season</h3>` : ""}
    ${res.history ? strip(res.history, "This plot") : `<p class="note">${b.inside ? "This plot is too small for its own history; its block's is shown instead." : "No reading is available here: the plot is too small for its own history and sits outside every scored block."}</p>`}
    ${blockHist}
    ${res.history || b.inside ? `<div class="hist"><span class="hist-l">Season</span><div class="hist-row hist-ticks" style="grid-template-columns:repeat(${ticks.length},minmax(0,1fr))">${ticks.map(t => `<span>${t}</span>`).join("")}</div></div>
    <div class="legend">${Object.values(STATUS).slice(0, 3).map(v => `<span><i style="background:${v.c}"></i>${v.t}</span>`).join("")}</div>` : ""}
    ${res.series ? `<div id="d-chart"></div>` : ""}
    <details class="draw-how"><summary>How reliable is this?</summary>
      <p>"Planted" means the plot's radar dropped to ${res.rule.dip_db} dB or lower around the planting window (the flood before planting), then climbed back at least ${res.rule.rise_db} dB within ${res.rule.regrow_days} days (the crop growing). The rule was chosen on half of 1,530 test fields and checked once on the other half against Sentinel-2 standing water.</p>
      <p>On plots of 0.2 ha or more it agrees with Sentinel-2 about as well as the block's own reading does, and it is this plot's own record. It does not measure how good the crop was, and it has never been checked against loan repayment.</p>
      <p>Outlines from Fields of The World are AI-predicted, not surveyed parcels. Check the outline matches the farmer's plot on the satellite image.</p>
    </details>
    ${b.inside ? `<p><a href="#/field/${encodeURIComponent(b.plot)}">Open the block's full case file →</a></p>` : ""}`;
  if (res.series) drawPlotChart(res);
}

function drawPlotChart(res){
  const W = 640, H = 230, pad = {l: 44, r: 10, t: 12, b: 28};
  const t0 = new Date(res.archive_start).getTime(), t1 = new Date(res.archive_end).getTime();
  const x = d => pad.l + (new Date(d).getTime() - t0) / (t1 - t0) * (W - pad.l - pad.r);
  const asc = arr => arr.filter(r => r.orbit.startsWith("ASCENDING"));
  const plot = asc(res.series), box = asc(res.box_series || []);
  const vals = plot.concat(box).map(r => r.vh);
  const lo = Math.floor(Math.min(...vals, res.rule.dip_db)) - 1, hi = Math.ceil(Math.max(...vals)) + 1;
  const y = v => pad.t + (hi - v) / (hi - lo) * (H - pad.b - pad.t);
  let s = `<svg class="chart" viewBox="0 0 ${W} ${H}" role="img" aria-label="This plot's radar signal over time, ascending pass, with the block's signal for comparison">`;
  res.history.forEach(h => {
    s += `<rect x="${x(h.start)}" y="${pad.t}" width="${Math.max(2, x(h.end) - x(h.start))}" height="${H - pad.b - pad.t}" fill="${STATUS[h.status].c}" opacity=".16"><title>${h.start} to ${h.end}: ${STATUS[h.status].t}</title></rect>`;
  });
  for (let v = Math.ceil(lo / 5) * 5; v <= hi; v += 5)
    s += `<line class="grid" x1="${pad.l}" x2="${W - pad.r}" y1="${y(v)}" y2="${y(v)}"/><text x="${pad.l - 6}" y="${y(v) + 4}" text-anchor="end">${v}</text>`;
  for (let yr = 2021; yr <= 2026; yr++){
    const xx = x(`${yr}-01-01`);
    s += `<text x="${xx + 3}" y="${H - 8}">${yr}</text>`;
  }
  s += `<line x1="${pad.l}" x2="${W - pad.r}" y1="${y(res.rule.dip_db)}" y2="${y(res.rule.dip_db)}" stroke="var(--bad)" stroke-dasharray="4 4"/>`;
  s += `<text x="${pad.l + 4}" y="${H - pad.b - 4}" style="fill:var(--bad)">- - flood level (${res.rule.dip_db} dB)</text>`;
  if (box.length) s += `<polyline fill="none" stroke="var(--faint)" stroke-width="1.2" stroke-dasharray="3 3" points="${box.map(r => `${x(r.date).toFixed(1)},${y(r.vh).toFixed(1)}`).join(" ")}"/>`;
  s += `<polyline fill="none" stroke="var(--ink)" stroke-width="1.5" points="${plot.map(r => `${x(r.date).toFixed(1)},${y(r.vh).toFixed(1)}`).join(" ")}"/>`;
  s += `</svg><p class="note">Solid line: this plot's radar (ascending pass, every 12 days). Dashed: the whole 250 m block, for comparison. Shaded bands are the regional planting seasons, coloured by this plot's result.</p>`;
  document.getElementById("d-chart").innerHTML = s;
}
