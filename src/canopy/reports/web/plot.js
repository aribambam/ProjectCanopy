/* "Check a plot" view (boundary pathway D, 2026-10-11).
 * The officer draws the farmer's plot, or picks one of the project's Sentinel-2 field outlines (the same
 * outlines as the case's Field scores; Fields of The World outlines until 2026-11-22).
 * Shown: the plot's own planting history (its own radar, plots >= 0.2 ha) and,
 * separately, the score of the scored 250 m block it sits in. The block score
 * is never presented as the plot's score. Uses helpers from app.js. */

const OUTLINE_SRC = "Field outline (Sentinel-2)";
const FOUND_SRC = "Found automatically (Sentinel-2)";
const FOUND_STYLE = {color: "#8EC5FF", weight: 2, dashArray: "5 4", opacity: 1, fillOpacity: .06};
const DRAW_HINT = "Draw outline, or centre the map on their fields and Find fields here.";
/* the outline being checked, not yet saved: white and dashed, so it never looks like a saved (green) field (pre-UAT 25 Nov) */
const WORK_STYLE = {color: "#ffffff", weight: 3, dashArray: "7 5", fillOpacity: .12};
const SAVED_LOOK = {color: "#7FB98F", weight: 3, fillOpacity: .15};
const PICKED_HINT = "Adjust corners to fix it, save it, or Clear to start again.";
const STATUS = {
  planted:     {t: "Planted",          c: "var(--good)"},
  not_planted: {t: "Not planted",      c: "var(--bad)"},
  pending:     {t: "Too early to say", c: "var(--muted)"},
  no_data:     {t: "Too few readings", c: "var(--muted)"},
};

let draw = null;   // {map, mode, pts, line, poly, fieldLayer, boxLayer, picked, focus}

async function postJSON(url, body){
  const r = await fetch(url, {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)});
  if (!r.ok){
    let msg = r.status >= 500 ? "Something went wrong on the server. Try again; if it keeps failing, note what you did for support." : r.statusText;
    try { msg = (await r.json()).detail || msg; } catch(e){}
    throw new Error(msg);
  }
  return r.json();
}

/* focus: a case's block (#/plot/<block>, from the case): the map opens on it and the result leads back to the case. */
async function renderCheckPlot(focus){
  if (window.CANOPY_STATIC){
    $app.innerHTML = `<p class="note">Available in the local version.</p>`;
    return;
  }
  $app.innerHTML = `
  ${focus ? `<p class="draw-back"><a href="${caseHref(focus)}">‹ Back to ${esc(whoName(focus))}</a></p>` : ""}
  <section class="split draw-split no-result">
    <div class="card">
      <h2>${focus && person(focus) ? `${esc(whoName(focus))}’s fields` : "Outline the plot"}</h2>
      ${focus ? `<p class="note" id="d-note">Click one of the farmer’s fields (bright outlines) or draw one.</p>` : ""}
      <ol class="draw-how" aria-label="How to outline a field">
        <li><b>Pick</b> a field the satellite found: click a yellow outline on the map.</li>
        <li>None there? <b>Find fields here</b> looks around the centre of the map.</li>
        <li>Or <b>Draw outline</b>: click each corner of the field, then click the first corner again.</li>
      </ol>

      <div class="draw-tools" role="toolbar" aria-label="Drawing tools">
        <button class="btn" id="d-draw">Draw outline</button>
        <button class="btn" id="d-adjust" disabled>Adjust corners</button>
        <button class="btn" id="d-finish" disabled>Finish</button>
        <button class="btn ghost" id="d-undo" disabled title="Undo the last corner (Backspace)">Undo corner</button>
        <button class="btn ghost" id="d-clear" disabled>Clear</button>
        <button class="btn" id="d-find" title="Finds the paddy fields within 400 m of the map's centre, from the satellite images">Find fields here</button>
        <button class="btn ghost" id="d-unfind" hidden>Hide found fields</button>
      </div>
      <p class="lead" id="d-hint" aria-live="polite">${DRAW_HINT}</p>
      ${focus ? "" : `<form class="d-goto" id="d-goto"><label><span class="sr">Go to a village or GPS point</span>
        <input id="d-goto-q" list="d-goto-v" autocomplete="off" placeholder="Go to: village, or 6.1234, 100.3456"></label>
        <datalist id="d-goto-v"></datalist><button class="btn" type="submit">Go</button><span class="error" id="d-goto-err" role="alert"></span></form>`}
      <div id="dmap" class="map draw-map"></div>
      <p class="note d-key">Coloured squares: scored blocks · White dashed square: ${focus ? "this case’s block" : "a case’s block"} · Yellow: field outlines · Blue dashed: found fields · Green: saved fields · White dashed outline: the one being checked</p>
      <details class="d-list" id="d-list"><summary>The fields on this map, as a list</summary><div id="d-list-body"><p class="sub">Zoom in to list the fields.</p></div></details>
    </div>
    <div class="card" id="d-result" aria-live="polite"></div>
  </section>`;
  setupDrawMap(focus);
  document.getElementById("d-draw").addEventListener("click", startDrawing);
  document.getElementById("d-adjust").addEventListener("click", startAdjust);
  document.getElementById("d-finish").addEventListener("click", () => draw && draw.mode === "adjusting" ? finishAdjust() : finishDrawing());
  document.getElementById("d-clear").addEventListener("click", clearDrawing);
  document.getElementById("d-undo").addEventListener("click", undoVertex);
  document.getElementById("d-list").addEventListener("click", e => {
    const b = e.target.closest("[data-li]");
    if (!b || !draw || draw.mode !== "idle") return;
    const x = draw.listItems[+b.dataset.li];
    useOutline(x.geometry, x.src, x.base ? {base:x.base} : {});
    const r = document.getElementById("d-result"); if (r){ r.setAttribute("tabindex", "-1"); r.focus(); }
  });
  document.getElementById("d-find").addEventListener("click", findHere);
  document.getElementById("d-unfind").addEventListener("click", hideFound);
  if (!focus) wireGoto();
}
/* Check a new plot with no case: go to a village or a GPS point (pre-UAT 25 Nov: only panning from the whole plain). */
async function wireGoto(){
  const f = document.getElementById("d-goto"), q = document.getElementById("d-goto-q"), $e = document.getElementById("d-goto-err");
  let V = [], byLabel = {};
  try { V = await loadVillages(); byLabel = villageOptions(V); document.getElementById("d-goto-v").innerHTML = Object.keys(byLabel).map(k => `<option value="${esc(k)}">`).join(""); } catch(e){}
  f.addEventListener("submit", e => {
    e.preventDefault(); $e.textContent = "";
    const pin = parsePin(q.value);
    if (pin){ draw.map.setView([pin.lat, pin.lon], 17); return; }
    const v = findVillage(byLabel, q.value), hit = v.id != null && V.find(x => x.id === v.id);
    if (hit) draw.map.setView([hit.lat, hit.lon], 16);
    else $e.textContent = v.many ? "Several places have that name: pick one from the list." : "Not found. Pick a village from the list, or type latitude, longitude.";
  });
}

