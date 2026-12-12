/* The Portfolio map, 2D view: a graph of the rice blocks on a dark map of Kedah and Perlis. Each block is a node at its real centre,
 * joined to its nearest blocks; closer in, its plots appear as small nodes linked to it. Leaflet with no imagery, so it
 * works offline. The same data as the 3D view (/api/map3d). */

const M2_GROUPS = [[.05, "--d5"], [.2, "--d4"], [.5, "--d3"], [.8, "--d2"], [1, "--d1"]];   /* same rank groups as the 3D view */
const M2_NONE = "#5C5C66";
const M2_HELD = "#E3A93B";   /* held back (2026-11-20): amber, apart from the purple risk ramp; it needs a person, like a field visit */
const M2_RADIUS = {"--d1":3, "--d2":3.5, "--d3":4, "--d4":5, "--d5":6.5};   /* riskier blocks are larger as well as brighter */
const M2_NEIGHBOURS = 3, M2_NEAR_KM = 3;   /* blocks are about 1 km apart; 3 nearest within 3 km */
const M2_PLOTS_FROM_ZOOM = 12.5;           /* closer than this, plots are far enough from their block to see */
const m2 = {outline:null};

function m2Group(rank, n){ return rank == null ? null : M2_GROUPS.find(([cut]) => rank / n <= cut)[1]; }
function m2Colour(rank, n){
  const g = m2Group(rank, n);
  return g ? getComputedStyle(document.documentElement).getPropertyValue(g).trim() : M2_NONE;
}
function m2Km(a, b){
  const r = Math.PI / 180, x = (b[1] - a[1]) * r * Math.cos((a[0] + b[0]) / 2 * r), y = (b[0] - a[0]) * r;
  return 6371 * Math.hypot(x, y);
}

/* Centre of a polygon's bounding box: plots and blocks are small, so this sits inside them. */
function m2Centre(geom){
  let w = 180, s = 90, e = -180, n = -90;
  const walk = c => typeof c[0] === "number" ? (w = Math.min(w, c[0]), e = Math.max(e, c[0]), s = Math.min(s, c[1]), n = Math.max(n, c[1])) : c.forEach(walk);
  walk(geom.coordinates);
  return [(s + n) / 2, (w + e) / 2];
}

/* Season status colours for the dark map ("This season" layer). */
/* 12 Dec: worst first, and at risk is red as in the list (it was the old palette's purple). */
const M2_SEASON = {"Falling behind":["#F0563A", 6.5], "No planting flood yet":["#D6D6DC", 5], "Watch":["#E7B95F", 5], "On track":["#7FB98F", 3.5]};
/* a plot in the Monitor takes its block's status: the season is read per block */
function plotStatus(box){
  const row = state.portfolio.plots.find(x => x.plot === box), s = row && hasLoan(row) && seasonOf(box);
  return s ? esc(statusName(s.status)) : "no loan";
}

/* The Portfolio's map (2026-11-06): built into any element and kept alive while the lender moves between cases.
 * Returns a small controller: restyle after the decline rule changes, select a block, light one up from the list. */
