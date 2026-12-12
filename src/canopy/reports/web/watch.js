/* Plot watch (1 Dec 2026): the Monitor desk as an early warning on each loan's plot, from the satellite alone.
 * Arielle chose it from the plot-watch sampler after UAT round 1: Canopy has the plot's radar mid-season, not the
 * farmer's phone or repayment records, so the desk shows how each plot is doing and leaves calls and tranches to the
 * lender. Loans are ranked from riskiest (1) to best on the season's reading, with the places better (+) or
 * worse (-) since the reading two weeks earlier. A case shows the plot's radar line this season against its own past
 * seasons and its district's typical line, when it flooded for planting and how far it has grown against the
 * district, and whether its neighbours are flagged too. Until the 2026 test (E4) is read, the season is a replay of
 * the Oct 2025 season (reports/plot_watch.py), so nothing of the sealed season is shown. */

/* The statuses in plain words (UAT 30 Nov, T1: "Falling behind" read as missed payments). The server's keys stay. */
const WATCH_NAME = {"Falling behind":"At risk", "No planting flood yet":"Not planted", "Watch":"Slow", "On track":"On track", "Held back":"Not read"};
WATCH_NAME[NOT_READ] = "Not read";
const statusName = s => WATCH_NAME[s] || s;
const WATCH_SEV = {"Falling behind":3, "No planting flood yet":3, "Watch":2, "On track":1};
const watch = {data:null, failed:false, ranks:null, typ:{}, med:{}};

async function loadWatch(){
  if (watch.data || watch.failed) return watch.data;
  try { watch.data = await getJSON("/api/plot-watch"); } catch(e){ watch.failed = true; }
  return watch.data;
}
const watchReplay = () => !!(season.data && season.data.meta && season.data.meta.replay);

/* Each loan's place on the season's reading, 1 = riskiest as on the Decide desk (5 Dec: was 1 = best), now and two weeks
 * earlier; mv = places better (a higher number), so +3 is green and −3 red. */
function watchRanks(){
  const loans = loansOut(), key = `${season.data ? season.data.meta.archive_end : ""}|${loans.length}`;
  if (watch.ranks && watch.ranks.key === key) return watch.ranks;
  const rows = loans.map(p => ({p, s:seasonOf(p.plot)})).filter(r => r.s && r.s.status !== "Held back"), by = {};
  const place = (k, out) => rows.filter(r => r.s[k] != null).sort((a, b) => a.s[k] - b.s[k]).forEach((r, i) => { (by[r.p.plot] = by[r.p.plot] || {})[out] = i + 1; });
  place("rank", "pr"); place("rank_before", "pr0");
  Object.values(by).forEach(x => { x.mv = x.pr != null && x.pr0 != null ? x.pr - x.pr0 : null; });
  return (watch.ranks = {key, by, n:rows.filter(r => r.s.rank != null).length});
}
const wRank = name => watchRanks().by[name] || {};
function mvHTML(name){
  const m = wRank(name).mv, d = season.data && season.data.meta.days_before;
  if (m == null) return `<span class="wmv same" aria-hidden="true">–</span>`;
  const t = m > 0 ? `${m} place${m === 1 ? "" : "s"} better` : m < 0 ? `${-m} place${m === -1 ? "" : "s"} worse` : "Same place";
  return `<span class="wmv ${m > 0 ? "up" : m < 0 ? "down" : "same"}" title="${t} since day ${d}" aria-label="${t} since day ${d}">${m > 0 ? "+" : m < 0 ? "−" : ""}${Math.abs(m)}</span>`;
}

