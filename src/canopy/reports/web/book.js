/* The full table (#/book) and the Season brief (#/brief), 2026-11-19, from the sampler Arielle signed off. Policy admin
 * only, like Insights, and reached from under it. The table is every block in one row under the current policy: rank,
 * band and decision come from the Portfolio's own risk_rank (phone switch applied), band() and decisionFor(). Season
 * verdicts per block come from /api/insights (windows before the E4 seal only). Download Excel asks the server for the
 * same table under the same policy (/api/book.xlsx, canopy.reports.decide); the static copy has no server, so no button.
 * The brief is one printable page whose figures are the Insights figures (insFigures in insights.js). */

const BK_DEC = {approve:"Approve", decline:"Decline", review:"Held back"};
const BK_CELL = {o:["", "normal"], x:["✗", "missed"], w:["!", "weak crop"], "-":["", "no season"]};
const BK_BANDS = ["Elevated", "Moderate", "Low", "Held back"];
/* Who decided (UAT 30 Nov, T1: watch the book by the officers' own approvals): the score, or an officer's signed call. */
const BK_BY = {"officer-approve":"Officer approved", "officer-decline":"Officer declined", "officer-visit":"Officer: field visit", score:"Score"};
const BK_ORDER = {
  band: r => BK_BANDS.indexOf(r.band),
  d: r => ["decline", "approve", "review"].indexOf(r.d),
  st: r => r.st && SEASON_STATUS[r.st] ? SEASON_STATUS[r.st].order : null,
  g: r => r.missed + r.weak,
  offha: r => r.off ? r.off.ha : null,
  smart: r => r.smart == null ? null : +r.smart,
};
const bk = {tab:"blocks", sort:{k:"rank", dir:1}, f:{q:"", zone:"", band:"", d:"", st:"", by:""}, rows:null};
const BK_CHECKS = [[30, "Planting floods seen"], [60, "Crop rising"], [100, "Mid-season score"], [130, "Late season"], [160, "Harvest"]];

const bkPolicy = () => `Decline: ${esc(policyName())}, ${phoneOn() ? "satellite + mobile" : "satellite only"}`;
const bkXlsx = () => `/api/book.xlsx?approval=${state.approval}&phone=${phoneOn() ? 1 : 0}&tranche=${encodeURIComponent(trancheName())}${namesOn() ? "" : "&names=0"}`;
const bkViews = which => `<nav class="bk-views" aria-label="View">
  <a href="#/book"${which === "book" ? ' aria-current="page"' : ""}>Table</a><a href="#/brief"${which === "brief" ? ' aria-current="page"' : ""}>Season brief</a></nav>`;
const bkCell = (c, w) => `<i class="bk-${c === "-" ? "n" : c}${w.excluded ? " bk-e" : ""}" title="${monthYear(w.start)}: ${BK_CELL[c][1]}${w.excluded ? " (left out of training)" : ""}">${BK_CELL[c][0]}</i>`;

/* One row per block, under the current policy. */
function bookRows(){
  const P = state.portfolio, D = ins.data, W = D.windows;
  return P.plots.map(p => {
    const b = D.blocks[p.plot] || {}, a = applicant(p.plot), s = seasonOf(p.plot), g = (b.grid || "").padEnd(W.length, "-");
    const scored = p.route === "auto";
    return {b:p.plot, zone:b.zone || null, ha:person(p.plot) ? person(p.plot).ha : b.area_ha ?? null, f:b.fields ?? null, rank:scored ? p.risk_rank : null,
      band:scored ? band(p.risk_rank, P.n_scored).t : "Held back", d:decisionFor(p), by:officerCall(p.plot) ? `officer-${officerCall(p.plot)}` : "score", g,
      missed:(g.match(/x/g) || []).length, weak:(g.match(/w/g) || []).length, st:s ? s.status : null,
      who:person(p.plot) ? whoName(p.plot) : null, age:namesOn() && person(p.plot) ? person(p.plot).age : null,
      village:(person(p.plot) || {}).village || null, off:officerFarm(p.plot), smart:a ? +a.smartphone === 1 : null, topup:a && a.topup_value_rm_month != null ? a.topup_value_rm_month : null};
  });
}

const bkWho = x => `<td class="bk-who${namesOn() ? "" : " mono"}">${esc(x.who || "–")}</td>`;

function bookFiltered(){
  const q = bk.f.q.trim().toLowerCase(), f = bk.f, k = bk.sort.k, dir = bk.sort.dir, val = BK_ORDER[k] || (r => r[k]);
  return bk.rows.filter(r => (!q || whoSearch(r.b).toLowerCase().includes(q))
      && (!f.zone || r.zone === f.zone) && (!f.band || r.band === f.band) && (!f.d || r.d === f.d) && (!f.st || r.st === f.st) && (!f.by || r.by === f.by))
    .map(r => [val(r), r]).sort(([A, a], [B, b]) => {
      if (A == null || B == null) return A == null && B == null ? a.b.localeCompare(b.b) : A == null ? 1 : -1;   /* blanks last */
      return ((typeof A === "number" ? A - B : String(A).localeCompare(String(B))) || a.b.localeCompare(b.b)) * dir;
    }).map(([, r]) => r);
}

