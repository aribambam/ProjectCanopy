/* Options menu and roles (2026-11-18). The decline rule, the phone switch and the second-tranche rule are policy, set
 * by the credit-policy team, so they live in an Options menu instead of on the officer's screen; the officer sees one
 * read-only policy line. Roles keep the desks apart (segregation of duties):
 *   Underwriter         Decide only (new applications, Check a new plot)
 *   Monitoring officer  Monitor only (loans already out)
 *   Policy admin        both desks, and the only role that can change policy
 * DEMO: the role is picked here and kept in this browser. A real deployment takes it from the lender's login. */

const ROLES = {
  underwriter: {t:"Underwriter", phase:"decide"},
  monitoring:  {t:"Monitoring officer", phase:"monitor"},
  admin:       {t:"Policy admin", phase:null},
};
const ROLE_KEY = "canopy.role";
/* The second opinion is a personal preference, not policy: any role can switch it off. Kept in this browser. */
const AI_KEY = "canopy.secondOpinion";
const aiOn = () => { try { return localStorage.getItem(AI_KEY) !== "off"; } catch(e){ return true; } };
const savedRole = () => { try { const r = localStorage.getItem(ROLE_KEY); return ROLES[r] ? r : "underwriter"; } catch(e){ return "underwriter"; } };
const isAdmin = () => state.role === "admin";

/* One status word for the data: refresh failures and model alarms first, then the input watch. */
function dataStatus(){
  const R = state.refresh, I = state.stability && state.stability.inputs, v = I && I.verdict;
  if (R && R.alarm) return {dot:"bad", t:"Model alarm"};
  if (R && R.state === "failed") return {dot:"bad", t:"Refresh failed"};
  if (v === "shifted") return {dot:"bad", t:"Inputs shifted"};
  if (v === "watch") return {dot:"hold", t:"Inputs: watch"};
  return {dot:"ok", t:"Data OK"};
}

const policyName = () => (POLICIES.find(([v]) => Math.abs(v - state.approval) < 1e-9) || [0, `${Math.round((1 - state.approval) * 100)}%`])[1];
const trancheName = () => TRANCHE_RULES.slice(0, wb.tranche).map(([, t]) => t.replace(/^\+ /, "")).join(", ");
/* Who is viewing, in the header next to Options. */
const EYE_SVG = `<svg viewBox="0 0 16 16" width="15" height="15" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.4"><path d="M1.5 8s2.4-4.5 6.5-4.5S14.5 8 14.5 8s-2.4 4.5-6.5 4.5S1.5 8 1.5 8z"/><circle cx="8" cy="8" r="2"/></svg>`;
function roleLine(){
  const el = document.getElementById("hdr-role");
  if (el) el.innerHTML = `${EYE_SVG}<span>${ROLES[state.role].t}</span><span class="sr">(viewing as)</span>`;
}

/* The menu: one row per setting showing its current value; a row pops out its choices to the side.
 * Policy rows only pop out for the Policy admin; for everyone else they show the value with a lock. */
