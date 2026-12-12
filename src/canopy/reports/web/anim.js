/* Motion helpers (8 Dec, see anim.css). Marks the moments just after moving to a page, staggers list rows and counts
 * big figures up from 0. Display only: no data, score or decision is touched. Nothing runs under "Reduce motion". */
(function(){
  const html = document.documentElement, still = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
  /* entrances play only in the first moments after moving to a page, never on a later filter change */
  let t = null;
  const arm = () => { html.classList.add("just-routed"); clearTimeout(t); t = setTimeout(() => html.classList.remove("just-routed"), 1600); };
  window.addEventListener("hashchange", arm, true);
  window.animArm = arm;   /* 11 Dec: a change of role redraws the desk without moving page, so options.js arms the entrances */
  arm();

  const stagger = () => document.querySelectorAll(".todo-row:not([style*='--i']), .q-row:not([style*='--i'])")
    .forEach((r, i) => r.style.setProperty("--i", `${Math.min(i, 14) * .03}s`));
  /* big figures count up from 0 to the figure on the page, which is always the final text */
  const countUp = () => {
    if (still() || !html.classList.contains("just-routed")) return;
    document.querySelectorAll(".w > b, .ov-v, .big").forEach(el => {
      if (el.dataset.counted) return;
      el.dataset.counted = 1;
      const tn = [...el.childNodes].find(n => n.nodeType === 3 && /\d/.test(n.nodeValue));
      const m = tn && tn.nodeValue.match(/^(\D*)([\d,]*\d(?:\.\d+)?)(.*)$/s);
      if (!m) return;
      const end = parseFloat(m[2].replace(/,/g, "")), dp = (m[2].split(".")[1] || "").length, commas = m[2].includes(",");
      const fmt = v => commas ? v.toLocaleString("en-US", {minimumFractionDigits:dp, maximumFractionDigits:dp}) : v.toFixed(dp);
      const t0 = performance.now(), dur = 700;
      const step = now => {
        const p = Math.min(1, (now - t0) / dur);
        if (p < 1 && tn.isConnected){ tn.nodeValue = m[1] + fmt(end * (1 - Math.pow(1 - p, 3))) + m[3]; requestAnimationFrame(step); }
        else tn.nodeValue = m[1] + m[2] + m[3];
      };
      requestAnimationFrame(step);
    });
  };
  new MutationObserver(() => { stagger(); countUp(); }).observe(document.body, {childList:true, subtree:true});

  /* a check mark once an officer's decision is saved (called from setOfficerCall); visual only, aria-hidden */
  const DONE = {approve:["Approved", "var(--good)"], decline:["Declined", "var(--bad)"], visit:["Field visit booked", "var(--accent)"]};
  window.decisionTick = v => {
    if (still()) return;
    const [t, k] = DONE[v] || ["Saved", "var(--accent)"];
    document.getElementById("an-badge")?.remove();
    const b = document.createElement("div");
    b.id = "an-badge"; b.setAttribute("aria-hidden", "true"); b.style.setProperty("--k", k);
    b.innerHTML = `<svg viewBox="0 0 26 26"><circle cx="13" cy="13" r="13"/><path pathLength="1" d="M7.5 13.5l3.8 3.8 7.2-8"/></svg>${t}`;
    document.body.appendChild(b);
    setTimeout(() => b.remove(), 1900);
  };

  /* light / dark: fade the colours over when the Mac switches appearance */
  matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => {
    if (still()) return;
    html.classList.add("an-theme");
    setTimeout(() => html.classList.remove("an-theme"), 450);
  });
})();