function bookCols(){
  const W = ins.data.windows, y = i => W.length ? W[i].start.slice(0, 4) : "";
  return [["who", "Farmer"], ...(namesOn() ? [["age", "Age", "num"]] : []), ["village", "Near"], ["b", "Block"], ["zone", "District"], ["ha", "Area in block (ha)", "num"], ["f", "Fields", "num"], ["offha", "Officer’s (ha)", "num"], ["rank", "Rank", "num"], ["band", "Band"],
    ["d", "Decision"], ["by", "Decided by"], ["g", `Seasons ${y(0)}–${y(W.length - 1).slice(2)}`], ["missed", "Missed", "num"], ["weak", "Weak", "num"],
    ["st", "This season"], ["smart", "Smartphone"], ["topup", "Top-ups / mo", "num"]];
}
const bkTh = (k, t, cls = "") => `<th class="${cls}" aria-sort="${bk.sort.k === k ? (bk.sort.dir > 0 ? "ascending" : "descending") : "none"}"><button type="button" data-s="${k}">${t}</button></th>`;

function bookTable(){
  const r = bookFiltered(), W = ins.data.windows, dash = "–";
  let head, body;
  if (bk.tab === "blocks"){
    head = bookCols().map(([k, t, c]) => bkTh(k, t, c)).join("");
    body = r.map(x => `<tr data-b="${x.b}" tabindex="0">${bkWho(x)}${namesOn() ? `<td class="num">${x.age ?? dash}</td>` : ""}<td>${esc(x.village || dash)}</td>
      <td class="bk-id">${x.b}</td><td>${esc(x.zone || dash)}</td>
      <td class="num">${x.ha != null ? x.ha.toFixed(2) : dash}</td><td class="num">${x.f ?? dash}</td>
      <td class="num"${x.off ? ` title="${farmText(x.off.n, x.off.ha)}, saved by officers"` : ""}>${x.off ? x.off.ha.toFixed(2) : dash}</td><td class="num">${x.rank ?? dash}</td>
      <td><span class="bk-pill bk-${x.band.replace(" ", "")}">${x.band}</span></td><td><span class="bk-pill bk-${x.d}">${BK_DEC[x.d]}</span></td><td>${esc(BK_BY[x.by] || "–")}</td>
      <td><span class="bk-sv">${[...x.g].map((c, i) => bkCell(c, W[i])).join("")}</span></td><td class="num">${x.missed}</td><td class="num">${x.weak}</td>
      <td class="${x.st === "Falling behind" ? "bk-st-fb" : x.st === "Watch" ? "bk-st-w" : x.st === "On track" ? "" : "bk-st-nf"}">${x.st ? esc(statusName(x.st)) : dash}</td>
      <td>${x.smart == null ? dash : x.smart ? "Yes" : "No"}</td>
      <td class="num">${x.topup != null ? "RM" + Math.round(x.topup) : dash}</td></tr>`).join("");
  } else {
    head = bkTh("who", "Farmer") + bkTh("b", "Block") + bkTh("zone", "District") + W.map(w => `<th class="bk-c" title="${monthYear(w.start)}${w.excluded ? " (left out of training)" : ""}">${MONTHS[+w.start.slice(5, 7) - 1]} ’${w.start.slice(2, 4)}${w.excluded ? "*" : ""}</th>`).join("")
      + bkTh("missed", "Missed", "num") + bkTh("weak", "Weak", "num");
    body = r.map(x => `<tr data-b="${x.b}" tabindex="0">${bkWho(x)}<td class="bk-id">${x.b}</td><td>${esc(x.zone || dash)}</td>
      ${[...x.g].map((c, i) => `<td class="bk-c"><span class="bk-sv">${bkCell(c, W[i])}</span></td>`).join("")}<td class="num">${x.missed}</td><td class="num">${x.weak}</td></tr>`).join("");
  }
  const el = document.getElementById("bk-tbl"), y = el.scrollTop;
  el.classList.toggle("bk-grid", bk.tab === "seasons");
  el.innerHTML = `<table><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table>`;
  el.scrollTop = y;
  document.getElementById("bk-count").textContent = `${r.length} of ${bk.rows.length} farmers`;
  document.querySelectorAll("#bk-tabs [data-t]").forEach(b => b.setAttribute("aria-pressed", String(b.dataset.t === bk.tab)));
  if (!r.length) el.insertAdjacentHTML("beforeend", `<p class="bk-empty">No farmers match.</p>`);
}