/* The district a loan's plot is in, and its loans read this season. */
const watchDistrict = name => (person(name) || {}).district || "";
function districtLoans(z){
  return loansOut().filter(p => watchDistrict(p.plot) === z).map(p => seasonOf(p.plot)).filter(s => s && s.status !== "Held back");
}
const wMedian = a => { const v = a.filter(x => x != null).sort((x, y) => x - y); return v.length ? (v.length % 2 ? v[(v.length - 1) / 2] : (v[v.length / 2 - 1] + v[v.length / 2]) / 2) : null; };
function districtFigures(z){
  if (watch.med[z]) return watch.med[z];
  const S = districtLoans(z);
  return (watch.med[z] = {dtf:wMedian(S.map(s => s.days_to_flood)), rise:wMedian(S.map(s => s.rise_since_min_db)),
    flooded:S.length ? S.filter(s => s.days_to_flood != null).length / S.length : 0, n:S.length});
}
function districtTypical(z){
  if (watch.typ[z] || !watch.data) return watch.typ[z] || null;
  const C = loansOut().filter(p => watchDistrict(p.plot) === z).map(p => (watch.data.curves[p.plot] || {}).c).filter(c => c && c.length);
  const L = Math.max(0, ...C.map(c => c.length));
  return (watch.typ[z] = Array.from({length:L}, (_, i) => wMedian(C.map(c => c[i]))));
}
/* The 10 nearest loans and how many of them are flagged (at risk, no planting seen or slow). */
/* A new applicant's own fields as read for the Monitor (5 Dec): where they are, and the largest field's timing. */
const drawnRead = name => (watch.data && (watch.data.curves[name] || {}).drawn) || null;
function neighbours(name){
  const d = drawnRead(name), me = seasonOf(name) || (d && {plot:name, lat:d.lat, lon:d.lon});
  if (!me || me.lat == null) return null;
  const km = (a, b) => Math.hypot((a.lat - b.lat) * 111, (a.lon - b.lon) * 111 * Math.cos(a.lat * Math.PI / 180));
  const nb = loansOut().map(p => seasonOf(p.plot)).filter(s => s && s.plot !== name && s.lat != null).map(s => [s, km(me, s)]).sort((a, b) => a[1] - b[1]).slice(0, 10);
  const fl = nb.filter(([s]) => WATCH_SEV[s.status] >= 2);
  return {flagged:fl.length, n:nb.length, far:nb.length ? nb[nb.length - 1][1] : 0, list:fl};
}

/* What the season's reading means for the loan, in one plain sentence above the chart (UAT T3, 4 Dec: she found the
 * worst loan but couldn't tell what its chart meant; T1 on 30 Nov asked for the graphs in layman's language). Built from
 * the same figures as the three readings under the chart. */
function watchSays(s, raw, D, z, nb){
  const dz = esc(z || "the district"), pct = Math.round(D.flooded * 100);
  const late = raw.days_to_flood != null && raw.days_to_flood - D.dtf > 4 ? Math.round(raw.days_to_flood - D.dtf) : 0;
  const slow = raw.rise_since_min_db != null && raw.rise_since_min_db - D.rise <= -1;
  const bad = s.status === "Falling behind" || s.status === "No planting flood yet";
  let k = "ok", t;
  if (s.status === "No planting flood yet"){
    k = "bad"; t = `No planting seen yet, while ${pct}% of ${dz}'s loans have planted. With no crop this season, there may be no harvest to repay from.`;
  } else if (s.status === "Falling behind"){
    const what = late && slow ? `Planted ${late} days later than most of ${dz}, and growing more slowly`
      : late ? `Planted ${late} days later than most of ${dz}` : slow ? `Planted, but growing more slowly than ${dz}` : "Doing worse than most loans this season";
    k = "bad"; t = `${what}. A weaker harvest could make repayment harder.`;
  } else if (s.status === "Watch"){
    k = "watch"; t = `Slower than most loans${late ? ` (planted ${late} days late)` : slow ? " (growing more slowly)" : ""}, but not among the worst. Worth another look at the next reading.`;
  } else {
    t = `Planted and growing like ${dz}. Nothing points to a problem with the harvest.`;
  }
  if (nb && s.status !== "On track"){
    if (nb.flagged >= 5) t += ` Most nearby loans are flagged too, which points to weather or water supply rather than the farmer.`;
    else if (bad && nb.flagged <= 1) t += ` Nearby loans are not flagged, so the problem looks like this plot's own.`;
  }
  return `<p class="wsays wsays-${k}"><b>${esc(statusName(s.status))}.</b> ${t}</p>`;
}

