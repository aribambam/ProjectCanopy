/* How to read the radar (UAT round 1, 3 Dec 2026): T1 found the case's radar chart hard to read and to judge by, so
 * this page teaches it on real blocks. One season step by step, then a normal season, a missed one and a weak crop,
 * each beside the normal seasons around it, then how to make your own call. Linked from Step 1 of a case (#/read-radar).
 * The examples are seasons from before mid-2025, so nothing here shows the replayed Oct 2025 season or the sealed 2026 one.
 * Every date and figure in the text is read from the block's own readings when the page opens. */
const RG_EX = {
  step:   {plot:"mada_0448", season:"2024-09-23"},
  normal: {plot:"mada_0442", season:"2024-09-23"},
  missed: {plot:"mada_0410", season:"2023-10-11"},
  weak:   {plot:"mada_0195", season:"2024-09-23"},
};
const RG_DAY = 864e5;
const RG_END = new Date("2025-08-31").getTime();   /* the charts stop before the Oct 2025 season, the one the Monitor replays */
const rgT = d => new Date(d).getTime();
const rgDate = t => new Date(t).toISOString().slice(0, 10);
const rgDb = v => `${v < 0 ? "−" : ""}${Math.abs(v).toFixed(0)} dB`;

/* The block's readings from its main satellite pass (the one with the most readings), with the shape: each reading
 * and its two neighbours, middle value taken, so a single stray reading doesn't bend the line. */
function rgSeries(c){
  const n = {}; c.radar.forEach(r => n[r.orbit] = (n[r.orbit] || 0) + 1);
  const main = Object.keys(n).sort((a, b) => n[b] - n[a])[0];
  const pts = c.radar.filter(r => r.orbit === main).map(r => ({t:rgT(r.date), d:r.date, v:r.vh})).sort((a, b) => a.t - b.t);
  pts.forEach((p, i) => { const w = pts.slice(Math.max(0, i - 1), i + 2).map(q => q.v).sort((a, b) => a - b); p.s = w[Math.floor(w.length / 2)]; });
  return pts;
}
/* The season around a planting window: the seasons either side, and its verdict as the case's chips give it. */
function rgSeason(c, start){
  const hs = [...c.history].sort((a, b) => a.window_start.localeCompare(b.window_start)), i = hs.findIndex(h => h.window_start === start);
  return {h:hs[i], prev:hs[i - 1], next:hs[i + 1]};
}
const rgVerdict = h => h.excluded_from_training ? ["out", "–", "left out"] : h.distress ? ["bad", h.reasons[0] === "amplitude_shortfall" ? "!" : "✗",
  h.reasons.map(r => (SEASON_VERDICT[r] || [REASONS[r] || r])[0]).join(", ")] : ["ok", "✓", "normal"];
const rgChip = h => { const [k, m, t] = rgVerdict(h); return `<span class="sv sv-${k}"><b>${m}</b>${monthYear(h.window_start)}<span>${t}</span></span>`; };
/* The lowest point of a season (the planting flood), the highest after it (the grown crop) and the first clear drop after that (harvest). */
function rgShape(pts, h){
  const a = rgT(h.window_start) - 15 * RG_DAY, b = rgT(h.window_end) + 45 * RG_DAY;
  const win = pts.filter(p => p.t >= a && p.t <= b);
  if (!win.length) return null;
  const flood = win.reduce((m, p) => p.s < m.s ? p : m), before = pts.filter(p => p.t >= a - 60 * RG_DAY && p.t < a);
  const grow = pts.filter(p => p.t > flood.t && p.t <= flood.t + 130 * RG_DAY);
  const peak = grow.length ? grow.reduce((m, p) => p.s > m.s ? p : m) : null;
  const harvest = peak ? pts.find(p => p.t > peak.t && p.t <= peak.t + 60 * RG_DAY && p.s <= peak.s - 3) : null;
  const base = before.length ? before.map(p => p.s).sort((x, y) => x - y)[Math.floor(before.length / 2)] : null;
  return {flood, peak, harvest, dip:base == null ? null : base - flood.s, rise:peak ? peak.s - flood.s : null};
}

/* One example's chart: the readings of the main pass as dots, the shape behind them, each season's verdict above it,
 * and an optional numbered walk through one season. The case chart's planting bands are left out here: a long planting
 * band can run across a missed season and blur the lesson. */
