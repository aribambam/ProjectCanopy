/* "How it's built": the real pipeline, re-run live on one block.
 * Every number on this page comes from /api/plots/{name}/pipeline, which calls
 * the production functions directly. Code excerpts are read from those same
 * functions on the server, so they always match what runs. */

/* Example blocks, labelled from the live scores so the labels follow the
 * served model (fixed labels went stale when routing and the model changed). */
const HOW_EXAMPLES = ["mada_0117", "mada_0086", "mada_0072"];
function howFields(P){
  const by = Object.fromEntries(P.plots.map(p => [p.plot, p]));
  const lbl = p => p.route === "auto" ? `satellite rank ${p.sat_rank ?? p.risk_rank} of ${P.n_scored}` : "held back";
  const out = HOW_EXAMPLES.filter(n => by[n]).map(n => [n, `worked example · ${lbl(by[n])}`]);
  const scored = P.plots.filter(p => p.route === "auto").sort((a, b) => (a.sat_rank ?? a.risk_rank) - (b.sat_rank ?? b.risk_rank));
  if (scored.length){
    out.push([scored[0].plot, "riskiest by satellite today"]);
    out.push([scored[scored.length - 1].plot, "lowest-risk by satellite today"]);
  }
  return out;
}

const how = {data:null, track:0};

function codeBlock(c, label = "Show the code that does this"){
  return `<details class="code"><summary>${label} <span class="mono sub">${esc(c.where)}</span></summary><pre><code>${esc(c.code)}</code></pre></details>`;
}

async function renderHow(name){
  $app.innerHTML = `<p class="loading">Running the pipeline on ${esc(name)}…</p>`;
  const d = await getJSON(`/api/plots/${encodeURIComponent(name)}/pipeline`);
  if (!state.portfolio) state.portfolio = await getJSON("/api/portfolio");
  await loadSeason().catch(() => null);
  how.data = d; how.track = 0;
  const K = d.constants, M = d.model, W = d.worked;

  $app.innerHTML = `
    ${howTabs(name, "pipeline")}
    <div class="intro">
      <h1>Block <span class="mono">${esc(name)}</span></h1>
      <div class="filters" role="group" aria-label="Choose a field">
        ${howFields(state.portfolio).map(([p, lbl]) => `<a class="chip" href="#/how/${p}" ${p === name ? 'aria-pressed="true"' : ""}>${p} · ${lbl}</a>`).join("")}
        <a class="chip" href="#/field/${name}">Open this block's case file →</a>
      </div>
    </div>

    <section class="card">
      <h2>Data sources</h2>
      <div class="two-sat">
        <div class="sat in"><b>Sentinel-1 · C-band radar</b><span class="pill approve">Model input</span>
          <p>10 m, all-weather. VH backscatter, both orbit passes.</p></div>
        <div class="sat out"><b>Sentinel-2 · optical</b><span class="pill review">Field outlines and imagery</span>
          <p>10 m. Field segmentation and visual review.</p></div>
      </div>
    </section>

    <section class="card step"><span class="n">0</span><div class="body">
      <h2>Radar imagery</h2>
      <p class="lede">10 m pixels, averaged over the 250 m block: one reading per pass.</p>
      <div id="s1view"><button class="btn primary" id="s1-load" type="button">Load radar imagery</button></div>
    </div></section>

    <section class="card step"><span class="n">1</span><div class="body">
      <h2>Smoothing</h2>
      <p class="lede">Ascending and descending passes are processed separately.</p>
      <div class="filters" role="group" aria-label="Viewing angle" id="track-chips"></div>
      <div class="chart-wrap" id="how-raw"></div>
      ${codeBlock(d.code.smooth, "Show the smoothing code")}
    </div></section>

    <section class="card step"><span class="n">2</span><div class="body">
      <h2>Planting-flood detection</h2>
      <p class="lede">Low point below <b>${K.dip_threshold_db} dB</b> and at least <b>${K.dip_min_drop_db} dB</b> under the preceding peak.</p>
      <div class="chart-wrap" id="how-dips"></div>
      <div id="dip-summary" class="sub"></div>
      ${codeBlock(d.code.dip)}
    </div></section>

    <section class="card step"><span class="n">3</span><div class="body">
      <h2>Season segmentation</h2>
      <p class="lede">Flood → peak → harvest (below the flood–peak midpoint). Valid length: ${K.min_season_days}–${K.max_season_days} days.</p>
      <div class="chart-wrap" id="how-seasons"></div>
      <div id="season-table"></div>
      ${codeBlock(d.code.season)}
    </div></section>

    <section class="card step"><span class="n">4</span><div class="body">
      <h2>Pass merge</h2>
      <p class="lede">Seasons within 30 days across passes are merged. Agreement = high confidence.</p>
      <div class="tbl-wrap" id="events"></div>
    </div></section>

    <section class="card step"><span class="n">5</span><div class="body">
      <h2>Feature engineering</h2>
      <div id="worked"></div>
      ${codeBlock(d.code.features)}
    </div></section>

    <section class="card step"><span class="n">6</span><div class="body">
      <h2>Training labels</h2>
      <p class="lede">Features use readings before each season's start only (leak-checked). Minimum ${K.min_prior_complete_seasons} prior seasons.</p>
      <div class="chart-wrap" id="how-windows"></div>
      <div class="tbl-wrap" id="window-table"></div>
      ${codeBlock(d.code.firewall, "Show the time cut-off code")}
      ${codeBlock(d.code.leak, "Show the leak check")}
    </div></section>

    <section class="card step"><span class="n">7</span><div class="body">
      <h2>${M.served_model === "dip" ? "Hold-out test" : "Training and hold-out test"}</h2>
      ${M.served_model === "dip" ? `<p class="lede">Hold-out seasons: 2024 and 2025.</p>` : `<p class="lede">${state.portfolio ? state.portfolio.n_plots : ""} blocks${M.served ? ` (${M.served.n_production_boxes} with labelled seasons)` : ""} plus ${M.served ? (M.served.n_boxes - M.served.n_production_boxes).toLocaleString() : "4,756"} training-only blocks. Train to Oct 2023 → test 2024; train to Oct 2024 → test 2025.</p>`}
      <div class="chart-wrap" id="how-pool"></div>
      <div class="facts" id="model-facts"></div>
      <div class="callout" id="obs-years"></div>
    </div></section>

    <section class="card step"><span class="n">8</span><div class="body">
      <h2>Scoring</h2>
      <p class="lede">${M.served_model === "dip" ? `Rule applied to radar up to ${esc(W.last_obs)}.` : `Refit on ${Number(M.served_rows).toLocaleString()} labelled seasons; radar up to ${esc(W.last_obs)}.`}</p>
      <p><a class="btn primary" href="#/field/${name}">Open case file →</a></p>
    </div></section>
    ${midSeasonCard()}
    ${wbSeasonCard()}
    ${testsCard(M.tests)}
    ${wbMonitorCard()}
    ${declinePolicyCard()}`;

  document.getElementById("s1-load").addEventListener("click", () => loadS1View(name));
  drawTrackChips();
  drawHowCharts();
  drawEvents();
  drawWorked();
  drawWindows();
  drawPool();
  if (document.getElementById("hist")) drawPolicyBar(state.portfolio.plots.filter(p => p.route === "auto").length, nDeclined());
}

