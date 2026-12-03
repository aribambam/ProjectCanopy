/* How decisions work (2026-11-23): a short read-me for the people who use the dashboard, in plain paragraphs.
 * Linked from the footer (#/guide). Every figure in it is read from the data when the page opens. */

function renderGuide(){
  const P = state.portfolio, n = P.n_scored, nd = nDeclined();
  $app.innerHTML = `<article class="guide">
    <h1>How decisions work</h1>
    <p class="sub">A short guide to what the dashboard decides, what it leaves to an officer, and what it cannot see.</p>

    <h2>The score</h2>
    <p>Each farmer on the book is scored on the 250 m block they farm (squares placed across the plain, so their fields can run past its edge), from Sentinel-1 radar since 2021: how
    regularly the block was planted, how well the crop came up, and how its season compared with the plain's. The score
    ranks the ${n} scored farmers from riskiest (1) to safest. The decline policy, set by the Policy admin
    (now ${esc(policyName())}), ${nd ? `declines the riskiest ${nd}` : "declines no one on the score alone"}. When phone data is on, each farmer's phone record moves
    their place up or down before the policy is applied. The phone data is simulated: no real farmer's phone data
    exists.</p>
    <p>A farmer is held back, with no score, when the record is too thin to read: too few completed seasons, too few
    satellite passes, or no planting seen in the last two seasons.</p>

    <h2>Who decides</h2>
    <p>When the score approves one of the ${P.n_plots} farmers on the book, the loan goes through without an officer:
    the case shows "Approved by score", and an officer who knows better can still override it. When the score declines
    or holds a farmer back, an officer decides, and a decline is confirmed by an officer before the farmer is told.</p>
    <p>A new applicant is never approved by the score alone. Their fields were drawn or picked by an officer and their
    phone record was uploaded or simulated, so an officer always decides, even when the score would approve. Their
    ranking shows where they would fall among the ${n} scored farmers; adding them never moves anyone else.</p>
    <p>Decisions and case notes are signed with the officer's name and kept on the server, with every change. A decided
    case leaves the To do list for everyone. Going against the score asks for a reason, kept with the decision.</p>

    <h2>Bands and groups</h2>
    <p>The scored farmers fall into three bands by rank: Elevated is the riskiest 10%, Moderate the next 20%, Low the
    safest 70%. The bands are fixed shares, so every season roughly the same number lands in each; how many are declined
    is the policy's choice, not the band's. "Declined, record incomplete" marks a decline whose record has gaps (a
    season the radar could not read), so an officer looks before the farmer is told.</p>

    <h2>Monitoring a loan</h2>
    <p>During the season the Monitoring officer watches the plots of the loans already out, from the satellite alone.
    The mid-season score (experimental) reads each plot's radar and gives it a status: <b>At risk</b> is the riskiest
    10% of the read loans, a fixed share; <b>Slow</b> the next 20%; <b>On track</b> the rest. <b>No planting seen</b>
    means the radar has not seen the field flooded for planting, and <b>Not read</b> a loan the score could not read.</p>
    <p>The loans are ranked from best performing (1) to worst, with the places each gained or lost in the last two
    weeks. A case shows the plot's radar line this season against its own past seasons and its district, when it
    flooded for planting, how far it has grown, and whether its neighbours are flagged too (an area-wide problem points
    to weather or water rather than one farm). <b>Flag for review</b> passes a plot to the lender's own follow-up;
    Canopy doesn't call farmers or hold payments. Until the 2026 test is read, the season shown is a replay of the
    October 2025 season.</p>

    <h2>The officer's fields</h2>
    <p>An officer can save a farmer's fields from the plot check: one of the outlines on the map, one adjusted, or one
    drawn by hand. Each saved field gets its own planting record and a field rank from the field model. These help the
    officer, but they never change the rank, the band or the decision: those come from the block. A field marked
    "outside block" lies outside the 250 m square the score reads, so the score does not see it at all.</p>
    <p>The field model was tested on the automatic outlines, not on hand-drawn or adjusted ones.</p>

    <h2>Outlines found automatically</h2>
    <p>The outlines on the map, and those added by "Find fields here", come from the satellite images: neighbouring
    pixels with the same planting history over many dates make one field. They were never checked against surveyed
    boundaries, and neighbouring strips farmed on the same calendar sometimes merge, so check each one against the
    imagery and adjust its corners if it is off.</p>

    <h2>New applicants</h2>
    <p>Scanning an IC fills in the name, age and address. The photo is read on this computer and is not kept, and
    neither is the IC number. Where they farm is set by the officer, with a village or a pin on the map: the address on
    an IC is where someone lives, not necessarily where they farm. Their block is the 250 m square around their largest
    saved field, scored by the same model as everyone else's.</p>

    <h2>The AI opinion</h2>
    <p>After an officer decides, an AI opinion (from Claude) says whether the decision holds up or names the one thing worth a
    second look. It only sees what the page shows, never a farmer's name, and it never tells the officer to change
    their decision. Without an AI key it shows fixed sample answers, marked "Sample".</p>

    <h2>What stays sealed</h2>
    <p>Seasons from 20 March 2026 are kept back for the project's final test, so the dashboard shows no verdict on them
    yet, and the automatic outlines use only images from before that date.</p>
  </article>`;
}
