/* The officer's fields for a case (2026-11-22). From the plot check an officer saves the farmer's fields to the case:
 * one of our outlines as it is, one adjusted, or one drawn; a farmer can have several. The case's Location card lists
 * them with their own planting record and the field model's score, with Adjust and Remove. An adjusted or removed
 * field stays in the case's history with who and when (api.py, data/notes/case_outlines.json). The officer's fields
 * are part of the case's file (farm line under the name, the full table and its download), labelled as the
 * officer's; the lending decision stays the block's. Read only for Monitoring and Policy admin; not in the saved
 * online copy (no server). */

const savedApi = {
  list: plot => getJSON(`/api/plots/${encodeURIComponent(plot)}/outlines`),
  save: (plot, body) => postJSON(`/api/plots/${encodeURIComponent(plot)}/outlines`, body),
  async remove(plot, id, author){
    const r = await fetch(`/api/plots/${encodeURIComponent(plot)}/outlines/${encodeURIComponent(id)}?author=${encodeURIComponent(author)}`, {method:"DELETE"});
    const j = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(j.detail || `Error ${r.status}`);
    return j;
  },
};
const plotEdit = {id:null};   /* #/plot/<block>/<field id>: open that saved field to adjust */
const canEditOutline = () => !window.CANOPY_STATIC && !monitoring() && !isAdmin();
const SAVED_STYLE = {color:"#7FB98F", weight:2.5, fillOpacity:.15};
let savedLayer = null;
const ownFields = {};   /* plot -> {fields, past, farm}, loaded before the case is drawn so the second opinion sees them */
async function loadOwnFields(plot){
  if (window.CANOPY_STATIC) return null;
  try { ownFields[plot] = await savedApi.list(plot); } catch(e){ ownFields[plot] = null; }
  return ownFields[plot];
}

function ownScore(s){
  if (s.p_distress == null) return `<span class="sub">Not scored: ${esc(heldShort(s.route_reasons))}</span>`;
  return `${s.field_rank.toLocaleString()} of ${s.n_fields.toLocaleString()}`;
}
const ownDriver = s => s.p_distress == null || !s.drivers.length ? "–"
  : s.drivers.slice(0, 1).map(([f, v]) => `${esc(fname(f))} <span class="${v > 0 ? "dir-up" : "dir-down"}">${v > 0 ? "raises" : "lowers"}</span>`).join("");

function ownPast(past){
  if (!past.length) return "";
  return `<details class="more own-past"><summary>Earlier versions (${past.length})</summary><ul>${past.map(o =>
    `<li>${fmt(o.area_ha, 2)} ha · saved by ${esc(o.author)}, ${noteTime(o.saved_at)} · ${o.status} by ${esc(o.ended_by)}, ${noteTime(o.ended_at)}</li>`).join("")}</ul></details>`;
}

/* Fields outside the block (2026-11-23): each has its own planting record, but the decision reads only the block's
 * radar, so the page says how much of the farm it does not see. */
function outsideFlag(plot, r){
  const F = r.farm;
  if (!F || !F.outside_n) return "";
  const names = r.fields.filter(f => f.in_block === false).map(f => fieldName(plot, f.no, r.fields.length));
  const share = Math.round(F.outside_ha / F.ha * 100);
  return `<div class="alert out-alert"><b>Outside the scored block:</b> ${esc(names.join(", "))} (${fmt(F.outside_ha, 1)} of ${fmt(F.ha, 1)} ha, ${share}% of the farm).
    ${F.outside_n === 1 ? "Its" : "Their"} own planting record is shown below, but the score reads only the block’s radar.</div>`;
}

async function renderOwnOutline(plot, caseMap){
  const el = document.getElementById("own-outline");
  if (!el || window.CANOPY_STATIC) return;
  const r = ownFields[plot] || await loadOwnFields(plot);
  if (!r || !document.getElementById("own-outline")) return;
  if (savedLayer){ savedLayer.remove(); savedLayer = null; }
  const land = document.getElementById("case-land");
  if (land) land.innerHTML = landLine(plot);
  if (!r.fields.length){ el.innerHTML = outlineBtn(plot) + ownPast(r.past); return; }
  const key = document.getElementById("cmap-key");
  if (key && r.fields.length){ key.textContent = "Dashed: block · Yellow: fields found · Green: officer’s fields"; key.hidden = false; }
  if (caseMap && maps.includes(caseMap.map)){
    const n = r.fields.length;
    savedLayer = L.featureGroup(r.fields.map(f => L.geoJSON(f.geometry, {style:SAVED_STYLE})
      .bindTooltip(esc(fieldTag(plot, f.no, n)), {permanent:true, direction:"center", className:"plot-num plot-name"}))).addTo(caseMap.map);
  }
  const F = r.farm, edit = canEditOutline(), enc = encodeURIComponent(plot);
  el.innerHTML = `<div class="own">
    <div class="own-h"><b>Officer’s fields</b><span class="sub">${farmText(F.n, F.ha)} · planted ${F.planted} of ${F.decided} seasons</span></div>
    ${outsideFlag(plot, r)}
    <div class="tbl-wrap"><table class="own-tbl">
      <thead><tr><th>Field</th><th class="num">Area</th><th>Planted</th><th>Field rank</th><th>Top driver</th><th>Saved</th>${edit ? "<th></th>" : ""}</tr></thead>
      <tbody>${r.fields.map(f => `<tr data-ref="officer:${f.no}">
        <td>${esc(fieldName(plot, f.no, r.fields.length))}${f.in_block === false ? ` <span class="off-tag out-tag" title="Outside the 250 m block the score reads">outside block</span>` : ""}</td><td class="num">${fmt(f.area_ha, 2)} ha</td>
        <td>${f.planting.planted} of ${f.planting.decided}</td><td>${ownScore(f.score)}</td><td>${ownDriver(f.score)}</td>
        <td class="sub" title="${esc(f.source)}${f.in_block ? "" : " · outside the block"}">${esc(f.author)}, ${noteTime(f.saved_at)}</td>
        ${edit ? `<td class="own-row-acts"><a href="#/plot/${enc}/${encodeURIComponent(f.id)}">Adjust</a><button type="button" class="linkish" data-rm="${f.id}" data-no="${esc(fieldName(plot, f.no, r.fields.length))}">Remove</button></td>` : ""}
      </tr>`).join("")}</tbody></table></div>
    <p class="note">Field rank: same field model as Field scores (1 = riskiest). The block’s score still decides.</p>
    ${edit ? `<div class="own-acts"><a class="btn outline-btn" href="#/plot/${enc}">${PEN_SVG}Add a field</a><span class="error" id="own-err" role="alert"></span></div>` : ""}
    ${ownPast(r.past)}
  </div>`;
  el.querySelectorAll("[data-rm]").forEach(b => b.addEventListener("click", async () => {
    const who = officer() || (prompt("Your name, for the case history") || "").trim();
    if (!who || !confirm(`Remove ${b.dataset.no} from the case? It stays in the case history.`)) return;
    try { localStorage.setItem(OFFICER_KEY, who); } catch(e){}
    try { await savedApi.remove(plot, b.dataset.rm, who); await Promise.all([loadOfficerFarms(), loadOwnFields(plot)]); renderOwnOutline(plot, caseMap); }
    catch(e){ document.getElementById("own-err").textContent = e.message; }
  }));
}