async function renderBook(){
  $app.innerHTML = `<p class="loading">Loading the table…</p>`;
  await loadInsights();
  bk.rows = bookRows();
  const P = state.portfolio, D = ins.data;
  const sel = (k, label, opts) => `<select data-f="${k}" aria-label="${label}"><option value="">${label}: all</option>${opts.map(([v, t]) =>
    `<option value="${esc(v)}"${bk.f[k] === v ? " selected" : ""}>${esc(t)}</option>`).join("")}</select>`;
  const has = (k, v) => bk.rows.some(r => r[k] === v);
  const xlsx = bkXlsx();
  $app.innerHTML = `<div class="bk">
    <div class="bk-head">${bkViews("book")}<span class="bk-pol">${bkPolicy()}</span></div>
    <div class="bk-bar">
      <span class="bk-seg" id="bk-tabs" role="group" aria-label="Tab"><button type="button" data-t="blocks">Farmers</button><button type="button" data-t="seasons">Seasons</button></span>
      <input type="search" id="bk-q" placeholder="Search farmers" value="${esc(bk.f.q)}" aria-label="Search farmers">
      ${sel("zone", "District", D.zones.filter(z => has("zone", z)).map(z => [z, z]))}
      ${sel("band", "Band", BK_BANDS.filter(b => has("band", b)).map(b => [b, b]))}
      ${sel("d", "Decision", Object.entries(BK_DEC).filter(([v]) => has("d", v)))}
      ${sel("by", "Decided by", Object.entries(BK_BY).filter(([v]) => has("by", v)))}
      ${sel("st", "This season", Object.keys(SEASON_STATUS).filter(s => has("st", s)).map(s => [s, statusName(s)]))}
      <span class="bk-count" id="bk-count"></span>
      ${window.CANOPY_STATIC ? "" : `<a class="btn bk-dl" id="bk-dl" href="${xlsx}" download title="Every farmer, whatever the filters above">Download full table (Excel)</a>`}
    </div>
    <div class="bk-tbl" id="bk-tbl"></div>
    <div class="bk-legend"><span class="bk-sv"><i class="bk-o"></i></span>normal <span class="bk-sv"><i class="bk-x">✗</i></span>missed
      <span class="bk-sv"><i class="bk-w">!</i></span>weak crop <span class="bk-sv"><i class="bk-n"></i></span>no season
      <span class="bk-sv"><i class="bk-o bk-e"></i></span>left out of training</div>
  </div>`;
  const q = document.getElementById("bk-q");
  q.addEventListener("input", () => { bk.f.q = q.value; bookTable(); });
  document.querySelectorAll(".bk-bar select").forEach(s => s.addEventListener("change", () => { bk.f[s.dataset.f] = s.value; bookTable(); }));
  document.getElementById("bk-tabs").addEventListener("click", e => { const b = e.target.closest("[data-t]"); if (b){ bk.tab = b.dataset.t; bookTable(); } });
  const t = document.getElementById("bk-tbl");
  t.addEventListener("click", e => {
    const s = e.target.closest("[data-s]");
    if (s){ const k = s.dataset.s; bk.sort = bk.sort.k === k ? {k, dir:-bk.sort.dir} : {k, dir:1}; bookTable(); return; }
    const tr = e.target.closest("tr[data-b]");
    if (tr) location.hash = "#/field/" + tr.dataset.b;
  });
  t.addEventListener("keydown", e => { const tr = e.target.closest("tr[data-b]"); if (tr && e.key === "Enter") location.hash = "#/field/" + tr.dataset.b; });
  bookTable();
}

/* ---------- the Season brief ---------- */
/* Same naming rule as the hand-check (evaluation/handcheck.py): a season opened by June is the off-season. */
const briefSeasonName = iso => `${iso.slice(0, 4)} ${+iso.slice(5, 7) <= 6 ? "off-season" : "main season"}`;
const brTag = k => k === "real" ? "" : `<span class="ins-src ins-${SRC[k][0]}" title="${esc(SRC_MEANS[k])}">${SRC[k][1]}</span>`;   /* 7 Dec: real data goes unlabelled */

