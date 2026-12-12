/* New applicants (2026-11-22): a farmer who is not among the 584 (canopy.reports.new_applicants).
 * #/new: the officer enters who they are (name, age, phone number, address, and where they farm: a village or a GPS pin).
 * #/new/<id>: their page, in three steps. 1 Land: the officer saves their fields on the plot check (the same tools
 * as a case). 2 Phone record: a filled-in phone sheet, or a simulated one for testing. 3 Score: the 250 m block
 * around their largest field, scored by the same model as the 584, the phone push on top (phone.js, the same
 * arithmetic as a case), and where that would fall among the 584 under the current decline policy.
 * The 584 do not move: a new applicant is kept out of the Portfolio's counts, ranks and figures.
 * Names, ages and phone numbers never feed the score and are not sent to the second opinion.
 * Not in the saved online copy (no server). */

const naApi = {
  get: id => getJSON(`/api/applicants/${encodeURIComponent(id)}`),
  create(body){ return this.send("POST", "/api/applicants", body); },
  async send(method, url, body){
    const r = await fetch(url, {method, headers: {"Content-Type": "application/json"}, body: body ? JSON.stringify(body) : undefined});
    const j = await r.json().catch(() => ({}));
    if (!r.ok && j.detail && j.detail.duplicate){ const e = new Error(j.detail.duplicate); e.duplicate = true; throw e; }
    if (!r.ok) throw new Error(typeof j.detail === "string" ? j.detail : r.status >= 500 ? "Something went wrong on the server. Try again; if it keeps failing, note what you did for support." : `Error ${r.status}`);
    return j;
  },
  edit(id, body){ return this.send("PATCH", `/api/applicants/${encodeURIComponent(id)}`, body); },
  withdraw(id, who, why){ return this.send("DELETE", `/api/applicants/${encodeURIComponent(id)}?author=${encodeURIComponent(who)}&reason=${encodeURIComponent(why || "")}`); },
  phone: (id, body) => postJSON(`/api/applicants/${encodeURIComponent(id)}/phone`, body),
  simulate: (id, author) => postJSON(`/api/applicants/${encodeURIComponent(id)}/phone/simulate`, {author}),
  score: (id, author) => postJSON(`/api/applicants/${encodeURIComponent(id)}/score`, {author}),
};
const canAddApplicant = () => !window.CANOPY_STATIC && !monitoring() && !isAdmin();
const NEW_TAG = `<span class="off-tag new-tag">New</span>`;

/* ---------- where the applicant would fall among the 584 ---------- */
/* The same rule as a case: satellite log-odds plus the phone push, ranked among the scored blocks as they stand
 * (risk_rank, phone setting and decline policy as the Portfolio has them); declined if inside the decline zone. */
function naDecision(a){
  const b = a.block;
  if (!b) return null;
  const s = b.score;
  if (s.p_distress == null) return {d: "review", why: s.route_reasons};
  const ans = a.phone_data && a.phone_data.answers;
  const push = ans && phone.data ? phoneShiftFor(ans, PHONE_DECISION_LEVEL) : null;
  const L = logit(s.p_distress) + (phoneOn() && push != null ? push : 0);
  const scored = state.portfolio.plots.filter(p => p.route === "auto");
  const rank = 1 + scored.filter(p => p.L > L).length;
  return {d: rank <= nDeclined() ? "decline" : "approve", rank, n: scored.length, push, satRank: b.sat_rank_if_added};
}
/* What the officer's decision sheet and the second opinion (ask.js) take from a case, built from the applicant's own
 * record: the block's drivers and season verdicts, where they would rank, and their phone record. */
function naCaseArgs(a, dec){
  const b = a.block, s = b.score, P = a.phone_data;
  const c = {plot: a.id, contributions: s.drivers.map(([f, v]) => ({feature: f, logodds: v})), measurements: [],
             history: s.history || [], events: s.last_planting ? [{transplant_date: s.last_planting}] : [], cropland_pct: null};
  const p = {sat_rank: dec.satRank ?? null, risk_rank: dec.rank ?? null, route_reasons: s.route_reasons};
  const app = P ? {...P.answers, farmer_id: a.farmer_id, sim_other: !!P.sim_other, held_since: null} : null;
  return [c, p, dec.d, app, app && phone.data ? phonePartsFor(app) : [], s.p_distress != null];
}

/* One line for the list. */
function naStatus(s){
  if (!s.farm) return "Needs fields";
  if (!s.block) return s.phone_source ? "Ready to score" : "Needs phone record";
  if (s.stale) return "Fields changed: score again";
  if (s.block.p_distress == null) return "Held back";
  const call = officerCall(s.id);
  return call ? CALL_DONE[call] : "Awaiting decision";
}

/* ---------- #/new: who they are ---------- */
const villageList = {data: null};
async function loadVillages(){
  if (!villageList.data) villageList.data = (await getJSON("/api/villages")).villages;
  return villageList.data;
}
const villageLabel = (v, dup) => `${v.name}, ${v.state}${dup ? ` (${v.lat.toFixed(3)}, ${v.lon.toFixed(3)})` : ""}`;
function villageOptions(V){
  const count = {};
  V.forEach(v => { const k = `${v.name}|${v.state}`; count[k] = (count[k] || 0) + 1; });
  const byLabel = {};
  V.forEach(v => { byLabel[villageLabel(v, count[`${v.name}|${v.state}`] > 1)] = v.id; });
  return byLabel;
}
function parsePin(t){
  const m = String(t || "").trim().match(/^(-?\d+(?:\.\d+)?)\s*[, ]\s*(-?\d+(?:\.\d+)?)$/);
  return m ? {lat: +m[1], lon: +m[2]} : null;
}

