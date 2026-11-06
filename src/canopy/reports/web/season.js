/* "This season": the mid-season monitoring score for the season under way. Since 2026-11-06 it is a colour
 * option on the Portfolio map (workbench.js) and a banner in each case, not a page of its own.
 * Credit analogy: the pre-season score is an application score; this one is
 * a behavioural score -- it also sees how the current season is going. */

const SEASON_STATUS = {
  "Falling behind":        {color:"--r5", order:0, help:"Among the riskiest 10% of scored blocks this season."},
  "No planting flood yet": {color:"--ink", order:1, help:"The radar hasn't seen this block flood for planting this season."},
  "Watch":                 {color:"--r3", order:2, help:"The next 20% by risk."},
  "On track":              {color:"--accent", order:3, help:"The remaining 70%."},
  "Held back":             {color:"--faint", order:4, help:"Held back for a person (same as the credit score): no planting seen in the last two seasons, or too little history."},
};
const season = {data:null};

async function loadSeason(){
  if (!season.data) season.data = await getJSON("/api/monitoring");
  return season.data;
}

function seasonSignal(p){
  if (p.route !== "auto") return `<span class="sub">Not scored</span>`;
  if (!(p.flood_seen >= 0.5)) return `<span class="sub">–</span>`;
  const parts = [];
  if (p.days_to_flood != null) parts.push(p.days_to_flood <= 0 ? "Flooded at season start" : `Flooded on day ${Math.round(p.days_to_flood)}`);
  if (p.rise_since_min_db != null) parts.push(`crop signal up ${p.rise_since_min_db.toFixed(1)} dB`);
  return parts.join("; ");
}

/* small banner for the case file */
async function seasonBanner(name){
  try {
    const d = await loadSeason();
    const p = d.plots.find(x => x.plot === name);
    if (!p) return "";
    const st = SEASON_STATUS[p.status];
    return `<div class="analogy-box"><b>${d.meta.live ? "This season" : "Mid-season example"} (day ${d.meta.days})</b><span><span class="pill" style="background:color-mix(in srgb, var(${st.color}) 16%, transparent); color:var(${st.color})">${esc(p.status)}</span> ${p.flood_seen >= 0.5 && p.route === "auto" ? seasonSignal(p) + ". " : ""}<a href="#/season">Show on the map</a></span></div>`;
  } catch (e) { return ""; }
}