const LOCK_SVG = `<svg viewBox="0 0 16 16" width="12" height="12" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.5"><rect x="3.5" y="7" width="9" height="6.5" rx="1.5"/><path d="M5.5 7V5a2.5 2.5 0 0 1 5 0v2"/></svg>`;
function optionsPanel(){
  const R = state.refresh, I = state.stability && state.stability.inputs;
  const item = (attr, v, t, on) => `<button type="button" role="menuitemradio" class="mo" ${attr}="${v}" aria-checked="${on}" aria-pressed="${on}"><span class="ck" aria-hidden="true">✓</span>${t}</button>`;
  const row = (key, label, value, items, locked) => `<div class="mi${locked ? " locked" : ""}" data-sub="${key}">
      <button type="button" class="mr" ${locked ? `aria-disabled="true" title="Set by the Policy admin"` : `aria-haspopup="menu" aria-expanded="false"`}>
        <span class="ml">${label}</span><span class="mv">${value}</span><span class="chev" aria-hidden="true">${locked ? LOCK_SVG : "›"}</span></button>
      ${locked ? "" : `<div class="msub card" role="menu" aria-label="${label}">${items}</div>`}</div>`;
  const lock = !isAdmin(), hasPhone = phone.data && phone.data.applicants;
  return `
    ${row("role", "Viewing as", ROLES[state.role].t, Object.entries(ROLES).map(([k, r]) => item("data-role", k, r.t, k === state.role)).join(""), false)}
    ${row("ai", "Second opinion", aiOn() ? "On" : "Off", item("data-ai", "on", "On", aiOn()) + item("data-ai", "off", "Off", !aiOn()), false)}
    ${people.data ? row("nm", "Names", namesOn() ? "Shown" : "Hidden", item("data-nm", "shown", "Shown", namesOn())
        + item("data-nm", "hidden", "Hidden", !namesOn()), false) : ""}
    <div class="msep" role="separator"></div>
    ${row("ap", "Decline", esc(policyName()), POLICIES.map(([v, t]) => item("data-ap", v, t, Math.abs(v - state.approval) < 1e-9)).join(""), lock)}
    ${hasPhone ? row("ph", "Score with", phoneOn() ? "Satellite + mobile" : "Satellite only",
        item("data-ph", 1, `Satellite + mobile <span class="tag sim">Simulated</span>`, phoneOn()) + item("data-ph", 0, "Satellite only", !phoneOn()), lock) : ""}
    ${row("tr", "Hold tranche for", esc(trancheName()), TRANCHE_RULES.map(([v, t]) => item("data-tr", v, `Hold for ${t.replace(/^\+ /, "+ ")}`, v === wb.tranche)).join(""), lock)}
    ${R || I ? `<div class="msep" role="separator"></div>${row("data", "Data", dataStatus().t,
        `<div class="mtext">${R ? `<span>Radar to ${wbDate(R.radar_to)}</span>${R.ran_at && !window.CANOPY_STATIC ? `<span>Last refresh ${wbDate(R.ran_at)}${R.state === "failed" ? " (failed)" : ""}</span>` : ""}` : ""}${I ? `<span>Inputs: ${MON_WORD[I.verdict].toLowerCase()}</span>` : ""}</div>`, false)}` : ""}
    ${window.CANOPY_STATIC || state.role === "monitoring" ? "" : `<div class="msep" role="separator"></div><a class="mr mlink" href="#/plot" data-close>Check a new plot</a>`}`;
}

function optionsSync(){
  updatePolicyButtons();
  document.querySelectorAll("#opt-panel [data-tr]").forEach(b => b.setAttribute("aria-pressed", String(+b.dataset.tr === wb.tranche)));
  /* Data status: only a small dot on Options when something needs a look; the words are in the Data row. */
  const s = dataStatus(), dot = document.getElementById("opt-dot"), btn = document.getElementById("opt-btn");
  if (dot){ dot.className = `wb-dot ${s.dot}`; dot.hidden = s.dot === "ok"; btn.title = s.dot === "ok" ? "" : s.t; }
  roleLine();
}

/* Which pop-out is open. Kept across a redraw, so choosing an item leaves its list in view with the new tick. */
let optOpenSub = null, optHoverT = null;
function optSub(mi){
  const p = document.getElementById("opt-panel");
  clearTimeout(optHoverT);
  p.querySelectorAll(".mi.open").forEach(x => { if (x !== mi){ x.classList.remove("open"); x.querySelector(".mr").setAttribute("aria-expanded", "false"); } });
  if (mi){ mi.classList.add("open"); mi.querySelector(".mr").setAttribute("aria-expanded", "true"); }
  optOpenSub = mi ? mi.dataset.sub : null;
}
function optionsOpen(on){
  const p = document.getElementById("opt-panel"), b = document.getElementById("opt-btn");
  if (on){ p.innerHTML = optionsPanel(); optionsSync(); const mi = optOpenSub && p.querySelector(`.mi[data-sub="${optOpenSub}"]:not(.locked)`); optSub(mi || null); }
  else { clearTimeout(optHoverT); optOpenSub = null; }
  p.hidden = !on; b.setAttribute("aria-expanded", String(on));
}

/* The role decides the desk: Underwriter → Decide, Monitoring officer → Monitor; only the Policy admin sees the switch. */
async function applyRole(){
  document.body.dataset.role = state.role;
  const want = ROLES[state.role].phase;
  if (want && wb.phase !== want){
    if (wbBuilt()) await wbSetPhase(want);
    else { wb.phase = want; wbSavePref(); }
  }
  optionsSync();
}

