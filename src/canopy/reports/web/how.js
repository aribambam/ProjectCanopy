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
    out.push([scored[0].plot, "riskiest block today"]);
    out.push([scored[scored.length - 1].plot, "lowest-risk block today"]);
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
      <h2>Two satellites, two different jobs</h2>
      <div class="two-sat">
        <div class="sat in"><b>Sentinel-1 · radar</b><span class="pill approve">the model's only input</span>
          <p>Sends its own microwave signal and measures what bounces back, so it works through cloud and at night. Flooded paddy shows up as a dark dip. Every measurement and every good/bad season label in the model comes from this.</p></div>
        <div class="sat out"><b>Sentinel-2 · camera</b><span class="pill review">outlines only, not a score input</span>
          <p>Takes ordinary colour photos, so it is blind whenever there is cloud. It does not measure backscatter. It is used for two things: tracing the plot outlines inside each block (case file, step 7), and letting a person check by eye what the radar saw (case file, step 3). No Sentinel-2 number goes into any score.</p></div>
      </div>
      <p class="note">Combining the two inside the model (for example adding a greenness index from Sentinel-2 on clear days) was in the early plan but was never built. It is future work.</p>
    </section>

    <section class="card step"><span class="n">0</span><div class="body">
      <h2>What the satellite actually delivers</h2>
      <p class="lede">Sentinel-1 sends back a picture made of 10 m pixels, each holding one number: how much radar signal bounced back (dB). It has no idea where fields are. The red square is the 250 m block <i>we</i> chose; averaging the pixels inside it gives one dot on the curve below.</p>
      <div id="s1view"><button class="btn primary" id="s1-load" type="button">Show the real radar images for ${esc(name)}</button>
        <p class="note">Fetched from Google Earth Engine the first time (about a minute), then saved on this computer.</p></div>
    </div></section>

    <section class="card step"><span class="n">1</span><div class="body">
      <h2>Read the radar, one viewing angle at a time</h2>
      <p class="lede">The satellite passes over going north (ascending) and going south (descending). Each pass sees the block from a different angle, so the readings sit at different levels. Each angle is processed separately, start to finish, so the levels are never mixed.</p>
      <div class="filters" role="group" aria-label="Viewing angle" id="track-chips"></div>
      <div class="chart-wrap" id="how-raw"></div>
      ${codeBlock(d.code.smooth, "Show the smoothing code")}
    </div></section>

    <section class="card step"><span class="n">2</span><div class="body">
      <h2>Find the planting floods</h2>
      <p class="lede">Every low point in the smoothed line is a candidate. It only counts as a planting flood if it is <b>darker than ${K.dip_threshold_db} dB</b> (flooded paddy is radar-dark) <b>and</b> at least <b>${K.dip_min_drop_db} dB below the peak before it</b> (a sharp drop, not a wobble). Hover over a marker to see why it passed or failed.</p>
      <div class="chart-wrap" id="how-dips"></div>
      <div id="dip-summary" class="sub"></div>
      ${codeBlock(d.code.dip)}
    </div></section>

    <section class="card step"><span class="n">3</span><div class="body">
      <h2>Turn each flood into a season</h2>
      <p class="lede">From each planting flood, the highest point before the next flood is the <b>peak</b>. <b>Harvest</b> is the first reading after the peak that falls back below halfway between flood and peak. A season must last ${K.min_season_days}–${K.max_season_days} days, or it is rejected.</p>
      <div class="chart-wrap" id="how-seasons"></div>
      <div id="season-table"></div>
      ${codeBlock(d.code.season)}
    </div></section>

    <section class="card step"><span class="n">4</span><div class="body">
      <h2>Merge the two viewing angles</h2>
      <p class="lede">Seasons found from both angles within 30 days of each other are the same planting, so they are merged into one. A season both angles agree on is marked high confidence.</p>
      <div class="tbl-wrap" id="events"></div>
    </div></section>

    <section class="card step"><span class="n">5</span><div class="body">
      <h2>Turn seasons into measurements</h2>
      <p class="lede">The merged seasons become the numbers the model reads. Here is the arithmetic for this block.</p>
      <div id="worked"></div>
      ${codeBlock(d.code.features)}
    </div></section>

    <section class="card step"><span class="n">6</span><div class="body">
      <h2>Label past seasons, without peeking</h2>
      <p class="lede">For training, each past regional season gets a label (normal or bad) and a set of measurements. The measurements are recomputed using <b>only readings from before that season started</b>. The code checks this for every row and stops with an error if a single reading leaks through. A block needs at least ${K.min_prior_complete_seasons} finished seasons before a cut-off to get a training row.</p>
      <div class="chart-wrap" id="how-windows"></div>
      <div class="tbl-wrap" id="window-table"></div>
      ${codeBlock(d.code.firewall, "Show the time cut-off code")}
      ${codeBlock(d.code.leak, "Show the leak check")}
    </div></section>

    <section class="card step"><span class="n">7</span><div class="body">
      <h2>${M.served_model === "dip" ? "Test on later seasons" : "Train on every block, test on later seasons"}</h2>
      ${M.served_model === "dip" ? `<p class="lede">The rule has no training. It was tested on the same later seasons as the neural network, 2024 and 2025, on blocks no model had seen.</p>` : `<p class="lede">The rows from all ${state.portfolio ? state.portfolio.n_plots : ""} blocks are pooled, together with ${M.served ? (M.served.n_boxes - M.served.n_production_boxes).toLocaleString() : "4,756"} extra blocks used only for training. Every test is on later seasons the model never saw: trained up to October 2023 and tested on 2024, then up to October 2024 and tested on 2025. The final check scored blocks no model had seen at all.</p>`}
      <div class="chart-wrap" id="how-pool"></div>
      <div class="facts" id="model-facts"></div>
      <div class="callout" id="obs-years"></div>
    </div></section>

    <section class="card step"><span class="n">8</span><div class="body">
      <h2>Score the block today</h2>
      ${M.served_model === "dip" ? `<p class="lede">Today's score is the rule applied to each block's radar up to ${esc(W.last_obs)}. The score and the written report are in this block's case file.</p>` : `<p class="lede">For today's scores the model is refit on all ${Number(M.served_rows).toLocaleString()} labelled seasons (train and test together, ${M.served ? M.served.n_boxes.toLocaleString() : ""} blocks), and each block's radar curve and measurements are taken from its record up to ${esc(W.last_obs)}. The score, the breakdown of what moved it, and the written report are in this block's case file.</p>`}
      <p><a class="btn primary" href="#/field/${name}">Open the case file for ${esc(name)} →</a></p>
    </div></section>
    ${midSeasonCard()}
    ${testsCard(M.tests)}`;

  document.getElementById("s1-load").addEventListener("click", () => loadS1View(name));
  drawTrackChips();
  drawHowCharts();
  drawEvents();
  drawWorked();
  drawWindows();
  drawPool();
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
  s += `<text x="14" y="${(H-pad.b+pad.t)/2}" transform="rotate(-90 14 ${(H-pad.b+pad.t)/2})" text-anchor="middle">radar signal (dB)</text>`;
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
    <p class="note">Grey dots: raw readings. Black line: each reading replaced by the middle value of itself and its two neighbours (a "rolling median"), which removes single-reading spikes without shifting dates.</p>`;

  // 2 dips
  c = timeChart(t, {showRaw:false, label:"Candidate low points and accepted planting floods", extra: ({x, y, pad, W}) =>
    `<line x1="${pad.l}" x2="${W-pad.r}" y1="${y(K.dip_threshold_db)}" y2="${y(K.dip_threshold_db)}" stroke="var(--accent)" stroke-dasharray="6 4" stroke-width="1.5"/>
     <text x="${W-pad.r-4}" y="${y(K.dip_threshold_db)-6}" text-anchor="end" style="fill:var(--accent);paint-order:stroke;stroke:var(--surface);stroke-width:4px">${K.dip_threshold_db} dB: flooded paddy threshold</text>`});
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
    <p class="note">Hollow circle: flood and harvest. Filled circle: peak. Shaded span: one season. ✕: a flood that could not be turned into a valid season.</p>`;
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
    ["Seasons on record", `count of merged seasons <i>(not scored: a clock, see step 7)</i>`, F.n_canonical_events, 0],
    ["Length of satellite record", `${W.last_obs} − ${W.first_obs}, in years <i>(not scored: a clock, see step 7)</i>`, F.observed_years, 2],
    ["Unexpected floods", `dips below −25 dB that are not a planting flood and are not followed by crop growth (a 4 dB rise within 40 days), merged across angles`, F.flood_anomaly_count, 0],
  ];
  document.getElementById("worked").innerHTML = `<div class="tbl-wrap"><table><thead><tr><th>Measurement</th><th>How it's calculated for this block</th><th>Result</th></tr></thead><tbody>
    ${rows.map(([n, how, v, dp]) => `<tr><td>${n}</td><td class="sub">${how}</td><td class="num">${(+v).toFixed(dp)}</td></tr>`).join("")}
    </tbody></table></div>
    <p class="note">Two more go into the model: overall regularity (1 ÷ (1 + the average relative spread of season length, rise and growth speed), so 1 means perfectly regular) and days off the irrigation schedule (compares this block's planting dates with all 300 blocks'). Three coverage numbers are also computed here but are never scored; they decide whether a block is held back: readings per year ${F.obs_per_year.toFixed(1)}, longest gap ${F.longest_gap_days} days, share of low-confidence seasons ${(F.frac_low_confidence_seasons*100).toFixed(0)}%.</p>`;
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
    s += `<text x="${x(w.end)+8}" y="${yy+15}">${w.split === "test" ? "test" : w.split === "excluded" ? "left out" : w.in_training_table ? "train" : "too early"}</text>`;
  });
  s += `</svg><p class="note">Grey bar: readings the model was allowed to see. Black tick: the cut-off. Coloured block: the season it had to predict (green normal, orange bad, grey left out of training because of sparse satellite coverage that season).</p>`;
  document.getElementById("how-windows").innerHTML = s;

  const feats = ["cycles_per_year", "peak_amplitude_mean_db", "growth_rate_mean_db_per_day", "n_canonical_events", "observed_years"];
  const clock = f => f === "observed_years" || f === "n_canonical_events";
  document.getElementById("window-table").innerHTML = `<table><thead><tr><th>Cut-off</th><th>Outcome</th>${feats.map(f => `<th>${esc(fname(f))}</th>`).join("")}</tr></thead><tbody>
    ${d.windows.filter(w => w.features).map(w => `<tr><td class="mono">${w.start}</td><td>${w.label ? `<span style="color:var(--bad)">bad</span>` : "normal"}</td>${feats.map(f => `<td class="num ${clock(f) ? "hl" : ""}">${(+w.features[f]).toFixed(f === "growth_rate_mean_db_per_day" ? 3 : f === "n_canonical_events" ? 0 : 2)}</td>`).join("")}</tr>`).join("")}
    </tbody></table>
    <p class="note">The same block's measurements, recomputed at each cut-off from earlier readings only. Watch the last two columns: they climb with the calendar, whatever the farm does.</p>`;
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
    const fill = p.split === "test" ? "var(--ink)" : p.split === "excluded" ? "var(--muted)" : "var(--accent)";
    s += `<rect x="${xx}" y="${y(p.distress_rate)}" width="${w}" height="${H-pad.b-y(p.distress_rate)}" rx="3" fill="${fill}"><title>${p.window_id}: ${p.rows} rows, ${(p.distress_rate*100).toFixed(1)}% bad · record length ${p.observed_years.toFixed(2)} years for every block</title></rect>`;
    s += `<text x="${xx+w/2}" y="${y(p.distress_rate)-6}" text-anchor="middle" style="fill:var(--ink)">${(p.distress_rate*100).toFixed(0)}%</text>`;
    s += `<text x="${xx+w/2}" y="${H-pad.b+16}" text-anchor="middle" class="mono">${p.window_id}</text>`;
    s += `<text x="${xx+w/2}" y="${H-pad.b+32}" text-anchor="middle">${p.split === "test" ? "test" : p.split === "excluded" ? "left out" : "train"} · ${p.rows}</text>`;
  });
  s += `</svg><p class="note">Share of block-seasons that went badly, per regional season, across all blocks. Teal: training. Black: the 2025 test seasons. Grey: left out. Bottom number: rows.</p>`;
  document.getElementById("how-pool").innerHTML = s;

  const sv = M.served || {}, ho = M.holdout || {};
  const yr = (v, f) => ho[v] && ho[v][f] ? ho[v][f] : null;
  const res = f => { const c = yr("cnn_seq_feat", f), l = yr("lr_hist_584", f), la = yr("lr_hist_all", f);
    return c ? `${f}: <b>${c.auc.toFixed(2)}</b> (runs ${c.lo.toFixed(2)}–${c.hi.toFixed(2)}) vs logistic regression ${l.auc.toFixed(2)} (584 blocks) / ${la.auc.toFixed(2)} (larger data)` : ""; };
  const sa = M.holdout_seed_average;
  const saYears = sa ? Object.keys(sa).sort() : [];
  const seedNote = saYears.length ? `<br>Average of ${sa[saYears[0]].runs} separate trainings: ${saYears.map(f => `${f} <b>${sa[f].mean.toFixed(2)}</b> (${sa[f].lo.toFixed(2)}–${sa[f].hi.toFixed(2)})`).join(", ")}. The figures above and the verdict below use the first training, as fixed in advance.` : "";
  const dip = M.served_model === "dip";
  const dipRes = f => { const c = yr("dip_rule", f), n = yr("cnn_seq_feat", f); return c ? `${f}: <b>${c.auc.toFixed(2)}</b>${n ? ` vs neural network ${n.auc.toFixed(2)}` : ""}` : ""; };
  document.getElementById("model-facts").innerHTML = dip ? `
    <div><span class="q">Model</span><b>Fixed rule on radar dips</b><span class="sub">The lowest radar reading in each of the last four half-years, per viewing angle, averaged. Shallower dips rank as riskier. Nothing is trained.</span></div>
    <div><span class="q">Why this one</span><b>It tied the neural network</b><span class="sub">Tested in advance on the same seasons. A rule anyone can check is the better choice when a trained model does not clearly beat it.</span></div>
    <div><span class="q">Fresh hold-out (within-season AUC)</span><b>${yr("dip_rule", "2024") ? "Same test as the neural network" : "–"}</b><span class="sub">${dipRes("2024")}<br>${dipRes("2025")}</span></div>` : `
    <div><span class="q">Model</span><b>Neural network reading the radar curve (1D CNN)</b><span class="sub">It reads the block's last ${Math.round((sv.seq_days || 730) / 365)} years of radar, both viewing angles, in ${sv.step_days || 12}-day steps, and learns its own patterns from it. It first learns what normal curves look like from all ${sv.n_boxes ? sv.n_boxes.toLocaleString() : ""} blocks without any labels (filling in hidden stretches), then learns from the labelled seasons. The score is the average of ${sv.ensemble || 5} such networks.</span></div>
    <div><span class="q">Inputs</span><b>Radar curve + ${M.feature_columns.length} measurements + earlier unplanted seasons</b><span class="sub">The three coverage numbers (${M.dropped_obs_quality.join(", ")}) are left out on purpose; they decide holding back instead. Two clock-like counts are left out too (see below).</span></div>
    <div><span class="q">Balancing</span><b>Bad seasons weighted up</b><span class="sub">Only ${sv.n_bad && sv.n_training_rows ? (sv.n_bad / sv.n_training_rows * 100).toFixed(1) : "–"}% of training seasons are bad, so each counts more in training. That is why raw scores run high and blocks are compared by rank.</span></div>
    <div><span class="q">Fresh hold-out (within-season AUC)</span><b>${ho.cnn_seq_feat ? "Highest estimate, not confirmed" : "–"}</b><span class="sub">${res("2024")}<br>${res("2025")}${seedNote}<br>Scored on ${["2024","2025"].filter(f => yr("cnn_seq_feat", f)).map(f => `${yr("cnn_seq_feat", f).rows.toLocaleString()} (${f})`).join(" and ")} block-seasons on blocks no model had seen, with every input cut 90 days before the season, as when scoring today. The gain over logistic regression is statistically clear in 2024; in 2025 it cannot be told apart from either logistic model. A rule with no training (how close a block's past flood dips sat to the radar's detection line) scores about as well in both years.</span></div>`;

  const ob = P.map(p => `${p.window_id}: <b>${p.observed_years.toFixed(2)}</b>`).join(" · ");
  const sameForAll = P.every(p => (p.observed_years_spread || 0) < 1e-6);
  document.getElementById("obs-years").innerHTML = `
    <b>Removed from the model: two measurements that were really clocks</b>
    <p>At every cut-off, all blocks have ${sameForAll ? "exactly the same" : "nearly the same"} record length: ${ob} years. So within a season it cannot tell one farm from another; it only tells the model <i>which season</i> a row comes from, and so that season's overall share of bad outcomes (the bars above). Today every block would read ${how.data.worked.observed_years.toFixed(2)} years, beyond anything seen in training.</p>
    <p class="sub">"Length of satellite record" was taken out on 4 October 2026: removing it cost neither XGBoost nor logistic regression any accuracy.</p>
    <p>"Seasons on record" has the same problem more quietly: it rises by about one per season (block average ${P.map(p => (+p.n_events).toFixed(1)).join(" → ")} across these seasons) and today is beyond the training range for almost every block. It made today's decline list reshuffle between re-runs, and was taken out on 9 October 2026, again at no measurable accuracy cost. Both are still computed (step 5) and still used to decide holding back, just no longer scored.</p>`;
}