/* The result card stays hidden until a plot is checked; the map takes the full width meanwhile. */
function setResult(html){
  const $r = document.getElementById("d-result");
  $r.innerHTML = html;
  $r.closest(".draw-split").classList.toggle("no-result", !html);
  if (draw && draw.map){
    draw.map.invalidateSize();
    /* the map narrows when the result opens: keep the field being checked in view (pre-UAT 25 Nov) */
    if (draw.poly && html) draw.map.fitBounds(draw.poly.getBounds(), {padding: [40, 40], maxZoom: Math.max(draw.map.getZoom(), 16)});
  }
  /* on a phone the result is below the map: bring it into view */
  if (html && matchMedia("(max-width:760px)").matches) $r.scrollIntoView({behavior: "smooth", block: "start"});
  return $r;
}

/* ---------- map ---------- */
function setupDrawMap(focus){
  const m = newMap("dmap", {scrollWheelZoom: true, doubleClickZoom: false});
  if (!m) return;
  draw = {map: m, mode: "idle", pts: [], line: null, poly: null, fieldLayer: L.layerGroup().addTo(m),
          boxLayer: L.layerGroup().addTo(m), picked: null, focus: focus || null,
          savedLayer: L.layerGroup().addTo(m), foundLayer: L.layerGroup().addTo(m), savedFields: [], target: {kind: "new"}, base: null, source: "", unchanged: false};
  const P = state.portfolio;
  const pts = P.plots.filter(p => p.lat != null);
  pts.forEach(p => {
    const dLat = 125 / 111320, dLon = 125 / (111320 * Math.cos(p.lat * Math.PI / 180));
    const scored = p.route === "auto";
    L.rectangle([[p.lat - dLat, p.lon - dLon], [p.lat + dLat, p.lon + dLon]], {
      color: scored ? rankColour(p.risk_rank, P.n_scored) : "#ffffff", weight: 2, fillOpacity: scored ? .18 : 0,
      interactive: false, tint: scored}).addTo(draw.boxLayer);
  });
  const f = focus && pts.find(p => p.plot === focus);
  const nw = isNewId(focus) && newApps.data[focus];   /* a new applicant: their block if scored, else their pin or village */
  if (nw){
    const c = nw.block || nw.pin || nw.village;
    m.setView([c.lat, c.lon], nw.block || nw.pin ? 17 : 16);
    if (nw.block){
      const dLat = 125 / 111320, dLon = 125 / (111320 * Math.cos(c.lat * Math.PI / 180));
      L.rectangle([[c.lat - dLat, c.lon - dLon], [c.lat + dLat, c.lon + dLon]], {color:"#ffffff", weight:2.5, dashArray:"6 5", fill:false, interactive:false}).addTo(draw.boxLayer);
    }
  } else if (f){
    const dLat = 125 / 111320, dLon = 125 / (111320 * Math.cos(f.lat * Math.PI / 180));
    L.rectangle([[f.lat - dLat, f.lon - dLon], [f.lat + dLat, f.lon + dLon]], {color:"#ffffff", weight:2.5, dashArray:"6 5", fill:false, interactive:false}).addTo(draw.boxLayer);
    m.setView([f.lat, f.lon], 17);
  } else m.fitBounds(L.latLngBounds(pts.map(p => [p.lat, p.lon])), {padding: [16, 16]});
  if (f || nw) reloadSaved().then(() => {
    const want = plotEdit.id && draw && draw.savedFields.find(x => x.id === plotEdit.id);
    plotEdit.id = null;
    if (want) selectSaved(want, true);
  });
  m.on("moveend", loadFields);
  m.on("zoomend", tintBlocks);
  tintBlocks();
  if (f || nw) loadFields();
  m.on("click", e => { if (draw.mode === "drawing") addVertex(e.latlng); });
  m.on("mousemove", e => { if (draw && draw.mode === "drawing") trail(e.latlng); });
  m.on("mouseout", () => trail(null));
}

