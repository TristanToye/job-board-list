(function () {
  "use strict";
  var app = document.querySelector(".graphapp");
  if (!app || !window.d3 || !window.fetch) return;
  var stage = app.querySelector(".gstage"), svg = d3.select("#gsvg"), panel = document.getElementById("gpanel"),
      tip = document.getElementById("gtip"), trailEl = document.getElementById("gtrail"), q = document.getElementById("gq"), sug = document.getElementById("gsug");
  var reduce = window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches, DUR = reduce ? 0 : 450;
  var NS = "http://www.w3.org/2000/svg";
  var ORDER = ["Owned by", "Owns", "Acquired by", "Acquired", "Receives jobs from", "Sends jobs to", "Integrates with"];
  var KIND = { send: ["Sends jobs to", "Receives jobs from"], int: ["Integrates with", "Integrates with"], own: ["Owns", "Owned by"], acq: ["Acquired", "Acquired by"] };
  var nodes = [], byId = {}, edges = [], view = "ego", cur = null, trail = [], W = 0, H = 0, mapReady = false;

  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }
  function trunc(s, n) { return s.length > n ? s.slice(0, Math.max(1, n - 1)) + "…" : s; }
  function shapePath(cat, r) {
    if (cat === "owner") { var a = r * 0.9; return "M" + -a + "," + -a + "h" + 2 * a + "v" + 2 * a + "h" + -2 * a + "Z"; }
    if (cat === "other") { var b = r * 1.15; return "M0," + -b + "L" + b + ",0L0," + b + "L" + -b + ",0Z"; }
    return "M" + r + ",0A" + r + "," + r + " 0 1,1 " + -r + ",0A" + r + "," + r + " 0 1,1 " + r + ",0Z";
  }

  // ---------- layers ----------
  svg.append("defs").html('<marker id="garrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,0L10,5L0,10Z" class="garrowhead"/></marker>');
  var zoomG = svg.append("g"), egoG = zoomG.append("g").attr("class", "gego"), mapG = zoomG.append("g").attr("class", "gmap").style("display", "none");
  var zoom = d3.zoom().scaleExtent([0.4, 5]).on("zoom", function (ev) { zoomG.attr("transform", ev.transform); });
  svg.call(zoom).on("dblclick.zoom", null);

  function measure() { W = stage.clientWidth; H = stage.clientHeight; svg.attr("viewBox", [0, 0, W, H]); }

  // ---------- tooltip ----------
  function showTip(ev, html) {
    tip.innerHTML = html; tip.hidden = false;
    var b = stage.getBoundingClientRect(), x = ev.clientX - b.left + 14, y = ev.clientY - b.top + 14;
    x = Math.min(x, W - tip.offsetWidth - 8); if (y + tip.offsetHeight > H) y = ev.clientY - b.top - tip.offsetHeight - 10;
    tip.style.transform = "translate(" + Math.max(4, x) + "px," + Math.max(4, y) + "px)";
  }
  function hideTip() { tip.hidden = true; }

  // ---------- ego view ----------
  function neighbours(n) {
    var m = {};
    n.links.forEach(function (e) {
      var out = e.s === n, o = out ? e.t : e.s, lab = KIND[e.k][out ? 0 : 1];
      if (!m[o.id]) m[o.id] = { o: o, rels: [] };
      m[o.id].rels.push({ lab: lab, e: e, out: out });
    });
    var list = Object.keys(m).map(function (k) {
      var it = m[k]; it.rels.sort(function (a, b) { return ORDER.indexOf(a.lab) - ORDER.indexOf(b.lab); });
      it.main = it.rels[0]; return it;
    });
    list.sort(function (a, b) { return ORDER.indexOf(a.main.lab) - ORDER.indexOf(b.main.lab) || b.o.deg - a.o.deg || a.o.name.localeCompare(b.o.name); });
    return list;
  }
  function nodeR(o) { return Math.min(12, 4.5 + Math.sqrt(o.deg) * 1.3); }

  function drawEgo() {
    if (!cur || !W) return;
    var list = neighbours(cur), N = list.length, cx = W / 2, cy = H / 2;
    var groups = 0, prev = null; list.forEach(function (it) { if (it.main.lab !== prev) { groups++; prev = it.main.lab; } });
    var slots = N + (groups > 1 ? groups : 0), horiz = N <= 14;
    var pad = Math.max(64, Math.min(150, W * (horiz ? 0.24 : 0.2)));
    var R = Math.max(70, Math.min(W / 2 - pad - 6, H / 2 - (horiz ? 30 : pad + 6)));
    if (N <= 6) R = Math.min(R, 150);
    var chars = Math.max(8, Math.floor((pad - 18) / 7)), small = (2 * Math.PI * R) / Math.max(1, slots) < 15;
    var slot = 0; prev = null;
    list.forEach(function (it) {
      if (groups > 1 && it.main.lab !== prev) { slot++; prev = it.main.lab; }
      var a = -Math.PI / 2 + (2 * Math.PI * (slot + 0.5)) / Math.max(1, slots);
      if (N === 1) a = 0;
      it.a = a; it.x = cx + R * Math.cos(a); it.y = cy + R * Math.sin(a); it.r = nodeR(it.o); slot++;
    });
    var cR = 17;

    // edges
    var le = egoG.selectAll("line.gl").data(list, function (d) { return d.o.id; });
    le.exit().transition().duration(DUR / 2).style("opacity", 0).remove();
    var leIn = le.enter().append("line").attr("class", function (d) { return "gl gl-" + d.main.e.k; })
      .attr("x1", cx).attr("y1", cy).attr("x2", cx).attr("y2", cy).style("opacity", 0);
    leIn.merge(le).attr("class", function (d) { return "gl gl-" + d.main.e.k; })
      .attr("marker-end", function (d) { return d.main.e.k === "send" && d.main.out ? "url(#garrow)" : null; })
      .attr("marker-start", function (d) { return d.main.e.k === "send" && !d.main.out ? "url(#garrow)" : null; })
      .transition().duration(DUR).style("opacity", 1)
      .attr("x1", function (d) { return cx + Math.cos(d.a) * (cR + 2); }).attr("y1", function (d) { return cy + Math.sin(d.a) * (cR + 2); })
      .attr("x2", function (d) { return d.x - Math.cos(d.a) * (d.r + 2); }).attr("y2", function (d) { return d.y - Math.sin(d.a) * (d.r + 2); });
    egoG.selectAll("line.gl").lower();

    // neighbour nodes
    var gn = egoG.selectAll("g.gn").data(list, function (d) { return d.o.id; });
    gn.exit().transition().duration(DUR / 2).style("opacity", 0).remove();
    var gnIn = gn.enter().append("g").attr("class", "gn").attr("tabindex", 0).attr("role", "button")
      .attr("transform", "translate(" + cx + "," + cy + ")").style("opacity", 0);
    gnIn.append("path"); gnIn.append("text");
    gnIn.on("click", function (ev, d) { go(d.o); })
      .on("keydown", function (ev, d) { if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); go(d.o); } })
      .on("pointerenter focus", function (ev, d) { hl(d.o.id, true); if (ev.clientX != null) showTip(ev, "<strong>" + esc(d.o.name) + "</strong><br>" + esc(cur.name + " " + d.main.lab.toLowerCase() + " " + d.o.name) + "<br><span>" + esc(d.o.type) + "</span>"); })
      .on("pointermove", function (ev, d) { showTip(ev, tip.innerHTML); })
      .on("pointerleave blur", function (ev, d) { hl(d.o.id, false); hideTip(); });
    var gnAll = gnIn.merge(gn);
    gnAll.attr("class", function (d) { return "gn gc-" + d.o.cat; })
      .attr("aria-label", function (d) { return d.o.name + ", " + d.main.lab.toLowerCase() + ". Open its connections."; });
    gnAll.select("path").attr("d", function (d) { return shapePath(d.o.cat, d.r); });
    gnAll.select("text")
      .text(function (d) { return small && W < 560 && d.o.cat === "ext" ? "" : trunc(d.o.name, chars); })
      .attr("class", small ? "gsmall" : null)
      .attr("text-anchor", function (d) { return Math.cos(d.a) < -0.01 ? "end" : "start"; })
      .attr("dy", "0.34em")
      .attr("transform", function (d) {
        var off = d.r + 5, left = Math.cos(d.a) < -0.01;
        if (horiz) return "translate(" + (left ? -off : off) + ",0)";
        var deg = d.a * 180 / Math.PI;
        return "rotate(" + (left ? deg + 180 : deg) + ") translate(" + (left ? -off : off) + ",0)";
      });
    gnAll.transition().duration(DUR).style("opacity", 1).attr("transform", function (d) { return "translate(" + d.x + "," + d.y + ")"; });

    // centre
    var c = egoG.selectAll("g.gcenter").data([cur], function (d) { return d.id; });
    c.exit().remove();
    var cIn = c.enter().append("g").attr("class", "gcenter");
    cIn.append("path"); cIn.append("text").attr("class", "gcname");
    var cAll = cIn.merge(c).attr("class", "gcenter gc-" + cur.cat).attr("transform", "translate(" + cx + "," + cy + ")");
    cAll.select("path").attr("d", shapePath(cur.cat, cR));
    cAll.select("text").text(trunc(cur.name, 28)).attr("text-anchor", "middle").attr("y", cR + 18);
    cAll.raise();
    if (!N) cAll.select("text").attr("y", cR + 18);
  }
  function hl(id, on) {
    egoG.selectAll("g.gn").classed("is-hl", function (d) { return on && d.o.id === id; });
    egoG.selectAll("line.gl").classed("is-hl", function (d) { return on && d.o.id === id; });
    egoG.classed("has-hl", !!on);
    Array.prototype.forEach.call(panel.querySelectorAll('.glink[data-id="' + id + '"]'), function (b) { b.classList.toggle("is-hl", !!on); });
  }

  // ---------- panel ----------
  function renderPanel() {
    if (view === "map") {
      panel.innerHTML = '<h2>Whole map</h2><p class="muted small">The ' + mapNodes.length + " most connected organisations in the directory, with " + mapEdges.length + " links between them. Lines grey out except around the one you point at.</p><p class=\"small\">Select any company to open its connections. Scroll or pinch to zoom, drag to pan.</p>";
      return;
    }
    var n = cur, list = neighbours(n), groups = {}, order = [];
    list.forEach(function (it) {
      it.rels.forEach(function (r) {
        if (!groups[r.lab]) { groups[r.lab] = []; order.push(r.lab); }
        groups[r.lab].push({ o: it.o, e: r.e });
      });
    });
    order.sort(function (a, b) { return ORDER.indexOf(a) - ORDER.indexOf(b); });
    var h = '<p class="gtype"><span class="gk-sw gk-' + n.cat + '" aria-hidden="true"></span>' + esc(n.type) + (n.cc ? " &middot; " + esc(n.cc === "ZZ" ? "Global" : n.cc) : "") + "</p><h2>" + esc(n.name) + "</h2>";
    h += '<p class="muted small">' + list.length + " documented connection" + (list.length === 1 ? "" : "s") + "</p>";
    if (n.url || n.owner) {
      h += '<p class="gacts">';
      if (n.url) h += '<a class="gbtn" href="../' + esc(n.url) + '">Directory page</a>';
      if (n.owner) h += '<a class="gbtn" href="../' + esc(n.owner) + '">Owner profile</a>';
      h += "</p>";
    }
    order.forEach(function (lab) {
      var items = groups[lab];
      h += "<h3>" + esc(lab) + ' <span class="muted">' + items.length + "</span></h3><ul>";
      items.forEach(function (it) {
        h += '<li><button type="button" class="glink" data-id="' + esc(it.o.id) + '"><span class="gk-sw gk-' + it.o.cat + '" aria-hidden="true"></span><span>' + esc(it.o.name) + "</span></button>" +
          '<span class="gmeta">' + (it.e.l ? esc(it.e.l) + " " : "") +
          (it.e.src ? '<a class="gsrc" href="' + esc(it.e.src) + '" target="_blank" rel="noopener nofollow" title="' + esc(it.e.q ? "\u201C" + it.e.q + "\u201D" : "Source") + '">source</a>' : "") + "</span></li>";
      });
      h += "</ul>";
    });
    panel.innerHTML = h; panel.scrollTop = 0;
  }
  panel.addEventListener("click", function (ev) { var b = ev.target.closest(".glink"); if (b && byId[b.dataset.id]) go(byId[b.dataset.id]); });
  panel.addEventListener("pointerover", function (ev) { var b = ev.target.closest(".glink"); if (b && view === "ego") hl(b.dataset.id, true); });
  panel.addEventListener("pointerout", function (ev) { var b = ev.target.closest(".glink"); if (b && view === "ego") hl(b.dataset.id, false); });

  // ---------- trail ----------
  function renderTrail() {
    if (view === "map" || trail.length < 2) { trailEl.innerHTML = ""; trailEl.hidden = true; return; }
    trailEl.hidden = false;
    trailEl.innerHTML = '<span class="muted">Path:</span> ' + trail.map(function (n, i) {
      return i === trail.length - 1 ? '<strong aria-current="true">' + esc(n.name) + "</strong>" : '<button type="button" class="glink" data-trail="' + i + '">' + esc(n.name) + "</button>";
    }).join(' <span class="muted" aria-hidden="true">&rsaquo;</span> ');
  }
  trailEl.addEventListener("click", function (ev) { var b = ev.target.closest("[data-trail]"); if (!b) return; var i = +b.dataset.trail; var n = trail[i]; trail = trail.slice(0, i); go(n); });

  // ---------- navigation ----------
  function go(n, opts) {
    if (!n) return;
    opts = opts || {};
    hideTip();
    if (view !== "ego") setView("ego", true);
    if (cur !== n) { cur = n; var i = trail.indexOf(n); if (i >= 0) trail = trail.slice(0, i); trail.push(n); if (trail.length > 7) trail = trail.slice(-7); }
    svg.call(zoom.transform, d3.zoomIdentity);
    drawEgo(); renderPanel(); renderTrail();
    if (!opts.noHash) try { history.replaceState(null, "", "#n=" + encodeURIComponent(n.id)); } catch (e) {}
  }

  // ---------- whole map ----------
  var mapNodes = [], mapEdges = [];
  function buildMap() {
    if (mapReady) return; mapReady = true;
    var deg = {};
    edges.forEach(function (e) { if (e.s.cat !== "ext" && e.t.cat !== "ext") { deg[e.s.id] = (deg[e.s.id] || 0) + 1; deg[e.t.id] = (deg[e.t.id] || 0) + 1; } });
    mapNodes = nodes.filter(function (n) { return n.cat !== "ext" && (deg[n.id] || 0) >= 2; }).map(function (n) { return { n: n, id: n.id, r: Math.min(16, 3.5 + Math.sqrt(deg[n.id]) * 1.9) }; });
    var mi = {}; mapNodes.forEach(function (m) { mi[m.id] = m; });
    mapEdges = edges.filter(function (e) { return mi[e.s.id] && mi[e.t.id]; }).map(function (e) { return { source: mi[e.s.id], target: mi[e.t.id], k: e.k }; });
    var sim = d3.forceSimulation(mapNodes).stop()
      .force("link", d3.forceLink(mapEdges).distance(function (l) { return 30 + l.source.r + l.target.r; }).strength(function (l) { return l.k === "own" ? 0.6 : 0.25; }))
      .force("charge", d3.forceManyBody().strength(function (m) { return -70 - m.r * 10; }).distanceMax(600))
      .force("collide", d3.forceCollide(function (m) { return m.r + 4; }))
      .force("x", d3.forceX(0).strength(0.06)).force("y", d3.forceY(0).strength(0.06));
    for (var i = 0; i < 320; i++) sim.tick();
    var adj = {}; mapEdges.forEach(function (e) { (adj[e.source.id] = adj[e.source.id] || {})[e.target.id] = 1; (adj[e.target.id] = adj[e.target.id] || {})[e.source.id] = 1; });
    var le = mapG.append("g").selectAll("line").data(mapEdges).join("line").attr("class", function (d) { return "gl gl-" + d.k; })
      .attr("x1", function (d) { return d.source.x; }).attr("y1", function (d) { return d.source.y; }).attr("x2", function (d) { return d.target.x; }).attr("y2", function (d) { return d.target.y; });
    var gn = mapG.append("g").selectAll("g").data(mapNodes).join("g").attr("class", function (d) { return "gn gc-" + d.n.cat; })
      .attr("transform", function (d) { return "translate(" + d.x + "," + d.y + ")"; }).attr("tabindex", 0).attr("role", "button")
      .attr("aria-label", function (d) { return d.n.name + ", " + d.n.deg + " links. Open its connections."; });
    gn.append("path").attr("d", function (d) { return shapePath(d.n.cat, d.r); });
    // labels for the biggest nodes, skipping collisions
    var placed = [], byDeg = mapNodes.slice().sort(function (a, b) { return b.r - a.r; });
    byDeg.forEach(function (d, rank) {
      var w = d.n.name.length * 6.2, x = d.x + d.r + 4, y = d.y, bx = [x, y - 8, x + w, y + 8];
      for (var j = 0; j < placed.length; j++) { var p = placed[j]; if (bx[0] < p[2] && bx[2] > p[0] && bx[1] < p[3] && bx[3] > p[1]) return; }
      if (rank >= 14) for (var k = 0; k < mapNodes.length; k++) { var m = mapNodes[k]; if (m !== d && m.x + m.r > bx[0] && m.x - m.r < bx[2] && m.y + m.r > bx[1] && m.y - m.r < bx[3]) return; }
      placed.push(bx); d.lab = true;
    });
    var lt = mapG.append("g").attr("class", "glabels").selectAll("text").data(mapNodes.filter(function (d) { return d.lab; })).join("text")
      .attr("x", function (d) { return d.x + d.r + 4; }).attr("y", function (d) { return d.y; }).attr("dy", "0.34em").text(function (d) { return d.n.name; });
    function on(d, v) {
      mapG.classed("has-hl", v);
      gn.classed("is-hl", function (m) { return v && (m === d || (adj[d.id] && adj[d.id][m.id])); });
      le.classed("is-hl", function (e) { return v && (e.source === d || e.target === d); });
      lt.classed("is-hl", function (m) { return v && (m === d || (adj[d.id] && adj[d.id][m.id])); });
    }
    gn.on("pointerenter focus", function (ev, d) { on(d, true); if (ev.clientX != null) showTip(ev, "<strong>" + esc(d.n.name) + "</strong><br>" + esc(d.n.type) + " &middot; " + d.n.deg + " links"); })
      .on("pointermove", function (ev) { showTip(ev, tip.innerHTML); })
      .on("pointerleave blur", function (ev, d) { on(d, false); hideTip(); })
      .on("click", function (ev, d) { go(d.n); })
      .on("keydown", function (ev, d) { if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); go(d.n); } });
  }
  function fitMap() {
    var x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
    mapNodes.forEach(function (m) { x0 = Math.min(x0, m.x - m.r); y0 = Math.min(y0, m.y - m.r); x1 = Math.max(x1 + 0, m.x + m.r + (m.lab ? m.n.name.length * 6.2 : 0)); y1 = Math.max(y1, m.y + m.r); });
    var k = Math.min(1.6, 0.94 * Math.min(W / (x1 - x0 + 20), H / (y1 - y0 + 20)));
    svg.call(zoom.transform, d3.zoomIdentity.translate(W / 2, H / 2).scale(k).translate(-(x0 + x1) / 2, -(y0 + y1) / 2));
  }
  function setView(v, quiet) {
    view = v;
    Array.prototype.forEach.call(app.querySelectorAll("[data-view]"), function (b) { b.setAttribute("aria-pressed", String(b.dataset.view === v)); });
    egoG.style("display", v === "ego" ? null : "none"); mapG.style("display", v === "map" ? null : "none");
    app.classList.toggle("is-map", v === "map");
    hideTip();
    if (v === "map") { buildMap(); fitMap(); renderPanel(); renderTrail(); try { history.replaceState(null, "", "#map"); } catch (e) {} }
    else if (!quiet) go(cur || byId["b:indeed"] || nodes[0]);
  }
  Array.prototype.forEach.call(app.querySelectorAll("[data-view]"), function (b) { b.addEventListener("click", function () { setView(b.dataset.view); }); });
  Array.prototype.forEach.call(app.querySelectorAll("[data-go]"), function (b) { b.addEventListener("click", function () { var n = byId[b.dataset.go]; if (n) { trail = []; go(n); stage.scrollIntoView({ block: "nearest", behavior: reduce ? "auto" : "smooth" }); } }); });

  // ---------- search ----------
  var hits = [], hi = -1;
  function renderSug() {
    if (!hits.length) { sug.hidden = true; q.setAttribute("aria-expanded", "false"); return; }
    sug.innerHTML = hits.map(function (n, i) { return '<li role="option" id="gsug' + i + '" data-id="' + esc(n.id) + '"' + (i === hi ? ' aria-selected="true"' : "") + '><span class="gk-sw gk-' + n.cat + '" aria-hidden="true"></span>' + esc(n.name) + ' <span class="muted small">' + esc(n.type) + "</span></li>"; }).join("");
    sug.hidden = false; q.setAttribute("aria-expanded", "true");
    if (hi >= 0) q.setAttribute("aria-activedescendant", "gsug" + hi); else q.removeAttribute("aria-activedescendant");
  }
  q.addEventListener("input", function () {
    var s = q.value.trim().toLowerCase(); hi = -1;
    if (!s) { hits = []; renderSug(); return; }
    hits = nodes.filter(function (n) { return n.lname.indexOf(s) >= 0; })
      .sort(function (a, b) { return (b.lname.indexOf(s) === 0) - (a.lname.indexOf(s) === 0) || b.deg - a.deg; }).slice(0, 8);
    renderSug();
  });
  function pick(n) { if (!n) return; q.value = ""; hits = []; renderSug(); trail = []; go(n); }
  q.addEventListener("keydown", function (ev) {
    if (ev.key === "ArrowDown") { ev.preventDefault(); hi = Math.min(hits.length - 1, hi + 1); renderSug(); }
    else if (ev.key === "ArrowUp") { ev.preventDefault(); hi = Math.max(-1, hi - 1); renderSug(); }
    else if (ev.key === "Enter") { ev.preventDefault(); pick(hits[hi >= 0 ? hi : 0]); }
    else if (ev.key === "Escape") { hits = []; renderSug(); }
  });
  sug.addEventListener("pointerdown", function (ev) { var li = ev.target.closest("li"); if (li) { ev.preventDefault(); pick(byId[li.dataset.id]); } });
  q.addEventListener("blur", function () { setTimeout(function () { hits = []; renderSug(); }, 120); });

  // ---------- resize ----------
  var rz = 0;
  function onResize() {
    if (rz) return;
    rz = requestAnimationFrame(function () {
      rz = 0; var w = W, h = H; measure();
      if (w === W && h === H) return;
      if (view === "ego") { var d = DUR; DUR = 0; drawEgo(); DUR = d; } else if (mapReady) fitMap();
    });
  }

  // ---------- data ----------
  fetch("data.json").then(function (r) { return r.json(); }).then(function (data) {
    nodes = data.nodes; nodes.forEach(function (n) { n.links = []; n.lname = n.name.toLowerCase(); byId[n.id] = n; });
    edges = data.edges.filter(function (e) { return byId[e.s] && byId[e.t]; }).map(function (e) {
      var o = { s: byId[e.s], t: byId[e.t], k: e.k, src: e.src, q: e.q, l: e.l }; o.s.links.push(o); o.t.links.push(o); return o;
    });
    app.classList.add("is-ready");
    measure();
    if (window.ResizeObserver) new ResizeObserver(onResize).observe(stage); else window.addEventListener("resize", onResize);
    function fromHash() {
      if (location.hash === "#map") { setView("map"); return; }
      var m = /#n=([^&]+)/.exec(location.hash), n = m && byId[decodeURIComponent(m[1])];
      if (n && n !== cur) { trail = []; go(n, { noHash: true }); } else if (!cur) go(byId["b:indeed"] || nodes[0], { noHash: true });
    }
    fromHash(); window.addEventListener("hashchange", fromHash);
  }).catch(function () { panel.innerHTML = '<p>The graph data could not be loaded. The lists below show the same connections.</p>'; });
})();