function drawTrackChips(){
  const d = how.data;
  document.getElementById("track-chips").innerHTML = d.tracks.map((t, i) =>
    `<button class="chip" data-t="${i}" aria-pressed="${i === how.track}">${t.track.startsWith("ASC") ? "Ascending" : "Descending"} pass · ${t.dates.length} readings</button>`).join("");
  document.querySelectorAll("#track-chips .chip").forEach(b => b.addEventListener("click", () => {
    how.track = +b.dataset.t; drawTrackChips(); drawHowCharts();
  }));
}

/* shared time axis for the per-track charts */
function timeChart(t, {W = 1000, H = 300, extra = () => "", showRaw = true, showSmooth = true, label}){
  const pad = {l:76, r:16, t:14, b:40};
  const t0 = new Date("2021-01-01").getTime(), t1 = new Date("2026-07-01").getTime();
  const x = dt => pad.l + (new Date(dt).getTime() - t0) / (t1 - t0) * (W - pad.l - pad.r);
  const vals = showRaw ? t.raw.concat(t.smoothed) : t.smoothed;  // scale to what's drawn
  const lo = Math.min(Math.floor(Math.min(...vals)) - 1, how.data.constants.dip_threshold_db - 2), hi = Math.ceil(Math.max(...vals)) + 1;
  const y = v => pad.t + (hi - v) / (hi - lo) * (H - pad.b - pad.t);
  let s = `<svg class="chart" viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(label)}">`;
  for (let v = Math.ceil(lo); v <= hi; v += 2) s += `<line class="grid" x1="${pad.l}" x2="${W-pad.r}" y1="${y(v)}" y2="${y(v)}"/><text x="${pad.l-8}" y="${y(v)+4}" text-anchor="end">${v}</text>`;
  for (let yr = 2021; yr <= 2026; yr++){ const xx = x(`${yr}-01-01`); s += `<line class="axis" x1="${xx}" x2="${xx}" y1="${pad.t}" y2="${H-pad.b}" stroke-dasharray="2 4"/><text x="${xx+4}" y="${H-pad.b+16}">${yr}</text>`; }
  s += `<text x="14" y="${(H-pad.b+pad.t)/2}" transform="rotate(-90 14 ${(H-pad.b+pad.t)/2})" text-anchor="middle">Radar signal (dB)</text>`;
  s += extra({x, y, pad, W, H});
  if (showRaw) t.raw.forEach((v, i) => s += `<circle cx="${x(t.dates[i]).toFixed(1)}" cy="${y(v).toFixed(1)}" r="2.2" fill="var(--faint)"><title>${t.dates[i]}: ${v} dB (raw reading)</title></circle>`);
  if (showSmooth) s += `<polyline fill="none" stroke="var(--ink)" stroke-width="1.6" points="${t.smoothed.map((v, i) => `${x(t.dates[i]).toFixed(1)},${y(v).toFixed(1)}`).join(" ")}"/>`;
  return {svg: s, x, y, pad, W, H};
}

