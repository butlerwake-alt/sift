/* Bot Trade Replay: tappable buy and sell markers over a recorded paper bot.
   Reads data/replay/<id>.json (built by tools/build_replay.py from recorded paper-test files).
   Paper only. Presentation only: nothing here simulates a fill. */
(function () {
  "use strict";

  var MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  var root = document.getElementById("replay-root");
  var data = null;
  var state = { bot: "B-NEW-4", tab: "forward", fill: null, scale: null };
  var popBound = false;

  function el(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null && text !== "") n.textContent = text;
    return n;
  }
  function svgEl(name, attrs) {
    var n = document.createElementNS("http://www.w3.org/2000/svg", name);
    Object.keys(attrs || {}).forEach(function (k) { n.setAttribute(k, attrs[k]); });
    return n;
  }
  function clear(n) { while (n.firstChild) n.removeChild(n.firstChild); }

  function fmtDate(iso, withYear) {
    if (!iso || !/^\d{4}-\d{2}-\d{2}/.test(iso)) return "—";
    var m = parseInt(iso.slice(5, 7), 10), d = parseInt(iso.slice(8, 10), 10);
    return MONTHS[m - 1] + " " + d + (withYear === false ? "" : ", " + iso.slice(0, 4));
  }
  function group(n, digits) {
    return Number(n).toLocaleString("en-US", { minimumFractionDigits: digits || 0, maximumFractionDigits: digits || 0 });
  }
  function pct(v, digits) {
    if (v == null || !isFinite(v)) return "Not recorded";
    var d = digits == null ? 2 : digits;
    var big = Math.abs(v) >= 10;
    var sign = v > 0.00005 ? "+" : v < -0.00005 ? "−" : "";
    return sign + group(Math.abs(v) * 100, big ? 0 : d) + "%";
  }
  function pts(v) {
    if (v == null || !isFinite(v)) return "Not recorded";
    var sign = v > 0.005 ? "+" : v < -0.005 ? "−" : "";
    return sign + group(Math.abs(v), Math.abs(v) >= 100 ? 0 : 2) + " pts";
  }
  function money(v, digits) {
    if (v == null || !isFinite(v)) return "—";
    var d = digits == null ? (Math.abs(v) >= 1000 ? 2 : 4) : digits;
    return "$" + Number(v).toLocaleString("en-US", { minimumFractionDigits: Math.min(d, 2), maximumFractionDigits: d });
  }
  function qty(v) {
    if (v == null || !isFinite(v)) return "—";
    return Number(v).toLocaleString("en-US", { maximumFractionDigits: v >= 100 ? 2 : 6 });
  }
  function tone(v) { return v == null || !isFinite(v) ? "flat" : v > 0.00005 ? "up" : v < -0.00005 ? "down" : "flat"; }
  function todayEt() {
    try {
      return new Intl.DateTimeFormat("en-CA", { timeZone: "America/New_York", year: "numeric", month: "2-digit", day: "2-digit" }).format(new Date());
    } catch (err) {
      return new Date().toISOString().slice(0, 10);
    }
  }
  function plural(n, w) { return n + " " + w + (n === 1 ? "" : "s"); }

  function readUrl() {
    var q = new URLSearchParams(location.search);
    state.bot = q.get("bot") || state.bot;
    state.tab = q.get("tab") === "backtest" ? "backtest" : "forward";
    state.fill = q.get("fill");
    var sc = q.get("scale");
    state.scale = sc === "linear" || sc === "log" ? sc : null;
  }
  function writeUrl() {
    var q = new URLSearchParams();
    q.set("bot", state.bot);
    if (state.tab !== "forward") q.set("tab", state.tab);
    if (state.fill) q.set("fill", state.fill);
    if (state.scale) q.set("scale", state.scale);
    var url = location.pathname + "?" + q.toString();
    if (url !== location.pathname + location.search) history.replaceState(null, "", url);
  }

  function tabData() { return data.tabs[state.tab]; }
  function events() { return tabData().events || []; }
  function currentEvent() {
    var evs = events();
    for (var i = 0; i < evs.length; i++) if (evs[i].id === state.fill) return evs[i];
    return evs[0] || null;
  }
  function idxOnOrAfter(dates, d) {
    for (var i = 0; i < dates.length; i++) if (dates[i] >= d) return i;
    return dates.length - 1;
  }
  function scaleMode() {
    var t = tabData();
    if (state.scale) return state.scale;
    return t.log_scale ? "log" : "linear";
  }

  function ret(series, i, capital) { return series[i] / capital - 1; }

  // ---- chart ---------------------------------------------------------------------------

  function drawChart() {
    var t = tabData();
    var s = t.series;
    var wrap = el("div", "rp-chart");
    if (!s || s.dates.length < 2) {
      wrap.append(el("p", "meta", "Not enough recorded marks to draw a chart yet."));
      return wrap;
    }
    var log = scaleMode() === "log";
    var w = 380, h = 250, padL = 44, padR = 10, padT = 16, padB = 24;
    var t0 = Date.parse(s.dates[0] + "T00:00:00Z"), t1 = Date.parse(s.dates[s.dates.length - 1] + "T00:00:00Z");
    var span = t1 - t0 || 1;
    var all = s.strategy.concat(s.benchmark, [t.capital]);
    var lo = Math.min.apply(null, all), hi = Math.max.apply(null, all);
    var f = log ? Math.log : function (v) { return v; };
    var flo = f(lo), fhi = f(hi);
    var padv = (fhi - flo) * 0.06 || 0.01;
    flo -= padv; fhi += padv;
    function xOf(d) { return padL + ((Date.parse(d + "T00:00:00Z") - t0) / span) * (w - padL - padR); }
    function yOf(v) { return padT + (1 - (f(v) - flo) / (fhi - flo)) * (h - padT - padB); }

    var svg = svgEl("svg", { viewBox: "0 0 " + w + " " + h, "class": "rp-svg", role: "group",
      "aria-label": t.label + ": strategy equity and " + data.benchmark.label + " from " + fmtDate(t.start) + " to " + fmtDate(t.end) + ". Markers are simulated fills." });

    var ticks = [];
    if (log) {
      var p = Math.floor(Math.log10(lo)), top = Math.ceil(Math.log10(hi));
      for (var e = p; e <= top; e++) ticks.push(Math.pow(10, e));
      ticks = ticks.filter(function (v) { return v >= lo * 0.9 && v <= hi * 1.1; });
      if (ticks.length < 2) ticks = [lo, hi];
    } else {
      for (var k = 0; k < 4; k++) ticks.push(lo + ((hi - lo) * k) / 3);
    }
    ticks.forEach(function (v) {
      var y = yOf(v);
      svg.appendChild(svgEl("line", { x1: padL, x2: w - padR, y1: y, y2: y, "class": "rp-grid" }));
      var tx = svgEl("text", { x: padL - 4, y: y + 3, "class": "rp-axis", "text-anchor": "end" });
      tx.textContent = v >= 1e6 ? "$" + (v / 1e6).toFixed(1) + "M" : v >= 1000 ? "$" + (v / 1000).toFixed(v >= 10000 ? 0 : 1) + "k" : "$" + Math.round(v);
      svg.appendChild(tx);
    });
    var baseY = yOf(t.capital);
    svg.appendChild(svgEl("line", { x1: padL, x2: w - padR, y1: baseY, y2: baseY, "class": "rp-base" }));

    function path(vals) {
      return vals.map(function (v, i) { return xOf(s.dates[i]).toFixed(1) + "," + yOf(v).toFixed(1); }).join(" ");
    }
    svg.appendChild(svgEl("polyline", { points: path(s.benchmark), "class": "rp-line rp-line-bench", fill: "none" }));
    svg.appendChild(svgEl("polyline", { points: path(s.strategy), "class": "rp-line rp-line-strat", fill: "none" }));

    var years = [];
    var y0 = parseInt(s.dates[0].slice(0, 4), 10), y1 = parseInt(s.dates[s.dates.length - 1].slice(0, 4), 10);
    if (y1 - y0 >= 2) {
      var step = y1 - y0 > 6 ? 2 : 1;
      for (var yr = y0 + 1; yr <= y1; yr += step) years.push(yr);
      years.forEach(function (yr) {
        var tx = svgEl("text", { x: xOf(yr + "-01-01"), y: h - 8, "class": "rp-axis", "text-anchor": "middle" });
        tx.textContent = String(yr);
        svg.appendChild(tx);
      });
    } else {
      [s.dates[0], s.dates[s.dates.length - 1]].forEach(function (d, i) {
        var tx = svgEl("text", { x: xOf(d), y: h - 8, "class": "rp-axis", "text-anchor": i ? "end" : "start" });
        tx.textContent = fmtDate(d, false);
        svg.appendChild(tx);
      });
    }

    var sel = currentEvent();
    events().forEach(function (ev) {
      var i = idxOnOrAfter(s.dates, ev.date);
      var x = xOf(s.dates[i]);
      var y = yOf(s.strategy[i]);
      var buys = ev.fills.filter(function (fl) { return fl.side === "BUY"; }).length;
      var sells = ev.fills.filter(function (fl) { return fl.side === "SELL"; }).length;
      var isSel = sel && sel.id === ev.id;
      var g = svgEl("g", { "class": "rp-marker" + (isSel ? " is-selected" : ""), tabindex: "0", role: "button", "data-fill": ev.id });
      var label = fmtDate(ev.date) + ": " + (buys ? plural(buys, "buy") : "") + (buys && sells ? " and " : "") + (sells ? plural(sells, "sell") : "") + ". Tap for the rule and fill.";
      g.setAttribute("aria-label", label);
      var title = svgEl("title", {});
      title.textContent = label;
      g.appendChild(title);
      g.appendChild(svgEl("circle", { cx: x, cy: y, r: 15, "class": "rp-hit" }));
      if (isSel) g.appendChild(svgEl("line", { x1: x, x2: x, y1: padT, y2: h - padB, "class": "rp-sel-rule" }));
      if (buys) {
        var by = y + 9;
        g.appendChild(svgEl("polygon", { points: x + "," + (by - 6) + " " + (x - 6) + "," + (by + 5) + " " + (x + 6) + "," + (by + 5), "class": "rp-tri rp-buy" }));
      }
      if (sells) {
        var sy = y - 9;
        g.appendChild(svgEl("polygon", { points: x + "," + (sy + 6) + " " + (x - 6) + "," + (sy - 5) + " " + (x + 6) + "," + (sy - 5), "class": "rp-tri rp-sell" }));
      }
      svg.appendChild(g);
    });
    wrap.appendChild(svg);

    var legend = el("ul", "rp-legend");
    [["rp-key-strat", "Strategy equity"], ["rp-key-bench", data.benchmark.label], ["rp-key-buy", "Buy fill"], ["rp-key-sell", "Sell fill"]].forEach(function (pair) {
      var li = el("li");
      li.append(el("span", "rp-key " + pair[0]));
      li.append(document.createTextNode(pair[1]));
      legend.append(li);
    });
    wrap.append(legend);
    var same = s.strategy.length === s.benchmark.length && s.strategy.every(function (v, i) { return v === s.benchmark[i]; });
    if (same) wrap.append(el("p", "meta rp-same-note", "The benchmark line is hidden under the strategy line: the two are identical so far, because no rebalance has happened yet."));
    wrap.append(el("p", "meta rp-scale-note", (log ? "Log scale: equal vertical steps are equal percentage moves. " : "Linear scale. ") +
      "Both lines start from $" + group(t.capital) + " and cover the same dates, " + fmtDate(t.start) + " to " + fmtDate(t.end) + "."));
    return wrap;
  }

  function controls(onChange) {
    var bar = el("div", "rp-controls");
    var evs = events();
    var cur = currentEvent();
    var idx = cur ? evs.indexOf(cur) : -1;
    var prev = el("button", "fm-seg-btn", "◀ Previous fill");
    prev.type = "button";
    prev.disabled = idx <= 0;
    prev.addEventListener("click", function () { state.fill = evs[idx - 1].id; onChange(); });
    var next = el("button", "fm-seg-btn", "Next fill ▶");
    next.type = "button";
    next.disabled = idx < 0 || idx >= evs.length - 1;
    next.addEventListener("click", function () { state.fill = evs[idx + 1].id; onChange(); });
    bar.append(prev, next);
    var count = el("span", "rp-count", evs.length ? "Fill event " + (idx + 1) + " of " + evs.length : "No fills recorded");
    count.setAttribute("role", "status");
    bar.append(count);
    if (tabData().log_scale || state.scale) {
      var seg = el("div", "fm-seg fm-seg-inline");
      seg.setAttribute("role", "group");
      seg.setAttribute("aria-label", "Chart scale");
      ["linear", "log"].forEach(function (m) {
        var b = el("button", "fm-seg-btn", m === "log" ? "Log" : "Linear");
        b.type = "button";
        b.setAttribute("aria-pressed", scaleMode() === m ? "true" : "false");
        b.addEventListener("click", function () { state.scale = m; onChange(); });
        seg.append(b);
      });
      bar.append(seg);
    }
    return bar;
  }

  // ---- panels --------------------------------------------------------------------------

  function statsGrid() {
    var t = tabData();
    var st = t.stats;
    var grid = el("dl", "rp-stats");
    function add(label, value, sub, cls) {
      var d = el("div");
      d.append(el("dt", "", label));
      var dd = el("dd", cls || "");
      dd.append(document.createTextNode(value));
      if (sub) dd.append(el("small", "", sub));
      d.append(dd);
      grid.append(d);
    }
    if (!st) {
      grid.append(el("p", "meta", "No recorded marks yet."));
      return grid;
    }
    var yrs = st.days_tracked != null && st.days_tracked > 700 ? " (" + (st.days_tracked / 365.25).toFixed(1) + " years)" : "";
    add(t.kind === "forward" ? "Days tracked" : "Days simulated", st.days_tracked == null ? "Not recorded" : group(st.days_tracked), plural(st.marks, "daily mark") + yrs);
    add("Return", pct(st.return), data.benchmark.label + " " + pct(st.benchmark_return), "tone-" + tone(st.return));
    var gapNote = Math.abs(st.gap_pts) < 0.005 && t.kind === "forward" ? "identical until the first rebalance" : "strategy minus benchmark";
    add("Versus benchmark", pts(st.gap_pts), gapNote, "tone-" + tone(st.gap_pts));
    add("Max drawdown", pct(st.max_drawdown), "benchmark " + pct(st.benchmark_max_drawdown), "tone-" + tone(st.max_drawdown));
    return grid;
  }

  function eventPanel() {
    var ev = currentEvent();
    var t = tabData();
    var box = el("article", "rp-event");
    box.id = "rp-event";
    box.setAttribute("aria-live", "polite");
    if (!ev) {
      box.append(el("h3", "", "No fills recorded in this view"));
      box.append(el("p", "meta", t.kind === "forward" ? "The forward ledger has no fills yet." : "The backtest recorded no fills."));
      return box;
    }
    var buys = ev.fills.filter(function (f) { return f.side === "BUY"; });
    var sells = ev.fills.filter(function (f) { return f.side === "SELL"; });
    var head = el("div", "rp-event-head");
    head.append(el("h3", "", (ev.kind === "seed" ? "Opening buys" : "Band rebalance") + " · " + fmtDate(ev.date)));
    var chips = el("p", "fm-chips");
    if (buys.length) chips.append(el("span", "chip chip-daily", plural(buys.length, "buy")));
    if (sells.length) chips.append(el("span", "chip chip-aggr", plural(sells.length, "sell")));
    chips.append(el("span", "chip " + (t.kind === "forward" ? "chip-new" : "chip-hybrid"), t.kind === "forward" ? "Forward paper" : "Historical backtest"));
    head.append(chips);
    box.append(head);

    var dl = el("dl", "fm-facts rp-facts");
    function fact(label, text) {
      var d = el("div");
      d.append(el("dt", "", label));
      d.append(el("dd", "", text));
      dl.append(d);
    }
    fact("Date", fmtDate(ev.date) + (ev.timestamp ? " · recorded " + ev.timestamp : " · time of day not recorded"));
    fact("Recorded trigger or rule", ev.trigger.text);
    box.append(dl);
    box.append(el("p", "meta", ev.timestamp_note));

    var tw = el("div", "rtable rp-fills");
    tw.tabIndex = 0;
    var table = el("table");
    var thead = el("thead");
    var hr = el("tr");
    ["Side", "Asset", "Simulated fill", "Quantity", "Fee", "Recorded reason"].forEach(function (c) {
      var th = el("th", "", c);
      th.scope = "col";
      hr.append(th);
    });
    thead.append(hr);
    table.append(thead);
    var tbody = el("tbody");
    var feeTotal = 0;
    ev.fills.forEach(function (f) {
      var tr = el("tr");
      tr.append(el("td", f.side === "BUY" ? "rp-side-buy" : "rp-side-sell", f.side));
      tr.append(el("td", "", f.symbol || "—"));
      tr.append(el("td", "", money(f.price)));
      tr.append(el("td", "", qty(f.qty)));
      tr.append(el("td", "", f.fees == null ? "—" : money(f.fees, 2)));
      tr.append(el("td", "", f.reason || "Not recorded"));
      feeTotal += f.fees || 0;
      tbody.append(tr);
    });
    table.append(tbody);
    tw.append(table);
    box.append(tw);
    box.append(el("p", "meta", "Simulated fills at the daily bar open, with " + ((data.assumptions.fee_per_side || 0) * 100).toFixed(3) + "% per side. Fees on this event: " + money(feeTotal, 2) + ". Recorded in the paper-test ledger; no live order was placed."));

    var s = t.series;
    if (s && s.dates.length) {
      var i = idxOnOrAfter(s.dates, ev.date);
      var evs = events();
      var nxt = evs[evs.indexOf(ev) + 1];
      var j = nxt ? idxOnOrAfter(s.dates, nxt.date) : s.dates.length - 1;
      var bench = el("div", "rp-bench");
      bench.append(el("h4", "", "Benchmark over the same dates"));
      var rows = el("ul", "rp-bench-list");
      function line(label, a, b, from, to) {
        var li = el("li");
        li.append(el("span", "rp-bench-label", label + " (" + fmtDate(from, false) + " → " + fmtDate(to, false) + ")"));
        var v = el("span", "rp-bench-vals");
        v.append(el("span", "tone-" + tone(a), "Strategy " + pct(a)));
        v.append(el("span", "tone-" + tone(b), data.benchmark.label.split(" (")[0] + " " + pct(b)));
        li.append(v);
        rows.append(li);
      }
      line("From test start to this fill", ret(s.strategy, i, t.capital), ret(s.benchmark, i, t.capital), s.dates[0], s.dates[i]);
      if (j > i) {
        line(nxt ? "From this fill to the next fill" : "From this fill to the last mark",
          s.strategy[j] / s.strategy[i] - 1, s.benchmark[j] / s.benchmark[i] - 1, s.dates[i], s.dates[j]);
      } else {
        rows.append(el("li", "meta", "No later mark yet, so there is nothing to compare after this fill."));
      }
      bench.append(rows);
      box.append(bench);
    }
    var gaps = (ev.gaps || []);
    if (gaps.length) box.append(el("p", "perf-missing", "Not recorded: " + gaps.join(" ")));
    return box;
  }

  function eventList(onChange) {
    var wrap = el("div", "rp-list");
    wrap.append(el("h4", "", "All fill events in this view"));
    var ul = el("ul", "rp-list-items");
    var cur = currentEvent();
    events().forEach(function (ev) {
      var b = ev.fills.filter(function (f) { return f.side === "BUY"; }).length;
      var s = ev.fills.filter(function (f) { return f.side === "SELL"; }).length;
      var li = el("li");
      var btn = el("button", "rp-list-btn", fmtDate(ev.date) + " · " + (b ? plural(b, "buy") : "") + (b && s ? ", " : "") + (s ? plural(s, "sell") : ""));
      btn.type = "button";
      btn.setAttribute("aria-pressed", cur && cur.id === ev.id ? "true" : "false");
      btn.addEventListener("click", function () { state.fill = ev.id; onChange(true); });
      li.append(btn);
      ul.append(li);
    });
    wrap.append(ul);
    return wrap;
  }

  function whyCard() {
    var box = el("section", "rp-why");
    box.id = "why";
    box.append(el("h2", "", "Why we picked this"));
    box.append(el("p", "", data.pick_reason));
    if (data.why) box.append(el("p", "", data.why));
    if (data.why_fail) {
      var f = el("p", "");
      f.append(el("strong", "", "How it could fail: "));
      f.append(document.createTextNode(data.why_fail));
      box.append(f);
    }
    if (data.source_url) {
      var p = el("p", "meta");
      var a = el("a", "", "Source of the idea");
      a.href = data.source_url;
      a.target = "_blank";
      a.rel = "noopener noreferrer";
      p.append(a);
      p.append(document.createTextNode(". Rules frozen at the forward start, " + fmtDate(data.frozen) + "; not tuned afterward."));
      box.append(p);
    }
    var d = el("details", "fm-method");
    d.append(el("summary", "", "Rules and assumptions"));
    var ul = el("ul", "");
    (data.rules || []).forEach(function (r) { ul.append(el("li", "", r)); });
    d.append(ul);
    d.append(el("p", "", data.assumptions.fill_rule + " Data: " + (data.assumptions.data_source || "not recorded") + "."));
    if (data.vs_published_research) d.append(el("p", "", data.vs_published_research));
    box.append(d);
    return box;
  }

  function gapsCard() {
    var t = tabData();
    var box = el("section", "rp-gaps");
    box.append(el("h2", "", "What this replay cannot show"));
    var ul = el("ul", "");
    (t.gaps || []).forEach(function (g) { ul.append(el("li", "", g)); });
    box.append(ul);
    return box;
  }

  function copyLink(btn) {
    var q = new URLSearchParams();
    q.set("bot", state.bot);
    if (state.tab !== "forward") q.set("tab", state.tab);
    if (state.fill) q.set("fill", state.fill);
    var url = new URL(location.pathname + "?" + q.toString(), location.href).href;
    var label = btn.textContent;
    function done() { btn.textContent = "Link copied"; setTimeout(function () { btn.textContent = label; }, 1800); }
    function fail() { btn.textContent = "Copy failed"; }
    if (window.siftChrome && window.siftChrome.copyText) window.siftChrome.copyText(url).then(done, fail);
    else if (navigator.clipboard) navigator.clipboard.writeText(url).then(done, fail);
    else fail();
  }

  function setMeta() {
    var cur = currentEvent();
    var t = tabData();
    var title = "Bot Trade Replay · " + data.display_name + " · SIFT";
    var desc = data.display_name + " (" + data.id + "), " + t.label + ": " +
      (t.stats ? pct(t.stats.return) + " vs " + data.benchmark.label + " " + pct(t.stats.benchmark_return) + " over " + group(t.stats.days_tracked) + " days. " : "") +
      "Tap each simulated buy and sell for the rule and fill. Paper only.";
    document.title = title;
    function set(sel, attr, v) { var n = document.querySelector(sel); if (n) n.setAttribute(attr, v); }
    set('meta[name="description"]', "content", desc);
    set('meta[property="og:title"]', "content", title);
    set('meta[property="og:description"]', "content", desc);
    set('meta[name="twitter:title"]', "content", title);
    set('meta[name="twitter:description"]', "content", desc);
    if (cur) { /* the canonical link stays on the bot; fills are state within the page */ }
  }

  function render(noScroll) {
    if (!state.fill || !events().some(function (e) { return e.id === state.fill; })) {
      var first = events()[0];
      state.fill = first ? first.id : null;
    }
    writeUrl();
    setMeta();
    var t = tabData();
    clear(root);

    var head = el("header", "rp-head");
    head.append(el("p", "eyebrow", "Bot Trade Replay · paper only"));
    var h1 = el("h1", "", data.display_name);
    h1.append(document.createTextNode(" "));
    h1.append(el("span", "strat-id", data.id));
    head.append(h1);
    head.append(el("p", "rp-sub", "Tap a marker to see the rule that fired, the simulated fill, and how the benchmark did over the same dates. Simulated $10,000 book. Not advice."));
    root.append(head);

    var tabs = el("div", "fm-tabs rp-tabs");
    tabs.setAttribute("role", "tablist");
    tabs.setAttribute("aria-label", "Replay view");
    [["forward", "Forward Paper Test"], ["backtest", "Historical Backtest"]].forEach(function (pair) {
      var b = el("button", "fm-tab", pair[1]);
      b.type = "button";
      b.id = "rp-tab-" + pair[0];
      b.setAttribute("role", "tab");
      b.setAttribute("aria-selected", state.tab === pair[0] ? "true" : "false");
      b.setAttribute("aria-controls", "rp-panel");
      b.addEventListener("click", function () { state.tab = pair[0]; state.fill = null; state.scale = null; render(true); });
      tabs.append(b);
    });
    root.append(tabs);

    var panel = el("div", "rp-panel");
    panel.id = "rp-panel";
    panel.setAttribute("role", "tabpanel");
    panel.setAttribute("aria-labelledby", "rp-tab-" + state.tab);
    var staleNote = null;
    if (t.kind === "forward" && t.end) {
      var ageDays = Math.round((Date.parse(todayEt() + "T00:00:00Z") - Date.parse(t.end + "T00:00:00Z")) / 86400000);
      if (ageDays > 3) staleNote = "Stale: the forward ledger was last marked " + fmtDate(t.end) + ", " + plural(ageDays, "day") + " ago.";
    }
    var banner = el("p", "rp-banner " + (t.kind === "forward" ? "rp-banner-fwd" : "rp-banner-bt"),
      t.kind === "forward"
        ? "Forward paper test · recorded day by day from " + fmtDate(t.start) + " · latest mark " + fmtDate(t.end)
        : (t.label_note || "Historical backtest, not forward results") + " · " + fmtDate(t.start) + " to " + fmtDate(t.end));
    panel.append(banner);
    if (staleNote) panel.append(el("p", "perf-missing rp-stale", staleNote));
    panel.append(drawChart());
    panel.append(controls(function () { render(true); }));
    panel.append(statsGrid());
    panel.append(eventPanel());
    panel.append(eventList(function () { render(true); }));
    panel.append(gapsCard());
    root.append(panel);
    root.append(whyCard());

    var actions = el("p", "rp-actions");
    var copy = el("button", "btn-cta btn-cta-ghost", "Copy link to this replay");
    copy.type = "button";
    copy.addEventListener("click", function () { copyLink(copy); });
    actions.append(copy);
    var bots = el("a", "btn-cta btn-cta-ghost", "Open the full factsheet");
    bots.href = "bots.html?id=" + encodeURIComponent(data.id);
    actions.append(bots);
    root.append(actions);
    root.append(el("p", "disclaimer-line", data.disclaimer));

    root.querySelectorAll(".rp-marker").forEach(function (g) {
      function pick() { state.fill = g.getAttribute("data-fill"); render(true); var p = document.getElementById("rp-event"); if (p && !noScroll) p.scrollIntoView({ block: "nearest" }); }
      g.addEventListener("click", pick);
      g.addEventListener("keydown", function (e) { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); pick(); } });
    });
    if (window.siftChrome && window.siftChrome.refresh) window.siftChrome.refresh();
  }

  function fail(msg) {
    clear(root);
    root.append(el("p", "fm-error", msg));
  }

  function start() {
    readUrl();
    var src = (document.querySelector('script[src*="replay.js"]') || {}).src || "";
    var q = src.indexOf("?") >= 0 ? src.slice(src.indexOf("?")) : "";
    fetch("data/replay/" + encodeURIComponent(state.bot) + ".json" + q, { cache: "no-store" }).then(function (res) {
      if (!res.ok) throw new Error("HTTP " + res.status);
      return res.json();
    }).then(function (json) {
      data = json;
      render(true);
      if (!popBound) {
        popBound = true;
        window.addEventListener("popstate", function () { readUrl(); render(true); });
      }
    }).catch(function () {
      fail("This replay is not available. Check the bot id in the link, or open the Paper Bots page.");
    });
  }

  start();
})();
