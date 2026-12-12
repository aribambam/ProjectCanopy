/* 10 Dec: the radar section as seasons. A summary line, a "how to read" key drawn from a normal season,
 * one row per year with each season against the plain's normal season, and the full timeline folded underneath.
 * The normal band is worked out here from 100 blocks and kept for this browser tab; for real it would come from the server. */
(function(){
const DAY = 864e5, Y0 = -28, Y1 = -12, MON = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"];
const d2t = s => new Date(s + "T00:00:00Z").getTime();
const my = s => { const d = new Date(d2t(s)); return `${MON[d.getUTCMonth()]} ${d.getUTCFullYear()}`; };
const yr = s => new Date(d2t(s)).getUTCFullYear();
const half = s => new Date(d2t(s)).getUTCMonth() < 7 ? 0 : 1;
const VERD = {missed_season:"Not planted", amplitude_shortfall:"Weak crop", flood_damage:"Flood damage"};
const verdict = h => h.excluded_from_training ? {k:"out", m:"–", t:"Not counted"}
  : h.distress ? {k:"bad", m:h.reasons[0] === "missed_season" ? "✗" : "!", t:h.reasons.map(r => VERD[r] || r).join(", ")}
  : {k:"ok", m:"✓", t:"Normal"};
/* 12 Dec: why the Sep 2022 season is "Not counted", on the label itself (Arielle): one satellite pass on one orbit
 * in its first three months, so harvests couldn't be dated and planted fields read as missed (execution notes, window
 * 2022-10-04). The line is still drawn from the readings there are. */
const OUT_TIP = "Too few satellite passes this season to judge any field, so it isn't counted for any farmer. The line is drawn from the few readings there are.";
const COL = {ok:"var(--ink)", bad:"var(--bad)", out:"var(--faint)"};
const ys = (v, top, h) => top + (Y1 - Math.max(Y0, Math.min(Y1, v))) / (Y1 - Y0) * h;
const path = pts => pts.map((p, i) => `${i ? "L" : "M"}${p[0].toFixed(1)},${p[1].toFixed(1)}`).join("");
function smooth(pts){   /* both passes by date, rolling median of 3: the smoothing the season finder uses */
  const s = [...pts].sort((a, b) => a.t - b.t);
  return s.map((p, i) => { const w = s.slice(Math.max(0, i - 1), i + 2).map(q => q.v).sort((a, b) => a - b); return {t:p.t, v:w[Math.floor(w.length / 2)]}; });
}

/* the plain's normal season: middle half of normal seasons on 100 blocks, by days since the season began, per half-year */
let REF = null, REF_P = null;
function reference(){
  if (REF) return Promise.resolve(REF);
  try { const c = JSON.parse(sessionStorage.getItem("canopy.svref")); if (c) return Promise.resolve(REF = c); } catch(e){}
  return REF_P || (REF_P = (async () => {
    const get = u => fetch(u).then(r => r.json());
    const P = await get("/api/portfolio");
    const ids = P.plots.filter(p => p.risk_rank != null).map(p => p.plot).filter((_, i) => i % 5 === 0).slice(0, 100);
    const bins = [{}, {}];
    for (let i = 0; i < ids.length; i += 10){
      const cs = await Promise.all(ids.slice(i, i + 10).map(id => get(`/api/plots/${id}/case`).catch(() => null)));
      cs.filter(Boolean).forEach(c => {
        const sm = smooth(c.radar.map(r => ({t:d2t(r.date), v:r.vh})));
        c.history.filter(h => !h.distress && !h.excluded_from_training).forEach(h => {
          const t0 = d2t(h.window_start), b = bins[half(h.window_start)];
          sm.forEach(p => { const d = (p.t - t0) / DAY; if (d >= -30 && d <= 180){ const k = Math.round(d / 10) * 10; (b[k] = b[k] || []).push(p.v); } });
        });
      });
    }
    const q = (a, f) => { const s = [...a].sort((x, y) => x - y); return s[Math.min(s.length - 1, Math.floor(f * s.length))]; };
    REF = bins.map(b => Object.keys(b).map(Number).sort((a, c) => a - c).filter(k => b[k].length >= 8)
      .map(k => ({d:k, lo:q(b[k], .25), md:q(b[k], .5), hi:q(b[k], .75)})));
    sessionStorage.setItem("canopy.svref", JSON.stringify(REF));
    return REF;
  })());
}
const bandSVG = (r, x, y) => r && r.length ? `<path d="${path(r.map(p => [x(p.d), y(p.hi)]))}${path(r.slice().reverse().map(p => [x(p.d), y(p.lo)])).replace("M", "L")}Z" fill="var(--sunk)"/>
  <path d="${path(r.map(p => [x(p.d), y(p.md)]))}" fill="none" stroke="var(--faint)" stroke-dasharray="3 3" stroke-width="1"/>` : "";

/* the key: a normal season, with what each part means */
function key(ref){
  const r = ref ? ref[0] : null, W = 300, H = 104, x = d => 6 + (d + 30) / 210 * (W - 12), y = v => ys(v, 8, H - 16);
  let s = bandSVG(r, x, y) + `<line x1="${x(0)}" x2="${x(0)}" y1="4" y2="${H - 4}" stroke="var(--line)"/><text x="${x(0) + 4}" y="${H - 6}" style="font-size:10.5px">season starts</text>`;
  if (r && r.length){
    const lo = r.reduce((a, p) => p.md < a.md ? p : a), after = r.filter(p => p.d > lo.d), mx = Math.max(...after.map(p => p.md)), top = after.find(p => p.md >= mx - 0.6);
    const mid = r.filter(p => p.d > lo.d && p.d < top.d).reduce((a, p) => Math.abs(p.md - (lo.md + top.md) / 2) < Math.abs(a.md - (lo.md + top.md) / 2) ? p : a, top);
    [[lo, "1", 14], [mid, "2", -10], [top, "3", -10]].forEach(([p, n, dy]) => s += `<circle cx="${x(p.d)}" cy="${y(p.md)}" r="3" fill="var(--ink)"/>
      <text x="${x(p.d) + 6}" y="${y(p.md) + dy}" style="fill:var(--ink); font-size:12px; font-weight:600">${n}</text>`);
  }
  return `<div class="sv-key"><svg viewBox="0 0 ${W} ${H}" width="${W}" height="${H}" aria-hidden="true">${s}</svg>
    <div><p class="sv-key-h">How to read each season <button type="button" class="sv-key-x" data-tip="Hide this guide on every case. Show it again in Options." onclick="guideSet(false)">Hide</button></p>
    <ol><li><b>Dips</b> when the field is flooded for planting</li><li><b>Climbs</b> as the rice grows</li><li><b>Levels off</b> when it is grown, until harvest</li></ol>
    <p class="sub">Grey is a normal season on the plain; the line is this farmer's field. The upright line is when planting began across the plain. A flat line means nothing was planted. A weak crop climbs clearly less than this farmer's other seasons.</p>
    <p class="sub sv-call">One miss between normal seasons can be a water shortage, a rest or a family matter. Two or more, or a miss in the latest seasons, is a warning.</p></div></div>`;
}

let AMP = null;
const ampLoad = () => AMP ? Promise.resolve(AMP) : fetch("amp.json").then(r => r.json()).then(j => AMP = j).catch(() => AMP = {});
function climb(plot, h){
  const rows = (AMP || {})[plot]; if (!rows) return null;
  const t = d2t(h.window_start), best = rows.reduce((a, r) => !a || Math.abs(d2t(r[0]) - t) < Math.abs(d2t(a[0]) - t) ? r : a, null);
  return best && Math.abs(d2t(best[0]) - t) < 70 * DAY ? {amp:best[1], ref:best[2], own:best[3] === "own_history"} : null;
}
/* one season, small */
function cell(h, sm, ref, plot){
  if (!h) return `<div class="sv-cell"><span class="sv-v none">No record for this season</span></div>`;
  const v = verdict(h), t0 = d2t(h.window_start), r = ref ? ref[half(h.window_start)] : null;
  const W = 420, H = 78, x = d => 4 + (d + 30) / 210 * (W - 8), y = v => ys(v, 4, H - 8);
  const mine = sm.map(p => ({d:(p.t - t0) / DAY, v:p.v})).filter(p => p.d >= -30 && p.d <= 180);
  return `<button type="button" class="sv-cell" data-season="season:${h.window_start}" data-tip="${esc(my(h.window_start))} season: ${esc(v.t.toLowerCase())}">
    <svg viewBox="0 0 ${W} ${H}" width="100%" aria-hidden="true">${bandSVG(r, x, y)}
      <line x1="${x(0)}" x2="${x(0)}" y1="2" y2="${H - 2}" stroke="var(--line)"/>
      <path d="${path(mine.map(p => [x(p.d), y(p.v)]))}" fill="none" stroke="${COL[v.k]}" stroke-width="2" stroke-linejoin="round"/></svg>
    <span class="sv-v ${v.k}">${v.m} ${h.excluded_from_training ? `<span class="sv-why" data-tip="${OUT_TIP}">${v.t}</span>` : v.t}</span><span class="sv-d">From ${my(h.window_start)}${(() => { const a = (h.reasons || []).includes("amplitude_shortfall") && climb(plot, h);
      return a && a.ref != null ? `. Climbed ${a.amp} dB; ${a.own ? "this farmer usually climbs" : "the plain usually climbs"} ${a.ref} dB` : ""; })()}</span></button>`;
}

function grid(c, ref){
  const sm = smooth(c.radar.map(r => ({t:d2t(r.date), v:r.vh})));
  const years = [...new Set(c.history.map(h => yr(h.window_start)))].sort();
  return `<div class="sv-grid"><span class="sv-hd"></span><span class="sv-hd">First season of the year</span><span class="sv-hd">Second season of the year</span>
    ${years.map(y => { const hs = c.history.filter(h => yr(h.window_start) === y);
      return `<span class="sv-yr">${y}</span>${cell(hs.find(h => half(h.window_start) === 0), sm, ref, c.plot)}${cell(hs.find(h => half(h.window_start) === 1), sm, ref, c.plot)}`; }).join("")}</div>`;
}

/* "6 not planted, none planted since Mar 2023": each kind of bad season, then the trend up to the latest (10 Dec) */
function badText(history){
  const n = history.filter(h => !h.excluded_from_training), bad = n.filter(h => h.distress);
  if (!bad.length) return "";
  const kinds = {}; bad.forEach(h => { const t = verdict(h).t.toLowerCase(); kinds[t] = (kinds[t] || 0) + 1; });
  const counts = Object.entries(kinds).map(([t, k]) => `${k} ${k > 1 && t === "weak crop" ? "weak crops" : t}`).join(", ");
  const byDate = [...n].sort((x, y) => x.window_start < y.window_start ? -1 : 1);
  let run = 0; for (let i = byDate.length - 1; i >= 0 && byDate[i].distress; i--) run++;
  const from = run ? byDate[byDate.length - run] : null;
  const allMissed = run && byDate.slice(-run).every(h => verdict(h).t.toLowerCase() === "not planted");
  return counts + (run >= 2 ? `, none ${allMissed ? "planted" : "normal"} since ${my(from.window_start)}`
    : bad.length <= 2 ? ` (${bad.map(h => my(h.window_start)).join(", ")})`
    : run === 1 ? `, the latest in ${my(from.window_start)}` : "");
}
window.svBadText = badText;
function summary(c){
  const n = c.history.filter(h => !h.excluded_from_training), ok = n.filter(h => !h.distress).length, bad = n.filter(h => h.distress);
  const what = bad.length ? badText(c.history) + "." : "";
  return `<p class="sv-sum"><b>${n.length ? `${ok} of ${n.length} seasons normal.` : "No seasons found yet."}</b>${what ? ` <span class="sv-bad">${what}</span>` : ""} <button type="button" class="info" data-tip="${SEASONS_TIP}" aria-label="${SEASONS_TIP}">i</button></p>`;
}

/* B: the full timeline, one smoothed line, each season shaded by its verdict and labelled above */
function timeline(c){
  const pts = c.radar.map(r => ({t:d2t(r.date), v:r.vh})); if (!pts.length) return "";
  const sm = smooth(pts), t0 = Math.min(...pts.map(p => p.t)), t1 = Math.max(...pts.map(p => p.t));
  const W = 1040, H = 270, L = 44, R = 10, T = 46, B = 26, x = t => L + (t - t0) / (t1 - t0) * (W - L - R), y = v => ys(v, T, H - T - B);
  let s = "";
  c.history.forEach(h => { const v = verdict(h), a = x(Math.max(t0, d2t(h.window_start))), b = x(Math.min(t1, d2t(h.window_end)));
    const fill = v.k === "ok" ? "color-mix(in srgb, var(--accent) 9%, transparent)" : v.k === "bad" ? "color-mix(in srgb, var(--bad) 10%, transparent)" : "url(#sv-hatch)";
    s += `<rect data-ref="season:${h.window_start}" class="win-band" x="${a}" y="${T}" width="${Math.max(3, b - a)}" height="${H - T - B}" style="fill:${fill}"/>`;
    s += `<text x="${(a + b) / 2}" y="${T - 22}" text-anchor="middle">${my(h.window_start)}</text>`;
    s += `<text x="${(a + b) / 2}" y="${T - 8}" text-anchor="middle" style="fill:${v.k === "bad" ? "var(--bad)" : v.k === "ok" ? "var(--accent)" : "var(--faint)"}; font-weight:600">${v.m} ${v.t}</text>`; });
  for (let v = -26; v <= -14; v += 4) s += `<line x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}" stroke="var(--hair)"/><text x="${L - 6}" y="${y(v) + 4}" text-anchor="end">${v}</text>`;
  for (let k = new Date(t0).getUTCFullYear() + 1; d2t(`${k}-01-01`) < t1; k++) s += `<text x="${x(d2t(`${k}-01-01`))}" y="${H - 8}" text-anchor="middle">${k}</text>`;
  s += `<text x="${L - 6}" y="${y(-12.4)}" text-anchor="end" style="font-size:10.5px">crop</text><text x="${L - 6}" y="${y(-27.8)}" text-anchor="end" style="font-size:10.5px">water</text>`;
  s += pts.map(p => `<circle cx="${x(p.t).toFixed(1)}" cy="${y(p.v).toFixed(1)}" r="1.6" fill="var(--faint)" opacity=".45"/>`).join("");
  s += `<path d="${path(sm.map(p => [x(p.t), y(p.v)]))}" fill="none" stroke="var(--ink)" stroke-width="1.6" stroke-linejoin="round"/>`;
  return `<svg class="chart sv-tl" viewBox="0 0 ${W} ${H}" role="img" aria-label="Radar signal over time, with each season's verdict">
    <defs><pattern id="sv-hatch" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><line x1="0" x2="0" y1="0" y2="6" stroke="var(--line)" stroke-width="2"/></pattern></defs>${s}</svg>
    <div class="sv-tl-k">
      <span><svg width="22" height="10" aria-hidden="true"><line x1="1" x2="21" y1="5" y2="5" stroke="var(--ink)" stroke-width="1.6"/></svg>smoothed radar signal</span>
      <span><svg width="10" height="10" aria-hidden="true"><circle cx="5" cy="5" r="2.2" fill="var(--faint)"/></svg>6-day reading</span>
      <span><svg width="44" height="12" aria-hidden="true"><defs><pattern id="sv-hatch-k" width="4" height="4" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><line x1="0" x2="0" y1="0" y2="4" stroke="var(--line)" stroke-width="1.5"/></pattern></defs>
        <rect x="0" y="0" width="13" height="12" fill="color-mix(in srgb, var(--accent) 16%, transparent)"/><rect x="15" y="0" width="13" height="12" fill="color-mix(in srgb, var(--bad) 18%, transparent)"/><rect x="30" y="0" width="13" height="12" fill="url(#sv-hatch-k)"/></svg>seasons</span></div>`;
}

/* entry points used by app.js and applicant.js */
window.svSection = c => `${summary(c)}<div id="sv-body">${key(REF)}${grid(c, REF)}</div>`;
window.svDraw = c => {
  const tl = document.getElementById("radar");
  if (tl){ tl.innerHTML = timeline(c);   /* the key sits below the chart area, out of the chart's scrolling and sizing */
    const k = tl.querySelector(".sv-tl-k"), old = tl.parentNode.querySelector(":scope > .sv-tl-k");
    if (old) old.remove(); if (k) tl.after(k); }
  if (!REF || !AMP) Promise.all([reference(), ampLoad()]).then(([ref]) => { const b = document.getElementById("sv-body"); if (b && b.dataset.plot === c.plot){ b.innerHTML = key(ref) + grid(c, ref); wireSeasons(); } });
  const b = document.getElementById("sv-body"); if (b) b.dataset.plot = c.plot;
};
})();
