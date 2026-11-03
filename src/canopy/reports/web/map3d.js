/* "3D map": the scored blocks and plots as columns on satellite imagery and open terrain,
 * confined to the rice area. MapLibre GL (BSD-3) is loaded only when this tab opens. */

const ML_BASE = "vendor/maplibre-gl";   /* 5.24.0, bundled so it works without the internet */
const VIEW = {center:[100.36, 6.15], zoom:10.3, pitch:50, bearing:-15};
const m3 = {data:null, map:null, layer:"blocks"};

/* Height follows the same five rank groups as the colours, because ranks are bands, not a precise order. */
const RISK_GROUPS = [[.05, "--r5", 1], [.2, "--r4", .55], [.5, "--r3", .3], [.8, "--r2", .15], [1, "--r1", .07]];
const MAX_HEIGHT = {blocks:1400, plots:70};
const PLOTS_FROM_ZOOM = 13;   /* closer than this, plot outlines are big enough to read */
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

/* Colour and height per feature, from its rank among scored blocks or plots. */
function styled(fc, kind, n){
  const css = getComputedStyle(document.documentElement);
  return {...fc, features: fc.features.map(f => {
    const q = f.properties.rank != null ? f.properties.rank / n : null;
    const g = q == null ? null : RISK_GROUPS.find(([cut]) => q <= cut);
    return {...f, properties:{...f.properties,
      c: g ? css.getPropertyValue(g[1]).trim() : "#c9ced0",
      h: (g ? g[2] : .03) * MAX_HEIGHT[kind]}};
  })};
}

const blockTip = p => {
  if (p.rank == null) return `<b>${esc(p.plot)}</b><br>Held back`;
  const d = {approve:"Approve", decline:"Decline"}[decisionFor(state.portfolio.plots.find(x => x.plot === p.plot))];
  return `<b>${esc(p.plot)}</b><br>Rank ${p.rank} of ${state.portfolio.n_scored} · ${band(p.rank, state.portfolio.n_scored).t}<br>${d}`;
};
const plotTip = p => p.rank == null
  ? `<b>Plot in ${esc(p.box)}</b><br>No score<br>${fmt(p.ha, 2)} ha`
  : `<b>Plot in ${esc(p.box)}</b><br>Rank ${p.rank} of ${m3.data.n_scored_plots} plots<br>${fmt(p.ha, 2)} ha`;

function setLayer(which){
  m3.layer = which;
  document.querySelectorAll("[data-layer]").forEach(b => b.setAttribute("aria-pressed", String(b.dataset.layer === which)));
  if (!m3.map || !m3.map.style || !m3.map.getLayer("blocks")) return;
  m3.map.setLayoutProperty("blocks", "visibility", which === "blocks" ? "visible" : "none");
  m3.map.setLayoutProperty("plots", "visibility", which === "plots" ? "visible" : "none");
}

/* A browser can drop the 3D graphics at any time. Without this the map is just a black box. */
function showDrawProblem(show){
  document.getElementById("m3-problem").hidden = !show;
}

/* One drop can recover by itself. Repeated drops never do, so stop the map and leave the message up. */
function watchGraphics(map){
  let drops = 0;
  map.on("webglcontextrestored", () => { if (drops < MAX_DROPS) showDrawProblem(false); });
  map.on("webglcontextlost", () => {
    showDrawProblem(true);
    if (++drops !== MAX_DROPS) return;
    m3.map = null;
    maps = maps.filter(x => x !== map);
    setTimeout(() => { try { map.remove(); } catch (e) { /* its graphics are already gone */ } });
  });
}

