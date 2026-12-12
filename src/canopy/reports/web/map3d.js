/* The Portfolio map, 3D view: the scored blocks and plots as columns on satellite imagery and open terrain,
 * confined to the rice area. MapLibre GL (BSD-3) is loaded only when the 3D view is first chosen. */

const ML_BASE = "vendor/maplibre-gl";   /* 5.24.0, bundled so it works without the internet */
const VIEW = {center:[100.36, 6.15], zoom:10.3, pitch:50, bearing:-15};
const m3 = {data:null, map:null, layer:"blocks"};

/* Height follows the same five rank groups as the colours, because ranks are bands, not a precise order. */
const RISK_GROUPS = [[.05, "--r5", 1], [.2, "--r4", .55], [.5, "--r3", .3], [.8, "--r2", .15], [1, "--r1", .07]];
const MAX_HEIGHT = {blocks:1400, plots:70};
const PLOTS_FROM_ZOOM = 13;
const CASE_ZOOM = 15.2;   /* 10 Dec: the case's block and its neighbours fill the map */   /* closer than this, plot outlines are big enough to read */
const MAX_DROPS = 3;

function loadMapLibre(){
  if (window.maplibregl) return Promise.resolve();
  const css = document.createElement("link");
  css.rel = "stylesheet"; css.href = ML_BASE + ".css";
  document.head.appendChild(css);
  return new Promise((ok, no) => {
    const s = document.createElement("script");
    s.src = ML_BASE + ".js"; s.onload = ok;
    s.onerror = () => no(new Error("the 3D map library did not load; this tab needs an internet connection"));
    document.head.appendChild(s);
  });
}

/* Block ranks follow the Portfolio (with or without phone answers), not the satellite-only rank in /api/map3d. */
function syncBlockRanks(D){
  const by = Object.fromEntries(state.portfolio.plots.map(p => [p.plot, p.route === "auto" ? p.risk_rank : null]));
  D.blocks.features.forEach(f => f.properties.rank = by[f.properties.plot] ?? null);
}

/* Colour and height per feature, from its rank among scored blocks or plots. */
function styled(fc, kind, n){
  const css = getComputedStyle(document.documentElement);
  return {...fc, features: fc.features.map(f => {
    const q = f.properties.rank != null ? f.properties.rank / n : null;
    const g = q == null ? null : RISK_GROUPS.find(([cut]) => q <= cut);
    return {...f, properties:{...f.properties,
      c: g ? css.getPropertyValue(g[1]).trim() : M2_HELD,   /* held back: the same amber as the 2D map */
      h: (g ? g[2] : .03) * MAX_HEIGHT[kind]}};
  })};
}

/* Monitor: blocks with a loan coloured by this season's status, raised by its risk; the rest flat and grey. */
const SEASON_HEIGHT = {"Falling behind":1, "No planting flood yet":.55, "Watch":.3, "On track":.07};
function styledSeason(fc, kind = "blocks"){
  const rows = Object.fromEntries(state.portfolio.plots.map(p => [p.plot, p]));
  return {...fc, features: fc.features.map(f => {
    const name = f.properties[kind === "plots" ? "box" : "plot"], row = rows[name], s = row && hasLoan(row) && seasonOf(name), k = s && M2_SEASON[s.status];
    return {...f, properties:{...f.properties, c: k ? k[0] : "#5C5C66",
      h: (k ? SEASON_HEIGHT[s.status] : .02) * MAX_HEIGHT[kind]}};
  })};
}
/* 12 Dec: the season is read per block, so in the Monitor a plot takes its block's status. Before, the plots kept
 * their approval-rank reds there, which the Monitor's key doesn't describe. */
const plotData = D => monitoring() ? styledSeason(D.plots, "plots") : styled(D.plots, "plots", D.n_scored_plots);
const blockData = D => monitoring() ? styledSeason(D.blocks) : styled(D.blocks, "blocks", state.portfolio.n_scored);