function drawHowCharts(){
  const t = how.data.tracks[how.track], K = how.data.constants;
  // 1 raw + smoothed
  let c = timeChart(t, {label:"Raw readings and smoothed line"});
  document.getElementById("how-raw").innerHTML = c.svg + `</svg>
    <p class="note">Grey: raw readings · Line: 3-point rolling median</p>`;

  // 2 dips
  c = timeChart(t, {showRaw:false, label:"Candidate low points and accepted planting floods", extra: ({x, y, pad, W}) =>
    `<line x1="${pad.l}" x2="${W-pad.r}" y1="${y(K.dip_threshold_db)}" y2="${y(K.dip_threshold_db)}" stroke="var(--accent)" stroke-dasharray="6 4" stroke-width="1.5"/>
     <text x="${W-pad.r-4}" y="${y(K.dip_threshold_db)-6}" text-anchor="end" style="fill:var(--accent);paint-order:stroke;stroke:var(--surface);stroke-width:4px">${K.dip_threshold_db} dB threshold</text>`});
  let marks = "";
  t.minima.forEach(m => {
    const why = m.is_dip ? `Planting flood: ${m.value} dB${m.drop != null ? `, ${m.drop} dB below the previous peak` : ""}`
      : `Not a planting flood: ${!m.dark ? `only ${m.value} dB (not darker than ${K.dip_threshold_db})` : ""}${!m.dark && !m.sharp ? " and " : ""}${!m.sharp ? `drop of only ${m.drop} dB (needs ${K.dip_min_drop_db})` : ""}`;
    marks += m.is_dip
      ? `<circle cx="${c.x(m.date)}" cy="${c.y(m.value)}" r="7" fill="none" stroke="var(--accent)" stroke-width="2.5"><title>${m.date}: ${why}</title></circle>`
      : `<g stroke="var(--r4)" stroke-width="2"><title>${m.date}: ${why}</title><line x1="${c.x(m.date)-5}" y1="${c.y(m.value)-5}" x2="${c.x(m.date)+5}" y2="${c.y(m.value)+5}"/><line x1="${c.x(m.date)-5}" y1="${c.y(m.value)+5}" x2="${c.x(m.date)+5}" y2="${c.y(m.value)-5}"/></g>`;
  });
  document.getElementById("how-dips").innerHTML = c.svg + marks + `</svg>`;
  const nd = t.minima.filter(m => m.is_dip).length, nnot = t.minima.length - nd;
  const notDark = t.minima.filter(m => !m.is_dip && !m.dark).length, notSharp = t.minima.filter(m => !m.is_dip && m.dark && !m.sharp).length;
  document.getElementById("dip-summary").innerHTML =
    `<span style="color:var(--accent)">◯</span> ${nd} planting floods found · <span style="color:var(--r4)">✕</span> ${nnot} low points rejected (${notDark} not dark enough, ${notSharp} not a sharp enough drop).`;

  // 3 seasons
  c = timeChart(t, {showRaw:false, label:"Seasons built from each planting flood", extra: ({x, pad, H}) =>
    t.seasons.map(s => s.harvest
      ? `<rect x="${x(s.transplant)}" y="${pad.t}" width="${x(s.harvest)-x(s.transplant)}" height="${H-pad.b-pad.t}" fill="var(--accent-soft)"><title>${s.transplant} → ${s.harvest}: ${s.length_days} days</title></rect>`
      : `<rect x="${x(s.transplant)}" y="${pad.t}" width="${x("2026-07-01")-x(s.transplant)}" height="${H-pad.b-pad.t}" fill="var(--accent-soft)" opacity=".5"><title>${s.transplant}: still in progress</title></rect>`).join("")});
  const val = d => { const i = t.dates.indexOf(d); return i >= 0 ? t.smoothed[i] : null; };
  marks = "";
  t.seasons.forEach(s => {
    [["transplant", "flood"], ["peak", "peak"], ["harvest", "harvest"]].forEach(([k, lbl]) => {
      if (!s[k]) return; const v = val(s[k]); if (v == null) return;
      const fill = k === "peak" ? "var(--accent)" : "var(--surface)";
      marks += `<circle cx="${c.x(s[k])}" cy="${c.y(v)}" r="5" fill="${fill}" stroke="var(--accent)" stroke-width="2"><title>${lbl}: ${s[k]} (${v} dB)</title></circle>`;
    });
  });
  t.rejections.forEach(r => { if (r.date && val(r.date) != null) marks += `<g stroke="var(--r4)" stroke-width="2"><title>Rejected season near ${r.date}: ${esc(r.reason)}</title><line x1="${c.x(r.date)-5}" y1="${c.y(val(r.date))-5}" x2="${c.x(r.date)+5}" y2="${c.y(val(r.date))+5}"/><line x1="${c.x(r.date)-5}" y1="${c.y(val(r.date))+5}" x2="${c.x(r.date)+5}" y2="${c.y(val(r.date))-5}"/></g>`; });
  document.getElementById("how-seasons").innerHTML = c.svg + marks + `</svg>
    <p class="note">Hollow: flood, harvest · Filled: peak · ✕: rejected</p>`;
  document.getElementById("season-table").innerHTML = `<div class="tbl-wrap"><table><thead><tr><th>Planted</th><th>Peak</th><th>Harvest</th><th>Length</th><th>Rise flood→peak</th><th>Status</th></tr></thead><tbody>
    ${t.seasons.map(s => `<tr><td class="mono">${s.transplant}</td><td class="mono">${s.peak}</td><td class="mono">${s.harvest || "–"}</td><td class="num">${s.length_days != null ? s.length_days + " days" : "–"}</td><td class="num">${s.amplitude} dB</td><td>${s.status === "complete" ? "complete" : "still in progress"}</td></tr>`).join("")}
    ${t.rejections.map(r => `<tr class="rej"><td class="mono">${r.date || "–"}</td><td colspan="4">${esc(r.reason)}</td><td>rejected</td></tr>`).join("")}
    </tbody></table></div>`;
}

