/* The Monitor phase (layout A, 2026-11-06): watching loans while the crop grows.
 * Credit analogy: Decide is the application score, decided before planting. Monitor is the behavioural score, read
 * during the season from the season's own radar; it cannot enter the credit decision (it does not exist yet when the
 * loan is decided). Since 1 Dec 2026 (UAT round 1) it is a plot watch: an early warning on each loan's plot from the
 * satellite alone (watch.js). Calls to the farmer and the second-tranche hold were dropped: Canopy has no phone or
 * repayment records mid-season, and what the lender does with a flagged plot is the lender's own business.
 * Only approved blocks have a loan. The season shown is the archived day-100 example until E4 settles; until then the
 * per-block planting timing (flood day, crop rise) is held back, as the E4 amendment reads 2026 planting dates only
 * after E4 has settled (docs/preregistration-2026-11-01.md). Statuses, shown since 9 Oct, stay. */

/* The second-tranche rule is no longer offered (1 Dec 2026); the server's policy still carries the field. */
const TRANCHE_RULES = [[1, "Falling behind"], [2, "+ No flood yet"], [3, "+ Watch"]];
const HOLD_FOR = {1:["Falling behind"], 2:["Falling behind", "No planting flood yet"], 3:["Falling behind", "No planting flood yet", "Watch"]};
const WATCHED = ["Falling behind", "No planting flood yet", "Watch"];
const ACTIONS = {act:["Look at the plot", "decline"], watch:["Keep in view", "review"], check:["Check by hand", "review"],
                 release:["On track", "approve"], none:["No loan", "review"]};
/* A loan with no reading this season: held back by the mid-season score, or a new applicant whose block isn't in the
 * season's scoring. Never released on its own (pre-UAT 25 Nov: it used to fall through to Release). */
const NOT_READ = "Not read this season";
const MON_KEY = "canopy.reviewed.monitor";

const seasonBy = () => season.data ? (season.by || (season.by = Object.fromEntries(season.data.plots.map(p => [p.plot, p])))) : {};
const seasonOf = name => seasonBy()[name] || null;
/* A loan is out when the score approved and no officer overrode it, or an officer approved (2026-11-24: an officer's
 * approval of a held-back farmer counts; a decline or a field visit keeps it out, as on the underwriter's page).
 * A new applicant has a loan only when an officer approved them. */
/* A loan the season's score made stays a loan if an officer declines the farmer later: the money is already lent, so the
 * Monitor keeps watching it and says so (edge-case check, 4 Dec: it used to vanish). An officer's approval adds a loan
 * the score declined or held back; a new applicant is a loan only once approved. */
const hasLoan = p => { const k = officerCall(p.plot); return p.isNew ? k === "approve" : seasonDecision(p) === "approve" || k === "approve"; };
/* the officer's decline that came after the season's loan was made, if any */
const declinedAfter = p => !p.isNew && seasonDecision(p) === "approve" && officerCall(p.plot) === "decline" ? officerEntry(p.plot) : null;
/* Every loan out, one set for every desk (pre-UAT 25 Nov: the desks counted 545, 547 and 550): the book's blocks and the
 * new applicants an officer approved, the latter as plain records with no rank. */
const newLoan = a => ({plot:a.id, isNew:true, route:"new", risk_rank:null});
const loansOut = () => [...state.portfolio.plots.filter(hasLoan),
  ...Object.values(newApps.data || {}).filter(a => officerCall(a.id) === "approve").map(newLoan)];
/* A loan's reading this season, with the ones the season didn't read named as such. */
const seasonRow = p => { const s = seasonOf(p.plot); return s && s.status !== "Held back" ? s : {status:NOT_READ, rank:null, held:!!s}; };
/* The Monitor desk works loans only: a block with no loan can't be opened there (map, list or address). */
const canOpenCase = name => !monitoring() || loansOut().some(p => p.plot === name);
/* What the Monitor shows instead of a case with no loan: farmers without a loan aren't monitored (UAT 4 Dec). */
function notLoan(name){
  $app.innerHTML = `<article class="guide"><h1>${esc(whoName(name))} has no loan this season</h1>
    <p>The Monitor watches the plots of farmers with a loan, so there is nothing to follow here. Their application is on the Decide desk.</p>
    <p><a class="btn primary" href="#/">Back to the loans</a></p></article>`;
  afterRoute();
}
const timingHeld = () => !(state.refresh && state.refresh.on_hold === false);
function actionFor(p){
  if (!hasLoan(p)) return "none";
  const s = seasonOf(p.plot);
  if (!s || s.status === "Held back") return "check";
  return s.status === "Falling behind" || s.status === "No planting flood yet" ? "act" : s.status === "Watch" ? "watch" : "release";
}
/* What each status means, said where it is shown. */
const STATUS_MEANS = {"Falling behind":"At risk = the riskiest 10% of read loans this season, a fixed share.",
  "Watch":"Slow = the next 20% by mid-season risk.", "On track":"On track = the rest of the read loans.",
  "No planting flood yet":"No planting flood seen on the radar yet.", [NOT_READ]:"Not read by the mid-season score this season."};
