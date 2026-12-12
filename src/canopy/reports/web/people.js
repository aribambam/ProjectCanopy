/* Who each case is (2026-11-21). A case is a person, not a block: each block's current holder has a made-up name
 * and age (canopy.mobile.people, /api/people), shown near the real village closest to the block (GeoNames, CC BY 4.0).
 * SIMULATED: one farmer per block. Names and ages never feed the score or the second opinion (askFacts sends the
 * farmer ID only).
 * Options → Names: Hidden shows the farmer ID instead of the name and leaves out the age, for a blind review. It is a
 * personal preference, kept in this browser. */

const people = {data:null};
const NAMES_KEY = "canopy.names";
const namesOn = () => { try { return localStorage.getItem(NAMES_KEY) !== "hidden"; } catch(e){ return true; } };
/* New applicants (applicant.js, 2026-11-22) are people too: new_0001 and so on, with the officer's details. */
const isNewId = id => /^new_\d{4}$/.test(id || "");
const newApps = {data:{}, gone:{}};   /* gone: withdrawn applicants, kept so their names and pages still resolve */
async function loadNewApplicants(){
  if (window.CANOPY_STATIC) return;
  try {
    const r = await getJSON("/api/applicants");
    newApps.data = Object.fromEntries(r.applicants.map(a => [a.id, a]));
    newApps.gone = Object.fromEntries((r.withdrawn_list || []).map(a => [a.id, a]));
  }
  catch(e){ newApps.data = {}; newApps.gone = {}; }
}
const newPerson = a => ({id:a.farmer_id, name:a.name, short:a.short, age:a.age, village:a.village.village,
                         district:a.village.district || "", state:a.village.state, isNew:true, fields:null, ha:null, prev:null});
const person = plot => isNewId(plot) ? ((a => a ? newPerson(a) : null)(newApps.data[plot] || newApps.gone[plot]))
  : people.data && people.data.blocks ? people.data.blocks[plot] || null : null;
/* A case's page: a block's case file, or a new applicant's page. */
const caseHref = id => isNewId(id) ? `#/new/${encodeURIComponent(id)}` : `#/field/${encodeURIComponent(id)}`;

/* A field's name (2026-11-22): its farmer's, with a number only when they have more than one ("Rosli's field 2").
 * A field keeps a number when nobody can lend on it under a name (Arielle, 23 Nov):
 *   - no farmer: outside the lender's blocks, or no current holder ("Unclaimed field d00001-3");
 *   - its block is held back, as a new applicant's held-back block is ("Field 0027-3"): no decision is made on it.
 * A defaulted borrower would join these, but no repayment record exists in this prototype to tell.
 * k: the field's number on the farm, n: how many the farm has. */
const fieldNo = (owner, k) => `${String(owner || "").replace(/^mada_/, "").replace(/^new_/, "N")}-${k}`;
function heldBack(owner){
  if (isNewId(owner)){ const a = newApps.data[owner]; return !!(a && a.block && a.block.route !== "auto"); }
  const p = state.portfolio && state.portfolio.plots.find(x => x.plot === owner);
  return !!(p && p.route !== "auto");
}
function fieldName(owner, k, n){
  if (!person(owner)) return `Unclaimed field ${fieldNo(owner, k)}`;
  if (heldBack(owner)) return `Field ${fieldNo(owner, k)}`;
  /* numbered whenever the block has outlines of its own, so a saved field and an outline never share a name */
  const own = !isNewId(owner) && (person(owner).fields || 0) > 0;
  return `${whoShort(owner)}’s field${n > 1 || own ? ` ${k}` : ""}`;
}
/* The same, short, for a label on a map. */
function fieldTag(owner, k, n){
  if (!person(owner) || heldBack(owner)) return fieldNo(owner, k);
  return n > 1 ? `${whoShort(owner)} ${k}` : whoShort(owner);
}
/* One of the project's outlines (mada_0002__s7): its farmer is its block's, its number the outline's. */
const outlineNo = f => +String(f).split("__s")[1];
const outlineOwner = f => String(f).split("__")[0];
const outlineName = (f, n) => { const o = outlineOwner(f), p = person(o); return fieldName(o, outlineNo(f), n ?? (p && p.fields) ?? 2); };
const outlineTag = (f, n) => { const o = outlineOwner(f), p = person(o); return fieldTag(o, outlineNo(f), n ?? (p && p.fields) ?? 2); };

/* The case's name as text: the farmer's name, their ID when names are hidden, the block when there is no farmer. */
const whoName = plot => { const p = person(plot); return !p ? plot : namesOn() ? p.name : p.id; };
const whoShort = plot => { const p = person(plot); return !p ? "The farmer" : namesOn() ? p.short : p.id; };
const prevName = p => p && p.prev ? (namesOn() ? p.prev.name : p.prev.id) : "";