const blockTip = p => {
  if (p.rank == null) return `${whoTip(p.plot)}<br>Held back`;
  const d = {approve:"Approve", decline:"Decline"}[decisionFor(state.portfolio.plots.find(x => x.plot === p.plot))];
  return `${whoTip(p.plot)}<br>Rank ${p.rank} of ${state.portfolio.n_scored}, ${band(p.rank, state.portfolio.n_scored).t}<br>${d}`;
};
/* A field by its farmer's name (2026-11-22); the saved online copy from before then has no field id. */
const plotTip = p => monitoring() ? `<b>${esc(p.field ? outlineName(p.field) : `Field in ${p.box}`)}</b><br>${fmt(p.ha, 2)} ha<br>Block: ${plotStatus(p.box)}`
  : `<b>${esc(p.field ? outlineName(p.field) : `Field in ${p.box}`)}</b><br>${p.rank == null ? "No score"
  : `Rank ${p.rank} of ${m3.data.n_scored_plots} fields`}<br>${fmt(p.ha, 2)} ha`;

function setLayer(which){
  m3.layer = which;
  wbLegend();   /* 12 Dec: the key says what the plots' colours are */
  document.querySelectorAll("[data-layer]").forEach(b => b.setAttribute("aria-pressed", String(b.dataset.layer === which)));
  if (!m3.map || !m3.map.style || !m3.map.getLayer("blocks")) return;
  m3.map.setLayoutProperty("blocks", "visibility", which === "blocks" ? "visible" : "none");
  m3.map.setLayoutProperty("plots", "visibility", which === "plots" ? "visible" : "none");
}

/* A browser can drop the 3D graphics at any time. Without this the map is just a black box. */
/* noGL: the browser has no WebGL at all (graphics acceleration off), as against graphics that stopped working */
function showDrawProblem(show, noGL){
  const el = document.getElementById("m3-problem");
  if (!el) return;
  el.hidden = !show;
  const p = el.querySelector("p");
  if (p && show) p.textContent = noGL ? "This browser has graphics acceleration turned off, so it can't draw in 3D. Use the 2D map."
    : "Its graphics stopped working. Try again, or restart the browser.";
}

/* One drop can recover by itself. Repeated drops never do, so stop the map and leave the message up. */
function watchGraphics(map){
  let drops = 0;
  map.on("webglcontextrestored", () => { if (drops < MAX_DROPS) showDrawProblem(false); });
  map.on("webglcontextlost", () => {
    showDrawProblem(true);
    if (++drops !== MAX_DROPS) return;
    m3.map = null;
    setTimeout(() => { try { map.remove(); } catch (e) { /* its graphics are already gone */ } });
  });
}

