/* Project Canopy — lender view (dashboard v2).
 * Read-only. Two pages: the Portfolio, one page with the map, the queue and each block's case file
 * (workbench.js), and How it's built, the experimental page. Plain JS + inline SVG; Leaflet and MapLibre for maps. */

const $root = document.getElementById("app");
/* Where a view draws: the Portfolio's right-hand column while it is open, otherwise the whole page. */
let $app = $root;
const SVGNS = "http://www.w3.org/2000/svg";

/* ---------- plain-language vocabulary ---------- */
const FEATURES = {
  cycles_per_year:             {name:"Seasons per year",               unit:"",       dp:2, mean:"How many crops the block grows a year. MADA's target is 2."},
  season_length_mean_days:     {name:"Average season length",          unit:"days",   dp:0, mean:"The usual number of days from the planting flood to the field drying after harvest."},
  season_length_std_days:      {name:"Season length variation",        unit:"days",   dp:1, mean:"How much the season length changes from one season to the next. Higher means less steady."},
  peak_amplitude_mean_db:      {name:"Average peak growth",            unit:"dB",     dp:2, mean:"How far the radar line climbs in a usual season. A taller climb means a fuller crop."},
  peak_amplitude_std_db:       {name:"Peak growth variation",          unit:"dB",     dp:2, mean:"How much that climb changes from season to season. Higher means good and poor seasons swing more."},
  growth_rate_mean_db_per_day: {name:"Growth speed",                   unit:"dB/day", dp:3, mean:"How fast the radar line climbs after planting: how quickly the crop gets going."},
  consistency_score:           {name:"Overall regularity",             unit:"of 1",   dp:2, mean:"How regular the whole cropping pattern is, combined into one number."},
  flood_anomaly_count:         {name:"Unexpected floods",              unit:"",       dp:0, mean:"Floods seen outside the plain's planting times."},
  n_canonical_events:          {name:"Seasons on record",              unit:"",       dp:0, mean:"Total cropping seasons seen since 2021."},
  observed_years:              {name:"Length of satellite record",     unit:"years",  dp:1, mean:"Identical for every block in this batch, so it cannot tell blocks apart."},
  calendar_synchrony_days:     {name:"Days off the irrigation schedule", unit:"days", dp:1, mean:"How many days, on average, the block plants away from the plain's irrigation schedule."},
  dip_depth:                   {name:"Radar dips",                     unit:"dB",     dp:1, mean:"The lowest radar reading in each half-year, over the last two years. Shallower dips mean more risk on this rule."},
  prior_missed:                {name:"Earlier seasons left unplanted",  unit:"",       dp:0, mean:"How many earlier seasons the block showed no planting, from its own record."},
};
/* Which way is better for each measurement (UAT 30 Nov, T1: colour what is worse than normal red and what is better
 * green, so deviations show at a glance). 1: higher is better, -1: lower is better; left out: neither. */
const FEATURE_GOOD = {cycles_per_year:1, season_length_std_days:-1, peak_amplitude_mean_db:1, peak_amplitude_std_db:-1,
  growth_rate_mean_db_per_day:1, consistency_score:1, flood_anomaly_count:-1, n_canonical_events:1, calendar_synchrony_days:-1,
  prior_missed:-1};
/* Better, worse or about typical: against the median of all blocks, ignoring gaps under a tenth of the range. */
function measVerdict(m){
  const g = FEATURE_GOOD[m.feature], span = m.pool_max - m.pool_min;
  if (!(span > 0) || m.constant_in_batch) return null;
  /* season length has no better side (it follows the rice variety), so it reads Longer / Shorter in grey (7 Dec) */
  if (!g){ const d0 = (m.value - m.pool_median) / span;
    return m.feature === "season_length_mean_days" ? (Math.abs(d0) < 0.1 ? {k:"typ", t:"Near median"} : {k:"typ", t:d0 > 0 ? "Longer" : "Shorter"}) : null; }
  const d = (m.value - m.pool_median) / span * g;
  return Math.abs(d) < 0.1 ? {k:"typ", t:"Near median"} : d > 0 ? {k:"good", t:"Better"} : {k:"bad", t:"Worse"};
}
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
  : {t:"Mid-range radar dips", d:""};
const heldShort = why => why.startsWith("no planting flood") ? "no planting in the last two seasons"
  : /^only 0 /.test(why) ? "no completed seasons" : /^only 1 /.test(why) ? "only 1 completed season"
  : /^its (square|block) is held back/.test(why) ? "block held back" : why;
/* What a lender should notice first about this block. */
const standsOut = p => {
  if (p.route !== "auto") return {t:"Held back", d:heldShort(p.route_reasons)};
  if (p.record) return {t:"Season record incomplete", d:`no seasons found ${gapSpan(p.record)}`};
  return dipFact(p.dip_pct);
};
const factHTML = f => `${esc(f.t)}${f.d ? ` <span class="sub">${esc(f.d)}</span>` : ""}`;

/* ---------- to-do list: what needs a person, most urgent first; follows the decline cut-off ----------
 * Read from the officers' decisions on the server (pre-UAT 25 Nov: it used a tick kept in one browser, so decided cases
 * stayed on everyone else's list). A case leaves once an officer approves or declines it; a field visit keeps it, in
 * its own group, until the visit is decided. The same list feeds the landing, the list's tab, Start and the case strip. */
const TODO_GROUPS = [["held", "Held back", "Inspect. No decision yet."], ["record", "Declined, record incomplete", "Check before acting."],
  ["declined", "Declined", "An officer confirms before the farmer is told."], ["visit", "Field visit pending", "Decide once the visit is done."]];
function todoGroup(p){
  const k = officerCall(p.plot);
  if (k === "approve" || k === "decline") return null;
  if (k === "visit") return "visit";
  const d = decisionFor(p);
  return d === "review" ? "held" : d !== "decline" ? null : p.record ? "record" : "declined";
}
function todoQueue(){
  const byRank = state.portfolio.plots.filter(todoGroup).sort((a, b) => (a.risk_rank ?? 0) - (b.risk_rank ?? 0));
  return TODO_GROUPS.flatMap(([g]) => byRank.filter(p => todoGroup(p) === g));
}
/* New applicants still waiting for an officer to approve or decline (a field visit keeps them waiting). */
const newUndecided = () => Object.values(newApps.data || {}).filter(a => !["approve", "decline"].includes(officerCall(a.id)));
/* Split by whether an officer can act now: one waiting on a field visit joins the visits at the end of the list. */
const newWaiting = () => newUndecided().filter(a => officerCall(a.id) !== "visit");
const newVisits = () => newUndecided().filter(a => officerCall(a.id) === "visit");
/* Everything on the To do list, in its order: new applicants, the book's cases, then every field visit pending. */
const todoAll = () => {
  const q = todoQueue(), nw = a => ({plot:a.id, isNew:true});
  return [...newWaiting().map(nw), ...q.filter(p => todoGroup(p) !== "visit"), ...newVisits().map(nw), ...q.filter(p => todoGroup(p) === "visit")];
};
const factHTMLPlain = f => f.t === "Season record incomplete" ? f.d[0].toUpperCase() + f.d.slice(1) : f.d ? `${f.t}, ${f.d}` : f.t;
/* Previous / next through the to-do list, on the case file of a block that is in it. */
function queueBar(name){
  const q = todoAll(), i = q.findIndex(p => p.plot === name);
  if (i < 0){   /* not on the list (an officer decided it, or the score approved it): offer the next case still to do */
    const next = q[0], k = officerCall(name);
    const why = k === "approve" || k === "decline" ? "Decided" : "No decision needed";
    return next ? `<nav class="queue-bar" aria-label="To-do list"><span><b>${why}.</b> <span class="sub">${q.length} still on the To do list</span></span>
      <span class="queue-acts"><a class="btn primary" href="${caseHref(next.plot)}">Next to do</a></span></nav>` : "";
  }
  const prev = q[i - 1], next = q[i + 1];
  return `<nav class="queue-bar" aria-label="To-do list">
    <span><b>To do ${i + 1} of ${q.length}</b></span>
    <span class="queue-acts">
      ${prev ? `<a class="btn" href="${caseHref(prev.plot)}">Previous</a>` : ""}
      ${next ? `<a class="btn" href="${caseHref(next.plot)}">Next</a>` : ""}
    </span></nav>`;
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
/* The policy comes from the server (pre-UAT 25 Nov), so every officer works to the same one; the online copy, with no
 * server, keeps it in the tab as before. seasonBook: the policy this season's loans were made under. */
async function loadPolicy(){
  if (window.CANOPY_STATIC) return;
  try {
    const P = await getJSON("/api/policy");
    state.approval = P.approval; state.withPhone = P.phone; wb.tranche = P.tranche;
    state.seasonBook = P.season_book; state.policyMeta = {at:P.at, by:P.by, log:P.log};
  } catch(e){}
}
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
    /* this season's book was decided under the season's own policy, whatever the intake policy is now */
    const sb = state.seasonBook, sbPhone = sb ? sb.phone && !!(phone.data && phone.data.applicants) : phoneOn();
    p.L_season = logit(p.p_distress) + (sbPhone && p.phone_shift != null ? p.phone_shift : 0);
  });
  [...scored].sort((a, b) => (b.L - a.L) || (a.sat_rank - b.sat_rank)).forEach((p, i) => p.risk_rank = i + 1);
  [...scored].sort((a, b) => (b.L_season - a.L_season) || (a.sat_rank - b.sat_rank)).forEach((p, i) => p.season_rank = i + 1);
}
const phoneTag = v => v == null ? "–" : phoneTypical(v) ? `<span class="sub">Little effect</span>`
  : `<span class="tag ${v > 0 ? "up" : "down"}">${v > 0 ? "Raises risk" : "Lowers risk"}</span>`;
const movedText = m => m === 0 ? "Same rank" : `${Math.abs(m)} place${Math.abs(m) === 1 ? "" : "s"} ${m > 0 ? "higher risk" : "lower risk"}`;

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
/* The score's decision when this season's loans were made (pre-UAT 25 Nov: a policy change re-decided loans already
 * paid out). The Monitor desk's book follows this; the Decide desk follows the policy in force now. */
