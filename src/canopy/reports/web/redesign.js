/* 10 Dec: drop leading "+", "✕" and "×" from button labels (second un-AI pass, item 9). */
(function(){
  const strip = root => root.querySelectorAll(".btn, button, a").forEach(b => {
    for (const n of b.childNodes) if (n.nodeType === 3 && /^\s*[+✕×]\s*/.test(n.nodeValue)) { n.nodeValue = n.nodeValue.replace(/^\s*[+✕×]\s*/, ""); break; }
  });
  new MutationObserver(() => strip(document)).observe(document.body, {childList:true, subtree:true});
  strip(document);
})();

/* 10 Dec: open cases as folder tabs on top of the case sheet. A file you open gets a tab; × or Esc puts it
 * back; going to the Portfolio leaves the open files' tabs in place, so you can pick one up again. Kept for this browser tab. */
(function(){
  const KEY = "canopy.tabs", MAX = 6;
  const load = () => { try { return JSON.parse(sessionStorage.getItem(KEY)) || []; } catch(e){ return []; } };
  const save = t => sessionStorage.setItem(KEY, JSON.stringify(t));
  const caseKey = h => { const m = (h || "").match(/^#\/(field|new)\/([^/?]+)(\/\d)?$/); return m ? `${m[1]}/${m[2]}` : null; };
  const esc = s => String(s).replace(/[&<>"]/g, c => ({"&":"&amp;", "<":"&lt;", ">":"&gt;", '"':"&quot;"}[c]));
  let open = null;   /* the case on screen */
  const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;

  function putBack(k){
    const tabs = load(), i = tabs.findIndex(t => t.k === k); if (i < 0) return;
    tabs.splice(i, 1); save(tabs);
    if (k !== open){ build(true); return; }
    const to = tabs[i] || tabs[i - 1], go = () => { location.hash = to ? `#/${to.k}` : "#/"; };
    const m = document.getElementById("wb-main");
    if (m && !reduce){ m.dataset.out = k; m.classList.add("ct-out"); setTimeout(go, 170); } else go();
  }
  function putAllBack(){
    save([]);
    const m = document.getElementById("wb-main");
    if (!open){ build(true); return; }
    const go = () => { location.hash = "#/"; };
    if (m && !reduce){ m.dataset.out = open; m.classList.add("ct-out"); setTimeout(go, 170); } else go();
  }
  function build(force){
    const m = document.getElementById("wb-main"); if (!m) return;
    const head = m.querySelector(":scope > .case-head"), k = caseKey(location.hash);
    const onCase = !!(head && k), onHome = !!m.querySelector(":scope > .landing");
    /* end the put-back fade once the next page (or another case) is actually on screen, never before */
    if (m.classList.contains("ct-out") && (onHome || !head || (onCase && k !== m.dataset.out))){ m.classList.remove("ct-out"); delete m.dataset.out; }
    let strip = document.getElementById("case-tabs");
    if (strip && !force && strip.dataset.for === (onCase ? k : "home")) return;
    let tabs = load();
    if (onCase){
      const h = head.querySelector("h1 > span") || head.querySelector("h1");
      const label = (h ? h.textContent : k).trim();
      const t = tabs.find(t => t.k === k);
      if (t) t.label = label; else { tabs.push({k, label}); if (tabs.length > MAX) tabs.splice(tabs.findIndex(t => t.k !== k), 1); }
      save(tabs); open = k;
    } else open = null;
    if (!onCase && !(onHome && tabs.length)){ if (strip) strip.remove(); return; }
    const html = `<div class="ctabs-l" role="tablist" aria-label="Open cases">${tabs.map(t => `<div class="ctab${t.k === k && onCase ? " on" : ""}">
        <a href="#/${t.k}" role="tab" aria-selected="${t.k === k && onCase}">${esc(t.label)}</a>
        <button type="button" class="ctab-x" data-k="${t.k}" aria-label="Put back ${esc(t.label)}" title="Put back (Esc)"></button></div>`).join("")}
      ${tabs.length > 1 ? `<button type="button" class="ctab-all" data-tip="Close all" aria-label="Close all cases and go to the Portfolio"></button>` : ""}</div>
      <div class="ctabs-r"></div>`;
    if (!strip){ strip = document.createElement("div"); strip.id = "case-tabs"; strip.className = "ctabs";
      strip.addEventListener("click", e => { const x = e.target.closest(".ctab-x"); if (x){ e.preventDefault(); putBack(x.dataset.k); }
        if (e.target.closest(".ctab-all")){ e.preventDefault(); putAllBack(); } }); }
    const keepQb = strip.querySelector(".queue-bar"); if (keepQb) keepQb.remove();
    strip.dataset.for = onCase ? k : "home"; strip.innerHTML = html;
    if (keepQb && onCase) strip.querySelector(".ctabs-r").appendChild(keepQb);
    if (strip.parentNode !== m || m.firstElementChild !== strip) m.prepend(strip);
    const qb = m.querySelector(":scope > .queue-bar"); if (qb) strip.querySelector(".ctabs-r").appendChild(qb);
  }
  new MutationObserver(() => build(false)).observe(document.body, {childList:true, subtree:true});
  addEventListener("hashchange", () => build(false));
  /* Esc already closes the case (workbench.js); here it also puts the file back */
  document.addEventListener("keydown", e => { if (e.key === "Escape" && open && location.hash === "#/"){ const k = open; open = null; const t = load().filter(x => x.k !== k); save(t); build(true); } });
  /* 11 Dec: a change of role closes every tab (options.js); each desk starts with its own files, not the last role's */
  window.caseTabsClear = () => { save([]); open = null; build(true); };
  build(false);
})();

/* 10 Dec: an "i" inside a section heading shows its note; clicking it must not fold or unfold the section */
document.addEventListener("click", e => { if (e.target.closest && e.target.closest("summary .info")) e.preventDefault(); }, true);

/* 10 Dec: moving from one case to another (a tab, the list, Next) plays no entrance, so the page reads as one continuous
 * file: the sheet, its parts, the dial, the charts and the list stay still; only the map moves to the new block. */
(function(){
  const html = document.documentElement, isCase = h => /^#\/(field|new)\/[^/?]+(\/\d)?$/.test(h);
  let prev = location.hash, t = null;
  window.addEventListener("hashchange", () => {
    const swap = isCase(prev) && isCase(location.hash); prev = location.hash;
    if (!swap) return;
    html.classList.remove("just-routed"); html.classList.add("case-swap");
    clearTimeout(t); t = setTimeout(() => html.classList.remove("case-swap"), 2500);
  });
})();
