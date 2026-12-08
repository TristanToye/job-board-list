(function () {
  "use strict";
  var cv = document.getElementById("gcanvas");
  if (!cv || !window.d3 || !window.fetch) return;
  var app = document.querySelector(".graphapp"), stage = cv.parentNode, tip = document.getElementById("gtip"), panel = document.getElementById("gpanel");
  var ctx = cv.getContext("2d"), root = document.documentElement, dpr = Math.max(1, window.devicePixelRatio || 1);
  var reduce = window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches;
  var KIND = { send: ["Sends jobs to", "Receives jobs from"], int: ["Integrates with", "Integrates with"], own: ["Owns", "Owned by"], acq: ["Acquired", "Acquired by"] };
  var C = {};
  function readColors() {
    var cs = getComputedStyle(app);
    ["ats", "dist", "board", "owner", "other", "ext", "bg", "ink", "soft", "edge", "focus"].forEach(function (k) { C[k] = cs.getPropertyValue("--g-" + k).trim(); });
  }
  readColors();
  new MutationObserver(function () { readColors(); draw(); }).observe(root, { attributes: true, attributeFilter: ["data-theme", "data-eff"] });

  var W = 0, H = 0, T = d3.zoomIdentity, nodes = [], edges = [], byId = {}, vnodes = [], vedges = [];
  var st = { ext: false, min: 2, cats: {}, kinds: {}, focus: null, sel: null, hover: null };
  var sim = d3.forceSimulation().stop()
    .force("link", d3.forceLink().distance(function (l) { return 34 + l.source.r + l.target.r; }).strength(function (l) { return l.k === "own" ? 0.5 : 0.22; }))
    .force("charge", d3.forceManyBody().strength(function (n) { return -55 - n.r * 9; }).distanceMax(520))
    .force("collide", d3.forceCollide(function (n) { return n.r + 3; }))
    .force("x", d3.forceX(0).strength(0.045)).force("y", d3.forceY(0).strength(0.045));
  sim.on("tick", schedule);

  var raf = 0;
  function schedule() { if (!raf) raf = requestAnimationFrame(function () { raf = 0; draw(); }); }
  function size() {
    W = stage.clientWidth; H = stage.clientHeight;
    cv.width = Math.round(W * dpr); cv.height = Math.round(H * dpr); cv.style.width = W + "px"; cv.style.height = H + "px";
    draw();
  }

  // ---- filtering ----
  function allowedCat(n) { return !st.cats[n.cat] && (n.cat !== "ext" || st.ext); }
  function recompute(keep) {
    var near = {};
    if (st.sel) { near[st.sel.id] = 1; st.sel.links.forEach(function (e) { near[e.source.id] = 1; near[e.target.id] = 1; }); }
    var ok = {}, deg = {};
    nodes.forEach(function (n) { if (allowedCat(n) || near[n.id]) ok[n.id] = 1; });
    var es = edges.filter(function (e) { return !st.kinds[e.k] && ok[e.source.id] && ok[e.target.id]; });
    es.forEach(function (e) { deg[e.source.id] = (deg[e.source.id] || 0) + 1; deg[e.target.id] = (deg[e.target.id] || 0) + 1; });
    var keepN = {};
    if (st.focus) {
      keepN[st.focus.id] = 1;
      es.forEach(function (e) { if (e.source === st.focus) keepN[e.target.id] = 1; if (e.target === st.focus) keepN[e.source.id] = 1; });
    } else {
      nodes.forEach(function (n) { if (ok[n.id] && ((deg[n.id] || 0) >= st.min || near[n.id])) keepN[n.id] = 1; });
    }
    vnodes = nodes.filter(function (n) { return keepN[n.id]; });
    vedges = es.filter(function (e) { return keepN[e.source.id] && keepN[e.target.id]; });
    sim.nodes(vnodes); sim.force("link").links(vedges);
    if (!keep) { sim.alpha(0.5); if (reduce) { sim.tick(120); draw(); } else sim.restart(); }
    draw();
  }

  // ---- drawing ----
  function involved(n) { var a = st.hover || st.sel; if (!a) return true; return n === a || a.nb[n.id]; }
  function edgeOn(e) { var a = st.hover || st.sel; if (!a) return null; return e.source === a || e.target === a; }
  function labelMin(k) { return k < 0.45 ? 40 : k < 0.8 ? 16 : k < 1.4 ? 8 : k < 2.4 ? 4 : 1; }
  function shape(n, r) {
    ctx.beginPath();
    if (n.cat === "owner") ctx.rect(n.x - r * 0.9, n.y - r * 0.9, r * 1.8, r * 1.8);
    else if (n.cat === "other") { ctx.moveTo(n.x, n.y - r * 1.15); ctx.lineTo(n.x + r * 1.15, n.y); ctx.lineTo(n.x, n.y + r * 1.15); ctx.lineTo(n.x - r * 1.15, n.y); ctx.closePath(); }
    else ctx.arc(n.x, n.y, r, 0, 2 * Math.PI);
  }
  function draw() {
    if (!W) return;
    var k = T.k, act = st.hover || st.sel;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0); ctx.clearRect(0, 0, W, H);
    ctx.setTransform(dpr * k, 0, 0, dpr * k, dpr * T.x, dpr * T.y);
    // edges
    vedges.forEach(function (e) {
      var on = edgeOn(e), s = e.source, t = e.target;
      ctx.globalAlpha = on === null ? 0.42 : on ? 0.95 : 0.07;
      ctx.strokeStyle = on ? C.ink : C.edge;
      ctx.lineWidth = ((e.k === "own" ? 2.4 : 1.1) + (on ? 0.7 : 0)) / k;
      ctx.setLineDash(e.k === "int" ? [5 / k, 3.5 / k] : e.k === "acq" ? [1.4 / k, 3 / k] : []);
      ctx.beginPath(); ctx.moveTo(s.x, s.y); ctx.lineTo(t.x, t.y); ctx.stroke();
      if (e.k === "send" && (on || k > 0.9)) {
        var dx = t.x - s.x, dy = t.y - s.y, d = Math.sqrt(dx * dx + dy * dy) || 1, ux = dx / d, uy = dy / d;
        var ax = t.x - ux * (t.r + 2 / k), ay = t.y - uy * (t.r + 2 / k), a = 7 / k;
        ctx.setLineDash([]); ctx.fillStyle = ctx.strokeStyle; ctx.beginPath();
        ctx.moveTo(ax, ay); ctx.lineTo(ax - ux * a - uy * a * 0.5, ay - uy * a + ux * a * 0.5); ctx.lineTo(ax - ux * a + uy * a * 0.5, ay - uy * a - ux * a * 0.5); ctx.closePath(); ctx.fill();
      }
    });
    ctx.setLineDash([]);
    // nodes
    vnodes.forEach(function (n) {
      ctx.globalAlpha = involved(n) ? 1 : 0.16;
      shape(n, n.r);
      if (n.cat === "ext") { ctx.fillStyle = C.bg; ctx.fill(); ctx.lineWidth = 1.6 / k; ctx.strokeStyle = C.ext; ctx.stroke(); }
      else { ctx.fillStyle = C[n.cat]; ctx.fill(); ctx.lineWidth = 1.5 / k; ctx.strokeStyle = C.bg; ctx.stroke(); }
    });
    if (st.sel && byIdVisible(st.sel)) {
      ctx.globalAlpha = 1; ctx.lineWidth = 2.6 / k; ctx.strokeStyle = C.focus;
      shape(st.sel, st.sel.r + 4 / k); ctx.stroke();
    }
    // labels
    var lm = labelMin(k);
    ctx.font = "600 " + (12 / k) + "px Figtree, system-ui, sans-serif"; ctx.textBaseline = "middle"; ctx.lineJoin = "round";
    var placed = [], cand = vnodes.filter(function (n) { return act ? (n === act || (act.nb[n.id] && (k > 0.6 || n.deg >= 3))) : n.deg >= lm; });
    cand.sort(function (a, b) { return (b === act) - (a === act) || b.deg - a.deg; });
    var h = 14 / k;
    cand.forEach(function (n) {
      var x = n.x + n.r + 4 / k, y = n.y, w = ctx.measureText(n.name).width;
      var bx = [x - 2 / k, y - h / 2, x + w + 2 / k, y + h / 2];
      for (var i = 0; i < placed.length; i++) { var q = placed[i]; if (bx[0] < q[2] && bx[2] > q[0] && bx[1] < q[3] && bx[3] > q[1]) { if (n !== act) return; } }
      placed.push(bx);
      ctx.globalAlpha = 1;
      ctx.lineWidth = 3.5 / k; ctx.strokeStyle = C.bg; ctx.strokeText(n.name, x, y);
      ctx.fillStyle = C.ink; ctx.fillText(n.name, x, y);
    });
    ctx.globalAlpha = 1;
  }
  function byIdVisible(n) { return vnodes.indexOf(n) >= 0; }

  // ---- hit testing ----
  function find(px, py) {
    var p = T.invert([px, py]), best = null, bd = Infinity;
    for (var i = 0; i < vnodes.length; i++) {
      var n = vnodes[i], dx = n.x - p[0], dy = n.y - p[1], d = dx * dx + dy * dy, r = n.r + 6 / T.k;
      if (d < r * r && d < bd) { bd = d; best = n; }
    }
    return best;
  }
  function pos(ev) { var b = cv.getBoundingClientRect(); return [ev.clientX - b.left, ev.clientY - b.top]; }

  // ---- panel ----
  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }
  function renderPanel() {
    var n = st.sel;
    if (!n) { panel.innerHTML = '<p class="muted">Select a node to see its connections. Drag to move, scroll or pinch to zoom.</p>'; return; }
    var groups = {}, order = [];
    n.links.forEach(function (e) {
      var out = e.source === n, lab = KIND[e.k][out ? 0 : 1], o = out ? e.target : e.source;
      if (!groups[lab]) { groups[lab] = []; order.push(lab); }
      groups[lab].push({ o: o, e: e });
    });
    order.sort(function (a, b) { return groups[b].length - groups[a].length; });
    var h = '<button type="button" class="gclose" aria-label="Close details">&times;</button><h2>' + esc(n.name) + '</h2><p class="muted small">' + esc(n.type) + (n.cc ? " &middot; " + esc(n.cc) : "") + " &middot; " + n.deg + " link" + (n.deg === 1 ? "" : "s") + "</p><p class=\"gacts\">";
    if (n.url) h += '<a class="gbtn" href="../' + esc(n.url) + '">Open directory page</a>';
    if (n.owner) h += '<a class="gbtn" href="../' + esc(n.owner) + '">Owner profile</a>';
    h += '<button type="button" class="gbtn" id="gfocus" aria-pressed="' + (st.focus === n) + '">' + (st.focus === n ? "Show everything" : "Show only its links") + "</button></p>";
    order.forEach(function (lab) {
      var items = groups[lab].sort(function (a, b) { return b.o.deg - a.o.deg; });
      h += "<h3>" + esc(lab) + ' <span class="muted">' + items.length + "</span></h3><ul>";
      items.forEach(function (it) {
        h += '<li><button type="button" class="glink" data-id="' + esc(it.o.id) + '"><span class="gk-sw gk-' + it.o.cat + '" aria-hidden="true"></span>' + esc(it.o.name) + "</button>" + (it.e.l ? ' <span class="muted small">' + esc(it.e.l) + "</span>" : "") + (it.e.src ? ' <a class="small" href="' + esc(it.e.src) + '" target="_blank" rel="noopener nofollow" title="' + esc(it.e.q || "Source") + '">source</a>' : "") + "</li>";
      });
      h += "</ul>";
    });
    panel.innerHTML = h;
    panel.scrollTop = 0;
  }
  panel.addEventListener("click", function (ev) {
    var b = ev.target.closest("button"); if (!b) return;
    if (b.classList.contains("glink")) { select(byId[b.dataset.id], true); }
    else if (b.id === "gfocus") { st.focus = st.focus === st.sel ? null : st.sel; recompute(); renderPanel(); if (st.focus) setTimeout(function () { fit(450); }, reduce ? 0 : 600); }
    else if (b.classList.contains("gclose")) { select(null); }
  });

  function select(n, zoomTo) {
    st.sel = n || null;
    if (!n || (st.focus && st.focus !== n)) st.focus = st.focus && n ? n : null;
    renderPanel(); recompute(true); sim.alpha(Math.max(sim.alpha(), 0.12)); if (!reduce) sim.restart();
    try { history.replaceState(null, "", n ? "#n=" + encodeURIComponent(n.id) : location.pathname); } catch (e) {}
    if (n && zoomTo) setTimeout(function () { center(n); }, n.x == null || isNaN(n.x) ? 300 : 0);
    draw();
  }
  function center(n) {
    var k = Math.max(T.k, 1.3);
    d3.select(cv).transition().duration(reduce ? 0 : 650).call(zoom.transform, d3.zoomIdentity.translate(W / 2, H / 2).scale(k).translate(-n.x, -n.y));
  }
  function fit(ms) {
    if (!vnodes.length) return;
    var x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
    vnodes.forEach(function (n) { x0 = Math.min(x0, n.x - n.r); y0 = Math.min(y0, n.y - n.r); x1 = Math.max(x1, n.x + n.r); y1 = Math.max(y1, n.y + n.r); });
    var pn = document.getElementById("gpanel"), pw = (st.sel && pn && getComputedStyle(pn).position === "absolute") ? pn.offsetWidth + 24 : 0;
    var Wv = Math.max(200, W - pw);
    var k = Math.min(2, 0.92 * Math.min(Wv / (x1 - x0 + 40), H / (y1 - y0 + 40)));
    var t = d3.zoomIdentity.translate(Wv / 2, H / 2).scale(k).translate(-(x0 + x1) / 2, -(y0 + y1) / 2);
    if (ms) d3.select(cv).transition().duration(reduce ? 0 : ms).call(zoom.transform, t); else d3.select(cv).call(zoom.transform, t);
  }

  // ---- interaction ----
  var zoom = d3.zoom().scaleExtent([0.12, 7]).on("zoom", function (ev) { T = ev.transform; draw(); });
  var drag = d3.drag().container(cv)
    .subject(function (ev) { var p = [ev.x, ev.y], n = find(p[0], p[1]); if (!n) return null; var q = T.apply([n.x, n.y]); return { n: n, x: q[0], y: q[1] }; })
    .on("start", function (ev) { if (!ev.active && !reduce) sim.alphaTarget(0.15).restart(); ev.subject.n.fx = ev.subject.n.x; ev.subject.n.fy = ev.subject.n.y; })
    .on("drag", function (ev) { var p = T.invert([ev.x, ev.y]); ev.subject.n.fx = p[0]; ev.subject.n.fy = p[1]; if (reduce) { ev.subject.n.x = p[0]; ev.subject.n.y = p[1]; draw(); } })
    .on("end", function (ev) { if (!ev.active) sim.alphaTarget(0); ev.subject.n.fx = null; ev.subject.n.fy = null; });
  d3.select(cv).call(drag).call(zoom).on("dblclick.zoom", null);
  cv.addEventListener("pointermove", function (ev) {
    var p = pos(ev), n = find(p[0], p[1]);
    if (n !== st.hover) { st.hover = n; draw(); }
    cv.style.cursor = n ? "pointer" : "grab";
    if (n) {
      tip.hidden = false; tip.innerHTML = "<strong>" + esc(n.name) + "</strong><br>" + esc(n.type) + " &middot; " + n.deg + " link" + (n.deg === 1 ? "" : "s");
      var x = Math.min(p[0] + 14, W - tip.offsetWidth - 8), y = p[1] + 14 + tip.offsetHeight > H ? p[1] - tip.offsetHeight - 10 : p[1] + 14;
      tip.style.transform = "translate(" + x + "px," + y + "px)";
    } else tip.hidden = true;
  });
  cv.addEventListener("pointerleave", function () { st.hover = null; tip.hidden = true; draw(); });
  cv.addEventListener("click", function (ev) { var p = pos(ev), n = find(p[0], p[1]); if (n) select(n === st.sel ? null : n); });
  document.addEventListener("keydown", function (ev) { if (ev.key === "Escape" && st.sel) select(null); });

  // ---- controls ----
  var search = document.getElementById("gsearch");
  function trySearch() {
    var q = search.value.trim().toLowerCase(); if (!q) return;
    var n = nodes.filter(function (x) { return x.name.toLowerCase() === q; })[0] || nodes.filter(function (x) { return x.name.toLowerCase().indexOf(q) === 0; }).sort(function (a, b) { return b.deg - a.deg; })[0] || nodes.filter(function (x) { return x.name.toLowerCase().indexOf(q) >= 0; }).sort(function (a, b) { return b.deg - a.deg; })[0];
    if (n) select(n, true);
  }
  search.addEventListener("change", trySearch);
  search.addEventListener("keydown", function (ev) { if (ev.key === "Enter") { ev.preventDefault(); trySearch(); } });
  document.getElementById("gext").addEventListener("change", function (ev) { st.ext = ev.target.checked; recompute(); });
  document.getElementById("gmin").addEventListener("change", function (ev) { st.min = +ev.target.value; recompute(); });
  Array.prototype.forEach.call(document.querySelectorAll(".gk-cat"), function (b) {
    b.addEventListener("click", function () { var on = b.getAttribute("aria-pressed") !== "true"; b.setAttribute("aria-pressed", on); st.cats[b.dataset.cat] = !on; if (b.dataset.cat === "ext") { st.ext = on; document.getElementById("gext").checked = on; } recompute(); });
  });
  Array.prototype.forEach.call(document.querySelectorAll(".gk-edge input"), function (c) {
    c.addEventListener("change", function () { st.kinds[c.dataset.kind] = !c.checked; recompute(); });
  });
  document.getElementById("greset").addEventListener("click", function () {
    st.focus = null; st.cats = {}; st.kinds = {}; st.ext = false; st.min = 2; search.value = "";
    document.getElementById("gext").checked = false; document.getElementById("gmin").value = "2";
    Array.prototype.forEach.call(document.querySelectorAll(".gk-cat"), function (b) { b.setAttribute("aria-pressed", b.dataset.cat === "ext" ? "false" : "true"); });
    Array.prototype.forEach.call(document.querySelectorAll(".gk-edge input"), function (c) { c.checked = true; });
    select(null); recompute(); setTimeout(function () { fit(500); }, reduce ? 0 : 700);
  });

  // ---- data ----
  fetch("data.json").then(function (r) { return r.json(); }).then(function (data) {
    nodes = data.nodes; nodes.forEach(function (n) { n.r = Math.min(24, 3.5 + Math.sqrt(n.deg) * 2.1); n.links = []; n.nb = {}; byId[n.id] = n; });
    edges = data.edges.filter(function (e) { return byId[e.s] && byId[e.t]; }).map(function (e) { var o = { source: byId[e.s], target: byId[e.t], k: e.k, src: e.src, q: e.q, l: e.l }; o.source.links.push(o); o.target.links.push(o); o.source.nb[o.target.id] = 1; o.target.nb[o.source.id] = 1; return o; });
    var dl = document.getElementById("gnames");
    dl.innerHTML = nodes.slice().sort(function (a, b) { return b.deg - a.deg; }).map(function (n) { return '<option value="' + esc(n.name) + '">'; }).join("");
    Array.prototype.forEach.call(document.querySelectorAll(".gk-cat"), function (b) { if (b.dataset.cat === "ext") b.setAttribute("aria-pressed", "false"); });
    size();
    recompute(true); sim.alpha(1); for (var i = 0; i < 260; i++) sim.tick();
    fit(0);
    if (!reduce) sim.alpha(0.08).restart();
    function fromHash() { var m = /#n=([^&]+)/.exec(location.hash); var n = m && byId[decodeURIComponent(m[1])]; if (n && n !== st.sel) select(n, true); }
    fromHash(); window.addEventListener("hashchange", fromHash);
  });
  if (window.ResizeObserver) new ResizeObserver(function () { size(); }).observe(stage); else window.addEventListener("resize", size);
})();