const actionPill = a => `<span class="pill ${ACTIONS[a][1]}">${ACTIONS[a][0]}</span>`;
const statusPill = st => { const c = (SEASON_STATUS[st] || SEASON_STATUS[NOT_READ]).color;
  return `<span class="pill" style="background:color-mix(in srgb, var(${c}) 22%, transparent); color:color-mix(in srgb, var(${c}) 45%, var(--ink))">${esc(statusName(st))}</span>`; };
const seasonDayNote = () => {
  const M = season.data.meta;
  return M.replay ? `Replay: day ${M.days} of the season opened ${wbDate(M.season_start)}, radar to ${wbDate(M.archive_end)}. The 2026 season stays sealed until its test is read.`
    : `Day ${M.days} of the season opened ${wbDate(M.season_start)}${M.live ? "" : " (archived example)"}`;
};
const monScored = () => season.data.plots.filter(p => p.rank != null).length;
const STATUS_ORDER = s => (SEASON_STATUS[s] || {order:9}).order;

/* The loans this season, ranked from riskiest (1) to best on the season's reading, in the list's filter,
 * search and order; Previous / Next on a case walk the same list. */
const MON_FILTERS = ["all", "Falling behind", "No planting flood yet", "Watch", "On track", NOT_READ];
function monRows(){
  const R = watchRanks();
  let rows = loansOut().map(p => ({p, s:seasonRow(p), r:R.by[p.plot] || {}}));
  if (wb.mfilter !== "all") rows = rows.filter(x => x.s.status === wb.mfilter);
  rows = rows.filter(x => matchesQuery(x.p.plot, wb.mq));
  const dir = wb.morder === "worst" ? 1 : -1;   /* 1 = riskiest, so worst first is ascending */
  return rows.sort((a, b) => (a.r.pr == null) - (b.r.pr == null) || dir * ((a.r.pr ?? 0) - (b.r.pr ?? 0)) || a.p.plot.localeCompare(b.p.plot));
}
const monQueue = () => monRows().map(x => x.p);