function seasonDecision(p){
  if (p.route !== "auto") return "review";
  const sb = state.seasonBook, n = state.portfolio.n_scored;
  if (!sb) return decisionFor(p);
  return p.season_rank <= n - Math.round(n * sb.approval) ? "decline" : "approve";
}
/* The list's colour key (12 Nov): one colour per kind of row, the same family as the pills and the map.
 * Dashed = not decided yet (held back) or not settled (record incomplete / no flood seen yet). */
const KIND = {new:"k-new", decline:"k-decline", approve:"k-approve", review:"k-held", record:"k-record",
  "Falling behind":"k-behind", "Watch":"k-watch", "No planting flood yet":"k-noflood", "On track":"k-ontrack", "Not read this season":"k-held"};
const kindCls = k => KIND[k] || "";
const kindDot = k => KIND[k] ? `<i class="kdot ${KIND[k]}" aria-hidden="true"></i>` : "";
function decisionPill(d){
  const t = {approve:"Approve", decline:"Decline", review:"Held back"}[d];
  return `<span class="pill ${d}">${t}</span>`;
}

/* Risk band by rank share, the same cut-offs as the written report (narrative.RANK_BANDS). */
function band(rank, n){
  const q = rank / n;
  return q <= .10 ? {t:"Elevated", d:"riskiest 10%"} : q <= .30 ? {t:"Moderate", d:"next 20%"} : {t:"Low", d:"safest 70%"};
}
const bandText = (rank, n) => { const b = band(rank, n); return `${b.t} <span class="sub">(${b.d})</span>`; };
/* "About k in 100 blocks in this band had a bad season" on the hold-out (B2, 30 Oct): band rates, not a block's probability. */
/* A band's bad-season rate in testing, averaged over the test years: a share (0-1) for sums, whole % for text. */
function bandShare(t){
  const r = state.portfolio && state.portfolio.band_bad_rates && state.portfolio.band_bad_rates[t];
  if (!r) return null;
  const v = Object.values(r).map(x => x.rate);
  return v.reduce((a, b) => a + b, 0) / v.length;
}
const bandRate = t => { const s = bandShare(t); return s == null ? null : Math.round(s * 100); };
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
/* Leaflet finishes a zoom animation on a timer; if the lender has already left the case, the map is gone by then and
 * Leaflet throws. Skip that last step for a removed map (2026-11-20). */