function drawEvents(){
  const d = how.data;
  document.getElementById("events").innerHTML = `<table><thead><tr><th>Season</th><th>Planted</th><th>Seen by</th><th>Confidence</th><th>Length</th><th>Rise</th><th>Growth speed</th></tr></thead><tbody>
    ${d.events.map((e, i) => `<tr><td class="num">${i+1}</td><td class="mono">${e.transplant}</td><td>${(e.tracks || []).map(t => t.startsWith("ASC") ? "ascending" : "descending").join(" + ") || "–"}</td>
      <td>${e.confidence}</td><td class="num">${e.length_days != null ? e.length_days + " d" : "in progress"}</td><td class="num">${e.amplitude} dB</td><td class="num">${e.growth_rate != null ? e.growth_rate + " dB/day" : "–"}</td></tr>`).join("")}
    </tbody></table>`;
}

function drawWorked(){
  const W = how.data.worked, F = W.features;
  const mean = a => a.reduce((s, v) => s + v, 0) / a.length;
  const list = (a, dp) => a.length <= 8 ? a.map(v => (+v).toFixed(dp)).join(", ") : a.slice(0, 6).map(v => (+v).toFixed(dp)).join(", ") + `, … (${a.length} values)`;
  const rows = [
    ["Seasons per year", `${W.n_events} seasons ÷ ${W.observed_years.toFixed(2)} years of readings (${W.first_obs} to ${W.last_obs})`, F.cycles_per_year, 2],
    ["Typical season length", `average of [${list(W.lengths, 0)}] days`, F.season_length_mean_days, 1],
    ["Season length variation", `spread (standard deviation) of those lengths`, F.season_length_std_days, 1],
    ["Typical peak growth", `average rise from flood to peak: [${list(W.amplitudes, 2)}] dB`, F.peak_amplitude_mean_db, 2],
    ["Peak growth variation", `spread of those rises`, F.peak_amplitude_std_db, 2],
    ["Growth speed", `each season's rise ÷ days from flood to peak, averaged: [${list(W.growth_rates, 3)}] dB/day`, F.growth_rate_mean_db_per_day, 3],
    ["Seasons on record", `count of merged seasons <i>(not scored)</i>`, F.n_canonical_events, 0],
    ["Length of satellite record", `${W.last_obs} − ${W.first_obs}, in years <i>(not scored)</i>`, F.observed_years, 2],
    ["Unexpected floods", `dips below −25 dB that are not a planting flood and are not followed by crop growth (a 4 dB rise within 40 days), merged across angles`, F.flood_anomaly_count, 0],
  ];
  document.getElementById("worked").innerHTML = `<div class="tbl-wrap"><table><thead><tr><th>Measurement</th><th>Calculation</th><th>Result</th></tr></thead><tbody>
    ${rows.map(([n, how, v, dp]) => `<tr><td>${n}</td><td class="sub">${how}</td><td class="num">${(+v).toFixed(dp)}</td></tr>`).join("")}
    </tbody></table></div>
    <p class="note">Also scored: overall regularity, days off the irrigation schedule. Coverage (hold-back only): ${F.obs_per_year.toFixed(1)} readings/yr, longest gap ${F.longest_gap_days} days, ${(F.frac_low_confidence_seasons*100).toFixed(0)}% low-confidence seasons.</p>`;
}