async function renderBrief(){
  $app.innerHTML = `<p class="loading">Loading the brief…</p>`;
  await loadInsights();
  const F = insFigures(), {T, H, yrs, now, S, last} = F, L = F.loans.length;
  const today = new Date().toISOString().slice(0, 10);
  const fig = (b, t, k) => `<div class="br-fig"><b>${b}</b><span>${t}</span>${brTag(k)}</div>`;
  const rows = BK_CHECKS.map(([d, t]) => ({d, t}));
  if (now && !rows.some(r => r.d === now.days)) rows.push({d:now.days, t:"Latest"});
  rows.sort((a, b) => a.d - b.d);
  const parts = now ? [[now.on, "var(--accent)", "On track"], [now.watch, "var(--watch)", "Slow"], [now.behind, "var(--bad)", "At risk"], [now.noflood, "var(--faint)", "Not planted"]] : [];
  const check = r => now && r.d === now.days
    ? `<tr><td>${r.t}</td><td class="num">${r.d}</td><td><div class="br-stack">${parts.map(([v, c, l]) => v ? `<i style="flex:${v}; background:${c}" title="${l}: ${v}"></i>` : "").join("")}</div>
        <span class="br-dim">${parts.map(([v]) => v).join(", ")}</span></td><td>${now.behind + now.noflood ? `${now.behind + now.noflood} plot${now.behind + now.noflood === 1 ? "" : "s"} to look at (at risk or no planting seen)` : "Every plot on track or slow"}</td></tr>`
    : `<tr class="br-todo"><td>${r.t}</td><td class="num">${r.d}</td><td>${now && r.d < now.days ? "not saved for this season" : "fills in at the next refresh"}</td><td></td></tr>`;
  const mx = Math.max(...S.map(s => s.bad / s.n), .01);
  $app.innerHTML = `<div class="bk">
    <div class="bk-head">${bkViews("brief")}<button type="button" class="btn" id="br-print">Print or save as PDF</button></div>
    <article class="br-doc">
      <header class="br-h"><div><span class="k">Project Canopy season brief</span><h2>${now ? briefSeasonName(now.start) : "This season"}</h2>
        <span class="br-dim">${now ? `Opened ${monthYear(now.start)}, day ${now.days}${now.live ? "" : " (archived example)"}. ` : ""}Prepared ${wbDate(today)} by the Policy admin</span></div>
        <span class="br-dim br-pol">${bkPolicy()}</span></header>
      <div class="br-figs">
        ${fig(L, `loans out, ${rm(F.out)}`, "est")}
        ${fig(now ? `${pctf(now.on, L)}%` : "–", `on track${now ? ` at day ${now.days}` : ""}`, "exp")}
        ${fig(`${Math.round(F.expBad)}`, "loans at risk of a bad season", "est")}
        ${fig(`${tonnes(F.expected)} t`, "padi expected", "est")}
      </div>
      <section class="br-sec"><h3>Month by month ${brTag("exp")}</h3>
        <div class="br-chk-wrap"><table class="br-chk"><thead><tr><th>Checkpoint</th><th class="num">Day</th><th>On track, watch, falling behind, no flood</th><th>Action</th></tr></thead>
          <tbody>${rows.map(check).join("")}</tbody></table></div>
        <p class="br-note">The weekly refresh adds each row as the season reaches that day.</p></section>
      <div class="br-two">
        <section class="br-sec"><h3>Districts to watch ${brTag("real")}${brTag("exp")}</h3>
          <ol class="br-zones">${F.ranked.slice(0, 3).map(x => `<li><b>${x.z}</b><span>${zoneLine(x)}</span></li>`).join("")}</ol></section>
        <section class="br-sec"><h3>Season by season ${brTag("real")}</h3>
          <div class="br-bars">${S.map(s => `<div title="${monthYear(s.start)}: ${s.bad} of ${s.n} bad"><i style="height:${Math.max(3, s.bad / s.n / mx * 80)}%"></i><span>${MONTHS[+s.start.slice(5, 7) - 1]}<br>’${s.start.slice(2, 4)}</span></div>`).join("")}</div>
          <span class="br-dim">${pctf(last.bad, last.n)}% bad in the ${monthYear(last.start)} season.</span></section>
      </div>
      ${yrs.length ? `<section class="br-sec"><h3>What the model is worth ${brTag("real")}${brTag("est")}</h3>
        <p>In back-tests, declining the riskiest ${Math.round(H.declined_share * 100)}% caught ${caughtText(H)} of bad seasons (${yrs.join(" / ")}),
          with profit ${liftText(H)} against lending to every block.</p></section>` : ""}
      <p class="br-note">${window.CANOPY_STATIC ? "" : `<a class="no-print" href="${bkXlsx()}" download>Download the full table (.xlsx)</a><span class="print-only">Full table: Table › Download full table (Excel)</span>. `}Estimates use illustrative loan terms (RM${T.principal_rm.toLocaleString()}, ${Math.round(T.lgd * 100)}% lost in a bad season) and MADA's ~${F.tph} t/ha. ${phoneOn() ? "Phone data is simulated." : ""}</p>
    </article></div>`;
  document.getElementById("br-print").addEventListener("click", () => window.print());
}

/* The Options menu changed the policy or the tranche rule while one of these pages is open. */
function bookRedraw(){
  if (wb.kind === "book"){ const y = window.scrollY; renderBook().then(() => window.scrollTo(0, y)); }
  else if (wb.kind === "brief") renderBrief();
}