function monQueueHTML(){
  const tip = `Ranked on the season's reading, 1 = riskiest, as on the Decide desk. The green or red number is the places better or worse since day ${season.data.meta.days_before ?? "–"}.`;
  return `<div class="q-top"><h2 class="q-title"><span class="nm" tabindex="0" data-tip="${esc(tip)}">Loans this season</span> <span class="q-count">${loansOut().length}</span></h2>${wbPinBtn("list")}</div>
    <div class="filters q-filters" role="group" aria-label="Filter loans">${MON_FILTERS.map(f => `<button type="button" class="chip" data-mf="${esc(f)}"></button>`).join("")}</div>
    <div class="q-head"><input type="search" id="mq" class="search q-search" placeholder="Search name, village or block" aria-label="Search loans" autocomplete="off">
      <button type="button" class="btn q-sort" id="mo"></button></div>
    <div class="q-list" id="q-list"></div><div class="pager" id="pager"></div>`;
}
function monQueueWire(){
  document.querySelectorAll(".chip[data-mf]").forEach(b => b.addEventListener("click", () => { wb.mfilter = b.dataset.mf; wb.mpage = 0; monQueueList(); }));
  document.getElementById("mo").addEventListener("click", () => { wb.morder = wb.morder === "worst" ? "best" : "worst"; wb.mpage = 0; wbSavePref(); monQueueList(); tipHide(); });
  const s = document.getElementById("mq");
  s.value = wb.mq;
  s.addEventListener("input", () => { wb.mq = s.value; wb.mpage = 0; monQueueList(); });
  monQueueList(true);
}
function monQueueList(follow){
  const all = loansOut().map(p => seasonRow(p).status);
  const count = f => f === "all" ? all.length : all.filter(x => x === f).length;
  document.querySelectorAll(".chip[data-mf]").forEach(b => {
    b.setAttribute("aria-pressed", String(b.dataset.mf === wb.mfilter));
    b.innerHTML = `${kindDot(b.dataset.mf)}${b.dataset.mf === "all" ? "All" : esc(statusName(b.dataset.mf))} ${count(b.dataset.mf)}`;
    b.hidden = b.dataset.mf === NOT_READ && !count(NOT_READ) && wb.mfilter !== NOT_READ;   /* no empty "Not read 0" */
  });
  /* one button for the order (UAT 4 Dec): the arrow points the way the ranks run, the tip names the order */
  const mo = document.getElementById("mo"), worst = wb.morder === "worst", ot = worst ? "Ascending order" : "Descending order";
  mo.innerHTML = worst ? "↑" : "↓"; mo.setAttribute("aria-label", ot); mo.dataset.tip = ot;
  const rows = monRows();
  if (follow && wb.sel){ const i = rows.findIndex(r => r.p.plot === wb.sel); if (i >= 0) wb.mpage = Math.floor(i / PAGE); }
  const shown = pageSlice(rows, wb.mpage);
  wb.mpage = shown.page;
  drawPager("pager", rows.length, shown.page, pg => { wb.mpage = pg; monQueueList(); });
  document.getElementById("q-list").innerHTML = shown.rows.map(({p, s, r}) => `<a class="q-row wrow ${kindCls(s.status)}" href="${caseHref(p.plot)}" data-plot="${p.plot}"${p.plot === wb.sel ? ' aria-current="true"' : ""}>
      <span class="q-rank num" title="Rank on the season's reading, 1 = riskiest">${r.pr ?? "–"}</span>${whoCell(p.plot)}${mvHTML(p.plot)}
      <span class="q-why">${esc(statusName(s.status))}</span></a>`).join("") || `<p class="sub">No loans match.</p>`;
  wbQueueHover();
}

/* Previous / next through the list as it is filtered and ordered, on the case of a loan in it. */
function monQueueBar(name){
  const q = monQueue(), i = q.findIndex(p => p.plot === name), R = wRank(name);
  const prev = i > 0 ? q[i - 1] : null, next = i >= 0 ? q[i + 1] : null;
  return `<nav class="queue-bar" aria-label="Loans this season">
    <span><b>${R.pr ? `Rank ${R.pr} of ${watchRanks().n}` : "Not ranked"}</b> ${R.pr ? mvHTML(name) : ""}</span>
    <span class="queue-acts">
      ${prev ? `<a class="btn" href="${caseHref(prev.plot)}">Previous</a>` : ""}
      ${next ? `<a class="btn" href="${caseHref(next.plot)}">Next</a>` : ""}
    </span></nav>`;
}

/* The right-hand side in Monitor with no case open. */
function monOverview(){ landingPage(); }

/* Drill-down from the landing: a status or a district opens the list, filtered. */
function monShowList(filter, q, order){
  wb.mfilter = filter || "all"; wb.mq = q || ""; wb.mpage = 0; if (order) wb.morder = order; wbSavePref();
  if (!wb.pin.list) wbPin("list", true);
  if (window.animArm) animArm();   /* 11 Dec: the rows rise in again, so the list visibly changes */
  wbQueue();
  const first = document.querySelector("#q-list a"); if (first) first.focus({preventScroll:true});
  /* 11 Dec: with the list already pinned, nothing seemed to happen. Now the rest of the page dims for a moment while the
   * list stays lit, and the first loan lifts out of it ("start here"; sampler G + H). The list also comes into view if
   * it is off screen (phone layout). */
  const ql = document.getElementById("wb-queue");
  if (ql){
    ql.classList.remove("an-spot"); void ql.offsetWidth; ql.classList.add("an-spot");
    clearTimeout(ql._spot); ql._spot = setTimeout(() => ql.classList.remove("an-spot"), 1700);
    const r = ql.getBoundingClientRect();
    if (r.bottom < 60 || r.top > innerHeight - 60) ql.scrollIntoView({behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block:"start"});
  }
}
document.addEventListener("click", e => {
  const b = e.target.closest("[data-mshow], [data-mshowq]");
  if (!b) return;
  monShowList(b.dataset.mshow || "all", b.dataset.mshowq || "", b.dataset.morder);
});