function drawWindows(){
  const d = how.data;
  const W = 1000, rowH = 26, pad = {l:110, r:16, t:22};
  const H = pad.t + d.windows.length * rowH + 30;
  const t0 = new Date("2021-01-01").getTime(), t1 = new Date("2026-07-01").getTime();
  const x = dt => pad.l + (new Date(dt).getTime() - t0) / (t1 - t0) * (W - pad.l - pad.r);
  const first = d.worked.first_obs;
  let s = `<svg class="chart" viewBox="0 0 ${W} ${H}" role="img" aria-label="For each past season: the readings the model was allowed to use, and the season it had to predict">`;
  for (let yr = 2021; yr <= 2026; yr++){ const xx = x(`${yr}-01-01`); s += `<line class="axis" x1="${xx}" x2="${xx}" y1="${pad.t-6}" y2="${H-24}" stroke-dasharray="2 4"/><text x="${xx+4}" y="${H-8}">${yr}</text>`; }
  d.windows.forEach((w, i) => {
    const yy = pad.t + i * rowH;
    const col = w.split === "excluded" ? "var(--muted)" : w.label ? "var(--bad)" : "var(--good)";
    s += `<text x="${pad.l-10}" y="${yy+15}" text-anchor="end" style="fill:var(--ink)" class="mono">${w.window_id}</text>`;
    s += `<rect x="${x(first)}" y="${yy+6}" width="${x(w.start)-x(first)}" height="10" rx="2" fill="var(--line)"><title>Readings the model may use for this row: ${first} up to ${w.start}</title></rect>`;
    s += `<line x1="${x(w.start)}" x2="${x(w.start)}" y1="${yy+2}" y2="${yy+20}" stroke="var(--ink)" stroke-width="1.5"/>`;
    s += `<rect x="${x(w.start)}" y="${yy+3}" width="${Math.max(4, x(w.end)-x(w.start))}" height="16" rx="3" fill="${col}"><title>${w.start} to ${w.end}: ${w.label ? "bad season (" + w.reasons.join(", ") + ")" : "normal season"}${w.in_training_table ? "" : " · no training row (fewer than 2 finished seasons before it)"}</title></rect>`;
    s += `<text x="${x(w.end)+8}" y="${yy+15}">${w.split === "test" ? "test" : w.split === "excluded" ? "excluded" : w.in_training_table ? "train" : "too early"}</text>`;
  });
  s += `</svg><p class="note">Grey bar: visible history · Tick: cut-off (the season’s start) · Block: outcome (green normal, purple bad, light grey excluded). Rows are named by the plain’s season (regional window). This chart shows one test split (2025); the served model was also tested on 2024.</p>`;
  document.getElementById("how-windows").innerHTML = s;

  const feats = ["cycles_per_year", "peak_amplitude_mean_db", "growth_rate_mean_db_per_day", "n_canonical_events", "observed_years"];
  const clock = f => f === "observed_years" || f === "n_canonical_events";
  document.getElementById("window-table").innerHTML = `<table><thead><tr><th>Cut-off</th><th>Outcome</th>${feats.map(f => `<th>${esc(fname(f))}</th>`).join("")}</tr></thead><tbody>
    ${d.windows.filter(w => w.features).map(w => `<tr><td class="mono">${w.start}</td><td>${w.label ? `<span style="color:var(--bad)">bad</span>` : "normal"}</td>${feats.map(f => `<td class="num ${clock(f) ? "hl" : ""}">${(+w.features[f]).toFixed(f === "growth_rate_mean_db_per_day" ? 3 : f === "n_canonical_events" ? 0 : 2)}</td>`).join("")}</tr>`).join("")}
    </tbody></table>
`;
}

