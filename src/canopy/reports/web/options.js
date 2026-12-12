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
/* The reading guide on the radar seasons (how to read each season): a personal preference too, for officers who know it
 * by heart. 10 Dec. Hidden with a class on <html>, so nothing has to redraw. */
const GUIDE_KEY = "canopy.readingGuide";
const guideOn = () => { try { return localStorage.getItem(GUIDE_KEY) !== "off"; } catch(e){ return true; } };
const guideSet = on => { try { localStorage.setItem(GUIDE_KEY, on ? "on" : "off"); } catch(e){} document.documentElement.classList.toggle("guide-off", !on); };
document.documentElement.classList.toggle("guide-off", !guideOn());
/* Appearance (11 Dec): Auto follows the computer's light or dark setting; Light and Dark override it. A personal preference,
 * kept in this browser. The colours live in CSS (:root[data-theme]); index.html applies the saved choice before the page paints. */
const THEME_KEY = "canopy.theme", THEMES = {auto:"Auto", light:"Light", dark:"Dark"};
const themeGet = () => { try { const t = localStorage.getItem(THEME_KEY); return THEMES[t] ? t : "auto"; } catch(e){ return "auto"; } };
function themeSet(t){
  try { localStorage.setItem(THEME_KEY, t); } catch(e){}
  const html = document.documentElement;
  if (!matchMedia("(prefers-reduced-motion: reduce)").matches){ html.classList.add("an-theme"); setTimeout(() => html.classList.remove("an-theme"), 450); }
  if (t === "auto") delete html.dataset.theme; else html.dataset.theme = t;
}
const savedRole = () => { try { const r = localStorage.getItem(ROLE_KEY); return ROLES[r] ? r : "underwriter"; } catch(e){ return "underwriter"; } };
const isAdmin = () => state.role === "admin";

/* One status word for the data: refresh failures and model alarms first, then the input watch. */
function dataStatus(){
  const R = state.refresh, I = state.stability && state.stability.inputs, v = I && I.verdict;
  if (R && R.alarm) return {dot:"bad", t:"Model alarm"};
  if (R && R.state === "failed") return {dot:"bad", t:"Refresh failed"};
  if (v === "shifted") return {dot:"bad", t:"Inputs shifted"};
  if (v === "watch") return {dot:"hold", t:"Data OK, inputs on watch"};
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
  const item = (attr, v, t, on) => `<button type="button" class="mo" ${attr}="${v}" aria-pressed="${on}"><span class="ck" aria-hidden="true">✓</span>${t}</button>`;
  const row = (key, label, value, items, locked) => `<div class="mi${locked ? " locked" : ""}" data-sub="${key}">
      <button type="button" class="mr" ${locked ? `aria-disabled="true" title="Set by the Policy admin"` : `aria-expanded="false"`}>
        <span class="ml">${label}</span><span class="mv">${value}</span><span class="chev" aria-hidden="true">${locked ? LOCK_SVG : "›"}</span></button>
      ${locked ? "" : `<div class="msub card" role="group" aria-label="${label}">${items}</div>`}</div>`;
  const lock = !isAdmin(), hasPhone = phone.data && phone.data.applicants;
  return `
    ${row("role", "Viewing as", ROLES[state.role].t, Object.entries(ROLES).map(([k, r]) => item("data-role", k, r.t, k === state.role)).join(""), false)}
    ${row("ai", "AI opinion", aiOn() ? "On" : "Off", item("data-ai", "on", "On", aiOn()) + item("data-ai", "off", "Off", !aiOn()), false)}
    ${row("rg", "Reading guide", guideOn() ? "Shown" : "Hidden", item("data-rg", "on", "Shown", guideOn()) + item("data-rg", "off", "Hidden", !guideOn()), false)}
    ${row("th", "Appearance", THEMES[themeGet()], Object.entries(THEMES).map(([k, t]) => item("data-th", k, t, k === themeGet())).join(""), false)}
    ${people.data ? row("nm", "Names", namesOn() ? "Shown" : "Hidden", item("data-nm", "shown", "Shown", namesOn())
        + item("data-nm", "hidden", "Hidden", !namesOn()), false) : ""}
    ${window.CANOPY_STATIC ? "" : row("me", "Your name", officer() ? esc(officer()) : "Not set", `<form class="mname" data-me-form>
        <label><span class="sub">Sign your decisions and notes with this name:</span>
        <input name="me" maxlength="60" autocomplete="name" value="${esc(officer())}" placeholder="Your name"></label>
        <button type="submit" class="btn primary">Save</button></form>`, false)}
    <div class="msep" role="separator"></div>
    ${row("ap", "Decline", esc(policyName()), POLICIES.map(([v, t]) => item("data-ap", v, `${t} <span class="sub">${declinedAt(v)} declined</span>`, Math.abs(v - state.approval) < 1e-9)).join(""), lock)}
    ${hasPhone ? row("ph", "Score with", phoneOn() ? "Satellite + mobile" : "Satellite only",
        item("data-ph", 1, `Satellite + mobile <span class="tag sim">Simulated</span>`, phoneOn()) + item("data-ph", 0, "Satellite only", !phoneOn()), lock) : ""}
    ${state.policyMeta && state.policyMeta.by ? `<div class="mtext"><span>Policy last changed by ${esc(state.policyMeta.by)}, ${noteTime(state.policyMeta.at)}</span></div>` : ""}
    ${R || I ? `<div class="msep" role="separator"></div>${row("data", "Data", dataStatus().t,
        `<div class="mtext">${R ? `<span>Radar to ${wbDate(R.radar_to)}</span>${R.ran_at && !window.CANOPY_STATIC ? `<span>Last refresh ${wbDate(R.ran_at)}${R.state === "failed" ? " (failed)" : ""}</span>` : ""}` : ""}${I && I.verdict !== "watch" ? `<span>Incoming data: ${MON_WORD[I.verdict].toLowerCase()}</span>` : ""}</div>`, false)}` : ""}
    ${window.CANOPY_STATIC || state.role === "monitoring" ? "" : `<div class="msep" role="separator"></div><a class="mr mlink" href="#/plot" data-close>Check a new plot</a>`}`;
}