/* The case's saved fields (saved.js), green and numbered. Clicking one opens it to adjust or remove. */
async function reloadSaved(){
  if (!draw || !draw.focus || window.CANOPY_STATIC) return;
  const m = draw.map;
  let r;
  try { r = await savedApi.list(draw.focus); } catch(e){ return; }
  if (!draw || draw.map !== m) return;
  draw.savedFields = r.fields; draw.nextNo = r.next_no || r.fields.length + 1;
  draw.savedLayer.clearLayers();
  r.fields.forEach(f => {
    const lyr = L.geoJSON(f.geometry, {style: SAVED_STYLE})
      .bindTooltip(esc(fieldTag(draw.focus, f.no, r.fields.length)), {permanent: true, direction: "center", className: "plot-num plot-name"})
      .on("click", ev => { if (draw.mode !== "idle") return; L.DomEvent.stopPropagation(ev); selectSaved(f); });
    lyr.addTo(draw.savedLayer);
  });
  draw.savedLayer.eachLayer(l => l.bringToFront());
  /* a new applicant's map opens on their village; once they have fields, it opens on those */
  if (isNewId(draw.focus) && r.fields.length && !draw.fitted){
    draw.fitted = true;
    m.fitBounds(draw.savedLayer.getLayers().reduce((b, l) => b.extend(l.getBounds()), L.latLngBounds([])), {padding: [60, 60], maxZoom: 17});
  }
  updateNote();
}
function selectSaved(f, adjust){
  const name = fieldName(draw.focus, f.no, draw.savedFields.length);
  useOutline(f.geometry, name, {target: {kind: "field", id: f.id, no: f.no, name, author: f.author, saved_at: f.saved_at}, base: f.base, unchanged: true});
  if (adjust) startAdjust();
}
function updateNote(){
  const $n = document.getElementById("d-note");
  if (!$n || !draw || !draw.focus || draw.nOwn == null) return;
  const k = draw.savedFields.length, who = whoShort(draw.focus);
  $n.textContent = (isNewId(draw.focus)
    ? `Click ${who}’s field among the outlines, adjust it, or draw it. Outlines already on record show their farmer’s name.`
    : draw.nOwn
    ? `Click one of ${who}’s ${draw.nOwn} field${draw.nOwn === 1 ? "" : "s"} (bright outlines), or draw one.`
    : "No paddy field was outlined in this block. Draw around the field to check it.")
    + (k ? ` Green: ${k} field${k === 1 ? "" : "s"} saved to the ${isNewId(draw.focus) ? "application" : "case"}; click one to adjust or remove it.` : "");
}

/* Close in, the blocks keep their coloured edge but drop the fill, so it doesn't tint the fields under it. */
function tintBlocks(){
  if (!draw) return;
  const close = draw.map.getZoom() >= 16;
  draw.boxLayer.eachLayer(l => { if (l.options.tint) l.setStyle({fillOpacity: close ? 0 : .18}); });
}

/* The field outlines in view. The case's own fields (its block's) are bright; the rest stay faint. */
let fieldSeq = 0;
async function loadFields(){
  if (!draw) return;
  const b = draw.map.getBounds();
  const seq = ++fieldSeq;
  draw.fieldLayer.clearLayers();
  if (draw.map.getZoom() < 15) return;
  let res;
  try { res = await getJSON(`/api/outlines?w=${b.getWest()}&s=${b.getSouth()}&e=${b.getEast()}&n=${b.getNorth()}`); }
  catch(e){ return; }
  if (seq !== fieldSeq || res.too_wide || !draw) return;   // the page may have moved on
  const own = f => draw.focus && f.properties.box === draw.focus;
  const n = res.features.filter(own).length;
  res.features.sort((x, y) => own(x) - own(y)).forEach(f => {
    const mine = own(f);
    const lyr = L.geoJSON(f, {style: mine ? {color: "#f6d28b", weight: 2.5, opacity: 1, fillOpacity: .12}
                                          : {color: "#f6d28b", weight: 1, opacity: draw.focus ? .45 : .8, fillOpacity: .04}});
    lyr.bindTooltip(`${esc(outlineName(f.properties.field))} · ${f.properties.area_ha.toFixed(2)} ha<br>Click to check it`, {sticky: true});
    lyr.on("mouseover", () => lyr.setStyle({weight: mine ? 3.5 : 2, opacity: 1}));
    lyr.on("mouseout", () => lyr.resetStyle());
    lyr.on("click", ev => {
      if (draw.mode !== "idle") return;
      L.DomEvent.stopPropagation(ev);
      useOutline(f.geometry, OUTLINE_SRC, {base: f.properties.field});
    });
    lyr.addTo(draw.fieldLayer);
  });
  draw.savedLayer.eachLayer(l => l.bringToFront());
  if (draw.poly) draw.poly.bringToFront();   /* the field being checked stays on top of the outlines */
  if (draw.nOwn == null){ draw.nOwn = n; updateNote(); }
  draw.listed = [...res.features].sort((x, y) => own(y) - own(x)).slice(0, 40)
    .map(f => ({geometry:f.geometry, src:OUTLINE_SRC, base:f.properties.field, t:`${outlineName(f.properties.field)} · ${f.properties.area_ha.toFixed(2)} ha`}));
  drawFieldList();
}