if (typeof L !== "undefined"){
  const zoomEnd = L.Map.prototype._onZoomTransitionEnd;
  L.Map.prototype._onZoomTransitionEnd = function(){ if (this._mapPane) zoomEnd.call(this); };
}
function clearMaps(){ maps.forEach(m => { m.stop(); m.remove(); }); maps = []; if (typeof draw !== "undefined") draw = null; }
function setNav(view){
  document.querySelectorAll(".tabs a").forEach(a => a.dataset.view === view ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current"));
}
/* Toggletips (pre-UAT 25 Nov): a definition kept only in a title was out of reach by keyboard and touch. An element
 * with data-tip is focusable; hover, focus or a tap shows its text just under it; Esc hides it. */
const tipEl = Object.assign(document.createElement("div"), {className: "tip-pop", id: "tip-pop", hidden: true});
tipEl.setAttribute("role", "tooltip");
document.body.appendChild(tipEl);
let tipAt = null;
function tipShow(el){
  tipAt = el; tipEl.textContent = el.dataset.tip; tipEl.hidden = false;
  const r = el.getBoundingClientRect(), w = tipEl.offsetWidth;
  tipEl.style.left = `${Math.max(8, Math.min(r.left, innerWidth - w - 8)) + scrollX}px`;
  tipEl.style.top = `${r.bottom + scrollY + 6}px`;
  el.setAttribute("aria-describedby", "tip-pop");
}
const tipHide = () => { tipEl.hidden = true; tipAt = null; };
document.addEventListener("focusin", e => { const t = e.target.closest && e.target.closest("[data-tip]"); t ? tipShow(t) : tipHide(); });
document.addEventListener("focusout", tipHide);
document.addEventListener("mouseover", e => { const t = e.target.closest && e.target.closest("[data-tip]"); if (t) tipShow(t); else if (!document.activeElement || !document.activeElement.closest("[data-tip]")) tipHide(); });
document.addEventListener("keydown", e => { if (e.key === "Escape" && !tipEl.hidden){ tipHide(); } });
window.addEventListener("scroll", () => { if (tipAt && document.body.contains(tipAt)) tipShow(tipAt); else tipHide(); }, {passive: true});

/* On a narrow screen a time-series chart scrolls sideways: start it at the newest data, with a fade on the side that
 * has more (pre-UAT 25 Nov: 2024-26 were off-screen with no hint). Charts render late, so watch for them. */
new MutationObserver(() => {
  document.querySelectorAll(".chart-wrap:not([data-sx]):not(#wf)").forEach(w => {
    if (!w.firstElementChild) return;
    w.dataset.sx = "1";
    if (w.scrollWidth > w.clientWidth + 4){ w.scrollLeft = w.scrollWidth; w.classList.add("scrolls"); }
  });
  /* a wide table: a fade on the right while there is more to scroll to */
  document.querySelectorAll(".tbl-wrap:not([data-sx])").forEach(w => {
    if (!w.firstElementChild) return;
    w.dataset.sx = "1";
    const edge = () => w.classList.toggle("more-r", w.scrollLeft + w.clientWidth < w.scrollWidth - 4);
    edge(); w.addEventListener("scroll", edge, {passive: true});
  });
}).observe(document.getElementById("app"), {childList: true, subtree: true});
/* A form with unsaved changes (the new-applicant form) asks before the page moves away (pre-UAT 25 Nov). */
let leaveGuard = null;   /* {hash, dirty(), msg?, drop?()} */
window.addEventListener("beforeunload", e => { if (leaveGuard && leaveGuard.dirty()){ e.preventDefault(); e.returnValue = ""; } });
async function route(){
  if (leaveGuard){
    if (location.hash !== leaveGuard.hash && leaveGuard.dirty() && !confirm(leaveGuard.msg || "Leave this form? What you typed isn't saved.")){
      history.replaceState(null, "", leaveGuard.hash); return;
    }
    if (location.hash !== leaveGuard.hash){ if (leaveGuard.drop) leaveGuard.drop(); leaveGuard = null; }
  }
  routeTok++;
  clearMaps();
  const h = location.hash || "#/";
  const m = h.match(/^#\/field\/([^/]+)(\/2)?$/);   /* #/field/<block>/2: Step 2 of the case (pre-UAT 25 Nov) */
  const hw = h.match(/^#\/how\/([^/]+)(\/whatif)?$/);
  const hp = h.match(/^#\/phone(?:\/(.+))?$/);
  const hd = h.match(/^#\/plot(?:\/([^/]+)(?:\/([^/]+))?)?$/);
  const hdn = h.match(/^#\/done\/([^/]+)$/);   /* #/done/<case>: the confirmation after a decision is signed (25 Nov) */
  const hn = h.match(/^#\/new(?:\/(new_\d{4})(\/edit|\/2)?)?$/);   /* #/new: a new applicant; #/new/<id>[/edit]: their page */   /* #/plot/<block>[/<field id>]: a case's own fields, from the case */
  try {
    if (!state.portfolio){
      state.portfolio = await getJSON("/api/portfolio");
      if (state.approval == null) state.approval = state.portfolio.default_approval_rate ?? 0.97;
      try { phone.data = await getJSON("/api/mobile"); } catch(e){ phone.data = null; }
      try { people.data = await getJSON("/api/people"); } catch(e){ people.data = null; }
      await Promise.all([loadOfficerFarms(), loadNewApplicants(), loadOfficerCalls(), loadPolicy()]);
      try { state.refresh = await getJSON("/api/refresh"); } catch(e){ state.refresh = null; }
      try { state.stability = await getJSON("/api/stability"); } catch(e){ state.stability = null; }
      applyPhone();
      buildOptions();
    }
    /* Older addresses: the Map, Mid-season and Phone data tabs are now part of the two pages. */
    if (h === "#/map" || h === "#/map3d" || h === "#/season"){
      /* the Monitor desk only for a role that has it (pre-UAT 25 Nov: an Underwriter got a mix of both desks) */
      if (h === "#/season"){ if (ROLES[state.role].phase !== "decide") wb.phase = "monitor"; } else wb.view = h === "#/map" ? "2d" : "3d";
      wbSavePref(); wbTeardown(); location.replace("#/"); return;
    }
    if (hp){ location.replace(`#/how/${encodeURIComponent(hp[1] || defaultWhatIf())}/whatif`); return; }
    if (h === "#/guide"){ wbTeardown(); setNav(null); renderGuide(); window.scrollTo(0, 0); return; }
    if (h === "#/read-radar"){ wbTeardown(); setNav(null); window.scrollTo(0, 0); await renderRadarGuide(); return; }   /* how to read the radar chart (3 Dec) */
    if (h === "#/book" || h === "#/brief"){   /* the full table and the Season brief (book.js): Policy admin only */
      if (!isAdmin()){ wbTeardown(); setNav(null); notForRole(h === "#/book" ? "The full table" : "The season brief", "the Policy admin"); return; }
      wbTeardown(); setNav("portfolio"); wb.kind = h.slice(2);
      await (wb.kind === "book" ? renderBook() : renderBrief());
    } else if (hw){
      wbTeardown(); setNav("how");
      const name = decodeURIComponent(hw[1]);
      await (hw[2] ? renderWhatIf(name) : renderHow(name));
    } else {
      setNav("portfolio");
      if (m || (hn && hn[1] && hn[2] !== "/edit")){ caseStep.name = decodeURIComponent(m ? m[1] : hn[1]); caseStep.n = (m ? m[2] : hn[2]) ? 2 : 1; }
      if (m) await workbench("case", decodeURIComponent(m[1]));
      else if (hdn) await workbench("done", decodeURIComponent(hdn[1]));
      else if (hn) await workbench(hn[2] === "/edit" ? "new-edit" : "new", hn[1] || null);
      else if (hd){ plotEdit.id = hd[2] ? decodeURIComponent(hd[2]) : null; await workbench("plot", hd[1] ? decodeURIComponent(hd[1]) : null); }
      else await workbench("overview");
    }
    window.scrollTo(0, 0);
    afterRoute();
  } catch (e){
    $app.innerHTML = `<p class="error">This page couldn't load (${esc(e.message)}). Reload to try again; if it keeps failing, the dashboard's server may need restarting.</p>`;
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
  if (rates.length) s += `<p class="note">Bad-season rate: ${rates.map(([t, k]) => `${t} ~${k}%`).join(", ")}</p>`;
  document.getElementById("hist").innerHTML = s;
}

/* ---------- table search and paging (portfolio and this-season lists) ---------- */
/* Every word typed appears somewhere, in any order and spacing ("rosli hamid" finds Rosli bin Hamid). */
const matchesQuery = (name, q) => { const s = whoSearch(name).toLowerCase(); return q.toLowerCase().split(/\s+/).filter(Boolean).every(w => s.includes(w)); };
function pageSlice(rows, page){
  const last = Math.max(0, Math.ceil(rows.length / PAGE) - 1), pg = Math.min(Math.max(page, 0), last);
  return {page: pg, rows: rows.slice(pg * PAGE, pg * PAGE + PAGE)};
}
function drawPager(id, n, page, go){
  const el = document.getElementById(id), pages = Math.ceil(n / PAGE);
  if (pages <= 1){ el.innerHTML = n ? `<span class="sub">${n} block${n > 1 ? "s" : ""}</span>` : ""; return; }
  el.innerHTML = `<span class="sub">${page * PAGE + 1}–${Math.min(n, page * PAGE + PAGE)} of ${n}</span>
    <button class="chip" data-pg="${page - 1}" ${page === 0 ? "disabled" : ""} aria-label="Previous page">‹<span class="pg-w"> Previous</span></button>
    <span class="sub pg-n">Page ${page + 1} of ${pages}</span>
    <button class="chip" data-pg="${page + 1}" ${page === pages - 1 ? "disabled" : ""} aria-label="Next page"><span class="pg-w">Next </span>›</button>`;
  el.querySelectorAll("[data-pg]").forEach(b => b.addEventListener("click", () => go(+b.dataset.pg)));
}

/* ---------- maps ---------- */
/* Esri World Imagery pinned to the Wayback release of 2025-12-18 (release 13192), not the live basemap, which already
 * holds 2026 pictures over some blocks: the 2026 season stays sealed (E4). Tiles redirect to the release where each
 * one last changed, so nothing newer than 18 Dec 2025 can appear. */
const TILE_URL = "https://wayback.maptiles.arcgis.com/arcgis/rest/services/World_Imagery/WMTS/1.0.0/default028mm/MapServer/tile/13192/{z}/{y}/{x}";
const TILE_ATTR = "Imagery © Esri World Imagery Wayback (18 Dec 2025), Maxar, Earthstar Geographics";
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
/* The case map glides in to the block from a wider view (8 Dec); under "Reduce motion" it goes straight there. A later
 * fit (the plot outlines) waits for the glide to end instead of cutting it short. */
function fitGlide(m, b, o){
  /* a hidden map (case opened on Step 2) has no size to glide in, so it goes straight there */
  if (matchMedia("(prefers-reduced-motion: reduce)").matches || !m.getContainer().offsetWidth) return m.fitBounds(b, o);
  m.fitBounds(b, {...o, maxZoom:Math.max(6, o.maxZoom - 4), animate:false});
  m._gliding = true;
  setTimeout(() => {
    if (!maps.includes(m)){ m._gliding = false; return; }   /* the lender has left the case */
    if (!m.getContainer().offsetWidth){ m._gliding = false; m.fitBounds(b, o); if (m._afterGlide) { m._afterGlide(); m._afterGlide = null; } return; }
    m.once("moveend", () => { m._gliding = false; if (m._afterGlide) { m._afterGlide(); m._afterGlide = null; } });
    m.flyToBounds(b, {...o, duration:.9});
  }, 250);
}
/* ---------- case file ---------- */
let radarX = null;

/* In the Monitor desk's replay, the case stops at the replay date like the This season card does: the radar, the
 * season chips and the photos end there, so the rest of the replayed season and its verdict aren't on the page.
 * A planting seen before that date keeps its start; its band ends at the date. */
function asOfReplay(c){
  if (!monitoring() || !watchReplay()) return c;
  const cut = season.data.meta.archive_end, day = 864e5, t = new Date(cut).getTime();
  return {...c, cut, radar:c.radar.filter(r => r.date <= cut), history:c.history.filter(h => h.window_end <= cut),
    events:c.events.filter(e => e.transplant_date <= cut).map(e => {
      const left = (t - new Date(e.transplant_date).getTime()) / day;
      return e.length_days > left ? {...e, length_days:left, status:"still growing on " + cut} : e; })};
}

/* 10 Dec: one plain line under the map. The radar half is gone: the seasons view answers "is it farmed?". */
const LAND_TIP = "Checks the block is farmland, so the radar is reading crops and not houses, roads or trees. From the European Space Agency’s 2021 land-cover map.";
function landCheck(c){
  if (c.cropland_pct == null) return "";
  const ok = c.cropland_pct >= 95;
  return `<p class="land-line${ok ? "" : " warn"}">Farmland: ${fmt(c.cropland_pct, 1)}% of the block <button type="button" class="info" data-tip="${LAND_TIP}" aria-label="${LAND_TIP}">i</button></p>`;
}
function landCheckOld(c){
  const seasons = c.events.length;
  const rice = seasons >= 3;
  const crop = c.cropland_pct != null ? `${fmt(c.cropland_pct, 1)}%` : "–";
  return `<div class="checks">
    <div class="check"><span class="ck ${c.cropland_pct >= 95 ? "ok" : "warn"}"></span><div>
      <b>Land-cover map: ${crop} cropland</b>
      <span class="sub">ESA WorldCover 2021</span></div></div>
    <div class="check"><span class="ck ${rice ? "ok" : "warn"}"></span><div>
      <b>Radar: ${seasons} rice season${seasons === 1 ? "" : "s"} detected since 2021</b>
</div></div>
  </div>`;
}

async function loadTimelapse(c){
  const el = document.getElementById("tl");
  el.innerHTML = `<p class="loading">Loading imagery…</p>`;
  let m;
  try { m = await getJSON(`/api/plots/${encodeURIComponent(c.plot)}/imagery`); }
  catch (e){
    if (window.CANOPY_STATIC){ el.innerHTML = `<p class="note">Monthly photos for this block run only in the local version.</p>`; return; }
    el.innerHTML = `<p class="error">Couldn't load the photos: ${esc(e.message)}</p>`; return; }
  const seen = m.frames.filter(f => !c.cut || (f.date || f.month + "-01") <= c.cut);
  const frames = seen.filter(f => f.url);
  const total = seen.length;
  if (!frames.length){ el.innerHTML = `<p class="sub">No cloud-free images.</p>`; return; }
  el.innerHTML = `
    <div class="tl">
      <figure class="tl-frame"><img id="tl-img" alt="" width="320" height="320"><figcaption id="tl-cap"></figcaption></figure>
      <div class="tl-side">
        <div class="tl-controls">
          <button class="btn" id="tl-prev" type="button" aria-label="Previous photo">‹</button>
          <button class="btn" id="tl-play" type="button">Play</button>
          <button class="btn" id="tl-next" type="button" aria-label="Next photo">›</button>
        </div>
        <span class="sub" id="tl-count">${frames.length} of ${total} months cloud-free</span>
        <input type="range" id="tl-range" min="0" max="${frames.length - 1}" value="0" aria-label="Photo date" aria-describedby="tl-count">
        <div class="tl-guide">
          <b>Key</b>
          <span><i style="background:#3b4a5a"></i>Flooded</span>
          <span><i style="background:#5f8f3e"></i>Growing</span>
          <span><i style="background:#a08a5e"></i>Ripe, harvested or fallow</span>
          <span><i style="background:#9a9a9a"></i>Non-crop</span>
        </div>
      </div>
    </div>
    <div class="tl-strip" id="tl-strip">${frames.map((f, i) => `<button type="button" data-i="${i}" aria-label="${f.date}" tabindex="-1"><img src="${f.url}" alt="" loading="lazy" width="56" height="56"><span>${f.month}</span></button>`).join("")}</div>`;
  let i = 0, timer = null;
  const range = document.getElementById("tl-range"), img = document.getElementById("tl-img");
  const show = k => {
    i = (k + frames.length) % frames.length; const f = frames[i];
    img.src = f.url; img.alt = `Sentinel-2 photo of block ${c.plot} on ${f.date}`;
    document.getElementById("tl-cap").innerHTML = `<b>${f.date}</b>, ${Math.round(f.clear * 100)}% cloud-free over the block${seasonNote(c, f.date)}`;
    range.value = i; range.setAttribute("aria-valuetext", f.date);
    /* the strip is one Tab stop (the current photo); the slider and ‹ › cover the rest (pre-UAT 25 Nov) */
    document.querySelectorAll("#tl-strip button").forEach(b => { const on = +b.dataset.i === i; b.setAttribute("aria-current", String(on)); b.tabIndex = on ? 0 : -1; });
    const cur = document.getElementById("radar-cursor");
    if (cur && radarX){ const xx = radarX(f.date); cur.setAttribute("x1", xx); cur.setAttribute("x2", xx); cur.setAttribute("visibility", "visible"); }
  };
  range.addEventListener("input", () => show(+range.value));
  document.getElementById("tl-prev").addEventListener("click", () => show(i - 1));
  document.getElementById("tl-next").addEventListener("click", () => show(i + 1));
  document.querySelectorAll("#tl-strip button").forEach(b => b.addEventListener("click", () => show(+b.dataset.i)));
  document.getElementById("tl-strip").addEventListener("keydown", e => {
    const d = {ArrowRight:1, ArrowDown:1, ArrowLeft:-1, ArrowUp:-1}[e.key];
    if (!d) return;
    e.preventDefault(); show(i + d); document.querySelector(`#tl-strip [data-i="${i}"]`).focus();
  });
  const play = document.getElementById("tl-play");
  play.addEventListener("click", () => {
    if (timer){ clearInterval(timer); timer = null; play.textContent = "Play"; return; }
    play.textContent = "Pause"; timer = setInterval(() => show(i + 1), 900);
  });
  show(0);
}

/* the radar chart's key, in the heading's i button (7 Dec: the lead paragraph under the heading went) */
const RADAR_TIP = "Sentinel-1 radar sees through cloud, unlike the Sentinel-2 photos below. Each dot is one pass over the 250 m block. Two orbits each pass every 12 days, so there is a dot about every 6 days.";
const S2_TIP = "Meant as a secondary check only – plots can be obscured by clouds and give inaccurate results. Does not contribute to the score.";
function seasonNote(c, date){
  const h = c.history.find(w => date >= w.window_start && date <= w.window_end);
  if (!h) return "";
  if (h.excluded_from_training) return ", in a season left out of training";
  return h.distress ? `, <span style="color:var(--bad)">recorded as a bad season (${h.reasons.map(r => REASONS[r] || r).join(", ")})</span>` : ", recorded as a normal season";
}
/* Part 2: this applicant's six answers and prepaid history, what each did, and why they came out this way. */
function phonePart(c, app, parts, scored, inFold = false, whatIf = true){
  if (!app) return `<section class="card"><p class="note">No mobile data for this block.</p></section>`;
  const S = applicantShares(), used = phoneOn(), none = noPhoneData(app);   /* no smartphone: no push, so no effect to show (UAT 2 Dec) */
  const maxV = Math.max(...parts.map(x => Math.abs(x.v)), 1e-9);
  const rows = parts.map(({q, v}, i) => `${q.fmt && !(parts[i - 1] || {}).q?.fmt ? `<span class="ph-sep">Prepaid history, last 12 months</span>` : ""}
    <span class="ph-pn" data-ref="phone:${q.f}">${esc(q.q)}: <b>${esc(answerText(q, app))}</b></span>
    <span class="sub">${q.fmt ? "" : `${Math.round((S[q.f][app[q.f]] || 0) * 100)}% of applicants`}</span>
    ${!used ? "<span></span><span></span>" : none ? `<span class="sub" aria-label="No effect">—</span><span></span>` : phoneTypical(v) ? `<span class="sub">Little effect</span><span class="ph-bar ph-none"></span>`
      : `<span>${phoneTag(v)}</span><span class="ph-bar"><i style="width:${Math.abs(v) / maxV * 100}%;background:var(${v > 0 ? "--up" : "--down"})"></i></span>`}`).join("");
  return `<section class="${inFold ? "" : "card "}phone-part">
    <div class="ph-case${used ? "" : " no-effect"}">${rows}</div>
    ${inFold ? "" : `<div class="check"><span class="ck ${app.sim_other ? "warn" : app.phone_use_frequency === 0 ? "neutral" : "ok"}"></span><div>
      <b>SIM ${app.sim_other ? "registered to someone else" : app.phone_use_frequency === 0 ? "none: no phone" : "in the applicant's own name"}</b>
</div></div>`}
    <p class="note">% of applicants = how many of this season's applicants gave the same answer (not a weight).${scored && whatIf ? ` <a href="#/how/${encodeURIComponent(c.plot)}/whatif">Try other answers</a>` : ""}</p>
  </section>`;
}

/* Case files are read-only for a run, so each is fetched once. */
const caseCache = {};
async function getCase(name){
  return caseCache[name] || (caseCache[name] = await getJSON(`/api/plots/${encodeURIComponent(name)}/case`));
}
/* A case opens on Step 1 (Satellite); Step 2 is Mobile analytics. Both panes stay in the page so every chart and map
 * is drawn once; switching only shows one or the other. */
const caseStep = {name:null, n:1};
/* Outline the farmer's own field (2026-11-21): the plot check, opened on this case's block. Several farmers can share a
 * block; their own outline gives their own planting record. Not in the static copy, nor on the Monitor desk. */
const outlineBtn = name => window.CANOPY_STATIC || monitoring() ? ""
  : `<a class="btn outline-btn" href="#/plot/${encodeURIComponent(name)}">${PEN_SVG}Outline the farmer's field</a>`;
const PEN_SVG = `<svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round"><path d="M3 13l1-3.5 6.5-6.5 2.5 2.5L6.5 12z"/><path d="M9.5 4l2.5 2.5"/></svg>`;

function caseStepper(tag2 = "simulated"){
  const b = (k, t, tag) => `<button type="button" data-step="${k}" aria-current="${caseStep.n === k ? "step" : "false"}"><span class="sn">Step ${k}</span><span class="st">${t} <span class="tag">${tag}</span></span></button>`;
  return `<nav class="stepper" aria-label="Case steps">${b(1, "Satellite", "real data")}<span class="arr" aria-hidden="true">›</span>${b(2, "Mobile analytics", tag2)}</nav>`;
}
function setCaseStep(k){
  if (caseStep.n === k) return;
  caseStep.n = k;
  /* the step is in the address, so reload and Back keep it; replaceState doesn't re-route */
  const base = location.hash.replace(/\/2$/, "");
  if (/^#\/(field|new)\/[^/]+$/.test(base)) history.replaceState(null, "", base + (k === 2 ? "/2" : ""));
  document.querySelectorAll(".step-pane").forEach(el => el.hidden = +el.dataset.pane !== k);
  document.querySelectorAll(".stepper [data-step]").forEach(b => b.setAttribute("aria-current", +b.dataset.step === k ? "step" : "false"));
  const st = document.querySelector(".stepper");
  if (st && st.getBoundingClientRect().top < 0) st.scrollIntoView({block:"start"});
  if (k === 1) maps.forEach(m => m.invalidateSize());
  const back = document.getElementById("ask-back");   /* went back by the stepper instead */
  if (back && +back.dataset.to === k){ back.remove(); askClearLit(); askState.lit = null; askRedraw(); }
}

async function renderCase(name){
  const tok = routeTok;
  if (caseStep.name !== name){ caseStep.name = name; caseStep.n = 1; }
  if (!caseCache[name]) $app.innerHTML = `<p class="loading">Loading ${esc(whoName(name))}…</p>`;
  const full = await getCase(name);
  if (tok !== routeTok) return;   /* the lender has already moved on */
  let c = full;
  const P = state.portfolio;
  const scored = c.route === "auto";
  const pp = P.plots.find(p => p.plot === name);
  const d = decisionFor(pp);
  const app = applicant(name), parts = app ? phonePartsFor(app) : [];
  const topShap = scored ? [...c.contributions].filter(s => !isConstant(c, s.feature)).sort((a,b) => Math.abs(b.logodds) - Math.abs(a.logodds)).slice(0, 2) : [];

  /* the record-incomplete and held-back alerts are part of the case summary now (caseSummary, 4 Dec) */

  if (!season.data){ try { await loadSeason(); } catch(e){} }
  await loadOwnFields(name);
  if (monitoring()) await loadWatch();
  if (tok !== routeTok) return;
  const mon = monitoring();
  c = asOfReplay(full);
  const lastObs = c.radar.length ? c.radar.map(r => r.date).sort().pop() : null;
  $app.innerHTML = `
    <div class="case-head">
      <div class="intro case-id">${avatar(name)}<div>
        <h1>${person(name) ? `<span class="${namesOn() ? "" : "mono"}">${esc(whoName(name))}</span>` : `Block <span class="mono">${esc(c.plot)}</span>`} ${mon ? statusPill(seasonRow(pp).status) : `<span id="case-call">${callPill(officerCall(name), d, name)}</span>`}</h1>
        ${whoLine(name)}
      </div></div>
      <div class="case-act"><a class="btn" href="#/" title="Close (Esc)">✕ Close</a></div>
    </div>
    ${mon ? monQueueBar(name) + watchCard(name) : queueBar(name)}
    ${mon ? "" : caseSummary(c, pp, d, app, scored, name)}
    ${mon ? "" : caseStepper()}
    <div class="step-pane" data-pane="1"${mon || caseStep.n === 1 ? "" : " hidden"}>
    <section class="card step"><span class="n">1</span><div class="body">
      <h2>Location</h2>
            <div class="map-wrap"><div class="minimap" id="cmap"></div>
      <button type="button" class="info map-info" id="cmap-key" data-tip="The dashed line is the 250 m block. This farmer’s fields are outlined." aria-label="The dashed line is the 250 m block. This farmer’s fields are outlined." hidden>i</button></div>
      <p class="coords mono">${fmt(c.lat,5)}° N, ${fmt(c.lon,5)}° E</p>
      <div id="own-outline">${outlineBtn(name)}</div>
      ${landCheck(c)}
    </div></section>
    <section class="card step"><span class="n">2</span><div class="body">
      <h2>${mon ? "Past seasons from Sentinel-1 radar" : "Sentinel-1 radar time series"} <span class="sub">${mon && lastObs ? `until ${wbDate(lastObs)}` : `to ${lastObs || "–"}`}</span> <button type="button" class="info" data-tip="${RADAR_TIP}" aria-label="${RADAR_TIP}">i</button></h2>
      ${window.svSection ? svSection(c) : seasonCard(c)}
      <details class="more sv-full"><summary>Full radar record</summary>
        <div class="chart-wrap" id="radar"></div></details>
    </div></section>
    <details class="card fold" id="step3" open><summary><span class="n">3</span><span class="fold-t"><h2>Sentinel-2 monthly imagery <button type="button" class="info" data-tip="${S2_TIP}" aria-label="${S2_TIP}">i</button></h2></span></summary><div class="body">
      <div id="tl"><button class="btn" id="tl-load" type="button">Load monthly photos</button>
        </div>
    </div></details>
    ${mon ? `</div>
` : `
    <details class="card fold" id="step4" open><summary><span class="n">4</span><span class="fold-t"><h2>Measurements</h2><span class="sub">${c.measurements.length} indicators</span></span></summary><div class="body">
      <div class="meas" id="meas"></div>
    </div></details>
    ${scored ? `<details class="card fold" id="step5" open><summary><span class="n">5</span><span class="fold-t"><h2>Score drivers (against typical)</h2>${topShap.length ? `<span class="sub">${topShap.map(s => esc(fname(s.feature))).join("; ")}</span>` : ""}</span></summary><div class="body">
      <div class="chart-wrap" id="wf"></div>
    </div></details>
    ` : ""}
    <details class="card fold" id="step7" open><summary><span class="n">${scored ? 6 : 5}</span><span class="fold-t"><h2>Field scores</h2></span></summary><div class="body" id="plots">
      <p class="loading">Loading plots…</p>
    </div>${scored ? "" : `<div class="body">${heldFieldsNote(name)}</div>`}</details>
    <div class="stepnav"><span></span>
      <button type="button" class="btn primary" data-step="2">Next: Mobile analytics</button></div>
    </div>
    <div class="step-pane" data-pane="2"${caseStep.n === 2 ? "" : " hidden"}>
    ${mobileStep(c, pp, d, app, parts, scored)}
    ${mon ? "" : decideSection(c, pp, d, app, parts, scored)}
    <div class="stepnav"><button type="button" class="btn" data-step="1">Back: Satellite</button></div>
    </div>
    `}
    ${mon ? `<details class="card fold nonum" id="step6" open><summary><span class="fold-t"><h2>Case notes</h2></span></summary><div class="body" id="notes">
      <p class="loading">Loading notes…</p>
    </div></details>` : ""}
    ${historyFold(name)}`;

  if (mon) wireWatch(name);
  wireHistory(name);
  document.querySelectorAll("[data-step]").forEach(b => b.addEventListener("click", () => {
    setCaseStep(+b.dataset.step); document.querySelector(`.stepper [data-step="${caseStep.n}"]`).focus({preventScroll:true}); }));
  document.querySelectorAll("[data-goto]").forEach(b => b.addEventListener("click", () => {
    setCaseStep(2); const t = document.getElementById(b.dataset.goto);
    if (t){ t.scrollIntoView({behavior:"smooth", block:"start"}); t.setAttribute("tabindex", "-1"); t.focus({preventScroll:true}); } }));
  if (!mon) wireDecide(name);
  if (document.getElementById("topups")) drawTopups(c);
  document.querySelectorAll("[data-jump]").forEach(b => b.addEventListener("click", () => document.getElementById(b.dataset.jump).scrollIntoView({behavior:"smooth"})));
  const caseMap = drawCaseMap(c);
  drawRadar(c);
  wireSeasons();
  document.getElementById("tl-load").addEventListener("click", async () => { await loadTimelapse(c); const r = document.getElementById("tl-range"); if (r) r.focus(); });
  if (!mon){ drawMeasurements(c); if (scored) drawContributions(c); }
  renderPlots(c, caseMap);
  renderOwnOutline(c.plot, caseMap);
  renderNotes(c.plot);
}

/* The verdict on each season, kept apart from the chart: the chart shows what the radar saw, these chips say what
 * was concluded. Twice a year the whole plain plants in one wave; each chip answers "did this block plant in that wave,
 * and did the crop come up properly?" Pointing at a chip lights up its wave on the chart. */
const SEASON_VERDICT = {missed_season:["not planted", "✗"], amplitude_shortfall:["weak crop", "!"], flood_damage:["flood damage", "!"]};
/* A link to a part of the same page: scrolls to it (the page's own links are routes, so no #anchors). */
document.addEventListener("click", e => {
  const j = e.target.closest && e.target.closest("[data-jump]");
  if (!j) return;
  const el = document.getElementById(j.dataset.jump);
  if (el){ e.preventDefault(); el.scrollIntoView({behavior:"smooth", block:"center"}); }
});

/* The book's risk bands by rank share (narrative.RANK_BANDS): Elevated = riskiest 10%, Moderate = next 20%, Low = the rest. */
const RISK_BANDS = [{k:"low", t:"Low", from:0.30}, {k:"mod", t:"Moderate", from:0.10}, {k:"elev", t:"Elevated", from:0}];
const bandOf = share => RISK_BANDS.find(b => share > b.from) || RISK_BANDS[2];

/* Section 5 on a held-back block (UAT 30 Nov, T1: it asked for an outline that was already there). */
function heldFieldsNote(name){
  const r = ownFields[name], n = r && r.fields ? r.fields.length : 0;
  if (n) return `<p class="note">The ${n === 1 ? "field" : `${n} fields`} outlined for this farmer ${n === 1 ? "has its" : "have their"} own field rank: see <button type="button" class="linkish" data-jump="own-outline">Officer’s fields</button> under Location.</p>`;
  return outlineBtn(name) ? `<p class="note">Outline the farmer's own field to read its planting record and field rank.</p>${outlineBtn(name)}` : "";
}

/* The case's summary, first on the page (UAT T3, 4 Dec: "summary of the scoring recommendation and why" before the
 * detail; T1 on 30 Nov also needed help to find the decision). What the score recommends, up to three plain reasons
 * taken from the evidence further down (the season record, the radar stretch that moved the score most, the phone data),
 * what happens next, and a way straight to the decision. Underwriter desk only. */
/* The risk band in the summary (5 Dec, option 1b): a small copy of the Outcome card's dial, with the band in words. */
function csumDial(pp, scored){
  const n = state.portfolio.n_scored, nd = nDeclined();
  if (!scored) return `<div class="dial csum-dial"><svg viewBox="0 0 300 186" role="img" aria-label="Not rated: held back">${dialSVG(0, null, true, nd / n)}</svg></div><span class="csum-band">Not rated</span>`;
  const rank = pp.risk_rank, band = bandOf(rank / n), t = Math.min(.995, Math.max(.005, 1 - rank / n));
  return `<div class="dial csum-dial"><svg viewBox="0 0 300 186" role="img" aria-label="${band.t} risk, rank ${rank} of ${n}">${dialSVG(t, null, false, nd / n)}</svg></div><span class="csum-band">${band.t} risk</span>`;
}
function caseSummary(c, pp, d, app, scored, name){
  const n = state.portfolio.n_scored, nd = nDeclined(), k = officerCall(name), reasons = [];
  /* numbered (5 Dec: the arrows left the reasons ragged); the number's colour follows the direction, which each reason
   * also says in words: purple raises the risk, green lowers it, grey neither */
  const why = (dir, t) => reasons.push({dir, t});
  /* the season record: the bad seasons by name, or that every season was normal */
  const counted = c.history.filter(h => !h.excluded_from_training), bad = counted.filter(h => h.distress).reverse();   /* newest first */
  if (!scored && pp.route_reasons) why("check", `Held back: ${esc(heldShort(pp.route_reasons))}`);
  else if (c.record) why("check", `No seasons found ${esc(gapSpan(c.record))}`);
  const named = bad.slice(0, 3).map(h => `${esc((SEASON_VERDICT[h.reasons[0]] || [REASONS[h.reasons[0]] || "bad"])[0])} ${monthYear(h.window_start)}`);
  if (bad.length) why("up", window.svBadText ? `${counted.length - bad.length} of ${counted.length} seasons normal: ${svBadText(c.history)}`
    : `${bad.length} of ${counted.length} seasons went badly: ${named.join(", ")}${bad.length > 3 ? ` and ${bad.length - 3} more` : ""}`);
  else if (counted.length) why("down", `All ${counted.length} seasons on record were planted and grew normally`);
  /* the input that moved the score most */
  if (scored && c.contributions.length){
    const lp = logit(c.p_distress);
    /* skip a radar period that overlaps a bad season already named in reason 2, and take the next input (5 Dec) */
    const shown = bad.slice(0, 3), repeats = f => { if (!f.startsWith("radar_")) return false; const [, a0, b0] = f.split("_");
      return shown.some(h => h.window_start <= b0 && h.window_end >= a0); };
    const top = [...c.contributions].filter(r => !isConstant(c, r.feature) && !repeats(r.feature))
      .map(r => ({...r, pts:(c.p_distress - sigmoid(lp - r.logodds)) * 100})).sort((a, b) => Math.abs(b.pts) - Math.abs(a.pts))[0];
    if (top && Math.abs(top.pts) >= 0.5){
      /* credit-reason wording (5 Dec): "Largest adverse factor: Jun–Oct 2024 radar (+2.3 points)", points on the 0-100 score */
      const w = top.feature.startsWith("radar_") ? `${span(top.feature.split("_")[1], top.feature.split("_")[2])} radar` : esc(fname(top.feature));
      why(top.pts > 0 ? "up" : "down", `Largest ${top.pts > 0 ? "adverse" : "favourable"} factor: ${w} (${top.pts > 0 ? "+" : "−"}${Math.abs(top.pts).toFixed(1)} points)`);
    }
  }
  /* the phone data (simulated): how far it moved the farmer, or that it doesn't count */
  if (scored && phoneOn() && app){
    if (noPhoneData(app)) why("", `No smartphone: phone data not used`);
    else if (pp.sat_rank !== pp.risk_rank){
      const m = pp.sat_rank - pp.risk_rank;   /* > 0: moved towards rank 1, the riskiest */
      why(m > 0 ? "up" : "down", `Phone data (simulated): ${Math.abs(m)} place${Math.abs(m) === 1 ? "" : "s"} ${m > 0 ? "higher" : "lower"} risk`);   /* the Outcome card's words */
    }
  }
  const rec = d === "approve" ? ["approve", "Approve"] : d === "decline" ? ["decline", "Decline"] : ["review", "Held back"];
  const where = !scored ? ""
    : `Rank ${pp.risk_rank} of ${n}`;
  const next = k ? (decidedBy(name) || "An officer has decided.")
    : d === "approve" ? "No officer needed." : "";
  /* two columns (5 Dec, option B): the recommendation and the way to the decision on the left, the reasons on the right */
  return `<section class="card csum" aria-label="Summary">
    <div class="csum-l">
      <span class="k">Recommendation</span><b class="csum-v csum-${rec[0]}">${rec[1]}</b>${csumDial(pp, scored)}${where ? `<span class="sub">${where}</span>` : ""}
      <button type="button" class="btn${k || d === "approve" ? "" : " primary"}" data-goto="decide">${k ? "See the decision" : d === "approve" ? "Decision" : "Go to the decision"}</button>
    </div>
    <div class="csum-r">
      <span class="k">Reasons</span>
      ${reasons.length ? `<ol class="csum-why">${reasons.slice(0, 3).map((r, i) => `<li><span class="csum-n csum-n-${r.dir || "none"}"${r.dir === "up" ? ' title="Raises risk"' : r.dir === "down" ? ' title="Lowers risk"' : ""}>${i + 1}</span><span>${r.t}</span></li>`).join("")}</ol>` : ""}
      ${next ? `<p class="csum-next">${next}</p>` : ""}
    </div>
  </section>`;
}
const SEASONS_TIP = "Rice on the MADA plain is planted twice a year, in two waves that follow the irrigation schedule. Each date is when a wave began, found from the radar of every block. Normal: this block was planted and grew well. Not planted: no planting showed on the radar. Weak crop: planted, but grew far less than usual. Flood damage: flooded while growing. Not counted: the late-2022 season, when radar readings were too sparse to judge.";
function seasonCard(c){
  const rows = c.history.map(h => {
    const v = h.excluded_from_training ? {k:"out", m:"–", t:"not counted"}
      : h.distress ? {k:"bad", m:(SEASON_VERDICT[h.reasons[0]] || ["bad", "✗"])[1], t:h.reasons.map(r => (SEASON_VERDICT[r] || [REASONS[r] || r])[0]).join(", ")}
      : {k:"ok", m:"✓", t:"normal"};
    return {at:h.window_start, html:`<button type="button" class="sv sv-${v.k}" data-season="season:${h.window_start}" data-tip="${esc(h.window_start)} to ${esc(h.window_end)}${h.excluded_from_training ? ": not counted, radar readings too sparse to judge" + (h.distress ? ` (radar: ${esc(h.reasons.map(r => REASONS[r] || r).join(", "))})` : "") : h.distress ? ": " + esc(h.reasons.map(r => REASONS[r] || r).join(", ")) : ""}"><b>${v.m}</b>${monthYear(h.window_start)}<span>${v.t}</span></button>`};
  });
  rows.sort((a, b) => a.at.localeCompare(b.at));
  const counted = c.history.filter(h => !h.excluded_from_training), ok = counted.filter(h => !h.distress).length;
  const k = !counted.length ? "" : ok === counted.length ? "good" : ok / counted.length < 0.75 ? "bad" : "";
  return `<div class="seasons"><div class="sv-h"><span class="k">Planting seasons <button type="button" class="info" data-tip="${SEASONS_TIP}" aria-label="${SEASONS_TIP}">i</button></span><span class="sub">${counted.length ? `${ok} of ${counted.length} normal` : "none detected"}</span>${k ? `<span class="mv mv-${k}">${k === "good" ? "All normal" : "Below normal"}</span>` : ""}</div>
    <div class="sv-row">${rows.map((r, i) => r.html.replace("<button ", `<button style="--d:${(.25 + i * .05).toFixed(2)}s" `)).join("")}</div></div>`;   /* --d: the chips arrive in turn (anim.css) */
}
function wireSeasons(){
  const lit = ref => { document.querySelectorAll("#radar .win-band.ask-lit").forEach(e => e.classList.remove("ask-lit"));
    if (ref){ const r = document.querySelector(`#radar [data-ref="${CSS.escape(ref)}"]`); if (r) r.classList.add("ask-lit"); } };
  document.querySelectorAll("[data-season]").forEach(b => {
    b.addEventListener("mouseenter", () => lit(b.dataset.season));
    b.addEventListener("focus", () => lit(b.dataset.season));
    b.addEventListener("mouseleave", () => lit(null));
    b.addEventListener("blur", () => lit(null));
  });
}

/* ---------- case notes: the officer's own write-up ----------
 * Saved on the server (api.py; data/notes/canopy.db); the saved online copy keeps them in this browser instead.
 * Append-only: saving again adds a new note, so earlier ones stay as the archive. */
const OFFICER_KEY = "canopy.officer", LOCAL_NOTES = "canopy.notes";
const officer = () => { try { return localStorage.getItem(OFFICER_KEY) || ""; } catch(e){ return ""; } };
/* The officer's name signs decisions, notes and fields. Asked once in the page, kept in this browser, changed under
 * Options › Your name (pre-UAT 25 Nov: a native prompt() that the in-page Officer boxes never learnt). */
function setOfficer(v){
  const was = officer();
  try { localStorage.setItem(OFFICER_KEY, v); } catch(e){}
  /* a box still holding the old name follows the change; one where another name was typed is left alone */
  document.querySelectorAll("input[name=author], #d-who").forEach(i => { if (!i.value.trim() || i.value.trim() === was) i.value = v; });
  signLines();
}
/* 12 Dec: one caption for who signs, on the New applicant page and above "Sign and finish". Any
 * [data-sign] element shows it. */
function signLine(){
  const who = officer();
  if (window.CANOPY_STATIC) return who ? `Signing as <b>${esc(who)}</b>.` : "You'll be asked for your name.";
  const link = `<button type="button" class="linkish" data-sign-opt>Options menu</button>`;
  return who ? `Signing as <b>${esc(who)}</b>. If this is not your name, please change it in the ${link}.`
    : `No name is set to sign this with. Please add yours in the ${link}.`;
}
function signLines(){ document.querySelectorAll("[data-sign]").forEach(el => { el.innerHTML = signLine(); }); }
document.addEventListener("click", e => {
  if (!e.target.closest || !e.target.closest("[data-sign-opt]")) return;
  e.stopPropagation(); optOpenSub = "me"; optionsOpen(true);
  const i = document.querySelector("#opt-panel [data-me-form] input"); if (i){ i.focus(); i.select(); }
}, true);
function askName(){
  return new Promise(done => {
    const d = document.createElement("dialog");
    d.className = "card name-dlg";
    d.setAttribute("aria-labelledby", "name-dlg-h");
    d.innerHTML = `<form method="dialog"><h2 id="name-dlg-h">Your name</h2>
      <p class="sub">Signs this and goes in the case history. Change it later under Options › Your name.</p>
      <input name="me" maxlength="60" autocomplete="name" required placeholder="e.g. Aisyah Rahman" aria-label="Your name">
      <p class="error" role="alert"></p>
      <div class="own-acts"><button class="btn primary" value="ok">Sign</button><button type="button" class="btn ghost" data-no>Cancel</button></div></form>`;
    document.body.appendChild(d);
    const f = d.querySelector("form"), inp = f.me, back = document.activeElement;
    let v = "";
    f.addEventListener("submit", e => {
      v = inp.value.trim();
      if (v.length < 2){ e.preventDefault(); d.querySelector(".error").textContent = "Enter your name."; inp.focus(); }
    });
    d.querySelector("[data-no]").addEventListener("click", () => { v = ""; d.close(); });
    d.addEventListener("close", () => { d.remove(); if (back && back.focus) back.focus(); if (v) setOfficer(v); done(v); });
    d.showModal(); inp.focus();
  });
}
async function officerName(){ return officer() || await askName(); }
const localNotes = () => { try { return JSON.parse(localStorage.getItem(LOCAL_NOTES)) || []; } catch(e){ return []; } };
const noteTime = iso => { const d = new Date(iso); return `${d.getDate()} ${MONTHS[d.getMonth()]} ${d.getFullYear()}, ${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`; };
/* ---------- a case's history (pre-UAT 25 Nov): every decision with who, when, what it replaced and why; notes; and
 * the officer's fields saved, adjusted and removed; for a new applicant also its own log. Loaded when opened. ---------- */
const historyFold = name => window.CANOPY_STATIC ? "" : `<details class="card fold nonum" id="case-hist"><summary><span class="fold-t"><h2>History</h2></span></summary><div class="body" id="hist-body"><p class="loading">Loading…</p></div></details>`;
function wireHistory(name, log){
  const d = document.getElementById("case-hist");
  if (!d) return;
  d.addEventListener("toggle", async () => {
    if (!d.open) return;
    const body = document.getElementById("hist-body"), get = u => getJSON(u).catch(() => null);
    const [cs, ns, os, ms] = await Promise.all([get(`/api/plots/${encodeURIComponent(name)}/calls`), get(`/api/plots/${encodeURIComponent(name)}/notes`),
                                            get(`/api/plots/${encodeURIComponent(name)}/outlines`), get(`/api/plots/${encodeURIComponent(name)}/monitor`)]);
    const word = k => k ? CALL_DONE[k] : "no decision", ev = [];
    ((cs && cs.calls) || []).forEach(c => ev.push([c.at, c.author, c.call ? `Decision: ${word(c.call)}${c.was ? ` (was ${word(c.was).toLowerCase()})` : ""}`
      : `Decision withdrawn (was ${word(c.was).toLowerCase()})`, c.reason]));
    ((ns && ns.notes) || []).forEach(n => ev.push([n.saved_at, n.author, "Note", n.text.length > 140 ? n.text.slice(0, 140) + "…" : n.text]));
    [...((os && os.fields) || []), ...((os && os.past) || [])].forEach(f => {
      ev.push([f.saved_at, f.author, `${f.replaces ? "Field adjusted" : "Field saved"} (${(+f.area_ha).toFixed(2)} ha)`]);
      if (f.status === "removed" && f.ended_at) ev.push([f.ended_at, f.ended_by || "", `Field removed (${(+f.area_ha).toFixed(2)} ha)`]);
    });
    ((ms && ms.calls) || []).forEach(c => ev.push([c.at, c.author, `Call: ${monCallText(c)}`, c.note]));
    (log || []).forEach(e => ev.push([e.at, e.by, e.what]));
    ev.sort((a, b) => String(b[0]).localeCompare(String(a[0])));
    body.innerHTML = ev.length ? `<ol class="hist-list">${ev.map(([at, by, what, why]) => `<li><span class="sub">${noteTime(at)}</span>
      <span><b>${esc(what)}</b>${by ? `, ${esc(by)}` : ""}${why ? `<span class="hist-why">${esc(why)}</span>` : ""}</span></li>`).join("")}</ol>` : `<p class="sub">Nothing recorded yet.</p>`;
  });
}

const notesApi = {
  async list(plot){
    if (window.CANOPY_STATIC) return localNotes().filter(n => n.plot === plot).sort((a, b) => b.saved_at.localeCompare(a.saved_at));
    return (await getJSON(`/api/plots/${encodeURIComponent(plot)}/notes`)).notes;
  },
  async post(url, body){
    const r = await fetch(url, {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(body)});
    const j = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(j.detail || `Error ${r.status}`);
    return j;
  },
  async add(plot, author, text){
    if (!window.CANOPY_STATIC) return this.post(`/api/plots/${encodeURIComponent(plot)}/notes`, {author, text});
    const all = localNotes();
    all.push({id:Math.random().toString(36).slice(2, 14), plot, author, text, saved_at:new Date().toISOString()});
    localStorage.setItem(LOCAL_NOTES, JSON.stringify(all));
  },
};
async function renderNotes(plot){
  const el = document.getElementById("notes");
  if (!el) return;
  let notes;
  try { notes = await notesApi.list(plot); }
  catch(e){ el.innerHTML = `<p class="error">Couldn't load notes: ${esc(e.message)}</p>`; return; }
  if (!document.getElementById("notes")) return;
  if (isAdmin()){   /* read only: the notes, no form */
    el.innerHTML = notes.length ? `<ol class="note-list">${notes.map(n => `<li class="note-item">
      <div class="note-meta"><b>${esc(n.author)}</b> <span class="sub">${noteTime(n.saved_at)}</span></div>
      <p class="note-body">${esc(n.text)}</p></li>`).join("")}</ol>` : `<p class="sub">No notes yet.</p>`;
    return;
  }
  el.innerHTML = `
    <div class="note-form">
      <label for="note-text" class="sr">New note</label>
      <textarea id="note-text" rows="4" maxlength="5000" aria-label="Case note" placeholder="Summary, findings and recommendation for ${esc(person(plot) ? whoShort(plot) : plot)}"></textarea>
      <div class="note-acts"><span class="sub note-hint">Notes can't be deleted. To correct one, save a new note.</span><span class="error" id="note-err" role="alert"></span><button type="button" class="btn primary" id="note-save">Save note</button></div>
    </div>
    ${notes.length ? `<ol class="note-list">${notes.map(n => `<li class="note-item">
      <div class="note-meta"><b>${esc(n.author)}</b> <span class="sub">${noteTime(n.saved_at)}</span></div>
      <p class="note-body">${esc(n.text)}</p></li>`).join("")}</ol>` : `<p class="sub">No notes yet.</p>`}`;
  /* 12 Dec: no name box here; a note is signed with Options › Your name, asked for once if it isn't set */
  const err = document.getElementById("note-err");
  const btn = document.getElementById("note-save");
  btn.addEventListener("click", async () => {
    if (btn.disabled) return;   /* one save at a time: a double-click saved the note twice (pre-UAT 25 Nov) */
    const text = document.getElementById("note-text").value.trim();
    err.textContent = "";
    if (!text){ err.textContent = "Write a note first."; document.getElementById("note-text").focus(); return; }
    btn.disabled = true;
    const author = await officerName();
    if (!author){ btn.disabled = false; return; }   /* the name was cancelled: the note stays in its box */
    btn.textContent = "Saving…";
    try { await notesApi.add(plot, author, text); await renderNotes(plot); const t = document.getElementById("note-text"); if (t) t.focus(); }
    catch(e){ btn.disabled = false; btn.textContent = "Save note"; err.textContent = e.message === "Failed to fetch" ? "Couldn't reach the server. Check the connection and save again; your note is still here." : e.message; }
  });
}

/* ---------- step 6: plots inside the box (field layer, 2026-10-16) ---------- */
async function renderPlots(c, caseMap){
  const el = document.getElementById("plots");
  let r;
  try { r = await getJSON(`/api/plots/${encodeURIComponent(c.plot)}/fields`); }
  catch (e){ if (!el) return; el.querySelector(".loading").outerHTML = `<p class="note">Plot scores are not available: ${esc(e.message)}</p>`; return; }
  const lede = "";
  if (!r.fields.length){
    const none = "No field outlines for this block.";
    if (el) el.innerHTML = `${lede}<p class="note">${none}</p>`;
    if (caseMap){
      const key = document.getElementById("cmap-key");
      key.dataset.tip = none; key.setAttribute("aria-label", none);
      key.hidden = false;
    }
    return;
  }
  if (caseMap) addPlotsToCaseMap(caseMap, r);
  if (!el) return;
  const rows = r.fields.map(f => f.scored ? `<tr>
      <td class="num">${f.rank_in_square}</td>
      <td>${esc(outlineName(f.field, r.n_in_square))}</td>
      <td class="num">${fmt(f.area_ha, 2)} ha</td>
      <td class="num">${f.field_rank} of ${r.n_scored_total}</td>
      <td>${f.drivers.map(d => `${esc(fname(d.feature))} <span class="${d.logodds > 0 ? "dir-up" : "dir-down"}">${d.logodds > 0 ? "raises" : "lowers"}</span>`).join("; ")}</td>
    </tr>` : `<tr class="muted-row">
      <td class="num">–</td><td>${esc(outlineName(f.field, r.n_in_square))}</td><td class="num">${fmt(f.area_ha, 2)} ha</td>
      ${r.square_route === "auto" ? `<td colspan="2">Not scored: ${esc(heldShort(f.reason))}</td>` : `<td class="num">–</td><td>–</td>`}</tr>`).join("");
  el.innerHTML = `${lede}
    <div class="minimap" id="pmap2"></div>
    <div class="legend"><span><span class="ramp"><b style="background:var(--r1)"></b><b style="background:var(--r2)"></b><b style="background:var(--r3)"></b><b style="background:var(--r4)"></b><b style="background:var(--r5)"></b></span>lower → higher risk</span><span><i class="ring"></i>not scored</span></div>
    <div class="tbl-wrap"><table>
      <thead><tr><th title="1 = riskiest in the block">Order</th><th>Field</th><th>Area</th><th>Rank</th><th>Drivers</th></tr></thead>
      <tbody>${rows}</tbody></table></div>
`;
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
    lyr.bindTooltip(esc(outlineTag(f.field, r.n_in_square)), {permanent:true, direction:"center", className:"plot-num plot-name"});
    lyr.bindPopup(f.scored
      ? `<b>${esc(outlineName(f.field, r.n_in_square))}</b><br>${fmt(f.area_ha, 2)} ha<br>Order in block ${f.rank_in_square} of ${r.n_scored_in_square}<br>Rank ${f.field_rank} of ${r.n_scored_total} plots`
      : `<b>${esc(outlineName(f.field, r.n_in_square))}</b><br>Not scored: ${esc(heldShort(f.reason))}`);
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
  fitGlide(m, box, {padding:[90, 90], maxZoom:16});
  return {map:m, square};
}
/* The plot outlines arrive after the map is drawn; the page may have moved on by then. */
function addPlotsToCaseMap({map, square}, r){
  if (!maps.includes(map)) return;
  square.setStyle({weight:1.5, dashArray:"4 4"});
  const outlines = r.fields.map(f => L.geoJSON(f.geometry, {style:{color:"#f6d28b", weight:1.5, fillOpacity:0}})
    .bindTooltip(`${esc(outlineName(f.field, r.fields.length))}, ${fmt(f.area_ha, 2)} ha`)
    .on("click", () => {
      const fold = document.getElementById("step7");
      if (!fold) return;
      setCaseStep(1);
      fold.open = true;
      fold.scrollIntoView({behavior:"smooth"});
    })
    .addTo(map));
  const fit = () => map.fitBounds(L.featureGroup([square, ...outlines]).getBounds(), {padding:[20, 20], maxZoom:17});
  if (map._gliding) map._afterGlide = fit; else fit();
  if (savedLayer) savedLayer.bringToFront();   /* the officer's own outline stays on top */
  document.getElementById("cmap-key").hidden = false;
}

function drawRadar(c){
  if (window.svDraw && document.getElementById("sv-body")){ svDraw(c); return; }   /* 10 Dec: the seasons view (seasonview.js) */
  const W = CASE_TL.W, H = 290, pad = {l:CASE_TL.l, r:CASE_TL.r, t:14, b:56};
  const x = caseX;   /* shared with the top-up chart in Step 2 */
  const vals = c.radar.map(r => r.vh);
  const lo = Math.floor(Math.min(...vals)) - 1, hi = Math.ceil(Math.max(...vals)) + 1;
  const plotB = H - pad.b;
  const y = v => pad.t + (hi - v) / (hi - lo) * (plotB - pad.t);
  let s = `<svg class="chart" viewBox="0 0 ${W} ${H}" role="img" aria-label="Radar signal over time for block ${c.plot}, with detected plantings and bad seasons">`;
  for (let v = Math.ceil(lo); v <= hi; v += 2){
    s += `<line class="grid" x1="${pad.l}" x2="${W-pad.r}" y1="${y(v)}" y2="${y(v)}"/><text x="${pad.l-8}" y="${y(v)+4}" text-anchor="end">${v}</text>`;
  }
  s += `<text x="14" y="${(pad.t+plotB)/2}" transform="rotate(-90 14 ${(pad.t+plotB)/2})" text-anchor="middle"><title>Sentinel-1 VH backscatter, in decibels: higher = more crop, lower = water</title>Radar signal (dB)</text>`;
  for (let yr = 2021; yr <= 2026; yr++){
    const xx = x(`${yr}-01-01`);
    s += `<line class="axis" x1="${xx}" x2="${xx}" y1="${pad.t}" y2="${plotB}" stroke-dasharray="2 4"/><text x="${yearMid(yr)}" y="${plotB+18}" text-anchor="middle">${yr}</text>`;
  }
  /* A bad season tints the plot behind it, so "no planting seen here" reads straight off the chart. */
  c.history.forEach(h => { const bad = h.distress && !h.excluded_from_training;
    s += `<rect data-ref="season:${h.window_start}" class="win-band" x="${x(h.window_start)}" y="${pad.t}" width="${Math.max(3, x(h.window_end) - x(h.window_start))}" height="${plotB - pad.t}"><title>${monthYear(h.window_start)} season: ${h.excluded_from_training ? "left out of training" : bad ? "bad (" + h.reasons.map(r => REASONS[r] || r).join(", ") + ")" : "normal"}</title></rect>`; });
  c.events.forEach((e, i) => {
    const a = x(e.transplant_date), b = x(new Date(new Date(e.transplant_date).getTime() + e.length_days * 864e5));
    s += `<rect x="${a}" y="${pad.t}" width="${Math.max(2, b - a)}" height="${plotB - pad.t}" fill="var(--accent-soft)"><title>Detected season ${i+1}: planted ${e.transplant_date}, ${Math.round(e.length_days)} days, ${e.status}</title></rect>`;
    s += `<line x1="${a}" x2="${a}" y1="${pad.t}" y2="${plotB}" stroke="var(--accent)" stroke-width="1" opacity=".5"/>`;
  });
  const orbits = [...new Set(c.radar.map(r => r.orbit))];
  const shades = ["var(--ink)", "var(--faint)"];
  orbits.forEach((o, i) => {
    const pts = c.radar.filter(r => r.orbit === o);
    /* the line traces itself and each point appears at its place on the time axis (anim.css, 8 Dec) */
    s += `<polyline class="trace" pathLength="1" fill="none" stroke="${shades[i % 2]}" stroke-width="1" opacity=".35" points="${pts.map(r => `${x(r.date).toFixed(1)},${y(r.vh).toFixed(1)}`).join(" ")}"/>`;
    pts.forEach(r => s += `<circle class="pt" style="--d:${(x(r.date) / W * 1.3).toFixed(3)}s" cx="${x(r.date).toFixed(1)}" cy="${y(r.vh).toFixed(1)}" r="2.3" fill="${shades[i % 2]}"><title>${r.date}: ${r.vh.toFixed(1)} dB (${o.replace("_", " pass, orbit ")})</title></circle>`);
  });
  if (c.cut){ const cx = x(c.cut);
    s += `<rect x="${cx}" y="${pad.t}" width="${Math.max(0, W - pad.r - cx)}" height="${plotB - pad.t}" fill="var(--sunk)" opacity=".7"/>
      <line x1="${cx}" x2="${cx}" y1="${pad.t}" y2="${plotB}" stroke="var(--ink)" stroke-width="1.5"/><text x="${cx + 8}" y="${pad.t + 16}">not seen yet</text>`; }
  s += `<line class="axis" x1="${pad.l}" x2="${W-pad.r}" y1="${plotB}" y2="${plotB}"/>`;
  s += `<line id="radar-cursor" x1="0" x2="0" y1="${pad.t}" y2="${plotB}" stroke="var(--ink)" stroke-width="1.5" visibility="hidden"/>`;
  radarX = x;
  // legend
  const ly = H - 12;
  s += `<circle cx="${pad.l+4}" cy="${ly-4}" r="3" fill="var(--ink)"/><text x="${pad.l+12}" y="${ly}">${orbits[0] ? orbits[0].split("_")[0].toLowerCase() + " pass" : ""}</text>`;
  if (orbits[1]) s += `<circle cx="${pad.l+124}" cy="${ly-4}" r="3" fill="var(--faint)"/><text x="${pad.l+132}" y="${ly}">${orbits[1].split("_")[0].toLowerCase()} pass</text>`;
  s += `<rect x="${pad.l+250}" y="${ly-10}" width="14" height="10" fill="var(--accent-soft)" stroke="var(--accent)" stroke-width=".5"/><text x="${pad.l+270}" y="${ly}">planting detected</text>`;
  s += `</svg>`;
  document.getElementById("radar").innerHTML = s;
}

/* One line per measurement: this block, the median of all scored blocks, the block on the range of all blocks (dot)
 * against the median (tick), and Better / Worse / Typical in its own column (UAT round 1, 3 Dec: the pills under the
 * values made the rows ragged). */
function drawMeasurements(c){
  const W = 320, H = 22;
  let s = `<span class="hd">Measurement</span><span class="hd">This block</span><span class="hd">Median</span><span class="hd hd-span">Vs median</span>`;
  c.measurements.forEach((m, i) => {
    const f = FEATURES[m.feature] || {name:m.feature, unit:"", dp:2, mean:""};
    const flat = m.constant_in_batch || m.pool_max === m.pool_min, v = measVerdict(m);
    let strip;
    if (flat){
      strip = `<span class="flag">Same for every block</span>`;
    } else {
      const sx = x => 8 + (x - m.pool_min) / (m.pool_max - m.pool_min) * (W - 16);
      const vx = Math.max(8, Math.min(W - 8, sx(m.value)));
      strip = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(f.name)}: this block ${fmt(m.value,f.dp)}, median ${fmt(m.pool_median,f.dp)}, range ${fmt(m.pool_min,f.dp)} to ${fmt(m.pool_max,f.dp)}">
        <line x1="8" x2="${W-8}" y1="11" y2="11" stroke="var(--line)" stroke-width="5" stroke-linecap="round"/>
        <line x1="${sx(m.pool_median)}" x2="${sx(m.pool_median)}" y1="3" y2="19" stroke="var(--faint)" stroke-width="1.5"/>
        <circle cx="${vx}" cy="11" r="5.5" fill="var(${{good:"--green", bad:"--red"}[(v || {}).k] || "--soft"})" stroke="var(--surface)" stroke-width="1.5"/>
        <title>Range ${fmt(m.pool_min,f.dp)} to ${fmt(m.pool_max,f.dp)}, median ${fmt(m.pool_median,f.dp)}</title></svg>`;
    }
    if (i) s += `<span class="row-sep"></span>`;
    s += `<span class="nm" tabindex="0" data-tip="${esc(f.mean)}">${esc(f.name)}</span>
      <span class="vl">${fmt(m.value, f.dp)}${f.unit ? ` <span class="u">${f.unit}</span>` : ""}</span>
      <span class="mn">${flat ? "–" : fmt(m.pool_median, f.dp)}</span>
      <span class="ms-bar">${strip}</span>
      <span class="vd${v ? " vd-" + v.k : ""}">${v ? v.t : ""}</span>`;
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
  /* plain words for officers (pre-UAT 25 Nov): what raises or lowers the risk and by how much on the score's own
   * 0-100 scale, no raw score; a key says which colour is which */
  let s = `<p class="note wf-key"><span><i style="background:var(--up)"></i>raises risk</span><span><i style="background:var(--down)"></i>lowers risk</span></p>
    <svg class="chart" viewBox="0 0 ${W} ${H}" role="img" aria-label="What moves this block's score most: ${rows.slice(0, 3).map(r => `${fname(r.feature)} ${r.pts > 0 ? "raises" : "lowers"} it by ${Math.abs(r.pts).toFixed(1)} points`).join("; ")}">`;
  for (let v = -Math.floor(m / step) * step; v <= m; v += step) {
    s += `<line class="grid" x1="${x(v)}" x2="${x(v)}" y1="${top-6}" y2="${H-8}"/><text x="${x(v)}" y="${top-12}" text-anchor="middle">${v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(v)}${v ? " pts" : ""}</text>`;
  }
  rows.forEach((r, i) => {
    const yy = top + i * rowH, constant = isConstant(c, r.feature);
    const fill = constant ? "var(--muted)" : r.pts > 0 ? "var(--up)" : "var(--down)";
    const x1 = Math.min(x(0), x(r.pts)), w = Math.max(2, Math.abs(x(r.pts) - x(0)));
    s += `<text x="${labelW-12}" y="${yy+19}" text-anchor="end" style="fill:var(--ink)">${esc(fname(r.feature))}${constant ? " *" : ""}</text>
      <rect x="${x1}" y="${yy+6}" width="${w}" height="${rowH-12}" rx="3" fill="${fill}"><title>${esc(fname(r.feature))} ${r.pts > 0 ? "raises" : "lowers"} the risk score by ${Math.abs(r.pts).toFixed(1)} points against ${r.feature.startsWith("radar_") ? "the median reading on those dates" : "its average"}</title></rect>
      <text x="${x(Math.max(0, r.pts)) + 6}" y="${yy+19}">${r.pts >= 0 ? "+" : "−"}${Math.abs(r.pts).toFixed(1)} pts</text>`;
  });
  s += `<line x1="${x0}" x2="${x0}" y1="${top-6}" y2="${H-8}" stroke="var(--faint)"/></svg>`;
  if (rows.some(r => isConstant(c, r.feature))) s += `<p class="note">* Same for every block.</p>`;
  document.getElementById("wf").innerHTML = s;
}

/* A page this role can't open says so, instead of quietly showing the Portfolio (pre-UAT 25 Nov). */
function notForRole(what, who){
  $app.innerHTML = `<article class="guide"><h1>${esc(what)} is for ${esc(who)}</h1>
    <p>You're viewing as ${esc(ROLES[state.role].t)}. Pick another role in Options, or go back to your desk.</p>
    <p><a class="btn primary" href="#/">Back to the Portfolio</a></p></article>`;
  afterRoute();
}
function notFound(what){
  $app.innerHTML = `<article class="guide"><h1>Not found</h1><p>${what}</p>
    <p><a class="btn primary" href="#/">Back to the Portfolio</a></p></article>`;
  afterRoute();
}

/* After each page change (pre-UAT 25 Nov): the tab names the page, and keyboard and screen-reader users land on its
 * heading rather than back at the top of the list (not on the first load, so the page opens as before). */
let routedOnce = false;
function afterRoute(){
  /* the header's How it's built follows the case in view, else a scored worked example (pre-UAT 25 Nov) */
  const hl = document.querySelector('header a[data-view="how"], a[data-view="how"]'), hc = location.hash.match(/^#\/(?:field|how)\/(mada_\d{4})/);
  if (hl) hl.setAttribute("href", `#/how/${hc ? hc[1] : HOW_EXAMPLES[0]}`);
  const h = document.querySelector("#app h1");
  const nameEl = h && (h.querySelector(":scope > span:first-child") || h);   /* a case's name, not its pills */
  const name = nameEl ? nameEl.textContent.replace(/\s+/g, " ").trim() : "";
  document.title = name ? `${name} – Project Canopy` : "Project Canopy";
  if (routedOnce && h){ h.setAttribute("tabindex", "-1"); h.focus({preventScroll:true}); }
  routedOnce = true;
}
function announce(t){ const s = document.getElementById("sr-status"); if (s){ s.textContent = ""; setTimeout(() => { s.textContent = t; }, 30); } }
document.getElementById("skip").addEventListener("click", e => {
  e.preventDefault();   /* the address is the page's route, so the link must not change it */
  const t = document.querySelector("#app h1") || $app; t.setAttribute("tabindex", "-1"); t.focus();
});

/* ---------- boot ---------- */
loadPref();
wbLoadPref();
route();