function buildMap2D(el){
  const D = m3.data, P = state.portfolio, n = P.n_scored;
  const byName = Object.fromEntries(P.plots.map(p => [p.plot, p]));
  const map = L.map(el, {preferCanvas:true, zoomSnap:.25, minZoom:8, maxZoom:16, attributionControl:true, scrollWheelZoom:false, zoomControl:false});
  L.control.zoom({position:"bottomright"}).addTo(map);
  map.attributionControl.setPrefix(false).addAttribution("State outline: Natural Earth");
  /* The map spans the page, so plain scrolling scrolls the page; Ctrl/⌘ + scroll (or a pinch) zooms. */
  el.addEventListener("wheel", e => (e.ctrlKey || e.metaKey) ? map.scrollWheelZoom.enable() : map.scrollWheelZoom.disable(), {capture:true});
  if (m2.outline) L.geoJSON(m2.outline, {interactive:false, style:{color:"#38383F", weight:1, fillColor:"#19191D", fillOpacity:1}}).addTo(map);

  const byBlock = {};
  D.plots.features.forEach(f => (byBlock[f.properties.box] = byBlock[f.properties.box] || []).push(f));
  const edges = L.layerGroup().addTo(map), spokes = L.layerGroup(), plotDots = L.layerGroup(), blockDots = L.layerGroup().addTo(map), ring = L.layerGroup().addTo(map);
  const items = [], at = {};
  const edgeStyle = {color:"#A8A8B2", weight:.8, opacity:.45, interactive:false};
  const pick = name => { if (canOpenCase(name)) location.hash = "#/field/" + name; };

  const nodeStyle = bp => {
    const row = byName[bp.plot];
    if (monitoring()){       /* Monitor: approved loans by this season's status; no loan, a faint ring */
      const st = row && hasLoan(row) && seasonOf(bp.plot), s = st && M2_SEASON[st.status];
      return s ? {radius:s[1], fillColor:s[0], fillOpacity:1, color:"#111114", weight:1, opacity:1}
        : {radius:3, color:"#5C5C66", weight:1, fillOpacity:0, opacity:.7};
    }
    const declined = row && decisionFor(row) === "decline", g = m2Group(bp.rank, n);
    return g == null ? {radius:4.5, fillColor:M2_HELD, fillOpacity:1, color:"#111114", weight:1, opacity:1}
      : {radius:M2_RADIUS[g] + (declined ? 1 : 0), fillColor:m2Colour(bp.rank, n), fillOpacity:1,
         color: declined ? "#FFFFFF" : "#111114", weight: declined ? 2 : 1, opacity:1};
  };

  const dotColour = f => {
    if (!monitoring()) return m2Colour(f.properties.rank, D.n_scored_plots);
    const box = f.properties.box, st = byName[box] && hasLoan(byName[box]) && seasonOf(box), s = st && M2_SEASON[st.status];
    return s ? s[0] : M2_NONE;
  };
  D.blocks.features.forEach(b => {
    const bp = b.properties, c = m2Centre(b.geometry);
    const it = {block:bp.plot, bp, c, edges:[], dots:[], spokes:[]};
    (byBlock[bp.plot] || []).forEach(f => {
      const pc = m2Centre(f.geometry);
      it.spokes.push(L.polyline([c, pc], {...edgeStyle, opacity:.5}).addTo(spokes));
      const dot = L.circleMarker(pc, {radius:3, stroke:false, fillColor:dotColour(f), fillOpacity:.95}).addTo(plotDots);
      dot.bindTooltip(() => plotTip(f.properties), {sticky:true});
      dot.on("click", () => pick(bp.plot));
      dot._f = f; it.dots.push(dot);
    });
    it.base = nodeStyle(bp);
    it.node = L.circleMarker(c, it.base).addTo(blockDots);
    it.node.bindTooltip(() => monitoring() ? seasonTip(bp.plot) : blockTip(bp), {sticky:true});
    it.node.on("click", () => pick(bp.plot));
    it.node.on("mouseover", () => m2Focus(items, it));
    it.node.on("mouseout", () => m2Focus(items, null));
    items.push(it); at[bp.plot] = it;
  });

  /* Each block joins its nearest blocks: the web shows where risky blocks sit together. */
  const seen = new Set();
  items.forEach(a => {
    items.map(b => [b, m2Km(a.c, b.c)]).filter(([b, d]) => b !== a && d <= M2_NEAR_KM)
      .sort((x, y) => x[1] - y[1]).slice(0, M2_NEIGHBOURS).forEach(([b]) => {
        const key = [a.block, b.block].sort().join("|");
        if (seen.has(key)) return;
        seen.add(key);
        const l = L.polyline([a.c, b.c], edgeStyle).addTo(edges);
        a.edges.push(l); b.edges.push(l);
      });
  });

  const showPlots = () => {
    const on = map.getZoom() >= M2_PLOTS_FROM_ZOOM;
    [spokes, plotDots].forEach(layer => on ? layer.addTo(map) : layer.remove());
    blockDots.eachLayer(l => l.bringToFront());
    ring.eachLayer(l => l.bringToFront());
  };
  map.on("zoomend", showPlots);
  const all = L.latLngBounds(items.map(it => it.c));
  const fit = () => map.fitBounds(all, {padding:[24, 24]});
  fit();
  showPlots();
  map.setMaxBounds(all.pad(2));
  let naDraw = null;   /* 10 Dec: new applicants */
  if (typeof naAdd2D === "function") naAdd2D(map, () => selected).then(f => { naDraw = f; });

  let selected = null;
  return {
    kind:"2d", map,
    fit: () => selected && at[selected] ? map.flyTo(at[selected].c, Math.max(map.getZoom(), 12.5), {duration:.6}) : fit(),
    restyle(){
      syncBlockRanks(D);
      items.forEach(it => { it.base = nodeStyle(it.bp); it.node.setStyle(it.base); it.dots.forEach(d => d.setStyle({fillColor:dotColour(d._f)})); });
      if (naDraw) naDraw();   /* 10 Dec */
    },
    select(name){
      const a = !at[name] && typeof newApps !== "undefined" && newApps.data[name], p = a && (a.block || a.pin);
      selected = name && (at[name] || (p && p.lat != null)) ? name : null;
      ring.clearLayers();
      if (naDraw) naDraw();
      if (!selected){ fit(); return; }
      const c = at[selected] ? at[selected].c : [p.lat, p.lon];
      L.circleMarker(c, {radius:20, color:"#E8E8EC", weight:1, opacity:.45, fill:false, interactive:false}).addTo(ring);
      L.circleMarker(c, {radius:13, color:"#FFFFFF", weight:2.5, fill:false, interactive:false}).addTo(ring);
      if (at[selected]) at[selected].node.bringToFront();
      map.flyTo(c, 15, {duration:.8});   /* 10 Dec: close in on the case's block */
    },
    focus(name){ m2Focus(items, name ? at[name] : null); },
    resize(){ map.invalidateSize({pan:false}); },
    destroy(){ map.remove(); },
  };
}
const seasonTip = name => {
  const row = state.portfolio.plots.find(x => x.plot === name), p = seasonOf(name);
  if (!row || !hasLoan(row)) return `${whoTip(name)}<br>No loan (${decisionFor(row) === "decline" ? "declined" : "held back"})`;
  const R = wRank(name);
  return p ? `${whoTip(name)}<br>${esc(statusName(p.status))}${R.pr ? `, rank ${R.pr} of ${watchRanks().n}${R.mv ? ` (${R.mv > 0 ? "+" : "−"}${Math.abs(R.mv)})` : ""}` : ""}` : whoTip(name);
};

/* Hovering a block lights its links and plots and dims the rest, as a graph view does. */
function m2Focus(items, on){
  const lit = new Set(on ? [on, ...on.edges.flatMap(l => items.filter(it => it !== on && it.edges.includes(l)))] : items);
  items.forEach(it => {
    const near = lit.has(it);
    it.node.setStyle(near ? {fillOpacity:it.base.fillOpacity, opacity:it.base.opacity} : {fillOpacity:it.base.fillOpacity && .15, opacity:.15});
    it.dots.forEach(d => d.setStyle({fillOpacity: !on || it === on ? .95 : .12}));
    it.spokes.forEach(l => l.setStyle(!on ? {opacity:.5, color:"#A8A8B2"} : it === on ? {opacity:.95, color:"#E8E8EC"} : {opacity:.05}));
  });
  items.forEach(it => it.edges.forEach(l => l.setStyle(!on ? {opacity:.45, color:"#A8A8B2", weight:.8}
    : on.edges.includes(l) ? {opacity:.95, color:"#E8E8EC", weight:1.2} : {opacity:.06})));
  if (on) on.node.bringToFront();
}
