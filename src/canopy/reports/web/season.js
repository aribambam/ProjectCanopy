/* "This season": the mid-season monitoring score for the season under way. Since 2026-11-06 it drives the Monitor
 * phase of the Portfolio (monitor.js) and Part 3 of each case, not a page of its own.
 * Credit analogy: the pre-season score is an application score; this one is
 * a behavioural score -- it also sees how the current season is going. */

const SEASON_STATUS = {
  "Falling behind":        {color:"--r5", order:0, help:"At risk: among the riskiest 10% of read loans this season."},
  "No planting flood yet": {color:"--ink", order:1, help:"No planting seen: the radar hasn't seen this plot flood for planting this season."},
  "Watch":                 {color:"--r3", order:2, help:"Slow: the next 20% by risk."},
  "On track":              {color:"--accent", order:3, help:"The remaining 70%."},
  "Not read this season":  {color:"--faint", order:5, help:"No reading this season: held back by the mid-season score, or a new applicant whose block isn't in the season's scoring. Check by hand."},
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