/* The same fields as buttons, for keyboard and screen-reader users (pre-UAT 25 Nov: the map's outlines could only be
 * clicked): the outlines in view (the farmer's own first) and any found automatically. */
function drawFieldList(){
  const el = document.getElementById("d-list-body");
  if (!el || !draw) return;
  const items = [...(draw.found || []), ...(draw.listed || [])];
  draw.listItems = items;
  el.innerHTML = items.length ? `<ul class="d-list-items">${items.map((x, i) => `<li><button type="button" class="linkish" data-li="${i}">${esc(x.t)}</button></li>`).join("")}</ul>`
    : `<p class="sub">${draw.map && draw.map.getZoom() < 15 ? "Zoom in to list the fields." : "No fields in view. Draw one, or Find fields here."}</p>`;
}

/* ---------- finding fields (2026-11-23) ----------
 * The outline method run on the satellite images around the map's centre (canopy.reports.find_fields): the paddy
 * fields within 400 m, dashed blue, for where no outline was kept. Fields that repeat an outline already shown are
 * left out. Each is checked like any outline and can be adjusted before it is saved. */
async function findHere(){
  if (!draw) return;
  const btn = document.getElementById("d-find"), $h = document.getElementById("d-hint"), m = draw.map;
  if (m.getZoom() < 15){ $h.textContent = "Zoom in on their fields first, then Find fields here."; return; }
  const c = m.getCenter();
  btn.disabled = true; btn.textContent = "Finding fields…";
  let r;
  try { r = await getJSON(`/api/find-fields?lat=${c.lat.toFixed(6)}&lon=${c.lng.toFixed(6)}`); }
  catch(e){ $h.textContent = `Couldn't find fields: ${e.message}`; btn.textContent = "Find fields here"; setTools(); return; }
  btn.textContent = "Find fields here"; setTools();
  if (!draw || draw.map !== m) return;
  draw.foundLayer.clearLayers();
  document.getElementById("d-unfind").hidden = true;
  if (!r.tile){ $h.textContent = "No satellite images on file for this spot. Draw the field instead."; return; }
  r.features.forEach(f => L.geoJSON(f, {style: FOUND_STYLE})
    .bindTooltip(`Found automatically · ${f.properties.area_ha.toFixed(2)} ha<br>Click to check it`, {sticky: true})
    .on("click", ev => { if (draw.mode !== "idle") return; L.DomEvent.stopPropagation(ev); useOutline(f.geometry, FOUND_SRC); })
    .addTo(draw.foundLayer));
  draw.savedLayer.eachLayer(l => l.bringToFront());
  draw.found = r.features.map(f => ({geometry:f.geometry, src:FOUND_SRC, base:null, t:`Found automatically · ${f.properties.area_ha.toFixed(2)} ha`}));
  drawFieldList();
  document.getElementById("d-unfind").hidden = !r.features.length;
  const n = r.features.length, rep = r.repeats_stored;
  $h.textContent = (n ? `Found ${n} field${n === 1 ? "" : "s"} within ${r.radius_m} m not already outlined (dashed blue). Click one to check it; adjust its corners if it is off.`
    : `No more paddy fields found within ${r.radius_m} m.`) + (rep ? ` ${rep} other${rep === 1 ? " is an outline" : "s are outlines"} already shown.` : "");
}

/* The found fields come off the map (they can hide the imagery); Find fields here brings them back. */
function hideFound(){
  if (!draw) return;
  draw.foundLayer.clearLayers();
  draw.found = []; drawFieldList();
  document.getElementById("d-unfind").hidden = true;
  document.getElementById("d-hint").textContent = DRAW_HINT;
}