function drawPool(){
  const d = how.data, M = d.model, P = d.pool_windows;
  const W = 1000, H = 250, pad = {l:56, r:16, t:20, b:56};
  const bw = (W - pad.l - pad.r) / P.length;
  const max = Math.max(...P.map(p => p.distress_rate)) * 1.15;
  const y = v => pad.t + (1 - v / max) * (H - pad.t - pad.b);
  let s = `<svg class="chart" viewBox="0 0 ${W} ${H}" role="img" aria-label="Share of bad seasons in each regional season, with train/test split">`;
  [0, .1, .2, .3].filter(v => v <= max).forEach(v => s += `<line class="grid" x1="${pad.l}" x2="${W-pad.r}" y1="${y(v)}" y2="${y(v)}"/><text x="${pad.l-8}" y="${y(v)+4}" text-anchor="end">${Math.round(v*100)}%</text>`);
  P.forEach((p, i) => {
    const xx = pad.l + i * bw + bw * .18, w = bw * .64;
    const fill = p.split === "test" ? "var(--watch)" : p.split === "excluded" ? "var(--muted)" : "var(--accent)";
    s += `<rect x="${xx}" y="${y(p.distress_rate)}" width="${w}" height="${H-pad.b-y(p.distress_rate)}" rx="3" fill="${fill}"><title>${p.window_id}: ${p.rows} rows, ${(p.distress_rate*100).toFixed(1)}% bad · record length ${p.observed_years.toFixed(2)} years for every block</title></rect>`;
    s += `<text x="${xx+w/2}" y="${y(p.distress_rate)-6}" text-anchor="middle" style="fill:var(--ink)">${(p.distress_rate*100).toFixed(0)}%</text>`;
    s += `<text x="${xx+w/2}" y="${H-pad.b+16}" text-anchor="middle" class="mono">${p.window_id}</text>`;
    s += `<text x="${xx+w/2}" y="${H-pad.b+32}" text-anchor="middle">${p.split === "test" ? "test" : p.split === "excluded" ? "excluded" : "train"} · ${p.rows}</text>`;
  });
  s += `</svg><p class="note">Bad-season rate per season, over the training rows (blocks with 2+ finished seasons before the cut-off; the Policy admin’s Insights count every block with a season verdict) · Green: train · Amber: test · Grey: excluded</p>`;
  document.getElementById("how-pool").innerHTML = s;

  const sv = M.served || {}, ho = M.holdout || {};
  const yr = (v, f) => ho[v] && ho[v][f] ? ho[v][f] : null;
  const res = f => { const c = yr("cnn_seq_feat", f), l = yr("lr_hist_584", f), la = yr("lr_hist_all", f);
    return c ? `${f}: <b>${c.auc.toFixed(2)}</b> (with radar noise added: ${c.lo.toFixed(2)}–${c.hi.toFixed(2)}) · logistic regression ${l.auc.toFixed(2)} (584 blocks) / ${la.auc.toFixed(2)} (all blocks)` : ""; };
  const sa = M.holdout_seed_average;
  const saYears = sa ? Object.keys(sa).sort() : [];
  /* two different spreads (pre-UAT 25 Nov: both were called "runs"): the bracket above re-scores the served model with
   * radar noise added; this line averages ${"N"} separate trainings with different random seeds */
  const seedNote = saYears.length ? `<br>Average of ${sa[saYears[0]].runs} trainings with different seeds: ${saYears.map(f => `${f} <b>${sa[f].mean.toFixed(2)}</b>`).join(", ")}` : "";
  const dip = M.served_model === "dip";
  const dipRes = f => { const c = yr("dip_rule", f), n = yr("cnn_seq_feat", f); return c ? `${f}: <b>${c.auc.toFixed(2)}</b>${n ? ` vs neural network ${n.auc.toFixed(2)}` : ""}` : ""; };
  document.getElementById("model-facts").innerHTML = dip ? `
    <div><span class="q">Model</span><b>Flood-dip rule</b><span class="sub">Median of four half-yearly radar minima, per pass, averaged. No training.</span></div>
    <div><span class="q">Hold-out AUC</span><b>${yr("dip_rule", "2024") ? "2024 / 2025" : "–"}</b><span class="sub">${dipRes("2024")}<br>${dipRes("2025")}</span></div>` : `
    <div><span class="q">Model</span><b>1D convolutional neural network</b><span class="sub">${Math.round((sv.seq_days || 730) / 365)}-year radar sequence, both passes, ${sv.step_days || 12}-day steps. Self-supervised pre-training on ${sv.n_boxes ? sv.n_boxes.toLocaleString() : ""} blocks, then fine-tuned. Ensemble of ${sv.ensemble || 5}.</span></div>
    <div><span class="q">Inputs</span><b>Radar sequence + ${M.feature_columns.length} indicators + prior unplanted seasons</b><span class="sub">Coverage metrics used for hold-back only.</span></div>
    <div><span class="q">Class balance</span><b>Weighted</b><span class="sub">Bad seasons: ${sv.n_bad && sv.n_training_rows ? (sv.n_bad / sv.n_training_rows * 100).toFixed(1) : "–"}% of training rows.</span></div>
    <div><span class="q">Hold-out AUC</span><b>${ho.cnn_seq_feat ? "2024 / 2025" : "–"}</b><span class="sub">${res("2024")}<br>${res("2025")}${seedNote}</span></div>`;

  const ob = P.map(p => `${p.window_id}: <b>${p.observed_years.toFixed(2)}</b>`).join(" · ");
  const sameForAll = P.every(p => (p.observed_years_spread || 0) < 1e-6);
  document.getElementById("obs-years").innerHTML = `
    <b>Removed features</b>
    <p>Length of satellite record (4 Oct 2026) and seasons on record (9 Oct 2026): near-identical across blocks within a season (${ob} years), so they act as time proxies.</p>`;
}