/* A list row's name: the person, with the block and village on hover (and read out to a screen reader, pre-UAT 25 Nov). */
function whoCell(plot){
  const p = person(plot);
  if (!p) return `<span class="mono">${esc(plot)}</span>`;
  const tip = `${p.isNew ? "New applicant" : `Block ${plot}`}${p.village ? `, near ${p.village}` : ""}`;
  return namesOn() ? `<span class="who" title="${esc(tip)}">${avatar(plot, "sm")}<span class="who-n">${esc(p.name)}</span><span class="sr">, ${esc(tip)}</span></span>`
    : `<span class="who mono" title="${esc(tip)}">${avatar(plot, "sm")}<span class="who-n">${esc(p.id)}</span><span class="sr">, ${esc(tip)}</span></span>`;
}

/* Search text for a case: block, farmer ID, village, and the name when names are shown. */
function whoSearch(plot){
  const p = person(plot);
  return [plot, p && p.id, p && p.village, p && p.district, p && namesOn() && p.name].filter(Boolean).join(" ");
}

/* The officer's fields per case (/api/officer-fields, saved.js): when an officer has saved a farmer's fields, the
 * farm is theirs (count and area), labelled as the officer's; otherwise the project's outlines inside the block. */
const officerFarms = {data:{}};
async function loadOfficerFarms(){
  if (window.CANOPY_STATIC) return;
  try { officerFarms.data = await getJSON("/api/officer-fields"); } catch(e){ officerFarms.data = {}; }
}
const officerFarm = plot => officerFarms.data[plot] || null;
const farmText = (n, ha) => `${n} field${n === 1 ? "" : "s"}, ${fmt(ha, 1)} ha`;

/* The case page's line under the name: age and village, then their land. */
/* The case page's lines under the name: age, then their land with the village it is near (10 Dec: the village
 * moved onto the land line, as it is where the fields are, not where the farmer lives). */
/* 12 Dec: a new applicant's phone and home address sit on the age line (extra); who added them is in History. */
const homeOf = {};   /* new applicant id -> home address, so the land line need not repeat its village */
function whoLine(plot, extra = []){
  const p = person(plot);
  if (!p) return "";
  return `${namesOn() ? `<p class="case-who">${[`Age ${p.age}`, ...extra].map(x => `<span>${x}</span>`).join("")}</p>` : ""}<p class="case-land" id="case-land">${landLine(plot)}</p>`;
}
function landLine(plot){
  const p = person(plot) || {}, o = officerFarm(plot);
  /* say whose count it is: the officer's saved fields (whole outlines, outside the block too) or the outlines found in the
   * block (pre-UAT 25 Nov: the two swapped with no label) */
  const blk = isNewId(plot) ? "" : esc(plot);
  const known = p.village && namesOn() && (homeOf[plot] || "").toLowerCase().includes(p.village.toLowerCase());
  const near = p.village && !known ? `, near ${esc(p.village)}${p.state ? `, ${esc(p.state)}` : ""}` : "";
  return landBits(plot, p, o, blk) + (o || p.fields || blk ? near : "");
}
function landBits(plot, p, o, blk){
  if (o) return `<span title="Fields an officer saved to this case, whole outlines, any outside the block included">${isNewId(plot) ? "" : "Officer’s fields: "}${farmText(o.n, o.ha)}</span>${blk ? `. Block ${blk}` : ""}`;
  if (p.fields) return `<span title="Field outlines found in the block, the land inside the block only">${farmText(p.fields, p.ha)} in ${blk ? `block ${blk}` : "the block"}</span>`;
  return blk ? `Block ${blk}` : "No fields saved yet";
}

/* Initials in a circle: a face for the case without inventing one. Names hidden: a plain person mark. */
const PERSON_SVG = `<svg viewBox="0 0 16 16" width="55%" height="55%" aria-hidden="true" fill="currentColor"><circle cx="8" cy="5.2" r="3"/><path d="M2.2 14.5c.6-3.1 3-4.8 5.8-4.8s5.2 1.7 5.8 4.8z"/></svg>`;
function initials(plot){
  const p = person(plot);
  if (!p) return "";
  /* words that start with a letter only: "(edited)" or "-" never become an initial (pre-UAT 25 Nov) */
  const w = p.name.replace(/\([^)]*\)/g, " ").replace(/\b(bin|binti|a\/l|a\/p|Mohd)\b/g, " ").split(/\s+/).filter(x => /^\p{L}/u.test(x));
  return w.length ? (w[0][0] + (w.length > 1 ? w[w.length - 1][0] : "")).toUpperCase() : "?";
}
function avatar(plot, size = "lg"){
  if (!person(plot)) return "";
  return `<span class="av av-${size}" aria-hidden="true">${namesOn() ? esc(initials(plot)) : PERSON_SVG}</span>`;
}

/* A map pop-up's title. */
const whoTip = plot => { const p = person(plot); return p ? `<b>${esc(whoName(plot))}</b><br><span class="mono">${esc(plot)}</span>` : `<b>${esc(plot)}</b>`; };