/* ---------- changing the policy (pre-UAT 25 Nov): a preview of what changes, then Apply; saved on the server with
 * who and when, for every officer. A decline or phone change applies to decisions from now on; this season's loans keep
 * the policy they were made under. ---------- */
const declinedAt = v => { const n = state.portfolio.n_scored; return n - Math.round(n * v); };
let optPending = null;
function policyPreview(c){
  const n = state.portfolio.n_scored, sb = state.seasonBook;
  const book = sb ? ` This season's loans keep the policy they were made under (${esc((POLICIES.find(([v]) => Math.abs(v - sb.approval) < 1e-9) || [0, ""])[1])}${sb.phone ? ", satellite + mobile" : ", satellite only"}).` : "";
  if ("approval" in c) return `Decline the riskiest <b>${declinedAt(c.approval)}</b> of ${n} farmers (now ${nDeclined()}). Applies to decisions from now on.${book}`;
  if ("phone" in c){
    const was = state.withPhone, before = state.portfolio.plots.map(decisionFor);
    state.withPhone = c.phone; applyPhone();
    const k = state.portfolio.plots.filter((p, i) => decisionFor(p) !== before[i]).length;
    state.withPhone = was; applyPhone();
    return `${c.phone ? "Score with satellite + mobile" : "Score with satellite only"}: <b>${k}</b> farmer${k === 1 ? "'s" : "s'"} decision${k === 1 ? "" : "s"} change. Applies to decisions from now on.${book}`;
  }
  const held = v => loansOut().filter(p => HOLD_FOR[v].includes(seasonRow(p).status)).length;
  return `Hold the second tranche for <b>${held(c.tranche)}</b> loans (now ${held(wb.tranche)}). Applies to this season's tranches now.`;
}
async function applyPolicy(c){
  const who = await officerName();
  if (!who) return false;
  const r = await fetch("/api/policy", {method:"PUT", headers:{"Content-Type":"application/json"}, body:JSON.stringify({...c, author:who})});
  const j = await r.json().catch(() => ({}));
  if (!r.ok){ alert(`The policy wasn't changed: ${typeof j.detail === "string" ? j.detail : "server error"}`); return false; }
  try { localStorage.setItem(OFFICER_KEY, who); } catch(e){}
  state.approval = j.approval; state.withPhone = j.phone; state.seasonBook = j.season_book; state.policyMeta = {at:j.at, by:j.by, log:j.log};
  if (wb.tranche !== j.tranche){ wb.tranche = j.tranche; wbSavePref(); }
  return true;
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
let optOpenSub = null, optHoverT = null, optPointer = "mouse";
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
  /* on a phone the menu spans the screen just under the button (the header wraps to two rows there, so a fixed top hid the button) */
  if (on) p.style.setProperty("--opt-top", `${Math.round(b.getBoundingClientRect().bottom + 8)}px`);
  p.hidden = !on; b.setAttribute("aria-expanded", String(on));
}