async function loadS1View(name){
  const el = document.getElementById("s1view");
  el.innerHTML = `<p class="loading">Loading radar imagery…</p>`;
  let v;
  try { v = await getJSON(`/api/plots/${encodeURIComponent(name)}/s1view`); }
  catch (e){
    if (window.CANOPY_STATIC){ el.innerHTML = `<p class="note">The radar pictures for this block run only in the local version.</p>`; return; }
    el.innerHTML = `<p class="error">Couldn't load the radar view: ${esc(e.message)}</p>`; return; }
  const [lo, hi] = v.vis_db;
  const shade = x => { if (x == null) return "var(--sunk)"; const g = Math.round(Math.max(0, Math.min(1, (x - lo) / (hi - lo))) * 255); return `rgb(${g},${g},${g})`; };
  const LBL = {flood:"Darkest pass in 2024 (flooded)", peak:"Brightest pass in 2024 (peak growth)"};
  const kinds = ["flood", "peak"];
  el.innerHTML = `
    <div class="s1-row">${kinds.map(k => { const f = v.frames[k]; return `
      <figure class="s1-fig"><img src="${f.png}" alt="Sentinel-1 radar image of the area around ${esc(name)} on ${f.date}" width="420" height="420">
      <figcaption><b>${LBL[k]}</b> · <span class="mono">${f.date}</span> · ${v.view_m / 1000} km window</figcaption></figure>`; }).join("")}</div>
    <div class="s1-scale"></div><p class="note mono">${lo} dB → ${hi} dB</p>
    <h3>10 m pixels in the block</h3>
    <div class="s1-row">${kinds.map(k => { const f = v.frames[k], n = f.pixels[0].length; return `
      <div class="s1-fig"><div class="s1-grid" style="grid-template-columns:repeat(${n},1fr)" role="img" aria-label="${f.n_pixels} pixel values inside the block on ${f.date}">
        ${f.pixels.flat().map(x => `<i style="background:${shade(x)}" title="${x == null ? "no data" : x.toFixed(1) + " dB"}"></i>`).join("")}</div>
      <p class="s1-mean">average of ${f.n_pixels} pixels = <span class="mono">${f.mean_db.toFixed(1)} dB</span></p></div>`; }).join("")}</div>
`;
}