/* ---------- drawing ---------- */
function setTools(){
  const n = draw ? draw.pts.length : 0;
  document.getElementById("d-finish").disabled = !(draw && (draw.mode === "drawing" && n >= 3 || draw.mode === "adjusting"));
  document.getElementById("d-clear").disabled = !(draw && (n || draw.poly || draw.mode === "adjusting"));
  document.getElementById("d-undo").disabled = !(draw && draw.mode === "drawing" && n);
  document.getElementById("d-adjust").disabled = !(draw && draw.mode === "idle" && draw.picked);
  document.getElementById("d-find").disabled = !(draw && draw.mode === "idle");
  document.getElementById("d-draw").setAttribute("aria-pressed", draw && draw.mode === "drawing" ? "true" : "false");
}
function startDrawing(){
  if (!draw) return;
  clearDrawing();
  draw.mode = "drawing";
  draw.map.getContainer().classList.add("drawing");
  document.getElementById("d-hint").textContent = "Click each corner; click the first corner again (or Finish) to close. Backspace undoes a corner; Esc cancels.";
  setTools();
}
const CLOSE_PX = 12;   /* a click this close to the first corner closes the outline */
const nearFirst = ll => draw.pts.length >= 3 && draw.map.latLngToContainerPoint(draw.pts[0]).distanceTo(draw.map.latLngToContainerPoint(ll)) < CLOSE_PX;
function addVertex(ll){
  if (nearFirst(ll)){ finishDrawing(); return; }
  draw.pts.push(ll);
  if (draw.line) draw.line.remove();
  draw.line = L.polyline(draw.pts, {color: "#7FB98F", weight: 2.5, interactive: false}).addTo(draw.map);
  if (!draw.startMark) draw.startMark = L.circleMarker(ll, {radius: 5, color: "#ffffff", weight: 2, fillColor: "#7FB98F", fillOpacity: 1, interactive: false}).addTo(draw.map);
  trail(ll);
  setTools();
}
/* Undo the last corner (pre-UAT 25 Nov: a misplaced corner meant starting again). */
function undoVertex(){
  if (!draw || draw.mode !== "drawing" || !draw.pts.length) return;
  draw.pts.pop();
  if (draw.line){ draw.line.remove(); draw.line = null; }
  if (draw.pts.length) draw.line = L.polyline(draw.pts, {color: "#7FB98F", weight: 2.5, interactive: false}).addTo(draw.map);
  else endTrail();
  if (draw.ghost){ draw.ghost.remove(); draw.ghost = null; }
  setTools();
}
/* While drawing (2026-11-23): a dashed line trails the cursor from the last corner and, from the second corner on,
 * back to the first, so the shape shows before the click. Near the first corner its dot grows: a click there closes. */
function trail(ll){
  if (!draw || draw.mode !== "drawing" || !draw.pts.length || !ll){ if (draw && draw.ghost){ draw.ghost.remove(); draw.ghost = null; } return; }
  const close = nearFirst(ll), pts = draw.pts, end = close ? pts[0] : ll;
  const path = pts.length >= 2 && !close ? [pts[pts.length - 1], end, pts[0]] : [pts[pts.length - 1], end];
  if (draw.ghost) draw.ghost.setLatLngs(path);
  else draw.ghost = L.polyline(path, {color: "#7FB98F", weight: 2, dashArray: "5 5", opacity: .9, interactive: false}).addTo(draw.map);
  if (draw.startMark) draw.startMark.setRadius(close ? 9 : 5);
  draw.map.getContainer().classList.toggle("can-close", close);
}
function endTrail(){
  if (!draw) return;
  if (draw.ghost){ draw.ghost.remove(); draw.ghost = null; }
  if (draw.startMark){ draw.startMark.remove(); draw.startMark = null; }
  draw.map.getContainer().classList.remove("can-close");
}
function finishDrawing(){
  if (!draw || draw.pts.length < 3) return;
  endTrail();
  const ring = draw.pts.map(p => [p.lng, p.lat]);
  ring.push(ring[0]);
  draw.pts = [];
  useOutline({type: "Polygon", coordinates: [ring]}, "Drawn outline");
}

/* ---------- adjusting an outline's corners ----------
 * Any outline on the map (one of ours, a saved field, a drawn one) can be adjusted: drag a corner, drag a small dot
 * to add a corner there, double-click a corner to remove it. Our own outlines are never changed: the adjusted shape
 * is checked and saved as the officer's field. */