async function loadS1View(name){
  const el = document.getElementById("s1view");
  el.innerHTML = `<p class="loading">Fetching radar images for ${esc(name)} from Earth Engine…</p>`;
  let v;
  try { v = await getJSON(`/api/plots/${encodeURIComponent(name)}/s1view`); }
  catch (e){
    if (window.CANOPY_STATIC){ el.innerHTML = `<p class="note">The radar pictures for this block run only in the local version.</p>`; return; }
    el.innerHTML = `<p class="error">Couldn't load the radar view: ${esc(e.message)}</p><p class="note">This needs an internet connection and a working Earth Engine login.</p>`; return; }
  const [lo, hi] = v.vis_db;
  const shade = x => { if (x == null) return "var(--sunk)"; const g = Math.round(Math.max(0, Math.min(1, (x - lo) / (hi - lo))) * 255); return `rgb(${g},${g},${g})`; };
  const LBL = {flood:"Darkest pass in 2024 (flooded)", peak:"Brightest pass in 2024 (peak growth)"};
  const kinds = ["flood", "peak"];
  el.innerHTML = `
    <div class="s1-row">${kinds.map(k => { const f = v.frames[k]; return `
      <figure class="s1-fig"><img src="${f.png}" alt="Sentinel-1 radar image of the area around ${esc(name)} on ${f.date}" width="420" height="420">
      <figcaption><b>${LBL[k]}</b> · <span class="mono">${f.date}</span> · ${v.view_m / 1000} km window</figcaption></figure>`; }).join("")}</div>
    <div class="s1-scale"></div><p class="note mono">${lo} dB (dark: little signal back, e.g. still water) → ${hi} dB (bright: e.g. dense crop, roads, buildings)</p>
    <h3>Every 10 m pixel inside the block</h3>
    <p class="note">Hover a cell for its value. Neighbouring pixels differ by several dB even on one date: radar "speckle", plus bunds, ditches and anything that isn't crop.</p>
    <div class="s1-row">${kinds.map(k => { const f = v.frames[k], n = f.pixels[0].length; return `
      <div class="s1-fig"><div class="s1-grid" style="grid-template-columns:repeat(${n},1fr)" role="img" aria-label="${f.n_pixels} pixel values inside the block on ${f.date}">
        ${f.pixels.flat().map(x => `<i style="background:${shade(x)}" title="${x == null ? "no data" : x.toFixed(1) + " dB"}"></i>`).join("")}</div>
      <p class="s1-mean">average of ${f.n_pixels} pixels = <span class="mono">${f.mean_db.toFixed(1)} dB</span></p></div>`; }).join("")}</div>
    <p class="note">These two averages are the same numbers the pipeline stored for those dates (checked when the view is built). One average per pass, 2021–2026, makes the curve in step 1.</p>`;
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
      <h2>Watch the season after the loan</h2>
      <p class="lede">A second score, for loans already out. Around day ${M.days} of the season it re-reads the block with this season's radar added, and ranks it. The Monitor view uses it for the second tranche and for calls to farmers. <b>It never changes the credit decision.</b></p>
      <div class="loan-time" aria-label="Loan timeline">
        <div><b>About 90 days before planting</b><span>Credit decision: the score in steps 0–8</span></div>
        <div><b>Planting</b><span>First tranche paid</span></div>
        <div class="on"><b>Day 90–120</b><span>Mid-season score: hold or release the second tranche</span></div>
        <div><b>Harvest</b><span>Repayment; the season joins the block's record</span></div>
      </div>
      <details class="more"><summary>What it reads</summary>
        <p class="note">The ${M.features.length - EARLY_READS.length} history measurements from step 5, plus six readings from this season's radar so far:</p>
        <ul class="note">${EARLY_READS.map(([, t]) => `<li>${t}</li>`).join("")}</ul>
        <p class="note">Bagged XGBoost (${M.model.bags} bags of ${M.model.n_estimators} trees, depth ${M.model.max_depth}), trained on ${M.trained_on_rows.toLocaleString()} past block-seasons (${M.trained_on_bad} bad), each cut at day ${M.days} of its own season. The riskiest ${Math.round(M.bands[0].top_share * 100)}% are shown as Falling behind, the next ${Math.round((M.bands[1].top_share - M.bands[0].top_share) * 100)}% as Watch. Those bands are a display choice, not tuned.</p></details>
      ${T.length ? `<details class="more"><summary>How it was tested</summary><div class="tbl-wrap"><table>
        <thead><tr><th>Within-season AUC (0.5 = coin toss)</th>${yrs.map(y => `<th>${y}</th>`).join("")}</tr></thead>
        <tbody>${rows}</tbody></table></div>
        <p class="note">Trained on earlier seasons and tested on 2024 and 2025, on the ${state.portfolio ? state.portfolio.n_plots : 584} blocks, against the radar labels. Read with care: by mid-season the radar already shows whether the crop is rising, and the labels are made of the same radar, so part of this is observation, not prediction. There are only ${nWeak} weak harvests per test season, and the score has not been checked against Sentinel-2 greenness.</p></details>` : ""}
      <details class="more"><summary>Why it cannot go into the credit score</summary>
        <p class="note">The credit decision is made before planting. This score reads radar from the season itself, which does not exist yet at that point. Putting it into the credit model would let the model see the answer it is meant to predict, and its test results would look better than any real decision could be. So it works like a bank's behavioural score: it manages loans already out. A bad season it flags becomes part of the block's record, which the credit score reads at the next application.</p></details>
      <p><a class="btn" href="#/season">Open the Monitor view →</a></p>
    </div></section>`;
}

/* What the tests found: read from the saved results (pipeline_view._test_results), never typed in. */
function testsCard(T){
  if (!T) return "";
  const num = r => r ? `<b>${r.auc.toFixed(3)}</b>${r.lo != null ? ` <span class="sub">(${r.lo.toFixed(2)}–${r.hi.toFixed(2)})</span>` : ""}` : "–";
  const row = (t, k, m) => `<tr><td>${t}</td>${T.years.map(y => `<td class="num">${num(T[k][y] && T[k][y][m])}</td>`).join("")}</tr>`;
  const e4 = T.final_test;
  return `<section class="card"><h2>What the tests found</h2>
    <ul class="verdicts">
      <li><b>Against a simple rule: ${T.beats_rule_radar ? "better" : "no clear gain"}.</b> <span class="sub">A rule with no training scores about the same.</span></li>
      <li><b>Independent check: ${T.signal_real ? "supported" : "not confirmed"}.</b> <span class="sub">On seasons that look failed from Sentinel-2, with no radar in the label.</span></li>
      ${T.late_planting ? `<li><b>Late planting: can mislead the Sentinel-2 check.</b> <span class="sub">The latest-planted quarter of plots reads bad ${T.late_planting.low.toFixed(1)}–${T.late_planting.high.toFixed(1)} times as often. The check reads fixed weeks, so some of this may be timing, not failure.</span></li>` : ""}
      <li><b>Final test on 2026: ${e4 ? (e4.share >= e4.needed ? "ready to run" : `waiting, ${Math.round(e4.share * 100)}% of seasons labelled, ${Math.round(e4.needed * 100)}% needed`) : "not run"}.</b> <span class="sub">Whether the model stays depends on it.</span></li>
    </ul>
    <details class="more"><summary>The figures</summary><div class="tbl-wrap"><table>
      <thead><tr><th>Within-season AUC (0.5 = coin toss)</th>${T.years.map(y => `<th>${y}</th>`).join("")}</tr></thead>
      <tbody>${row("Radar label: model, average of 3 trainings", "radar", "model")}${row("Radar label: simple rule", "radar", "rule")}${row("Sentinel-2 label: model", "optical", "model")}${row("Sentinel-2 label: simple rule", "optical", "rule")}</tbody>
    </table></div><p class="note">Brackets are 95% intervals. The Sentinel-2 label is itself noisy, so this does not prove the score is empty. Nothing here links a score to loan repayment.</p></details>
  </section>`;
}