/* Step 9: the mid-season score (Monitor phase). Figures read from /api/monitoring (meta + the 6 Nov re-test). */
const EARLY_READS = [
  ["flood_seen", "Planting flood seen yet?"], ["days_to_flood", "Days from season start to the flood"],
  ["min_vh_db", "Darkest reading (the flood)"], ["rise_since_min_db", "How far the crop signal has risen since"],
  ["rise_rate_db_per_day", "How fast it is rising"], ["last_vh_db", "Latest reading"],
];
function midSeasonCard(){
  const S = season.data;
  if (!S) return "";
  const M = S.meta, T = S.tested || [], yrs = [...new Set(T.map(x => x.fold))].sort();
  const cell = (days, y, k) => { const r = T.find(x => x.days === days && x.fold === y); return r && r[k] != null ? r[k].toFixed(2) : "–"; };
  const rows = [90, 120].flatMap(days => [["all", "All bad seasons"], ["missed", "Unplanted seasons"], ["weak", "Weak harvests"]]
    .map(([k, t]) => `<tr><td>Day ${days} · ${t}</td>${yrs.map(y => `<td class="num">${cell(days, y, k)}</td>`).join("")}</tr>`)).join("");
  const wk = T.map(x => x.weak_bad), nWeak = T.length ? (Math.min(...wk) === Math.max(...wk) ? `${Math.min(...wk)}` : `${Math.min(...wk)}–${Math.max(...wk)}`) : null;
  return `<section class="card step"><span class="n">9</span><div class="body">
      <h2>Season monitoring</h2>
      <p class="lede">Mid-season score at day ${M.days}: history plus this season's radar. Drives the second tranche.</p>
      <div class="loan-time" aria-label="Loan timeline">
        <div><b>About 90 days before planting</b><span>Credit decision</span></div>
        <div><b>Planting</b><span>First tranche paid</span></div>
        <div class="on"><b>Day 90–120</b><span>Mid-season score: second tranche</span></div>
        <div><b>Harvest</b><span>Repayment</span></div>
      </div>
      <details class="more"><summary>Inputs</summary>
        <p class="note">${M.features.length - EARLY_READS.length} history features plus:</p>
        <ul class="note">${EARLY_READS.map(([, t]) => `<li>${t}</li>`).join("")}</ul>
        <p class="note">Bagged XGBoost (${M.model.bags} bags of ${M.model.n_estimators} trees, depth ${M.model.max_depth}), trained on ${M.trained_on_rows.toLocaleString()} block-seasons at day ${M.days}. Top ${Math.round(M.bands[0].top_share * 100)}%: Falling behind · next ${Math.round((M.bands[1].top_share - M.bands[0].top_share) * 100)}%: Watch.</p></details>
      ${T.length ? `<details class="more"><summary>Hold-out AUC</summary><div class="tbl-wrap"><table>
        <thead><tr><th>Within-season AUC (0.5 = coin toss)</th>${yrs.map(y => `<th>${y}</th>`).join("")}</tr></thead>
        <tbody>${rows}</tbody></table></div>
</details>` : ""}
      <p><a class="btn" href="#/season">Open Monitor →</a></p>
    </div></section>`;
}

/* The decline rule against the risk bands, and its back-test (moved here from the Portfolio, 2026-11-18). */
function declinePolicyCard(){
  const P = state.portfolio, H = P && P.holdout_policy;
  if (!P) return "";
  return `<section class="card policy"><h2>Decline policy</h2><div id="hist"></div>
    ${H ? `<p class="note">Declining the riskiest ${Math.round(H.declined_share * 100)}% caught ${Object.values(H.caught).map(v => Math.round(v * 100) + "%").join(" / ")} of bad seasons (${Object.keys(H.caught).join(" / ")}).${H.terms ? ` Profit change, illustrative terms: ${Object.values(H.profit_lift).map(v => (v > 0 ? "+" : "") + Math.round(v * 100) + "%").join(" / ")}.` : ""}</p>` : ""}</section>`;
}

/* What the tests found: read from the saved results (pipeline_view._test_results), never typed in. */
function testsCard(T){
  if (!T) return "";
  const num = r => r ? `<b>${r.auc.toFixed(3)}</b>${r.lo != null ? ` <span class="sub">(${r.lo.toFixed(2)}–${r.hi.toFixed(2)})</span>` : ""}` : "–";
  const row = (t, k, m) => `<tr><td>${t}</td>${T.years.map(y => `<td class="num">${num(T[k][y] && T[k][y][m])}</td>`).join("")}</tr>`;
  const e4 = T.final_test;
  return `<section class="card"><h2>Validation</h2>
    <div class="tbl-wrap"><table>
      <thead><tr><th>Within-season AUC</th>${T.years.map(y => `<th>${y}</th>`).join("")}</tr></thead>
      <tbody>${row("Radar label: model (3-run average)", "radar", "model")}${row("Radar label: flood-dip rule", "radar", "rule")}${row("Sentinel-2 label: model", "optical", "model")}${row("Sentinel-2 label: flood-dip rule", "optical", "rule")}</tbody>
    </table></div>
    <p class="note">Brackets: 95% intervals.${e4 ? ` Final test (2026): ${e4.share >= e4.needed ? "ready" : `${Math.round(e4.share * 100)}% labelled, ${Math.round(e4.needed * 100)}% needed`}.` : ""}</p>
  </section>`;
}