/* Part of the case in Monitor: how this plot is doing this season. */
function watchCard(name){
  const p = loansOut().find(x => x.plot === name);
  if (!p) return `<section class="card chain"><h2>This season</h2><p class="note">No loan on this block, so the Monitor doesn't watch it.</p></section>`;
  const s = seasonRow(p), M = season.data.meta, drawn = p.isNew ? drawnRead(name) : null, raw = seasonOf(name) || drawn || {}, z = watchDistrict(name);
  const head = `<h2>This season <span class="sub">day ${M.days}${watchReplay() ? `, replay of the ${monthYear(M.season_start)} season` : ""}</span></h2>`;
  const late = declinedAfter(p);
  const lateNote = late ? `<p class="alert">Declined by ${esc(late.by || "an officer")}${late.at ? ` on ${esc(wbDate(late.at))}` : ""}, after the loan was made. The loan is still out, so the Monitor keeps watching the plot.</p>` : "";
  /* A loan the season can't rank (held back, approved by an officer) still shows its radar line, with no rank or
   * status (UAT 4 Dec); only a plot with no line at all is left to a check by hand. */
  const unranked = s.status === NOT_READ, line = watch.data && (watch.data.curves[name] || {}).c;
  if (unranked && !(line && line.length)) return `<section class="card wcard">${head}${lateNote}
    <p class="lead">${p.isNew ? "No field is saved on this new applicant's case, so the satellite has nothing to read. Save the farmer's fields on the case, or check the plot by hand."
      : "The satellite doesn't read this plot this season (held back since approval). Check it by hand."}</p></section>`;
  /* an approved new applicant: the line is the officer's saved fields, read like every loan but not ranked (5 Dec) */
  const nf = drawn ? drawn.fields : 0, ha = drawn ? `${drawn.area_ha.toFixed(2)} ha` : "";
  const unrankedLead = p.isNew
    ? `A new applicant, so the plot has no rank or status. The line is ${nf > 1 ? `the ${nf} fields saved on the case (${ha}), and the timing is the largest field's` : `the field saved on the case (${ha})`}. Judge it by eye against the district.`
    : "Held back since approval, so the plot has no rank or status. Its radar line this season is below to judge by eye.";
  const showTiming = watchReplay() || !timingHeld(), D = districtFigures(z), nb = neighbours(name);
  /* 11 Dec: the tiles show the heading and the reading only; the comparison that was the grey line is the tooltip */
  const box = (h, b, t) => `<div class="wread" title="${esc(t.replace(/<[^>]+>/g, ""))}"><h3>${h}</h3><b>${b}</b></div>`;
  let reads = "";
  if (showTiming){
    const dz = esc(z || "the district");
    reads += raw.days_to_flood == null ? box("Planting flood", "Not seen yet", `${Math.round(D.flooded * 100)}% of ${dz}'s loans have flooded for planting`)
      : box("Planting flood", `Around day ${raw.days_to_flood}`, Math.abs(raw.days_to_flood - D.dtf) <= 4 ? `about when most of ${dz} flooded (day ${Math.round(D.dtf)})`
        : `${Math.abs(Math.round(raw.days_to_flood - D.dtf))} days ${raw.days_to_flood > D.dtf ? "later" : "earlier"} than most of ${dz} (day ${Math.round(D.dtf)})`);
    reads += raw.days_to_flood == null || raw.rise_since_min_db == null ? box("Growth since the flood", "–", "No growth to read before planting")
      : box("Growth since the flood", `Up ${raw.rise_since_min_db.toFixed(1)} dB`, Math.abs(raw.rise_since_min_db - D.rise) < 1 ? `in line with ${dz} (${D.rise.toFixed(1)} dB)`
        : `${raw.rise_since_min_db > D.rise ? "ahead of" : "behind"} ${dz} (${D.rise.toFixed(1)} dB)`);
  }
  /* 11 Dec: the count itself, not "A few nearby", now that the line under it is gone */
  /* 11 Dec: the tile opens a panel under the tiles listing the flagged neighbours, nearest first, each linking to its
   * own case (the tile is too narrow for names) */
  let nbPanel = "";
  if (nb){
    const tip = `${nb.flagged} of the ${nb.n} nearest loans (within ${nb.far.toFixed(1)} km) flagged${nb.flagged >= 5 ? ": likely weather or water" : nb.flagged <= 1 ? ": the problem looks local to this plot" : ""}`;
    if (!nb.flagged) reads += box("Neighbours", `0 of ${nb.n} nearest flagged`, tip);
    else {
      reads += `<button type="button" class="wread wnb" aria-expanded="false" aria-controls="wnb-panel" title="${esc(tip)}">
        <h3>Neighbours<span class="wnb-v">View</span></h3><b>${nb.flagged} of ${nb.n} nearest flagged</b></button>`;
      nbPanel = `<div class="wnb-panel" id="wnb-panel" hidden><h3>Flagged neighbours, nearest first</h3>
        <ul class="wnb-list">${nb.list.map(([n, km]) => `<li><a href="${caseHref(n.plot)}">${kindDot(n.status)}<span class="wnb-n">${esc(whoName(n.plot))}</span></a>
          <span class="sub">${esc(statusName(n.status))}, ${km.toFixed(1)} km</span></li>`).join("")}</ul></div>`;
    }
  }
  const past = (M.past_seasons || []).map(d => d.slice(0, 4));
  return `<section class="card wcard">${head}${lateNote}
    ${unranked ? `<p class="lead">${unrankedLead}</p>` : showTiming ? watchSays(s, raw, D, z, nb) : ""}
    ${showTiming && watch.data && (watch.data.curves[name] || {}).c ? `<div class="wkey" aria-hidden="true"><span><i style="border-color:var(--ink)"></i>This plot, this season</span><span><i style="border-color:var(--w-dist)"></i>${esc(z || "District")} median, this season</span>${past.map((y, i) => `<span><i style="border-color:var(--w-past);${i ? "" : "border-top-style:dashed"}"></i>This plot, ${y} season</span>`).join("")}</div>
    <div class="wfig" id="wfig"></div>` : showTiming ? "" : `<p class="note">This season's radar lines and planting timing stay hidden until the 2026 test is read.</p>`}
    ${reads ? `<div class="wreads">${reads}</div>${nbPanel}` : ""}</section>`;
}

/* The plot's radar line this season (to today) against its district's typical line and its own two past main seasons. */
function drawWatchChart(name){
  const el = document.getElementById("wfig"), C = watch.data && watch.data.curves[name];
  if (!el || !C) return;
  const M = watch.data.meta, x0 = M.curve_grid_from, step = M.curve_step, x1 = 160, day = season.data.meta.days, typ = districtTypical(watchDistrict(name)) || [];
  const W = el.clientWidth, H = el.clientHeight, m = {l:40, r:W < 520 ? 16 : 112, t:24, b:30};
  if (W < 200 || H < 100) return;
  const all = [...C.c, ...typ, ...C.p.flat()].filter(v => v != null);
  if (!all.length) return;
  const lo = Math.floor(Math.min(...all) - 1), hi = Math.ceil(Math.max(...all) + 1);
  const X = d => m.l + (d - x0) / (x1 - x0) * (W - m.l - m.r), Y = v => m.t + (hi - v) / (hi - lo) * (H - m.t - m.b);
  const path = a => { let s = "", pen = false; a.forEach((v, i) => { if (v == null){ pen = false; return; } s += `${pen ? "L" : "M"}${X(x0 + i * step).toFixed(1)} ${Y(v).toFixed(1)}`; pen = true; }); return s; };
  const last = a => { for (let i = a.length - 1; i >= 0; i--) if (a[i] != null) return [x0 + i * step, a[i]]; return null; };
  let s = "";
  for (let v = Math.ceil(lo / 4) * 4; v <= hi; v += 4) s += `<line x1="${m.l}" x2="${W - m.r}" y1="${Y(v)}" y2="${Y(v)}" stroke="var(--line)"/><text x="${m.l - 6}" y="${Y(v) + 4}" text-anchor="end">${v}</text>`;
  (W < 520 ? [0, 60, 120] : [0, 30, 60, 90, 120, 150]).forEach(d => { s += `<text x="${X(d)}" y="${H - 8}" text-anchor="middle">${d === 0 ? "Season opens" : "Day " + d}</text>`; });
  s += `<text x="${m.l - 6}" y="${m.t - 10}" text-anchor="end">dB</text>`;
  s += `<rect x="${X(day)}" y="${m.t}" width="${Math.max(0, X(x1) - X(day))}" height="${H - m.t - m.b}" fill="var(--sunk)" opacity=".7"/><text x="${X(day) + 8}" y="${m.t + 14}">not seen yet</text>`;
  C.p.forEach((a, i) => { s += `<path d="${path(a)}" fill="none" stroke="var(--w-past)" stroke-width="1.5"${i ? "" : ' stroke-dasharray="4 4"'}/>`; });
  s += `<path d="${path(typ)}" fill="none" stroke="var(--w-dist)" stroke-width="2"/><path d="${path(C.c)}" fill="none" stroke="var(--ink)" stroke-width="2.5" stroke-linejoin="round"/>`;
  const pt = last(C.c); if (pt) s += `<circle cx="${X(pt[0])}" cy="${Y(pt[1])}" r="4.5" fill="var(--ink)" stroke="var(--surface)" stroke-width="2"/>`;
  s += `<line x1="${X(day)}" x2="${X(day)}" y1="${m.t}" y2="${H - m.b}" stroke="var(--ink)" stroke-width="1.5"/><text x="${X(day)}" y="${m.t - 10}" text-anchor="middle" class="wtoday">Day ${day}, ${wbDate(season.data.meta.archive_end)}</text>`;
  if (W >= 520){
    const ends = C.p.map((a, i) => [last(a), (M.past_seasons[i] || "").slice(0, 4)]).filter(([e]) => e).map(([e, t]) => [Y(e[1]), `${t} season`]).sort((a, b) => a[0] - b[0]);
    for (let i = 1; i < ends.length; i++) if (ends[i][0] - ends[i - 1][0] < 15) ends[i][0] = ends[i - 1][0] + 15;
    s += ends.map(([y, t]) => `<text class="wlab" x="${W - m.r + 8}" y="${y + 4}">${t}</text>`).join("");
  }
  s += `<line class="wxh" y1="${m.t}" y2="${H - m.b}" stroke="var(--faint)" visibility="hidden"/><rect class="whit" x="${m.l}" y="${m.t}" width="${W - m.l - m.r}" height="${H - m.t - m.b}" fill="transparent"/>`;
  el.innerHTML = `<svg role="img" aria-label="Radar line this season to day ${day}, the district's median line and two past seasons">${s}</svg>`;
  const hit = el.querySelector(".whit"), xh = el.querySelector(".wxh"), at = (a, i) => a[i] == null ? "–" : `${a[i].toFixed(1)} dB`;
  hit.addEventListener("mousemove", e => {
    const b = el.getBoundingClientRect(), i = Math.max(0, Math.round(((e.clientX - b.left - m.l) / (W - m.l - m.r) * (x1 - x0)) / step)), d = x0 + i * step;
    xh.setAttribute("x1", X(d)); xh.setAttribute("x2", X(d)); xh.setAttribute("visibility", "visible");
    tipEl.textContent = `Day ${d}. This plot ${d <= day ? at(C.c, i) : "not seen yet"}, district median ${d <= day ? at(typ, i) : "–"}, ${(M.past_seasons || []).map((p, j) => `${p.slice(0, 4)}: ${at(C.p[j], i)}`).join(", ")}`;
    tipEl.hidden = false; tipEl.style.left = `${Math.min(e.pageX + 12, scrollX + innerWidth - tipEl.offsetWidth - 8)}px`; tipEl.style.top = `${e.pageY + 14}px`;
  });
  hit.addEventListener("mouseleave", () => { xh.setAttribute("visibility", "hidden"); tipHide(); });
}
let watchRO = null;
function wireWatch(name){
  if (!document.getElementById("wfig")) return;
  drawWatchChart(name);
  if (watchRO) watchRO.disconnect();
  const el = document.getElementById("wfig");
  if (el){ watchRO = new ResizeObserver(() => drawWatchChart(name)); watchRO.observe(el); }
}

/* 11 Dec: the Neighbours tile shows or hides its panel */
document.addEventListener("click", e => {
  const b = e.target.closest && e.target.closest(".wnb"); if (!b) return;
  const p = document.getElementById("wnb-panel"); if (!p) return;
  const open = p.hidden; p.hidden = !open; b.setAttribute("aria-expanded", String(open));
});
