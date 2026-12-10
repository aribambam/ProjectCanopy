/* 10 Dec: new applicants on the portfolio map. They live in the officer records (canopy.db), not in the
 * research book the map is built from, so they are drawn here as their own layer: a white dashed square for the 250 m
 * block that was scored (or around their GPS pin, if not scored yet) and their saved fields in green, the same marks
 * as on their own page. They are never ranked into the 584; the square is filled with the colour of the rank they
 * WOULD take (their score against the book, as their page decides), flat and dashed, so it never reads as a book block. */
const naMap = {fields:{}, at:0};

const naLabel = a => namesOn() ? a.short || a.name : a.farmer_id || a.id;
function naSquare(lat, lon){   /* 250 m square centred on a point, as the server builds a block */
  const dl = 125 / 111320, dn = 125 / (111320 * Math.cos(lat * Math.PI / 180));
  return {type:"Polygon", coordinates:[[[lon - dn, lat - dl], [lon + dn, lat - dl], [lon + dn, lat + dl], [lon - dn, lat + dl], [lon - dn, lat - dl]]]};
}
function naCentre(a){ const p = a && (a.block || a.pin); return p && p.lat != null ? p : null; }

/* blocks now; each applicant's fields fetched once (a few small requests), then kept */
async function naMapData(){
  const apps = Object.values((typeof newApps !== "undefined" && newApps.data) || {}).filter(naCentre);
  await Promise.all(apps.filter(a => !(a.id in naMap.fields)).map(async a => {
    try { const r = await getJSON(`/api/plots/${encodeURIComponent(a.id)}/outlines`);
      naMap.fields[a.id] = (r.fields || []).filter(f => f.status === "current" && f.geometry); }
    catch(e){ naMap.fields[a.id] = []; }
  }));
  const props = a => { const w = naWould(a); return {id:a.id, label:naLabel(a), scored:!!a.block, rank:w ? w.rank : null, n:w ? w.n : null, d:w ? w.d : null, ...naColours(a.block ? w || {rank:null} : null)}; };
  return {
    blocks:{type:"FeatureCollection", features:apps.map(a => { const c = naCentre(a); return {type:"Feature", geometry:naSquare(c.lat, c.lon), properties:props(a)}; })},
    fields:{type:"FeatureCollection", features:apps.flatMap(a => (naMap.fields[a.id] || []).map(f => ({type:"Feature", geometry:f.geometry, properties:props(a)})))},
  };
}
/* the rank they would take among the book's scored blocks, phone push included when Phone is on (naDecision) */
function naWould(a){
  if (!a.block || typeof naDecision !== "function") return null;
  try { return naDecision({block:{score:{p_distress:a.block.p_distress, route_reasons:a.block.route_reasons}},
                           phone_data:a.phone_answers ? {answers:a.phone_answers} : null}); }
  catch(e){ return null; }
}
function naColours(w){
  if (!w) return {c3:"#8E8E96", c2:"#8E8E96"};   /* not scored yet: plain grey */
  if (w.rank == null) return {c3:M2_HELD, c2:M2_HELD};   /* held back */
  const n = w.n || state.portfolio.n_scored, css = getComputedStyle(document.documentElement);
  const g3 = typeof RISK_GROUPS !== "undefined" && RISK_GROUPS.find(([cut]) => w.rank / n <= cut);
  return {c3:g3 ? css.getPropertyValue(g3[1]).trim() : M2_HELD, c2:m2Colour(w.rank, n)};
}
const naTip = p => `<b>${esc(p.label)}</b><br>New applicant${!p.scored ? ", not scored yet"
  : p.rank ? `<br>Would rank ${p.rank} of ${p.n}${typeof band === "function" ? `, ${band(p.rank, p.n).t}` : ""}<br>${p.d === "decline" ? "Decline" : "Approve"}` : "<br>Held back"}`;

/* 3D: flat marks draped on the terrain, above the columns' colours */
async function naAdd3D(map, getSel){
  const d = await naMapData();
  if (!map.getStyle || !map.getStyle()) return;
  map.addSource("na-blocks", {type:"geojson", data:d.blocks});
  map.addSource("na-fields", {type:"geojson", data:d.fields});
  map.addLayer({id:"na-blocks-fill", type:"fill", source:"na-blocks", paint:{"fill-color":["get", "c3"], "fill-opacity":.62}});
  map.addLayer({id:"na-fields-fill", type:"fill", source:"na-fields", paint:{"fill-color":"#7FB98F", "fill-opacity":.28}});
  map.addLayer({id:"na-fields-line", type:"line", source:"na-fields", paint:{"line-color":"#7FB98F", "line-width":2}});
  map.addLayer({id:"na-blocks-line", type:"line", source:"na-blocks", paint:{"line-color":"#FFFFFF", "line-dasharray":[2, 2], "line-width":1.6}});
  naSel3D(map, getSel());
  const tip = new maplibregl.Popup({closeButton:false, closeOnClick:false, offset:8, className:"m3-tip"});
  map.on("mousemove", "na-blocks-fill", e => { map.getCanvas().style.cursor = "pointer"; tip.setLngLat(e.lngLat).setHTML(naTip(e.features[0].properties)).addTo(map); });
  map.on("mouseleave", "na-blocks-fill", () => { map.getCanvas().style.cursor = ""; tip.remove(); });
  map.on("click", "na-blocks-fill", e => { location.hash = "#/new/" + encodeURIComponent(e.features[0].properties.id); });
}
function naSel3D(map, sel){
  if (!map.getLayer || !map.getLayer("na-blocks-line")) return;
  map.setPaintProperty("na-blocks-line", "line-width", ["case", ["==", ["get", "id"], sel || ""], 3, 1.6]);
}
/* an applicant added or scored since the map was built: redraw the layer's data */
async function naRefresh3D(map){
  if (!map.getSource || !map.getSource("na-blocks")) return;
  const d = await naMapData();
  map.getSource("na-blocks").setData(d.blocks); map.getSource("na-fields").setData(d.fields);
}

/* 2D: a white dashed square at every zoom (it reads as a small box from afar) and the fields once zoomed in */
async function naAdd2D(map, getSel){
  const group = L.layerGroup().addTo(map);
  const draw = async () => {   /* re-reads the ranks, so a new decline rule or the Phone switch recolours the squares */
    const d = await naMapData();
    group.clearLayers();
    const sel = getSel();
    L.geoJSON(d.blocks, {style:f => ({color:"#FFFFFF", weight:f.properties.id === sel ? 3 : 1.6, dashArray:"4 4", fillColor:f.properties.c2, fillOpacity:.7}),
      onEachFeature:(f, l) => { l.bindTooltip(naTip(f.properties), {direction:"top"}); l.on("click", () => { location.hash = "#/new/" + encodeURIComponent(f.properties.id); }); }}).addTo(group);
    L.geoJSON(d.fields, {interactive:false, style:{color:"#7FB98F", weight:2, fillOpacity:.25}}).addTo(group);
  };
  await draw();
  return draw;
}
