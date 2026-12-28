/* SIFT Desk view. Static, no dependencies. Reads window.DESK_VIEW (real paper-test records). Paper only. */
(function () {
  "use strict";
  var D = window.DESK_VIEW;
  if (!D || !D.strategies || !D.strategies.length) {
    var m = document.getElementById("dv-chart");
    if (m) m.innerHTML = '<p class="dv-empty"><b>Desk data is unavailable right now.</b> Try again after the next update.</p>';
    return;
  }
  var SVGNS = "http://www.w3.org/2000/svg";
  var MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  var MINUS = "\u2212";
  var $ = function (s, r) { return (r || document).querySelector(s); };
  function esc(s) { return String(s == null ? "" : s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }
  function sign(v) { return v > 0.004 ? "+" : v < -0.004 ? MINUS : ""; }
  function cls(v) { return v > 0.004 ? "dv-up" : v < -0.004 ? "dv-down" : "dv-flat"; }
  function pct(v, d) { return v == null ? "n/a" : sign(v) + Math.abs(v).toFixed(d == null ? 2 : d) + "%"; }
  function money(v, d) { d = d == null ? 2 : d; return "$" + Number(v).toLocaleString("en-US", { minimumFractionDigits: d, maximumFractionDigits: d }); }
  function smoney(v) { return sign(v) + money(Math.abs(v)); }
  function qty(v) { var a = Math.abs(v); return a >= 1000 ? Math.round(v).toLocaleString("en-US") : a >= 10 ? v.toFixed(2) : v.toFixed(4).replace(/0+$/, "").replace(/\.$/, ""); }
  function price(v) { return v >= 1000 ? money(v, 2) : v >= 1 ? money(v, 2) : "$" + v.toPrecision(3); }
  function dlabel(d) { var p = d.split("-"); return MON[+p[1] - 1] + " " + (+p[2]); }
  function dshort(d) { var p = d.split("-"); return p[1] + "/" + p[2]; }
  function dnum(d) { var p = d.split("-"); return Date.UTC(+p[0], +p[1] - 1, +p[2]) / 86400000; }
  function svgEl(name, attrs, parent) { var e = document.createElementNS(SVGNS, name); for (var k in attrs) e.setAttribute(k, attrs[k]); if (parent) parent.appendChild(e); return e; }

  var S = D.strategies;
  var byN = {}; S.forEach(function (s) { byN[s.n] = s; });
  var state = { sel: S[0].n, allFills: false, allEngine: false, cursor: null };
  var vp = function () { return window.matchMedia("(min-width: 760px)").matches; };

  function badgeFor(s) { if (s.status === "none") return '<span class="dv-badge" title="In cash and has never traded, so there is nothing to judge yet">No trades yet</span>'; return s.status === "eligible" ? '<span class="dv-badge ok" title="Forward max drawdown is inside SIFT\'s 10% limit so far">Eligible</span>' : '<span class="dv-badge warn" title="Forward max drawdown has broken SIFT\'s 10% limit">Research-only</span>'; }
  function stateBadge(s) {
    if (s.ended) return '<span class="dv-badge">Ended</span>';
    if (s.status === "none") return "";
    if (s.ledger) return s.ledger.open.length ? '<span class="dv-badge">Invested</span>' : '<span class="dv-badge">In cash</span>';
    return /cash|flat/i.test(s.changeLabel || "") ? '<span class="dv-badge">In cash</span>' : "";
  }

  /* ---------- hero, ticker, chips ---------- */
  function renderHero() {
    $("#dv-pills").innerHTML = '<span class="dv-pill is-paper"><i></i>Paper trading, simulated</span>' +
      '<span class="dv-pill"><i></i>Stocks ' + esc(D.regime.stock.replace("_", "-")) + '</span><span class="dv-pill"><i></i>Crypto ' + esc(D.regime.crypto.replace("_", "-")) + "</span>";
    $("#dv-asof").textContent = "As of: stock marks " + dlabel(D.regime.stockDate) + " close · crypto marks " + dlabel(D.regime.cryptoDate) + " · updated " + D.lastUpdatedET;
  }
  function spark(vals, w, h, color, base) {
    var mn = Math.min.apply(null, vals), mx = Math.max.apply(null, vals);
    if (base != null) { mn = Math.min(mn, base); mx = Math.max(mx, base); }
    var flat = mx - mn < 1e-9; if (flat) { mn -= 1; mx += 1; }
    var pts = vals.map(function (v, i) { return (i / (vals.length - 1)) * (w - 2) + 1 + "," + (h - 2 - ((v - mn) / (mx - mn)) * (h - 4)).toFixed(1); }).join(" ");
    var last = pts.split(" ").pop().split(",");
    var by = base != null ? (h - 2 - ((base - mn) / (mx - mn)) * (h - 4)).toFixed(1) : null;
    return '<svg width="' + w + '" height="' + h + '" viewBox="0 0 ' + w + " " + h + '" aria-hidden="true">' +
      (by != null ? '<line x1="0" x2="' + w + '" y1="' + by + '" y2="' + by + '" stroke="#dde3eb" stroke-dasharray="2 2"/>' : "") +
      '<polyline fill="none" stroke="' + color + '" stroke-width="1.4" stroke-linejoin="round" stroke-linecap="round" points="' + pts + '"/>' +
      '<circle cx="' + last[0] + '" cy="' + last[1] + '" r="1.8" fill="' + color + '"/></svg>';
  }
  var GREEN = "#067647", RED = "#c0162c", GREY = "#8a98a8";
  function renderTicker() {
    var one = D.ticker.map(function (t) {
      var c = t.chg > 0 ? GREEN : t.chg < 0 ? RED : GREY;
      return '<span class="dv-tk"><b>' + esc(t.sym) + '</b><small>' + esc(t.d ? new Date(t.d+"T00:00:00Z").toLocaleDateString("en-US",{month:"short",day:"numeric",timeZone:"UTC"}) : "Date unavailable") + '</small><span class="px">' + esc(t.px >= 1 ? t.px.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 }) : t.px.toPrecision(3)) + '</span><span class="' + cls(t.chg) + '">' + pct(t.chg) + "</span>" + spark(t.spark, 38, 14, c) + "</span>";
    }).join("");
    $("#dv-ticker").innerHTML = '<div class="dv-tk-label">Closes<span>daily</span></div><div class="dv-tk-win"><div class="dv-tk-track">' + one + one + "</div></div>";
  }
  function renderChips() {
    $("#dv-chips").innerHTML = S.map(function (s) {
      return '<button type="button" class="dv-chip" data-n="' + s.n + '" aria-pressed="' + (s.n === state.sel) + '"><span class="nm"><span class="rk">' + s.rank + "</span>" + esc(s.display) + '</span><span class="rt ' + cls(s.ret) + '">' + pct(s.ret) + "</span></button>";
    }).join("");
  }

  /* ---------- chart ---------- */
  function niceTicks(mn, mx, n) {
    var span = mx - mn, raw = span / n, mag = Math.pow(10, Math.floor(Math.log10(raw))), f = raw / mag;
    var step = (f < 1.5 ? 1 : f < 3 ? 2 : f < 7 ? 5 : 10) * mag, out = [];
    for (var v = Math.ceil(mn / step) * step; v <= mx + 1e-9; v += step) out.push(v);
    return out;
  }
  function pointsFor(s) {
    var seen = {}, k = 0;
    return s.series.map(function (p, i) { var t = dnum(p.d); seen[p.d] = (seen[p.d] == null ? 0 : seen[p.d] + 1); return { i: i, t: t + seen[p.d] * 0.02, d: p.d, e: p.e, b: p.b, dd: s.dd[i], bdd: s.bdd ? s.bdd[i] : null }; });
  }
  function groupEvents(s) {
    var out = [], rebal = {};
    if (!s.ledger) return { ev: out, rebal: rebal };
    var m = {};
    s.ledger.fills.forEach(function (f) {
      if (f.act === "open" || f.act === "close") {
        var key = f.d + "|" + f.act; (m[key] = m[key] || { d: f.d, act: f.act, syms: [] }).syms.push(f.s);
      } else rebal[f.d] = 1;
    });
    Object.keys(m).forEach(function (k) { out.push(m[k]); });
    out.sort(function (a, b) { return a.d < b.d ? -1 : a.d > b.d ? 1 : 0; });
    return { ev: out, rebal: rebal };
  }

  var chartCtx = null;
  function drawCharts(s) {
    var box = $("#dv-cbox"); if (!box) return;
    var W = Math.max(280, Math.round(box.getBoundingClientRect().width));
    var desk = W > 560;
    var H = desk ? 290 : 224, HD = 74;
    var m = { l: 50, r: 12, t: 12, b: 22 };
    var P = pointsFor(s);
    var t0 = P[0].t, t1 = P[P.length - 1].t; if (t1 === t0) t1 = t0 + 1;
    var xs = function (t) { return m.l + ((t - t0) / (t1 - t0)) * (W - m.l - m.r); };
    var vals = []; P.forEach(function (p) { vals.push(p.e); if (p.b != null) vals.push(p.b); }); vals.push(D.capital);
    var mn = Math.min.apply(null, vals), mx = Math.max.apply(null, vals), pad = (mx - mn) * 0.08 || 50; mn -= pad; mx += pad;
    var ys = function (v) { return m.t + (1 - (v - mn) / (mx - mn)) * (H - m.t - m.b); };
    box.innerHTML = "";
    var svg = svgEl("svg", { viewBox: "0 0 " + W + " " + H, height: H, role: "img", "aria-label": "Equity curve of " + s.display + " against " + s.benchName }, box);
    // grid + y labels
    niceTicks(mn, mx, desk ? 5 : 4).forEach(function (v) {
      var y = ys(v);
      svgEl("line", { x1: m.l, x2: W - m.r, y1: y, y2: y, stroke: "#e7ebf1", "stroke-width": 1 }, svg);
      var t = svgEl("text", { x: m.l - 6, y: y + 3, "text-anchor": "end", "font-size": 10, fill: "#8a98a8" }, svg); t.textContent = "$" + Math.round(v).toLocaleString("en-US");
    });
    // $10,000 start line
    var yb = ys(D.capital);
    svgEl("line", { x1: m.l, x2: W - m.r, y1: yb, y2: yb, stroke: "#5c6f88", "stroke-width": 1, "stroke-dasharray": "2 3" }, svg);
    var bl = svgEl("text", { x: W - m.r, y: yb - 4, "text-anchor": "end", "font-size": 9, fill: "#5c6f88" }, svg); bl.textContent = "start $10,000";
    // x labels
    var xl = [P[0], P[Math.floor((P.length - 1) / 2)], P[P.length - 1]];
    xl.forEach(function (p, i) { var t = svgEl("text", { x: xs(p.t), y: H - 6, "text-anchor": i === 0 ? "start" : i === 2 ? "end" : "middle", "font-size": 10, fill: "#8a98a8" }, svg); t.textContent = dlabel(p.d); });
    // area + lines
    var line = P.map(function (p, i) { return (i ? "L" : "M") + xs(p.t).toFixed(1) + " " + ys(p.e).toFixed(1); }).join(" ");
    var defs = svgEl("defs", {}, svg);
    var g = svgEl("linearGradient", { id: "dvg", x1: 0, x2: 0, y1: 0, y2: 1 }, defs);
    svgEl("stop", { offset: "0", "stop-color": "#121820", "stop-opacity": "0.10" }, g); svgEl("stop", { offset: "1", "stop-color": "#121820", "stop-opacity": "0.0" }, g);
    svgEl("path", { d: line + " L" + xs(P[P.length - 1].t).toFixed(1) + " " + (H - m.b) + " L" + xs(P[0].t).toFixed(1) + " " + (H - m.b) + " Z", fill: "url(#dvg)" }, svg);
    var bp = P.filter(function (p) { return p.b != null; });
    if (bp.length > 1) svgEl("path", { d: bp.map(function (p, i) { return (i ? "L" : "M") + xs(p.t).toFixed(1) + " " + ys(p.b).toFixed(1); }).join(" "), fill: "none", stroke: "#1a4f8c", "stroke-width": 1.6, "stroke-dasharray": "5 3", "stroke-linejoin": "round" }, svg);
    svgEl("path", { d: line, fill: "none", stroke: "#121820", "stroke-width": 2.1, "stroke-linejoin": "round", "stroke-linecap": "round" }, svg);
    var lp = P[P.length - 1]; svgEl("circle", { cx: xs(lp.t), cy: ys(lp.e), r: 3.2, fill: "#121820", stroke: "#fff", "stroke-width": 1.5 }, svg);
    // markers
    var G = groupEvents(s);
    var yAt = {}; P.forEach(function (p) { yAt[p.d] = p; });
    var xAt = function (d) { var p = yAt[d]; if (!p) { var best = null; P.forEach(function (q) { if (q.d <= d) best = q; }); p = best || P[0]; } return p; };
    Object.keys(G.rebal).forEach(function (d) { var p = xAt(d); svgEl("line", { x1: xs(p.t), x2: xs(p.t), y1: H - m.b - 7, y2: H - m.b, stroke: "#8a98a8", "stroke-width": 1 }, svg); });
    var boxes = [];
    var overlaps = function (b) { return boxes.some(function (o) { return !(b.x2 < o.x1 || b.x1 > o.x2 || b.y2 < o.y1 || b.y1 > o.y2); }); };
    G.ev.forEach(function (e) {
      var p = xAt(e.d), x = xs(p.t), y = ys(p.e), buy = e.act === "open";
      var ty = buy ? y + 9 : y - 9;
      var pts = buy ? [[x, ty - 5], [x - 4.5, ty + 3], [x + 4.5, ty + 3]] : [[x, ty + 5], [x - 4.5, ty - 3], [x + 4.5, ty - 3]];
      svgEl("polygon", { points: pts.map(function (q) { return q.join(","); }).join(" "), fill: buy ? "#067647" : "#c0162c", stroke: "#fff", "stroke-width": 1 }, svg);
      boxes.push({ x1: x - 5, x2: x + 5, y1: ty - 6, y2: ty + 6 });
    });
    // labels for most recent events that fit
    var maxLabels = desk ? 6 : 4, placed = 0;
    for (var i = G.ev.length - 1; i >= 0 && placed < maxLabels; i--) {
      var e = G.ev[i], p = xAt(e.d), x = xs(p.t), y = ys(p.e), buy = e.act === "open";
      var txt = (buy ? "BUY " : "SELL ") + (e.syms.length === 1 ? e.syms[0] : "\u00d7" + e.syms.length);
      var w = txt.length * 5.9 + 10, h = 14;
      var lx = Math.min(Math.max(x - w / 2, m.l + 2), W - m.r - w), ly = buy ? y + 19 : y - 19 - h;
      if (ly < 2 || ly + h > H - m.b - 8) continue;
      var bx = { x1: lx - 1, x2: lx + w + 1, y1: ly - 1, y2: ly + h + 1 };
      if (overlaps(bx)) continue; boxes.push(bx); placed++;
      svgEl("rect", { x: lx, y: ly, width: w, height: h, rx: 3, fill: "#fff", "fill-opacity": 0.95, stroke: buy ? "#067647" : "#c0162c", "stroke-width": 1 }, svg);
      var tt = svgEl("text", { x: lx + w / 2, y: ly + 10, "text-anchor": "middle", "font-size": 9, "font-weight": 700, fill: buy ? "#067647" : "#c0162c" }, svg); tt.textContent = txt;
    }
    var cross = svgEl("g", { style: "display:none" }, svg);
    svgEl("line", { class: "cx", y1: m.t, y2: H - m.b, stroke: "#121820", "stroke-width": 1, "stroke-opacity": 0.55 }, cross);
    var dotE = svgEl("circle", { r: 4, fill: "#121820", stroke: "#fff", "stroke-width": 1.5 }, cross);
    var dotB = svgEl("circle", { r: 3.5, fill: "#fff", stroke: "#1a4f8c", "stroke-width": 2 }, cross);

    // drawdown strip
    var dmin = Math.min.apply(null, P.map(function (p) { return p.dd; }).concat(P.map(function (p) { return p.bdd == null ? 0 : p.bdd; })));
    var dlo = Math.min(-13, Math.floor(dmin * 1.12));
    var HD2 = HD, mt = 6, mb = 4;
    var yd = function (v) { return mt + (v / dlo) * (HD2 - mt - mb); };
    var dsvg = svgEl("svg", { viewBox: "0 0 " + W + " " + HD2, height: HD2, role: "img", "aria-label": "Drawdown from peak with the 10% limit" }, box);
    svgEl("line", { x1: m.l, x2: W - m.r, y1: yd(0), y2: yd(0), stroke: "#5c6f88", "stroke-width": 1 }, dsvg);
    var t0l = svgEl("text", { x: m.l - 6, y: yd(0) + 3, "text-anchor": "end", "font-size": 10, fill: "#8a98a8" }, dsvg); t0l.textContent = "0%";
    var ddPath = P.map(function (p, i) { return (i ? "L" : "M") + xs(p.t).toFixed(1) + " " + yd(p.dd).toFixed(1); }).join(" ");
    var area = ddPath + " L" + xs(P[P.length - 1].t).toFixed(1) + " " + yd(0) + " L" + xs(P[0].t).toFixed(1) + " " + yd(0) + " Z";
    var cp = svgEl("clipPath", { id: "dvclip" }, dsvg); svgEl("rect", { x: 0, y: yd(-10), width: W, height: HD2 - yd(-10) }, cp);
    svgEl("path", { d: area, fill: "#fdecee" }, dsvg);
    svgEl("path", { d: area, fill: "#f6b9c1", "clip-path": "url(#dvclip)" }, dsvg);
    var bdp = P.filter(function (p) { return p.bdd != null; });
    if (bdp.length > 1) svgEl("path", { d: bdp.map(function (p, i) { return (i ? "L" : "M") + xs(p.t).toFixed(1) + " " + yd(p.bdd).toFixed(1); }).join(" "), fill: "none", stroke: "#1a4f8c", "stroke-width": 1.2, "stroke-dasharray": "4 3" }, dsvg);
    svgEl("path", { d: ddPath, fill: "none", stroke: "#c0162c", "stroke-width": 1.5, "stroke-linejoin": "round" }, dsvg);
    svgEl("line", { x1: m.l, x2: W - m.r, y1: yd(-10), y2: yd(-10), stroke: "#8a5a00", "stroke-width": 1.2, "stroke-dasharray": "5 3" }, dsvg);
    var ll = svgEl("text", { x: m.l - 6, y: yd(-10) + 3, "text-anchor": "end", "font-size": 10, fill: "#8a5a00", "font-weight": 700 }, dsvg); ll.textContent = MINUS + "10%";
    var lt = svgEl("text", { x: W - m.r, y: yd(-10) - 4, "text-anchor": "end", "font-size": 9, fill: "#8a5a00", "font-weight": 700, stroke: "#fff", "stroke-width": 3, "paint-order": "stroke" }, dsvg); lt.textContent = "10% LIMIT";
    var trough = P.reduce(function (a, p) { return p.dd < a.dd ? p : a; }, P[0]);
    if (trough.dd < -0.5) {
      var tx = xs(trough.t), tl = svgEl("text", { x: Math.min(Math.max(tx, m.l + 28), W - m.r - 28), y: Math.min(yd(trough.dd) + 12, HD2 - 1), "text-anchor": "middle", "font-size": 9, "font-weight": 700, fill: "#c0162c", stroke: "#fff", "stroke-width": 3, "paint-order": "stroke" }, dsvg);
      tl.textContent = "max " + pct(trough.dd, 1).replace("-", MINUS);
      svgEl("circle", { cx: tx, cy: yd(trough.dd), r: 2.5, fill: "#c0162c" }, dsvg);
    }
    var cross2 = svgEl("line", { y1: 0, y2: HD2, stroke: "#121820", "stroke-width": 1, "stroke-opacity": 0.55, style: "display:none" }, dsvg);

    chartCtx = { P: P, xs: xs, ys: ys, cross: cross, dotE: dotE, dotB: dotB, cross2: cross2, W: W, m: m, events: G.ev, s: s, svg: svg };
    setCursor(state.cursor == null || state.cursor >= P.length ? null : state.cursor);
  }

  function fillsOn(s, d) { return s.ledger ? s.ledger.fills.filter(function (f) { return f.d === d; }) : []; }
  function setCursor(i) {
    var c = chartCtx; if (!c) return;
    state.cursor = i;
    var idx = i == null ? c.P.length - 1 : i, p = c.P[idx], s = c.s;
    if (i == null) { c.cross.style.display = "none"; c.cross2.style.display = "none"; }
    else {
      var x = c.xs(p.t);
      c.cross.style.display = ""; c.cross2.style.display = "";
      c.cross.querySelector(".cx").setAttribute("x1", x); c.cross.querySelector(".cx").setAttribute("x2", x);
      c.dotE.setAttribute("cx", x); c.dotE.setAttribute("cy", c.ys(p.e));
      if (p.b != null) { c.dotB.style.display = ""; c.dotB.setAttribute("cx", x); c.dotB.setAttribute("cy", c.ys(p.b)); } else c.dotB.style.display = "none";
      c.cross2.setAttribute("x1", x); c.cross2.setAttribute("x2", x);
    }
    var re = (p.e / D.capital - 1) * 100, rb = p.b != null ? (p.b / D.capital - 1) * 100 : null;
    var f = fillsOn(s, p.d), ftxt = "";
    if (f.length) {
      var grp = {}; f.forEach(function (q) { var k = q.side + " " + q.s; grp[k] = (grp[k] || 0) + 1; });
      ftxt = f.length + " fill" + (f.length > 1 ? "s" : "") + ": " + Object.keys(grp).slice(0, 7).join(", ") + (Object.keys(grp).length > 7 ? "…" : "");
    } else if (s.ledger) ftxt = "No fills this day"; else ftxt = "Fills not tracked for this strategy";
    $("#dv-readout").innerHTML = '<div class="r1"><span class="d">' + dlabel(p.d) + (i == null ? " (latest)" : "") + "</span>" +
      "<span>Strategy <b>" + money(p.e, 0) + '</b> <span class="' + cls(re) + '">' + pct(re) + "</span></span>" +
      (p.b != null ? "<span>" + esc(s.benchName.replace(" buy-and-hold", "")) + " <b>" + money(p.b, 0) + '</b> <span class="' + cls(rb) + '">' + pct(rb) + "</span></span>" : "") +
      "<span>Drawdown <b>" + pct(p.dd, 1) + "</b></span></div><div class=\"r2\">" + esc(ftxt) + "</div>";
  }
  function bindScrub() {
    var box = $("#dv-cbox"); if (!box) return;
    function at(e) {
      var c = chartCtx; if (!c) return;
      var r = box.getBoundingClientRect(), x = e.clientX - r.left;
      var best = 0, bd = 1e9; c.P.forEach(function (p, i) { var d = Math.abs(c.xs(p.t) - x); if (d < bd) { bd = d; best = i; } });
      setCursor(best);
    }
    box.addEventListener("pointermove", at);
    box.addEventListener("pointerdown", at);
    box.addEventListener("pointerleave", function (e) { if (e.pointerType === "mouse") setCursor(null); });
  }

  /* ---------- panels ---------- */
  function renderChart(s) {
    var L = s.ledger;
    var spread = s.benchRet != null ? s.ret - s.benchRet : null;
    var days = s.series.length ? s.daysLive : 0;
    var latest = s.series[s.series.length - 1];
    $("#dv-chart").innerHTML =
      '<div class="dv-ct"><div class="dv-ct-row"><div><h2 id="dv-chart-title">' + esc(s.display) + '</h2><p class="sub">' + esc(s.name) + " · " + esc(s.tagLabel) + '</p></div><div class="dv-badges">' + badgeFor(s) + stateBadge(s) + "</div></div>" +
      '<p class="sub" style="margin-top:.35rem">' + esc(s.plain || "") + "</p>" +
      '<dl class="dv-vs"><div><dt>Equity</dt><dd>' + money(latest.e) + "<small>" + dlabel(latest.d) + " mark · start $10,000</small></dd></div>" +
      '<div><dt>Return</dt><dd class="' + cls(s.ret) + '">' + pct(s.ret) + "<small>since " + dlabel(s.start) + " · " + days + "d live</small></dd></div>" +
      "<div><dt>vs " + esc(s.benchName.replace(" buy-and-hold", "")) + '</dt><dd class="' + cls(spread) + '">' + (spread == null ? "n/a" : sign(spread) + Math.abs(spread).toFixed(2) + " pts") + "<small>bench " + pct(s.benchRet) + "</small></dd></div></dl>" +
      '<div class="dv-readout" id="dv-readout" aria-live="polite"></div></div>' +
      '<div style="padding:0 var(--dv-pad)"><div class="dv-chartbox" id="dv-cbox"></div>' +
      '<div class="dv-legend"><span><i class="ln"></i>' + esc(s.display) + '</span><span><i class="bn"></i>' + esc(s.benchName) + '</span><span><i class="tu"></i>New position</span><span><i class="td"></i>Exit</span><span><i class="rb"></i>Rebalance</span></div>' +
      '<div class="dv-sublabel"><span>Drawdown from peak</span><span>Daily marks · paper</span></div></div><div style="height:.35rem"></div>';
  }
  // the drawdown svg lives inside #dv-cbox, so put the sublabel above it by moving it after the first svg
  function relocateSublabel() {
    var box = $("#dv-cbox"), sub = $("#dv-chart .dv-sublabel"); if (!box || !sub) return;
    var svgs = box.querySelectorAll("svg"); if (svgs.length > 1) box.insertBefore(sub, svgs[1]);
  }

  function tile(k, v, sub, extra, na) { return '<div class="dv-tile"><div class="k">' + k + '</div><div class="v' + (na ? " na" : "") + '">' + v + '</div><div class="s">' + sub + "</div>" + (extra || "") + "</div>"; }
  function renderTiles(s) {
    var L = s.ledger, h = "";
    // win rate
    if (L && L.closedTrips) h += tile("Win rate", L.winRate.toFixed(0) + "%", L.wins + " of " + L.closedTrips + " closed round trips");
    else h += tile("Win rate", L ? "none yet" : "not tracked", L ? "No closed round trips yet" : "No fill ledger published", "", true);
    // trades
    if (L) h += tile("Trades", String(L.fillCount), L.fillCount ? (L.fillCount - L.sellCount) + " buys · " + L.sellCount + " sells · " + L.openedCount + " new positions" : "No fills yet");
    else h += tile("Trades", "not tracked", "No fill ledger published", "", true);
    // profit factor
    if (L && L.closedTrips) h += tile("Profit factor", L.profitFactor == null ? "n/a" : L.profitFactor.toFixed(2), L.pfNote || ("n=" + L.closedTrips + " · win " + money(L.grossWin, 0) + " / loss " + money(L.grossLoss, 0)));
    else h += tile("Profit factor", L ? "none yet" : "not tracked", L ? "Needs a closed round trip" : "No fill ledger published", "", true);
    // max drawdown
    var dd = -s.maxDD, ratio = Math.min(1, dd / 10), g = dd > 10 ? "bad" : dd > 7 ? "warn" : "";
    h += tile("Max drawdown", pct(s.maxDD, 1), "of 10% limit · " + (dd > 10 ? "limit broken" : "inside limit") + (s.benchMaxDD != null ? " · bench " + pct(s.benchMaxDD, 1) : ""),
      '<div class="dv-gauge" role="img" aria-label="Drawdown ' + dd.toFixed(1) + ' percent of a 10 percent limit"><i class="' + g + '" style="width:' + (ratio * 100).toFixed(0) + '%"></i><u></u></div>');
    var note = "";
    if (L && L.closedTrips && L.closedTrips < 30) note = "Sample size: only " + L.closedTrips + " closed round trip" + (L.closedTrips > 1 ? "s" : "") + ", so win rate and profit factor are too few to judge. " + esc(L.closedBasis.charAt(0).toUpperCase() + L.closedBasis.slice(1)) + ".";
    else if (L && !L.closedTrips && L.fillCount) note = "Positions are still open: no round trip has closed yet.";
    $("#dv-tiles").innerHTML = h + (note ? '<p class="dv-tiles-note">' + note + "</p>" : "");
  }

  function renderPositions(s) {
    var L = s.ledger, el = $("#dv-positions");
    var meta = L ? L.open.length + " open" : "not tracked";
    var head = '<div class="dv-ph"><h2 id="dv-pos-title">Open positions</h2><span class="meta">' + meta + "</span></div>";
    if (!L) { el.innerHTML = head + '<p class="dv-empty"><b>Not tracked.</b> No fill ledger is published for this strategy yet.</p>'; return; }
    if (!L.open.length) { el.innerHTML = head + '<p class="dv-empty">' + (L.fillCount ? "<b>Flat.</b> No open positions; the account is in cash." : "<b>In cash.</b> No fills yet, so nothing is held.") + "</p>"; return; }
    var maxAbs = Math.max(5, Math.max.apply(null, L.open.map(function (o) { return o.upnlPct == null ? 0 : Math.abs(o.upnlPct); })));
    var rows = L.open.slice().sort(function (a, b) { return (b.value || b.cost) - (a.value || a.cost); }).map(function (o) {
      var has = o.mark != null;
      var bar = has ? '<div class="dv-dbar" title="Unrealized P&L %, scale ±' + maxAbs.toFixed(0) + '%"><i class="' + (o.upnlPct >= 0 ? "up" : "dn") + '" style="' + (o.upnlPct >= 0 ? "left:50%;width:" : "right:50%;width:") + (Math.min(50, Math.abs(o.upnlPct) / maxAbs * 50)).toFixed(1) + '%"></i></div>' : '<span class="dv-nomark">P&amp;L not tracked</span>';
      return '<div class="dv-prow"><div class="sym">' + esc(o.s) + '<span class="dv-badge long side-m">Long</span></div>' +
        '<div class="side"><span class="dv-badge long">Long</span></div><div class="q">' + qty(o.qty) + '</div><div class="a">' + price(o.avg) + '</div><div class="m">' + (has ? price(o.mark) : '<em class="dv-nomark">n/a</em>') + "</div>" +
        '<div class="pnl ' + (has ? cls(o.upnl) : "") + '">' + (has ? smoney(o.upnl) + "<small>" + pct(o.upnlPct, 1) + "</small>" : '<em class="dv-nomark">not tracked</em>') + "</div>" +
        '<div class="det">' + qty(o.qty) + " sh \u00b7 " + price(o.avg) + (has ? " \u2192 " + price(o.mark) : " \u2192 mark n/a") + "</div>" +
        '<div class="wt">' + (o.weight != null ? o.weight.toFixed(1) + "% of equity" : "") + '</div><div class="bar">' + bar + "</div></div>";
    }).join("");
    var tot = L.open.every(function (o) { return o.upnl != null; }) ? L.open.reduce(function (a, o) { return a + o.upnl; }, 0) : null;
    el.innerHTML = head + '<div class="dv-phead"><span>Symbol</span><span>Side</span><span>Qty</span><span>Avg cost</span><span>Mark</span><span>Unrealized P&amp;L</span><span>P&amp;L %</span></div>' + rows +
      '<div class="dv-ptotal"><span>Cash <b>' + (L.cash != null ? money(L.cash) : "n/a") + "</b></span><span>Positions <b>" + (L.positionsValue != null ? money(L.positionsValue) : "n/a") + "</b></span><span>Equity <b>" + money(L.equity) + "</b></span>" +
      (tot != null ? "<span>Unrealized <b class=\"" + cls(tot) + '">' + smoney(tot) + "</b></span>" : "") + (L.realized != null ? "<span>Realized <b class=\"" + cls(L.realized) + '">' + smoney(L.realized) + "</b></span>" : "") + "</div>";
  }

  function renderTrips(s) {
    var L = s.ledger, el = $("#dv-trips");
    var head = function (meta) { return '<div class="dv-ph"><h2 id="dv-trips-title">Closed round trips</h2><span class="meta">' + meta + "</span></div>"; };
    if (!L) { el.innerHTML = head("not tracked") + '<p class="dv-empty"><b>Not tracked.</b> No fill ledger is published for this strategy yet.</p>'; return; }
    if (!L.trips.length) { el.innerHTML = head("0 closed") + '<p class="dv-empty">' + (L.open.length ? "<b>Nothing closed yet.</b> Every position is still open." : "<b>No round trips yet.</b>") + "</p>"; return; }
    var rows = L.trips.map(function (t) {
      var days = Math.round(dnum(t.close) - dnum(t.open));
      return '<div class="dv-trow"><span class="s">' + esc(t.s) + '</span><span class="dt">' + dlabel(t.open) + " \u2192 " + dlabel(t.close) + " \u00b7 " + days + "d</span>" + '<span class="p ' + cls(t.pnl) + '">' + smoney(t.pnl) + "</span></div>";
    }).join("");
    var net = L.trips.reduce(function (a, t) { return a + t.pnl; }, 0);
    el.innerHTML = head(L.trips.length + " closed \u00b7 net " + smoney(net)) + '<div class="dv-tscroll">' + rows + '</div><p class="dv-tnote">A round trip runs from the first buy of a name to the sale that takes it back to zero. Partial resizes are in the fills tape. ' + esc(L.closedBasis.charAt(0).toUpperCase() + L.closedBasis.slice(1)) + ".</p>";
  }

  function whyTag(f) { return f.act === "open" ? '<span class="tag new">New</span>' : f.act === "close" ? '<span class="tag new">Exit</span>' : '<span class="tag rs">Resize</span>'; }
  function renderFills(s) {
    var L = s.ledger, el = $("#dv-fills");
    var head = function (meta) { return '<div class="dv-ph"><h2 id="dv-fills-title">Recent fills</h2><span class="meta">' + meta + "</span></div>"; };
    if (!L) { el.innerHTML = head("not tracked") + '<p class="dv-empty"><b>Not tracked.</b> No fill ledger is published for this strategy yet.</p>'; return; }
    if (!L.fills.length) { el.innerHTML = head("0 fills") + '<p class="dv-empty"><b>No fills yet.</b> The test is waiting for its first signal.</p>'; return; }
    var all = L.fills.slice().reverse(), shown = state.allFills ? all : all.slice(0, vp() ? 10 : 6);
    var rows = shown.map(function (f) {
      var buy = f.side === "BUY";
      return '<div class="dv-frow"><span class="date">' + dshort(f.d) + '</span><span class="side"><span class="dv-badge ' + (buy ? "side-buy" : "side-sell") + '">' + f.side + '</span></span><span class="sym">' + esc(f.s) + whyTag(f) + "</span>" +
        '<span class="amt">' + money(f.usd) + '</span><span class="det">' + qty(f.qty) + " @ " + price(f.px) + (f.why ? " · " + esc(f.why) : "") + '</span><span class="pl ' + (f.pnl != null ? cls(f.pnl) : "") + '">' + (f.pnl != null ? smoney(f.pnl) : "") + "</span></div>";
    }).join("");
    el.innerHTML = head(L.fillCount + " total · " + L.sellCount + " sells") + '<div class="' + (state.allFills ? "dv-fscroll" : "") + '">' + rows + "</div>" +
      (all.length > (vp() ? 10 : 6) ? '<button type="button" class="dv-more" id="dv-fmore">' + (state.allFills ? "Show latest " + (vp() ? 10 : 6) : "Show all " + all.length + " fills") + "</button>" : "");
    var b = $("#dv-fmore"); if (b) b.addEventListener("click", function () { state.allFills = !state.allFills; renderFills(s); });
  }

  function renderEngine() {
    var el = $("#dv-engine");
    var list = (!state.allEngine && !vp() ? S.slice(0, 8) : S);
    var rows = list.map(function (s) {
      var c = s.ret > 0.004 ? GREEN : s.ret < -0.004 ? RED : GREY;
      var sp = s.benchRet != null ? s.ret - s.benchRet : null;
      return '<button type="button" class="dv-erow" data-n="' + s.n + '" aria-pressed="' + (s.n === state.sel) + '"><span class="rk">' + s.rank + '</span><span class="nm">' + esc(s.display) + '</span><span class="sp">' + spark(s.series.map(function (p) { return p.e; }), 68, 22, c, D.capital) + "</span>" +
        '<span class="ret ' + cls(s.ret) + '">' + pct(s.ret) + "<small>" + (sp == null ? "" : sign(sp) + Math.abs(sp).toFixed(1) + " pts vs bench") + '</small></span><span class="bd">' + badgeFor(s) + stateBadge(s) + '<span class="dv-badge">' + s.daysLive + "d</span></span></button>";
    }).join("");
    el.innerHTML = '<div class="dv-ph"><h2 id="dv-engine-title">Strategy engine</h2><span class="meta">' + S.length + " paper tests</span></div><div class=\"dv-escroll\">" + rows + "</div>" +
      (!vp() && S.length > 8 ? '<button type="button" class="dv-more" id="dv-emore">' + (state.allEngine ? "Show top 8" : "Show all " + S.length + " strategies") + "</button>" : "") +
      '<p class="dv-enote"><b>Eligible</b> = has traded and its forward max drawdown is inside the 10% limit. <b>Research-only</b> = has traded and broke the limit. <b>No trades yet</b> = in cash, never traded. All tests are under 90 days old; none is proven. Ranked by forward return.</p>';
    var b = $("#dv-emore"); if (b) b.addEventListener("click", function () { state.allEngine = !state.allEngine; renderEngine(); });
  }

  /* ---------- wiring ---------- */
  function renderAll() {
    var s = byN[state.sel];
    renderChart(s); drawCharts(s); relocateSublabel(); bindScrub();
    renderTiles(s); renderPositions(s); renderTrips(s); renderFills(s); renderEngine();
    Array.prototype.forEach.call(document.querySelectorAll(".dv-chip"), function (c) { c.setAttribute("aria-pressed", String(+c.dataset.n === state.sel)); });
  }
  function select(n, fromChip) {
    state.sel = n; state.allFills = false; state.cursor = null; renderAll();
    var chip = $('.dv-chip[data-n="' + n + '"]'), box = $("#dv-chips");
    if (chip && box) box.scrollTo({ left: chip.offsetLeft - 12, behavior: fromChip ? "auto" : "smooth" });
  }
  document.addEventListener("click", function (e) {
    var t = e.target.closest ? e.target.closest("[data-n]") : null;
    if (t && (t.classList.contains("dv-chip") || t.classList.contains("dv-erow"))) select(+t.dataset.n, t.classList.contains("dv-chip"));
  });
  // Phone Menu button is handled once by site-chrome.js; a second toggle here cancelled it out.
  var rt; window.addEventListener("resize", function () { clearTimeout(rt); rt = setTimeout(function () { drawCharts(byN[state.sel]); relocateSublabel(); renderEngine(); }, 120); });

  var q = /[?&]s=(\d+)/.exec(location.search); if (q && byN[+q[1]]) state.sel = +q[1];
  if (/[?&]all=1/.test(location.search)) state.allEngine = true;
  renderHero(); renderTicker(); renderChips(); renderAll();
  window.__dvReady = true;
})();