const VX_ICON = L.divIcon({className: "vx", iconSize: [12, 12]}), VX_MID = L.divIcon({className: "vx vx-mid", iconSize: [9, 9]});
function startAdjust(){
  if (!draw || !draw.picked || draw.mode !== "idle") return;
  draw.mode = "adjusting";
  draw.map.getContainer().classList.add("drawing");
  draw.adj = draw.picked.coordinates[0].slice(0, -1).map(([x, y]) => L.latLng(y, x));
  if (draw.poly){ draw.poly.remove(); draw.poly = null; }
  draw.adjLayer = L.layerGroup().addTo(draw.map);
  drawAdjust();
  document.getElementById("d-hint").textContent = "Drag a corner to move it. Drag a small dot to add a corner. Double-click a corner to remove it. Then Finish; Esc cancels.";
  setTools();
}
function drawAdjust(){
  const pts = draw.adj, L0 = draw.adjLayer;
  L0.clearLayers();
  const poly = L.polygon(pts, {...WORK_STYLE, weight: 2.5, interactive: false}).addTo(L0);
  pts.forEach((p, i) => {
    const v = L.marker(p, {draggable: true, icon: VX_ICON, keyboard: false, title: "Drag to move; double-click to remove"}).addTo(L0);
    v.on("drag", e => { pts[i] = e.target.getLatLng(); poly.setLatLngs(pts); });
    v.on("dragend", drawAdjust);
    v.on("dblclick", e => { L.DomEvent.stop(e); if (pts.length > 3){ pts.splice(i, 1); drawAdjust(); } });
  });
  pts.forEach((p, i) => {
    const q = pts[(i + 1) % pts.length];
    const mid = L.marker(L.latLng((p.lat + q.lat) / 2, (p.lng + q.lng) / 2), {draggable: true, icon: VX_MID, keyboard: false, title: "Drag to add a corner"}).addTo(L0);
    mid.on("dragstart", () => pts.splice(i + 1, 0, mid.getLatLng()));
    mid.on("drag", e => { pts[i + 1] = e.target.getLatLng(); poly.setLatLngs(pts); });
    mid.on("dragend", drawAdjust);
  });
}
function endAdjust(){
  if (draw.adjLayer){ draw.adjLayer.remove(); draw.adjLayer = null; }
  draw.mode = "idle";
  draw.map.getContainer().classList.remove("drawing");
  document.getElementById("d-hint").textContent = DRAW_HINT;
}
function finishAdjust(){
  const ring = draw.adj.map(p => [p.lng, p.lat]);
  ring.push(ring[0]);
  /* no corner moved: keep it as it was, with nothing new to save (pre-UAT 25 Nov) */
  const was = draw.picked.coordinates[0];
  if (was.length === ring.length && was.every(([x, y], i) => Math.abs(x - ring[i][0]) < 1e-9 && Math.abs(y - ring[i][1]) < 1e-9)){ cancelAdjust(); return; }
  endAdjust();
  const src = /adjusted/.test(draw.source) ? draw.source : `${draw.source} (adjusted)`;
  useOutline({type: "Polygon", coordinates: [ring]}, src, {target: draw.target, base: draw.base, unchanged: false});
}
function cancelAdjust(){
  endAdjust();
  draw.poly = L.geoJSON(draw.picked, {style: draw.unchanged ? SAVED_LOOK : WORK_STYLE}).addTo(draw.map);
  setTools();
}
function clearDrawing(){
  if (!draw) return;
  draw.mode = "idle";
  draw.pts = [];
  draw.map.getContainer().classList.remove("drawing");
  endTrail();
  if (draw.line){ draw.line.remove(); draw.line = null; }
  if (draw.poly){ draw.poly.remove(); draw.poly = null; }
  if (draw.adjLayer){ draw.adjLayer.remove(); draw.adjLayer = null; }
  draw.picked = null;
  draw.target = {kind: "new"}; draw.base = null; draw.baseName = null; draw.unchanged = false;
  document.getElementById("d-hint").textContent = DRAW_HINT;
  setResult("");
  setTools();
}
/* Esc cancels the outline (and only that: it used to also close the page, pre-UAT 25 Nov); Backspace or Ctrl/Cmd+Z
 * undoes the last corner. Handled here first, so the page's own Esc (close the case) doesn't also run. */
document.addEventListener("keydown", e => {
  if (!draw || (e.target.closest && e.target.closest("input, select, textarea, [contenteditable]"))) return;
  const undo = e.key === "Backspace" || ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "z");
  if (draw.mode === "drawing" && undo){ e.preventDefault(); e.stopImmediatePropagation(); undoVertex(); return; }
  if (e.key !== "Escape") return;
  if (draw.mode === "drawing"){ e.preventDefault(); e.stopImmediatePropagation(); clearDrawing(); }
  else if (draw.mode === "adjusting"){ e.preventDefault(); e.stopImmediatePropagation(); cancelAdjust(); }
});

/* ---------- checking ---------- */
/* opts: target (a saved field being looked at or adjusted; else a new field), base (our outline it started from),
 * unchanged (a saved field shown as saved). */
async function useOutline(geometry, source, opts = {}){
  draw.target = opts.target || {kind: "new"};
  draw.base = opts.base || null;
  draw.unchanged = !!opts.unchanged;
  draw.source = source;
  if (draw.adjLayer) endAdjust();
  endTrail();
  draw.mode = "idle";
  draw.map.getContainer().classList.remove("drawing");
  if (draw.line){ draw.line.remove(); draw.line = null; }
  if (draw.poly) draw.poly.remove();
  draw.poly = L.geoJSON(geometry, {style: draw.unchanged ? SAVED_LOOK : WORK_STYLE}).addTo(draw.map);
  /* a found field keeps its name once picked (UAT 30 Nov: the label went with the hover and the field lost its name) */
  draw.baseName = opts.base ? outlineName(opts.base) : null;
  if (draw.baseName) draw.poly.bindTooltip(esc(draw.baseName), {permanent: true, direction: "center", className: "plot-num plot-name"});
  draw.picked = geometry;
  document.getElementById("d-hint").textContent = draw.unchanged ? DRAW_HINT : PICKED_HINT;
  setTools();
  const $r = setResult(`<h2>Checking the plot…</h2><p class="sub">${esc(source)}</p>`);
  let res;
  try { res = await postJSON("/api/drawn-plot", {geometry}); }
  catch(e){ $r.innerHTML = `<h2>Couldn't check this plot</h2><p class="error">${esc(e.message)}</p>`; return; }
  if (draw.picked !== geometry) return;   // superseded by a newer outline
  renderResult(res, source);
}

