/* Project Map view code. Facts live in data.js; this file only draws them. */
(function () {
  "use strict";
  const DATA = window.PROJECT_MAP;
  const byId = Object.fromEntries(DATA.features.map((f) => [f.id, f]));
  const STATUS = {
    completed: "Completed",
    in_progress: "In progress",
    planned: "Planned",
    blocked: "Blocked",
    dropped: "Dropped",
  };
  const COUNTED = ["completed", "in_progress", "planned", "blocked"];

  // ---------------------------------------------------------- helpers
  const esc = (s) => String(s).replace(/[&<>"']/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const mark = (st) => `<span class="mark ${st}" aria-hidden="true"></span>`;
  const pill = (st) => `<span class="pill ${st}">${mark(st)}${STATUS[st]}</span>`;
  const fileUrl = (path) => `${DATA.meta.repo}/blob/${DATA.meta.branch}/${path}`;
  const hasUnverified = (f) => Boolean(f.unverified) || (f.parts || []).some((p) => p.unverified);

  // ---------------------------------------------------------- header
  function renderHeader() {
    document.getElementById("title").textContent = DATA.meta.title;
    const counts = Object.fromEntries(COUNTED.map((s) => [s, 0]));
    DATA.features.forEach((f) => { counts[f.status] += 1; });
    const unverified = DATA.features.filter(hasUnverified).length;
    document.getElementById("counts").innerHTML =
      COUNTED.map((s) => `<li>${mark(s)} <b>${counts[s]}</b> ${STATUS[s].toLowerCase()}</li>`).join("") +
      `<li><span class="flag">⚑ ${unverified} unverified</span></li>`;
    document.getElementById("checked").textContent =
      `Checked against commit ${DATA.meta.checkedCommit} · ${DATA.meta.checkedDate}`;
  }

  // ---------------------------------------------------------- map tab (architecture diagram)
  const L = DATA.layout;
  const isOpenable = (f) => f.layer === "built";   // planned parts are blurred and not clickable

  // Point on the border of a node's box, going from its centre towards (tx, ty).
  function borderPoint(id, tx, ty) {
    const [cx, cy] = L.nodes[id];
    const dx = tx - cx, dy = ty - cy;
    if (!dx && !dy) return [cx, cy];
    const s = Math.min((L.node.w / 2) / Math.abs(dx || 1e-9), (L.node.h / 2) / Math.abs(dy || 1e-9));
    return [cx + dx * Math.min(s, 1), cy + dy * Math.min(s, 1)];
  }

  function edges() {
    const out = [];
    DATA.features.forEach((f) => f.connections.to.forEach((c) => {
      const key = `${f.id}>${c.id}`;
      const spec = L.edges[key] || { label: c.what };
      const via = spec.via || [];
      const first = via[0] || L.nodes[c.id];
      const last = via[via.length - 1] || L.nodes[f.id];
      const pts = [borderPoint(f.id, ...first), ...via, borderPoint(c.id, ...last)];
      // label sits on the middle of the longest segment
      let best = 0, at = [0, 0];
      for (let i = 0; i < pts.length - 1; i++) {
        const len = Math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1]);
        if (len > best) { best = len; at = [(pts[i][0] + pts[i + 1][0]) / 2, (pts[i][1] + pts[i + 1][1]) / 2]; }
      }
      if (spec.labelAt) at = spec.labelAt;
      out.push({ key, from: f.id, to: c.id, built: c.built, label: spec.label, what: c.what, pts, at });
    }));
    return out;
  }

  function nodeHtml(f) {
    const [x, y] = L.nodes[f.id];
    const style = `left:${x - L.node.w / 2}px;top:${y - L.node.h / 2}px;width:${L.node.w}px;height:${L.node.h}px`;
    const head = `<span class="n-name">${mark(f.status)}<span>${esc(f.name)}</span></span>
      <span class="n-meta">${f.survey ? `<span class="survey">${f.survey}</span>` : ""}
        <span class="n-status ${f.status}">${STATUS[f.status]}</span>
        ${hasUnverified(f) ? '<span class="flag" title="Has unverified parts">⚑</span>' : ""}</span>`;
    if (isOpenable(f)) {
      return `<button class="node ${f.status}" style="${style}" data-open="${f.id}" data-node="${f.id}"
        aria-label="${esc(f.name)}: ${STATUS[f.status]}. Open details">${head}</button>`;
    }
    return `<div class="node planned-node" style="${style}" data-node="${f.id}" role="img"
      aria-label="${esc(f.name)}: planned, survey proposal, not built"
      title="Planned — survey proposal, not built. ${esc(f.summary)}"><div class="blur">${head}</div></div>`;
  }

  function renderMap() {
    const es = edges();
    const path = (pts) => "M" + pts.map((p) => p.map((v) => v.toFixed(1)).join(" ")).join(" L");
    const svgEdges = es.map((e) => `<path class="edge ${e.built ? "built" : "proposed"}" data-edge="${e.key}"
        d="${path(e.pts)}" marker-end="url(#arrow-${e.built ? "built" : "proposed"})"><title>${esc(e.what)}</title></path>`).join("");
    const labels = es.map((e) => `<div class="elabel ${e.built ? "built" : "proposed"}" data-edge="${e.key}"
        style="left:${e.at[0]}px;top:${e.at[1]}px">${esc(e.label)}</div>`).join("");
    const regions = (L.regions || []).map((r) => `<div class="region" style="left:${r.x}px;top:${r.y}px;width:${r.w}px;height:${r.h}px">
        <span>${esc(r.label)}</span></div>`).join("");
    const flags = (DATA.flags || []).map((x) => `<li>${esc(x.text)}</li>`).join("");
    return `
      <div class="legend">
        <span><span class="lg-node built"></span>Built — click to open</span>
        <span><span class="lg-node planned"></span>Survey proposal, not built</span>
        <span><svg width="34" height="10"><line x1="0" y1="5" x2="34" y2="5" class="edge built"/></svg>Built connection</span>
        <span><svg width="34" height="10"><line x1="0" y1="5" x2="34" y2="5" class="edge proposed"/></svg>Proposed connection</span>
      </div>
      <div class="arch-wrap" id="arch-wrap">
        <div class="arch" id="arch" style="width:${L.width}px;height:${L.height}px">
          ${regions}
          <svg class="edges" width="${L.width}" height="${L.height}" viewBox="0 0 ${L.width} ${L.height}" aria-hidden="true">
            <defs>
              <marker id="arrow-built" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
                <path d="M0 0 L10 5 L0 10 z" class="arrowhead built"/></marker>
              <marker id="arrow-proposed" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
                <path d="M0 0 L10 5 L0 10 z" class="arrowhead proposed"/></marker>
            </defs>
            ${svgEdges}
          </svg>
          ${labels}
          ${DATA.features.map(nodeHtml).join("")}
        </div>
      </div>
      ${flags ? `<div class="notes"><b>⚑ Docs out of date</b><ul>${flags}</ul></div>` : ""}`;
  }

  // Scale the fixed-size diagram to the available width.
  function fitMap() {
    const wrap = document.getElementById("arch-wrap");
    const arch = document.getElementById("arch");
    if (!wrap || !arch) return;
    const scale = Math.min(1, wrap.clientWidth / L.width);
    arch.style.transform = `scale(${scale})`;
    wrap.style.height = `${L.height * scale}px`;
  }

  // Hovering a built node highlights its connections and fades the rest.
  function highlight(id) {
    const arch = document.getElementById("arch");
    if (!arch) return;
    arch.classList.toggle("focus", Boolean(id));
    const related = new Set([id]);
    arch.querySelectorAll("[data-edge]").forEach((el) => {
      const [a, b] = el.dataset.edge.split(">");
      const on = Boolean(id) && (a === id || b === id);
      el.classList.toggle("hl", on);
      if (on) { related.add(a); related.add(b); }
    });
    arch.querySelectorAll("[data-node]").forEach((el) => el.classList.toggle("hl", related.has(el.dataset.node)));
  }

  // ---------------------------------------------------------- detail panel
  function list(items) {
    return `<ul>${items.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>`;
  }

  function exampleBlock(f) {
    if (!f.example) return `<p class="empty">${esc(f.exampleNote || "No example yet.")}</p>`;
    const e = f.example;
    return `<div class="box example">
      <div class="ex-src">Real data · ${esc(e.source)}</div>
      <div class="ex-row"><b>Input</b><span>${esc(e.input)}</span></div>
      <div class="ex-row"><b>Process</b><ol>${e.process.map((p) => `<li>${esc(p)}</li>`).join("")}</ol></div>
      <div class="ex-row"><b>Output</b><span class="mono">${esc(e.output)}</span></div>
    </div>`;
  }

  function chips(conns) {
    if (!conns.length) return '<p class="empty">None</p>';
    return conns.map((c) => {
      const target = byId[c.id];
      const inner = `${mark(target.status)} ${esc(target.name)}
        <span class="tag">${c.built ? "built" : "proposed"}</span>
        <span class="what">${esc(c.what)}</span>`;
      return isOpenable(target)
        ? `<button class="chip ${c.built ? "" : "proposed"}" data-open="${c.id}">${inner}</button>`
        : `<div class="chip proposed static" title="Not built: survey proposal">${inner}</div>`;
    }).join("");
  }

  function renderPanel(f) {
    const parts = (f.parts || []).map((p) => `<li>${mark(p.status)}<span>${esc(p.name)}</span>
        ${p.unverified ? '<span class="flag">⚑ unverified</span>' : ""}<span class="note">${esc(p.note || "")}</span></li>`).join("");
    const results = (f.results || []).map(([k, v]) => `<tr><td>${esc(k)}</td><td>${esc(v)}</td></tr>`).join("");
    const files = (f.files || []).map(([path, role]) =>
      `<li><a class="mono" href="${fileUrl(path)}" target="_blank" rel="noopener">${esc(path)}</a><span class="role">${esc(role)}</span></li>`).join("");
    const flags = (f.flags || []).map((x) => `<li>${esc(x.text)}</li>`).join("");
    return `
      <h2 id="panel-title">${esc(f.name)}</h2>
      <div class="badges">${pill(f.status)}
        ${f.survey ? `<span class="survey">Survey ${f.survey}</span>` : ""}
        <span class="pill">${f.layer === "built" ? "Built in repo" : "Survey proposal only"}</span>
        ${f.unverified ? `<span class="flag" title="${esc(f.unverified)}">⚑ unverified</span>` : ""}</div>
      <p class="lead">${esc(f.summary)}</p>

      <div class="sec"><h3>What it does</h3><p>${esc(f.what)}</p></div>
      <div class="sec"><h3>Why it exists</h3><p>${esc(f.why)}</p></div>

      <div class="sec"><h3>How it works</h3>
        <div class="flow">
          <div class="io"><span class="io-label">Input</span>${list(f.input)}</div>
          <div class="arrow">▼</div>
          <ol class="steps">${f.steps.map((s) => `<li><span>${esc(s)}</span></li>`).join("")}</ol>
          <div class="arrow">▼</div>
          <div class="io"><span class="io-label">Output</span>${list(f.output)}</div>
        </div></div>

      <div class="sec"><h3>Real example</h3>${exampleBlock(f)}</div>
      ${results ? `<div class="sec"><h3>Results so far</h3><table class="res">${results}</table></div>` : ""}
      ${parts ? `<div class="sec"><h3>Progress</h3><ul class="parts">${parts}</ul></div>` : ""}
      ${f.unverified ? `<div class="sec"><h3>Unverified</h3><ul class="flags"><li>${esc(f.unverified)}</li></ul></div>` : ""}

      <div class="sec"><h3>Connections</h3>
        <div class="conn">
          <div><h4>Receives from</h4>${chips(f.connections.from)}</div>
          <div><h4>Sends to</h4>${chips(f.connections.to)}</div>
        </div></div>

      ${flags ? `<div class="sec"><h3>Notes</h3><ul class="flags">${flags}</ul></div>` : ""}

      <div class="sec"><details ${files ? "open" : ""}><summary>Implementation · ${(f.files || []).length} files</summary>
        ${files ? `<ul class="files">${files}</ul>` : '<p class="empty">No code yet.</p>'}</details></div>
      <div class="sec"><details><summary>Sources</summary>${list(f.sources || [])}</details></div>`;
  }

  // ---------------------------------------------------------- routing
  const panel = document.getElementById("panel");
  const scrim = document.getElementById("scrim");
  let lastFocus = null;

  function openPanel(id) {
    const f = byId[id];
    if (!f || !isOpenable(f)) return;
    if (!panel.classList.contains("open")) lastFocus = document.activeElement;
    document.getElementById("panel-body").innerHTML = renderPanel(f);
    panel.scrollTop = 0;
    panel.classList.add("open");
    panel.setAttribute("aria-hidden", "false");
    scrim.hidden = false;
    requestAnimationFrame(() => scrim.classList.add("open"));
    document.getElementById("panel-close").focus();
  }

  function closePanel() {
    panel.classList.remove("open");
    panel.setAttribute("aria-hidden", "true");
    scrim.classList.remove("open");
    scrim.hidden = true;
    if (lastFocus) lastFocus.focus();
  }

  function showTab(tab) {
    document.querySelectorAll(".tabs button").forEach((b) =>
      b.setAttribute("aria-selected", String(b.dataset.tab === tab)));
    const view = document.getElementById("view");
    if (tab === "map") { view.innerHTML = renderMap(); fitMap(); }
    else view.innerHTML = `<p class="placeholder">The ${tab === "flow" ? "Flow" : "History"} view comes in a later step.</p>`;
  }

  function route() {
    const [tab, id] = (location.hash.slice(1) || "map").split("/");
    showTab(["map", "flow", "history"].includes(tab) ? tab : "map");
    if (id) openPanel(id); else if (panel.classList.contains("open")) closePanel();
  }

  document.addEventListener("click", (e) => {
    const open = e.target.closest("[data-open]");
    if (open) { location.hash = `${currentTab()}/${open.dataset.open}`; return; }
    const tab = e.target.closest("[data-tab]");
    if (tab) location.hash = tab.dataset.tab;
  });
  const currentTab = () => (location.hash.slice(1) || "map").split("/")[0] || "map";
  const dismiss = () => { location.hash = currentTab(); };
  document.getElementById("panel-close").addEventListener("click", dismiss);
  scrim.addEventListener("click", dismiss);
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && panel.classList.contains("open")) dismiss(); });
  window.addEventListener("hashchange", route);
  window.addEventListener("resize", fitMap);
  document.addEventListener("mouseover", (e) => {
    const n = e.target.closest("button.node[data-node]");
    highlight(n ? n.dataset.node : null);
  });
  document.addEventListener("focusin", (e) => {
    const n = e.target.closest("button.node[data-node]");
    highlight(n ? n.dataset.node : null);
  });

  renderHeader();
  route();
})();