/* The Portfolio map, 3D view (2026-11-06): built into any element, with the same controller as the 2D view. */
function buildMap3D(el){
  const D = m3.data;
  let map;
  try {
    map = new maplibregl.Map({
      container:el, ...VIEW, maxPitch:75, minZoom:9.2, maxZoom:17.5, cooperativeGestures:true,
      maxBounds:[[D.bounds[0], D.bounds[1]], [D.bounds[2], D.bounds[3]]],
      attributionControl:{compact:false},   /* one plain line, styled like the Leaflet maps (app.css) */
      style:{version:8,
        sources:{
          imagery:{type:"raster", tiles:[TILE_URL], tileSize:256, maxzoom:18, attribution:TILE_ATTR},
          dem:{type:"raster-dem", tiles:["https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png"], tileSize:256, maxzoom:13, encoding:"terrarium", attribution:"Terrain: Terrain Tiles on AWS (Mapzen)"},
        },
        layers:[{id:"imagery", type:"raster", source:"imagery"}],
        terrain:{source:"dem", exaggeration:1.5},
        sky:{"sky-color":"#bcd6e6", "horizon-color":"#e8eef0", "fog-color":"#e8eef0", "sky-horizon-blend":.6, "horizon-fog-blend":.6, "fog-ground-blend":.9},
      },
    });
  } catch (e) {
    m3.map = null;
    showDrawProblem(true, true);
    return null;
  }
  m3.map = map;
  watchGraphics(map);
  map.addControl(new maplibregl.NavigationControl({visualizePitch:true}), "bottom-right");

  let selected = null;
  const colour = () => selected ? ["case", ["==", ["get", "plot"], selected], "#FFFFFF", ["get", "c"]] : ["get", "c"];
  const ready = () => map.style && map.getLayer && map.getLayer("blocks");
  /* the blocks go on once the style is in, not after every imagery and terrain tile (pre-UAT 25 Nov: an empty overview) */
  map.once("style.load", () => {
    map.addSource("outside", {type:"geojson", data:D.outside});
    map.addLayer({id:"outside", type:"fill", source:"outside", paint:{"fill-color":"#111114", "fill-opacity":.68}});
    map.addSource("blocks", {type:"geojson", data:blockData(D)});
    map.addSource("plots", {type:"geojson", data:plotData(D)});
    const column = id => ({id, type:"fill-extrusion", source:id, paint:{
      "fill-extrusion-color":["get", "c"], "fill-extrusion-height":["get", "h"], "fill-extrusion-opacity":.92}});
    map.addLayer(column("blocks"));
    map.addLayer(column("plots"));
    map.setPaintProperty("blocks", "fill-extrusion-color", colour());
    setLayer(m3.layer);
    if (typeof naAdd3D === "function") naAdd3D(map, () => selected);   /* 10 Dec: new applicants */

    const tip = new maplibregl.Popup({closeButton:false, closeOnClick:false, offset:8, className:"m3-tip"});
    [["blocks", blockTip, p => p.plot], ["plots", plotTip, p => p.box]].forEach(([id, text, target]) => {
      map.on("mousemove", id, e => {
        map.getCanvas().style.cursor = "pointer";
        const pr = e.features[0].properties;
        tip.setLngLat(e.lngLat).setHTML(id === "blocks" && monitoring() ? seasonTip(pr.plot) : text(pr)).addTo(map);
      });
      map.on("mouseleave", id, () => { map.getCanvas().style.cursor = ""; tip.remove(); });
      map.on("click", id, e => { const t = target(e.features[0].properties); if (canOpenCase(t)) location.hash = "#/field/" + t; });
    });
  });

  /* Zooming past the line switches the view once, so a button press still holds until the next crossing. */
  let close = map.getZoom() >= PLOTS_FROM_ZOOM;
  map.on("zoom", () => {
    const now = map.getZoom() >= PLOTS_FROM_ZOOM;
    if (now !== close) { close = now; setLayer(now ? "plots" : "blocks"); }
  });
  const centre = name => {
    const f = D.blocks.features.find(b => b.properties.plot === name);
    if (!f){ const a = typeof newApps !== "undefined" && newApps.data[name], p = a && (a.block || a.pin);
      return p && p.lat != null ? [p.lon, p.lat] : null; }
    const c = m2Centre(f.geometry);
    return [c[1], c[0]];
  };
  return {
    kind:"3d", map,
    fit: () => selected && centre(selected) ? map.flyTo({center:centre(selected), zoom:13.2, pitch:55, duration:900}) : map.easeTo({...VIEW, duration:900}),
    restyle(){
      syncBlockRanks(D);
      if (ready()){ map.getSource("blocks").setData(blockData(D)); map.getSource("plots").setData(plotData(D)); }
      if (typeof naRefresh3D === "function") naRefresh3D(map);   /* 10 Dec: applicants' would-be ranks follow the rule */
    },
    select(name){
      selected = name && centre(name) ? name : null;
      const apply = () => { map.setPaintProperty("blocks", "fill-extrusion-color", colour()); if (typeof naSel3D === "function") naSel3D(map, selected); };
      if (name && isNewId(name) && typeof naMap !== "undefined" && !(name in naMap.fields)) naRefresh3D(map);   /* added since the map was built */
      ready() ? apply() : map.once("load", apply);
      if (selected) map.flyTo({center:centre(selected), zoom:CASE_ZOOM, pitch:58, duration:1100, essential:true});   /* 10 Dec: close in on the case's block */
      else map.easeTo({...VIEW, duration:900});
    },
    focus(){},
    resize(){ map.resize(); },
    destroy(){ m3.map = null; try { map.remove(); } catch (e) { /* graphics already gone */ } },
  };
}
