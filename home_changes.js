/* Homepage "What changed today?": up to three real items from the updates log, the bot fill
   ledgers and the disclosure feed. Nothing is made up: each item links to the record it came from.
   Paper only. Presentation only. */
(function () {
  "use strict";

  var MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  var MAX_ITEMS = 3;

  function esc(s) {
    return String(s == null ? "" : s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  }
  function fmtDate(iso) {
    var m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso || "");
    return m ? MONTHS[parseInt(m[2], 10) - 1] + " " + parseInt(m[3], 10) : "";
  }
  function pct(v) {
    if (v == null || !isFinite(v)) return "n/a";
    var sign = v > 0.0005 ? "+" : v < -0.0005 ? "−" : "";
    return sign + (Math.abs(v) * 100).toFixed(1) + "%";
  }
  function todayEt() {
    try {
      var p = new Intl.DateTimeFormat("en-CA", { timeZone: "America/New_York", year: "numeric", month: "2-digit", day: "2-digit" }).format(new Date());
      return p;
    } catch (e) {
      return new Date().toISOString().slice(0, 10);
    }
  }
  function displayName(s) { return (s && (s.display_name || s.name)) || ""; }
  function sentence(text) {
    var t = String(text || "").trim();
    var m = /^(.+?[.!?])(\s|$)/.exec(t);
    return m ? m[1] : t;
  }

  function latestUpdate(sift) {
    return (sift && sift.updates && sift.updates[0]) || null;
  }

  function deskTradeItems(sift) {
    var entry = latestUpdate(sift);
    var out = [];
    if (!entry) return out;
    (entry.items || []).forEach(function (text) {
      var m = /^#(\d+)\s+.+?:\s+((?:bought|sold).*?)\.?$/.exec(text);
      if (!m) return;
      var n = parseInt(m[1], 10);
      var strat = (sift.strategies || []).filter(function (s) { return s.n === n; })[0];
      if (!strat) return;
      out.push({
        type: "trade",
        date: entry.date,
        title: displayName(strat) + " " + m[2],
        why: strat.plain ? sentence(strat.plain) : null,
        whyLabel: "Rule",
        meta: "Paper trade · daily update " + fmtDate(entry.date),
        href: "strategy.html?n=" + n + "#holdings",
        cta: "Open the strategy"
      });
    });
    return out;
  }

  function botItems(board) {
    var out = [];
    var strategies = (board && board.strategies) || [];
    var latest = "";
    var byBot = strategies.map(function (s) {
      var fills = (s.fills || []).map(function (f) {
        return { date: String(f.timestamp || f.date || "").slice(0, 10), side: String(f.side || "").toUpperCase(), symbol: f.symbol, reason: f.reason, price: f.price };
      }).filter(function (f) { return f.date; });
      var d = fills.reduce(function (a, f) { return f.date > a ? f.date : a; }, "");
      if (d > latest) latest = d;
      return { s: s, fills: fills, date: d };
    });
    byBot.forEach(function (b) {
      if (!b.date || b.date !== latest) return;
      var day = b.fills.filter(function (f) { return f.date === b.date; });
      var sells = day.filter(function (f) { return f.side === "SELL"; }).length;
      var buys = day.length - sells;
      var symbols = [];
      day.forEach(function (f) { if (f.symbol && symbols.indexOf(f.symbol) < 0) symbols.push(f.symbol); });
      var reason = day[0] && day[0].reason ? day[0].reason : null;
      var cash = (b.s.exposure != null && b.s.exposure < 0.005) || /cash/i.test(String(b.s.status || ""));
      var firstEver = b.s.forward_trades != null && b.s.forward_trades === day.length && buys > 0 && !sells;
      var item = {
        date: b.date,
        why: reason,
        whyLabel: "Recorded reason",
        href: "bots.html?id=" + encodeURIComponent(b.s.id) + "#fill-log",
        cta: "Open the fill log"
      };
      if (firstEver) {
        item.type = "status";
        item.title = displayName(b.s) + " moved from cash into " + symbols.slice(0, 4).join(", ");
        item.meta = "Bot status · first simulated " + (buys === 1 ? "buy" : "buys") + " on " + fmtDate(b.date);
      } else if (sells && cash) {
        item.type = "status";
        item.title = displayName(b.s) + " sold " + symbols.slice(0, 4).join(", ") + " and is now in cash";
        item.meta = "Bot status · moved to cash on " + fmtDate(b.date);
      } else {
        item.type = "trade";
        item.title = displayName(b.s) + (buys ? " bought" : "") + (buys && sells ? " and" : "") + (sells ? " sold" : "") + " " + symbols.slice(0, 4).join(", ");
        item.meta = "Paper trade · simulated fill" + (day.length > 1 ? "s" : "") + " on " + fmtDate(b.date);
      }
      out.push(item);
    });
    return out;
  }

  function filingItems(feed) {
    return ((feed && feed.items) || []).map(function (f) {
      var bits = [];
      var lag = f.lag_days == null ? "" : (f.lag_days === 0 ? "the same day as" : f.lag_days + " day" + (f.lag_days === 1 ? "" : "s") + " after");
      bits.push("Filed " + fmtDate(f.public_date) + (lag ? ", " + lag + " the " + (f.is_position_change ? "quarter-end" : "reported trade") + " (" + fmtDate(f.trade_date) + ")" : "") + ".");
      var l = f.latest || {};
      if (l.reported_ret != null && l.sessions_since_report >= 1) {
        bits.push("Price " + pct(l.reported_ret) + " since the " + (f.is_position_change ? "quarter-end" : "reported trade") + ", through the " + fmtDate(l.as_of) + " close (price-based estimate).");
      } else {
        bits.push("Too soon for a price check: no full session since the reported trade.");
      }
      return {
        type: "filing",
        date: f.public_date,
        title: f.who + ": " + f.action_label.toLowerCase() + " in $" + f.ticker,
        why: bits.join(" "),
        whyLabel: null,
        meta: "Recent filing · " + (f.source === "congress" ? "Congress" : f.source === "insiders" ? "Form 4" : "13F") + (f.filings > 1 ? " · " + f.filings + " grouped filings" : ""),
        href: f.href,
        cta: "Open the disclosure story"
      };
    });
  }

  function pick(candidates) {
    var order = ["trade", "status", "filing"];
    var chosen = [];
    var used = {};
    order.forEach(function (type) {
      var first = candidates.filter(function (c) { return c.type === type; })
        .sort(function (a, b) { return a.date < b.date ? 1 : a.date > b.date ? -1 : 0; })[0];
      if (first) { chosen.push(first); used[candidates.indexOf(first)] = true; }
    });
    if (chosen.length < MAX_ITEMS) {
      candidates
        .map(function (c, i) { return { c: c, i: i }; })
        .filter(function (x) { return !used[x.i]; })
        .sort(function (a, b) { return a.c.date < b.c.date ? 1 : a.c.date > b.c.date ? -1 : order.indexOf(a.c.type) - order.indexOf(b.c.type); })
        .slice(0, MAX_ITEMS - chosen.length)
        .forEach(function (x) { chosen.push(x.c); });
    }
    return chosen.slice(0, MAX_ITEMS);
  }

  var CHIP = { trade: "Paper trade", status: "Bot status", filing: "New filing" };

  function paint(host, items, note) {
    var html = '<div class="section-head"><p class="desk-label">Latest records</p><h2 id="wc-title">What changed today?</h2>' +
      (note ? '<p class="meta" id="wc-note">' + esc(note) + "</p>" : "") + "</div>";
    if (!items.length) {
      html += '<div class="fm-empty-state"><h3>Nothing new in the latest records</h3><p>No paper trades, bot status changes or filings are on record for the newest update. See the <a href="updates.html">updates log</a>.</p></div>';
    } else {
      html += '<ol class="wc-list">' + items.map(function (it) {
        return '<li class="wc-card wc-' + it.type + '">' +
          '<p class="wc-top"><span class="chip chip-' + (it.type === "filing" ? "new" : it.type === "status" ? "hybrid" : "daily") + '">' + CHIP[it.type] + '</span><span class="meta">' + esc(it.meta) + "</span></p>" +
          '<h3><a href="' + esc(it.href) + '">' + esc(it.title) + "</a></h3>" +
          (it.why ? '<p class="wc-why">' + (it.whyLabel ? "<strong>" + esc(it.whyLabel) + ":</strong> " : "") + esc(it.why) + "</p>" : "") +
          '<a class="wc-link" href="' + esc(it.href) + '">' + esc(it.cta) + " →</a></li>";
      }).join("") + "</ol>";
    }
    host.innerHTML = html;
  }

  function render() {
    var host = document.getElementById("what-changed-mount");
    if (!host) return;
    var sift = (typeof SIFT !== "undefined" && SIFT) || window.SIFT || null;
    var board = window.NEW_EXPERIMENTS || null;
    var base = deskTradeItems(sift).concat(botItems(board));
    var entry = latestUpdate(sift);
    var anchor = entry ? entry.date : "";

    function finish(feed, feedFailed) {
      var candidates = base.concat(filingItems(feed));
      var items = pick(candidates);
      var newest = candidates.reduce(function (a, c) { return c.date > a ? c.date : a; }, "");
      var today = todayEt();
      var notes = [];
      if (newest) notes.push((newest === today ? "Today, " : "Newest record: ") + fmtDate(newest) + ".");
      if (newest && newest < today) notes.push("Nothing newer has been published yet, so these are the most recent changes.");
      if (feedFailed) notes.push("The disclosure feed could not be loaded, so filings are not shown.");
      if (anchor && !base.length) notes.push("The " + fmtDate(anchor) + " update logged no paper trades.");
      paint(host, items, notes.join(" "));
    }

    var src = (document.querySelector('script[src*="home_changes.js"]') || {}).src || "";
    var q = src.indexOf("?") >= 0 ? src.slice(src.indexOf("?")) : "";
    fetch("data/home_feed.json" + q, { cache: "no-store" }).then(function (r) {
      if (!r.ok) throw new Error("feed");
      return r.json();
    }).then(function (feed) { finish(feed, false); }).catch(function () { finish(null, true); });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", render);
  else render();
})();