function rgChart(el, c, pts, from, to, opt = {}){
  const W = el.clientWidth, H = el.clientHeight, m = {l:44, r:16, t:40, b:28};
  if (W < 200) return;
  to = Math.min(to, RG_END);
  const span = pts.filter(p => p.t >= from && p.t <= to);
  if (!span.length){ el.innerHTML = `<p class="note">No readings for this stretch.</p>`; return; }
  const lo = Math.floor(Math.min(...span.map(p => p.v)) - 1), hi = Math.ceil(Math.max(...span.map(p => p.v)) + 1);
  const X = t => m.l + (t - from) / (to - from) * (W - m.l - m.r), Y = v => m.t + (hi - v) / (hi - lo) * (H - m.t - m.b);
  const cl = t => Math.max(m.l, Math.min(W - m.r, X(t)));
  let s = "";
  const top = Math.floor(hi / 4) * 4;
  for (let v = Math.ceil(lo / 4) * 4; v <= hi; v += 4) s += `<line x1="${m.l}" x2="${W - m.r}" y1="${Y(v)}" y2="${Y(v)}" stroke="var(--line)"/><text x="${m.l - 6}" y="${Y(v) + 4}" text-anchor="end">${v}${v === top ? " dB" : ""}</text>`;
  /* each season's verdict over its planting window, for the seasons wholly in view; the one the chart is about in full */
  c.history.forEach(h => { const a = rgT(h.window_start), b = rgT(h.window_end);
    if (a < from || b > to) return;
    const [k, mk, t] = rgVerdict(h), mid = (X(a) + X(b)) / 2, hot = opt.mark && h.window_start === opt.mark;
    s += `<text x="${mid}" y="${m.t - 10}" text-anchor="middle" class="rg-sv rg-${k}${hot ? " rg-hot" : ""}">${mk} ${monthYear(h.window_start)}${hot ? " " + t : ""}</text>`; });
  /* months along the bottom, every third */
  for (let d = new Date(from); d.getTime() <= to; d.setMonth(d.getMonth() + 1)){
    if (d.getDate() !== 1){ d.setDate(1); continue; }
    if (d.getMonth() % 3) continue;
    s += `<text x="${X(d.getTime())}" y="${H - 8}" text-anchor="middle">${MONTHS[d.getMonth()]} ${d.getFullYear()}</text>`;
  }
  const line = span.map((p, i) => `${i ? "L" : "M"}${X(p.t).toFixed(1)} ${Y(p.s).toFixed(1)}`).join("");
  s += `<path d="${line}" fill="none" stroke="var(--accent)" stroke-width="7" stroke-linejoin="round" stroke-linecap="round" opacity=".28"/>`;
  s += `<polyline fill="none" stroke="var(--ink)" stroke-width="1" opacity=".35" points="${span.map(p => `${X(p.t).toFixed(1)},${Y(p.v).toFixed(1)}`).join(" ")}"/>`;
  s += span.map(p => `<circle cx="${X(p.t).toFixed(1)}" cy="${Y(p.v).toFixed(1)}" r="2.6" fill="var(--ink)"/>`).join("");
  (opt.steps || []).forEach(([p, n, below]) => { if (!p) return;
    const cx = X(p.t), cy = Y(p.s) + (below ? 20 : -20);
    s += `<line x1="${cx}" x2="${cx}" y1="${Y(p.s)}" y2="${cy}" stroke="var(--ink)"/><circle cx="${cx}" cy="${cy}" r="11" fill="var(--ink)" stroke="var(--surface)" stroke-width="2"/><text x="${cx}" y="${cy + 4}" text-anchor="middle" class="rg-n">${n}</text>`; });
  s += `<line class="rg-xh" y1="${m.t}" y2="${H - m.b}" stroke="var(--faint)" visibility="hidden"/><rect class="rg-hit" x="${m.l}" y="${m.t}" width="${W - m.l - m.r}" height="${H - m.t - m.b}" fill="transparent"/>`;
  el.innerHTML = `<svg role="img" aria-label="${esc(opt.label || "Radar readings")}">${s}</svg>`;
  const hit = el.querySelector(".rg-hit"), xh = el.querySelector(".rg-xh");
  hit.addEventListener("mousemove", e => {
    const t = from + (e.clientX - el.getBoundingClientRect().left - m.l) / (W - m.l - m.r) * (to - from);
    const p = span.reduce((b, q) => Math.abs(q.t - t) < Math.abs(b.t - t) ? q : b);
    xh.setAttribute("x1", X(p.t)); xh.setAttribute("x2", X(p.t)); xh.setAttribute("visibility", "visible");
    tipEl.textContent = `${wbDate(p.d)} · ${p.v.toFixed(1)} dB`;
    tipEl.hidden = false; tipEl.style.left = `${Math.min(e.pageX + 12, scrollX + innerWidth - tipEl.offsetWidth - 8)}px`; tipEl.style.top = `${e.pageY + 14}px`;
  });
  hit.addEventListener("mouseleave", () => { xh.setAttribute("visibility", "hidden"); tipHide(); });
}

