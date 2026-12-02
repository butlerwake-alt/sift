/* Follow the Money: "Which disclosed trades paid off?" Presentation only.
   Reads data/disclosure_outcomes.json (built by tools/fm_outcomes.py). All return math is done there;
   this file filters, ranks, labels and draws. Research only, not financial advice. */
(function () {
  "use strict";

  var MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  var SOURCES = [
    { id: "all", label: "All sources" },
    { id: "congress", label: "Congress" },
    { id: "insiders", label: "Insiders (Form 4)" },
    { id: "funds", label: "13F funds" }
  ];
  var SIDES = [
    { id: "all", label: "Buys and sells" },
    { id: "buy", label: "Buys" },
    { id: "sell", label: "Sells" }
  ];
  var VIEWS = [
    { id: "buys", label: "Buys That Rose" },
    { id: "sales", label: "Sales Before a Drop" },
    { id: "exits", label: "Verified Profitable Exits" }
  ];
  var SOURCE_LABEL = { congress: "Congress", insiders: "Insider Form 4", funds: "13F fund" };
  var FEATURE_COUNT = 6;
  var TABLE_PAGE = 40;
  var NFA = "Past performance is not indicative of future results. Research, not advice. SIFT places no orders.";

  var doc = null;
  var state = { view: "buys", src: "all", side: "all", w: 20, story: null, shown: TABLE_PAGE };
  var byId = {};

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

  function clear(node) {
    while (node.firstChild) node.removeChild(node.firstChild);
  }

  function fmtDate(iso, withYear) {
    if (!iso || !/^\d{4}-\d{2}-\d{2}/.test(iso)) return "—";
    var y = iso.slice(0, 4), m = parseInt(iso.slice(5, 7), 10), d = parseInt(iso.slice(8, 10), 10);
    return MONTHS[m - 1] + " " + d + (withYear === false ? "" : ", " + y);
  }

  function pct(v, digits) {
    if (v == null || !isFinite(v)) return "—";
    var d = digits == null ? 1 : digits;
    var sign = v > 0.00049 ? "+" : v < -0.00049 ? "−" : "";
    return sign + (Math.abs(v) * 100).toFixed(d) + "%";
  }

  function money(v) {
    if (v == null || !isFinite(v)) return "—";
    return "$" + Number(v).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  }

  function tone(v) {
    if (v == null || !isFinite(v)) return "flat";
    return v > 0.0005 ? "up" : v < -0.0005 ? "down" : "flat";
  }

  function plural(n, word) {
    return n + " " + word + (n === 1 ? "" : "s");
  }

  function todayEt() {
    try {
      return new Intl.DateTimeFormat("en-CA", { timeZone: "America/New_York", year: "numeric", month: "2-digit", day: "2-digit" }).format(new Date());
    } catch (err) {
      return new Date().toISOString().slice(0, 10);
    }
  }

  function daysBetween(a, b) {
    return Math.round((Date.parse(b + "T00:00:00Z") - Date.parse(a + "T00:00:00Z")) / 86400000);
  }

  function asOfDay() {
    return (doc && (doc.latest_price_date || (doc.as_of || "").slice(0, 10))) || "";
  }

  function readUrl() {
    var q = new URLSearchParams(location.search);
    var view = q.get("view");
    state.view = VIEWS.some(function (v) { return v.id === view; }) ? view : "buys";
    var src = q.get("src");
    state.src = SOURCES.some(function (s) { return s.id === src; }) ? src : "all";
    var side = q.get("side");
    state.side = SIDES.some(function (s) { return s.id === side; }) ? side : "all";
    var w = parseInt(q.get("w"), 10);
    state.w = (doc && doc.windows || [5, 20, 60]).indexOf(w) >= 0 ? w : (doc && doc.default_window) || 20;
    state.story = q.get("story") || null;
  }

  function writeUrl(replace) {
    var q = new URLSearchParams();
    if (state.story) q.set("story", state.story);
    if (state.view !== "buys") q.set("view", state.view);
    if (state.src !== "all") q.set("src", state.src);
    if (state.side !== "all") q.set("side", state.side);
    if (state.w !== ((doc && doc.default_window) || 20) || state.story) q.set("w", String(state.w));
    var qs = q.toString();
    var url = location.pathname + (qs ? "?" + qs : "") + (location.hash && !state.story ? location.hash : "");
    if (url !== location.pathname + location.search + location.hash) {
      if (replace) history.replaceState(null, "", url);
      else history.pushState(null, "", url);
    }
  }

  function cellFor(e, w) {
    return (e.windows && e.windows[String(w)]) || { status: "insufficient", reason: "Window not scored." };
  }

  function pool() {
    return (doc.events || []).filter(function (e) {
      if (state.src !== "all" && e.source !== state.src) return false;
      if (state.side !== "all" && e.kind !== state.side) return false;
      return true;
    });
  }

  function isRecent(e) {
    var max = doc.feature_max_age_days || 120;
    var asOf = asOfDay();
    return !e.archived && asOf && e.public_date && daysBetween(e.public_date, asOf) <= max;
  }

  function ranked(view) {
    var want = view === "buys" ? "buy" : "sell";
    var rows = pool().filter(function (e) {
      if (e.kind !== want || !isRecent(e)) return false;
      var c = cellFor(e, state.w);
      if (c.status !== "scored" || !c.reported) return false;
      return want === "buy" ? c.reported.ret > 0 : c.reported.ret < 0;
    });
    rows.sort(function (a, b) {
      var ra = cellFor(a, state.w).reported.ret, rb = cellFor(b, state.w).reported.ret;
      if (ra !== rb) return want === "buy" ? rb - ra : ra - rb;
      return a.id < b.id ? -1 : 1;
    });
    return rows;
  }

  function counts() {
    var rows = pool();
    var c = { total: rows.length, scored: 0, insufficient: 0, excluded: 0 };
    rows.forEach(function (e) { c[cellFor(e, state.w).status] += 1; });
    return c;
  }

  function storyUrl(e, w) {
    var q = new URLSearchParams();
    q.set("story", e.id);
    q.set("w", String(w || state.w));
    return "follow_money.html?" + q.toString();
  }

  function absoluteUrl(path) {
    try { return new URL(path, location.href).href; } catch (err) { return path; }
  }

  function actionPhrase(e) {
    if (e.is_position_change) return "Position change: " + e.action_label.toLowerCase();
    return e.action_label;
  }

  function headline(e) {
    var t = "$" + e.ticker;
    if (e.is_position_change) return e.who + " " + e.action_label.toLowerCase() + " " + t;
    var verb = e.kind === "buy" ? "bought" : "sold";
    return e.who + " " + verb + " " + t;
  }

  function lagText(e) {
    if (e.lag_days == null) return "Not reported";
    if (e.lag_days === 0) return "Same day";
    return plural(e.lag_days, "day");
  }

  // ---- chart --------------------------------------------------------------------------

  function seriesFor(e) {
    var rows = (doc.prices && doc.prices[e.ticker]) || [];
    return rows.map(function (r) { return { d: r[0], c: r[1] }; });
  }

  function chartMarkers(e, cell) {
    var m = [];
    var latest = e.latest || {};
    var rep = cell && cell.reported;
    var mod = cell && cell.modeled;
    var entry = rep ? rep.entry_date : latest.reported_entry_date;
    if (entry) m.push({ key: "trade", label: e.is_position_change ? "Quarter-end" : "Reported trade", d: entry, px: rep ? rep.entry_px : null });
    m.push({ key: "filing", label: "Filed", d: e.public_date, px: null });
    var modEntry = mod ? mod.entry_date : (cell && cell.modeled_entry ? cell.modeled_entry.entry_date : latest.modeled_entry_date);
    if (modEntry) m.push({ key: "entry", label: "Modeled entry", d: modEntry, px: mod ? mod.entry_px : (cell && cell.modeled_entry ? cell.modeled_entry.entry_px : null) });
    if (rep && rep.exit_date) m.push({ key: "exit", label: state.w + "-session mark", d: rep.exit_date, px: rep.exit_px });
    return m;
  }

  function drawChart(e, cell) {
    var wrap = el("div", "fm-chart");
    var pts = seriesFor(e);
    if (pts.length < 3) {
      wrap.append(el("p", "meta", "Price chart unavailable: not enough daily closes on file."));
      return wrap;
    }
    var w = 360, h = 170, padL = 6, padR = 46, padT = 14, padB = 20;
    var t0 = Date.parse(pts[0].d + "T00:00:00Z"), t1 = Date.parse(pts[pts.length - 1].d + "T00:00:00Z");
    var span = t1 - t0 || 1;
    var min = Infinity, max = -Infinity;
    pts.forEach(function (p) { if (p.c < min) min = p.c; if (p.c > max) max = p.c; });
    var pad = (max - min) * 0.08 || max * 0.02 || 1;
    min -= pad; max += pad;
    function xOf(d) {
      var t = Date.parse(d + "T00:00:00Z");
      return padL + ((t - t0) / span) * (w - padL - padR);
    }
    function yOf(c) { return padT + (1 - (c - min) / (max - min)) * (h - padT - padB); }
    function closeOn(d) {
      var last = pts[0].c;
      for (var i = 0; i < pts.length; i++) {
        if (pts[i].d > d) break;
        last = pts[i].c;
      }
      return last;
    }

    var svg = svgEl("svg", {
      viewBox: "0 0 " + w + " " + h, "class": "fm-chart-svg", role: "img",
      "aria-label": "Daily closes for " + e.ticker + " with the reported trade, filing and modeled entry marked"
    });
    var poly = pts.map(function (p) { return xOf(p.d).toFixed(1) + "," + yOf(p.c).toFixed(1); }).join(" ");
    svg.appendChild(svgEl("polygon", {
      points: padL + "," + (h - padB) + " " + poly + " " + xOf(pts[pts.length - 1].d).toFixed(1) + "," + (h - padB),
      "class": "fm-chart-area"
    }));
    svg.appendChild(svgEl("polyline", { points: poly, "class": "fm-chart-line", fill: "none" }));

    var markers = chartMarkers(e, cell).filter(function (m) { return m.d >= pts[0].d && m.d <= pts[pts.length - 1].d; });
    markers.forEach(function (m) {
      var x = xOf(m.d);
      var y = yOf(m.px != null ? m.px : closeOn(m.d));
      var g = svgEl("g", { "class": "fm-marker fm-marker-" + m.key, tabindex: "0", role: "img" });
      var label = m.label + " " + fmtDate(m.d) + (m.px != null ? " · $" + Number(m.px).toFixed(2) : "");
      g.setAttribute("aria-label", label);
      var title = svgEl("title", {});
      title.textContent = label;
      g.appendChild(title);
      if (m.key === "filing") {
        g.appendChild(svgEl("line", { x1: x, x2: x, y1: padT - 4, y2: h - padB, "class": "fm-marker-rule" }));
        g.appendChild(svgEl("circle", { cx: x, cy: padT - 2, r: 5, "class": "fm-marker-dot" }));
      } else if (m.key === "entry") {
        g.appendChild(svgEl("rect", { x: x - 5, y: y - 5, width: 10, height: 10, transform: "rotate(45 " + x + " " + y + ")", "class": "fm-marker-dot" }));
      } else if (m.key === "exit") {
        g.appendChild(svgEl("circle", { cx: x, cy: y, r: 5, "class": "fm-marker-dot fm-marker-hollow" }));
      } else {
        g.appendChild(svgEl("circle", { cx: x, cy: y, r: 6, "class": "fm-marker-dot" }));
      }
      svg.appendChild(g);
    });

    var last = pts[pts.length - 1];
    var lbl = svgEl("text", { x: Math.min(xOf(last.d) + 5, w - 2), y: yOf(last.c) + 4, "class": "fm-chart-last" });
    lbl.textContent = "$" + (last.c >= 100 ? last.c.toFixed(0) : last.c.toFixed(2));
    svg.appendChild(lbl);
    [pts[0], last].forEach(function (p, i) {
      var t = svgEl("text", { x: i === 0 ? padL : w - padR, y: h - 5, "class": "fm-chart-axis", "text-anchor": i === 0 ? "start" : "end" });
      t.textContent = fmtDate(p.d, false);
      svg.appendChild(t);
    });
    wrap.appendChild(svg);

    var legend = el("ul", "fm-chart-legend");
    legend.setAttribute("aria-label", "Chart markers");
    markers.forEach(function (m) {
      var li = el("li");
      li.append(el("span", "fm-key fm-key-" + m.key));
      li.append(document.createTextNode(m.label + " " + fmtDate(m.d) + (m.px != null ? " · " + money(m.px) : "")));
      legend.append(li);
    });
    var missing = [];
    if (!markers.some(function (m) { return m.key === "entry"; })) missing.push("modeled entry (no session after the filing has closed yet)");
    if (!markers.some(function (m) { return m.key === "trade"; })) missing.push("reported-trade marker (no close on file for that date)");
    wrap.append(legend);
    if (missing.length) wrap.append(el("p", "meta fm-chart-missing", "Not marked: " + missing.join("; ") + "."));
    wrap.append(el("p", "meta fm-chart-note", "Daily adjusted closes" + (doc.price_source ? " from " + doc.price_source.replace(/\s*\(.*\)/, "") : "") + ". Last close " + fmtDate(last.d) + "."));
    return wrap;
  }

  // ---- cards --------------------------------------------------------------------------

  function chip(text, cls) {
    return el("span", "chip " + (cls || "chip-sector"), text);
  }

  function resultBlock(e, cell, view) {
    var box = el("div", "fm-results");
    var n = state.w;
    if (cell.status === "excluded") {
      box.append(el("p", "perf-missing", "Not scored: " + cell.reason));
      return box;
    }
    if (cell.status !== "scored") {
      box.append(el("p", "perf-missing", "Not enough data for " + n + " sessions. " + (cell.reason || "")));
      if (e.latest && e.latest.reported_ret != null) {
        box.append(el("p", "meta", "So far: " + pct(e.latest.reported_ret) + " after " + plural(e.latest.sessions_since_report, "session") + " (through " + fmtDate(e.latest.as_of) + "). Shown for context only, not scored."));
      }
      return box;
    }
    var rep = cell.reported;
    var isSell = e.kind === "sell";
    var row1 = el("div", "fm-result fm-result-" + tone(rep.ret));
    var lab1 = isSell
      ? "Price after the reported sale"
      : (e.is_position_change ? "Price since the quarter-end" : "Price after the reported buy");
    row1.append(el("span", "fm-result-label", lab1 + " · " + n + " sessions"));
    var big = el("strong", "fm-result-figure tone-" + tone(rep.ret), pct(rep.ret));
    row1.append(big);
    row1.append(el("span", "fm-result-sub", fmtDate(rep.entry_date) + " close " + money(rep.entry_px) + " → " + fmtDate(rep.exit_date) + " close " + money(rep.exit_px)));
    var tags = el("span", "fm-tags");
    tags.append(chip("Price-based estimate", "chip-hybrid"));
    if (isSell) tags.append(chip("Not realized profit", "chip-stale"));
    row1.append(tags);
    box.append(row1);

    var row2 = el("div", "fm-result fm-result-copy");
    if (cell.modeled) {
      var mod = cell.modeled;
      var key = isSell ? mod.ret_gross : mod.ret_net;
      row2.append(el("span", "fm-result-label", isSell ? "Price after the filing became public · " + n + " sessions" : "If you copied (hypothetical) · " + n + " sessions"));
      row2.append(el("strong", "fm-result-figure tone-" + tone(key), pct(key)));
      row2.append(el("span", "fm-result-sub", "Modeled entry " + fmtDate(mod.entry_date) + " close " + money(mod.entry_px) + " → " + fmtDate(mod.exit_date) + " close " + money(mod.exit_px) + (isSell ? "" : " · " + pct(mod.ret_gross) + " before the assumed 0.075% per-side fee")));
      var tags2 = el("span", "fm-tags");
      tags2.append(chip("Hypothetical", "chip-hybrid"));
      row2.append(tags2);
    } else {
      row2.append(el("span", "fm-result-label", isSell ? "Price after the filing became public" : "If you copied (hypothetical)"));
      row2.append(el("strong", "fm-result-figure tone-flat", "Unavailable"));
      row2.append(el("span", "fm-result-sub", cell.modeled_reason || "No modeled entry available."));
    }
    box.append(row2);
    return box;
  }

  function filingLinks(e) {
    var wrap = el("div", "fm-filings");
    var label = e.records.length > 1 ? "Original filings (" + e.records.length + " grouped records)" : "Original filing";
    wrap.append(el("span", "fm-filings-label", label));
    var list = el("ul", "fm-filing-list");
    e.records.forEach(function (r) {
      var li = el("li");
      var a = el("a", "", (e.records.length > 1 ? r.who.split(",")[0] + " · " : "") + "filed " + fmtDate(r.public_date));
      a.href = r.source_url;
      a.target = "_blank";
      a.rel = "noopener noreferrer";
      li.append(a);
      var extra = [];
      if (r.amount_range) extra.push(r.amount_range);
      if (r.shares && e.source === "insiders") extra.push(Number(r.shares).toLocaleString("en-US") + " sh" + (r.price ? " @ " + money(r.price) : ""));
      if (extra.length) li.append(el("span", "meta", " " + extra.join(" · ")));
      list.append(li);
    });
    wrap.append(list);
    return wrap;
  }

  function factGrid(e) {
    var dl = el("dl", "fm-facts");
    [
      ["Ticker", "$" + e.ticker + (e.issuer && e.issuer !== e.ticker ? " · " + e.issuer : "")],
      [e.source === "funds" ? "Fund" : "Person", e.who],
      ["Action", actionPhrase(e)],
      [e.trade_date_label, fmtDate(e.trade_date)],
      ["Public filing date", fmtDate(e.public_date) + (e.records.length > 1 ? " (earliest)" : "")],
      ["Disclosure lag", lagText(e)]
    ].forEach(function (pair) {
      var d = el("div");
      d.append(el("dt", "", pair[0]));
      d.append(el("dd", "", pair[1]));
      dl.append(d);
    });
    return dl;
  }

  function copyLink(e, btn) {
    var url = absoluteUrl(storyUrl(e));
    var label = btn.textContent;
    function done() { btn.textContent = "Link copied"; setTimeout(function () { btn.textContent = label; }, 1800); }
    if (window.siftChrome && window.siftChrome.copyText) window.siftChrome.copyText(url).then(done, function () { btn.textContent = "Copy failed"; });
    else if (navigator.clipboard) navigator.clipboard.writeText(url).then(done, function () { btn.textContent = "Copy failed"; });
  }

  function storyCard(e, opts) {
    opts = opts || {};
    var cell = cellFor(e, state.w);
    var article = el("article", "trade-story fm-story" + (opts.detail ? " fm-story-detail" : ""));
    article.id = "story-" + e.id;
    var head = el("div", "story-head");
    var av = el("span", "fm-avatar", e.initials || "?");
    av.setAttribute("aria-hidden", "true");
    head.append(av);
    var titles = el("div", "story-titles");
    var h = el(opts.detail ? "h2" : "h3", "story-headline");
    var link = el("a", "", headline(e));
    link.href = storyUrl(e);
    h.append(link);
    titles.append(h);
    var chips = el("p", "fm-chips");
    chips.append(chip(SOURCE_LABEL[e.source] || e.source));
    chips.append(chip(e.is_position_change ? "Position change" : (e.kind === "buy" ? "Buy" : "Sale"), e.kind === "buy" ? "chip-daily" : "chip-new"));
    if (e.archived) chips.append(chip("Older record", "chip-stale"));
    if (e.records.length > 1) chips.append(chip(e.records.length + " grouped filings"));
    titles.append(chips);
    head.append(titles);
    article.append(head);

    if (e.is_position_change) {
      article.append(el("p", "fm-note", "13F filings show positions at quarter-end, not trade dates. This is a reported position change; the actual trades happened at some point in the quarter."));
    }
    article.append(resultBlock(e, cell));
    if (cell.status === "scored" || (e.latest && e.latest.as_of)) article.append(drawChart(e, cell));
    if (cell.status === "scored") {
      article.append(el("p", "fm-obs", "Price observed through " + fmtDate(cell.reported.exit_date) + " close · return window: " + plural(state.w, "trading session") + "."));
    } else if (e.latest && e.latest.as_of) {
      article.append(el("p", "fm-obs", "Latest close on file: " + fmtDate(e.latest.as_of) + "."));
    }
    article.append(factGrid(e));
    article.append(filingLinks(e));

    var actions = el("div", "story-actions");
    var open = el("a", "btn-cta btn-cta-ghost story-follow", opts.detail ? "All stories" : "Open story");
    open.href = opts.detail ? "follow_money.html" : storyUrl(e);
    actions.append(open);
    var copy = el("button", "text-btn copy-btn", "Copy link");
    copy.type = "button";
    copy.addEventListener("click", function () { copyLink(e, copy); });
    actions.append(copy);
    article.append(actions);
    if (opts.detail) {
      article.append(windowSwitch(function () { rerender(); }));
      article.append(el("p", "story-disclaimer", NFA));
    }
    return article;
  }

  function windowSwitch(onChange) {
    var wrap = el("div", "fm-seg fm-seg-inline");
    wrap.setAttribute("role", "group");
    wrap.setAttribute("aria-label", "Return window");
    wrap.append(el("span", "fm-seg-label", "Window"));
    (doc.windows || [5, 20, 60]).forEach(function (n) {
      var b = el("button", "fm-seg-btn", n + " sessions");
      b.type = "button";
      b.setAttribute("aria-pressed", state.w === n ? "true" : "false");
      b.addEventListener("click", function () {
        state.w = n;
        writeUrl(true);
        onChange();
      });
      wrap.append(b);
    });
    return wrap;
  }

  // ---- controls -----------------------------------------------------------------------

  function segment(label, options, current, onPick) {
    var wrap = el("div", "fm-seg");
    wrap.setAttribute("role", "group");
    wrap.setAttribute("aria-label", label);
    wrap.append(el("span", "fm-seg-label", label));
    options.forEach(function (o) {
      var b = el("button", "fm-seg-btn", o.label);
      b.type = "button";
      b.dataset.value = o.id;
      b.setAttribute("aria-pressed", String(current) === String(o.id) ? "true" : "false");
      b.addEventListener("click", function () { onPick(o.id); });
      wrap.append(b);
    });
    return wrap;
  }

  function filters(onChange) {
    var bar = el("div", "fm-filters");
    bar.append(segment("Source", SOURCES, state.src, function (v) { state.src = v; state.shown = TABLE_PAGE; onChange(); }));
    bar.append(segment("Side", SIDES, state.side, function (v) { state.side = v; state.shown = TABLE_PAGE; onChange(); }));
    bar.append(segment("Return window", (doc.windows || [5, 20, 60]).map(function (n) { return { id: n, label: n + " sessions" }; }), state.w, function (v) {
      state.w = parseInt(v, 10);
      state.shown = TABLE_PAGE;
      onChange();
    }));
    return bar;
  }

  function tabs(onChange) {
    var bar = el("div", "fm-tabs");
    bar.setAttribute("role", "tablist");
    bar.setAttribute("aria-label", "Outcome views");
    VIEWS.forEach(function (v) {
      var b = el("button", "fm-tab", v.label);
      b.type = "button";
      b.setAttribute("role", "tab");
      b.id = "fm-tab-" + v.id;
      b.setAttribute("aria-selected", state.view === v.id ? "true" : "false");
      b.setAttribute("aria-controls", "fm-view-panel");
      b.addEventListener("click", function () { state.view = v.id; onChange(); });
      bar.append(b);
    });
    return bar;
  }

  function countsLine() {
    var c = counts();
    var p = el("p", "fm-counts");
    p.setAttribute("role", "status");
    var src = state.src === "all" ? "all sources" : (SOURCE_LABEL[state.src] || state.src);
    p.append(el("strong", "", c.scored + " scored"));
    p.append(document.createTextNode(" at " + state.w + " sessions · "));
    p.append(el("strong", "", c.insufficient + " without enough data"));
    p.append(document.createTextNode(" yet" + (c.excluded ? " · " + c.excluded + " excluded as likely data errors" : "") + " · " + c.total + " grouped events from " + src + (state.side === "all" ? "" : ", " + (state.side === "buy" ? "buys" : "sells") + " only") + "."));
    return p;
  }

  // ---- views --------------------------------------------------------------------------

  function emptyBox(title, text, actions) {
    var box = el("div", "fm-empty-state");
    box.append(el("h3", "", title));
    box.append(el("p", "", text));
    (actions || []).forEach(function (a) { box.append(a); });
    return box;
  }

  function resetButton(text, fn) {
    var b = el("button", "btn-cta btn-cta-ghost", text);
    b.type = "button";
    b.addEventListener("click", fn);
    return b;
  }

  function exitsView() {
    var wrap = el("div", "fm-exits");
    var ve = doc.verified_exits || { exits: [], audit: {} };
    if (ve.exits && ve.exits.length) {
      var grid = el("div", "story-grid");
      ve.exits.forEach(function (x) {
        var a = el("article", "trade-story fm-story");
        a.append(el("h3", "story-headline", "$" + x.ticker + " exit · " + fmtDate(x.sale_date)));
        a.append(el("p", "fm-result-figure tone-" + tone(x.realized_gain), money(x.realized_gain) + " realized"));
        a.append(el("p", "meta", "Proceeds " + money(x.proceeds) + " − cost basis " + money(x.cost_basis) + " on " + Number(x.shares).toLocaleString("en-US") + " matched shares."));
        grid.append(a);
      });
      wrap.append(grid);
      return wrap;
    }
    var audit = ve.audit || {};
    wrap.append(emptyBox(
      "No verified profitable exits yet",
      "A realized gain needs reliable records for both sides of the same shares: the purchase lots (cost basis) and the sale (proceeds), matched share for share. A ticker and a person name are not enough. " +
      "None of the disclosures SIFT tracks qualify today: Congress reports dollar ranges, 13F filings report quarter-end positions, and the Form 4 feed here carries open-market buys only.",
      []
    ));
    var dl = el("dl", "fm-facts fm-audit");
    [
      ["Disclosed sales examined", String(audit.sales_examined != null ? audit.sales_examined : "—")],
      ["With exact shares and sale price", String(audit.sales_with_exact_proceeds != null ? audit.sales_with_exact_proceeds : "—")],
      ["Purchase lots with exact cost", String(audit.buy_lots_with_exact_cost != null ? audit.buy_lots_with_exact_cost : "—")],
      ["Qualifying exits", String(audit.qualifying_exits != null ? audit.qualifying_exits : 0)]
    ].forEach(function (pair) {
      var d = el("div");
      d.append(el("dt", "", pair[0]));
      d.append(el("dd", "", pair[1]));
      dl.append(d);
    });
    wrap.append(dl);
    wrap.append(el("p", "meta", "Sales that were followed by a price drop are on the Sales Before a Drop tab. That is a price move after the sale, not profit the seller made."));
    return wrap;
  }

  function listView(view) {
    var rows = ranked(view);
    var wrap = el("div", "fm-list");
    if (!rows.length) {
      var conflict = (view === "buys" && state.side === "sell") || (view === "sales" && state.side === "buy");
      var actions = [];
      if (conflict) {
        actions.push(resetButton("Show buys and sells", function () { state.side = "all"; rerender(); }));
        wrap.append(emptyBox(view === "buys" ? "Buys That Rose lists buys" : "Sales Before a Drop lists sells",
          "The side filter is set to " + (state.side === "buy" ? "buys" : "sells") + " only, so this view has nothing to show.", actions));
        return wrap;
      }
      var c = counts();
      var why = c.scored
        ? "Of " + c.scored + " scored events at " + state.w + " sessions, none " + (view === "buys" ? "rose" : "fell") + " in this selection."
        : "No event in this selection has " + state.w + " completed sessions of prices yet (" + c.insufficient + " are still waiting).";
      if (state.src !== "all") actions.push(resetButton("All sources", function () { state.src = "all"; rerender(); }));
      if (state.w !== 5) actions.push(resetButton("Try 5 sessions", function () { state.w = 5; rerender(); }));
      wrap.append(emptyBox("Nothing to show for these filters", why + " Featured stories use filings made public within the last " + (doc.feature_max_age_days || 120) + " days; older filings are in the full list.", actions));
      return wrap;
    }
    var top = rows.slice(0, FEATURE_COUNT);
    var grid = el("div", "story-grid");
    top.forEach(function (e, i) {
      var card = storyCard(e);
      if (i === 0 && !state.story && view === "buys") card.classList.add("is-first-featured");
      grid.append(card);
    });
    wrap.append(grid);
    wrap.append(el("p", "meta fm-rank-note",
      "Showing " + top.length + " of " + rows.length + " qualifying stories, ranked by " +
      (view === "buys" ? "the largest rise" : "the largest decline") + " in the " + state.w + " sessions after the reported " +
      (view === "buys" ? "buy" : "sale") + ". The “if you copied” figure is separate and often smaller. Losing and flat outcomes are in the full list below."));
    return wrap;
  }

  function panel() {
    var p = el("div", "fm-view-panel");
    p.id = "fm-view-panel";
    p.setAttribute("role", "tabpanel");
    p.setAttribute("aria-labelledby", "fm-tab-" + state.view);
    if (state.view === "exits") p.append(exitsView());
    else p.append(listView(state.view));
    return p;
  }

  // ---- all disclosures ----------------------------------------------------------------

  function outcomeCell(e) {
    var c = cellFor(e, state.w);
    if (c.status === "excluded") return { text: "Excluded", cls: "tone-flat", title: c.reason };
    if (c.status !== "scored") return { text: "Not enough data", cls: "tone-flat", title: c.reason };
    return { text: pct(c.reported.ret), cls: "tone-" + tone(c.reported.ret), title: "Close-to-close, " + state.w + " sessions" };
  }

  function copyCell(e) {
    var c = cellFor(e, state.w);
    if (c.status !== "scored") return { text: "—", cls: "tone-flat" };
    if (e.kind === "sell") {
      return c.modeled ? { text: pct(c.modeled.ret_gross), cls: "tone-" + tone(c.modeled.ret_gross) } : { text: "Unavailable", cls: "tone-flat" };
    }
    return c.modeled ? { text: pct(c.modeled.ret_net), cls: "tone-" + tone(c.modeled.ret_net) } : { text: "Unavailable", cls: "tone-flat" };
  }

  function allDisclosures(onChange) {
    var section = el("section", "fm-all");
    section.id = "all-disclosures";
    section.append(el("h2", "", "All disclosures"));
    section.append(el("p", "lede-tight", "Every grouped event with its outcome at " + state.w + " sessions, winners, losers and flat. Same filters as above. Sells show the price change after the sale; positive means the price rose after they sold."));
    var rows = pool().slice().sort(function (a, b) {
      if (a.public_date !== b.public_date) return a.public_date < b.public_date ? 1 : -1;
      return a.id < b.id ? -1 : 1;
    });
    if (!rows.length) {
      section.append(emptyBox("No disclosures match", "Try a different source or side.", []));
      return section;
    }
    var wrap = el("div", "rtable fm-all-table");
    wrap.tabIndex = 0;
    var table = el("table");
    var thead = el("thead");
    var hr = el("tr");
    ["Filed", "Ticker", "Who", "Action", "Trade date", "Lag", "Price after reported trade", "If copied (hyp.)", ""].forEach(function (t) {
      var th = el("th", "", t);
      th.scope = "col";
      hr.append(th);
    });
    thead.append(hr);
    table.append(thead);
    var tbody = el("tbody");
    rows.slice(0, state.shown).forEach(function (e) {
      var tr = el("tr");
      tr.append(el("td", "", fmtDate(e.public_date, false)));
      tr.append(el("td", "", "$" + e.ticker));
      tr.append(el("td", "", e.who));
      tr.append(el("td", "", e.is_position_change ? actionPhrase(e) : e.action_label));
      tr.append(el("td", "", (e.is_position_change ? "Q-end " : "") + fmtDate(e.trade_date, false)));
      tr.append(el("td", "", lagText(e)));
      var o = outcomeCell(e);
      var tdO = el("td", o.cls, o.text);
      if (o.title) tdO.title = o.title;
      tr.append(tdO);
      var cc = copyCell(e);
      tr.append(el("td", cc.cls, cc.text));
      var tdL = el("td");
      var a = el("a", "", "Open");
      a.href = storyUrl(e);
      a.setAttribute("aria-label", "Open story: " + headline(e));
      tdL.append(a);
      tr.append(tdL);
      tbody.append(tr);
    });
    table.append(tbody);
    wrap.append(table);
    section.append(wrap);
    if (rows.length > state.shown) {
      var more = el("button", "btn-cta btn-cta-ghost", "Show more (" + (rows.length - state.shown) + " left)");
      more.type = "button";
      more.addEventListener("click", function () { state.shown += TABLE_PAGE; onChange(); });
      section.append(more);
    }
    section.append(el("p", "meta", "Not financial advice. Grouped records keep every original filing link on the story page."));
    return section;
  }

  function method() {
    var d = el("details", "fm-method");
    d.append(el("summary", "", "How these numbers are calculated"));
    var c = doc.conventions || {};
    ["price", "reported", "modeled", "sales", "exits", "grouping"].forEach(function (k) {
      if (c[k]) d.append(el("p", "", c[k]));
    });
    d.append(el("p", "", "Window: " + (doc.windows || []).join(", ") + " trading sessions. Fee assumption: " + ((doc.fee_per_side || 0) * 100).toFixed(3) + "% per side on hypothetical copy returns only. Prices through " + fmtDate(asOfDay()) + ". Unsupported values are shown as unavailable, never filled in."));
    d.append(el("p", "", "Stable links: each story id comes from the underlying event, so follow_money.html?story=<id> keeps opening the same story after the feed rolls. Link previews that do not run scripts show the generic Follow the Money preview."));
    return d;
  }

  // ---- page ---------------------------------------------------------------------------

  var mountNode = null;
  var popBound = false;

  function setShareMeta(e) {
    function set(sel, attr, val) {
      var n = document.querySelector(sel);
      if (n) n.setAttribute(attr, val);
    }
    if (!e) return;
    var cell = cellFor(e, state.w);
    var tail = cell.status === "scored" ? " " + pct(cell.reported.ret) + " in " + state.w + " sessions after the " + (e.kind === "buy" ? "reported buy" : "reported sale") + " (price-based estimate)." : "";
    var title = headline(e) + " · SIFT Follow the Money";
    var desc = headline(e) + ", reported " + fmtDate(e.trade_date) + ", filed " + fmtDate(e.public_date) + "." + tail + " Research only, not advice.";
    document.title = title;
    set('meta[name="description"]', "content", desc);
    set('meta[property="og:title"]', "content", title);
    set('meta[property="og:description"]', "content", desc);
    set('meta[name="twitter:title"]', "content", title);
    set('meta[name="twitter:description"]', "content", desc);
    set('meta[property="og:url"]', "content", absoluteUrl(storyUrl(e)));
    set('link[rel="canonical"]', "href", absoluteUrl(storyUrl(e)));
  }

  function renderDetail(node) {
    var e = byId[state.story];
    var box = el("div", "fm-detail");
    box.id = "story";
    if (!e) {
      box.append(emptyBox("This story is not in the current data", "The id “" + state.story + "” is not in the feed. It may have rolled off before it was archived. Showing the current featured stories instead.", [
        (function () { var a = el("a", "btn-cta btn-cta-ghost", "Back to all stories"); a.href = "follow_money.html"; return a; })()
      ]));
      node.append(box);
      return false;
    }
    setShareMeta(e);
    box.append(storyCard(e, { detail: true }));
    node.append(box);
    return true;
  }

  function rerender(skipUrl) {
    if (!mountNode) return;
    if (!skipUrl) writeUrl(true);
    clear(mountNode);
    document.body.classList.toggle("fm-story-mode", !!(state.story && byId[state.story]));
    var head = el("div", "fm-featured-head");
    var titles = el("div");
    titles.append(el("p", "desk-label", "Follow the Money · outcomes"));
    titles.append(el("h2", "", "Which disclosed trades paid off?"));
    titles.append(el("p", "lede-tight", "Prices after public trades and filings, with the lag between them. Price-based estimates and hypotheticals, not results anyone earned."));
    head.append(titles);
    var viewAll = el("a", "btn-cta btn-cta-ghost fm-view-all", "View all disclosures");
    viewAll.href = "#all-disclosures";
    head.append(viewAll);
    mountNode.append(head);
    var fresh = el("p", "fm-fresh");
    var through = asOfDay();
    var behind = through ? daysBetween(through, todayEt()) : null;
    fresh.append(document.createTextNode("Prices through " + fmtDate(through) + " close · outcomes built " + fmtDate((doc.as_of || "").slice(0, 10)) + ". "));
    if (behind != null && behind > 4) {
      fresh.classList.add("is-stale");
      fresh.append(el("strong", "", "Stale: the newest price on file is " + plural(behind, "day") + " old, so recent filings may show too little price history."));
    }
    mountNode.append(fresh);
    if (state.story) renderDetail(mountNode);
    mountNode.append(filters(function () { rerender(); }));
    mountNode.append(tabs(function () { rerender(); }));
    mountNode.append(countsLine());
    mountNode.append(panel());
    mountNode.append(method());
    var all = allDisclosures(function () { rerender(true); });
    mountNode.append(all);
    if (window.siftChrome && window.siftChrome.refresh) window.siftChrome.refresh();
  }

  function mount(root, outcomesDoc) {
    doc = outcomesDoc;
    byId = {};
    (doc.events || []).forEach(function (e) { byId[e.id] = e; });
    readUrl();
    var section = el("section", "fm-stories fm-featured");
    section.id = "trade-stories";
    root.append(section);
    mountNode = section;
    rerender(true);
    if (state.story && byId[state.story]) {
      var target = document.getElementById("story");
      if (target && !location.hash) target.scrollIntoView({ block: "start" });
    }
    if (!popBound) {
      popBound = true;
      window.addEventListener("popstate", function () {
        if (!mountNode || !document.body.contains(mountNode)) return;
        readUrl();
        rerender(true);
      });
    }
  }

  window.SiftOutcomes = { mount: mount, rankedFor: function (view, w, src, side) {
    var save = { view: state.view, w: state.w, src: state.src, side: state.side };
    state.w = w; state.src = src || "all"; state.side = side || "all";
    var out = ranked(view);
    state.w = save.w; state.src = save.src; state.side = save.side;
    return out;
  }, setDoc: function (d) { doc = d; } };
})();
