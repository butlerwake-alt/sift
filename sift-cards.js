/* Shared renderers for trade-story cards, hero tiles and Follow the Money copy-bot cards.
   Every figure comes from data/trade_stories.json or data/follow_money_bots.json. Paper only. */
(function () {
  "use strict";

  var NFA = "Paper trading, not financial advice. Past performance is not indicative of future results.";
  var FOLLOW_KEY = "sift.followMoney.v1";
  var SEEN_KEY = "sift.seenStories.v1";
  var MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  var SECTION_LABELS = { insiders: "Insider", congress: "Congress", funds: "Fund 13F", crypto: "Crypto" };
  var chartSeq = 0;

  function esc(s) {
    return String(s == null ? "" : s)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }
  function num(v) { return typeof v === "number" && isFinite(v); }
  function tone(v) {
    if (!num(v)) return "flat";
    if (v > 0.0005) return "up";
    if (v < -0.0005) return "down";
    return "flat";
  }
  function pct(v, digits) {
    if (!num(v)) return "n/a";
    var sign = v > 0.0005 ? "+" : v < -0.0005 ? "−" : "";
    return sign + (Math.abs(v) * 100).toFixed(digits == null ? 1 : digits) + "%";
  }
  function pts(v) {
    if (!num(v)) return "n/a";
    var sign = v > 0.00005 ? "+" : v < -0.00005 ? "−" : "";
    return sign + (Math.abs(v) * 100).toFixed(2) + " pts";
  }
  function money(v) {
    if (!num(v)) return "n/a";
    return "$" + Number(v).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  }
  function shortDate(iso) {
    var m = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(iso || ""));
    return m ? MONTHS[+m[2] - 1] + " " + (+m[3]) : "";
  }
  function plural(n, word) { return n + " " + word + (n === 1 ? "" : "s"); }

  /* ---------- follow list (browser-only, same store as follow_money.html) ---------- */
  var follows = {
    load: function () {
      try {
        var rows = JSON.parse(localStorage.getItem(FOLLOW_KEY) || "[]");
        return Array.isArray(rows) ? rows : [];
      } catch (err) { return []; }
    },
    has: function (id) {
      return follows.load().some(function (row) { return row.id === id; });
    },
    toggle: function (id, label, section) {
      var rows = follows.load();
      var on = rows.some(function (row) { return row.id === id; });
      rows = on
        ? rows.filter(function (row) { return row.id !== id; })
        : rows.concat([{ id: id, label: label || id, section: section || "" }]);
      try { localStorage.setItem(FOLLOW_KEY, JSON.stringify(rows)); } catch (err) {}
      return !on;
    },
    paintButton: function (btn, on) {
      btn.classList.toggle("is-on", on);
      btn.setAttribute("aria-pressed", on ? "true" : "false");
      var who = btn.getAttribute("data-follow-label") || "this trader";
      btn.textContent = on ? "Following ✓" : "Follow";
      btn.setAttribute("aria-label", (on ? "Unfollow " : "Follow ") + who);
    },
    /* Click handling for pages that do not have their own follow handler. */
    bind: function (root) {
      root.addEventListener("click", function (event) {
        var btn = event.target.closest && event.target.closest(".story-follow-btn");
        if (!btn) return;
        var id = btn.getAttribute("data-follow-id");
        if (!id) return;
        var on = follows.toggle(id, btn.getAttribute("data-follow-label"), btn.getAttribute("data-follow-section"));
        root.querySelectorAll('.story-follow-btn[data-follow-id="' + id.replace(/"/g, "") + '"]').forEach(function (b) {
          follows.paintButton(b, on);
        });
      });
    }
  };

  /* ---------- "new since your last visit" (browser-only) ---------- */
  function seenState(stories) {
    var known = null;
    try { known = JSON.parse(localStorage.getItem(SEEN_KEY) || "null"); } catch (err) {}
    var ids = stories.map(function (s) { return s.id; });
    var fresh = {};
    if (Array.isArray(known)) {
      ids.forEach(function (id) { if (known.indexOf(id) < 0) fresh[id] = true; });
    }
    try { localStorage.setItem(SEEN_KEY, JSON.stringify(ids)); } catch (err) {}
    return fresh;
  }

  /* ---------- charts ---------- */
  function indexAtOrAfter(points, iso) {
    for (var i = 0; i < points.length; i++) if (points[i].d >= iso) return i;
    return points.length - 1;
  }

  function clean(points) {
    return (points || []).filter(function (p) { return p && num(p.c) && p.d; });
  }

  /* Price path with an arrow on the trade date and a tick on the filing date. */
  function storyChartSvg(chart, story, mini) {
    var pts = clean(chart && chart.points);
    if (pts.length < 2) return '<p class="meta chart-empty">Chart unavailable</p>';
    var w = mini ? 132 : 340, h = mini ? 52 : 150;
    var padL = 6, padR = mini ? 6 : 54, padT = mini ? 12 : 30, padB = mini ? 6 : 22;
    var min = Infinity, max = -Infinity;
    pts.forEach(function (p) { if (p.c < min) min = p.c; if (p.c > max) max = p.c; });
    var span = max - min || 1;
    var xy = pts.map(function (p, i) {
      return {
        x: padL + (i / (pts.length - 1)) * (w - padL - padR),
        y: padT + (1 - (p.c - min) / span) * (h - padT - padB),
        d: p.d, c: p.c
      };
    });
    var line = xy.map(function (p) { return p.x.toFixed(1) + "," + p.y.toFixed(1); }).join(" ");
    var base = (h - padB).toFixed(1);
    var area = xy[0].x.toFixed(1) + "," + base + " " + line + " " + xy[xy.length - 1].x.toFixed(1) + "," + base;
    var gid = "sg" + (++chartSeq);
    var ti = indexAtOrAfter(pts, chart.trade_date || story.trade_date);
    var t = xy[ti];
    var label = "Price path for " + (story.ticker || "ticker") + " from " + shortDate(pts[0].d) + " to " + shortDate(pts[pts.length - 1].d) +
      ". Trade on " + shortDate(chart.trade_date || story.trade_date) + " at " + money(chart.trade_price) + "; latest " + money(chart.latest_price) + ".";
    var s = '<svg class="story-chart-svg" viewBox="0 0 ' + w + " " + h + '" role="img" aria-label="' + esc(label) + '" preserveAspectRatio="xMidYMid meet">' +
      '<defs><linearGradient id="' + gid + '" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="currentColor" stop-opacity="0.30"/><stop offset="100%" stop-color="currentColor" stop-opacity="0.02"/></linearGradient></defs>' +
      '<polygon points="' + area + '" fill="url(#' + gid + ')"/>' +
      '<polyline points="' + line + '" fill="none" stroke="currentColor" stroke-width="' + (mini ? 1.8 : 2.2) + '" stroke-linejoin="round" stroke-linecap="round"/>';

    if (!mini && story.public_date) {
      var fi = indexAtOrAfter(pts, story.public_date);
      var f = xy[fi];
      if (fi !== ti || story.public_date !== story.trade_date) {
        s += '<line x1="' + f.x.toFixed(1) + '" y1="' + f.y.toFixed(1) + '" x2="' + f.x.toFixed(1) + '" y2="' + (h - padB) + '" class="chart-filed" stroke-dasharray="2 3"/>' +
          '<circle cx="' + f.x.toFixed(1) + '" cy="' + f.y.toFixed(1) + '" r="3.2" class="chart-filed-dot"/>' +
          '<text x="' + Math.min(Math.max(f.x, 22), w - padR - 14).toFixed(1) + '" y="' + (h - 6) + '" text-anchor="middle" class="chart-axis chart-filed-label">Filed ' + esc(shortDate(story.public_date)) + "</text>";
      }
    }

    var arrowTop = Math.max(mini ? 2 : 4, t.y - (mini ? 12 : 22));
    var tipY = t.y - (mini ? 3.5 : 5.5);
    var half = mini ? 3 : 5;
    s += '<line x1="' + t.x.toFixed(1) + '" y1="' + arrowTop.toFixed(1) + '" x2="' + t.x.toFixed(1) + '" y2="' + (tipY - (mini ? 3 : 5)).toFixed(1) + '" stroke="currentColor" stroke-width="' + (mini ? 1.4 : 2) + '" stroke-linecap="round"/>' +
      '<polygon points="' + t.x.toFixed(1) + "," + tipY.toFixed(1) + " " + (t.x - half).toFixed(1) + "," + (tipY - half * 1.5).toFixed(1) + " " + (t.x + half).toFixed(1) + "," + (tipY - half * 1.5).toFixed(1) + '" fill="currentColor"/>' +
      '<circle cx="' + t.x.toFixed(1) + '" cy="' + t.y.toFixed(1) + '" r="' + (mini ? 2.6 : 4.2) + '" fill="currentColor" class="chart-dot"/>';
    if (!mini) {
      var anchor = t.x < 52 ? "start" : t.x > w - padR - 40 ? "end" : "middle";
      var lx = anchor === "start" ? Math.max(t.x - 6, 2) : anchor === "end" ? Math.min(t.x + 6, w - 2) : t.x;
      s += '<text x="' + lx.toFixed(1) + '" y="' + Math.max(arrowTop - 4, 10).toFixed(1) + '" text-anchor="' + anchor + '" class="chart-trade-label">Trade ' + esc(shortDate(chart.trade_date || story.trade_date)) + "</text>";
      var last = xy[xy.length - 1];
      var px = money(chart.latest_price != null ? chart.latest_price : last.c);
      if (px.length > 8) px = "$" + Number(chart.latest_price != null ? chart.latest_price : last.c).toFixed(0);
      s += '<text x="' + Math.min(last.x + 6, w - 2).toFixed(1) + '" y="' + (last.y + 4).toFixed(1) + '" class="story-px-label">' + esc(px) + "</text>";
      s += '<text x="' + padL + '" y="' + (h - 6) + '" class="chart-axis" text-anchor="start">' + esc(shortDate(pts[0].d)) + "</text>";
    }
    return s + "</svg>";
  }

  /* Bot equity vs benchmark. Series values come straight from the bot's curves. */
  function equityChartSvg(bot) {
    var a = (bot.equity_curve || []).filter(function (p) { return num(p.equity); });
    var b = (bot.benchmark_curve || []).filter(function (p) { return num(p.equity); });
    if (a.length < 2 && b.length < 2) return '<p class="meta chart-empty">Chart starts after the second daily mark</p>';
    var w = 320, h = 120, padL = 6, padR = 6, padT = 10, padB = 18;
    var all = a.concat(b).map(function (p) { return p.equity; });
    var min = Math.min.apply(null, all), max = Math.max.apply(null, all);
    var span = max - min || 1;
    var dates = (a.length >= b.length ? a : b).map(function (p) { return p.date; });
    function path(series) {
      if (series.length < 2) return "";
      return series.map(function (p, i) {
        var x = padL + (i / (series.length - 1)) * (w - padL - padR);
        var y = padT + (1 - (p.equity - min) / span) * (h - padT - padB);
        return x.toFixed(1) + "," + y.toFixed(1);
      }).join(" ");
    }
    var label = "Paper equity curve against the SPY buy-and-hold benchmark, " + shortDate(dates[0]) + " to " + shortDate(dates[dates.length - 1]) + ".";
    return '<svg class="bot-chart-svg" viewBox="0 0 ' + w + " " + h + '" role="img" aria-label="' + esc(label) + '">' +
      '<line x1="' + padL + '" x2="' + (w - padR) + '" y1="' + (h - padB) + '" y2="' + (h - padB) + '" class="chart-baseline"/>' +
      (b.length > 1 ? '<polyline class="line-bench" points="' + path(b) + '" fill="none" stroke-width="2" stroke-dasharray="5 4" stroke-linecap="round" stroke-linejoin="round"/>' : "") +
      (a.length > 1 ? '<polyline class="line-bot" points="' + path(a) + '" fill="none" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/>' : "") +
      '<text x="' + padL + '" y="' + (h - 4) + '" class="chart-axis" text-anchor="start">' + esc(shortDate(dates[0])) + "</text>" +
      '<text x="' + (w - padR) + '" y="' + (h - 4) + '" class="chart-axis" text-anchor="end">' + esc(shortDate(dates[dates.length - 1])) + "</text></svg>";
  }

  /* Tiny path for hero tiles and the best-bot tile: values only. */
  function sparkSvg(values, toneName) {
    values = (values || []).filter(num);
    if (values.length < 2) return '<span class="spark-empty">awaiting marks</span>';
    var step = Math.max(1, Math.ceil(values.length / 48));
    var v = values.filter(function (_, i) { return i % step === 0 || i === values.length - 1; });
    var w = 132, h = 52, pad = 5;
    var min = Math.min.apply(null, v), max = Math.max.apply(null, v), span = max - min || 1;
    var line = v.map(function (val, i) {
      return (pad + (i / (v.length - 1)) * (w - 2 * pad)).toFixed(1) + "," + (pad + (1 - (val - min) / span) * (h - 2 * pad)).toFixed(1);
    }).join(" ");
    var gid = "sg" + (++chartSeq);
    var area = pad + "," + (h - pad) + " " + line + " " + (w - pad) + "," + (h - pad);
    return '<svg class="story-chart-svg tone-' + toneName + '" viewBox="0 0 ' + w + " " + h + '" aria-hidden="true"><defs><linearGradient id="' + gid + '" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="currentColor" stop-opacity="0.30"/><stop offset="100%" stop-color="currentColor" stop-opacity="0.02"/></linearGradient></defs>' +
      '<polygon points="' + area + '" fill="url(#' + gid + ')"/><polyline points="' + line + '" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linejoin="round" stroke-linecap="round"/></svg>';
  }

  /* Charts below the fold draw only when scrolled near, so the first screen stays light. */
  var lazyStore = [];
  var lazyObserver = null;
  function drawLazy(node) {
    var rec = lazyStore[+node.getAttribute("data-lazy-chart")];
    if (!rec || node.getAttribute("data-drawn") === "1") return;
    node.innerHTML = rec.draw();
    node.setAttribute("data-drawn", "1");
    node.classList.remove("is-lazy");
  }
  function lazyChartHost(cls, drawFn) {
    var i = lazyStore.push({ draw: drawFn }) - 1;
    return '<div class="' + cls + ' is-lazy" data-lazy-chart="' + i + '"></div>';
  }
  function activateLazy(root) {
    var nodes = (root || document).querySelectorAll("[data-lazy-chart]:not([data-drawn])");
    if (!nodes.length) return;
    if (!("IntersectionObserver" in window)) {
      nodes.forEach(drawLazy);
      return;
    }
    if (!lazyObserver) {
      lazyObserver = new IntersectionObserver(function (entries) {
        entries.forEach(function (entry) {
          if (!entry.isIntersecting) return;
          lazyObserver.unobserve(entry.target);
          drawLazy(entry.target);
        });
      }, { rootMargin: "300px 0px" });
    }
    nodes.forEach(function (n) { lazyObserver.observe(n); });
  }

  /* ---------- stories ---------- */
  function sectionLabel(story) { return SECTION_LABELS[story.section] || "Disclosure"; }
  function isSell(story) { return story.action_kind === "sell"; }
  function nounOf(story) { return story.action_kind === "sell" ? "sale" : story.action_kind === "buy" ? "buy" : "trade"; }
  function followIdOf(story) { return "trader:" + (story.trader_id || story.who_short || story.id); }
  function toneOfStory(story) {
    /* A sale is "good" when the price fell afterward (loss avoided); win_score already encodes that. */
    return tone(num(story.win_score) ? story.win_score : story.return_from_trade);
  }

  function followButton(story, extraClass) {
    var id = followIdOf(story);
    var on = follows.has(id);
    return '<button type="button" class="follow-btn story-follow-btn ' + (extraClass || "") + (on ? " is-on" : "") + '" data-follow-id="' + esc(id) +
      '" data-follow-label="' + esc(story.who_short || story.who || "trader") + '" data-follow-section="' + esc(story.section || "") +
      '" aria-pressed="' + (on ? "true" : "false") + '" aria-label="' + (on ? "Unfollow " : "Follow ") + esc(story.who_short || "trader") + '">' + (on ? "Following ✓" : "Follow") + "</button>";
  }

  function stats(story) {
    var sell = isSell(story);
    var tradeLabel = (sell ? "Stock move since their " : "Since their ") + shortDate(story.trade_date) + " " + nounOf(story);
    var copyLabel = "If copied on filing date (" + shortDate(story.public_date) + ")";
    var avoided = sell && num(story.win_score) && story.win_score > 0.0005;
    return '<dl class="story-stats">' +
      '<div class="stat stat-' + tone(sell ? -story.return_from_trade : story.return_from_trade) + '"><dt>' + esc(tradeLabel) + "</dt><dd>" + esc(pct(story.return_from_trade)) + "</dd></div>" +
      '<div class="stat stat-' + tone(sell ? -story.return_from_disclosure : story.return_from_disclosure) + '"><dt>' + esc(copyLabel) + "</dt><dd>" + esc(pct(story.return_from_disclosure)) + "</dd></div>" +
      "</dl>" + (avoided ? '<p class="story-avoided">Price fell after the sale: a loss avoided.</p>' : "");
  }

  function storyCard(story, opts) {
    opts = opts || {};
    var lag = story.disclosure_lag_days;
    var meta = [story.who, story.entity].filter(function (x, i, a) { return x && a.indexOf(x) === i; }).join(" · ");
    var chartHtml = lazyChartHost("story-chart tone-" + toneOfStory(story), function () {
      return storyChartSvg(story.chart || {}, story, false);
    });
    return '<article class="trade-story tone-' + toneOfStory(story) + '" id="' + esc(story.id) + '" data-trader="' + esc(story.trader_id || "") + '">' +
      '<div class="story-head"><span class="fm-avatar" aria-hidden="true">' + esc(story.initials || "?") + "</span>" +
      '<div class="story-titles"><p class="story-kicker"><span class="chip chip-section">' + esc(sectionLabel(story)) + "</span>" +
      (opts.isNew ? '<span class="chip chip-new-story">New since your last visit</span>' : "") + "</p>" +
      '<h3 class="story-headline">' + esc(story.headline) + "</h3>" +
      '<p class="story-meta">' + esc(meta) + "</p></div></div>" +
      chartHtml + stats(story) +
      '<p class="story-lag">' + (lag != null ? "Filed " + plural(lag, "day") + " after the trade" : "") +
      (story.days_since_trade != null ? (lag != null ? " · " : "") + plural(story.days_since_trade, "day") + " since the trade" : "") + "</p>" +
      '<div class="story-actions">' + followButton(story) +
      (story.trader_id ? '<a class="text-btn" href="follow_money.html#trader=' + encodeURIComponent(story.trader_id) + '">All their trades</a>' : "") +
      (story.source_url ? '<a class="text-btn" href="' + esc(story.source_url) + '" target="_blank" rel="noopener noreferrer">Filing</a>' : "") + "</div>" +
      '<p class="story-disclaimer">' + esc(NFA) + "</p></article>";
  }

  /* Compact tile for the homepage hero. */
  function storyTile(story, opts) {
    opts = opts || {};
    var sell = isSell(story);
    var big = story.return_from_disclosure;
    var bigTone = tone(sell ? -big : big);
    var line = sell ? "Stock move since filing (" + shortDate(story.public_date) + ")" : "If copied on filing day (" + shortDate(story.public_date) + ")";
    var sub = (sell ? "Stock " : "") + pct(story.return_from_trade) + " since their " + shortDate(story.trade_date) + " " + nounOf(story);
    return '<a class="win-tile tone-' + bigTone + '" href="#' + esc(story.id) + '" aria-label="' + esc(story.headline + ". " + line + " " + pct(big)) + '">' +
      '<span class="win-tile-top"><span class="fm-avatar fm-avatar-sm" aria-hidden="true">' + esc(story.initials || "?") + '</span><span class="win-tile-who">' + esc(story.who_short || story.who) +
      '<small>' + esc(sectionLabel(story)) + " · $" + esc(story.ticker) + "</small></span></span>" +
      '<span class="win-tile-body"><span class="win-num">' + esc(pct(big, 1)) + '</span><span class="win-spark tone-' + bigTone + '">' +
      storyChartSvg(story.chart || {}, story, true) + "</span></span>" +
      '<span class="win-label">' + esc(line) + "</span>" +
      '<span class="win-sub">' + esc(sub) + "</span>" +
      (opts.isNew ? '<span class="chip chip-new-story">New</span>' : "") + "</a>";
  }

  /* ---------- Follow the Money copy bots ---------- */
  function holdingsOf(bot) {
    var d = bot.latest_decision || {};
    var positions = d.positions || {};
    var names = Object.keys(positions);
    return { names: names, positions: positions, cash: d.cash };
  }
  function inCash(bot) {
    var h = holdingsOf(bot);
    return !h.names.length && (/cash/i.test(String(bot.status || "")) || (num(bot.exposure) && bot.exposure < 0.005));
  }
  function ruleAbout(bot, re) {
    var rules = bot.rules || [];
    for (var i = 0; i < rules.length; i++) if (re.test(rules[i])) return rules[i];
    return "";
  }

  function fmBotCard(bot, opts) {
    opts = opts || {};
    var cash = inCash(bot);
    var h = holdingsOf(bot);
    var ret = bot.return, bench = bot.benchmark_return;
    var gap = num(ret) && num(bench) ? ret - bench : null;
    var href = "bots.html?id=" + encodeURIComponent(bot.id);
    var holdingsHtml;
    if (h.names.length) {
      holdingsHtml = '<ul class="fm-holdings">' + h.names.map(function (t) {
        var p = h.positions[t] || {};
        return "<li><b>$" + esc(t) + "</b><span>" + esc(p.opened ? "bought " + shortDate(p.opened) : "") + (p.source ? " · copying " + esc(String(p.source).split(",")[0]) : "") + "</span></li>";
      }).join("") + "</ul>";
    } else {
      holdingsHtml = '<div class="fm-cash" role="status"><span class="fm-cash-pill">100% IN CASH</span>' +
        '<p>' + (num(h.cash) ? esc(money(h.cash)) + " paper cash. " : "") + "No position open. " +
        esc(ruleAbout(bot, /discloses a buy/i) || "Waiting for a followed trader to file a new buy.") + "</p></div>";
    }
    var fills = (bot.fills || []).slice(-3).reverse();
    var fillsHtml = fills.length
      ? '<ul class="fm-fills" aria-label="Latest paper fills">' + fills.map(function (f) {
        return "<li>" + esc(shortDate(f.timestamp)) + " · " + esc(String(f.side || "").toUpperCase()) + " $" + esc(f.symbol) + (num(f.price) ? " @ " + esc(money(f.price)) : "") + "</li>";
      }).join("") + "</ul>"
      : "";
    var days = bot.days_running;
    var early = num(days) && days < 90 ? '<span class="early-flag">Too early to tell</span>' : "";
    return '<article class="fm-bot-card' + (cash ? " is-cash" : " is-live") + '" id="' + esc(bot.id) + '">' +
      '<div class="fm-bot-top"><span class="chip chip-fm">Copy bot</span><span class="fm-bot-state ' + (cash ? "state-cash" : "state-live") + '">' + (cash ? "In cash" : esc(bot.status || "Live")) + "</span></div>" +
      '<h3 class="fm-bot-name"><a href="' + href + '">' + esc(bot.display_name || bot.name) + "</a> <span class=\"strat-id\">" + esc(bot.id) + "</span></h3>" +
      '<div class="fm-bot-nums">' +
      '<div class="fm-num tone-' + tone(ret) + '"><span class="fm-num-label">Bot return</span><span class="fm-num-val">' + esc(pct(ret, 2)) + "</span></div>" +
      '<div class="fm-num tone-' + tone(bench) + '"><span class="fm-num-label">SPY, same dates</span><span class="fm-num-val">' + esc(pct(bench, 2)) + "</span></div>" +
      '<div class="fm-num tone-' + tone(gap) + '"><span class="fm-num-label">Vs SPY</span><span class="fm-num-val">' + esc(pts(gap)) + "</span></div></div>" +
      lazyChartHost("fm-bot-chart", function () { return equityChartSvg(bot); }) +
      '<p class="fm-legend"><span class="key key-bot"></span>Bot <span class="key key-bench"></span>SPY buy-and-hold</p>' +
      '<h4 class="fm-sub">Holding now</h4>' + holdingsHtml + fillsHtml +
      '<dl class="fm-facts"><div><dt>Equity</dt><dd>' + esc(money(bot.equity)) + "</dd></div>" +
      "<div><dt>Started</dt><dd>" + esc(shortDate(bot.forward_start)) + "</dd></div>" +
      "<div><dt>Days running</dt><dd>" + (num(days) ? days : "n/a") + "</dd></div>" +
      "<div><dt>Paper fills</dt><dd>" + (num(bot.forward_trades) ? bot.forward_trades : "n/a") + "</dd></div>" +
      "<div><dt>Max drawdown</dt><dd>" + esc(pct(bot.max_drawdown, 2)) + "</dd></div></dl>" + early +
      (opts.rules !== false && bot.rules && bot.rules.length
        ? '<details class="fm-rules"><summary>Copy rules</summary><ol>' + bot.rules.map(function (r) { return "<li>" + esc(r) + "</li>"; }).join("") + "</ol></details>"
        : "") +
      '<p class="fm-bot-foot"><a href="' + href + '">Full factsheet →</a><span>Paper only, $' + esc(Number(bot.capital || 10000).toLocaleString("en-US")) + " simulated</span></p></article>";
  }

  function topStories(doc, n) {
    var list = ((doc && doc.stories) || []).filter(function (s) { return s && (num(s.win_score) || num(s.return_from_disclosure)); });
    list.sort(function (a, b) {
      var d = (b.win_score || 0) - (a.win_score || 0);
      return d || String(a.id).localeCompare(String(b.id));
    });
    return n ? list.slice(0, n) : list;
  }

  /* Hero tiles: best results first, but a ticker already shown is skipped while other tickers remain. */
  function heroStories(doc, n) {
    var all = topStories(doc, 0), seen = {}, out = [];
    all.forEach(function (s) {
      if (out.length < n && !seen[s.ticker]) { seen[s.ticker] = true; out.push(s); }
    });
    all.forEach(function (s) { if (out.length < n && out.indexOf(s) < 0) out.push(s); });
    return out;
  }

  window.SiftCards = {
    NFA: NFA,
    esc: esc, pct: pct, pts: pts, money: money, tone: tone, shortDate: shortDate,
    follows: follows, seenState: seenState,
    storyCard: storyCard, storyTile: storyTile, storyChartSvg: storyChartSvg,
    fmBotCard: fmBotCard, equityChartSvg: equityChartSvg, sparkSvg: sparkSvg,
    topStories: topStories, heroStories: heroStories, activateLazy: activateLazy, inCash: inCash
  };
})();