function buildOptions(){
  if (!state.role){ state.role = savedRole(); const want = ROLES[state.role].phase; if (want) wb.phase = want; }
  const bar = document.querySelector("header.bar");
  if (!bar || document.getElementById("opt-btn")) return;
  /* The Policy admin's desk switch sits at the top, in the header, so changing role never shifts the page. */
  bar.querySelector(".brand").insertAdjacentHTML("afterend", `<div class="hdr-phase" role="group" aria-label="Desk">
    <button type="button" data-phase="decide" title="Before planting">Decide</button><button type="button" data-phase="monitor" title="This season">Monitor</button></div>`);
  bar.insertAdjacentHTML("beforeend", `<div class="bar-r">
    <span class="hdr-role" id="hdr-role" title="Viewing as"></span>
    <div class="opt"><button type="button" class="btn opt-btn" id="opt-btn" aria-haspopup="true" aria-expanded="false" aria-controls="opt-panel">Options<i id="opt-dot" class="wb-dot" hidden></i></button>
      <div class="card opt-panel" id="opt-panel" role="dialog" aria-label="Options" hidden></div></div></div>`);
  const btn = document.getElementById("opt-btn"), panel = document.getElementById("opt-panel");
  btn.addEventListener("click", () => optionsOpen(panel.hidden));
  bar.querySelectorAll("[data-phase]").forEach(b => b.addEventListener("click", () => { if (isAdmin() && wbBuilt() && wb.phase !== b.dataset.phase) wbSetPhase(b.dataset.phase); }));
  /* composedPath: a click on a button the panel has just redrawn still counts as inside it */
  document.addEventListener("click", e => { if (!panel.hidden && !e.composedPath().some(n => n === panel || n === btn)) optionsOpen(false); });
  document.addEventListener("keydown", e => { if (e.key === "Escape" && !panel.hidden){ optionsOpen(false); btn.focus(); } });
  /* Hover opens a row's pop-out: at once when none is open, after a short wait when another is, and never while the
   * pointer is inside the open one (the diagonal from "Viewing as" to its list crosses the rows below it). */
  panel.addEventListener("pointerover", e => {
    if (e.pointerType === "touch") return;
    if (e.target.closest(".msub")){ clearTimeout(optHoverT); return; }
    const mi = e.target.closest(".mi");
    clearTimeout(optHoverT);
    if (!mi || mi.classList.contains("open")) return;
    const target = mi.classList.contains("locked") ? null : mi;
    optHoverT = setTimeout(() => optSub(target), panel.querySelector(".mi.open") ? 300 : 60);
  });
  panel.addEventListener("click", async e => {
    const b = e.target.closest("button, a");
    if (!b || b.disabled) return;
    if (b.dataset.close != null){ optionsOpen(false); return; }
    if (b.classList.contains("mr")){
      const mi = b.closest(".mi"); if (mi.classList.contains("locked")) return;
      optSub(mi.classList.contains("open") ? null : mi);
      return;
    }
    if (b.dataset.role){
      const was = state.role;
      state.role = b.dataset.role; try { localStorage.setItem(ROLE_KEY, state.role); } catch(err){}
      await applyRole();
      if (was !== state.role && wbBuilt() && wb.kind !== "overview"){ optionsOpen(false); location.hash = "#/"; return; }
      if (!isAdmin() && (wb.kind === "book" || wb.kind === "brief")){ optionsOpen(false); location.hash = "#/"; return; }
      if (wbBuilt() && wb.kind === "overview") landingPage();
      optionsOpen(true); return;
    }
    if (b.dataset.ai){
      try { localStorage.setItem(AI_KEY, b.dataset.ai); } catch(err){}
      if (wbBuilt() && wb.kind === "case" && wb.sel){ const y = window.scrollY; await renderCase(wb.sel); window.scrollTo(0, y); }
      optionsOpen(true); return;
    }
    if (b.dataset.nm){
      try { localStorage.setItem(NAMES_KEY, b.dataset.nm); } catch(err){}
      if (wbBuilt()){ wbQueue(); if (wb.kind === "case" && wb.sel){ const y = window.scrollY; await renderCase(wb.sel); window.scrollTo(0, y); } }
      bookRedraw();
      optionsOpen(true); return;
    }
    if (!isAdmin()) return;
    if (b.dataset.ap){ state.approval = +b.dataset.ap; wbPolicyChanged(); }
    else if (b.dataset.ph){ state.withPhone = b.dataset.ph === "1"; applyPhone(); wbPolicyChanged(); }
    else if (b.dataset.tr){
      wb.tranche = +b.dataset.tr; wbSavePref(); if (wbBuilt()) wbControls(); wbQueue();   /* no workbench on How, table or brief */
      if (wb.hero) wb.hero.restyle();
      if (wb.kind === "case" && wb.sel){ const y = window.scrollY; renderCase(wb.sel).then(() => window.scrollTo(0, y)); }
      else if (wb.kind === "overview" && monitoring()) monOverview();
    }
    if (wbBuilt() && wb.kind === "overview") landingPage();
    bookRedraw();
    optionsOpen(true);
  });
  document.body.dataset.role = state.role;
  optionsSync();
}