/* A found or picked outline that may not be one farmer's paddy field (pre-UAT 25 Nov: built-up land and 28 ha blocks
 * were offered as fields): say so, and let the officer judge. */
function fieldDoubts(res, source){
  const s = res.summary || {}, w = [];
  if (res.area_ha > 5) w.push(`${res.area_ha.toFixed(1)} ha is large for one smallholding: it may be several fields merged. Adjust its corners or draw the farmer’s own field.`);
  if (!res.too_small && s.decided >= 6 && s.planted <= Math.floor(s.decided / 3)) w.push(`Planted in only ${s.planted} of ${s.decided} seasons: it may not be a paddy field.`);
  return w.length ? `<div class="alert warn">${w.map(esc).join(" ")}</div>` : "";
}

function blockAnswer(b){
  if (!b.inside) return {a: "No scored block here", d: `Nearest: ${esc(b.plot)}, ${b.distance_m.toLocaleString()} m`};
  if (b.route !== "auto") return {a: "Block held back", d: esc(b.plot)};
  /* the block's rank as the map and the case show it, with the current policy and phone setting (pre-UAT 25 Nov) */
  const pp = state.portfolio.plots.find(p => p.plot === b.plot);
  if (pp && pp.risk_rank != null){ const n = state.portfolio.n_scored;
    return {a: `${band(pp.risk_rank, n).t} · rank ${pp.risk_rank} of ${n}`, d: `${esc(b.plot)} · ${Math.round(b.overlap_share * 100)}% overlap`}; }
  return {a: `${esc(b.risk_level)} · rank ${b.risk_rank} of ${b.n_scored}`,
          d: `${esc(b.plot)} · ${Math.round(b.overlap_share * 100)}% overlap`};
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
    ? {a: "Too small to read", d: `Minimum ${res.min_plot_ha} ha`}
    : {a: `Planted ${s.planted} of ${s.decided} seasons`,
       d: `Since 2021${s.pending ? ` · ${s.pending} pending` : ""}${s.no_data ? ` · ${s.no_data} no data` : ""}`};
  const blockHist = b.inside ? strip(b.history, "Its block") : "";
  const MON = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"];
  const wins = res.history || b.history;
  const ticks = wins.map(h => `${MON[+h.window_id.slice(5, 7) - 1]}<br>’${h.window_id.slice(2, 4)}`);
  document.getElementById("d-result").innerHTML = `
    <h2>Result${draw.baseName ? `: <span class="mono">${esc(draw.baseName)}</span>` : ""}</h2>
    <p class="sub">${esc(source)} · ${res.area_ha.toFixed(2)} ha</p>
    ${fieldDoubts(res, source)}
    <div class="answers draw-answers">
      <div class="answer"><span class="q">This plot</span><span class="a">${plantAns.a}</span><span class="d">${plantAns.d}</span></div>
      <div class="answer"><span class="q">Its block</span><span class="a">${ba.a}</span><span class="d">${ba.d}</span></div>
    </div>
    ${res.history || b.inside ? `<h3 class="draw-h3">Season history</h3>` : ""}
    ${res.history ? strip(res.history, "This plot") : (b.inside ? "" : `<p class="note">No data.</p>`)}
    ${blockHist}
    ${res.history || b.inside ? `<div class="hist"><span class="hist-l">Season</span><div class="hist-row hist-ticks" style="grid-template-columns:repeat(${ticks.length},minmax(0,1fr))">${ticks.map(t => `<span>${t}</span>`).join("")}</div></div>
    <div class="legend">${Object.values(STATUS).slice(0, 3).map(v => `<span><i style="background:${v.c}"></i>${v.t}</span>`).join("")}</div>
    <details class="more draw-how"><summary>How planting is read</summary>
      <p class="note">This outline's own radar, pulled for exactly the shape drawn. Planted: radar at or below ${res.rule.dip_db} dB in the planting window (the flood), then a rise of at least ${res.rule.rise_db} dB within ${res.rule.regrow_days} days (the crop growing).</p>
    </details>` : ""}
    ${res.series ? `<div id="d-chart"></div>` : ""}
    ${resultActs(res, b)}`;
  if (res.series) drawPlotChart(res);
  const save = document.getElementById("d-save"), adj = document.getElementById("d-adjust2"), rm = document.getElementById("d-remove");
  if (save) save.addEventListener("click", () => saveOutline(save, source));
  if (adj) adj.addEventListener("click", startAdjust);
  if (rm) rm.addEventListener("click", removeField);
}