async function renderMap3D(){
  $app.innerHTML = `<p class="loading">Loading the 3D map…</p>`;
  await loadMapLibre();
  if (!m3.data) m3.data = await getJSON("/api/map3d");
  const D = m3.data;
  $app.innerHTML = `
    <section class="card map3d-card">
      <div class="filters">
        <div class="seg" role="group" aria-label="What to show">
          <button type="button" class="segb" data-layer="blocks">Blocks</button>
          <button type="button" class="segb" data-layer="plots">Plots</button>
        </div>
        <button type="button" class="btn" id="m3-reset">Reset view</button>
      </div>
      <div class="map3d-wrap">
        <div id="map3d" class="map3d" role="application" aria-label="3D map of rice blocks. The Portfolio table lists the same blocks."></div>
        <div id="m3-problem" class="map3d-problem" role="alert" hidden>
          <b>The 3D map can't draw in this browser</b>
          <p>Its graphics stopped working. Try restarting the browser, or open this page in Chrome.</p>
          <div><button type="button" class="btn" id="m3-retry">Try again</button> <a class="btn" href="#/">See the Portfolio</a></div>
        </div>
      </div>
      <div class="legend">
        <span><span class="ramp"><b style="background:var(--r1)"></b><b style="background:var(--r2)"></b><b style="background:var(--r3)"></b><b style="background:var(--r4)"></b><b style="background:var(--r5)"></b></span>lower → higher risk rank</span>
        <span>Height shows risk, not real height</span>
        <span><i style="background:#c9ced0"></i>held back or no score</span>
      </div>
      <p class="note">Drag to move, right-drag to tilt, scroll to zoom. Click a block or plot for its case file.</p>
    </section>`;

  document.getElementById("m3-retry").addEventListener("click", route);

  let map;
  try {
    map = new maplibregl.Map({
      container:"map3d", ...VIEW, maxPitch:75, minZoom:9.2, maxZoom:17.5,
      maxBounds:[[D.bounds[0], D.bounds[1]], [D.bounds[2], D.bounds[3]]],
      attributionControl:{compact:true},
      style:{version:8,
        sources:{
          imagery:{type:"raster", tiles:[TILE_URL], tileSize:256, maxzoom:18, attribution:"Imagery © Esri, Maxar, Earthstar Geographics"},
          dem:{type:"raster-dem", tiles:["https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png"], tileSize:256, maxzoom:13, encoding:"terrarium", attribution:"Terrain: Terrain Tiles on AWS (Mapzen)"},
        },
        layers:[{id:"imagery", type:"raster", source:"imagery"}],
        terrain:{source:"dem", exaggeration:1.5},
        sky:{"sky-color":"#bcd6e6", "horizon-color":"#e8eef0", "fog-color":"#e8eef0", "sky-horizon-blend":.6, "horizon-fog-blend":.6, "fog-ground-blend":.9},
      },
    });
  } catch (e) {
    m3.map = null;
    showDrawProblem(true);
    return;
  }
  m3.map = map;
  maps.push(map);
  watchGraphics(map);
  map.addControl(new maplibregl.NavigationControl({visualizePitch:true}), "top-right");

  map.on("load", () => {
    map.addSource("outside", {type:"geojson", data:D.outside});
    map.addLayer({id:"outside", type:"fill", source:"outside", paint:{"fill-color":"#0e1613", "fill-opacity":.68}});
    map.addSource("blocks", {type:"geojson", data:styled(D.blocks, "blocks", state.portfolio.n_scored)});
    map.addSource("plots", {type:"geojson", data:styled(D.plots, "plots", D.n_scored_plots)});
    const column = id => ({id, type:"fill-extrusion", source:id, paint:{
      "fill-extrusion-color":["get", "c"], "fill-extrusion-height":["get", "h"], "fill-extrusion-opacity":.92}});
    map.addLayer(column("blocks"));
    map.addLayer(column("plots"));
    setLayer(m3.layer);

    const tip = new maplibregl.Popup({closeButton:false, closeOnClick:false, offset:8, className:"m3-tip"});
    [["blocks", blockTip, p => p.plot], ["plots", plotTip, p => p.box]].forEach(([id, text, target]) => {
      map.on("mousemove", id, e => {
        map.getCanvas().style.cursor = "pointer";
        tip.setLngLat(e.lngLat).setHTML(text(e.features[0].properties)).addTo(map);
      });
      map.on("mouseleave", id, () => { map.getCanvas().style.cursor = ""; tip.remove(); });
      map.on("click", id, e => { location.hash = "#/field/" + target(e.features[0].properties); });
    });
  });

  /* Zooming past the line switches the view once, so a button press still holds until the next crossing. */
  let close = map.getZoom() >= PLOTS_FROM_ZOOM;
  map.on("zoom", () => {
    const now = map.getZoom() >= PLOTS_FROM_ZOOM;
    if (now !== close) { close = now; setLayer(now ? "plots" : "blocks"); }
  });

  document.querySelectorAll("[data-layer]").forEach(b => b.addEventListener("click", () => setLayer(b.dataset.layer)));
  setLayer(m3.layer);
  document.getElementById("m3-reset").addEventListener("click", () => { if (m3.map) m3.map.easeTo({...VIEW, duration:900}); });
}
