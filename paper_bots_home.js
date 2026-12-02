/* Homepage Paper Bots Now — featured stock + crypto from NEW_EXPERIMENTS. Forward figures only. */
(function () {
  "use strict";

  function esc(s) {
    return String(s == null ? "" : s)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }
  function displayName(s) { return (s && (s.display_name || s.name)) || ""; }
  function nameWithId(s) {
    var id = s && s.id;
    return esc(displayName(s)) + (id ? ' <span class="strat-id">' + esc(id) + "</span>" : "");
  }
  function reported(v) {
    if (v == null || v === "" || (typeof v === "number" && !isFinite(v))) return "Not reported";
    return v;
  }
  function pct(v) {
    if (v == null || !isFinite(v)) return "Not reported";
    var sign = v > 0.00005 ? "+" : v < -0.00005 ? "−" : "";
    return sign + (Math.abs(v) * 100).toFixed(2) + "%";
  }
  function pts(v) {
    if (v == null || !isFinite(v)) return "Not reported";
    var sign = v > 0.00005 ? "+" : v < -0.00005 ? "−" : "";
    return sign + Math.abs(v).toFixed(2) + " pts";
  }
  function money(v) {
    if (v == null || !isFinite(v)) return "Not reported";
    return "$" + Number(v).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  }
  function tone(v) {
    if (v == null || !isFinite(v)) return "flat";
    if (v > 0.0005) return "up";
    if (v < -0.0005) return "down";
    return "flat";
  }
  function statusClass(status) {
    var s = String(status || "");
    if (/halt/i.test(s)) return "status-halt";
    if (s === "Data stale") return "status-stale";
    if (s === "In cash") return "status-cash";
    if (s === "No signal") return "status-nosignal";
    if (s === "Awaiting first mark") return "status-await";
    return "status-live";
  }
  function familyOf(s) {
    if (window.SiftFactsheet && SiftFactsheet.familyOf) return SiftFactsheet.familyOf(s);
    if (s && s.family) return s.family;
    if (s && s.category === "Stock Strategy") return "Stock Strategy";
    return "Bot Strategy";
  }
  function isStock(s) { return familyOf(s) === "Stock Strategy"; }
  function isCrypto(s) {
    var fam = familyOf(s);
    return fam === "Bot Strategy" || /crypto/i.test(String(s.category || ""));
  }
  function markKey(s) {
    return String(s.last_data_update || s.as_of || s.forward_start || "");
  }
  function hasForwardRecord(s) {
    return s && (s.equity != null || s.return != null || (s.equity_curve && s.equity_curve.length));
  }
  function pickLatest(list) {
    return list.slice().sort(function (a, b) {
      var da = markKey(a);
      var db = markKey(b);
      if (da !== db) return db.localeCompare(da);
      return String(a.id || "").localeCompare(String(b.id || ""));
    })[0] || null;
  }
  function decisionText(s) {
    if (!s) return "Not reported";
    if (s.status) return s.status;
    if (s.last_signal) return String(s.last_signal);
    if (s.latest_decision) {
      var d = s.latest_decision;
      if (d.holding === "CASH" || (Array.isArray(d.holding) && d.holding.indexOf("CASH") >= 0 && d.holding.length === 1)) {
        return "In cash";
      }
      if (d.note) return d.note;
      try { return JSON.stringify(d); } catch (e) { return "Decision on record"; }
    }
    return "Not reported";
  }
  function exposureText(s) {
    if (!s || s.exposure == null || !isFinite(s.exposure)) return "Not reported";
    if (s.exposure < 0.005 || /cash/i.test(String(s.status || ""))) return "In cash";
    return (s.exposure * 100).toFixed(1) + "% exposed";
  }
  function benchName(s) {
    if (!s || !s.benchmark_key) return "Benchmark";
    return String(s.benchmark_key).replace(/^benchmark_/, "").replace(/_/g, " ").toUpperCase();
  }
  function stamp(value) {
    if (!value) return "Not reported";
    if (typeof window.prettyEtStamp === "function") return window.prettyEtStamp(value);
    return String(value);
  }
  function ddBits(s) {
    if (window.SiftFactsheet && SiftFactsheet.ddBadgeFromStrategy) {
      return SiftFactsheet.ddBadgeFromStrategy(s);
    }
    return "";
  }
  function histNote(s) {
    if (window.SiftFactsheet && SiftFactsheet.historicalDdWarning) {
      return SiftFactsheet.historicalDdWarning(s);
    }
    return "";
  }

  function card(s, kindLabel) {
    if (!s) {
      return '<article class="paper-bot-home-card is-empty"><p class="meta">No ' + esc(kindLabel) + " bot with a published forward record.</p></article>";
    }
    var href = "bots.html?id=" + encodeURIComponent(s.id);
    var ret = s.return;
    var gap = (ret != null && s.benchmark_return != null) ? (ret - s.benchmark_return) * 100 : null;
    var vBadge = (s.viral_claim_check || s.badge === "Viral-claim check")
      ? '<span class="viral-claim">Viral-claim check</span>'
      : (s.viral_prompt_check ? '<span class="viral-claim">Viral-prompt check</span>' : "");
    var expLabel = s.experiment_label
      ? '<span class="exp-label">New experiment</span>'
      : "";
    return '<article class="paper-bot-home-card">' +
      '<div class="bot-card-top"><span class="desk-label">' + esc(kindLabel) + "</span>" + expLabel + vBadge +
      '<span class="bot-status ' + statusClass(s.status) + '">' + esc(reported(s.status)) + "</span></div>" +
      "<h3><a href=\"" + href + "\">" + nameWithId(s) + "</a></h3>" +
      '<p class="bot-decision">Latest: <strong>' + esc(decisionText(s)) + "</strong></p>" +
      '<p class="bot-ret tone-' + tone(ret) + '">' + money(s.equity) +
      " <small>(" + pct(ret) + " forward)</small></p>" +
      ddBits(s) +
      histNote(s) +
      '<dl class="bot-facts">' +
      "<div><dt>Exposure</dt><dd>" + esc(exposureText(s)) + "</dd></div>" +
      "<div><dt>Last mark</dt><dd>" + esc(stamp(s.last_data_update || s.as_of)) + "</dd></div>" +
      "<div><dt>Days tracked</dt><dd>" + esc(reported(s.days_running != null ? String(s.days_running) : null)) + "</dd></div>" +
      "<div><dt>Forward max DD</dt><dd>" + pct(s.max_drawdown) + "</dd></div>" +
      "<div><dt>" + esc(benchName(s)) + " (matching)</dt><dd>" + pct(s.benchmark_return) + "</dd></div>" +
      "<div><dt>Vs bench</dt><dd class=\"tone-" + tone(gap == null ? null : gap / 100) + "\">" + pts(gap) + "</dd></div>" +
      "</dl>" +
      (s.days_running != null && s.days_running < 90
        ? '<p class="meta early-flag">Too early to tell</p>'
        : "") +
      '<p class="meta"><a href="' + href + '">Open factsheet →</a></p>' +
      "</article>";
  }

  function riskSummary(strategies) {
    var fwd = 0, hist = 0, halt = 0, cashBeat = 0;
    strategies.forEach(function (s) {
      var state = (window.SiftFactsheet && SiftFactsheet.drawdownState)
        ? SiftFactsheet.drawdownState({
          forwardMaxDd: s.max_drawdown,
          backtestMaxDd: s.backtest && s.backtest.max_drawdown,
          backtest: s.backtest,
          status: s.status,
          halted: s.halted
        })
        : { forwardBreach: !!s.over_10pct_dd && s.max_drawdown < -0.10, historicalBreach: !!(s.backtest && s.backtest.over_10pct_dd), halted: false };
      if (!state.forwardBreach && s.over_10pct_dd && !(s.max_drawdown < -0.10)) {
        state.historicalBreach = true;
      }
      if (state.halted) halt += 1;
      else if (state.forwardBreach) fwd += 1;
      if (state.historicalBreach) hist += 1;
      if ((s.exposure == null || s.exposure < 0.005) && s.return != null && s.benchmark_return != null && s.return > s.benchmark_return && s.benchmark_return < 0) {
        cashBeat += 1;
      }
    });
    return '<aside class="home-risk" aria-labelledby="home-risk-title">' +
      '<p class="desk-label">Risk · 10% drawdown desk limit</p>' +
      '<h3 id="home-risk-title">Paper risk snapshot</h3>' +
      "<ul>" +
      "<li><strong>" + fwd + "</strong> forward breach · still tracking</li>" +
      "<li><strong>" + halt + "</strong> halted · in cash (recorded status)</li>" +
      "<li><strong>" + hist + "</strong> historical breach only (backtest)</li>" +
      (cashBeat ? "<li><strong>" + cashBeat + "</strong> in cash while ahead of a falling benchmark</li>" : "") +
      "</ul>" +
      '<p class="meta">A bot at 0.00% forward drawdown can still carry a historical breach. Halt only when status records it. <a href="methodology.html#dd-limit">How the 10% limit works</a></p>' +
      "</aside>";
  }

  function updatesPreview() {
    var host = document.getElementById("home-updates-mount");
    if (!host) return;
    var sift = (typeof SIFT !== "undefined" && SIFT) || window.SIFT || null;
    var entries = (sift && sift.updates) || [];
    if (!entries.length) {
      host.innerHTML = '<p class="meta">No updates log entries yet.</p>';
      return;
    }
    var items = entries.slice(0, 3).map(function (e) {
      var tip = (e.items && e.items[0]) ? e.items[0] : "";
      return '<li><a href="updates.html"><time datetime="' + esc(e.date || "") + '">' +
        esc(e.title || e.date || "Update") + "</time></a>" +
        (tip ? '<span class="meta">' + esc(tip) + "</span>" : "") + "</li>";
    }).join("");
    host.innerHTML = '<p class="desk-label">Latest changes</p><h3>Recent updates</h3><ul class="home-updates-list">' +
      items + '</ul><p class="meta"><a href="updates.html">All updates →</a></p>';
  }

  function render() {
    var host = document.getElementById("paper-bots-mount");
    var stampEl = document.getElementById("paper-bots-stamp");
    var riskHost = document.getElementById("home-risk-mount");
    if (!host) return;
    var board = window.NEW_EXPERIMENTS;
    if (!board || !board.strategies) {
      host.innerHTML = window.__siftNeoPending
        ? "<p class=\"meta\">Loading paper bots…</p>"
        : "<p class=\"meta\">Paper bot data file is missing.</p>";
      return;
    }
    if (stampEl) {
      var when = stamp(board.generated_at);
      stampEl.textContent = "Forward paper only · " + (board.experiment_label || "New experiment") +
        " · board built " + when;
    }
    var all = board.strategies.filter(hasForwardRecord);
    var stock = pickLatest(all.filter(isStock));
    var crypto = pickLatest(all.filter(isCrypto));
    host.innerHTML = card(stock, "Stock / ETF") + card(crypto, "Crypto");
    if (riskHost) riskHost.innerHTML = riskSummary(board.strategies);
    updatesPreview();
  }

  window.renderPaperBotsHome = render;
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", render);
  else render();
})();
