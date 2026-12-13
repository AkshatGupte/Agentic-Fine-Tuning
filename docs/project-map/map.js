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
  const esc = (s) => String(s).replace(/[—–]/g, "-").replace(/[&<>"']/g, (c) =>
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
      `<li><span class="flag">⚑ ${unverified} to review</span></li>`;
    document.getElementById("checked").textContent = `Last checked ${DATA.meta.checkedDate}`;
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
      aria-label="${esc(f.name)}: planned, not built"
      title="Planned for later. Not built yet. ${esc(f.summary)}"><div class="blur">${head}</div></div>`;
  }

  function legendHtml() {
    return `<div class="legend">
        <span><span class="lg-node built"></span>Built, select for details</span>
        <span><span class="lg-node planned"></span>Planned, not built</span>
        <span><svg width="34" height="10"><line x1="0" y1="5" x2="34" y2="5" class="edge built"/></svg>In place</span>
        <span><svg width="34" height="10"><line x1="0" y1="5" x2="34" y2="5" class="edge proposed"/></svg>Planned link</span>
      </div>`;
  }

  function diagramHtml() {
    const es = edges();
    const path = (pts) => "M" + pts.map((p) => p.map((v) => v.toFixed(1)).join(" ")).join(" L");
    const svgEdges = es.map((e) => `<path class="edge ${e.built ? "built" : "proposed"}" data-edge="${e.key}"
        d="${path(e.pts)}" marker-end="url(#arrow-${e.built ? "built" : "proposed"})"><title>${esc(e.what)}</title></path>`).join("");
    const labels = es.map((e) => `<div class="elabel ${e.built ? "built" : "proposed"}" data-edge="${e.key}"
        style="left:${e.at[0]}px;top:${e.at[1]}px">${esc(e.label)}</div>`).join("");
    const regions = (L.regions || []).map((r) => `<div class="region" style="left:${r.x}px;top:${r.y}px;width:${r.w}px;height:${r.h}px">
        <span>${esc(r.label)}</span></div>`).join("");
    return `<div class="arch-wrap" id="arch-wrap">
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
      </div>`;
  }

  function renderMap() {
    const flags = (DATA.flags || []).map((x) => `<li>${esc(x.text)}</li>`).join("");
    return `${legendHtml()}${diagramHtml()}
      ${flags ? `<div class="notes"><b>⚑ Docs out of date</b><ul>${flags}</ul></div>` : ""}`;
  }

  // ---------------------------------------------------------- flow tab (guided walk-through)
  const WALK = DATA.walkthrough;
  let stepIndex = 0;

  function edgeBuilt(key) {
    const [a, b] = key.split(">");
    const c = byId[a].connections.to.find((x) => x.id === b);
    return Boolean(c && c.built);
  }

  function stepCard(i) {
    const st = WALK.steps[i];
    const n = WALK.steps.length;
    const conns = st.edges.map((key) => {
      const [a, b] = key.split(">");
      const built = edgeBuilt(key);
      return `<li class="${built ? "built" : "proposed"}">
        <svg width="28" height="10" aria-hidden="true"><line x1="0" y1="5" x2="28" y2="5" class="edge ${built ? "built" : "proposed"}"/></svg>
        <span><b>${built ? "In place" : "Planned"}:</b> ${esc(byId[a].name)} to ${esc(byId[b].name)}</span></li>`;
    }).join("");
    const steps = WALK.steps.map((s, k) => `<button class="flow-step ${k === i ? "on" : ""}" data-step="${k}"
        ${k === i ? 'aria-current="step"' : ""}>
        <span class="flow-step-num">${String(k + 1).padStart(2, "0")}</span>
        <span class="flow-step-label">${esc(s.title)}</span></button>`).join("");
    return `<section class="step-card" aria-live="polite">
      <div class="step-top">
        <span class="step-count">Step ${i + 1} of ${n}</span>
        <h2>${esc(st.title)}</h2>
      </div>
      <div class="flow-progress" role="group" aria-label="Choose a flow step">${steps}</div>
      <div class="step-io">
        <div class="io"><span class="io-label">Input</span><p>${esc(st.input)}</p></div>
        <div class="io-arrow" aria-hidden="true">➜</div>
        <div class="io what"><span class="io-label">What happens</span><p>${esc(st.what)}</p></div>
        <div class="io-arrow" aria-hidden="true">➜</div>
        <div class="io"><span class="io-label">Output</span><p>${esc(st.output)}</p></div>
      </div>
      <ul class="step-conn">${conns}</ul>
      ${st.note ? `<p class="step-note">⚑ ${esc(st.note)}</p>` : ""}
      <div class="step-foot">
        <a class="src" href="${fileUrl(st.source)}" target="_blank" rel="noopener" aria-label="Open source file ${esc(st.source)}">View source</a>
        <div class="step-nav">
          <button class="navbtn" data-step="${i - 1}" ${i === 0 ? "disabled" : ""}>◀ Previous</button>
          <button class="navbtn primary" data-step="${i + 1}" ${i === n - 1 ? "disabled" : ""}>Next ▶</button>
        </div>
      </div>
    </section>`;
  }

  function renderFlow() {
    return `<div class="flow-intro">
        <div><span class="eyebrow">Walkthrough</span>
          <p class="intro">${esc(WALK.intro)}</p></div>
        <span class="key-hint">Use <kbd>←</kbd> <kbd>→</kbd> to move between steps</span>
      </div>
      <div id="step-slot">${stepCard(stepIndex)}</div>
      <section class="flow-architecture" aria-labelledby="flow-architecture-title">
        <div class="section-head"><div><span class="eyebrow">Connections</span>
          <h2 id="flow-architecture-title">How the parts fit</h2></div>
          <p>Solid lines are in place. Dashed lines are planned.</p></div>
        ${legendHtml()}${diagramHtml()}
      </section>`;
  }

  function showStep(i) {
    stepIndex = Math.max(0, Math.min(WALK.steps.length - 1, i));
    const slot = document.getElementById("step-slot");
    if (slot) slot.innerHTML = stepCard(stepIndex);
    const st = WALK.steps[stepIndex];
    highlightSet(st.focus, st.edges);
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

  // Highlight some nodes and edges; fade the rest. `active` nodes get a ring.
  function highlightSet(active, edgeKeys) {
    const arch = document.getElementById("arch");
    if (!arch) return;
    const on = Boolean(active && active.length);
    arch.classList.toggle("focus", on);
    const keys = new Set(edgeKeys || []);
    const related = new Set(active || []);
    // only BUILT links light up the part at their other end
    keys.forEach((k) => { if (edgeBuilt(k)) k.split(">").forEach((id) => related.add(id)); });
    arch.querySelectorAll("[data-edge]").forEach((el) => el.classList.toggle("hl", keys.has(el.dataset.edge)));
    arch.querySelectorAll("[data-node]").forEach((el) => {
      el.classList.toggle("hl", related.has(el.dataset.node));
      el.classList.toggle("active", on && active.includes(el.dataset.node));
    });
  }

  // Map tab: hovering a built node highlights all its connections.
  function highlight(id) {
    if (!id) return highlightSet([], []);
    const keys = Object.keys(L.edges).filter((k) => k.split(">").includes(id));
    highlightSet([id], keys);
  }

  // ---------------------------------------------------------- history tab
  const HIST = window.PROJECT_HISTORY || [];
  const NOTES = DATA.historyNotes || {};
  const fmtDate = (d) => new Date(d + "T00:00:00").toLocaleDateString("en-GB", { day: "numeric", month: "short" });
  // inline `code` from the LOG text, after escaping
  const rich = (t) => esc(t).replace(/`([^`]+)`/g, "<code>$1</code>");

  function renderHistory() {
    const groups = [];
    HIST.forEach((e, i) => {
      const ms = (NOTES[e.heading] || {}).milestone;
      let g = groups.find((x) => x.id === ms);
      if (!g) { g = { id: ms, items: [] }; groups.push(g); }
      g.items.push(i);
    });
    const titles = Object.fromEntries((DATA.milestones || []).map((m) => [m.id, m.title]));
    const body = groups.map((g) => {
      const first = HIST[g.items[0]].date, last = HIST[g.items[g.items.length - 1]].date;
      const span = first === last ? fmtDate(first) : `${fmtDate(first)} to ${fmtDate(last)}`;
      const rows = g.items.map((i) => {
        const e = HIST[i];
        return `<li><button class="hentry" data-open="h:${i}">
            <span class="h-date">${fmtDate(e.date)}</span>
            <span class="h-main"><span class="h-title">${rich(e.title)}</span></span></button></li>`;
      }).join("");
      const msStatus = ((DATA.milestones || []).find((m) => m.id === g.id) || {}).status || "completed";
      return `<section class="ms"><div class="ms-head"><span class="ms-dot ${msStatus}" title="${STATUS[msStatus]}"></span>
          <h3>${esc(titles[g.id] || g.id)}</h3><span class="ms-span">${STATUS[msStatus]} · ${span} · ${g.items.length} update${g.items.length === 1 ? "" : "s"}</span></div>
          <ol class="ms-entries">${rows}</ol></section>`;
    }).join("");
    return `<div class="history-intro">
        <div><span class="eyebrow">History</span>
          <p class="intro">A record of project decisions and progress. Select a note to see details.</p></div>
        <div class="history-total"><strong>${HIST.length}</strong><span>updates</span></div>
      </div>
      <div class="timeline">${body}</div>`;
  }

  // ---------------------------------------------------------- detail page (shared by Map and History)
  // A wide reading sheet: header, a side menu of sections, then the sections.
  // sections = [[id, title, html], ...]; sections with empty html are left out.
  function page(head, sections) {
    const shown = sections.filter((s) => s && s[2]);
    const toc = shown.map(([id, title]) =>
      `<li><button class="toc-link" data-jump="${id}">${title}</button></li>`).join("");
    const body = shown.map(([id, title, html]) =>
      `<section class="sec" id="sec-${id}" data-sec="${id}"><h3>${title}</h3>${html}</section>`).join("");
    return `<header class="p-head">${head}</header>
      <div class="p-grid">
        <nav class="toc" aria-label="Sections"><p class="toc-title">On this page</p><ol>${toc}</ol></nav>
        <div class="p-content">${body}</div>
      </div>`;
  }

  // LOG text: inline numbered items ("1. A 2. B" or "(1) A (2) B") become a real list; words unchanged.
  const MARK = /^(?:(\d{1,2})\.|\((\d{1,2})\))\s/;
  function prose(t) {
    if (!t) return "";
    let parts = t.split(/\s(?=(?:\d{1,2}\.|\(\d{1,2}\))\s)/);
    let intro = parts.shift();
    if (MARK.test(intro)) { parts = [intro, ...parts]; intro = ""; }
    const num = (x) => { const m = x.match(MARK); return m ? Number(m[1] || m[2]) : 0; };
    const inOrder = parts.length >= 2 && parts.every((x, k) => num(x) === k + 1);
    if (!inOrder) return `<p>${rich(t)}</p>`;
    return `${intro ? `<p>${rich(intro)}</p>` : ""}<ol class="plist">${parts.map((x) =>
      `<li>${rich(x.replace(MARK, ""))}</li>`).join("")}</ol>`;
  }

  function list(items) {
    return `<ul class="blist">${items.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>`;
  }

  function renderHistoryPanel(i) {
    const e = HIST[i];
    const note = NOTES[e.heading] || {};
    const chipsHtml = (note.features || []).map((id) => {
      const f = byId[id];
      return `<button class="chip inline" data-open="${id}">${mark(f.status)} ${esc(f.name)}</button>`;
    }).join("");
    const extra = (e.extra || []).map((x) => `<li>${x.label ? `<b>${rich(x.label)}:</b> ` : ""}${rich(x.text)}
        ${x.sub.length ? `<ul>${x.sub.map((t) => `<li>${rich(t)}</li>`).join("")}</ul>` : ""}</li>`).join("");
    const files = (e.files || []).map((f) => f.exists
      ? `<li><a class="mono" href="${fileUrl(f.path)}" target="_blank" rel="noopener">${esc(f.path)}</a></li>`
      : `<li><span class="mono">${esc(f.path)}</span><span class="role">path at the time; since moved, removed or not in Git</span></li>`).join("");
    const head = `<h2 id="panel-title">${rich(e.title)}</h2>
      <div class="badges"><span class="pill">${fmtDate(e.date)} ${e.date.slice(0, 4)}</span><span class="pill">${esc(e.area)}</span></div>
      <p class="from-log">“In brief” is a project-map summary. The other sections are from the project record (docs/LOG.md).</p>`;
    return page(head, [
      ["impact", "In brief", `<div class="card accent"><p>${esc(note.arch || "")}</p>
        ${chipsHtml ? `<div class="h-chips">${chipsHtml}</div>` : ""}</div>`],
      ["done", "What was done", prose(e.what)],
      ["decision", "Decision", prose(e.decision)],
      ["why", "Reason", e.why ? prose(e.why) : '<p class="empty">Not listed separately.</p>'],
      ["effect", "Results", prose(e.effect)],
      ["details", "Details", extra && `<ul class="blist">${extra}</ul>`],
      ["files", "Files", `${files ? `<ul class="files">${files}</ul>` : '<p class="empty">No files listed.</p>'}
        ${e.files_text ? `<details class="more"><summary>Full project note</summary><p class="h-full">${rich(e.files_text)}</p></details>` : ""}`],
      ["source", "Source", `<a class="src" href="${fileUrl("docs/LOG.md")}" target="_blank" rel="noopener">Open the full project notes</a>`],
    ]);
  }

  function exampleBlock(f) {
    if (!f.example) return `<p class="empty">${esc(f.exampleNote || "No example yet.")}</p>`;
    const e = f.example;
    return `<div class="card example">
      <div class="ex-row"><span class="ex-label">Input</span><div>${esc(e.input)}</div></div>
      <div class="ex-row"><span class="ex-label">Process</span><ol class="plist">${e.process.map((p) => `<li>${esc(p)}</li>`).join("")}</ol></div>
      <div class="ex-row"><span class="ex-label">Output</span><div class="mono">${esc(e.output)}</div></div>
      <div class="ex-src">Real data · ${esc(e.source)}</div>
    </div>`;
  }

  function chips(conns) {
    if (!conns.length) return '<p class="empty">None</p>';
    return conns.map((c) => {
      const target = byId[c.id];
      const inner = `<span class="chip-top">${mark(target.status)} <b>${esc(target.name)}</b>
        <span class="tag ${c.built ? "built" : "proposed"}">${c.built ? "built" : "proposed"}</span></span>
        <span class="what">${esc(c.what)}</span>`;
      return isOpenable(target)
        ? `<button class="chip ${c.built ? "" : "proposed"}" data-open="${c.id}">${inner}</button>`
        : `<div class="chip proposed static" title="Not built: survey proposal">${inner}</div>`;
    }).join("");
  }

  function renderPanel(f) {
    const parts = (f.parts || []).map((p) => `<li><span class="p-name">${mark(p.status)}<span>${esc(p.name)}</span>
        ${p.unverified ? '<span class="flag">⚑ unverified</span>' : ""}</span><span class="note">${esc(p.note || "")}</span></li>`).join("");
    const results = (f.results || []).map(([k, v]) => `<tr><td>${esc(k)}</td><td>${esc(v)}</td></tr>`).join("");
    const files = (f.files || []).map(([path, role]) =>
      `<li><a class="mono" href="${fileUrl(path)}" target="_blank" rel="noopener">${esc(path)}</a><span class="role">${esc(role)}</span></li>`).join("");
    const notes = [
      ...(f.unverified ? [`<li class="warn"><b>Unverified:</b> ${esc(f.unverified)}</li>`] : []),
      ...(f.flags || []).map((x) => `<li><b>Note:</b> ${esc(x.text)}</li>`),
    ].join("");
    const head = `<h2 id="panel-title">${esc(f.name)}</h2>
      <div class="badges">${pill(f.status)}
        ${f.survey ? `<span class="survey">Survey ${f.survey}</span>` : ""}
        <span class="pill">${f.layer === "built" ? "Built in repo" : "Survey proposal only"}</span>
        ${f.unverified ? '<span class="flag">⚑ unverified</span>' : ""}</div>
      <p class="lead">${esc(f.summary)}</p>`;
    return page(head, [
      ["overview", "Overview", `<div class="two">
          <div class="card"><h4>What it does</h4><p>${esc(f.what)}</p></div>
          <div class="card"><h4>Why it exists</h4><p>${esc(f.why)}</p></div></div>`],
      ["how", "How it works", `<div class="how">
          <div class="card io"><h4>Input</h4>${list(f.input)}</div>
          <ol class="steps">${f.steps.map((s) => `<li><span>${esc(s)}</span></li>`).join("")}</ol>
          <div class="card io"><h4>Output</h4>${list(f.output)}</div></div>`],
      ["example", "Real example", exampleBlock(f)],
      ["results", "Results so far", results &&
        `<table class="res"><thead><tr><th>Run</th><th>Result</th></tr></thead><tbody>${results}</tbody></table>`],
      ["progress", "Progress", parts && `<ul class="parts">${parts}</ul>`],
      ["notes", "Warnings and notes", notes && `<ul class="flags">${notes}</ul>`],
      ["connections", "Connections", `<div class="conn">
          <div><h4>Receives from</h4>${chips(f.connections.from)}</div>
          <div><h4>Sends to</h4>${chips(f.connections.to)}</div></div>`],
      ["files", `Code files (${(f.files || []).length})`, files ? `<ul class="files">${files}</ul>` : '<p class="empty">No code yet.</p>'],
      ["sources", "Sources", list(f.sources || [])],
    ]);
  }

  // ---------------------------------------------------------- routing
  const panel = document.getElementById("panel");
  const scrim = document.getElementById("scrim");
  let lastFocus = null;

  function openPanel(id) {
    let html;
    if (id.startsWith("h:")) {
      const i = Number(id.slice(2));
      if (!HIST[i]) return;
      html = renderHistoryPanel(i);
    } else {
      const f = byId[id];
      if (!f || !isOpenable(f)) return;
      html = renderPanel(f);
    }
    if (!panel.classList.contains("open")) lastFocus = document.activeElement;
    document.getElementById("panel-body").innerHTML = html;
    panel.scrollTop = 0;
    panel.classList.add("open");
    panel.setAttribute("aria-hidden", "false");
    scrim.hidden = false;
    requestAnimationFrame(() => scrim.classList.add("open"));
    document.getElementById("panel-close").focus();
    markSection();
  }

  // Side menu: jump to a section; highlight the section being read.
  const topIn = (el) => el.getBoundingClientRect().top - panel.getBoundingClientRect().top + panel.scrollTop;

  function jumpTo(id) {
    const el = document.getElementById(`sec-${id}`);
    if (el) panel.scrollTo({ top: topIn(el) - 16, behavior: "smooth" });
  }

  function markSection() {
    const secs = [...panel.querySelectorAll("[data-sec]")];
    if (!secs.length) return;
    const atEnd = panel.scrollTop + panel.clientHeight >= panel.scrollHeight - 4;
    let cur = secs[0];
    secs.forEach((s) => { if (topIn(s) - 90 <= panel.scrollTop) cur = s; });
    if (atEnd) cur = secs[secs.length - 1];
    panel.querySelectorAll(".toc-link").forEach((b) =>
      b.classList.toggle("on", b.dataset.jump === cur.dataset.sec));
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
    else if (tab === "flow") { view.innerHTML = renderFlow(); fitMap(); showStep(stepIndex); }
    else view.innerHTML = renderHistory();
  }

  function route() {
    const [tab, id] = (location.hash.slice(1) || "map").split("/");
    showTab(["map", "flow", "history"].includes(tab) ? tab : "map");
    if (id) openPanel(id); else if (panel.classList.contains("open")) closePanel();
  }

  document.addEventListener("click", (e) => {
    const jump = e.target.closest("[data-jump]");
    if (jump) { jumpTo(jump.dataset.jump); return; }
    const open = e.target.closest("[data-open]");
    if (open) { location.hash = `${currentTab()}/${open.dataset.open}`; return; }
    const step = e.target.closest("[data-step]");
    if (step && !step.disabled) { showStep(Number(step.dataset.step)); return; }
    const tab = e.target.closest("[data-tab]");
    if (tab) location.hash = tab.dataset.tab;
  });
  const currentTab = () => (location.hash.slice(1) || "map").split("/")[0] || "map";
  const dismiss = () => { location.hash = currentTab(); };
  document.getElementById("panel-close").addEventListener("click", dismiss);
  scrim.addEventListener("click", dismiss);
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && panel.classList.contains("open")) { dismiss(); return; }
    if (currentTab() === "flow" && !panel.classList.contains("open")) {
      if (e.key === "ArrowRight") showStep(stepIndex + 1);
      if (e.key === "ArrowLeft") showStep(stepIndex - 1);
    }
  });
  panel.addEventListener("scroll", markSection, { passive: true });
  window.addEventListener("hashchange", route);
  window.addEventListener("resize", fitMap);
  document.addEventListener("mouseover", (e) => {
    if (currentTab() !== "map") return;
    const n = e.target.closest("button.node[data-node]");
    highlight(n ? n.dataset.node : null);
  });
  document.addEventListener("focusin", (e) => {
    if (currentTab() !== "map") return;
    const n = e.target.closest("button.node[data-node]");
    highlight(n ? n.dataset.node : null);
  });

  renderHeader();
  route();
})();