async function renderRadarGuide(){
  $app.innerHTML = `<p class="loading">Loading the examples…</p>`;
  const tok = routeTok, C = {};
  try { await Promise.all(Object.entries(RG_EX).map(async ([k, e]) => { C[k] = await getCase(e.plot); })); }
  catch(e){ $app.innerHTML = `<p class="error">Couldn't load the examples (${esc(e.message)}).</p>`; return; }
  if (tok !== routeTok) return;
  const P = {}, S = {}, F = {};
  for (const k in RG_EX){
    P[k] = rgSeries(C[k]); S[k] = rgSeason(C[k], RG_EX[k].season);
    F[k] = {h:rgShape(P[k], S[k].h), prev:S[k].prev && rgShape(P[k], S[k].prev), next:S[k].next && rgShape(P[k], S[k].next)};
  }
  const st = F.step.h, who = n => esc(typeof whoName === "function" ? whoName(n) : n);
  const open = n => `<a href="#/field/${encodeURIComponent(n)}">Open ${who(n)}'s case ›</a>`;
  const nbLow = k => [F[k].prev, F[k].next].filter(Boolean).map(f => rgDb(f.flood.s)).join(" and "), nbRise = k => Math.min(...[F[k].prev, F[k].next].filter(Boolean).map(f => f.rise));
  const ex = (k, title, see, means, weigh) => `<section class="rg-ex"><h3>${title} ${rgChip(S[k].h)}</h3>
      <div class="rg-fig" id="rg-${k}"></div>
      <dl class="rg-dl"><dt>What you see</dt><dd>${see}</dd><dt>What it means</dt><dd>${means}</dd><dt>What to weigh</dt><dd>${weigh}</dd></dl>
      <p class="rg-open">${open(RG_EX[k].plot)}</p></section>`;
  $app.innerHTML = `<article class="guide rg">
    <p><button type="button" class="linkish" id="rg-back">‹ Back</button></p>
    <h1>How to read the radar</h1>
    <p class="sub">The radar chart in Step 1 of a case, explained on real blocks.</p>

    <h2>What the chart shows</h2>
    <p>Each dot is one reading of the block by the Sentinel-1 satellite, about every 12 days. The radar sees through
    cloud, so there are no gaps in the wet season. What it measures is how much of its signal bounces back:
    <b>low means water</b> (a flooded field sends the signal away), <b>high means crop</b> (rice plants send more of it back).</p>
    <p>A rice season therefore draws a <b>dip, then a climb</b>. On the charts below, the soft green line traces that
    shape through the dots, and the label above each season is its verdict, as the chips under the case chart give it.</p>

    <h2>One season, step by step</h2>
    <div class="rg-fig rg-big" id="rg-step"></div>
    <ol class="rg-steps">
      <li><b>Flooded for planting</b>${st && st.flood ? `, ${wbDate(st.flood.d)}` : ""}. Farmers flood the field before planting, so the line drops to its lowest${st && st.flood ? ` (${rgDb(st.flood.s)})` : ""}.</li>
      <li><b>Rice growing</b>${st && st.peak ? `, to ${wbDate(st.peak.d)}` : ""}. As the plants grow and fill the water, the line climbs back up${st && st.rise ? `, about ${st.rise.toFixed(0)} dB in this season` : ""}. A taller climb means a fuller crop.</li>
      <li><b>Harvest</b>${st && st.harvest ? `, around ${wbDate(st.harvest.d)}` : ""}. The crop is cut and the line falls, then waits for the next season's flood.</li>
    </ol>
    <p>${open(RG_EX.step.plot)}</p>

    <h2>Three seasons to compare</h2>
    <p>Each chart below shows one season with the normal seasons before and after it, so you can see the difference on the same block.</p>
    ${ex("normal", "A normal season",
      `A deep dip${F.normal.h ? ` (down to ${rgDb(F.normal.h.flood.s)})` : ""}, then a full climb${F.normal.h && F.normal.h.rise ? ` (about ${F.normal.h.rise.toFixed(0)} dB)` : ""}, the same shape as the seasons either side.`,
      "The field was flooded, planted and grew a full crop.",
      "Nothing to weigh. Most seasons on most blocks look like this.")}
    ${ex("missed", "A missed season",
      `No dip in the ${monthYear(S.missed.h.window_start)} season: the line stays high${F.missed.h ? `, never below ${rgDb(F.missed.h.flood.s)}` : ""}, while the seasons either side drop to ${nbLow("missed")}.`,
      "The field was not flooded when the plain planted, so it was most likely not planted that season.",
      "One miss between normal seasons can be a water shortage, a rest or a family matter. Two or more, or a miss in the latest seasons, is a warning.")}
    ${ex("weak", "A weak crop",
      `The field floods, but the climb after it is short${F.weak.h && F.weak.h.rise ? ` (about ${F.weak.h.rise.toFixed(0)} dB)` : ""}, against about ${nbRise("weak").toFixed(0)} dB in the seasons either side.`,
      "The field was planted, but the crop came up thin: pests, disease, too little water or a late start.",
      "Weaker than a miss on its own. It matters more if it repeats, or if the latest seasons are weak.")}

    <h2>Making your own call</h2>
    <ol class="rg-call">
      <li><b>Count the full dips and climbs.</b> The chips under the case chart count them for you, for example “8 of 9 normal”.</li>
      <li><b>Look at the latest seasons first.</b> What the farm did in the last year or two says more than what it did in 2021.</li>
      <li><b>See whether a bad season stands alone.</b> One missed or weak season between normal ones is often a one-off. Two or more in a row is a pattern.</li>
      <li><b>Trust the chips over the shading.</b> The shaded bands in the case chart mark where the radar found a planting, and can run on across the next season. The chips under the chart give each season's verdict.</li>
      <li><b>A “left out” season doesn't count.</b> That season was left out for every block, so it counts neither for nor against the farmer.</li>
      <li><b>Read the shape, not single dots.</b> One dot far from the rest is usually noise (wet soil, wind on the water). In the case chart the dots come in two shades, two satellite passes from different angles; they sit a little apart, which is normal.</li>
    </ol>

    <h2>In the Monitor desk</h2>
    <p>The <b>This season</b> card draws the same signal as one smooth line per season, from 30 days before the season
    opens. Black is this plot this season, blue is a typical plot in its district, grey are this plot's own last two
    seasons. If the black dip comes later than the blue one, the farmer planted late; if the black line climbs less
    than the others, the crop is growing slowly. The grey area to the right hasn't happened yet.</p>
  </article>`;
  document.getElementById("rg-back").addEventListener("click", () => history.length > 1 ? history.back() : (location.hash = "#/"));
  const draw = () => {
    for (const k in RG_EX){
      const s = S[k], el = document.getElementById(`rg-${k}`);
      if (!el || !s.h) continue;
      if (k === "step"){
        const f = rgT(s.h.window_start) - 60 * RG_DAY, t = rgT(s.h.window_end) + 120 * RG_DAY;
        rgChart(el, C[k], P[k], f, t, {mark:s.h.window_start, steps:st ? [[st.flood, 1, true], [st.peak, 2, false], [st.harvest, 3, false]] : [],
          label:`One season on block ${RG_EX[k].plot}: flooded, growing, harvested`});
      } else {
        const f = rgT((s.prev || s.h).window_start) - 45 * RG_DAY, t = rgT((s.next || s.h).window_end) + 90 * RG_DAY;
        rgChart(el, C[k], P[k], f, t, {mark:s.h.window_start, label:`Block ${RG_EX[k].plot}: the ${monthYear(s.h.window_start)} season with the seasons either side`});
      }
    }
  };
  draw();
  if (rgRO) rgRO.disconnect();
  rgRO = new ResizeObserver(draw); rgRO.observe(document.querySelector(".rg"));
}
let rgRO = null;