/* 11 Dec: switching role plays a short change of desk. The page and the last role's tabs fade down; the new desk's page
 * and list rise in (the entrances in anim.css) and the role name pops in. Display only; nothing under "Reduce motion". */
const roleStill = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
async function roleOut(){
  const m = document.getElementById("wb-main");
  if (!m || roleStill()) return;
  m.classList.add("role-out");
  await new Promise(r => setTimeout(r, 180));
}
function roleIn(){
  const m = document.getElementById("wb-main"), r = document.getElementById("hdr-role");
  if (r && !roleStill()){ r.classList.remove("an-swap"); void r.offsetWidth; r.classList.add("an-swap"); setTimeout(() => r.classList.remove("an-swap"), 450); }
  if (!m || !m.classList.contains("role-out")) return;
  const show = () => m.classList.remove("role-out");
  if (m.querySelector(":scope > .landing")){ show(); return; }   /* on the Portfolio: the new desk is already drawn */
  const ob = new MutationObserver(() => { if (m.querySelector(":scope > .landing")){ ob.disconnect(); show(); } });   /* from a case: wait for it */
  ob.observe(m, {childList:true}); setTimeout(() => { ob.disconnect(); show(); }, 2000);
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
    <button type="button" class="hdr-role" id="hdr-role" title="Change who you are viewing as"></button>
    <div class="opt"><button type="button" class="btn opt-btn" id="opt-btn" aria-haspopup="true" aria-expanded="false" aria-controls="opt-panel">Options<i id="opt-dot" class="wb-dot" hidden></i></button>
      <div class="card opt-panel" id="opt-panel" role="dialog" aria-label="Options" hidden></div></div></div>`);
  const btn = document.getElementById("opt-btn"), panel = document.getElementById("opt-panel");
  btn.addEventListener("click", () => optionsOpen(panel.hidden));
  /* the role label opens the role list (pre-UAT 25 Nov: it looked clickable and wasn't) */
  document.getElementById("hdr-role").addEventListener("click", e => { e.stopPropagation(); optOpenSub = "role"; optionsOpen(true);
    const f = panel.querySelector('[data-sub="role"] .msub [aria-pressed="true"]'); if (f) f.focus(); });
  bar.querySelectorAll("[data-phase]").forEach(b => b.addEventListener("click", () => { if (isAdmin() && wbBuilt() && wb.phase !== b.dataset.phase) wbSetPhase(b.dataset.phase); }));
  /* composedPath: a click on a button the panel has just redrawn still counts as inside it */
  document.addEventListener("click", e => { if (!panel.hidden && !e.composedPath().some(n => n === panel || n === btn)) optionsOpen(false); });
  document.addEventListener("keydown", e => { if (e.key === "Escape" && !panel.hidden){ optionsOpen(false); btn.focus(); } });
  /* Hover opens a row's pop-out: at once when none is open, after a short wait when another is, and never while the
   * pointer is inside the open one (the diagonal from "Viewing as" to its list crosses the rows below it). */
  panel.addEventListener("pointerdown", e => { optPointer = e.pointerType; });
  panel.addEventListener("pointerover", e => {
    if (e.pointerType === "touch") return;
    if (e.target.closest(".msub")){ clearTimeout(optHoverT); return; }
    const mi = e.target.closest(".mi");
    clearTimeout(optHoverT);
    if (!mi || mi.classList.contains("open")) return;
    const target = mi.classList.contains("locked") ? null : mi;
    optHoverT = setTimeout(() => optSub(target), panel.querySelector(".mi.open") ? 300 : 60);
  });
  panel.addEventListener("submit", e => {
    if (!e.target.matches("[data-me-form]")) return;
    e.preventDefault();
    const v = e.target.me.value.trim();
    if (v) setOfficer(v);
    optionsOpen(true);
  });
  panel.addEventListener("click", async e => {
    if (e.target.closest("[data-me-form]") && !e.target.closest("button[type=submit]")) return;
    const b = e.target.closest("button, a");
    if (!b || b.disabled) return;
    if (b.dataset.close != null){ optionsOpen(false); return; }
    if (b.classList.contains("mr")){
      const mi = b.closest(".mi"); if (mi.classList.contains("locked")) return;
      clearTimeout(optHoverT);
      /* With a mouse, pointing at the row has already opened its list, so a click keeps it open instead of closing it
       * again (UAT 30 Nov: a tester clicked "Viewing as" and saw no roles). Touch and keyboard still toggle it. */
      const keep = e.detail !== 0 && optPointer === "mouse" && mi.classList.contains("open");
      if (!keep) optSub(mi.classList.contains("open") ? null : mi);
      /* from the keyboard, focus goes into the list it opened (plain buttons, no menu roles: pre-UAT 25 Nov) */
      if (e.detail === 0 && mi.classList.contains("open")){ const f = mi.querySelector('.msub [aria-pressed="true"], .msub button, .msub input'); if (f) f.focus(); }
      return;
    }
    if (b.dataset.role){
      const was = state.role;
      state.role = b.dataset.role; try { localStorage.setItem(ROLE_KEY, state.role); } catch(err){}
      if (was !== state.role){ optionsOpen(false); await roleOut(); if (window.animArm) animArm(); }
      await applyRole();
      /* 11 Dec: the last role's open cases close too; cleared after leaving the case, or the case on screen would reopen its tab */
      const tabsClear = () => { if (was !== state.role && window.caseTabsClear) caseTabsClear(); };
      if (was !== state.role && wbBuilt() && wb.kind !== "overview"){ optionsOpen(false); location.hash = "#/"; tabsClear(); roleIn(); return; }
      if (!isAdmin() && (wb.kind === "book" || wb.kind === "brief")){ optionsOpen(false); location.hash = "#/"; tabsClear(); roleIn(); return; }
      tabsClear();
      if (wbBuilt() && wb.kind === "overview") landingPage();
      roleIn();
      optionsOpen(false); btn.focus(); return;   /* picking a role closes the menu (pre-UAT 25 Nov) */
    }
    if (b.dataset.ai){
      try { localStorage.setItem(AI_KEY, b.dataset.ai); } catch(err){}
      if (wbBuilt() && wb.kind === "case" && wb.sel){ const y = window.scrollY; await renderCase(wb.sel); window.scrollTo(0, y); }
      optionsOpen(true); return;
    }
    if (b.dataset.th){ themeSet(b.dataset.th); optionsOpen(true); return; }
    if (b.dataset.rg){ guideSet(b.dataset.rg === "on"); optionsOpen(true); return; }
    if (b.dataset.nm){
      try { localStorage.setItem(NAMES_KEY, b.dataset.nm); } catch(err){}
      if (wbBuilt()){ wbQueue(); if (wb.kind === "case" && wb.sel){ const y = window.scrollY; await renderCase(wb.sel); window.scrollTo(0, y); } }
      if (wbBuilt() && wb.kind === "overview") landingPage();   /* the Start button names the first case */
      bookRedraw();
      optionsOpen(true); return;
    }
    if (!isAdmin()) return;
    if (b.dataset.pcancel != null){ optPending = null; optionsOpen(true); return; }
    if ((b.dataset.ap || b.dataset.ph || b.dataset.tr) && !window.CANOPY_STATIC){
      const c = b.dataset.ap ? {approval:+b.dataset.ap} : b.dataset.ph ? {phone:b.dataset.ph === "1"} : {tranche:+b.dataset.tr};
      const same = "approval" in c ? Math.abs(c.approval - state.approval) < 1e-9 : "phone" in c ? c.phone === state.withPhone : c.tranche === wb.tranche;
      if (same) return;
      optPending = c;
      const sub = b.closest(".msub");
      sub.innerHTML = `<div class="mconfirm"><p>${policyPreview(c)}</p><div class="mconfirm-acts">
        <button type="button" class="btn primary" data-papply>Apply</button><button type="button" class="btn ghost" data-pcancel>Cancel</button></div></div>`;
      sub.querySelector("[data-papply]").focus();
      return;
    }
    let c = null;
    if (b.dataset.papply != null){ c = optPending; optPending = null; if (!c || !await applyPolicy(c)) { optionsOpen(true); return; } }
    if (!c && window.CANOPY_STATIC) c = b.dataset.ap ? {approval:+b.dataset.ap} : b.dataset.ph ? {phone:b.dataset.ph === "1"} : b.dataset.tr ? {tranche:+b.dataset.tr} : null;
    if (!c) return;
    if (window.CANOPY_STATIC){ if ("approval" in c) state.approval = c.approval; if ("phone" in c) state.withPhone = c.phone; if ("tranche" in c) wb.tranche = c.tranche; }
    if ("approval" in c){ applyPhone(); wbPolicyChanged(); }
    else if ("phone" in c){ applyPhone(); wbPolicyChanged(); }
    else if ("tranche" in c){
      wbSavePref(); if (wbBuilt()) wbControls(); wbQueue();   /* no workbench on How, table or brief */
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