const ferr = n => `<span class="ferr" id="ferr-${n}" aria-live="polite"></span>`;
/* A typed village: the exact list label, else the label or the village's name in any case; several → say which. */
function findVillage(byLabel, t){
  t = String(t || "").trim();
  if (byLabel[t] != null) return {id: byLabel[t]};
  const lc = t.toLowerCase(), hits = Object.entries(byLabel).filter(([k]) => k.toLowerCase() === lc || k.split(",")[0].trim().toLowerCase() === lc);
  return hits.length === 1 ? {id: hits[0][1]} : hits.length ? {many: hits.map(([k]) => k)} : {};
}
/* The client's check of the form, the same rules as the server's (new_applicants._details). [[field, message], ...] */
function checkApplicant(f, byLabel){
  const bad = [], name = f.name.replace(/\s+/g, " ").trim(), age = Number(f.age), digits = f.phone.replace(/\D/g, "");
  if (name.length < 2) bad.push(["name", "Enter the applicant’s full name."]);
  else if (!/\p{L}/u.test(name)) bad.push(["name", "The name needs letters."]);
  if (!f.age.trim()) bad.push(["age", "Enter their age."]);
  else if (!Number.isInteger(age) || age < 18 || age > 100) bad.push(["age", age < 18 ? "Applicants must be 18 or over." : "Age must be 18 to 100."]);
  if (!/^\+?[0-9(][0-9 \-().]*$/.test(f.phone.trim()) || digits.length < 9 || digits.length > 12 || new Set(digits).size < 3)
    bad.push(["phone", "Enter a Malaysian phone number, e.g. 012-345 6789."]);
  else if (!/^(0|60)/.test(digits)) bad.push(["phone", "Start with 0 or +60, e.g. 012-345 6789."]);
  if (f.pin.trim()){ if (!parsePin(f.pin)) bad.push(["pin", "Enter it as latitude, longitude, e.g. 6.1234, 100.3456."]); }
  else if (!f.village.trim()) bad.push(["village", "Pick their village, or click the map where their fields are."]);
  else { const v = findVillage(byLabel, f.village);
    if (v.many) bad.push(["village", `Several places are called that: pick one from the list (${v.many.slice(0, 3).join("; ")}).`]);
    else if (v.id == null) bad.push(["village", "That village isn’t on the list. Pick it as you type."]); }
  return bad;
}
/* km from a pin to the nearest saved field (a rough centre of each outline), or null if none or under 2 km */
function farFromFields(pin, fields){
  const km = (a, b) => { const r = Math.PI / 180, x = (b.lon - a.lon) * r * Math.cos((a.lat + b.lat) / 2 * r), y = (b.lat - a.lat) * r; return 6371 * Math.hypot(x, y); };
  const d = fields.map(f => { const ring = (f.geometry && f.geometry.coordinates && f.geometry.coordinates[0]) || [];
    if (!ring.length) return Infinity;
    const c = ring.reduce((s, [lo, la]) => ({lat: s.lat + la / ring.length, lon: s.lon + lo / ring.length}), {lat: 0, lon: 0});
    return km(pin, c); });
  const m = Math.min(...d);
  return isFinite(m) && m > 2 ? m : null;
}

async function renderNewForm(editId){
  if (window.CANOPY_STATIC){ $app.innerHTML = `<p class="note">Available in the local version.</p>`; return; }
  const tok = routeTok;
  let V, a = null;
  try { V = await loadVillages(); if (editId) a = await naApi.get(editId); }
  catch(e){ $app.innerHTML = `<p class="error">Couldn't load: ${esc(e.message)}</p>`; return; }
  if (tok !== routeTok) return;
  if (a && a.status !== "open"){ location.replace(`#/new/${encodeURIComponent(editId)}`); return; }   /* a withdrawn application can't be edited */
  const byLabel = villageOptions(V), labelOf = Object.fromEntries(Object.entries(byLabel).map(([k, v]) => [v, k]));
  const vNow = a && !a.pin ? labelOf[a.village.geonameid] || "" : "";
  const pinNow = a && a.pin ? `${a.pin.lat}, ${a.pin.lon}` : "";
  const back = editId ? caseHref(editId) : "#/";
  $app.innerHTML = `
    <div class="case-head"><div class="intro"><h1>${editId ? `Edit ${esc(a.name)}’s details` : "New applicant"}</h1>
      ${editId ? `<p class="sub">Changes are kept in the applicant’s history.</p>` : ""}</div>
      <div class="case-act"><a class="btn" href="${back}">✕ ${editId ? "Cancel" : "Close"}</a></div></div>
    <section class="card"><form id="na-form" class="na-form" novalidate>
      <div class="na-scan">
        <button type="button" class="btn" id="na-ic-btn">${CAM_SVG}Scan IC</button>
        <input type="file" id="na-ic" accept="image/*" capture="environment" class="sr" tabindex="-1" aria-hidden="true">
        <div class="sub" id="na-ic-msg" aria-live="polite">Fills in the name, age and address from a photo of their MyKad.</div>
      </div>
      <label><span>Full name</span><input name="name" maxlength="80" autocomplete="off" required value="${esc(a ? a.name : "")}" placeholder="e.g. Rosli bin Hamid">${ferr("name")}</label>
      <div class="na-row">
        <label><span>Age</span><input name="age" type="number" min="18" max="100" inputmode="numeric" required value="${a ? a.age : ""}">${ferr("age")}</label>
        <label><span>Phone number</span><input name="phone" type="tel" autocomplete="off" required value="${esc(a ? a.phone : "")}" placeholder="e.g. 012-345 6789">${ferr("phone")}</label>
      </div>
      <label><span>Address</span><input name="address" maxlength="200" autocomplete="off" value="${esc(a && a.address ? a.address : "")}" placeholder="As on the IC"></label>
      <fieldset><legend>Plot details</legend>
        <label><span>Land title lot number <span class="sub">(optional)</span></span><input name="lot" maxlength="80" autocomplete="off" value="${esc(a && a.lot ? a.lot : "")}" placeholder="e.g. Lot 1234, Mukim Jitra"></label>
        <div class="na-row">
          <label><span>Village</span><input name="village" class="na-drop" list="na-villages" autocomplete="off" value="${esc(vNow)}" placeholder="Start typing">${ferr("village")}</label>
          <label><span>GPS pin</span><input name="pin" autocomplete="off" value="${esc(pinNow)}" placeholder="Click the map, or 6.1234, 100.3456">${ferr("pin")}</label>
        </div>
        <datalist id="na-villages">${Object.keys(byLabel).map(k => `<option value="${esc(k)}">`).join("")}</datalist>
        <div class="minimap na-map" id="na-map" role="application" aria-label="Map: click where their fields are to drop the pin"></div>
        <p class="note">Click the map where their fields are to drop the pin, or type it; a village moves the map there. The pin is used if both are given. Outlines: fields on record. Villages: GeoNames, CC BY 4.0.</p>
      </fieldset>
      <p class="note sign-line" data-sign></p>
      <div class="own-acts"><button class="btn primary" type="submit">${editId ? "Save details" : "Add applicant"}</button><span class="error" id="na-err" role="alert"></span></div>
    </form></section>`;
  const form = document.getElementById("na-form"), $err = document.getElementById("na-err");
  let fromIC = false, dirty = false;
  /* a real button, so the scan can be reached by keyboard (pre-UAT 25 Nov: a label for a hidden input couldn't) */
  document.getElementById("na-ic-btn").addEventListener("click", () => document.getElementById("na-ic").click());
  document.getElementById("na-ic").addEventListener("change", async ev => {
    const file = ev.target.files[0], $m = document.getElementById("na-ic-msg");
    if (file && file.size > 12e6){ $m.textContent = "That photo is too large (over 12 MB). Take it again at a lower resolution."; ev.target.value = ""; return; }
    ev.target.value = "";
    if (!file) return;
    $m.textContent = "Reading the card…";
    let r;
    try { r = await postJSON("/api/ic-scan", {data: await photoData(file)}); }
    catch(e){ $m.innerHTML = `<span class="error">${esc(e.message)}</span>`; return; }
    const set = (n, v) => { if (v != null && v !== "") form.querySelector(`[name=${n}]`).value = v; };
    const fill = () => { set("name", r.name); set("age", r.age); set("address", r.address); fromIC = true; dirty = true; };
    const warn = r.warnings.length ? `<ul class="na-warn">${r.warnings.map(w => `<li>${esc(w)}</li>`).join("")}</ul>` : "";
    /* on Edit, a card that isn't this applicant's asks first (pre-UAT 25 Nov: it overwrote them silently) */
    const nowName = form.querySelector("[name=name]").value.trim(), nowAge = form.querySelector("[name=age]").value.trim();
    const differs = editId && ((r.name && r.name.toLowerCase() !== nowName.toLowerCase()) || (r.age != null && String(r.age) !== nowAge));
    if (differs){
      $m.innerHTML = `<div class="alert warn">This IC (ending ${esc(r.ic_last4)}) reads <b>${esc(r.name || "no name")}${r.age != null ? `, ${r.age}` : ""}</b>; the applicant on file is <b>${esc(nowName)}, ${esc(nowAge)}</b>.
        <button type="button" class="linkish" id="na-ic-use">Use the IC’s details</button></div>${warn}`;
      document.getElementById("na-ic-use").addEventListener("click", () => { fill(); $m.innerHTML = `<b>Filled in from the IC ending ${esc(r.ic_last4)}.</b>${warn}`; });
      return;
    }
    fill();
    $m.innerHTML = `<b>Read from the IC ending ${esc(r.ic_last4)}.</b>${warn}`;
  });
  form.addEventListener("submit", async ev => {
    ev.preventDefault();
    const f = Object.fromEntries(new FormData(form));
    /* every field checked here first, each message under its own field (pre-UAT 25 Nov: one at a time, by the button) */
    const bad = checkApplicant(f, byLabel);
    form.querySelectorAll("[aria-invalid]").forEach(i => i.removeAttribute("aria-invalid"));
    form.querySelectorAll(".ferr").forEach(e => { e.textContent = ""; });
    $err.textContent = "";
    if (bad.length){
      bad.forEach(([n, t]) => { const i = form.querySelector(`[name=${n}]`); i.setAttribute("aria-invalid", "true"); document.getElementById(`ferr-${n}`).textContent = t; });
      form.querySelector(`[name=${bad[0][0]}]`).focus();
      $err.textContent = bad.length > 1 ? `${bad.length} things to fix above.` : "";
      return;
    }
    const body = {name: f.name, age: f.age, phone: f.phone, address: f.address, lot: f.lot, from_ic: fromIC};
    if (f.pin.trim()) body.pin = parsePin(f.pin);
    else body.village_id = findVillage(byLabel, f.village).id;
    /* a pin far from the fields already saved to them: say so once (pre-UAT 25 Nov) */
    const far = body.pin && a && farFromFields(body.pin, a.fields || []);
    if (far && form.dataset.farOk !== "1"){
      $err.innerHTML = `The pin is ${far.toFixed(1)} km from the fields saved to ${esc(a.name)}. Check it. <button type="button" class="linkish" id="na-far-ok">Save anyway</button>`;
      document.getElementById("na-far-ok").addEventListener("click", () => { form.dataset.farOk = "1"; form.requestSubmit(); });
      return;
    }
    body.author = await officerName();   /* 12 Dec: the name set in Options; asked for here only if there is none yet */
    if (!body.author) return;
    const btn = form.querySelector("button[type=submit]");
    btn.disabled = true;
    try {
      const r = editId ? await naApi.edit(editId, body) : await naApi.create({...body, confirm_duplicate: form.dataset.dupOk === "1"});
      dirty = false;
      await loadNewApplicants();
      wbQueue();
      location.hash = caseHref(r.id);
    } catch(e){
      btn.disabled = false;
      if (e.duplicate){   /* the same person may already be on file: say who, and let the officer add them anyway */
        $err.innerHTML = `${esc(e.message)} Check before adding them again. <button type="button" class="linkish" id="na-dup-ok">Add anyway</button>`;
        document.getElementById("na-dup-ok").addEventListener("click", () => { form.dataset.dupOk = "1"; form.requestSubmit(); });
      } else $err.textContent = e.message;
    }
  });
  /* 12 Dec: a message goes as soon as its own box is right (it stayed until the next press of Add applicant); a village or
   * a pin answers the same question, so either clears the other's */
  const recheck = () => {
    const shown = [...form.querySelectorAll("[aria-invalid]")];
    if (!shown.length) return;
    const bad = Object.fromEntries(checkApplicant(Object.fromEntries(new FormData(form)), byLabel));
    shown.forEach(i => { if (!bad[i.name]) i.removeAttribute("aria-invalid"); document.getElementById(`ferr-${i.name}`).textContent = bad[i.name] || ""; });
    const left = form.querySelectorAll("[aria-invalid]").length;
    if (/things? to fix above/.test($err.textContent)) $err.textContent = left > 1 ? `${left} things to fix above.` : "";
  };
  form.addEventListener("input", () => { dirty = true; recheck(); });
  form.addEventListener("change", recheck);
  leaveGuard = {hash: location.hash, dirty: () => dirty};
  wirePinMap(form, V, byLabel, a);
  signLines();
  form.querySelector("[name=name]").focus();
}

/* The area a pin can be saved in: the book's blocks and 0.05 degrees around them, as the server checks (_mada_extent). */
const NA_PAD = .05;
function naArea(){
  const P = state.portfolio.plots.filter(p => p.lat != null), la = P.map(p => p.lat), lo = P.map(p => p.lon);
  return L.latLngBounds([Math.min(...la) - NA_PAD, Math.min(...lo) - NA_PAD], [Math.max(...la) + NA_PAD, Math.max(...lo) + NA_PAD]);
}

/* The plot's location, confirmed on a map (2026-11-23): click to drop the pin (or type it, and the map shows it);
 * picking a village moves the map there. Close in, the field outlines on record are drawn faintly, so the pin can go
 * on the field itself. Satellite imagery as on the case pages (Esri Wayback, Dec 2025). */
function wirePinMap(form, V, byLabel, a){
  const m = newMap("na-map", {zoomControl: true, scrollWheelZoom: true, doubleClickZoom: false, zoomSnap: .25, maxBoundsViscosity: 1});
  if (!m) return;
  /* 12 Dec: the map stays on the area covered: it can't be dragged or zoomed out past it, and the rest is dimmed */
  const area = naArea(), far = [[-89, -179], [-89, 179], [89, 179], [89, -179]];
  const lock = () => { m.setMinZoom(m.getBoundsZoom(area)); m.setMaxBounds(area.pad(.2)); };   /* room to centre the villages at the edges */
  L.polygon([far, [area.getSouthWest(), area.getNorthWest(), area.getNorthEast(), area.getSouthEast()]],
    {stroke: false, fillColor: "#111114", fillOpacity: .62, interactive: false}).addTo(m);
  const $pin = form.querySelector("[name=pin]"), $vil = form.querySelector("[name=village]");
  const fields = L.layerGroup().addTo(m);
  let mark = null;
  const show = (lat, lon, move) => {
    if (mark) mark.setLatLng([lat, lon]);
    else mark = L.circleMarker([lat, lon], {radius: 9, color: "#ffffff", weight: 3, fillColor: "#7FB98F", fillOpacity: .9}).addTo(m);
    if (move) m.setView([lat, lon], Math.max(m.getZoom(), 17));
  };
  const v0 = a && !a.pin && a.village, pin0 = a && a.pin;
  if (pin0){ m.setView([pin0.lat, pin0.lon], 17); show(pin0.lat, pin0.lon); }
  else if (v0) m.setView([v0.lat, v0.lon], 15);
  else m.fitBounds(area);
  lock();
  m.on("click", e => {
    const $e = document.getElementById("ferr-pin"), out = !area.contains(e.latlng);
    $e.textContent = out ? "That’s outside the area this covers." : "";
    out ? $pin.setAttribute("aria-invalid", "true") : $pin.removeAttribute("aria-invalid");
    if (out) return;
    $pin.value = `${e.latlng.lat.toFixed(6)}, ${e.latlng.lng.toFixed(6)}`; show(e.latlng.lat, e.latlng.lng);
    $pin.dispatchEvent(new Event("input", {bubbles: true})); });
  $pin.addEventListener("change", () => { const q = parsePin($pin.value); if (q) show(q.lat, q.lon, true); });
  $vil.addEventListener("change", () => {
    const id = byLabel[$vil.value.trim()], v = V.find(x => x.id === id);
    if (v && !parsePin($pin.value)) m.setView([v.lat, v.lon], 15);
  });
  let seq = 0;
  m.on("moveend", async () => {
    const k = ++seq, b = m.getBounds();
    fields.clearLayers();
    if (m.getZoom() < 15) return;
    try {
      const r = await getJSON(`/api/outlines?w=${b.getWest()}&s=${b.getSouth()}&e=${b.getEast()}&n=${b.getNorth()}`);
      if (k !== seq || r.too_wide) return;
      r.features.forEach(f => L.geoJSON(f, {style: {color: "#f6d28b", weight: 1, opacity: .7, fillOpacity: 0}, interactive: false}).addTo(fields));
      if (mark) mark.bringToFront();
    } catch(e){}
  });
  m.fire("moveend");
}

/* A photo for the IC reader: shrunk to at most 2,000 px on its long side (a phone photo is several MB); a format the
 * browser can't draw (HEIC in Chrome) is sent as it is, and the Mac reads it. */
const CAM_SVG = `<svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round"><path d="M2 5h2.5L6 3.2h4L11.5 5H14v8H2z"/><circle cx="8" cy="8.8" r="2.4"/></svg>`;
async function photoData(file){
  try {
    const bmp = await createImageBitmap(file), k = Math.min(1, 2000 / Math.max(bmp.width, bmp.height));
    const c = document.createElement("canvas");
    c.width = Math.round(bmp.width * k); c.height = Math.round(bmp.height * k);
    c.getContext("2d").drawImage(bmp, 0, 0, c.width, c.height);
    return c.toDataURL("image/jpeg", 0.9).split(",")[1];
  } catch(e){
    /* a format the browser can't shrink goes as it is, so it must be under the server's 8 MB (pre-UAT 25 Nov) */
    if (file.size > 8e6) throw new Error("This browser can't shrink that photo and it is over 8 MB. Take it again as a JPEG.");
    return await new Promise((ok, bad) => { const r = new FileReader(); r.onload = () => ok(String(r.result).split(",")[1]); r.onerror = bad; r.readAsDataURL(file); });
  }
}

/* ---------- #/new/<id>: the applicant's page ---------- */
async function renderApplicant(id){
  if (window.CANOPY_STATIC){ $app.innerHTML = `<p class="note">Available in the local version.</p>`; return; }
  const tok = routeTok;
  let a;
  try { a = await naApi.get(id); }
  catch(e){ $app.innerHTML = `<p class="error">Couldn't load this applicant: ${esc(e.message)}</p>`; return; }
  if (tok !== routeTok) return;
  if (!newApps.data[id] && a.status === "open") await loadNewApplicants();
  if (monitoring()) await loadWatch();   /* the radar line from the fields saved on the case (5 Dec) */
  if (tok !== routeTok) return;
  ownFields[id] = {fields: a.fields, past: a.past, farm: a.farm};
  homeOf[id] = a.address || "";
  const open = a.status === "open", edit = open && canAddApplicant();
  const dec = naDecision(a);
  if (caseStep.name !== id){ caseStep.name = id; caseStep.n = 1; }
  $app.innerHTML = `
    <div class="case-head">
      <div class="intro case-id">${avatar(id)}<div>
        <h1><span class="${namesOn() ? "" : "mono"}">${esc(newApps.data[id] ? whoName(id) : namesOn() ? a.name : a.farmer_id || id)}</span> ${NEW_TAG} ${dec && !a.stale ? `<span id="case-call">${callPill(officerCall(id), dec.d, id)}</span>` : ""}</h1>
        ${whoLine(id, [a.phone, (a.address || "").replace(/\s*,?\s*\n\s*/g, ", ")].filter(Boolean).map(esc))}
      </div></div>
      <div class="case-act">${edit ? `<a class="btn" href="#/new/${encodeURIComponent(id)}/edit">Edit details</a>` : ""}<a class="btn" href="#/" title="Close (Esc)">✕ Close</a></div>
    </div>
    ${open ? "" : `<div class="alert"><b>Withdrawn</b> by ${esc(a.withdrawn_by)}, ${noteTime(a.withdrawn_at)}${a.withdrawn_why ? `: ${esc(a.withdrawn_why)}` : ""}.</div>`}
    ${monitoring() ? monQueueBar(id) + watchCard(id) : ""}
    ${caseStepper(a.phone_data && a.phone_data.source === "upload" ? "applicant’s data" : "simulated")}
    <div class="step-pane" data-pane="1"${caseStep.n === 1 ? "" : " hidden"}>
    <section class="card step"><span class="n">1</span><div class="body">
      <h2>Land${a.lot ? ` <span class="sub">${esc(a.lot)}</span>` : ""}</h2>
      <div class="map-wrap"><div class="minimap" id="amap"></div>
      <button type="button" class="info map-info" id="cmap-key" hidden>i</button></div>
      <div id="own-outline">${open ? outlineBtn(id) : ""}</div>
    </div></section>
    ${a.block && (a.radar || []).length ? `<section class="card step"><span class="n">2</span><div class="body">
      <h2>Sentinel-1 radar time series <span class="sub">their block, to ${wbDate(a.radar.reduce((m, r) => r.date > m ? r.date : m, ""))}</span> <button type="button" class="info" data-tip="${RADAR_TIP}" aria-label="${RADAR_TIP}">i</button></h2>
      ${window.svSection ? svSection({plot: id, radar: a.radar, history: a.block.score.history || []}) : seasonCard({history: a.block.score.history || []})}
      <details class="more sv-full"><summary>Full radar record</summary><div class="chart-wrap" id="radar"></div></details>
    </div></section>` : ""}
    <section class="card step"><span class="n">${a.block && (a.radar || []).length ? 3 : 2}</span><div class="body" id="na-score">${satCard(a, dec, edit)}</div></section>
    <div class="stepnav"><span></span>
      <button type="button" class="btn primary" data-step="2">Next: Mobile analytics</button></div>
    </div>
    <div class="step-pane" data-pane="2"${caseStep.n === 2 ? "" : " hidden"}>
    <section class="card step"><span class="n">1</span><div class="body" id="na-phone">${phoneCard(a, edit)}</div></section>
    ${dec && !a.stale ? `<section class="card step"><span class="n">2</span><div class="body">${summaryCard(a, dec)}</div></section>` : ""}
    ${dec && !a.stale && open && !monitoring() ? decideSection(...naCaseArgs(a, dec)) : ""}
    <div class="stepnav"><button type="button" class="btn" data-step="1">Back: Satellite</button></div>
    </div>
    ${historyFold(id)}
    ${edit ? `<div class="na-wd" id="na-wd"><button type="button" class="btn ghost" id="na-withdraw">Withdraw this application</button></div>` : ""}`;
  wireHistory(id, a.log);
  if (monitoring()) wireWatch(id);
  document.querySelectorAll("[data-step]").forEach(b => b.addEventListener("click", () => {
    setCaseStep(+b.dataset.step); const st = document.querySelector(`.stepper [data-step="${caseStep.n}"]`); if (st) st.focus({preventScroll: true}); }));
  if (document.getElementById("radar")) drawRadar({plot: id, radar: a.radar, history: a.block.score.history || [], events: a.block.score.events || []});
  const m = newMap("amap", {zoomControl: true});
  if (m){
    const c = a.block || a.pin || a.village;
    m.setView([c.lat, c.lon], a.block || a.pin ? 16 : 15);
    if (a.block){
      const sq = L.geoJSON(a.block.geometry, {style: {color: "#ffffff", weight: 1.5, dashArray: "4 4", fill: false}}).addTo(m);
      sq.bindTooltip("The block scored for this applicant (250 m)");
    } else if (a.pin) L.circleMarker([a.pin.lat, a.pin.lon], {radius: 6, color: "#fff", weight: 2, fillOpacity: .6}).bindTooltip("GPS pin").addTo(m);
    if (a.fields.length) m.fitBounds(L.featureGroup(a.fields.map(f => L.geoJSON(f.geometry))).getBounds().pad(a.block ? 1.2 : .8), {maxZoom: 17});
  }
  if (open) await renderOwnOutline(id, m ? {map: m} : null);
  /* the applicant's own key, set after the case code (which writes the 584's key) (pre-UAT 25 Nov) */
  const key = document.getElementById("cmap-key");
  if (key && m){
    key.dataset.tip = [a.block ? "White dashed: the block scored" : a.pin ? "White dot: GPS pin" : `Around ${a.village.village}`, a.fields.length ? "Green: their fields" : ""].filter(Boolean).join(". ") + ".";
    key.setAttribute("aria-label", key.dataset.tip); key.hidden = false;
  }
  if (!edit) document.querySelectorAll("#own-outline .own-row-acts, #own-outline .own-acts").forEach(e => e.remove());
  wireApplicant(a, edit);
  wireSeasons();
  if (document.getElementById("decide")){ wireDecide(id); renderNotes(id); }
}

/* Step 2: the phone record. */
function phoneCard(a, edit){
  const P = a.phone_data;
  const acts = edit ? `<div class="own-acts na-acts">
      <button type="button" class="btn${P ? "" : " primary"}" id="na-file-btn">${P ? "Upload another sheet" : "Upload phone sheet"}</button>
      <input type="file" id="na-file" accept=".xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" class="sr" tabindex="-1" aria-hidden="true">
      <a class="btn ghost" href="/api/applicants/${encodeURIComponent(a.id)}/phone-template.xlsx" download title="With their name and Farmer ID filled in, and a line for their consent">Phone sheet to fill in</a>
      <button type="button" class="btn ghost" id="na-sim" title="For testing: the answers and top-ups of one simulated farmer, picked at random">${P && P.source === "simulated" ? "Simulate again" : "Simulate (testing)"}</button>
      <span class="error" id="na-perr" role="alert"></span></div>` : "";
  if (!P) return `<h2>Phone record</h2>
    <p class="note">Fill in the phone sheet with the applicant (with their written consent) and upload it. A blank row of prepaid history counts as the average.</p>${acts}`;
  const src = P.source === "upload" ? `Uploaded ${esc(P.file || "sheet")} by ${esc(P.by)}, ${noteTime(P.at)}`
    : `<b>Simulated</b> by ${esc(P.by)}, ${noteTime(P.at)}`;
  const ans = P.answers, parts = phone.data ? phonePartsFor(ans) : [];
  const months = P.months || [], rm = months.reduce((s, m) => s + m.rm, 0);
  return `<h2>Phone record <span class="sub">${P.source === "simulated" ? "simulated" : "from the applicant"}</span></h2>
    <p class="note">${src}.</p>
    ${P.warnings.length ? `<ul class="na-warn">${P.warnings.map(w => `<li>${esc(w)}</li>`).join("")}</ul>` : ""}
    ${phone.data ? phonePart({plot: a.id}, {...ans, sim_other: P.sim_other}, parts, true, true, false) : ""}
    ${months.length ? `<p class="note">Top-ups: ${months.length} month${months.length === 1 ? "" : "s"}, ${months[0].month} to ${months[months.length - 1].month}, RM${rm.toFixed(0)} in all.</p>` : ""}
    ${acts}`;
}

/* Step 1, last card: the satellite score, what moved it, and Score / Score again. */
/* The block and the farmer's own fields tell different stories (pre-UAT 25 Nov: a field planted 10 of 10 seasons sat in
 * a block that planted 1 of 10, mostly trees and houses, and ranked 5th riskiest with no word why). The score reads
 * the block, so say so. */
function blockMismatch(a){
  const B = a.block && a.block.planting, F = a.farm;
  if (!B || !F || !B.decided || !F.decided) return "";
  const bs = B.planted / B.decided, fs = F.planted / F.decided;
  if (!(fs - bs >= 0.4)) return "";
  return `<div class="alert"><b>The block and their fields disagree.</b> Their fields planted ${F.planted} of ${F.decided} seasons, but the
    250 m block around them planted ${B.planted} of ${B.decided}: it may be mostly other land (trees, houses, roads). The score reads
    the block, so its rank may say more about the land around them than their own fields. Check the block on the map before relying on it.</div>`;
}
function satCard(a, dec, edit){
  const btn = label => edit ? `<div class="own-acts"><button type="button" class="btn${a.block && !a.stale ? "" : " primary"}" id="na-go"${a.fields.length ? "" : " disabled"}>${label}</button><span class="error" id="na-serr" role="alert"></span></div>` : "";
  if (!a.block) return `<h2>Satellite score</h2>
    <p class="note">${a.fields.length ? "Not scored yet." : "Save at least one field first."} Scoring pulls radar for the 250 m block around their largest field (about a minute) and scores it with the same model as the 584.</p>
    ${btn(`Score ${esc(whoShort(a.id))}`)}`;
  const b = a.block, s = b.score;
  const stale = (a.stale ? `<div class="alert"><b>Fields changed since scoring.</b> Score again to use them.</div>` : "") + blockMismatch(a);
  const at = `<p class="note">Scored by ${esc(b.scored_by)}, ${noteTime(b.scored_at)}, on radar to ${wbDate(new Date(new Date(s.cutoff).getTime() - 864e5).toISOString().slice(0, 10))}.</p>`;   /* the cutoff is the day after the last reading */
  if (dec.d === "review") return `<h2>Satellite score</h2>${stale}
    <p>Held back: ${esc(heldShort(dec.why))}. As for a block among the 584, an officer inspects it before any decision.</p>${at}${btn("Score again")}`;
  const n = state.portfolio.n_scored, bd = band(dec.satRank, n);
  return `<h2>Satellite score</h2>${stale}
    <div class="answers two na-sum">
      <div class="answer"><span class="q" title="${esc(`Where the satellite score alone would put ${whoShort(a.id)} among the ${n} scored blocks (1 = riskiest); they do not move`)}">Satellite rank</span><span class="a">${dec.satRank} of ${n}</span></div>
      <div class="answer"><span class="q" title="${esc(bd.d)}">Band</span><span class="a">${bd.t}${dec.satRank <= nDeclined() ? `<span class="sub">, inside the decline zone</span>` : ""}</span></div>
    </div>
    <h3 class="draw-h3">What moved the score</h3>
    <ul class="reasons" id="wf">${s.drivers.map(([f, v]) => `<li>${reasonHTML(f, v)}</li>`).join("")}</ul>
    ${at}${btn("Score again")}`;
}
/* Step 2: where the score and the phone record put them. Hover a heading for the detail. */
function summaryCard(a, dec){
  const n = state.portfolio.n_scored, push = dec.push, who = whoShort(a.id);
  const phoneA = !a.phone_data ? "No phone record" : noPhoneData(a.phone_data.answers) ? "No smartphone"
    : !phoneOn() ? "Not used" : phoneTypical(push) ? "Little effect" : push > 0 ? "Raises risk" : "Lowers risk";
  const phoneTip = !a.phone_data || noPhoneData(a.phone_data.answers) ? "Satellite score only"
    : !phoneOn() ? "Phone data is off in Options" : dec.rank != null && dec.satRank != null ? `Moves the ranking from ${dec.satRank} to ${dec.rank} of ${n}` : "Moves the score";
  const held = dec.d === "review";
  return `<h2>Score</h2>
    <div class="answers na-sum">
      <div class="answer"><span class="q" title="${esc(`${policyName()}: the riskiest ${nDeclined()} of ${n} declined`)}">Decision</span><span class="a">${decisionPill(dec.d)}</span></div>
      <div class="answer" data-ref="rank"><span class="q" title="${esc(held ? "Held back: not ranked" : `Where ${who} would fall among the ${n} scored blocks, which do not move. ${band(dec.rank, n).t} band. Satellite alone: ${dec.satRank}`)}">Ranking</span><span class="a">${held ? "Not ranked" : `${dec.rank} of ${n}`}</span></div>
      <div class="answer"><span class="q" title="${esc(phoneTip)}">Phone</span><span class="a">${phoneA}</span></div>
    </div>`;
}
function wireApplicant(a, edit){
  if (!edit) return;
  const id = a.id, who = officerName;
  /* a new phone record or score clears an earlier decision on the server, so reload the decisions too */
  const refresh = async () => { await Promise.all([loadNewApplicants(), loadOfficerCalls()]); wbQueue(); await renderApplicant(id); };
  const file = document.getElementById("na-file"), sim = document.getElementById("na-sim"), $perr = document.getElementById("na-perr");
  const fileBtn = document.getElementById("na-file-btn");
  if (fileBtn) fileBtn.addEventListener("click", () => file.click());
  if (file) file.addEventListener("change", async () => {
    const f = file.files[0];
    if (!f) return;
    if (f.size > 1e6){ $perr.textContent = "The file is larger than 1 MB."; file.value = ""; return; }
    const author = await who();
    if (!author){ file.value = ""; return; }
    $perr.textContent = "Reading the sheet…";
    const data = await new Promise((ok, bad) => { const r = new FileReader(); r.onload = () => ok(String(r.result).split(",")[1]); r.onerror = bad; r.readAsDataURL(f); });
    const r = await fetch(`/api/applicants/${encodeURIComponent(id)}/phone`, {method: "POST", headers: {"Content-Type": "application/json"},
      body: JSON.stringify({author, file_name: f.name, data})});
    const j = await r.json().catch(() => ({}));
    file.value = "";
    if (!r.ok){
      const probs = j.detail && j.detail.problems;
      $perr.innerHTML = probs ? `The sheet wasn’t used:<ul>${probs.map(p => `<li>${esc(p)}</li>`).join("")}</ul>` : esc(typeof j.detail === "string" ? j.detail : `Error ${r.status}`);
      return;
    }
    try { localStorage.setItem(OFFICER_KEY, author); } catch(e){}
    await refresh();
  });
  if (sim) sim.addEventListener("click", async () => {
    const author = await who();
    if (!author) return;
    sim.disabled = true;
    try { await naApi.simulate(id, author); try { localStorage.setItem(OFFICER_KEY, author); } catch(e){} await refresh(); }
    catch(e){ sim.disabled = false; $perr.textContent = e.message; }
  });
  const go = document.getElementById("na-go");
  if (go) go.addEventListener("click", async () => {
    const author = await who();
    if (!author) return;
    const label = go.textContent;   /* kept, so an error leaves "Score <name>" as it was */
    go.disabled = true; go.textContent = "Pulling radar and scoring…";
    try { await naApi.score(id, author); await refresh(); }
    catch(e){ go.disabled = false; go.textContent = label; document.getElementById("na-serr").textContent = e.message; }
  });
  /* withdraw: asks why, in the page (pre-UAT 25 Nov: a bare confirm() with no reason) */
  const wd = document.getElementById("na-withdraw");
  if (wd) wd.addEventListener("click", () => {
    const box = document.getElementById("na-wd");
    box.innerHTML = `<div class="mconfirm"><label><span>Why is ${esc(a.name)}’s application withdrawn?</span>
        <input id="na-wd-why" maxlength="300" autocomplete="off" placeholder="e.g. Applied through another branch"></label>
      <p class="sub">It stays on file with who, when and why, under All farmers › Withdrawn.</p>
      <div class="own-acts"><button type="button" class="btn primary" id="na-wd-go">Withdraw</button>
        <button type="button" class="btn ghost" id="na-wd-no">Cancel</button><span class="error" id="na-wd-err" role="alert"></span></div></div>`;
    const $why = document.getElementById("na-wd-why");
    $why.focus();
    document.getElementById("na-wd-no").addEventListener("click", () => renderApplicant(id));
    document.getElementById("na-wd-go").addEventListener("click", async () => {
      const $e = document.getElementById("na-wd-err"), why = $why.value.trim();
      if (why.length < 3){ $e.textContent = "Say why, in a few words."; $why.focus(); return; }
      const author = await who();
      if (!author) return;
      try { await naApi.withdraw(id, author, why); await loadNewApplicants(); wbQueue(); location.hash = "#/"; }
      catch(e){ $e.textContent = e.message; }
    });
  });
}

/* ---------- the list: new applicants first on the To do tab ---------- */
function newQueueHTML(){
  const L = newWaiting();   /* decided ones leave the To do list (All farmers still finds them); a field visit sits with the visits */
  const add = "";   /* 10 Dec: New applicant sits beside Start in the list's header */
  if (!L.length) return add ? `<div class="q-newbar">${add}</div>` : "";
  return `<div class="q-newbar">${add}</div><h3 class="todo-h">${kindDot("new")}New applicants <span class="todo-n">${L.length}</span></h3>` +
    L.map(s => `<a class="todo-row k-new" href="#/new/${encodeURIComponent(s.id)}"${s.id === wb.sel ? ' aria-current="true"' : ""}>
      ${whoCell(s.id)}<span class="sub">${esc(naStatus(s))}</span></a>`).join("");
}
