/* Paper Strategy Lab views: shared HTML for the homepage lab, the bots.html directory and the factsheet.
   Presentation only. Every figure comes from a SiftLab strategy model; missing values print "Not reported".
   Gains, losses and risk states carry a sign, a glyph and a word, so color is never the only cue. */
(function (global) {
  "use strict";

  var L = global.SiftLab;
  if (!L) return;

  var MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  var GLYPH = { up: "▲", down: "▼", zero: "＝", gain: "▲", loss: "▼", flat: "＝", neutral: "" };
  var EVENT_GLYPH = { closed: "", pending: "◷", sold: "↘", bought: "↗", fill: "•", waiting: "…" };

  function esc(s) {
    return String(s == null ? "" : s)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  }
  function isNum(v) { return typeof v === "number" && isFinite(v); }

  /* ---------- formatting ---------- */
  function pct(v, digits) {
    if (!isNum(v)) return "Not reported";
    digits = digits == null ? 2 : digits;
    var s = (Math.abs(v) * 100).toFixed(digits);
    if (Number(s) === 0) return (0).toFixed(digits) + "%";
    return (v > 0 ? "+" : "−") + s + "%";
  }
  function pctPlain(v, digits) {
    if (!isNum(v)) return "Not reported";
    var s = (Math.abs(v) * 100).toFixed(digits == null ? 2 : digits);
    return (v < 0 && Number(s) !== 0 ? "−" : "") + s + "%";
  }
  function pts(v) {
    if (!isNum(v)) return "Not reported";
    var s = Math.abs(v).toFixed(2);
    if (Number(s) === 0) return "0.00 pts";
    return (v > 0 ? "+" : "−") + s + " pts";
  }
  function money(v, digits) {
    if (!isNum(v)) return "Not reported";
    digits = digits == null ? 2 : digits;
    return "$" + Number(v).toLocaleString("en-US", { minimumFractionDigits: digits, maximumFractionDigits: digits });
  }
  function signedMoney(v) {
    if (!isNum(v)) return "Not reported";
    var s = Math.abs(v).toFixed(2);
    if (Number(s) === 0) return "$0.00";
    return (v > 0 ? "+" : "−") + "$" + Number(s).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  }
  function price(v) {
    if (!isNum(v)) return "Not reported";
    var d = Math.abs(v) >= 1000 ? 2 : Math.abs(v) >= 1 ? 2 : 4;
    return "$" + Number(v).toLocaleString("en-US", { minimumFractionDigits: d, maximumFractionDigits: d });
  }
  function qty(v) {
    if (!isNum(v)) return "Not reported";
    var d = Math.abs(v) >= 100 ? 2 : Math.abs(v) >= 1 ? 4 : 6;
    return Number(v).toLocaleString("en-US", { maximumFractionDigits: d });
  }
  function shortDay(day) {
    var m = /^(\d{4})-(\d{2})-(\d{2})/.exec(day || "");
    return m ? MONTHS[+m[2] - 1] + " " + (+m[3]) : (day || "Not reported");
  }
  function longDay(day) {
    var m = /^(\d{4})-(\d{2})-(\d{2})/.exec(day || "");
    return m ? MONTHS[+m[2] - 1] + " " + (+m[3]) + ", " + m[1] : (day || "Not reported");
  }
  function daysText(n) {
    if (n == null) return "Not reported";
    return n + (n === 1 ? " day" : " days");
  }
  function toneOf(v) { return !isNum(v) ? null : Math.abs(v) < 0.00005 ? "zero" : v > 0 ? "up" : "down"; }

  /* ---------- number states: value, genuine zero, unavailable, stale, not started ---------- */
  function valueHtml(v, fmt, o) {
    o = o || {};
    if (o.notStarted) return '<span class="lab-v is-notstarted"><span class="lab-glyph" aria-hidden="true">○</span> Not started</span>';
    if (!isNum(v)) return '<span class="lab-v is-na" title="The source does not record this value">Not reported</span>';
    var tone = o.tone || toneOf(v);
    var zero = tone === "zero";
    var word = zero ? "flat" : tone === "up" ? "up" : "down";
    return '<span class="lab-v is-' + tone + (o.stale ? " is-stale-val" : "") + '"' + (zero ? ' title="A recorded value of zero, not missing data"' : "") + ">" +
      '<span class="lab-glyph" aria-hidden="true">' + GLYPH[tone] + '</span>' + esc(fmt(v)) + '<span class="sr-only"> (' + word + ")</span></span>";
  }

  function chip(text, cls, title) {
    return '<span class="lab-chip ' + (cls || "") + '"' + (title ? ' title="' + esc(title) + '"' : "") + ">" + esc(text) + "</span>";
  }
  function familyChip(st) {
    if (st.source === "copy") return chip("Follow the Money copy bot", "is-copy");
    if (st.source === "lab") return chip("Crypto · candle replay", "is-crypto");
    return st.family === "stocks" ? chip("Stock / ETF", "is-stock") : chip("Crypto", "is-crypto");
  }

  function breachChips(st, ctx) {
    var out = "";
    if (st.breach.halted) out += chip("Halted · in cash", "is-halt", "The source records that this book halted.");
    else if (st.breach.forward) out += chip("⚠ Forward limit breached · still tracking", "is-breach", "Forward max drawdown is beyond the −10% desk limit. The book keeps marking unless a halt is recorded.");
    if (ctx === "backtest" && st.breach.historical) {
      out += chip(st.breach.forward || st.breach.halted ? "Historical breach" : "Historical breach only", "is-hist", "The historical backtest path went beyond −10%. This is not a forward result.");
    }
    return out;
  }

  function stageChip(st) {
    var cls = "is-stage-" + st.stage.key;
    return chip(st.stage.label, cls);
  }

  /* ---------- benchmark comparison chart (inline SVG, no external library) ---------- */
  var chartSeq = 0;
  function chartSvg(st, o) {
    o = o || {};
    var a = st.curve, b = st.benchCurve;
    if (!a || !b || a.length < 2 || b.length < 2) return "";
    var W = o.width || 300, H = o.height || 96, padL = 6, padR = 6, padT = 8, padB = 10;
    var all = a.concat(b).map(function (p) { return p.equity; }).concat([L.CAPITAL]);
    var lo = Math.min.apply(null, all), hi = Math.max.apply(null, all);
    var span = hi - lo || 1;
    lo -= span * 0.06; hi += span * 0.06; span = hi - lo;
    var t0 = Date.parse(a[0].date + "T00:00:00Z"), t1 = Date.parse(a[a.length - 1].date + "T00:00:00Z");
    var tspan = t1 - t0 || 1;
    function x(d) { return padL + ((Date.parse(String(d).slice(0, 10) + "T00:00:00Z") - t0) / tspan) * (W - padL - padR); }
    function y(v) { return padT + (1 - (v - lo) / span) * (H - padT - padB); }
    function line(pts) { return pts.map(function (p) { return x(p.date).toFixed(1) + "," + y(p.equity).toFixed(1); }).join(" "); }
    var last = a[a.length - 1], lastB = b[b.length - 1];
    var label = (o.label || "Strategy equity versus " + st.benchName) + " from " + shortDay(a[0].date) + " to " + shortDay(last.date) +
      ". Strategy ended at " + money(last.equity) + "; " + st.benchName + " ended at " + money(lastB.equity) + ". Both start at $10,000.";
    var id = "lc" + (++chartSeq);
    var interactive = o.interactive ? ' data-lab-chart="1" data-chart-key="' + esc(st.key) + '"' : "";
    var tip = o.interactive ? '<g class="lab-chart-guide" opacity="0" aria-hidden="true"><line class="lab-guide-x" x1="0" x2="0" y1="' + padT + '" y2="' + (H - padB) + '"/><circle class="lab-guide-s" r="4"/><circle class="lab-guide-b" r="3.5"/></g>' : "";
    return '<svg class="lab-chart' + (o.interactive ? " is-interactive" : "") + '" viewBox="0 0 ' + W + " " + H + '" role="img" aria-labelledby="' + id + '" preserveAspectRatio="xMidYMid meet"' + interactive + ">" +
      '<title id="' + id + '">' + esc(label) + "</title>" +
      '<line class="lab-base" x1="' + padL + '" x2="' + (W - padR) + '" y1="' + y(L.CAPITAL).toFixed(1) + '" y2="' + y(L.CAPITAL).toFixed(1) + '"/>' +
      '<polyline class="lab-line-b" points="' + line(b) + '" fill="none"/>' +
      '<polyline class="lab-line-s" points="' + line(a) + '" fill="none"/>' +
      '<circle class="lab-dot-s" cx="' + x(last.date).toFixed(1) + '" cy="' + y(last.equity).toFixed(1) + '" r="3"/>' +
      tip +
      '<rect class="lab-chart-hit" x="' + padL + '" y="' + padT + '" width="' + (W - padL - padR) + '" height="' + (H - padT - padB) + '" fill="transparent"/>' +
      "</svg>";
  }
  function chartBlock(st, o) {
    o = o || {};
    var svg = chartSvg(st, o);
    if (!svg) {
      var why = !st.curve || st.curve.length < 2 ? "Chart starts after the second mark." : "No benchmark path on the same dates, so no comparison chart is drawn.";
      if (st.notStarted) why = "Not started: no marks to chart.";
      return '<p class="lab-chart-na meta">' + esc(why) + "</p>";
    }
    var read = o.interactive ? '<p class="lab-chart-readout meta" data-chart-readout hidden></p>' : "";
    return '<figure class="lab-figure' + (o.interactive ? " is-interactive" : "") + '" data-chart-figure="' + esc(st.key) + '">' + svg + read +
      '<figcaption class="lab-legend"><span class="lg lg-s">Strategy</span><span class="lg lg-b">' + esc(st.benchName) + " (same dates)</span>" +
      "<span>Both start at $10,000 · " + esc(shortDay(st.curve[0].date)) + " to " + esc(shortDay(st.curve[st.curve.length - 1].date)) + "</span></figcaption></figure>";
  }

  function bindChartInteractions(root, strategiesByKey) {
    if (!root) return;
    root.querySelectorAll("svg.lab-chart.is-interactive").forEach(function (svg) {
      if (svg.dataset.bound === "1") return;
      svg.dataset.bound = "1";
      var key = svg.getAttribute("data-chart-key");
      var st = strategiesByKey[key];
      if (!st) return;
      var a = st.curve, b = st.benchCurve;
      var guide = svg.querySelector(".lab-chart-guide");
      var gx = svg.querySelector(".lab-guide-x");
      var gs = svg.querySelector(".lab-guide-s");
      var gb = svg.querySelector(".lab-guide-b");
      var figure = svg.closest(".lab-figure");
      var readout = figure && figure.querySelector("[data-chart-readout]");
      var vb = svg.viewBox.baseVal;
      var padL = 6, padR = 6;
      var t0 = Date.parse(a[0].date + "T00:00:00Z"), t1 = Date.parse(a[a.length - 1].date + "T00:00:00Z");
      var tspan = t1 - t0 || 1;
      function nearest(clientX) {
        var rect = svg.getBoundingClientRect();
        var xSvg = ((clientX - rect.left) / Math.max(rect.width, 1)) * vb.width;
        var ratio = Math.max(0, Math.min(1, (xSvg - padL) / Math.max(vb.width - padL - padR, 1)));
        var i = Math.round(ratio * (a.length - 1));
        return Math.max(0, Math.min(a.length - 1, i));
      }
      function paint(i) {
        var pa = a[i], pb = b[Math.min(i, b.length - 1)];
        var x = padL + (i / (a.length - 1)) * (vb.width - padL - padR);
        var all = a.concat(b).map(function (p) { return p.equity; }).concat([L.CAPITAL]);
        var lo = Math.min.apply(null, all), hi = Math.max.apply(null, all);
        var span = hi - lo || 1; lo -= span * 0.06; hi += span * 0.06; span = hi - lo;
        var padT = 8, padB = 10;
        function y(v) { return padT + (1 - (v - lo) / span) * (vb.height - padT - padB); }
        if (guide) guide.setAttribute("opacity", "1");
        if (gx) { gx.setAttribute("x1", x.toFixed(1)); gx.setAttribute("x2", x.toFixed(1)); }
        if (gs) { gs.setAttribute("cx", x.toFixed(1)); gs.setAttribute("cy", y(pa.equity).toFixed(1)); }
        if (gb) { gb.setAttribute("cx", x.toFixed(1)); gb.setAttribute("cy", y(pb.equity).toFixed(1)); }
        if (readout) {
          readout.hidden = false;
          readout.textContent = shortDay(pa.date) + " · Strategy " + money(pa.equity) + " · " + st.benchName + " " + money(pb.equity);
        }
      }
      function clear() {
        if (guide) guide.setAttribute("opacity", "0");
        if (readout) readout.hidden = true;
      }
      svg.addEventListener("pointermove", function (e) { paint(nearest(e.clientX)); });
      svg.addEventListener("pointerdown", function (e) {
        paint(nearest(e.clientX));
        svg.dataset.idx = String(nearest(e.clientX));
        /* Keep the readout after a finger tap; mouse still clears on leave. */
        if (e.pointerType === "touch") svg.dataset.touchHold = "1";
      });
      svg.addEventListener("pointerleave", function (e) {
        if (e.pointerType === "touch" || svg.dataset.touchHold === "1") return;
        clear();
      });
      svg.addEventListener("pointercancel", function () { svg.dataset.touchHold = ""; clear(); });
      svg.addEventListener("keydown", function (e) {
        if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
        e.preventDefault();
        var cur = Number(svg.dataset.idx || a.length - 1);
        cur = e.key === "ArrowLeft" ? Math.max(0, cur - 1) : Math.min(a.length - 1, cur + 1);
        svg.dataset.idx = String(cur);
        paint(cur);
      });
      if (!svg.hasAttribute("tabindex")) svg.setAttribute("tabindex", "0");
      void tspan;
    });
  }

  /* ---------- plain-language context for the numbers ---------- */
  function contextLine(st) {
    if (st.notStarted) return "";
    if (!isNum(st.ret)) return "Return not reported.";
    if (!isNum(st.benchRet)) return "No matching benchmark on the same dates, so no comparison is shown.";
    var inCash = st.position && st.position.kind === "cash";
    if (st.ret < -0.00005 && st.diffPts > 0.005) return "Still down, but ahead of a benchmark that fell more.";
    if (Math.abs(st.ret) < 0.00005 && inCash && st.benchRet < -0.00005) return "In cash and flat while the benchmark fell.";
    if (Math.abs(st.ret) < 0.00005 && inCash && st.benchRet > 0.00005) return "In cash and flat while the benchmark rose.";
    if (st.ret > 0.00005 && st.diffPts < -0.005) return "Up, but behind its benchmark.";
    if (st.ret > 0.00005 && st.diffPts > 0.005 && st.benchRet < 0) return "Up while the benchmark fell.";
    return "";
  }

  function positionHtml(st) {
    var p = st.position;
    var bits = ['<strong>' + esc(p.text) + "</strong>"];
    if (p.waiting) bits.push("waiting for a signal");
    var out = '<p class="lab-pos"><span class="lab-k">Position</span> ' + bits.join(" · ") + "</p>";
    if (p.pending) out += '<p class="lab-pos"><span class="lab-k lab-k-pending">Pending order</span> ' + esc(p.pending) + "</p>";
    if (st.signal) out += '<p class="lab-pos"><span class="lab-k lab-k-signal">Signal</span> ' + esc(st.signal) + "</p>";
    return out;
  }

  function closedText(st) {
    var c = st.closed;
    if (!c || c.count == null) return "Not reported";
    if (c.count === 0) return "0 closed";
    var bits = c.wins != null && c.losses != null ? " (" + c.wins + " gain" + (c.wins === 1 ? "" : "s") + ", " + c.losses + " loss" + (c.losses === 1 ? "" : "es") + ")" : "";
    return c.count + " closed" + bits;
  }

  function markHtml(st) {
    if (st.notStarted) return '<span class="lab-v is-notstarted"><span class="lab-glyph" aria-hidden="true">○</span> Not started</span>';
    if (!st.lastMarkDay) return '<span class="lab-v is-na">Not reported</span>';
    var out = '<span class="lab-mark' + (st.stale ? " is-stale" : "") + '"><time datetime="' + esc(st.lastMarkDay) + '">' + esc(longDay(st.lastMarkDay)) + "</time></span>";
    if (st.stale) out += " " + chip("Stale mark", "is-stale", "The newest mark is more than " + L.STALE_DAYS + " days behind the newest data on the site.");
    return out;
  }

  function metricsHtml(st) {
    var ns = st.notStarted;
    return '<dl class="lab-metrics">' +
      '<div class="lab-m"><dt>Forward return</dt><dd>' + valueHtml(st.ret, pct, { notStarted: ns, stale: st.stale }) + '<span class="lab-unit">% of the $10,000 book</span></dd></div>' +
      '<div class="lab-m"><dt>' + esc(st.benchName) + ", same dates</dt><dd>" + valueHtml(st.benchRet, pct, { notStarted: ns, stale: st.stale }) + '<span class="lab-unit">% over the same window</span></dd></div>' +
      '<div class="lab-m"><dt>Difference</dt><dd>' + valueHtml(st.diffPts, pts, { notStarted: ns, stale: st.stale }) + '<span class="lab-unit">percentage points vs ' + esc(st.benchName) + "</span></dd></div>" +
      "</dl>";
  }

  function factsHtml(st) {
    var ns = st.notStarted;
    return '<dl class="lab-facts">' +
      '<div><dt>Max forward drawdown</dt><dd>' + valueHtml(st.maxDd, pctPlain, { notStarted: ns, tone: isNum(st.maxDd) ? (st.maxDd < -0.00005 ? "down" : "zero") : null }) + " " + breachChips(st, "forward") + "</dd></div>" +
      "<div><dt>Days tracked</dt><dd>" + (ns ? "Not started" : esc(daysText(st.days))) + "</dd></div>" +
      "<div><dt>Closed trades</dt><dd>" + (ns ? "Not started" : esc(closedText(st))) + "</dd></div>" +
      "<div><dt>Latest mark</dt><dd>" + markHtml(st) + "</dd></div>" +
      "</dl>";
  }

  function histLine(st) {
    var h = st.hist;
    if (!h) return "";
    var dd = isNum(h.maxDd) ? "max drawdown " + pctPlain(h.maxDd) : "max drawdown not reported";
    var flag = (isNum(h.maxDd) && h.maxDd < L.DD_LIMIT) || h.over ? " " + chip("Historical breach" + (st.breach.forward ? "" : " only"), "is-hist") : "";
    return '<p class="lab-hist meta"><span class="lab-k">Historical backtest</span> ' + esc(dd) + flag + " — historical, not forward.</p>";
  }

  function ageLine(st) {
    if (st.notStarted) return '<p class="lab-age"><strong>Not started</strong></p>';
    var bits = ["<strong>" + esc(daysText(st.days)) + " tracked</strong>"];
    if (st.closed && st.closed.count != null) bits.push("<strong>" + esc(st.closed.count + (st.closed.count === 1 ? " closed trade" : " closed trades")) + "</strong>");
    if (st.early) bits.push("still collecting data");
    return '<p class="lab-age">' + bits.join(" · ") + "</p>";
  }

  /* ---------- strategy card ---------- */
  function cardHtml(st, o) {
    o = o || {};
    var cls = "lab-card" + (st.stale ? " is-stale" : "") + (st.notStarted ? " is-notstarted" : "") + (o.compact ? " is-compact" : "");
    var chips = familyChip(st);
    if (st.experiment) chips += " " + chip("New experiment", "is-new");
    if (st.viral) chips += " " + chip("Viral-prompt check · not a winner", "is-viral");
    chips += " " + stageChip(st);
    var links = '<a href="' + esc(st.href) + '">Open factsheet →</a>';
    if (st.ledger) links += ' <a href="' + esc(L.withParams(st.href, { view: "trades" })) + '">Trade log</a>';
    if (st.source === "copy") links += ' <a href="follow_money.html">Follow the Money</a>';
    return '<article class="' + cls + '" data-key="' + esc(st.key) + '" data-family="' + esc(st.family) + '">' +
      '<header class="lab-card-head"><h3><a href="' + esc(st.href) + '">' + esc(st.name) + '</a> <span class="strat-id">' + esc(st.id) + "</span></h3>" +
      '<div class="lab-chips">' + chips + "</div></header>" +
      '<p class="lab-rule">' + esc(st.rule) + "</p>" +
      ageLine(st) +
      positionHtml(st) +
      metricsHtml(st) +
      (contextLine(st) ? '<p class="lab-context">' + esc(contextLine(st)) + "</p>" : "") +
      '<details class="lab-more"' + (o.open ? " open" : "") + '><summary>Evidence and details</summary><div class="lab-more-body">' +
      chartBlock(st) +
      factsHtml(st) +
      '<p class="lab-stage meta"><strong>' + esc(st.stage.label) + ".</strong> " + esc(st.stage.note) + "</p>" +
      histLine(st) +
      '<p class="lab-links">' + links + "</p>" +
      "</div></details></article>";
  }

  function replayCardHtml(names) {
    var list = (names || []).map(function (n) {
      return '<a href="bots.html?lab=' + encodeURIComponent(n.name) + '&amp;pair=BTC-USD">' + esc(n.display) + "</a>";
    }).join(" · ");
    return '<article class="lab-card is-replay" data-family="crypto">' +
      '<header class="lab-card-head"><h3><a href="bots.html#crypto-paper-lab">BTC and ETH candle replay lab</a></h3><div class="lab-chips">' +
      chip("Crypto · candle replay", "is-crypto") + " " + chip("New experiment", "is-new") + " " + chip("Not a recorded ledger", "is-replay") + "</div></header>" +
      '<p class="lab-rule">Replays fixed spot rules over Coinbase daily candles, in your browser, with a 0.375% cost per fill. ' + (list ? "Rules: " + list + "." : "") + "</p>" +
      '<p class="lab-pos"><span class="lab-k">Evidence</span> <strong>Candle replay</strong> · no forward return is shown here because nothing is recorded</p>' +
      '<p class="lab-links"><a href="bots.html#crypto-paper-lab">Open the candle replay →</a></p></article>';
  }

  /* ---------- activity feed ---------- */
  function fillsTable(fills, entry) {
    var rows = fills.map(function (f) {
      var closing = entry && entry.closedFill === f;
      return "<tr><td>" + esc(longDay(f.day)) + "</td><td>" + esc(f.side === "buy" ? "Bought" : f.side === "sell" ? (closing ? "Sold (closes the position)" : "Sold") : (f.rawSide || "Fill")) +
        "</td><td>" + esc(f.symbol || "—") + '</td><td class="num-col">' + esc(price(f.price)) + '</td><td class="num-col">' + esc(qty(f.qty)) +
        '</td><td class="num-col">' + (f.fees == null ? '<span class="lab-v is-na">Not recorded</span>' : esc(money(f.fees))) + "</td></tr>";
    }).join("");
    return '<div class="lab-table-wrap" tabindex="0" role="region" aria-label="Recorded fills"><table class="lab-table"><thead><tr><th scope="col">Date</th><th scope="col">Action</th><th scope="col">Symbol</th><th scope="col" class="num-col">Price</th><th scope="col" class="num-col">Quantity</th><th scope="col" class="num-col">Fee</th></tr></thead><tbody>' + rows + "</tbody></table></div>";
  }

  function pnlExplain(entry) {
    var bits = ["Realized P&L = sell proceeds " + money(entry.proceeds) + " − buy cost " + money(entry.cost) + " − fees " + money(entry.fees) + " = " + signedMoney(entry.pnl) + "."];
    if (entry.basis === "recorded") bits = ["Realized P&L is the figure recorded on the sell row: " + signedMoney(entry.pnl) + "."];
    if (!entry.feesComplete) bits.push("At least one fee is not recorded, so fees are left out where missing.");
    return '<p class="meta">' + esc(bits.join(" ")) + "</p>";
  }

  function eventHtml(ev) {
    var tone = ev.tone || "neutral";
    var gl = ev.kind === "closed" ? GLYPH[tone] : (EVENT_GLYPH[ev.kind] || "");
    var what = ev.symbols.length ? ev.symbols.slice(0, 5).join(", ") + (ev.symbols.length > 5 ? " +" + (ev.symbols.length - 5) : "") : "";
    if (ev.kind === "fill" && ev.rawSides && ev.rawSides.length) what = ev.rawSides.join(", ") + (what ? " · " + what : "");
    var right = "";
    if (ev.kind === "closed") {
      right = '<span class="lab-ev-pnl tone-' + tone + '">' + esc(signedMoney(ev.pnl)) + (ev.pnlPct != null ? " (" + esc(pct(ev.pnlPct)) + ")" : "") + "</span>";
    } else if (ev.kind === "bought" || ev.kind === "sold" || ev.kind === "fill") {
      right = '<span class="lab-ev-note meta">' + (ev.source === "update-log" ? "Price and P&L not in the update log" : ev.fills + (ev.fills === 1 ? " fill" : " fills") + (ev.partial ? " · position stays open" : "")) + "</span>";
    }
    var body = "";
    if (ev.kind === "closed" && ev.fillRefs.length) {
      body = fillsTable(ev.fillRefs, { closedFill: ev.fillRefs[ev.fillRefs.length - 1] }) + (ev.pnl != null ? pnlExplainForEvent(ev) : "");
    } else if (ev.fillRefs && ev.fillRefs.length) {
      body = fillsTable(ev.fillRefs, null) + '<p class="meta">A fill by itself does not show a profit or loss. P&amp;L is only shown for a closed trade.</p>';
    } else if (ev.kind === "pending") {
      body = '<p class="meta">' + esc(ev.detail || "") + " Nothing has filled yet.</p>";
    } else if (ev.kind === "waiting") {
      body = '<p class="meta">' + esc(ev.detail || "") + " No order or signal is recorded.</p>";
    } else {
      body = '<p class="meta">Recorded in the desk daily update log: symbols and date only. Prices, fees and realized P&amp;L are not recorded there, so this is not shown as a closed trade.</p>';
    }
    var linkLabel = ev.source === "ledger" ? "Trade record →" : "Strategy factsheet →";
    return '<li class="lab-ev is-' + esc(ev.kind) + " tone-" + esc(tone) + '"><details><summary>' +
      '<span class="lab-ev-label"><span class="lab-glyph" aria-hidden="true">' + gl + "</span>" + esc(ev.label) + "</span>" +
      '<span class="lab-ev-main">' + (what ? "<strong>" + esc(what) + "</strong> · " : "") + esc(ev.stratName) + ' <span class="strat-id">' + esc(ev.stratId) + "</span></span>" +
      '<span class="lab-ev-date"><time datetime="' + esc(ev.day) + '">' + esc(shortDay(ev.day)) + "</time></span>" + right +
      '</summary><div class="lab-ev-body">' + body + '<p class="lab-links"><a href="' + esc(ev.href) + '">' + linkLabel + "</a></p></div></details></li>";
  }
  function pnlExplainForEvent(ev) {
    var f = ev.fillRefs;
    var cost = 0, proceeds = 0, fees = 0, feesOk = true, recorded = true, sells = 0, rec = 0;
    f.forEach(function (x) {
      if (x.side === "buy") cost += x.qty * x.price; else { proceeds += x.qty * x.price; sells += 1; if (x.pnl == null) recorded = false; else rec += x.pnl; }
      if (x.fees == null) feesOk = false; else fees += x.fees;
    });
    return pnlExplain({ proceeds: proceeds, cost: cost, fees: fees, pnl: ev.pnl, feesComplete: feesOk, basis: recorded && sells ? "recorded" : "fills" });
  }

  function feedHtml(events) {
    if (!events.length) return '<p class="meta lab-empty">No recorded paper activity yet. Each strategy shows its current state in “Strategies we’re testing”.</p>';
    return '<ol class="lab-feed">' + events.map(eventHtml).join("") + "</ol>";
  }

  /* Compact activity rows for the homepage dashboard (fills / queued / closed stay distinct). */
  function activityRowHtml(ev) {
    var tone = ev.tone || "neutral";
    var what = ev.symbols.length ? ev.symbols.slice(0, 3).join(", ") + (ev.symbols.length > 3 ? " +" + (ev.symbols.length - 3) : "") : "—";
    var pnl = "";
    if (ev.kind === "closed" && isNum(ev.pnl)) {
      pnl = '<span class="dash-act-pnl tone-' + tone + '">' + esc(signedMoney(ev.pnl)) + '<span class="sr-only"> (' + (tone === "up" ? "gain" : tone === "down" ? "loss" : "flat") + ")</span></span>";
    } else if (ev.kind === "closed") {
      pnl = '<span class="lab-v is-na">P&amp;L unavailable</span>';
    } else if (ev.kind === "pending") {
      pnl = '<span class="meta">Queued</span>';
    } else {
      pnl = '<span class="meta">' + (ev.source === "update-log" ? "No P&amp;L in log" : "Fill") + "</span>";
    }
    return '<li class="dash-act is-' + esc(ev.kind) + '">' +
      '<span class="dash-act-action">' + esc(ev.label) + "</span>" +
      '<span class="dash-act-sym"><strong>' + esc(what) + "</strong></span>" +
      '<span class="dash-act-strat">' + esc(ev.stratName) + "</span>" +
      '<span class="dash-act-date"><time datetime="' + esc(ev.day) + '">' + esc(shortDay(ev.day)) + "</time></span>" +
      pnl +
      '<a class="dash-act-link" href="' + esc(ev.href) + '">Details</a></li>';
  }
  function activityCompactHtml(events) {
    if (!events.length) return '<p class="meta lab-empty">No recorded paper activity yet.</p>';
    return '<ul class="dash-act-list" aria-label="Latest paper activity">' + events.map(activityRowHtml).join("") + "</ul>";
  }

  function statusText(st) {
    if (st.notStarted || st.planned) return "Not started";
    if (st.breach && st.breach.halted) return "Halted · in cash";
    if (st.breach && st.breach.forward) return "Drawdown breach";
    if (st.stale) return "Stale";
    if (st.early) return "Early";
    if (st.stage && st.stage.label) return st.stage.label;
    return st.status || "Forward paper";
  }

  function rowFlags(st) {
    var bits = [];
    if (st.stale) bits.push(chip("Stale", "is-stale"));
    if (st.early) bits.push(chip("Early", "is-stage-early"));
    if (st.breach && st.breach.halted) bits.push(chip("Halted", "is-halt"));
    else if (st.breach && st.breach.forward) bits.push(chip("DD breach", "is-breach"));
    return bits.length ? '<span class="dash-row-flags">' + bits.join(" ") + "</span>" : "";
  }

  function strategyRowHtml(st) {
    var ns = st.notStarted || st.planned;
    var benchLabel = st.benchName ? esc(st.benchName) : "Benchmark";
    return '<a class="dash-row" href="' + esc(st.href) + '" data-key="' + esc(st.key) + '" data-family="' + esc(st.family) + '" data-source="' + esc(st.source) + '">' +
      '<span class="dash-row-name"><strong>' + esc(st.name) + '</strong> <span class="strat-id">' + esc(st.id) + "</span>" +
      '<span class="dash-row-meta">' + familyChip(st) + " " + rowFlags(st) + "</span></span>" +
      '<span class="dash-row-ret" title="Forward paper return since this strategy’s own start">' +
        '<span class="dash-col-label">Forward</span>' + valueHtml(st.ret, pct, { notStarted: ns, stale: st.stale }) + "</span>" +
      '<span class="dash-row-bench" title="Same-period benchmark return">' +
        '<span class="dash-col-label">' + benchLabel + '</span>' + valueHtml(st.benchRet, pct, { notStarted: ns, stale: st.stale }) + "</span>" +
      '<span class="dash-row-dd" title="Max forward drawdown">' +
        '<span class="dash-col-label">Max DD</span>' + valueHtml(st.maxDd, pctPlain, { notStarted: ns, tone: isNum(st.maxDd) ? (st.maxDd < -0.00005 ? "down" : "zero") : null }) + "</span>" +
      '<span class="dash-row-days"><span class="dash-col-label">Days</span>' + (ns ? "—" : esc(daysText(st.days))) + "</span>" +
      '<span class="dash-row-status">' + esc(statusText(st)) + "</span></a>";
  }

  function strategyPreviewHtml(list, filter, n) {
    var picks = L.homeSelection(list, filter || "all", n || 5);
    if (!picks.length) return '<p class="meta lab-empty">No forward tests match this filter yet.</p>';
    return '<div class="dash-row-head" aria-hidden="true"><span>Strategy</span><span>Forward</span><span>Benchmark</span><span>Max DD</span><span>Days</span><span>Status</span></div>' +
      '<div class="dash-row-list" aria-label="Forward tests ordered by return">' + picks.map(strategyRowHtml).join("") + "</div>";
  }

  function dashMetricsHtml(st) {
    if (!st) {
      return '<div class="dash-metric"><dt>Paper return</dt><dd><span class="lab-v is-na">Unavailable</span></dd></div>' +
        '<div class="dash-metric"><dt>Benchmark</dt><dd><span class="lab-v is-na">Unavailable</span></dd></div>' +
        '<div class="dash-metric"><dt>Max drawdown</dt><dd><span class="lab-v is-na">Unavailable</span></dd></div>' +
        '<div class="dash-metric"><dt>Days tracked</dt><dd><span class="lab-v is-na">Unavailable</span></dd></div>';
    }
    var ns = st.notStarted;
    return '<div class="dash-metric"><dt>Paper return</dt><dd>' + valueHtml(st.ret, pct, { notStarted: ns, stale: st.stale }) + '<span class="lab-unit">since own start</span></dd></div>' +
      '<div class="dash-metric"><dt>' + esc(st.benchName) + '</dt><dd>' + valueHtml(st.benchRet, pct, { notStarted: ns, stale: st.stale }) + '<span class="lab-unit">same dates</span></dd></div>' +
      '<div class="dash-metric"><dt>Max drawdown</dt><dd>' + valueHtml(st.maxDd, pctPlain, { notStarted: ns, tone: isNum(st.maxDd) ? (st.maxDd < -0.00005 ? "down" : "zero") : null }) +
      (breachChips(st, "forward") || "") + '<span class="lab-unit">10% desk limit</span></dd></div>' +
      '<div class="dash-metric"><dt>Days tracked</dt><dd>' + (ns ? '<span class="lab-v is-notstarted">Not started</span>' : esc(daysText(st.days))) +
      (st.early ? ' <span class="early-flag">Too early to tell</span>' : "") + "</dd></div>";
  }

  function emptyChartState() {
    return '<div class="dash-chart-empty" role="status"><p><strong>No paired chart data yet.</strong></p><p class="meta">A comparison chart needs recorded marks for both the strategy and its benchmark on the same dates. Open the strategy directory for ledgers that are still collecting marks.</p><p class="meta"><a href="bots.html">Explore strategies →</a></p></div>';
  }

  /* ---------- Forward results highlight ---------- */
  function forwardResultsHtml(fr) {
    var head = '<h3 id="lab-fr-title">Forward results</h3>';
    if (fr.qualifiers.length) {
      var cards = fr.qualifiers.map(function (st) {
        return '<li class="lab-fr-item"><a href="' + esc(st.href) + '"><strong>' + esc(st.name) + '</strong> <span class="strat-id">' + esc(st.id) + "</span></a> " +
          valueHtml(st.ret, pct, {}) + " vs " + esc(st.benchName) + " " + valueHtml(st.benchRet, pct, {}) +
          '<span class="meta"> · ' + esc(daysText(st.days)) + ", " + esc(closedText(st)) + ", max drawdown " + esc(pctPlain(st.maxDd)) + "</span></li>";
      }).join("");
      return '<section class="lab-fr has-results" aria-labelledby="lab-fr-title">' + head +
        '<p class="meta">These strategies met every bar below. This is a record of past paper results, not a recommendation, and an overall result says nothing about any single trade.</p><ul class="lab-fr-list">' + cards + "</ul>" + criteriaList(fr) + "</section>";
    }
    var longest = fr.longestDays == null ? "" : " The longest forward test so far has " + fr.longestDays + " of " + fr.minDays + " days.";
    return '<section class="lab-fr" aria-labelledby="lab-fr-title"><details><summary><span id="lab-fr-title" class="lab-fr-sum">Forward results: none yet</span></summary>' +
      "<p>No strategy has met the evidence bar yet, so nothing is labeled here." + esc(longest) + "</p>" + criteriaList(fr) + "</details></section>";
  }
  function criteriaList(fr) {
    return '<ul class="lab-criteria"><li>At least ' + fr.minDays + " days (12 months) of forward paper marks.</li>" +
      "<li>At least " + fr.minClosed + ' closed trades. This is a display setting (<code>FORWARD_RESULTS_MIN_CLOSED_TRADES</code>); methodology sets no closed-trade minimum.</li>' +
      "<li>Positive forward return that also beats its matching benchmark.</li>" +
      "<li>No forward drawdown breach of the 10% desk limit and no recorded halt.</li>" +
      "<li>Not a viral-prompt check and not on the ranking-exclusion list.</li></ul>";
  }

  /* ---------- hero tile: paper strategy to watch ---------- */
  function watchTileHtml(pick) {
    if (!pick) return '<div class="win-tile win-bot-slot win-tile-empty"><span class="win-label">No paper strategy has recorded activity yet.</span></div>';
    var st = pick.st;
    var ret = st.notStarted ? "" : valueHtml(st.ret, pct, { stale: st.stale });
    var breach = breachChips(st, "forward") || (isNum(st.maxDd) ? '<span class="lab-chip is-ok">No forward breach recorded</span>' : '<span class="lab-chip is-ok">Drawdown not reported</span>');
    return '<a class="win-tile win-bot-slot win-tile-bot win-tile-watch" href="' + esc(st.href) + '" aria-label="' + esc("Paper strategy to watch: " + st.name + ". Forward return " + pct(st.ret) + ", " + daysText(st.days) + " tracked.") + '">' +
      '<span class="win-tile-top"><span class="fm-avatar fm-avatar-sm fm-avatar-bot" aria-hidden="true">LAB</span><span class="win-tile-who">' + esc(st.name) +
      "<small>Paper strategy to watch · " + (st.family === "stocks" ? "Stock / ETF" : "Crypto") + '</small></span></span>' +
      '<span class="win-tile-body"><span class="win-num">' + ret + "</span></span>" +
      '<span class="win-label">Forward paper return · ' + esc(daysText(st.days)) + " tracked · " + esc(st.stage.label) + (st.closed.count != null ? " · " + esc(closedText(st)) : "") + "</span>" +
      '<span class="win-sub">' + breach + "</span>" +
      '<span class="win-why">' + esc(pick.reason) + "</span></a>";
  }

  /* ---------- homepage mount ---------- */
  var home = { list: null, filter: "all", tab: "activity", feedN: 7, chartKey: null };

  function wide() { return global.matchMedia ? global.matchMedia("(min-width: 840px)").matches : true; }

  function earlyNotice(list) {
    var running = list.filter(function (st) { return !st.notStarted && st.days != null && !st.viral; });
    var early = running.filter(function (st) { return st.days < L.EARLY_DAYS; }).length;
    if (!running.length) return "";
    if (early === running.length) return "Early results · still collecting data. Every running strategy has fewer than 90 days of forward marks, so read this as a diary, not a verdict.";
    return "Early results · " + early + " of " + running.length + " running strategies have fewer than 90 days of forward marks: too early to tell.";
  }

  function renderCards(cardsHost, replayNames) {
    if (!cardsHost || !home.list) return;
    var picks = L.homeSelection(home.list, home.filter, 6);
    var html = picks.map(function (st) { return cardHtml(st, { open: wide() }); }).join("");
    if (home.filter !== "stocks") html += replayCardHtml(replayNames);
    cardsHost.innerHTML = html || '<p class="meta lab-empty">No strategies match this filter yet.</p>';
    var count = document.getElementById("lab-count");
    if (count) {
      var total = home.list.filter(function (st) { return home.filter === "all" || st.family === home.filter; }).length;
      count.textContent = "Showing " + picks.length + " of " + total + " " + (home.filter === "stocks" ? "stock and ETF" : home.filter === "crypto" ? "crypto" : "stock, ETF and crypto") + " strategies, newest recorded activity first. Open the Scoreboard for every result and sorting.";
    }
  }

  function selectTab(root, name, focus) {
    home.tab = name;
    root.querySelectorAll('[role="tab"]').forEach(function (tab) {
      var on = tab.getAttribute("data-lab-tab") === name;
      tab.setAttribute("aria-selected", on ? "true" : "false");
      tab.tabIndex = on ? 0 : -1;
      if (on && focus) tab.focus();
    });
    root.querySelectorAll('[role="tabpanel"]').forEach(function (panel) {
      panel.hidden = panel.getAttribute("data-lab-panel") !== name;
    });
  }

  var replayNamesCache = null;
  function loadReplayNames() {
    if (replayNamesCache) return Promise.resolve(replayNamesCache);
    return import("./crypto-paper.mjs").then(function (mod) {
      replayNamesCache = (mod.strategies || []).map(function (s) { return { name: s.name, display: s.display_name || s.name }; });
      return replayNamesCache;
    }).catch(function () { replayNamesCache = []; return replayNamesCache; });
  }

  function byKey(list) {
    var map = {};
    (list || []).forEach(function (st) { map[st.key] = st; });
    return map;
  }

  function paintDashboardChart(list) {
    var select = document.getElementById("dash-strat-select");
    var host = document.getElementById("dash-chart-host");
    var metrics = document.getElementById("dash-metrics");
    var openLink = document.getElementById("dash-open-link");
    var chartable = L.chartableStrategies(list);
    var map = byKey(list);
    if (select) {
      var opts = chartable.map(function (st) {
        return '<option value="' + esc(st.key) + '"' + (st.key === home.chartKey ? " selected" : "") + ">" +
          esc(st.name) + " · " + esc(daysText(st.days)) + "</option>";
      }).join("");
      select.innerHTML = opts || '<option value="">No paired strategies</option>';
      select.disabled = !chartable.length;
    }
    var st = (home.chartKey && map[home.chartKey]) || L.pickDefaultChart(list);
    if (st) home.chartKey = st.key;
    if (select && st) select.value = st.key;
    if (openLink) {
      openLink.href = st ? st.href : "bots.html";
      openLink.textContent = st ? ("Open " + st.name + " →") : "Explore strategies →";
    }
    if (host) {
      if (!st) host.innerHTML = emptyChartState();
      else host.innerHTML = chartBlock(st, { width: 720, height: 220, interactive: true });
      bindChartInteractions(host, map);
    }
    if (metrics) metrics.innerHTML = dashMetricsHtml(st);
  }

  function paintForwardPreview(list) {
    var preview = document.getElementById("dash-strat-preview");
    if (preview) preview.innerHTML = strategyPreviewHtml(list, home.filter, 5);
  }

  function mountDashboard(list) {
    home.list = list;
    var feedHost = document.getElementById("lab-feed");
    var noticeHost = document.getElementById("lab-notice");
    var markWhen = document.getElementById("dash-mark-when");
    var markLine = document.getElementById("dash-mark-line");
    var chartPanel = document.getElementById("dash-chart-panel");
    if (noticeHost) noticeHost.textContent = earlyNotice(list);
    if (feedHost) feedHost.innerHTML = activityCompactHtml(L.activityFeed(list, { n: home.feedN }));
    paintForwardPreview(list);
    var latest = L.latestMarkDay(list);
    if (markWhen) {
      markWhen.textContent = latest ? longDay(latest) : "unavailable";
    }
    if (markLine && latest) markLine.setAttribute("data-mark-day", latest);
    if (!home.chartKey) {
      var def = L.pickDefaultChart(list);
      home.chartKey = def ? def.key : null;
    }
    paintDashboardChart(list);
    if (chartPanel) {
      var chartable = L.chartableStrategies(list);
      chartPanel.hidden = !chartable.length;
    }
    var select = document.getElementById("dash-strat-select");
    if (select && select.dataset.bound !== "1") {
      select.dataset.bound = "1";
      select.addEventListener("change", function () {
        home.chartKey = select.value || null;
        paintDashboardChart(home.list || list);
      });
    }
  }

  function mountHome(root, list) {
    if (!root) return;
    home.list = list;
    mountDashboard(list);
    var feedHost = root.querySelector("#lab-feed");
    var cardsHost = root.querySelector("#lab-cards");
    var frHost = root.querySelector("#lab-forward");
    var noticeHost = root.querySelector("#lab-notice");
    if (noticeHost) noticeHost.textContent = earlyNotice(list);
    if (feedHost && !document.getElementById("dash-chart-host")) {
      feedHost.innerHTML = feedHtml(L.activityFeed(list, { n: home.feedN }));
    }
    if (frHost) frHost.innerHTML = forwardResultsHtml(L.forwardResults(list));
    loadReplayNames().then(function (names) { if (cardsHost) renderCards(cardsHost, names); });
    if (root.dataset.labBound === "1") return;
    root.dataset.labBound = "1";

    var tabs = Array.prototype.slice.call(root.querySelectorAll('[role="tab"]'));
    tabs.forEach(function (tab, i) {
      tab.addEventListener("click", function () { selectTab(root, tab.getAttribute("data-lab-tab"), false); });
      tab.addEventListener("keydown", function (e) {
        var next = null;
        if (e.key === "ArrowRight") next = tabs[(i + 1) % tabs.length];
        else if (e.key === "ArrowLeft") next = tabs[(i + tabs.length - 1) % tabs.length];
        else if (e.key === "Home") next = tabs[0];
        else if (e.key === "End") next = tabs[tabs.length - 1];
        if (next) { e.preventDefault(); selectTab(root, next.getAttribute("data-lab-tab"), true); }
      });
    });
    root.querySelectorAll("[data-lab-filter]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        home.filter = btn.getAttribute("data-lab-filter");
        root.querySelectorAll("[data-lab-filter]").forEach(function (b) { b.setAttribute("aria-pressed", b === btn ? "true" : "false"); });
        paintForwardPreview(home.list || list);
        loadReplayNames().then(function (names) { if (cardsHost) renderCards(cardsHost, names); });
      });
    });
    function fromHash() {
      var h = String(global.location.hash || "").replace(/^#/, "");
      if (h === "leaderboard" || h === "lab-strategies" || h === "forward-tests") {
        var preview = document.getElementById("forward-tests") || document.getElementById("lab-strategies") || document.getElementById("leaderboard") || root;
        if (preview && preview.scrollIntoView) {
          setTimeout(function () { preview.scrollIntoView({ block: "start" }); }, 30);
        }
        selectTab(root, "strategies", false);
      } else if (h === "paper-bots" || h === "lab-activity") {
        selectTab(root, "activity", false);
        if (root.scrollIntoView) setTimeout(function () { root.scrollIntoView({ block: "start" }); }, 30);
      } else if (h === "winners" || h === "copy-bots") {
        var win = document.getElementById(h);
        if (win && win.scrollIntoView) setTimeout(function () { win.scrollIntoView({ block: "start" }); }, 30);
      }
    }
    fromHash();
    global.addEventListener("hashchange", fromHash);
    /* After neo data finishes stretching the page, re-honor the hash once. */
    global.setTimeout(fromHash, 120);
  }

  /* ---------- factsheet panels ---------- */
  function exposureText(st) {
    if (st.notStarted) return "Not started";
    if (st.exposure == null) return st.position.kind === "cash" ? "In cash (0% exposed)" : "Not reported";
    if (st.exposure < 0.005) return "In cash (0% exposed)";
    return (st.exposure * 100).toFixed(st.exposure >= 0.995 ? 0 : 1) + "% exposed";
  }
  function holdingsHtml(st) {
    var p = st.position;
    if (st.notStarted) return '<p class="meta">Not started. No paper account yet.</p>';
    if (p.kind === "cash") return "<p><strong>In cash.</strong> Nothing is held at the " + esc(longDay(st.lastMarkDay)) + " mark.</p>";
    if (!p.holdings.length) return '<p class="meta">' + esc(p.text) + ". The record does not list holdings.</p>";
    var rows = p.holdings.map(function (h) {
      return "<li><strong>" + esc(h.symbol) + "</strong>" +
        (h.qty != null ? ' <span class="meta">' + esc(qty(h.qty)) + " units</span>" : "") +
        (h.weight != null ? ' <span class="meta">' + esc((h.weight * 100).toFixed(0)) + "% target weight</span>" : "") + "</li>";
    }).join("");
    return '<ul class="fs-holdings">' + rows + "</ul>" +
      (p.holdings.every(function (h) { return h.qty == null; }) ? '<p class="meta">Quantities are not recorded for these holdings.</p>' : "");
  }
  function statCell(label, value, unit, extra) {
    return '<div class="fs-stat"><dt>' + esc(label) + "</dt><dd>" + value + (unit ? '<span class="lab-unit">' + esc(unit) + "</span>" : "") + (extra ? '<span class="fs-stat-extra">' + extra + "</span>" : "") + "</dd></div>";
  }

  function forwardPanelHtml(st, extra) {
    extra = extra || {};
    var ns = st.notStarted;
    var win = ns ? "Not started" : (st.start ? longDay(st.start) : "Not reported") + " to " + longDay(st.lastMarkDay) + " (" + daysText(st.days) + ")";
    var out = '<div class="fs-forward">' +
      '<p class="fs-evidence"><span class="fs-evidence-label">' + stageChip(st) + "</span> " + esc(st.stage.note) + "</p>" +
      '<dl class="fs-window"><div><dt>Test window</dt><dd>' + esc(win) + "</dd></div>" +
      "<div><dt>Latest mark</dt><dd>" + markHtml(st) + "</dd></div>" +
      "<div><dt>Starting book</dt><dd>$10,000 simulated</dd></div></dl>" +
      '<dl class="fs-statgrid">' +
      statCell("Forward return", valueHtml(st.ret, pct, { notStarted: ns, stale: st.stale }), "% of the $10,000 book") +
      statCell(st.benchName + ", same dates", valueHtml(st.benchRet, pct, { notStarted: ns, stale: st.stale }), "% over the same window") +
      statCell("Difference", valueHtml(st.diffPts, pts, { notStarted: ns, stale: st.stale }), "percentage points vs " + st.benchName) +
      statCell("Max forward drawdown", valueHtml(st.maxDd, pctPlain, { notStarted: ns, tone: isNum(st.maxDd) ? (st.maxDd < -0.00005 ? "down" : "zero") : null }), "peak to trough, limit −10%", breachChips(st, "forward") || (isNum(st.maxDd) && !ns ? '<span class="lab-chip is-ok">No forward breach recorded</span>' : "")) +
      statCell("Exposure", esc(exposureText(st)), "share of the book invested at the latest mark") +
      statCell("Closed trades", esc(ns ? "Not started" : closedText(st)), st.closed && st.closed.count != null ? "positions that returned to flat" : "") +
      "</dl>";
    var ctx = contextLine(st);
    if (ctx) out += '<p class="lab-context">' + esc(ctx) + "</p>";
    if (st.benchLong && !ns) out += '<p class="meta">Benchmark: ' + esc(st.benchLong) + ", measured over the same dates as the strategy.</p>";
    out += "<h3>Strategy versus benchmark</h3>" + chartBlock(st, { width: 640, height: 180 });
    out += "<h3>Current holdings</h3>" + holdingsHtml(st);
    if (st.position.pending) out += '<p><span class="lab-k lab-k-pending">Pending order</span> ' + esc(st.position.pending) + ". Nothing has filled yet.</p>";
    if (st.signal) out += '<p><span class="lab-k lab-k-signal">Signal</span> ' + esc(st.signal) + "</p>";
    if (extra.notes) out += extra.notes;
    return out + "</div>";
  }

  function entryLabel(entry) {
    if (entry.status === "closed") return closeLabelShort(entry.pnl);
    if (entry.status === "open") return { text: "Open position", tone: "neutral", glyph: "◐" };
    if (entry.status === "unmatched") return { text: entry.kind === "single" ? "Sell with no matching buy" : "Not matched", tone: "neutral", glyph: "?" };
    return { text: "Other fill", tone: "neutral", glyph: "•" };
  }
  function closeLabelShort(pnl) {
    var c = L.closeLabel(pnl);
    return { text: c.label, tone: c.tone, glyph: GLYPH[c.tone] };
  }

  function entryHtml(entry, o) {
    o = o || {};
    var lab = entryLabel(entry);
    var span = entry.firstDay === entry.lastDay ? shortDay(entry.firstDay) : shortDay(entry.firstDay) + " to " + shortDay(entry.lastDay);
    var right = entry.status === "closed"
      ? '<span class="lab-ev-pnl tone-' + lab.tone + '">' + esc(signedMoney(entry.pnl)) + (entry.pnlPct != null ? " (" + esc(pct(entry.pnlPct)) + ")" : "") + "</span>"
      : '<span class="lab-ev-note meta">' + (entry.status === "open" ? "Realized P&amp;L: none until the position is flat" : "Realized P&amp;L not established") + "</span>";
    var body = fillsTable(entry.fills, entry);
    if (entry.status === "closed") body += pnlExplain(entry);
    else if (entry.status === "open") body += '<p class="meta">' + (entry.partialSells ? "This position has " + entry.partialSells + " partial sell" + (entry.partialSells === 1 ? "" : "s") + " and is still open, so no closed-trade P&amp;L is claimed. " : "") + "A fill by itself does not show a profit or loss.</p>";
    else body += '<p class="meta">The ledger has no matching buy for this fill, or the quantities do not net to flat. No P&amp;L is claimed.</p>';
    return '<li class="lab-ev fs-entry is-' + (entry.status === "closed" ? "closed" : "fill") + " tone-" + lab.tone + '" id="trade-' + esc((o.prefix || "") + entry.id) + '"><details' + (o.open ? " open" : "") + "><summary>" +
      '<span class="lab-ev-label"><span class="lab-glyph" aria-hidden="true">' + lab.glyph + "</span>" + esc(lab.text) + "</span>" +
      '<span class="lab-ev-main"><strong>' + esc(entry.symbol || "—") + "</strong> · " + entry.fills.length + (entry.fills.length === 1 ? " fill" : " fills") + "</span>" +
      '<span class="lab-ev-date">' + esc(span) + "</span>" + right + "</summary>" +
      '<div class="lab-ev-body">' + body + "</div></details></li>";
  }

  function tradeLogHtml(st, o) {
    o = o || {};
    var title = o.title ? "<h3>" + esc(o.title) + "</h3>" : "";
    if (st.ledger) {
      var led = st.ledger;
      if (!led.fills.length) {
        return title + '<p class="meta">' + (st.notStarted ? "Not started. " : "") + "No fills recorded yet" + (st.position.kind === "cash" ? "; the strategy is in cash" : "") + ".</p>" + (led.complete ? "" : incompleteNote(st));
      }
      var closed = led.entries.filter(function (e) { return e.status === "closed"; }).length;
      var noun = o.noun || "recorded fill";
      var head = '<p class="fs-log-sum">' + led.fills.length + " " + noun + (led.fills.length === 1 ? "" : "s") + " · " +
        (led.complete ? closed + " closed trade" + (closed === 1 ? "" : "s") : "closed-trade count not reported") + " · newest first. Open an entry to see its fills.</p>";
      return title + head + (led.complete ? "" : incompleteNote(st)) + '<ol class="lab-feed fs-entries">' + led.entries.map(function (e) { return entryHtml(e, { open: e.id === o.open, prefix: o.prefix }); }).join("") + "</ol>" +
        '<p class="meta">Fees are shown only where the ledger records them. Realized P&amp;L appears only for a closed trade: a position that went from flat to flat, using recorded buy cost, sell proceeds and fees.</p>';
    }
    var evs = st.events || [];
    var note = '<p class="meta">A fill-by-fill ledger (prices, quantities, fees) is not published for this strategy, so no fill detail or realized P&amp;L is shown.' +
      (st.closed && st.closed.count != null ? " The forward note reports " + esc(closedText(st)) + "." : "") + "</p>";
    if (!evs.length) return title + note;
    return title + note + '<h4>Trades named in the daily update log</h4><ol class="lab-feed">' + evs.map(eventHtml).join("") + "</ol>";
  }
  function incompleteNote(st) {
    return '<p class="meta lab-warn">This list is not the full ledger (' + (st.fillsRecorded != null ? st.fillsRecorded + " fills are recorded in total" : "the record count is missing") + "), so closed trades are not counted.</p>";
  }

  /* ---------- bots.html strategy directory ---------- */
  var DIR_SORTS = {
    activity: { label: "Newest recorded activity", fn: function (a, b) { return L.activityOrder(a, b); } },
    start: { label: "Newest test start", fn: function (a, b) { return (b.start || "").localeCompare(a.start || "") || String(a.id).localeCompare(String(b.id)); } },
    name: { label: "Name (A to Z)", fn: function (a, b) { return a.name.localeCompare(b.name); } },
    ret: { label: "Forward return (high to low)", fn: nullsLast("ret") },
    diff: { label: "Difference vs benchmark (high to low)", fn: nullsLast("diffPts") },
    days: { label: "Days tracked (long to short)", fn: nullsLast("days") }
  };
  function nullsLast(key) {
    return function (a, b) {
      var av = a[key], bv = b[key];
      if (!isNum(av) && !isNum(bv)) return String(a.id).localeCompare(String(b.id));
      if (!isNum(av)) return 1;
      if (!isNum(bv)) return -1;
      return (bv - av) || String(a.id).localeCompare(String(b.id));
    };
  }
  var KIND_LABEL = { desk: "Desk strategies (01–26)", "new": "Paper bots (S-NEW and B-NEW)", copy: "Follow the Money copy bots" };

  function dirState() {
    var q = new URLSearchParams(global.location.search);
    return {
      q: q.get("q") || "", family: q.get("family") || "all", kind: q.get("kind") || "all",
      stage: q.get("stage") || "all", sort: DIR_SORTS[q.get("sort")] ? q.get("sort") : "activity"
    };
  }
  function dirMatches(st, s) {
    if (s.family !== "all" && st.family !== s.family) return false;
    if (s.kind !== "all" && (st.source === "lab" ? "lab" : st.source) !== s.kind) return false;
    if (s.stage !== "all" && st.stage.key !== s.stage) return false;
    if (s.q) {
      var hay = [st.name, st.fullName, st.id, st.rule, st.position.text].concat((st.position.holdings || []).map(function (h) { return h.symbol; })).join(" ").toLowerCase();
      return s.q.toLowerCase().split(/\s+/).every(function (w) { return hay.indexOf(w) >= 0; });
    }
    return true;
  }
  function option(value, label, current) { return '<option value="' + esc(value) + '"' + (value === current ? " selected" : "") + ">" + esc(label) + "</option>"; }

  function mountDirectory(root, list, opts) {
    if (!root) return;
    opts = opts || {};
    var state = dirState();
    var controls = opts.controls;
    var summaryHost = opts.summary;
    var live = list.filter(function (st) { return !st.excluded; });
    if (controls && !controls.dataset.bound) {
      controls.dataset.bound = "1";
      controls.innerHTML =
        '<label class="dir-search">Search by name<input type="search" id="dir-q" placeholder="Name, id, symbol or rule" value="' + esc(state.q) + '" autocomplete="off"></label>' +
        '<div class="dir-quick" role="group" aria-label="Quick filters">' +
        '<button type="button" data-dir-quick="all" aria-pressed="' + (state.family === "all" && state.kind === "all" ? "true" : "false") + '">All</button>' +
        '<button type="button" data-dir-quick="stocks" aria-pressed="' + (state.family === "stocks" ? "true" : "false") + '">Stocks / ETFs</button>' +
        '<button type="button" data-dir-quick="crypto" aria-pressed="' + (state.family === "crypto" ? "true" : "false") + '">Crypto</button>' +
        '<button type="button" data-dir-quick="copy" aria-pressed="' + (state.kind === "copy" ? "true" : "false") + '">Copy Bots</button>' +
        "</div>" +
        '<label>Kind<select id="dir-kind">' + option("all", "All kinds", state.kind) + option("desk", KIND_LABEL.desk, state.kind) + option("new", KIND_LABEL["new"], state.kind) + option("copy", KIND_LABEL.copy, state.kind) + "</select></label>" +
        '<label class="dir-family-hidden">Market<select id="dir-family">' + option("all", "Stocks, ETFs and crypto", state.family) + option("stocks", "Stocks & ETFs", state.family) + option("crypto", "Crypto", state.family) + "</select></label>" +
        '<label>Evidence<select id="dir-stage">' + option("all", "Any stage", state.stage) + option("early", "Early results (under 90 days)", state.stage) + option("building", "Building evidence (90 to 364 days)", state.stage) + option("mature", "12+ months tracked", state.stage) + option("notstarted", "Not started", state.stage) + "</select></label>" +
        '<label>Sort<select id="dir-sort">' + Object.keys(DIR_SORTS).map(function (k) { return option(k, DIR_SORTS[k].label, state.sort); }).join("") + "</select></label>";
      var apply = function () {
        state = { q: controls.querySelector("#dir-q").value.trim(), family: controls.querySelector("#dir-family").value, kind: controls.querySelector("#dir-kind").value, stage: controls.querySelector("#dir-stage").value, sort: controls.querySelector("#dir-sort").value };
        controls.querySelectorAll("[data-dir-quick]").forEach(function (btn) {
          var qv = btn.getAttribute("data-dir-quick");
          var on = (qv === "all" && state.family === "all" && state.kind === "all") ||
            (qv === "stocks" && state.family === "stocks") ||
            (qv === "crypto" && state.family === "crypto") ||
            (qv === "copy" && state.kind === "copy");
          btn.setAttribute("aria-pressed", on ? "true" : "false");
        });
        var qs = new URLSearchParams(global.location.search);
        ["q", "family", "kind", "stage", "sort"].forEach(function (k) {
          var def = k === "sort" ? "activity" : (k === "q" ? "" : "all");
          if (state[k] && state[k] !== def) qs.set(k, state[k]); else qs.delete(k);
        });
        var s = qs.toString();
        if (global.history && global.history.replaceState) global.history.replaceState(null, "", global.location.pathname + (s ? "?" + s : "") + global.location.hash);
        paint();
      };
      controls.addEventListener("input", function (e) { if (e.target.id === "dir-q") apply(); });
      controls.addEventListener("change", apply);
      controls.addEventListener("click", function (e) {
        var btn = e.target.closest("[data-dir-quick]");
        if (!btn) return;
        var qv = btn.getAttribute("data-dir-quick");
        if (qv === "all") { controls.querySelector("#dir-family").value = "all"; controls.querySelector("#dir-kind").value = "all"; }
        else if (qv === "stocks") { controls.querySelector("#dir-family").value = "stocks"; controls.querySelector("#dir-kind").value = "all"; }
        else if (qv === "crypto") { controls.querySelector("#dir-family").value = "crypto"; controls.querySelector("#dir-kind").value = "all"; }
        else if (qv === "copy") { controls.querySelector("#dir-family").value = "all"; controls.querySelector("#dir-kind").value = "copy"; }
        apply();
      });
    }
    function paint() {
      var s = state;
      var shown = live.filter(function (st) { return dirMatches(st, s); }).sort(DIR_SORTS[s.sort].fn);
      var html = "";
      [["stocks", "Stocks & ETFs"], ["crypto", "Crypto"]].forEach(function (g) {
        var rows = shown.filter(function (st) { return st.family === g[0]; });
        var showReplay = g[0] === "crypto" && (s.kind === "all") && (s.family === "all" || s.family === "crypto") && s.stage === "all" && !s.q && replayNamesCache;
        if (!rows.length && !showReplay) return;
        html += '<h2 class="lab-dir-group">' + esc(g[1]) + "<small>" + rows.length + " " + (rows.length === 1 ? "strategy" : "strategies") + "</small></h2>" +
          '<div class="dash-row-head" aria-hidden="true"><span>Strategy</span><span>Forward</span><span>Benchmark</span><span>Max DD</span><span>Days</span><span>Status</span></div>' +
          '<div class="dash-row-list lab-directory-rows">' + rows.map(strategyRowHtml).join("") + "</div>" +
          (showReplay ? '<div class="lab-directory-grid">' + replayCardHtml(replayNamesCache) + "</div>" : "");
      });
      root.innerHTML = html || '<p class="meta lab-empty">No strategy matches these filters. Clear the search or pick “Any stage”.</p>';
      if (summaryHost) {
        var early = live.filter(function (st) { return st.stage.key === "early"; }).length;
        var deskN = live.filter(function (st) { return st.source === "desk"; }).length;
        var neoN = live.filter(function (st) { return st.source === "new"; }).length;
        var copyN = live.filter(function (st) { return st.source === "copy"; }).length;
        summaryHost.textContent = "Showing " + shown.length + " of " + live.length + " paper bots (" + deskN + " desk, " + neoN + " new experiments, " + copyN + " copy bots). " + early + " are still early (under 90 days). Compact forward comparison — open a row for the chart and trade log.";
      }
    }
    loadReplayNames().then(paint);
    paint();
  }

  global.SiftLabUI = {
    esc: esc, pct: pct, pctPlain: pctPlain, pts: pts, money: money, signedMoney: signedMoney, price: price, qty: qty,
    shortDay: shortDay, longDay: longDay, daysText: daysText,
    valueHtml: valueHtml, chip: chip, familyChip: familyChip, breachChips: breachChips, stageChip: stageChip,
    chartSvg: chartSvg, chartBlock: chartBlock, bindChartInteractions: bindChartInteractions, contextLine: contextLine,
    positionHtml: positionHtml, metricsHtml: metricsHtml, factsHtml: factsHtml, markHtml: markHtml, histLine: histLine, closedText: closedText,
    cardHtml: cardHtml, replayCardHtml: replayCardHtml, strategyRowHtml: strategyRowHtml, strategyPreviewHtml: strategyPreviewHtml,
    activityCompactHtml: activityCompactHtml, dashMetricsHtml: dashMetricsHtml,
    fillsTable: fillsTable, pnlExplain: pnlExplain, eventHtml: eventHtml, feedHtml: feedHtml,
    forwardResultsHtml: forwardResultsHtml, watchTileHtml: watchTileHtml,
    forwardPanelHtml: forwardPanelHtml, tradeLogHtml: tradeLogHtml, entryHtml: entryHtml, holdingsHtml: holdingsHtml, exposureText: exposureText,
    earlyNotice: earlyNotice, mountHome: mountHome, mountDashboard: mountDashboard, mountDirectory: mountDirectory, loadReplayNames: loadReplayNames
  };
})(typeof window !== "undefined" ? window : globalThis);