/* Under the result: what the officer can do with this outline for the case. */
function resultActs(res, b){
  const F = draw.focus, owner = draw.base && outlineOwner(draw.base);
  /* an outline on record as another farmer's: say whose before it is saved to this case */
  const other = owner && owner !== F && person(owner)
    ? `<p class="note warn-note">On record as ${esc(outlineName(draw.base))} (block ${esc(owner)}${heldBack(owner) ? ", held back" : ""}). Save it only if ${esc(whoShort(F))} farms it now.</p>`
    : !isNewId(F) && b.inside && b.plot !== F ? `<p class="note">This outline sits in another block, ${esc(b.plot)}.</p>` : "";
  if (!F) return `<p class="draw-act">${b.inside ? `<a href="#/field/${encodeURIComponent(b.plot)}">Open ${esc(whoName(b.plot))}’s case →</a> · ` : ""}Fields are saved from a case or a <a href="#/new">new applicant</a>.</p>`;
  const back = `<a href="${caseHref(F)}">Back to ${esc(whoShort(F))}’s ${isNewId(F) ? "application" : "case"}</a>`;
  if (!canEditOutline()) return `<p class="draw-act"><a class="btn primary" href="${caseHref(F)}">Back to ${esc(whoName(F))} ›</a></p>${other}`;
  const t = draw.target, err = `<span class="error" id="d-err" role="alert"></span>`;
  if (t.kind === "field" && draw.unchanged) return `<div class="draw-act draw-save"><p class="note">${esc(t.name)}, saved by ${esc(t.author)}, ${noteTime(t.saved_at)}.</p>
    <div class="own-acts"><button type="button" class="btn" id="d-adjust2">${PEN_SVG}Adjust corners</button><button type="button" class="btn ghost" id="d-remove">Remove ${esc(t.name)}</button>${back}${err}</div></div>`;
  if (res.too_small) return `<p class="draw-act">${back}</p>`;
  /* the number it will be saved under: its own outline's number, or the next one after the block's outlines */
  const k = draw.base && outlineOwner(draw.base) === F ? outlineNo(draw.base) : draw.nextNo;
  const label = t.kind === "field" ? `Save changes to ${t.name}` : `Save as ${fieldName(F, k, k)}`;
  return `<div class="draw-act draw-save">${other}
    <label class="note-name"${officer() ? " hidden" : ""}><span>Officer</span><input type="text" id="d-who" maxlength="60" autocomplete="name" value="${esc(officer())}" placeholder="Your name"></label>
    <div class="own-acts"><button type="button" class="btn primary" id="d-save">${label}</button>${back}${err}</div></div>`;
}

async function removeField(){
  const t = draw.target, who = await officerName();
  if (!who || !confirm(`Remove ${t.name} from the case? It stays in the case history.`)) return;
  try { localStorage.setItem(OFFICER_KEY, who); } catch(e){}
  try { await savedApi.remove(draw.focus, t.id, who); }
  catch(e){ document.getElementById("d-err").textContent = e.message; return; }
  await afterSave(`${t.name} removed.`);
}
async function afterSave(msg){
  const F = draw.focus;
  clearDrawing();
  await Promise.all([reloadSaved(), loadOfficerFarms()]);
  const what = isNewId(F) ? "application" : "case";
  if (isNewId(F)) await loadNewApplicants();
  setResult(`<h2>${esc(msg)}</h2><p class="note">${esc(whoShort(F))}’s ${what} now has ${draw.savedFields.length ? farmText(draw.savedFields.length, draw.savedFields.reduce((a, f) => a + f.area_ha, 0)) : "no saved fields"}. Click another field to add it.</p>
    <p class="draw-act"><a class="btn primary" href="${caseHref(F)}">Back to ${esc(whoShort(F))}’s ${what} ›</a></p>`);
}

/* Save the checked outline to the case, as a new field or in place of the field it adjusts. The server scores it
 * with the field model; the page stays here so the next field can be added. */
async function saveOutline(btn, source){
  const $who = document.getElementById("d-who"), $err = document.getElementById("d-err");
  const who = $who.value.trim(), t = draw.target, label = btn.textContent;
  if (!who){ $who.closest("label").hidden = false; $err.textContent = "Enter your name."; $who.focus(); return; }
  try { localStorage.setItem(OFFICER_KEY, who); } catch(e){}
  btn.disabled = true; btn.textContent = "Saving and scoring…"; $err.textContent = "";
  let rec;
  try { rec = await savedApi.save(draw.focus, {geometry: draw.picked, source, author: who, base: draw.base,
                                              replaces: t.kind === "field" ? t.id : undefined}); }
  catch(e){ btn.disabled = false; btn.textContent = label; $err.textContent = e.message; return; }
  await afterSave(t.kind === "field" ? `${t.name} saved.` : "Field saved.");
}

function drawPlotChart(res){
  const W = 640, H = 230, pad = {l: 44, r: 10, t: 12, b: 28};
  const t0 = new Date(res.archive_start).getTime(), t1 = new Date(res.archive_end).getTime();
  const x = d => pad.l + (new Date(d).getTime() - t0) / (t1 - t0) * (W - pad.l - pad.r);
  const asc = arr => arr.filter(r => r.orbit.startsWith("ASCENDING"));
  const plot = asc(res.series), box = res.block && res.block.inside ? asc(res.box_series || []) : [];   /* no block here: no block line */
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
  s += `</svg><p class="note">Solid: plot${box.length ? " · Dashed: its 250 m block" : ""} · Bands: planting seasons</p>`;
  document.getElementById("d-chart").innerHTML = s;
}
